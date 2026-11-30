"""Best-effort startup lead discovery from Product Hunt's public Atom feed."""

from __future__ import annotations

import logging
from typing import Iterator, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import feedparser
import httpx
from bs4 import BeautifulSoup

from warmknock.config import Settings
from warmknock.sourcing.base import BaseSourcingProvider, Lead
from warmknock.utils import strip_markdown

log = logging.getLogger(__name__)

FEED_URL = "https://www.producthunt.com/feed"
_TRACKING_PARAM_PREFIXES = ("utm_", "ref")


def _clean_outbound_url(raw_url: str) -> str:
    """Remove marketing query parameters (`utm_*`, `ref*`) and URL fragments."""
    parts = urlparse(raw_url)
    kept_params = [
        (key, val)
        for key, val in parse_qsl(parts.query)
        if not key.lower().startswith(_TRACKING_PARAM_PREFIXES)
    ]
    return urlunparse(parts._replace(query=urlencode(kept_params), fragment=""))


class ProductHuntProvider(BaseSourcingProvider):
    """Discover launched products from Product Hunt's Atom feed and resolve external domains."""

    name = "product_hunt"

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(
            timeout=settings.http_timeout,
            follow_redirects=True,
            headers={
                "User-Agent": settings.user_agent,
                "Accept-Language": "en-US,en;q=0.9",
            },
        )

    def _resolve_external_site(self, post_url: str) -> Optional[str]:
        if not post_url:
            return None
        try:
            post_resp = self.client.get(post_url)
            post_resp.raise_for_status()
            soup = BeautifulSoup(post_resp.text, "html.parser")
            for anchor in soup.find_all("a", href=True):
                href = str(anchor["href"])
                if "/r/" not in href:
                    continue
                hop_target = post_resp.url.join(href)
                if "producthunt.com" not in (urlparse(str(hop_target)).netloc or ""):
                    continue
                resolved = self.client.get(hop_target)
                dest_host = resolved.url.host or ""
                if dest_host and "producthunt.com" not in dest_host:
                    return _clean_outbound_url(str(resolved.url))
        except httpx.HTTPError as exc:
            log.debug("Product Hunt outbound redirect failed for %s: %s", post_url, exc)
        return None

    def iter_leads(self) -> Iterator[Lead]:
        try:
            feed_resp = self.client.get(FEED_URL)
            feed_resp.raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("Product Hunt Atom feed unavailable: %s", exc)
            return

        parsed_feed = feedparser.parse(feed_resp.content)
        for item in parsed_feed.entries:
            site_url = self._resolve_external_site(str(item.get("link") or ""))
            if not site_url:
                continue
            summary_html = str(item.get("summary") or "")
            summary_text = BeautifulSoup(summary_html, "html.parser").get_text(" ")
            title_hint = strip_markdown(str(item.get("title") or ""))[:80] or None
            yield Lead(
                url=site_url,
                source=self.name,
                name_hint=title_hint,
                context=strip_markdown(summary_text)[:300],
            )
