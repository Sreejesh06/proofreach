"""Discover remote engineering leads from Hacker News 'Who is hiring?' threads via Algolia."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from warmknock.config import Settings
from warmknock.sourcing.base import BaseSourcingProvider, Lead
from warmknock.utils import is_company_host, strip_markdown

log = logging.getLogger(__name__)

API = "https://hn.algolia.com/api/v1/search_by_date"
SEARCH_QUERIES: tuple[str, ...] = (
    "remote python",
    "remote backend",
    "remote intern",
    "remote AI",
)

_REMOTE_TOKEN_RE = re.compile(r"\bremote\b", re.I)
_ENG_TRACK_RE = re.compile(
    r"\b(?:back-?end|python|django|fastapi|intern(?:ship)?s?|forward[- ]deployed|systems?\s+engineer)\b",
    re.I,
)
_ML_TRACK_RE = re.compile(r"\b(?:ai|ml|llms?|agentic)\b", re.I)


def parse_job_comment(comment_html: str) -> Optional[Lead]:
    """Convert an Algolia HN job comment HTML snippet into a `Lead` when it matches remote engineering."""
    if not comment_html:
        return None
    soup = BeautifulSoup(comment_html, "html.parser")
    plain_text = soup.get_text("\n").strip()
    if not plain_text or not _REMOTE_TOKEN_RE.search(plain_text):
        return None
    if not (_ENG_TRACK_RE.search(plain_text) or _ML_TRACK_RE.search(plain_text)):
        return None

    company_url: Optional[str] = None
    for anchor in soup.find_all("a", href=True):
        candidate = str(anchor["href"]).strip()
        hostname = urlparse(candidate).hostname or ""
        if candidate.startswith(("http://", "https://")) and is_company_host(hostname):
            company_url = candidate
            break
    if not company_url:
        return None

    first_line = plain_text.splitlines()[0]
    company_hint = strip_markdown(first_line.split("|")[0])[:80] or None
    return Lead(
        url=company_url,
        source="hacker_news",
        name_hint=company_hint,
        context=strip_markdown(plain_text)[:500],
        regions=("Remote",),
    )


class HackerNewsProvider(BaseSourcingProvider):
    """Stream remote software/AI leads from recent monthly 'Ask HN: Who is hiring?' threads."""

    name = "hacker_news"

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.http_timeout)

    def _query_algolia(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            response = self.client.get(API, params=params)
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("HN Algolia search failed: %s", exc)
            return []
        hits = body.get("hits") if isinstance(body, dict) else None
        return [item for item in hits if isinstance(item, dict)] if isinstance(hits, list) else []

    def _recent_hiring_stories(self, max_threads: int = 2) -> list[str]:
        stories = self._query_algolia(
            {
                "tags": "story,author_whoishiring",
                "query": "Ask HN: Who is hiring?",
                "hitsPerPage": 10,
            }
        )
        thread_ids: list[str] = []
        for story in stories:
            title = str(story.get("title") or "")
            oid = str(story.get("objectID") or "")
            if oid and title.startswith("Ask HN: Who is hiring?"):
                thread_ids.append(oid)
                if len(thread_ids) >= max_threads:
                    break
        return thread_ids

    def iter_leads(self) -> Iterator[Lead]:
        min_timestamp = int(time.time()) - self.settings.hn_lookback_days * 86_400
        visited_comments: set[str] = set()
        visited_urls: set[str] = set()

        for thread_id in self._recent_hiring_stories():
            for phrase in SEARCH_QUERIES:
                comments = self._query_algolia(
                    {
                        "tags": f"comment,story_{thread_id}",
                        "query": phrase,
                        "numericFilters": f"created_at_i>{min_timestamp}",
                        "hitsPerPage": 100,
                    }
                )
                for row in comments:
                    comment_id = str(row.get("objectID") or "")
                    if not comment_id or comment_id in visited_comments:
                        continue
                    if str(row.get("parent_id") or "") != thread_id:
                        continue
                    visited_comments.add(comment_id)
                    lead = parse_job_comment(str(row.get("comment_text") or ""))
                    if lead and lead.url not in visited_urls:
                        visited_urls.add(lead.url)
                        yield lead
