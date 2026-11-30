"""Draft-only Gmail API client for WarmKnock.

Safety invariant: this module stages drafts via `users().drafts().create(...)` and never
dispatches outbound mail on the user's behalf. Every draft stays in Gmail Drafts until
a human reviews and dispatches it manually.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any, Optional, Sequence

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from warmknock.config import display_path, write_private_text
from warmknock.sourcing.job_alerts import AlertMessage

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DOCS_SCOPE = "https://www.googleapis.com/auth/documents"

MAX_DRAFTS_PER_DAY = 10
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024


class GmailError(Exception):
    """Raised when Gmail OAuth, draft staging, or read-only mailbox inspection fails."""


def _write_private_token(token_file: Path, content: str) -> None:
    """Persist OAuth token JSON to disk and restrict POSIX permissions to `0o600`."""
    write_private_text(token_file, content)


def header_date(value: str) -> Optional[datetime]:
    """Parse an RFC 2822 `Date` header string into a timezone-aware UTC `datetime`."""
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def token_can_read(token_file: Path) -> bool:
    """Return True when `token_file` exists and already carries `gmail.readonly` scope."""
    try:
        data = json.loads(token_file.read_text(encoding="utf-8"))
        scopes = data.get("scopes") or []
    except (OSError, ValueError, AttributeError):
        return False
    return READ_SCOPE in scopes


def build_raw_message(
    to: str,
    subject: str,
    body: str,
    in_reply_to: str = "",
    attachments: Optional[Sequence[Path]] = None,
) -> str:
    """Encode an RFC 5322 email (with optional `.pdf` attachments) as URL-safe base64."""
    mime_msg = EmailMessage()
    mime_msg["To"] = to
    mime_msg["Subject"] = subject
    if in_reply_to:
        mime_msg["In-Reply-To"] = in_reply_to
        mime_msg["References"] = in_reply_to
    mime_msg.set_content(body, subtype="plain", charset="utf-8")

    if attachments:
        for item in attachments:
            file_path = Path(item)
            if not file_path.is_file():
                raise GmailError(f"Attachment file not found: {file_path}")
            if file_path.suffix.lower() != ".pdf":
                raise GmailError(f"Only .pdf attachments are supported, got: {file_path.name}")
            byte_len = file_path.stat().st_size
            if byte_len <= 0 or byte_len > MAX_ATTACHMENT_BYTES:
                raise GmailError(f"Invalid PDF attachment size ({byte_len} bytes) for {file_path.name}")
            mime_msg.add_attachment(
                file_path.read_bytes(),
                maintype="application",
                subtype="pdf",
                filename=file_path.name,
            )

    return base64.urlsafe_b64encode(mime_msg.as_bytes()).decode("ascii")


@dataclass(frozen=True)
class SentMessage:
    """Metadata of a previously dispatched thread message used to thread a follow-up draft."""

    thread_id: str
    message_id: str
    subject: str


def html_of(payload: dict[str, Any]) -> str:
    """Recursively locate and decode the first `text/html` MIME part in a Gmail message payload."""
    encoded = (payload.get("body") or {}).get("data")
    if payload.get("mimeType") == "text/html" and encoded:
        padded = encoded + "=" * (-len(encoded) % 4)
        return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")
    for subpart in payload.get("parts") or []:
        if isinstance(subpart, dict):
            decoded = html_of(subpart)
            if decoded:
                return decoded
    return ""


class GmailDraftClient:
    """OAuth2 client that creates Gmail drafts and optionally reads thread/alert metadata."""

    def __init__(
        self,
        credentials_file: Path,
        token_file: Path,
        headless: bool = False,
        read_mail: bool = False,
        docs_access: bool = False,
        max_drafts_per_day: int = MAX_DRAFTS_PER_DAY,
    ) -> None:
        self.credentials_file = credentials_file
        self.token_file = token_file
        self.headless = headless
        self.max_drafts_per_day = max_drafts_per_day
        self._session_drafts_created = 0

        requested_scopes = list(SCOPES)
        if read_mail:
            requested_scopes.append(READ_SCOPE)
        if docs_access:
            requested_scopes.append(DOCS_SCOPE)
        self.scopes = requested_scopes
        self._service: Optional[Any] = None

    def _load_or_authorize(self) -> Credentials:
        creds: Optional[Credentials] = None
        needs_scope_upgrade = False

        if self.token_file.exists():
            saved_scopes = json.loads(self.token_file.read_text(encoding="utf-8")).get("scopes") or []
            needs_scope_upgrade = not set(self.scopes).issubset(set(saved_scopes))
            if not needs_scope_upgrade:
                creds = Credentials.from_authorized_user_file(str(self.token_file), self.scopes)

        if creds and creds.valid:
            return creds

        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                _write_private_token(self.token_file, creds.to_json())
                return creds
            except RefreshError:
                log.warning("Stored Gmail OAuth token expired or was revoked; requesting fresh authorization.")

        if self.headless and needs_scope_upgrade:
            shown_tok = display_path(self.token_file)
            raise GmailError(
                f"Read-only mailbox scope requested, but {shown_tok} only grants compose access while HEADLESS is set. "
                f"Re-authorize locally once and copy the updated {shown_tok}."
            )
        if self.headless:
            shown_tok = display_path(self.token_file)
            raise GmailError(
                f"No valid Gmail OAuth token available at {shown_tok} while HEADLESS is set. "
                "Authorize locally first to generate token.json."
            )
        if not self.credentials_file.exists():
            shown_creds = display_path(self.credentials_file)
            raise GmailError(
                f"{self.credentials_file.name} not found at {shown_creds}. "
                "Pass `--compose-only` for zero-OAuth Gmail compose links, "
                f"or save a Desktop OAuth client JSON from Google Cloud Console to {shown_creds}."
            )
        if needs_scope_upgrade:
            log.warning("Additional Gmail scopes requested; opening browser OAuth consent.")

        oauth_flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_file), self.scopes)
        fresh_creds = oauth_flow.run_local_server(port=0)
        _write_private_token(self.token_file, fresh_creds.to_json())
        return fresh_creds

    @property
    def service(self) -> Any:
        if self._service is None:
            try:
                self._service = build("gmail", "v1", credentials=self._load_or_authorize(), cache_discovery=False)
            except GmailError:
                raise
            except Exception as exc:
                raise GmailError(f"Gmail authentication failed: {exc}") from exc
        return self._service

    def ensure_authenticated(self) -> None:
        """Eagerly initialize the Gmail service so credential issues surface immediately."""
        _ = self.service

    def create_draft(
        self,
        to: str,
        subject: str,
        body: str,
        reply_to: Optional[SentMessage] = None,
        attachments: Optional[Sequence[Path]] = None,
    ) -> str:
        """Create a draft in Gmail Drafts and return its draft ID, enforcing `max_drafts_per_day`."""
        if self.max_drafts_per_day > 0 and self._session_drafts_created >= self.max_drafts_per_day:
            raise GmailError(
                f"Daily draft safety cap reached ({self.max_drafts_per_day}/{self.max_drafts_per_day}). "
                "Review staged drafts in Gmail before creating more."
            )

        encoded_raw = build_raw_message(
            to=to,
            subject=subject,
            body=body,
            in_reply_to=reply_to.message_id if reply_to else "",
            attachments=attachments,
        )
        msg_envelope: dict[str, Any] = {"raw": encoded_raw}
        if reply_to and reply_to.thread_id:
            msg_envelope["threadId"] = reply_to.thread_id

        try:
            created = self.service.users().drafts().create(userId="me", body={"message": msg_envelope}).execute()
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc

        self._session_drafts_created += 1
        return str(created["id"])

    def draft_exists(self, draft_id: str) -> bool:
        """Return True if `draft_id` is still present in Gmail Drafts, or False on HTTP 404."""
        try:
            self.service.users().drafts().get(userId="me", id=draft_id, format="minimal").execute()
            return True
        except HttpError as exc:
            if exc.resp.status == 404:
                return False
            raise GmailError(f"Gmail API error: {exc}") from exc

    def message_headers(self, query: str, names: list[str], limit: int = 5) -> list[dict[str, str]]:
        """Return lowercased header dictionaries for messages matching `query`."""
        try:
            listing = self.service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
            collected: list[dict[str, str]] = []
            for item in listing.get("messages") or []:
                meta = (
                    self.service.users()
                    .messages()
                    .get(userId="me", id=item["id"], format="metadata", metadataHeaders=names)
                    .execute()
                )
                raw_headers = (meta.get("payload") or {}).get("headers") or []
                collected.append({h["name"].lower(): h["value"] for h in raw_headers})
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc
        return collected

    def first_sent(self, to: str, after: str) -> Optional[SentMessage]:
        """Locate the earliest message in `Sent` addressed to `to` after `after`."""
        try:
            listing = (
                self.service.users()
                .messages()
                .list(userId="me", q=f"in:sent to:{to} after:{after}", maxResults=10)
                .execute()
            )
            matches = listing.get("messages") or []
            if not matches:
                return None
            earliest = matches[-1]
            meta = (
                self.service.users()
                .messages()
                .get(
                    userId="me",
                    id=earliest["id"],
                    format="metadata",
                    metadataHeaders=["Message-ID", "Subject"],
                )
                .execute()
            )
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc

        hdr_map = {h["name"].lower(): h["value"] for h in (meta.get("payload") or {}).get("headers") or []}
        return SentMessage(
            thread_id=str(meta.get("threadId") or earliest.get("threadId") or ""),
            message_id=hdr_map.get("message-id", ""),
            subject=hdr_map.get("subject", ""),
        )

    def message_dates(self, query: str, limit: int = 5) -> list[datetime]:
        """Return parsed UTC `Date` timestamps for messages matching `query`."""
        parsed = (header_date(hdrs.get("date", "")) for hdrs in self.message_headers(query, ["Date"], limit))
        return [dt for dt in parsed if dt is not None]

    def messages(self, query: str, limit: int = 30) -> list[AlertMessage]:
        """Read full HTML bodies for non-trashed messages matching `query`."""
        try:
            listing = (
                self.service.users()
                .messages()
                .list(userId="me", q=query, maxResults=limit, includeSpamTrash=True)
                .execute()
            )
            output: list[AlertMessage] = []
            for item in listing.get("messages") or []:
                full_msg = self.service.users().messages().get(userId="me", id=item["id"], format="full").execute()
                if "TRASH" in (full_msg.get("labelIds") or []):
                    continue
                payload = full_msg.get("payload") or {}
                from_raw = next(
                    (h["value"] for h in (payload.get("headers") or []) if h["name"].lower() == "from"),
                    "",
                )
                sender_addr = parseaddr(from_raw)[1].lower()
                output.append(AlertMessage(sender=sender_addr, html=html_of(payload)))
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc
        return output
