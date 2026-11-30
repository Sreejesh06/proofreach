"""Read-only parsers for job-alert emails delivered to a user's Gmail inbox.

Supports alert digests from Internshala, LinkedIn, and Naukri, stripping per-recipient
tracking parameters from outbound apply links before storing or reporting openings.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup

from warmknock.enrichment.job_boards import _INTERN

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AlertJob:
    """Single job or internship opening extracted from an inbox alert email."""

    portal: str
    company: str
    role: str
    apply_url: str
    location: str = ""


@dataclass(frozen=True)
class AlertMessage:
    """Sender address and decoded HTML body for a candidate job-alert message."""

    sender: str
    html: str


_NAUKRI_LISTING_SELECTOR = 'a[href*="naukri.com/jd/job-listings-"]'
_LINKEDIN_VIEW_RE = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)", re.I)
_INTERNSHALA_PATH_RE = re.compile(r"internshala\.com/(?:internship|job)/detail/[^\s\"'<>]+", re.I)
_CTA_BUTTON_LABELS = {"view details", "apply now", "view internship", "know more"}
_COMPENSATION_NOISE_RE = re.compile(r"₹|\bstipend\b|\bmonth|\bweek|\bapply\s+by\b", re.I)


def _strip_url_query(raw_url: str) -> str:
    """Remove query parameters and fragments so session/tracking tokens are never persisted."""
    parts = urlsplit(raw_url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def parse_naukri(html_body: str) -> list[AlertJob]:
    """Extract job cards from Naukri alert HTML."""
    results: list[AlertJob] = []
    soup = BeautifulSoup(html_body or "", "html.parser")
    for anchor in soup.select(_NAUKRI_LISTING_SELECTOR):
        if anchor.find("table"):
            continue
        card_table = anchor.find_parent("table")
        role_title = anchor.get_text(" ", strip=True)
        card_lines = list(card_table.stripped_strings) if card_table else []
        if not role_title or len(card_lines) < 2:
            continue
        loc_node = card_table.select_one("td.cart_subheading") if card_table else None
        location = loc_node.get_text(" ", strip=True) if loc_node else ""
        results.append(
            AlertJob(
                portal="Naukri",
                company=card_lines[1],
                role=role_title,
                apply_url=_strip_url_query(str(anchor["href"])),
                location=location,
            )
        )
    return results


def parse_linkedin(html_body: str) -> list[AlertJob]:
    """Extract job cards from LinkedIn alert HTML and canonicalize `/jobs/view/<id>/` URLs."""
    results: list[AlertJob] = []
    seen_ids: set[str] = set()
    soup = BeautifulSoup(html_body or "", "html.parser")
    for anchor in soup.find_all("a", href=_LINKEDIN_VIEW_RE):
        href = str(anchor.get("href") or "")
        match = _LINKEDIN_VIEW_RE.search(href)
        if not match:
            continue
        job_id = match.group(1)
        if job_id in seen_ids:
            continue
        role_title = anchor.get_text(" ", strip=True)
        card_table = anchor.find_parent("table")
        card_lines = list(card_table.stripped_strings) if card_table else []
        if not role_title or len(card_lines) != 2 or card_lines[0] != role_title or "·" not in card_lines[1]:
            continue
        company_part, _, location_part = card_lines[1].partition("·")
        company_name = company_part.strip()
        if not company_name:
            continue
        seen_ids.add(job_id)
        results.append(
            AlertJob(
                portal="LinkedIn",
                company=company_name,
                role=role_title,
                apply_url=f"https://www.linkedin.com/jobs/view/{job_id}/",
                location=location_part.strip(),
            )
        )
    return results


def parse_internshala(html_body: str) -> list[AlertJob]:
    """Extract internship and job cards from Internshala alert emails."""
    results: list[AlertJob] = []
    seen_urls: set[str] = set()
    soup = BeautifulSoup(html_body or "", "html.parser")

    for anchor in soup.find_all("a", href=_INTERNSHALA_PATH_RE):
        if anchor.find("table"):
            continue
        role_title = anchor.get_text(" ", strip=True)
        if not role_title or role_title.lower() in _CTA_BUTTON_LABELS:
            continue

        canonical = _strip_url_query(str(anchor.get("href") or ""))
        if not canonical.startswith(("http://", "https://")):
            canonical = "https://" + canonical.lstrip("/")
        if canonical in seen_urls:
            continue

        wrapper = anchor.find_parent(["table", "div", "tr", "li"])
        company_name = ""
        location_text = ""
        if wrapper is not None:
            comp_tag = wrapper.select_one(".company_name, .company-name, [data-company], p.company")
            loc_tag = wrapper.select_one(".location, .locations, [data-location], span.location")
            if comp_tag:
                company_name = comp_tag.get_text(" ", strip=True)
            if loc_tag:
                location_text = loc_tag.get_text(" ", strip=True)

            if not company_name or not location_text:
                tokens = [
                    seg.strip()
                    for seg in wrapper.stripped_strings
                    if seg.strip()
                    and seg.strip() != role_title
                    and seg.strip().lower() not in (_CTA_BUTTON_LABELS | {"actively hiring"})
                ]
                if not company_name and tokens:
                    company_name = tokens[0]
                if not location_text and len(tokens) >= 2:
                    for candidate in tokens[1:]:
                        if not _COMPENSATION_NOISE_RE.search(candidate):
                            location_text = candidate
                            break

        if not company_name:
            continue
        if re.search(r"\bwork\s+from\s+home\b", location_text, re.I):
            location_text = "Remote"
        location_text = re.sub(r"^location\s*:\s*", "", location_text, flags=re.I).strip()

        seen_urls.add(canonical)
        results.append(
            AlertJob(
                portal="Internshala",
                company=company_name,
                role=role_title,
                apply_url=canonical,
                location=location_text,
            )
        )
    return results


PARSERS: dict[str, Callable[[str], list[AlertJob]]] = {
    "naukrialerts@naukri.com": parse_naukri,
    "jobs-noreply@linkedin.com": parse_linkedin,
    "student@internshala.com": parse_internshala,
    "noreply@internshala.com": parse_internshala,
    "alerts@internshala.com": parse_internshala,
}


def gmail_query(days: int) -> str:
    """Build a Gmail search query matching supported job-alert senders within `days`."""
    senders = " OR ".join(PARSERS)
    return f"from:({senders}) newer_than:{max(days, 1)}d"


def is_internship(title: str) -> bool:
    """Return True when `title` names an internship, co-op, or new-grad opening."""
    return bool(_INTERN.search(title or ""))


def jobs_in(messages: Iterable[AlertMessage], *, internships_only: bool = True) -> list[AlertJob]:
    """Parse supported alert messages, deduplicating by `apply_url` and optionally filtering internships."""
    seen_apply_urls: set[str] = set()
    collected: list[AlertJob] = []

    for msg in messages:
        handler = PARSERS.get((msg.sender or "").strip().lower())
        if handler is None:
            continue
        try:
            parsed_jobs = handler(msg.html)
        except Exception as exc:
            log.warning("Failed to parse job alert from %s: %s", msg.sender, exc)
            continue

        for item in parsed_jobs:
            if item.apply_url in seen_apply_urls:
                continue
            if internships_only and not is_internship(item.role):
                continue
            seen_apply_urls.add(item.apply_url)
            collected.append(item)

    return collected
