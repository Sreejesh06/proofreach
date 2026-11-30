"""Optional company headcount and funding enrichment via Apollo's organization endpoint."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import httpx

log = logging.getLogger(__name__)

ENRICH_URL = "https://api.apollo.io/api/v1/organizations/enrich"


@dataclass(frozen=True)
class CompanyFacts:
    """Headcount and funding metadata returned for a company domain."""

    employees: Optional[int] = None
    funding_stage: str = ""
    total_funding: str = ""
    founded_year: Optional[int] = None

    def summary(self) -> str:
        """Render a compact human-readable label such as `'Seed, ~12 people'`, or `''`."""
        segments: list[str] = []
        if self.funding_stage:
            segments.append(self.funding_stage)
        if self.employees:
            segments.append(f"~{self.employees} people")
        return ", ".join(segments)


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:160]
    if isinstance(payload, dict):
        return str(payload.get("error") or payload)[:160]
    return str(payload)[:160]


class CompanyFactsClient:
    """Fetch organization headcount and stage by domain when `APOLLO_API_KEY` is provided."""

    def __init__(self, api_key: str, timeout: float = 15.0, client: Optional[httpx.Client] = None) -> None:
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=timeout)
        self.enabled = bool(api_key)

    def lookup(self, domain: str) -> Optional[CompanyFacts]:
        if not self.enabled:
            return None
        try:
            response = self.client.get(
                ENRICH_URL,
                params={"domain": domain},
                headers={"X-Api-Key": self.api_key, "Cache-Control": "no-cache"},
            )
        except httpx.HTTPError as exc:
            log.debug("Organization enrichment failed for %s: %s", domain, exc)
            return None

        if response.status_code in (401, 403):
            self.enabled = False
            log.warning(
                "Disabling Apollo organization enrichment for this session (HTTP %s): %s",
                response.status_code,
                _extract_error_detail(response),
            )
            return None

        if response.status_code != 200:
            log.debug("Organization enrichment for %s returned HTTP %s", domain, response.status_code)
            return None

        try:
            body = response.json()
        except ValueError:
            return None

        org = body.get("organization") if isinstance(body, dict) else None
        if not isinstance(org, dict) or not org:
            return None

        raw_headcount = org.get("estimated_num_employees")
        raw_founded = org.get("founded_year")
        employees = (
            raw_headcount
            if isinstance(raw_headcount, int) and not isinstance(raw_headcount, bool) and raw_headcount > 0
            else None
        )
        founded_year = (
            raw_founded
            if isinstance(raw_founded, int) and not isinstance(raw_founded, bool)
            else None
        )
        return CompanyFacts(
            employees=employees,
            funding_stage=str(org.get("latest_funding_stage") or ""),
            total_funding=str(org.get("total_funding_printed") or ""),
            founded_year=founded_year,
        )
