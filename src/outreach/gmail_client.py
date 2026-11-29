"""Save drafts to Gmail. This module can only create drafts; it never sends mail.

HARD CONSTRAINT: there is intentionally no code path calling drafts().send() or messages().send()
(verified via AST inspection in test_gmail_client_never_sends — never use `.send` attribute access here).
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

from src.sourcing.job_alerts import AlertMessage

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DOCS_SCOPE = "https://www.googleapis.com/auth/documents"

MAX_DRAFTS_PER_DAY = 10
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB per PDF attachment


class GmailError(Exception):
    """Authentication, draft creation or reading mail failed."""


def _write_private_token(token_file: Path, content: str) -> None:
    """Write OAuth token JSON and restrict permissions to 0o600 (`rw-------`)."""
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(content, encoding="utf-8")
    try:
        os.chmod(token_file, 0o600)
    except OSError:
        pass


def header_date(value: str) -> Optional[datetime]:
    """A Date header as a UTC datetime, or None if it can't be read."""
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def token_can_read(token_file: Path) -> bool:
    """Whether the saved token already has read access, so the tracker can read mail without a new sign-in."""
    try:
        granted = json.loads(token_file.read_text(encoding="utf-8")).get("scopes") or []
    except (OSError, ValueError):
        return False
    return READ_SCOPE in granted


def build_raw_message(
    to: str,
    subject: str,
    body: str,
    in_reply_to: str = "",
    attachments: Optional[Sequence[Path]] = None,
) -> str:
    """Build RFC 5322 raw message (`text/plain` by default, or `multipart/mixed` when PDF `attachments` are given)."""
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body, subtype="plain", charset="utf-8")

    if attachments:
        for raw_path in attachments:
            path = Path(raw_path)
            if not path.is_file():
                raise GmailError(f"Attachment file not found: {path}")
            if path.suffix.lower() != ".pdf":
                raise GmailError(f"Only .pdf attachments are supported, got: {path.name}")
            size = path.stat().st_size
            if size == 0 or size > MAX_ATTACHMENT_BYTES:
                raise GmailError(f"Invalid PDF attachment size ({size} bytes) for {path.name}")
            pdf_bytes = path.read_bytes()
            msg.add_attachment(
                pdf_bytes,
                maintype="application",
                subtype="pdf",
                filename=path.name,
            )

    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


@dataclass(frozen=True)
class SentMessage:
    """An email you sent, with what a reply needs to join its conversation."""

    thread_id: str
    message_id: str
    subject: str


def html_of(payload: dict) -> str:
    """The text/html body of a Gmail message payload (searching nested parts), or ""."""
    data = (payload.get("body") or {}).get("data")
    if payload.get("mimeType") == "text/html" and data:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")
    for part in payload.get("parts") or []:
        if html := html_of(part):
            return html
    return ""


