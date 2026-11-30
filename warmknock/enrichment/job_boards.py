"""Public ATS job-board discovery and internship role inspection (Greenhouse, Lever, Ashby)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Iterable, Optional
from urllib.parse import parse_qs, urlparse

import httpx

log = logging.getLogger(__name__)

_ATS_BY_HOSTNAME = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
}

_PUBLIC_BOARD_ENDPOINTS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
    "lever": "https://api.lever.co/v0/postings/{token}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}",
}

_INLINE_BOARD_URL_RE = re.compile(
    r"https?://(?:(?:boards|job-boards)\.greenhouse\.io|jobs\.lever\.co|jobs\.ashbyhq\.com)/[^\s\"'<>]+"
)
_SLUG_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_RESERVED_SEGMENTS = {"api", "embed", "jobs", "v0", "v1"}

_INTERN = re.compile(r"\b(?:intern(?:ship)?s?|new[ -]grad(?:uate)?s?|co-?op)\b", re.I)
_ENG_DISCIPLINE_RE = re.compile(
    r"\b(?:software|engineer(?:ing)?|developer|back-?end|full[ -]?stack|platform|infrastructure|"
    r"ai|ml|machine\s+learning|data|scientist|deployment|forward[ -]deployed|devops|security|systems?)\b",
    re.I,
)
_PRIORITY_TRACK_RE = re.compile(
    r"\b(?:back-?end|ai|ml|machine\s+learning|platform|infrastructure|data|python)\b",
    re.I,
)


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


@dataclass(frozen=True)
class Board:
    """Identifier for a company's public ATS job board."""

    ats: str
    token: str

    @property
    def label(self) -> str:
        return f"{self.ats}:{self.token}"


@dataclass(frozen=True)
class Role:
    """Open internship or early-career posting read from a public ATS API."""

    title: str
    url: str
    board: str
    posted: Optional[date] = None


@dataclass
class BoardCheck:
    """Aggregated internship roles and non-fatal fetch diagnostics across inspected boards."""

    roles: list[Role] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def engineering_roles(self) -> list[Role]:
        return [role for role in self.roles if _ENG_DISCIPLINE_RE.search(role.title)]

    @staticmethod
    def recent(roles: list[Role], max_age_days: int = 0, today: Optional[date] = None) -> list[Role]:
        if max_age_days <= 0:
            return list(roles)
        ref_date = today or _utc_today()
        return [
            role
            for role in roles
            if role.posted is None or (ref_date - role.posted).days <= max_age_days
        ]

    def best_role(self, max_age_days: int = 0, today: Optional[date] = None) -> Optional[Role]:
        eligible = self.recent(self.engineering_roles(), max_age_days, today)
        if not eligible:
            return None
        eligible.sort(
            key=lambda item: (
                0 if _PRIORITY_TRACK_RE.search(item.title) else 1,
                -(item.posted.toordinal() if item.posted else 0),
            )
        )
        return eligible[0]


def board_urls_in(raw_html: str) -> list[str]:
    """Extract Greenhouse, Lever, and Ashby URLs from raw HTML or embedded JSON strings."""
    unescaped = (raw_html or "").replace("\\/", "/")
    return _INLINE_BOARD_URL_RE.findall(unescaped)


def find_boards(urls: Iterable[str]) -> list[Board]:
    """Parse and deduplicate supported ATS `Board` descriptors from candidate URLs."""
    discovered: list[Board] = []
    seen: set[Board] = set()

    for raw_url in urls:
        try:
            parsed = urlparse(str(raw_url).strip())
        except ValueError:
            continue
        provider = _ATS_BY_HOSTNAME.get((parsed.hostname or "").lower())
        if provider is None:
            continue

        query_for = (parse_qs(parsed.query).get("for") or [""])[0].strip()
        slug = query_for
        if not slug:
            segments = [seg for seg in parsed.path.split("/") if seg]
            slug = segments[0] if segments else ""

        if not slug or slug.lower() in _RESERVED_SEGMENTS or not _SLUG_TOKEN_RE.match(slug):
            continue

        board = Board(ats=provider, token=slug)
        if board not in seen:
            seen.add(board)
            discovered.append(board)
    return discovered


def _parse_posted_date(raw_value: object) -> Optional[date]:
    try:
        if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool) and raw_value > 0:
            return datetime.fromtimestamp(raw_value / 1000.0, tz=timezone.utc).date()
        if isinstance(raw_value, str) and len(raw_value) >= 10:
            return date.fromisoformat(raw_value[:10])
    except (ValueError, OverflowError, OSError):
        return None
    return None


def _matches_intern_level(title: str, *metadata_flags: object) -> bool:
    if _INTERN.search(title or ""):
        return True
    return any(str(flag or "").strip().lower() in {"intern", "internship"} for flag in metadata_flags)


def _roles_from(board: Board, payload: object) -> list[Role]:
    extracted: list[Role] = []
    if board.ats == "lever":
        items = payload if isinstance(payload, list) else []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("text") or "").strip()
            categories = entry.get("categories")
            commitment = categories.get("commitment") if isinstance(categories, dict) else ""
            if title and _matches_intern_level(title, commitment):
                extracted.append(
                    Role(
                        title=title,
                        url=str(entry.get("hostedUrl") or ""),
                        board=board.label,
                        posted=_parse_posted_date(entry.get("createdAt")),
                    )
                )
        return extracted

    job_list = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(job_list, list):
        return extracted

    for entry in job_list:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title") or "").strip()
        if not title:
            continue
        if board.ats == "ashby":
            if entry.get("isListed") is False:
                continue
            apply_link = entry.get("jobUrl")
            flags: tuple[object, ...] = (entry.get("employmentType"),)
            published_raw = entry.get("publishedAt")
        else:
            apply_link = entry.get("absolute_url")
            flags = ()
            published_raw = entry.get("first_published")

        if _matches_intern_level(title, *flags):
            extracted.append(
                Role(
                    title=title,
                    url=str(apply_link or ""),
                    board=board.label,
                    posted=_parse_posted_date(published_raw),
                )
            )
    return extracted


class JobBoardChecker:
    """Query public Greenhouse, Lever, and Ashby JSON endpoints without raising on HTTP errors."""

    def __init__(self, timeout: float = 15.0, client: Optional[httpx.Client] = None) -> None:
        self.client = client or httpx.Client(timeout=timeout, follow_redirects=True)

    def check(self, boards: Iterable[Board]) -> BoardCheck:
        outcome = BoardCheck()
        for board in boards:
            endpoint = _PUBLIC_BOARD_ENDPOINTS.get(board.ats)
            if not endpoint:
                outcome.problems.append(f"{board.label} unsupported")
                continue
            try:
                resp = self.client.get(endpoint.format(token=board.token))
            except httpx.TimeoutException:
                outcome.problems.append(f"{board.label} timeout")
                continue
            except httpx.HTTPError as exc:
                outcome.problems.append(f"{board.label} unreachable")
                log.debug("ATS board %s request failed: %s", board.label, exc)
                continue

            if resp.status_code == 404:
                outcome.problems.append(f"{board.label} not_found")
                continue
            if resp.status_code >= 400:
                outcome.problems.append(f"{board.label} http_{resp.status_code}")
                continue

            try:
                body = resp.json()
            except ValueError:
                outcome.problems.append(f"{board.label} bad_json")
                continue

            outcome.roles.extend(_roles_from(board, body))
        return outcome
