"""SSRF-guarded website fetcher and prompt-injection DOM sanitizer for WarmKnock."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Comment

from warmknock.config import Settings
from warmknock.enrichment.job_boards import Board, board_urls_in, find_boards
from warmknock.net_safety import UnsafeURLError, safe_get
from warmknock.utils import domain_of, normalize_url, registered_domain

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 16_000
MAX_EXTRA_PAGES = 3
EXTRA_PAGE_CHARS = 3_000

_MAILBOX_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ASSET_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")
_STRIPPED_ELEMENTS = ("script", "style", "noscript", "svg", "iframe", "form", "template")

_FOUNDER_CUE_RE = re.compile(r"co-?founder|founder|gründer", re.I)
_EXCLUDED_SUBPATH_RE = re.compile(r"career|jobs|blog/|news|press|privacy|terms|legal", re.I)
_CAREERS_CUE_RE = re.compile(r"\b(?:careers?|jobs|join[- ]us|hiring|work[- ]with[- ]us)\b", re.I)

_SUBPAGE_PRIORITIES = (
    re.compile(
        r"\b(?:founders?|co-?founders?|team|people|leadership|who[- ]we[- ]are|"
        r"über uns|ueber-uns|uber-uns|about[- ]us|our[- ]story)\b",
        re.I,
    ),
    re.compile(r"\b(?:about|company|story|vision|mission)\b", re.I),
    re.compile(r"\bcontact\b", re.I),
)

_CONCEALED_CSS_RE = re.compile(
    r"(?:^|;)\s*(?:"
    r"display\s*:\s*none\b"
    r"|visibility\s*:\s*hidden\b"
    r"|opacity\s*:\s*0(?:\.0+)?(?:\s*(?:;|!|$))"
    r"|font-size\s*:\s*0(?:px|pt|em|rem|%|vh|vw)?(?:\s*(?:;|!|$))"
    r"|clip\s*:\s*rect\(\s*0"
    r")",
    re.I,
)

_CAPTURED_META_KEYS = {
    "description",
    "og:title",
    "og:description",
    "og:site_name",
    "twitter:description",
}


def _excerpt(text: str, limit: int) -> str:
    """Slice up to `limit` characters, centering near the earliest founder mention when deeper in the page."""
    cue = _FOUNDER_CUE_RE.search(text or "")
    if cue is None or cue.end() <= limit:
        offset = 0
    else:
        offset = max(0, cue.start() - limit // 3)
    return (text or "")[offset : offset + limit]


def strip_hidden_dom(soup: BeautifulSoup) -> None:
    """Remove comments, non-content tags, and visually hidden nodes to block indirect prompt injection."""
    for comment_node in list(soup.find_all(string=lambda node: isinstance(node, Comment))):
        comment_node.extract()

    for noise_node in list(soup(_STRIPPED_ELEMENTS)):
        noise_node.decompose()

    hidden_nodes = []
    for elem in soup.find_all(True):
        attrs = getattr(elem, "attrs", None)
        if not isinstance(attrs, dict):
            continue
        if "hidden" in attrs:
            hidden_nodes.append(elem)
            continue
        if str(attrs.get("aria-hidden") or "").strip().lower() == "true":
            hidden_nodes.append(elem)
            continue
        inline_style = str(attrs.get("style") or "")
        if inline_style and _CONCEALED_CSS_RE.search(inline_style):
            hidden_nodes.append(elem)

    for elem in hidden_nodes:
        if getattr(elem, "attrs", None) is not None:
            elem.decompose()


class ScrapeError(Exception):
    """Raised when a target URL cannot be safely fetched or yields insufficient HTML text."""

    def __init__(self, message: str, *, permanent: bool = False) -> None:
        super().__init__(message)
        self.permanent = permanent


@dataclass
class ScrapedPage:
    """Sanitized text, metadata, discovered mailboxes, and ATS job boards from a company domain."""

    url: str
    domain: str
    title: str = ""
    meta: dict[str, str] = field(default_factory=dict)
    text: str = ""
    mailtos: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)
    truncated: bool = False
    job_boards: list[Board] = field(default_factory=list)
    careers_url: str = ""

    def as_prompt_text(self) -> str:
        meta_block = "\n".join(f"{key}: {val}" for key, val in self.meta.items() if val)
        return f"URL: {self.url}\nTitle: {self.title}\n{meta_block}\n\n{self.text}"


def _parse_mailto_href(href: str) -> list[str]:
    raw_target = unquote(href[len("mailto:") :].split("?", 1)[0])
    results: list[str] = []
    for piece in re.split(r"[,;]", raw_target):
        addr = piece.strip()
        if _MAILBOX_PATTERN.fullmatch(addr):
            results.append(addr)
    return results


def _dedupe_mailboxes(raw_candidates: list[str]) -> list[str]:
    cleaned_list: list[str] = []
    seen: set[str] = set()
    for item in raw_candidates:
        normalized = item.lower().strip().rstrip(".")
        if not normalized or normalized.endswith(_ASSET_EXTENSIONS) or normalized in seen:
            continue
        seen.add(normalized)
        cleaned_list.append(normalized)
    return cleaned_list


def _parse(html_source: str, page_url: str) -> tuple[ScrapedPage, list[str]]:
    soup = BeautifulSoup(html_source or "", "html.parser")
    record = ScrapedPage(url=page_url, domain=domain_of(page_url))
    record.title = soup.title.get_text(strip=True) if soup.title else ""

    for meta_tag in soup.find_all("meta"):
        meta_key = meta_tag.get("name") or meta_tag.get("property")
        if meta_key in _CAPTURED_META_KEYS:
            record.meta[str(meta_key)] = str(meta_tag.get("content") or "").strip()

    href_mailtos: list[str] = []
    outbound_refs: list[str] = []
    for anchor in soup.find_all("a", href=True):
        raw_href = str(anchor["href"])
        if raw_href.lower().startswith("mailto:"):
            href_mailtos.extend(_parse_mailto_href(raw_href))
        outbound_refs.append(urljoin(page_url, raw_href))

    for embedded in soup.find_all(["iframe", "script"], src=True):
        outbound_refs.append(urljoin(page_url, str(embedded.get("src") or "")))

    record.job_boards = find_boards(outbound_refs + board_urls_in(html_source))

    base_reg_domain = registered_domain(urlparse(page_url).hostname or "")
    subpage_scores: dict[str, int] = {}

    for anchor in soup.find_all("a", href=True):
        resolved = urljoin(page_url, str(anchor["href"])).split("#", 1)[0]
        parsed_link = urlparse(resolved)
        if parsed_link.scheme not in ("http", "https"):
            continue
        if registered_domain(parsed_link.hostname or "") != base_reg_domain:
            continue
        path_parts = [seg for seg in parsed_link.path.split("/") if seg]
        if resolved.rstrip("/") == page_url.rstrip("/") or len(path_parts) > 2:
            continue

        anchor_label = f"{parsed_link.path} {anchor.get_text(' ', strip=True)}"
        if _EXCLUDED_SUBPATH_RE.search(parsed_link.path):
            if not record.careers_url and _CAREERS_CUE_RE.search(anchor_label):
                record.careers_url = resolved
            continue

        for priority, pattern in enumerate(_SUBPAGE_PRIORITIES):
            if pattern.search(anchor_label):
                if priority < subpage_scores.get(resolved, len(_SUBPAGE_PRIORITIES)):
                    subpage_scores[resolved] = priority
                break

    ordered_subpages = sorted(subpage_scores, key=lambda link: subpage_scores[link])

    strip_hidden_dom(soup)
    visible_text = soup.get_text("\n")
    record.mailtos = _dedupe_mailboxes(href_mailtos + _MAILBOX_PATTERN.findall(visible_text))
    compact_lines = [re.sub(r"\s+", " ", line).strip() for line in visible_text.splitlines()]
    record.text = "\n".join(line for line in compact_lines if line)
    return record, ordered_subpages


class Scraper:
    """Fetch a company's landing page and high-signal team/about subpages via SSRF-safe HTTP."""

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.check_careers_page = settings.check_job_boards
        self.client = client or httpx.Client(
            timeout=settings.http_timeout,
            follow_redirects=False,
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )

    def _download_html(self, target_url: str) -> tuple[str, str]:
        last_failure: Optional[Exception] = None
        for _ in range(2):
            try:
                response = safe_get(self.client, target_url)
                response.raise_for_status()
                ctype = response.headers.get("content-type", "html").lower()
                if "html" not in ctype:
                    raise ScrapeError(f"{target_url} is not an HTML page", permanent=True)
                return response.text, str(response.url)
            except UnsafeURLError as exc:
                raise ScrapeError(f"{target_url}: {exc}", permanent=True) from exc
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in (404, 410):
                    raise ScrapeError(f"HTTP {status} for {target_url}", permanent=True) from exc
                if status < 500:
                    raise ScrapeError(f"HTTP {status} for {target_url}", permanent=False) from exc
                last_failure = exc
            except httpx.HTTPError as exc:
                last_failure = exc
        raise ScrapeError(f"Could not fetch {target_url}: {last_failure}", permanent=False)

    def fetch(self, url: str) -> ScrapedPage:
        try:
            return self._fetch_site(url)
        except UnsafeURLError as exc:
            raise ScrapeError(f"{url}: {exc}", permanent=True) from exc
        except ValueError as exc:
            raise ScrapeError(f"{url}: {exc}", permanent=True) from exc

    def _fetch_site(self, raw_url: str) -> ScrapedPage:
        canonical_url = normalize_url(raw_url)
        landing_html, resolved_url = self._download_html(canonical_url)
        root_page, subpage_urls = _parse(landing_html, resolved_url)
        root_page.pages = [resolved_url]

        appended_sections: list[str] = []
        for sub_link in subpage_urls[:MAX_EXTRA_PAGES]:
            try:
                sub_html, final_sub_url = self._download_html(sub_link)
            except ScrapeError as exc:
                log.debug("Skipping secondary page %s: %s", sub_link, exc)
                continue
            parsed_sub, _ = _parse(sub_html, final_sub_url)
            if len(parsed_sub.text) > EXTRA_PAGE_CHARS:
                root_page.truncated = True
            snippet = _excerpt(parsed_sub.text, EXTRA_PAGE_CHARS)
            appended_sections.append(f"\n\n--- {final_sub_url} ---\n{snippet}")
            root_page.mailtos = _dedupe_mailboxes(root_page.mailtos + parsed_sub.mailtos)
            root_page.pages.append(final_sub_url)
            for board in parsed_sub.job_boards:
                if board not in root_page.job_boards:
                    root_page.job_boards.append(board)

        if not root_page.job_boards and root_page.careers_url and self.check_careers_page:
            try:
                careers_html, final_careers = self._download_html(root_page.careers_url)
                careers_parsed, _ = _parse(careers_html, final_careers)
                root_page.job_boards = careers_parsed.job_boards
            except ScrapeError as exc:
                log.debug("Careers subpage %s unavailable: %s", root_page.careers_url, exc)

        main_budget = MAX_TEXT_CHARS - sum(len(chunk) for chunk in appended_sections)
        if len(root_page.text) > main_budget:
            root_page.truncated = True
        root_page.text = root_page.text[:main_budget] + "".join(appended_sections)

        if len(root_page.text) < 80 and not root_page.meta:
            raise ScrapeError(f"{canonical_url} has too little readable text (JS-only site?)", permanent=False)
        return root_page
