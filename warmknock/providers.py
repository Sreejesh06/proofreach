"""Optional ecosystem scraper & search adapters (Firecrawl, Jina AI, Tavily, SerpApi).

Obeys four strict invariants:
1. Zero-key default (`http` scraper + `default`/`hn` search run 100% free via built-in HTTP/HN/RSS).
2. Graceful degradation: missing API keys or upstream 4xx/5xx/network errors log a redacted warning and
   return `None` / `[]` so `Scraper` and `LiveIntelCollector` fall back seamlessly.
3. SSRF pre-validation (`validate_public_http_url` / `assert_safe_http_url`) runs BEFORE any external
   proxy call (`r.jina.ai`, `api.firecrawl.dev`) so partner APIs cannot be abused to probe internal hosts.
4. Prompt-injection stripping & secret redaction (`api_key=[REDACTED]`, `Bearer [REDACTED]`).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Literal, Optional, Protocol

import httpx

from warmknock.config import Settings
from warmknock.enrichment.job_boards import board_urls_in, find_boards
from warmknock.intelligence.scraper import ScrapeError, ScrapedPage, Scraper
from warmknock.net_safety import UnsafeURLError, assert_safe_http_url
from warmknock.utils import domain_of

log = logging.getLogger(__name__)

ScraperProviderName = Literal["http", "firecrawl", "jina"]
SearchProviderName = Literal["default", "hn", "tavily", "serpapi"]

SCRAPER_PROVIDERS: tuple[str, ...] = ("http", "firecrawl", "jina")
SEARCH_PROVIDERS: tuple[str, ...] = ("default", "hn", "tavily", "serpapi")

FIRECRAWL_SCRAPE_URL = "https://api.firecrawl.dev/v1/scrape"
JINA_READER_PREFIX = "https://r.jina.ai/"
TAVILY_SEARCH_URL = "https://api.tavily.com/search"
SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"

MIN_SCRAPE_CHARS = 80
MAX_SCRAPE_CHARS = 12_000
MAX_SNIPPET_CHARS = 280

_SECRET_RE = re.compile(r"(api_key=|Bearer\s+)[^\s&\"')\]>]+", re.I)
_STRIP_BLOCKS_RE = re.compile(
    r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>"
    r"|<([a-z0-9]+)\b[^>]*(?:\bhidden\b|aria-hidden\s*=\s*['\"]true['\"]"
    r"|display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0\b|font-size\s*:\s*0\b)[^>]*>.*?</\2>",
    re.I | re.S,
)
_MAILTO_RE = re.compile(r"mailto:([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", re.I)


@dataclass(frozen=True)
class ScrapedMarkdown:
    url: str
    title: str
    markdown: str
    provider: str


@dataclass(frozen=True)
class SearchHit:
    title: str
    url: str
    snippet: str
    published: str = ""
    source: str = ""

    def as_bullet(self) -> str:
        pre = f"({self.published}) " if self.published else ""
        body = f"{self.title}: {self.snippet}" if self.snippet else self.title
        return f"{pre}{body} [{self.url}]".strip()


def validate_scraper_provider(provider: str) -> ScraperProviderName:
    clean = (provider or "http").strip().lower()
    if clean not in SCRAPER_PROVIDERS:
        raise ValueError(
            f"Unknown scraper provider {provider!r}. Choose one of: {', '.join(SCRAPER_PROVIDERS)}"
        )
    return clean  # type: ignore[return-value]


def validate_search_provider(provider: str) -> SearchProviderName:
    clean = (provider or "default").strip().lower()
    if clean not in SEARCH_PROVIDERS:
        raise ValueError(
            f"Unknown search provider {provider!r}. Choose one of: {', '.join(SEARCH_PROVIDERS)}"
        )
    return clean  # type: ignore[return-value]


def _redact(text: str) -> str:
    """Mask `api_key=...` query params and `Bearer ...` headers in error/log messages."""
    return _SECRET_RE.sub(r"\1[REDACTED]", text or "")


def _clean_text(text: str, limit: int) -> str:
    """Strip HTML comments, script/style/template tags, hidden CSS/ARIA nodes, and NUL bytes."""
    cleaned = _STRIP_BLOCKS_RE.sub(" ", text or "").replace("\x00", "").strip()
    return cleaned[:limit]


def validate_public_http_url(
    url: str,
    *,
    resolve_dns: bool = True,
    allow_mock_unresolved: bool = False,
) -> str:
    """Reject non-HTTP(S) schemes, localhost, metadata endpoints, and private/reserved IPs."""
    return assert_safe_http_url(
        (url or "").strip(),
        resolve_dns=resolve_dns,
        allow_mock_unresolved=allow_mock_unresolved,
    )


def scrape_via_provider(
    url: str,
    provider: str = "http",
    *,
    firecrawl_api_key: str = "",
    jina_api_key: str = "",
    client: Optional[httpx.Client] = None,
    timeout: float = 10.0,
    resolve_dns: bool = True,
) -> Optional[ScrapedMarkdown]:
    """Fetch Markdown via Firecrawl or Jina Reader; return `None` to fall back to built-in HTTP."""
    prov = validate_scraper_provider(provider)
    is_mock = isinstance(getattr(client, "_transport", None), httpx.MockTransport)
    safe_url = validate_public_http_url(
        url,
        resolve_dns=resolve_dns and not is_mock,
        allow_mock_unresolved=is_mock,
    )
    if prov == "http":
        return None
    if prov == "firecrawl" and not (firecrawl_api_key or "").strip():
        log.warning("FIRECRAWL_API_KEY is not set; falling back to built-in HTTP scraper.")
        return None

    own = client is None
    http = client or httpx.Client(timeout=timeout, follow_redirects=False)
    try:
        if prov == "firecrawl":
            resp = http.post(
                FIRECRAWL_SCRAPE_URL,
                headers={
                    "Authorization": f"Bearer {firecrawl_api_key.strip()}",
                    "Content-Type": "application/json",
                },
                json={"url": safe_url, "formats": ["markdown"], "onlyMainContent": True},
            )
            if resp.status_code != 200:
                log.warning(
                    "Provider firecrawl returned HTTP %s for %s; falling back to HTTP.",
                    resp.status_code,
                    safe_url,
                )
                return None
            payload = resp.json() if resp.content else {}
            data = payload.get("data") if isinstance(payload, dict) and payload.get("success") else None
            if not isinstance(data, dict):
                return None
            md = _clean_text(str(data.get("markdown") or ""), MAX_SCRAPE_CHARS)
            meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            title = _clean_text(str(meta.get("title") or ""), 200)
            return ScrapedMarkdown(safe_url, title, md, "firecrawl") if len(md) >= MIN_SCRAPE_CHARS else None

        if prov == "jina":
            headers = {"Accept": "application/json", "X-Return-Format": "markdown"}
            if (jina_api_key or "").strip():
                headers["Authorization"] = f"Bearer {jina_api_key.strip()}"
            resp = http.get(f"{JINA_READER_PREFIX}{safe_url}", headers=headers)
            if resp.status_code != 200:
                log.warning(
                    "Provider jina returned HTTP %s for %s; falling back to HTTP.",
                    resp.status_code,
                    safe_url,
                )
                return None
            ctype = resp.headers.get("content-type", "").lower()
            data = (resp.json() or {}).get("data") or {} if "json" in ctype else {}
            if not isinstance(data, dict):
                data = {}
            md = _clean_text(str(data.get("content") or resp.text), MAX_SCRAPE_CHARS)
            title = _clean_text(str(data.get("title") or ""), 200)
            return ScrapedMarkdown(safe_url, title, md, "jina") if len(md) >= MIN_SCRAPE_CHARS else None
    except (httpx.HTTPError, ValueError) as exc:
        log.warning(
            "Provider %s scrape failed for %s (%s); falling back to HTTP.",
            prov,
            safe_url,
            _redact(str(exc)),
        )
    finally:
        if own:
            http.close()
    return None


def search_via_provider(
    query: str,
    provider: str = "default",
    *,
    tavily_api_key: str = "",
    serpapi_api_key: str = "",
    max_results: int = 5,
    client: Optional[httpx.Client] = None,
    timeout: float = 10.0,
) -> list[SearchHit]:
    """Run real-time search via Tavily or SerpApi; return `[]` to fall back to built-in HN/RSS."""
    prov = validate_search_provider(provider)
    q = (query or "").strip()
    limit = max(1, min(max_results, 10))
    if not q or prov in ("default", "hn"):
        return []

    key = (tavily_api_key or "").strip() if prov == "tavily" else (serpapi_api_key or "").strip()
    if not key:
        log.warning("%s_API_KEY is not set; falling back to built-in HN/RSS search.", prov.upper())
        return []

    own = client is None
    http = client or httpx.Client(timeout=timeout, follow_redirects=False)
    try:
        if prov == "tavily":
            resp = http.post(
                TAVILY_SEARCH_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"query": q, "search_depth": "basic", "include_answer": False, "max_results": limit},
            )
            if resp.status_code != 200:
                log.warning("Provider tavily returned HTTP %s; falling back to built-in search.", resp.status_code)
                return []
            rows = (resp.json() or {}).get("results") or []
            return [
                SearchHit(
                    title=_clean_text(str(r.get("title") or ""), 140),
                    url=str(r["url"]).strip(),
                    snippet=re.sub(r"\s+", " ", _clean_text(str(r.get("content") or ""), MAX_SNIPPET_CHARS)),
                    published=str(r.get("published_date") or "")[:16],
                    source="tavily",
                )
                for r in rows[:limit]
                if isinstance(r, dict) and str(r.get("url") or "").startswith(("http://", "https://"))
            ]

        if prov == "serpapi":
            resp = http.get(
                SERPAPI_SEARCH_URL,
                params={"engine": "google", "q": q, "num": limit, "api_key": key},
            )
            if resp.status_code != 200:
                log.warning("Provider serpapi returned HTTP %s; falling back to built-in search.", resp.status_code)
                return []
            rows = (resp.json() or {}).get("organic_results") or []
            return [
                SearchHit(
                    title=_clean_text(str(r.get("title") or ""), 140),
                    url=str(r["link"]).strip(),
                    snippet=re.sub(r"\s+", " ", _clean_text(str(r.get("snippet") or ""), MAX_SNIPPET_CHARS)),
                    published=str(r.get("date") or "")[:16],
                    source="serpapi",
                )
                for r in rows[:limit]
                if isinstance(r, dict) and str(r.get("link") or "").startswith(("http://", "https://"))
            ]
    except (httpx.HTTPError, ValueError) as exc:
        log.warning(
            "Provider %s search failed (%s); falling back to built-in search.",
            prov,
            _redact(str(exc)),
        )
    finally:
        if own:
            http.close()
    return []


class ScraperAdapter(Protocol):
    name: str

    def fetch_page(self, url: str) -> ScrapedPage: ...


class SearchAdapter(Protocol):
    name: str

    def search_signals(self, domain: str, company_name: str) -> list[str]: ...


class _EcosystemScraperAdapter:
    def __init__(
        self,
        name: ScraperProviderName,
        settings: Settings,
        fallback: Optional[Scraper] = None,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.name = name
        self.settings = settings
        self.fallback = fallback or Scraper(settings)
        self.client = client

    def fetch_page(self, url: str) -> ScrapedPage:
        try:
            res = scrape_via_provider(
                url,
                self.name,
                firecrawl_api_key=self.settings.firecrawl_api_key,
                jina_api_key=self.settings.jina_api_key,
                client=self.client,
                timeout=self.settings.http_timeout,
            )
        except (UnsafeURLError, ValueError) as exc:
            raise ScrapeError(f"{url}: {exc}", permanent=True) from exc
        if res is None:
            return self.fallback.fetch(url)
        mailtos = sorted({m.lower() for m in _MAILTO_RE.findall(res.markdown)})
        boards = find_boards(board_urls_in(res.markdown))
        return ScrapedPage(
            url=res.url,
            domain=domain_of(res.url),
            title=res.title or domain_of(res.url),
            meta={},
            text=res.markdown,
            mailtos=mailtos,
            pages=[res.url],
            truncated=len(res.markdown) >= MAX_SCRAPE_CHARS,
            job_boards=boards,
        )


class _EcosystemSearchAdapter:
    def __init__(
        self,
        name: SearchProviderName,
        settings: Settings,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.name = name
        self.settings = settings
        self.client = client

    def search_signals(self, domain: str, company_name: str) -> list[str]:
        if self.name in ("default", "hn"):
            return []
        query = f'"{domain}" OR "{company_name}" engineering changelog funding'
        hits = search_via_provider(
            query,
            self.name,
            tavily_api_key=self.settings.tavily_api_key,
            serpapi_api_key=self.settings.serpapi_api_key,
            client=self.client,
            timeout=min(self.settings.http_timeout, 10.0),
        )
        return [h.as_bullet() for h in hits]


def build_scraper_adapter(
    name: str,
    settings: Settings,
    fallback: Optional[Scraper] = None,
    client: Optional[httpx.Client] = None,
) -> ScraperAdapter:
    """Construct a validated `ScraperAdapter` with automatic zero-key fallback to `Scraper`."""
    prov = validate_scraper_provider(name)
    return _EcosystemScraperAdapter(prov, settings, fallback=fallback, client=client)


def build_search_adapter(
    name: str,
    settings: Settings,
    client: Optional[httpx.Client] = None,
) -> SearchAdapter:
    """Construct a validated `SearchAdapter` (`default`/`hn` return `[]` so built-in HN+RSS runs)."""
    prov = validate_search_provider(name)
    return _EcosystemSearchAdapter(prov, settings, client=client)
