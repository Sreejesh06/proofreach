"""Fetch a startup's landing page (plus about/team pages) and reduce it to clean, prompt-safe text."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Comment

from src.config import Settings
from src.enrichment.job_boards import Board, board_urls_in, find_boards
from src.net_safety import UnsafeURLError, safe_get
from src.utils import domain_of, normalize_url, registered_domain

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 16_000
MAX_EXTRA_PAGES = 3
EXTRA_PAGE_CHARS = 3_000
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_LINK_TIERS = tuple(
    re.compile(rf"\b({words})\b", re.I)
    for words in (
        r"founders?|co-?founders?|team|people|leadership|who[- ]we[- ]are|über uns|ueber-uns|uber-uns|about[- ]us|our[- ]story",
        r"about|company|story|vision|mission",
        r"contact",
    )
)
_SKIP_LINK = re.compile(r"career|jobs|blog/|news|press|privacy|terms|legal", re.I)
_CAREERS_LINK = re.compile(r"\b(careers?|jobs|join[- ]us|hiring|work[- ]with[- ]us)\b", re.I)
_FOUNDER_WORD = re.compile(r"co-?founder|founder|gründer", re.I)
_NOISE_TAGS = ("script", "style", "noscript", "svg", "iframe", "form", "template")
_HIDDEN_STYLE_RE = re.compile(
    r"(?:^|;)\s*(?:"
    r"display\s*:\s*none\b"
    r"|visibility\s*:\s*hidden\b"
    r"|opacity\s*:\s*0(?:\.0+)?(?:\s*(?:;|!|$))"
    r"|font-size\s*:\s*0(?:px|pt|em|rem|%|vh|vw)?(?:\s*(?:;|!|$))"
    r"|clip\s*:\s*rect\(\s*0"
    r")",
    re.I,
)
_FILE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")


def _excerpt(text: str, limit: int) -> str:
    """Up to `limit` characters, starting a little before the first mention of a founder if it's further in."""
    match = _FOUNDER_WORD.search(text)
    start = 0 if match is None or match.end() <= limit else max(0, match.start() - limit // 3)
    return text[start : start + limit]


def strip_hidden_dom(soup: BeautifulSoup) -> None:
    """Strip HTML comments, noise tags, and hidden CSS/ARIA elements (indirect prompt-injection guard)."""
    for comment in list(soup.find_all(string=lambda t: isinstance(t, Comment))):
        comment.extract()

    for tag in list(soup(_NOISE_TAGS)):
        tag.decompose()

    to_remove = []
    for tag in soup.find_all(True):
        attrs = getattr(tag, "attrs", None)
        if not isinstance(attrs, dict):
            continue
        if "hidden" in attrs:
            to_remove.append(tag)
            continue
        aria_hidden = str(attrs.get("aria-hidden") or "").strip().lower()
        if aria_hidden == "true":
            to_remove.append(tag)
            continue
        style_attr = str(attrs.get("style") or "")
        if style_attr and _HIDDEN_STYLE_RE.search(style_attr):
            to_remove.append(tag)

    for tag in to_remove:
        if getattr(tag, "attrs", None) is not None:
            tag.decompose()


class ScrapeError(Exception):
    """The page could not be fetched or contained no usable HTML."""

    def __init__(self, message: str, *, permanent: bool = False) -> None:
        super().__init__(message)
        self.permanent = permanent


@dataclass
class ScrapedPage:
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
        meta = "\n".join(f"{k}: {v}" for k, v in self.meta.items() if v)
        return f"URL: {self.url}\nTitle: {self.title}\n{meta}\n\n{self.text}"


def _mailto_addresses(href: str) -> list[str]:
    to = unquote(href[len("mailto:") :].split("?")[0])
    return [part.strip() for part in re.split(r"[,;]", to) if _EMAIL_RE.fullmatch(part.strip())]


def _extract_emails(candidates: list[str]) -> list[str]:
    out: list[str] = []
    for raw in candidates:
        email = raw.lower().strip().rstrip(".")
        if email.endswith(_FILE_SUFFIXES) or email in out:
            continue
        out.append(email)
    return out


def _parse(html: str, url: str) -> tuple[ScrapedPage, list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    page = ScrapedPage(url=url, domain=domain_of(url))
    page.title = soup.title.get_text(strip=True) if soup.title else ""

    for tag in soup.find_all("meta"):
        key = tag.get("name") or tag.get("property")
        if key in {"description", "og:title", "og:description", "og:site_name", "twitter:description"}:
            page.meta[key] = (tag.get("content") or "").strip()

    mailtos = [
        address
        for a in soup.find_all("a", href=True)
        if a["href"].lower().startswith("mailto:")
        for address in _mailto_addresses(a["href"])
    ]
    refs = [
        urljoin(url, tag.get(attr) or "")
        for tag, attr in [(a, "href") for a in soup.find_all("a", href=True)]
        + [(t, "src") for t in soup.find_all(["iframe", "script"], src=True)]
    ]
    page.job_boards = find_boards(refs + board_urls_in(html))

    host = registered_domain(urlparse(url).hostname or "")
    ranked: dict[str, int] = {}
    for a in soup.find_all("a", href=True):
        target = urljoin(url, a["href"]).split("#")[0]
        t = urlparse(target)
        if t.scheme not in ("http", "https") or registered_domain(t.hostname or "") != host:
            continue
        if target.rstrip("/") == url.rstrip("/") or len([s for s in t.path.split("/") if s]) > 2:
            continue
        if _SKIP_LINK.search(t.path):
            if not page.careers_url and _CAREERS_LINK.search(f"{t.path} {a.get_text(' ', strip=True)}"):
                page.careers_url = target
            continue
        label = f"{t.path} {a.get_text(' ', strip=True)}"
        tier = next((i for i, rx in enumerate(_LINK_TIERS) if rx.search(label)), None)
        if tier is not None and tier < ranked.get(target, len(_LINK_TIERS)):
            ranked[target] = tier
    extra_links = sorted(ranked, key=ranked.__getitem__)

    strip_hidden_dom(soup)
    text = soup.get_text("\n")
    page.mailtos = _extract_emails(mailtos + _EMAIL_RE.findall(text))
    lines = (re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines())
    page.text = "\n".join(ln for ln in lines if ln)
    return page, extra_links


class Scraper:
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

    def _get_html(self, url: str) -> tuple[str, str]:
        last: Optional[Exception] = None
        for _attempt in range(2):
            try:
                resp = safe_get(self.client, url)
                resp.raise_for_status()
                if "html" not in resp.headers.get("content-type", "html").lower():
                    raise ScrapeError(f"{url} is not an HTML page", permanent=True)
                return resp.text, str(resp.url)
            except UnsafeURLError as exc:
                raise ScrapeError(f"{url}: {exc}", permanent=True) from exc
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                if code in (404, 410):
                    raise ScrapeError(f"HTTP {code} for {url}", permanent=True) from exc
                if code < 500:  # 403/429/etc.: don't hammer in this run, but keep retryable across runs
                    raise ScrapeError(f"HTTP {code} for {url}", permanent=False) from exc
                last = exc
            except httpx.HTTPError as exc:
                last = exc
        raise ScrapeError(f"Could not fetch {url}: {last}", permanent=False)

    def fetch(self, url: str) -> ScrapedPage:
        try:
            return self._fetch(url)
        except UnsafeURLError as exc:
            raise ScrapeError(f"{url}: {exc}", permanent=True) from exc
        except ValueError as exc:
            raise ScrapeError(f"{url}: {exc}", permanent=True) from exc

    def _fetch(self, url: str) -> ScrapedPage:
        url = normalize_url(url)
        html, final_url = self._get_html(url)
        page, extra_links = _parse(html, final_url)
        page.pages = [final_url]

        extras: list[str] = []
        for link in extra_links[:MAX_EXTRA_PAGES]:
            try:
                sub_html, sub_url = self._get_html(link)
            except ScrapeError as exc:
                log.debug("skipping extra page: %s", exc)
                continue
            sub, _ = _parse(sub_html, sub_url)
            page.truncated |= len(sub.text) > EXTRA_PAGE_CHARS
            extras.append(f"\n\n--- {sub_url} ---\n{_excerpt(sub.text, EXTRA_PAGE_CHARS)}")
            page.mailtos = _extract_emails(page.mailtos + sub.mailtos)
            page.pages.append(sub_url)
            page.job_boards += [b for b in sub.job_boards if b not in page.job_boards]

        if not page.job_boards and page.careers_url and self.check_careers_page:
            try:
                careers_html, careers_url = self._get_html(page.careers_url)
                page.job_boards = _parse(careers_html, careers_url)[0].job_boards
            except ScrapeError as exc:
                log.debug("careers page unavailable: %s", exc)

        budget = MAX_TEXT_CHARS - sum(len(e) for e in extras)
        page.truncated |= len(page.text) > budget
        page.text = page.text[:budget] + "".join(extras)
        if len(page.text) < 80 and not page.meta:
            raise ScrapeError(f"{url} has too little readable text (JS-only site?)", permanent=False)
        return page
