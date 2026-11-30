"""Mailbox stage reconciliation for drafted outreach threads."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.errors import HeaderParseError
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime
from typing import Optional, Protocol

from warmknock.db import Database

log = logging.getLogger(__name__)

REPLY_HEADERS: list[str] = [
    "Date",
    "From",
    "Subject",
    "Auto-Submitted",
    "X-Autoreply",
    "X-Autorespond",
    "Precedence",
]

_BULK_PRECEDENCE = frozenset({"bulk", "list", "junk", "auto_reply"})
_REPLY_SUBJECT_RE = re.compile(r"^\s*re\s*:", re.IGNORECASE)


class Mailbox(Protocol):
    def draft_exists(self, draft_id: str) -> bool: ...
    def message_dates(self, query: str, limit: int = 5) -> list[datetime]: ...
    def message_headers(self, query: str, names: list[str], limit: int = 5) -> list[dict[str, str]]: ...


@dataclass(frozen=True)
class Change:
    """Represents a mailbox-detected stage transition for a tracked company."""

    domain: str
    company: str
    stage: str
    at: str
    who: str = ""


def _parse_header_datetime(raw_date: str) -> Optional[datetime]:
    if not raw_date:
        return None
    try:
        parsed = parsedate_to_datetime(raw_date)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _utc_iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _day_before(iso_timestamp: Optional[str]) -> str:
    """Format a Gmail `after:YYYY/MM/DD` date one day prior to avoid timezone boundary misses."""
    anchor = datetime.fromisoformat(iso_timestamp) if iso_timestamp else datetime.now(timezone.utc)
    return (anchor - timedelta(days=1)).strftime("%Y/%m/%d")


def _lowercase_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k.lower(): v for k, v in headers.items()}


def is_human_reply(headers: dict[str, str], domain: str) -> bool:
    """Return True when headers match a direct human reply from `domain` rather than bulk or auto-mail."""
    norm = _lowercase_headers(headers)
    sender_addr = parseaddr(norm.get("from", ""))[1].lower()
    sender_domain = sender_addr.rsplit("@", 1)[-1] if "@" in sender_addr else ""
    target = domain.lower().strip()
    if not (sender_domain == target or sender_domain.endswith(f".{target}")):
        return False
    if not _REPLY_SUBJECT_RE.match(norm.get("subject", "")):
        return False
    if norm.get("auto-submitted", "no").strip().lower() != "no":
        return False
    if norm.get("x-autoreply") or norm.get("x-autorespond"):
        return False
    precedence = norm.get("precedence", "").strip().lower()
    return precedence not in _BULK_PRECEDENCE


def _sender_name(headers: dict[str, str]) -> str:
    """Extract and MIME-decode the display name without leaking an email address."""
    norm = _lowercase_headers(headers)
    raw_name = parseaddr(norm.get("from", ""))[0]
    try:
        decoded = str(make_header(decode_header(raw_name)))
    except (HeaderParseError, ValueError, LookupError, UnicodeError):
        decoded = raw_name
    cleaned = " ".join(decoded.split()).strip('"')
    return "" if "@" in cleaned else cleaned


def _inspect_company_mailbox(
    row: object,
    recipient: str,
    current_stage: Optional[str],
    mailbox: Mailbox,
    can_read: bool,
) -> Optional[tuple[str, ...]]:
    r = row  # sqlite3.Row mapping
    effective_stage = current_stage

    if effective_stage is None:
        draft_id = r["draft_id"]  # type: ignore[index]
        if draft_id and mailbox.draft_exists(draft_id):
            return None
        if not can_read:
            return ("draft gone", _utc_iso(datetime.now(timezone.utc)))
        effective_stage = "draft gone"

    if effective_stage == "draft gone":
        if not can_read or not recipient:
            return None
        after_date = _day_before(r["updated_at"])  # type: ignore[index]
        sent_dates = mailbox.message_dates(f"in:sent to:{recipient} after:{after_date}")
        if not sent_dates:
            if current_stage is None:
                return ("draft gone", _utc_iso(datetime.now(timezone.utc)))
            return None
        return ("sent", _utc_iso(min(sent_dates)))

    if effective_stage == "sent" and can_read and recipient:
        after_sent = _day_before(r["sent_at"])  # type: ignore[index]
        bounces = mailbox.message_dates(f'from:mailer-daemon "{recipient}" after:{after_sent}')
        if bounces:
            return ("bounced", _utc_iso(min(bounces)))
        recipient_domain = recipient.rsplit("@", 1)[-1]
        candidates = mailbox.message_headers(
            f"from:{recipient_domain} after:{after_sent}",
            REPLY_HEADERS,
            limit=10,
        )
        matched_replies: list[tuple[datetime, str]] = []
        for hdrs in candidates:
            if not is_human_reply(hdrs, recipient_domain):
                continue
            norm = _lowercase_headers(hdrs)
            dt = _parse_header_datetime(norm.get("date", ""))
            if dt is not None:
                matched_replies.append((dt, _sender_name(hdrs)))
        if matched_replies:
            earliest_dt, sender_display = min(matched_replies, key=lambda item: item[0])
            return ("replied", _utc_iso(earliest_dt), sender_display)

    return None


def update_stages(db: Database, mailbox: Mailbox, can_read: bool) -> list[Change]:
    """Reconcile drafted companies against Gmail Drafts, Sent, and Inbox headers."""
    transitions: list[Change] = []
    for row in db.to_track():
        domain = str(row["domain"])
        recipient = str(row["founder_email"] or "").strip().lower()
        stage = row["stage"]
        company_label = str(row["company_name"] or domain)
        try:
            detected = _inspect_company_mailbox(row, recipient, stage, mailbox, can_read)
        except Exception as exc:
            log.warning("Mailbox check skipped for %s (%s)", domain, exc)
            continue
        if detected is not None and detected[0] != stage:
            new_stage = detected[0]
            changed_at = detected[1]
            replier = detected[2] if len(detected) > 2 else ""
            db.set_stage(domain, new_stage, "mailbox", changed_at, who=replier)
            transitions.append(Change(domain=domain, company=company_label, stage=new_stage, at=changed_at, who=replier))
    return transitions