class GmailDraftClient:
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
        scopes = list(SCOPES)
        if read_mail:
            scopes.append(READ_SCOPE)
        if docs_access:
            scopes.append(DOCS_SCOPE)
        self.scopes = scopes
        self._service: Optional[Any] = None

    def _credentials(self) -> Credentials:
        creds: Optional[Credentials] = None
        missing_read = False
        if self.token_file.exists():
            granted = json.loads(self.token_file.read_text(encoding="utf-8")).get("scopes") or []
            missing_read = not set(self.scopes) <= set(granted)
            if not missing_read:
                creds = Credentials.from_authorized_user_file(str(self.token_file), self.scopes)
        if creds and creds.valid:
            return creds
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                _write_private_token(self.token_file, creds.to_json())
                return creds
            except RefreshError:
                log.warning("Saved Gmail token expired or was revoked; re-authorising.")
        if self.headless and missing_read:
            raise GmailError(
                "JOB_ALERTS is on, but the saved Gmail token can only write drafts and HEADLESS is set. "
                "Run once on your own machine with JOB_ALERTS=1 to sign in again, then update the "
                "server's copy of token.json."
            )
        if self.headless:
            raise GmailError(
                "No valid Gmail token and HEADLESS is set, so no browser sign-in is possible. "
                "Run once on your own machine to create a fresh token.json, then update the server's copy."
            )
        if not self.credentials_file.exists():
            raise GmailError(
                f"{self.credentials_file.name} not found. Use Zero-OAuth 1-Click Gmail Compose (`--compose-only` / "
                "`python main.py research <url>`), or download an OAuth 'Desktop app' client from Google Cloud Console."
            )
        if missing_read:
            log.warning("Gmail read scope requested and saved token can only write drafts; signing in again.")
        flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_file), self.scopes)
        creds = flow.run_local_server(port=0)
        _write_private_token(self.token_file, creds.to_json())
        return creds

    @property
    def service(self) -> Any:
        if self._service is None:
            try:
                self._service = build("gmail", "v1", credentials=self._credentials(), cache_discovery=False)
            except GmailError:
                raise
            except Exception as exc:
                raise GmailError(f"Gmail authentication failed: {exc}") from exc
        return self._service

    def ensure_authenticated(self) -> None:
        """Trigger the OAuth flow now so failures surface before any LLM spend."""
        _ = self.service

    def create_draft(
        self,
        to: str,
        subject: str,
        body: str,
        reply_to: Optional[SentMessage] = None,
        attachments: Optional[Sequence[Path]] = None,
    ) -> str:
        """Save a draft and return its Gmail draft id. Enforces `max_drafts_per_day` per client session."""
        if self.max_drafts_per_day > 0 and self._session_drafts_created >= self.max_drafts_per_day:
            raise GmailError(
                f"Daily draft craftsmanship cap reached ({self.max_drafts_per_day}/{self.max_drafts_per_day}). "
                "Review today's drafts in Gmail Drafts; quota resets tomorrow."
            )
        raw_payload = build_raw_message(
            to,
            subject,
            body,
            reply_to.message_id if reply_to else "",
            attachments=attachments,
        )
        message: dict[str, Any] = {"raw": raw_payload}
        if reply_to and reply_to.thread_id:
            message["threadId"] = reply_to.thread_id
        try:
            draft = self.service.users().drafts().create(userId="me", body={"message": message}).execute()
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc
        self._session_drafts_created += 1
        return draft["id"]

    def draft_exists(self, draft_id: str) -> bool:
        try:
            self.service.users().drafts().get(userId="me", id=draft_id, format="minimal").execute()
            return True
        except HttpError as exc:
            if exc.resp.status == 404:
                return False
            raise GmailError(f"Gmail API error: {exc}") from exc

    def message_headers(self, query: str, names: list[str], limit: int = 5) -> list[dict[str, str]]:
        try:
            listed = self.service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
            found: list[dict[str, str]] = []
            for ref in listed.get("messages") or []:
                msg = (
                    self.service.users()
                    .messages()
                    .get(userId="me", id=ref["id"], format="metadata", metadataHeaders=names)
                    .execute()
                )
                found.append({h["name"].lower(): h["value"] for h in (msg.get("payload") or {}).get("headers") or []})
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc
        return found

    def first_sent(self, to: str, after: str) -> Optional[SentMessage]:
        try:
            listed = (
                self.service.users()
                .messages()
                .list(userId="me", q=f"in:sent to:{to} after:{after}", maxResults=10)
                .execute()
            )
            refs = listed.get("messages") or []
            if not refs:
                return None
            ref = refs[-1]
            msg = (
                self.service.users()
                .messages()
                .get(userId="me", id=ref["id"], format="metadata", metadataHeaders=["Message-ID", "Subject"])
                .execute()
            )
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc
        headers = {h["name"].lower(): h["value"] for h in (msg.get("payload") or {}).get("headers") or []}
        return SentMessage(
            msg.get("threadId") or ref.get("threadId") or "",
            headers.get("message-id", ""),
            headers.get("subject", ""),
        )

    def message_dates(self, query: str, limit: int = 5) -> list[datetime]:
        dates = (header_date(h.get("date", "")) for h in self.message_headers(query, ["Date"], limit))
        return [d for d in dates if d is not None]

    def messages(self, query: str, limit: int = 30) -> list[AlertMessage]:
        try:
            listed = (
                self.service.users()
                .messages()
                .list(userId="me", q=query, maxResults=limit, includeSpamTrash=True)
                .execute()
            )
            found: list[AlertMessage] = []
            for ref in listed.get("messages") or []:
                msg = self.service.users().messages().get(userId="me", id=ref["id"], format="full").execute()
                if "TRASH" in (msg.get("labelIds") or []):
                    continue
                payload = msg.get("payload") or {}
                sender = next((h["value"] for h in payload.get("headers") or [] if h["name"].lower() == "from"), "")
                found.append(AlertMessage(parseaddr(sender)[1].lower(), html_of(payload)))
        except HttpError as exc:
            raise GmailError(f"Gmail API error: {exc}") from exc
        return found
