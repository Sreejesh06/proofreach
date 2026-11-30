"""Founder contact email resolution with tiered confidence scoring.

Resolution order:
1. `verified` (`apollo`): Apollo people match endpoint when `APOLLO_API_KEY` is configured.
2. `on site` (`mailto`): founder-matching personal mailbox discovered on company pages.
3. `pattern from site` (`heuristic`): founder name formatted to match observed site mailboxes + MX check.
4. `on site` (`mailto`): another personal mailbox published on the company domain.
5. `generic` (`mailto`): team inbox (`founders@`, `hello@`, `team@`) published on the company domain.
6. `guess` (`heuristic`): `{first}@domain` when MX records exist (drafted only if `ALLOW_GUESSED_EMAILS` is enabled).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, Optional

import dns.exception
import dns.resolver
import httpx

from warmknock.config import Settings

log = logging.getLogger(__name__)

APOLLO_URL = "https://api.apollo.io/v1/people/match"
Source = Literal["apollo", "mailto", "heuristic"]
GUESS = "guess"

_EMAIL_FULL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.I)

_GENERIC_INBOX_NAMES = {
    "ask",
    "connect",
    "contact",
    "founder",
    "founders",
    "hello",
    "hey",
    "hi",
    "humans",
    "info",
    "reach",
    "team",
}

_ROLE_SUBSTRINGS = (
    "abuse",
    "billing",
    "careers",
    "complaint",
    "compliance",
    "customer",
    "donotreply",
    "enquir",
    "feedback",
    "grievance",
    "inquir",
    "invoice",
    "legal",
    "marketing",
    "no-reply",
    "nodal",
    "noreply",
    "payment",
    "postmaster",
    "press",
    "privacy",
    "refund",
    "security",
    "service",
    "support",
    "webmaster",
)

_ROLE_WHOLE_NAMES = {
    "accounts",
    "admin",
    "bd",
    "care",
    "career",
    "help",
    "hr",
    "investors",
    "ir",
    "jobs",
    "kyc",
    "media",
    "ops",
    "partners",
    "partnerships",
    "pr",
    "providers",
    "recruiting",
    "sales",
    "talent",
}


def is_role_inbox(local_part: str) -> bool:
    """Return True when `local_part` belongs to a support, billing, legal, or Automated role mailbox."""
    normalized = (local_part or "").strip().lower()
    if not normalized:
        return True
    if normalized in _ROLE_WHOLE_NAMES:
        return True
    return any(token in normalized for token in _ROLE_SUBSTRINGS)


def _belongs_to_company_domain(address: str, domain: str) -> bool:
    """Verify `address` is a single syntactically valid mailbox hosted on `domain` or a subdomain."""
    candidate = (address or "").strip()
    target = (domain or "").strip().lower()
    if not target or not _EMAIL_FULL_RE.fullmatch(candidate):
        return False
    mailbox_host = candidate.rsplit("@", 1)[1].lower()
    return mailbox_host == target or mailbox_host.endswith("." + target)


def _ascii_token(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", decomposed.lower())


def has_mx(domain: str, timeout: float = 5.0) -> bool:
    """Return True if DNS MX records resolve for `domain` within `timeout` seconds."""
    try:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout
        answers = resolver.resolve(domain, "MX")
        return len(answers) > 0
    except (dns.exception.DNSException, OSError):
        return False


@dataclass(frozen=True)
class EmailResult:
    """Resolved contact email paired with provenance and confidence tier."""

    email: str
    source: Source
    confidence: str

    @property
    def is_guess(self) -> bool:
        return self.confidence == GUESS


class EmailFinder:
    """Resolve founder or team contact emails using Apollo (optional), scraped mailtos, and MX checks."""

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.http_timeout)
        self.apollo_enabled = bool(settings.apollo_api_key)

    def _lookup_apollo(
        self,
        domain: str,
        company: str,
        first_name: str,
        last_name: Optional[str],
    ) -> Optional[EmailResult]:
        if not self.apollo_enabled:
            return None
        body = {
            "first_name": first_name,
            "last_name": last_name or "",
            "domain": domain,
            "organization_name": company,
            "reveal_personal_emails": False,
        }
        try:
            response = self.client.post(
                APOLLO_URL,
                json=body,
                headers={
                    "X-Api-Key": self.settings.apollo_api_key,
                    "Cache-Control": "no-cache",
                },
            )
            if response.status_code in (401, 403):
                self.apollo_enabled = False
                log.warning(
                    "Disabling Apollo people lookups for this session (HTTP %s): %s",
                    response.status_code,
                    response.text[:160],
                )
                return None
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Apollo contact lookup failed: %s", exc)
            return None

        person = (payload.get("person") if isinstance(payload, dict) else None) or {}
        if not isinstance(person, dict):
            return None
        resolved = str(person.get("email") or "").strip().lower()
        if not resolved or "@" not in resolved or "email_not_unlocked" in resolved:
            return None
        status = str(person.get("email_status") or "unknown")
        tier = "verified" if status == "verified" else f"apollo:{status}"
        return EmailResult(email=resolved, source="apollo", confidence=tier)

    @staticmethod
    def _partition_domain_mailboxes(domain: str, candidates: list[str]) -> tuple[list[str], list[str]]:
        personal_boxes: list[str] = []
        generic_boxes: list[str] = []
        for raw_addr in candidates:
            addr = raw_addr.strip().lower()
            if not _belongs_to_company_domain(addr, domain):
                continue
            local_part = addr.split("@", 1)[0]
            if is_role_inbox(local_part):
                continue
            if local_part in _GENERIC_INBOX_NAMES:
                generic_boxes.append(addr)
            else:
                personal_boxes.append(addr)
        return personal_boxes, generic_boxes

    @staticmethod
    def _infer_naming_scheme(personal_mailboxes: list[str]) -> Optional[str]:
        locals_only = [addr.split("@", 1)[0] for addr in personal_mailboxes]
        if any(re.fullmatch(r"[a-z]+\.[a-z]+", lp) for lp in locals_only):
            return "first.last"
        if any(re.fullmatch(r"[a-z]+_[a-z]+", lp) for lp in locals_only):
            return "first_last"
        if any(re.fullmatch(r"[a-z]{2,}", lp) for lp in locals_only):
            return "first"
        return None

    def find(
        self,
        domain: str,
        company: str,
        first: Optional[str],
        last: Optional[str],
        mailtos: list[str],
    ) -> Optional[EmailResult]:
        """Return the highest-confidence reachable mailbox for `domain`, or `None`."""
        clean_first = _ascii_token(first or "")
        clean_last = _ascii_token(last or "")

        if first:
            apollo_hit = self._lookup_apollo(domain, company, first, last)
            if apollo_hit is not None:
                return apollo_hit

        personal_list, generic_list = self._partition_domain_mailboxes(domain, mailtos)

        if clean_first:
            for candidate in personal_list + generic_list:
                if clean_first in _ascii_token(candidate.split("@", 1)[0]):
                    return EmailResult(email=candidate, source="mailto", confidence="on site")

        scheme = self._infer_naming_scheme(personal_list)
        if clean_first and scheme and (scheme == "first" or clean_last) and has_mx(domain):
            if scheme == "first":
                local_guess = clean_first
            elif scheme == "first.last":
                local_guess = f"{clean_first}.{clean_last}"
            else:
                local_guess = f"{clean_first}_{clean_last}"
            return EmailResult(
                email=f"{local_guess}@{domain}",
                source="heuristic",
                confidence="pattern from site",
            )

        if personal_list:
            return EmailResult(email=personal_list[0], source="mailto", confidence="on site")
        if generic_list:
            return EmailResult(email=generic_list[0], source="mailto", confidence="generic")
        if clean_first and has_mx(domain):
            return EmailResult(email=f"{clean_first}@{domain}", source="heuristic", confidence=GUESS)
        return None
