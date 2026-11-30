"""Discover newly launched YC startups from Hacker News 'Launch HN' submissions."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

import httpx

from warmknock.config import Settings
from warmknock.sourcing.base import BaseSourcingProvider, Lead
from warmknock.utils import is_company_host, strip_markdown

log = logging.getLogger(__name__)

API = "https://hn.algolia.com/api/v1/search_by_date"
MAX_PAGES = 3
_LAUNCH_TITLE_RE = re.compile(r"^Launch HN:\s*(.+?)\s*\(YC\b", re.I)


def parse_launch(hit: dict[str, Any]) -> Optional[Lead]:
    """Build a `Lead` from an Algolia `launch_hn` story when it points to a company domain."""
    target_url = str(hit.get("url") or "").strip()
    hostname = urlparse(target_url).hostname or ""
    if not target_url.startswith(("http://", "https://")) or not is_company_host(hostname):
        return None

    clean_title = strip_markdown(str(hit.get("title") or ""))
    title_match = _LAUNCH_TITLE_RE.match(clean_title)
    company_hint = title_match.group(1).strip() if title_match else None
    return Lead(
        url=target_url,
        source="launchhn",
        name_hint=company_hint or None,
        context=clean_title[:300],
    )


class LaunchHNProvider(BaseSourcingProvider):
    """Stream recent 'Launch HN' startup websites via the Algolia HN search API."""

    name = "launchhn"

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.http_timeout)

    def iter_leads(self) -> Iterator[Lead]:
        min_created = int(time.time()) - self.settings.launchhn_lookback_days * 86_400
        seen_urls: set[str] = set()

        for page_idx in range(MAX_PAGES):
            try:
                response = self.client.get(
                    API,
                    params={
                        "tags": "launch_hn",
                        "numericFilters": f"created_at_i>{min_created}",
                        "hitsPerPage": 100,
                        "page": page_idx,
                    },
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Launch HN feed request failed: %s", exc)
                return

            if not isinstance(payload, dict):
                return

            for story in payload.get("hits") or []:
                if not isinstance(story, dict):
                    continue
                lead = parse_launch(story)
                if lead and lead.url not in seen_urls:
                    seen_urls.add(lead.url)
                    yield lead

            total_pages = int(payload.get("nbPages") or 0)
            if page_idx + 1 >= total_pages:
                return
