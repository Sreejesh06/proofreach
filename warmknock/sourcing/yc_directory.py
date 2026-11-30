"""Startup lead discovery via the public Y Combinator hiring feed (`yc-oss/api`)."""

from __future__ import annotations

import html
import json
import logging
import re
from typing import Any, Iterator, Optional

import httpx

from warmknock.config import Settings
from warmknock.sourcing.base import BaseSourcingProvider, Lead, parse_preferences, region_rank
from warmknock.utils import strip_markdown

log = logging.getLogger(__name__)

API = "https://yc-oss.github.io/api/companies/hiring.json"
_DATA_PAGE_ATTR_RE = re.compile(r'data-page="([^"]+)"')


def parse_regions(raw: str) -> set[str]:
    """Parse comma-delimited region filters into a lowercase set."""
    return {part.strip().lower() for part in (raw or "").split(",") if part.strip()}


def _normalized_regions(entry: dict[str, Any]) -> set[str]:
    return {str(region).strip().lower() for region in (entry.get("regions") or []) if str(region).strip()}


def _supports_remote(entry: dict[str, Any]) -> bool:
    return any("remote" in label for label in _normalized_regions(entry))


def _fits_team_bound(entry: dict[str, Any], max_team_size: int) -> bool:
    headcount = entry.get("team_size")
    if isinstance(headcount, int) and not isinstance(headcount, bool):
        return headcount <= max_team_size
    return entry.get("stage") == "Early"


def select_companies(
    companies: list[dict[str, Any]],
    max_team_size: int,
    regions: Optional[set[str]] = None,
    prefer: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """Filter active hiring YC startups and rank by preferred regions, remote support, and recency."""
    eligible: list[dict[str, Any]] = []
    for row in companies:
        if row.get("status") != "Active" or not row.get("isHiring") or not row.get("website"):
            continue
        if regions and not (regions & _normalized_regions(row)):
            continue
        if not _fits_team_bound(row, max_team_size):
            continue
        eligible.append(row)

    eligible.sort(
        key=lambda row: (
            region_rank(row.get("regions") or [], prefer),
            0 if _supports_remote(row) else 1,
            -int(row.get("launched_at") or 0),
        )
    )
    return eligible


class YCDirectoryProvider(BaseSourcingProvider):
    """Discover hiring early-stage YC startups from the public JSON mirror."""

    name = "yc"

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=max(settings.http_timeout, 30.0))

    def iter_leads(self) -> Iterator[Lead]:
        try:
            response = self.client.get(API)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("YC hiring feed request failed: %s", exc)
            return

        if not isinstance(payload, list):
            return

        allowed_regions = parse_regions(self.settings.yc_regions)
        preferred_order = parse_preferences(self.settings.prefer_regions)
        catalog_regions = {label for item in payload if isinstance(item, dict) for label in _normalized_regions(item)}

        for env_key, requested in (("YC_REGIONS", allowed_regions), ("PREFER_REGIONS", set(preferred_order))):
            unmatched = requested - catalog_regions
            if unmatched:
                log.warning(
                    "%s contains region names absent from the YC feed: %s",
                    env_key,
                    ", ".join(sorted(unmatched)),
                )

        rows = [item for item in payload if isinstance(item, dict)]
        for company in select_companies(rows, self.settings.yc_max_team_size, allowed_regions, preferred_order):
            batch_tag = str(company.get("batch") or "YC")
            summary = str(company.get("one_liner") or "")
            clean_name = strip_markdown(str(company.get("name") or ""))[:80] or None
            yield Lead(
                url=str(company["website"]),
                source=self.name,
                name_hint=clean_name,
                context=strip_markdown(f"{batch_tag}: {summary}")[:300],
                regions=tuple(str(r) for r in (company.get("regions") or [])),
                founders_url=str(company.get("url") or "") or None,
            )


def yc_founders(page_url: str, client: httpx.Client) -> list[tuple[str, str]]:
    """Extract `(full_name, title)` pairs from a YC company profile page, ordering CEO entries first."""
    try:
        response = client.get(page_url)
        response.raise_for_status()
        attr_match = _DATA_PAGE_ATTR_RE.search(response.text)
        if not attr_match:
            return []
        embedded = json.loads(html.unescape(attr_match.group(1)))
        company_node = (embedded.get("props") or {}).get("company") or {}
        raw_founders = company_node.get("founders") or []
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        log.debug("Unable to parse YC founder metadata from %s: %s", page_url, exc)
        return []

    extracted: list[tuple[str, str]] = []
    for entry in raw_founders:
        if not isinstance(entry, dict):
            continue
        person_name = strip_markdown(str(entry.get("full_name") or "")).strip()
        role_title = str(entry.get("title") or "")
        if person_name:
            extracted.append((person_name, role_title))

    extracted.sort(key=lambda pair: 0 if "ceo" in pair[1].lower() else 1)
    return extracted
