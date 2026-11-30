"""Single-touch follow-up draft creation for unanswered sent threads."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Optional, Protocol

from warmknock.db import Database
from warmknock.outreach.generator import EmailDraft, generate_followup
from warmknock.profile import Profile
from warmknock.tracker import _day_before

if TYPE_CHECKING:  # pragma: no cover
    from warmknock.outreach.gmail_client import SentMessage

log = logging.getLogger(__name__)


class Drafts(Protocol):
    def first_sent(self, to: str, after: str) -> Optional[Any]: ...
    def create_draft(self, to: str, subject: str, body: str, reply_to: Optional[Any] = None) -> str: ...


@dataclass(frozen=True)
class FollowUp:
    """Represents a staged follow-up draft in the original Gmail thread."""

    domain: str
    company: str
    draft: EmailDraft
    draft_id: str


def draft_followups(
    db: Database,
    gmail: Drafts,
    profile: Profile,
    after_days: int,
    limit: int,
    dry_run: bool = False,
    now: Optional[datetime] = None,
) -> list[FollowUp]:
    """Create at most one threaded follow-up draft per unanswered company sent `after_days`+ ago."""
    if after_days <= 0 or limit <= 0:
        return []

    reference_time = now or datetime.now(timezone.utc)
    cutoff_iso = (reference_time - timedelta(days=after_days)).isoformat(timespec="seconds")
    staged: list[FollowUp] = []

    for row in db.due_followups(cutoff_iso, limit):
        domain = str(row["domain"])
        company_name = str(row["company_name"] or domain)
        recipient = str(row["founder_email"])
        sent_at_raw = str(row["sent_at"])
        try:
            prior_msg: Optional[SentMessage] = gmail.first_sent(recipient, _day_before(sent_at_raw))
            prior_subject = prior_msg.subject if prior_msg else ""
            draft = generate_followup(
                company_name,
                row["founder_name"],
                profile,
                datetime.fromisoformat(sent_at_raw),
                prior_subject,
            )
            draft_id = (
                ""
                if dry_run
                else gmail.create_draft(recipient, draft.subject, draft.body, reply_to=prior_msg)
            )
        except Exception as exc:
            log.warning("Could not stage follow-up for %s (%s)", domain, exc)
            continue

        if not dry_run:
            db.mark_followed_up(domain, draft_id)
        staged.append(FollowUp(domain=domain, company=company_name, draft=draft, draft_id=draft_id))

    return staged
