"""Clean-room tests for Gmail draft-only safety, outreach generation, and end-to-end Pipeline execution."""

from __future__ import annotations

import ast
import base64
from dataclasses import replace
from datetime import datetime, timezone
from email import message_from_bytes
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import warmknock.outreach.gmail_client as gmail_client
from warmknock.config import Settings
from warmknock.db import Database
from warmknock.enrichment.email_finder import EmailResult
from warmknock.enrichment.job_boards import Board, BoardCheck, Role
from warmknock.intelligence.extractor import CompanyProfile
from warmknock.intelligence.scraper import ScrapeError, ScrapedPage
from warmknock.outreach.generator import generate_email, generate_followup, generate_linkedin
from warmknock.outreach.gmail_client import (
    MAX_DRAFTS_PER_DAY,
    READ_SCOPE,
    GmailDraftClient,
    GmailError,
    SentMessage,
    build_raw_message,
    header_date,
    html_of,
    token_can_read,
)
from warmknock.pipeline import Pipeline
from warmknock.profile import Profile


def _synthetic_profile(*, lowercase: bool = False, email_style: str = "short") -> Profile:
    return Profile(
        name="Aarav Verma",
        email="aarav@northstar.example",
        intro="a final-year systems engineering student shipping Python and Rust developer tools",
        role_pitch="a backend or AI systems intern",
        subject="Backend engineering note for {company}",
        email_style=email_style,
        voice="lowercase" if lowercase else "natural",
        lowercase=lowercase,
        projects={
            "DevTools": [
                "I built TraceGrid, a deterministic replay harness for Python async workers. It cut flaky CI runs by 60%."
            ],
            "Other": [
                "I built TraceGrid, a deterministic replay harness for Python async workers. It cut flaky CI runs by 60%."
            ],
        },
        experience="Previously interned on distributed queue infrastructure.",
        stack="Python, FastAPI, PostgreSQL, Rust, Docker",
        closing="Happy to build a focused benchmark or small PR ahead of a call.",
        portfolio="https://northstar.example/aarav",
        github="https://github.com/aarav-example",
        linkedin="https://www.linkedin.com/in/aarav-example",
    )


def _synthetic_company() -> CompanyProfile:
    return CompanyProfile(
        company_name="Kestrel Systems",
        one_line_summary="Deterministic durable execution queues for Python services.",
        core_domain="DevTools",
        stage="pre-seed/seed",
        founder_first_name="Meera",
        founder_last_name="Sen",
        personalized_hook="I was curious how Kestrel isolates poison-pill retries across partitioned worker pools.",
    )


def test_gmail_client_never_sends(tmp_path: Path) -> None:
    """Verify via AST and mock service execution that `gmail_client` never invokes `.send()`."""
    source_path = Path(gmail_client.__file__).resolve()
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))

    forbidden_attrs = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "send"
    ]
    assert forbidden_attrs == [], "gmail_client.py must never access `.send` on drafts or messages"

    created_payloads: list[dict[str, Any]] = []

    class _ForbiddenSend:
        def __call__(self, *_args: Any, **_kwargs: Any) -> Any:  # pragma: no cover
            raise AssertionError("Outbound send endpoint must never be called")

    class _DraftsResource:
        send = _ForbiddenSend()

        def create(self, *, userId: str, body: dict[str, Any]) -> Any:
            assert userId == "me"
            created_payloads.append(body)
            return SimpleNamespace(execute=lambda: {"id": f"draft-{len(created_payloads)}"})

    class _MessagesResource:
        send = _ForbiddenSend()

    class _UsersResource:
        def drafts(self) -> _DraftsResource:
            return _DraftsResource()

        def messages(self) -> _MessagesResource:
            return _MessagesResource()

    client = GmailDraftClient(tmp_path / "credentials.json", tmp_path / "token.json", max_drafts_per_day=2)
    client._service = SimpleNamespace(users=lambda: _UsersResource())

    draft_id = client.create_draft(
        "meera@kestrel.io",
        "Note on Kestrel worker isolation",
        "Hi Meera,\n\nQuick engineering note.\n",
        reply_to=SentMessage(thread_id="thr-101", message_id="<msg-101@kestrel.io>", subject="Initial note"),
    )
    assert draft_id == "draft-1"
    assert len(created_payloads) == 1
    assert created_payloads[0]["message"]["threadId"] == "thr-101"

    client.create_draft("kiran@orbitdb.dev", "Second draft", "Hello Kiran,\n")
    with pytest.raises(GmailError, match="cap reached"):
        client.create_draft("extra@northstar.example", "Third draft", "Blocked over daily cap.\n")
    assert MAX_DRAFTS_PER_DAY == 10


def test_gmail_raw_mime_builder_and_payload_helpers(tmp_path: Path) -> None:
    pdf_file = tmp_path / "kestrel-note.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\n% synthetic test document\n")

    encoded = build_raw_message(
        to="meera@kestrel.io",
        subject="Architecture note",
        body="Plain text body.\n",
        in_reply_to="<orig@kestrel.io>",
        attachments=[pdf_file],
    )
    parsed = message_from_bytes(base64.urlsafe_b64decode(encoded))
    assert parsed["To"] == "meera@kestrel.io"
    assert parsed["In-Reply-To"] == "<orig@kestrel.io>"
    assert parsed.is_multipart()

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("not a pdf", encoding="utf-8")
    with pytest.raises(GmailError, match="Only .pdf"):
        build_raw_message("meera@kestrel.io", "Subj", "Body", attachments=[bad_ext])

    token_path = tmp_path / "token.json"
    assert token_can_read(token_path) is False
    token_path.write_text(f'{{"scopes": ["{READ_SCOPE}"]}}', encoding="utf-8")
    assert token_can_read(token_path) is True

    dt = header_date("Sun, 29 Nov 2026 10:15:00 +0530")
    assert dt is not None and dt.tzinfo == timezone.utc

    encoded_html = base64.urlsafe_b64encode(b"<p>Hello OrbitDB</p>").decode("ascii").rstrip("=")
    nested_payload = {"mimeType": "multipart/alternative", "parts": [{"mimeType": "text/html", "body": {"data": encoded_html}}]}
    assert html_of(nested_payload) == "<p>Hello OrbitDB</p>"


def test_generator_email_followup_and_linkedin_preserve_plain_text_and_url_case() -> None:
    company = _synthetic_company()
    std_profile = _synthetic_profile(lowercase=False, email_style="short")
    draft = generate_email(company, std_profile, role="Backend Infrastructure Intern")
    assert draft.subject == "Backend engineering note for Kestrel Systems"
    assert draft.body.startswith("Hi Meera,")
    assert "Backend Infrastructure Intern" in draft.body
    assert not any(ch in draft.body for ch in "*#`")

    low_profile = replace(
        _synthetic_profile(lowercase=True, email_style="bespoke"),
        github="https://github.com/AaravExample/TraceGrid",
    )
    low_draft = generate_email(company, low_profile, role="Platform Intern")
    assert low_draft.body.startswith("hey meera,")
    assert "https://github.com/AaravExample/TraceGrid" in low_draft.body

    followup = generate_followup(
        "Kestrel Systems",
        "Meera Sen",
        low_profile,
        datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc),
        subject="note on kestrel",
    )
    assert followup.subject == "re: note on kestrel"
    assert "20 november" in followup.body

    li = generate_linkedin(company, low_profile, limit=200)
    assert li is not None
    assert len(li.note) <= 200
    assert li.note.startswith("hey meera,")


def test_pipeline_stages_drafts_dedupes_and_handles_transient_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = Database(tmp_path / "outreach.db")
    cfg = Settings(
        gemini_api_key="test_key",
        db_path=tmp_path / "outreach.db",
        research_dir=tmp_path / "research",
    )
    monkeypatch.setattr("warmknock.pipeline.load_profile", lambda: _synthetic_profile(lowercase=False, email_style="short"))

    staged_calls: list[tuple[str, str, str]] = []
    pipe = Pipeline(cfg, db, compose_only=True)
    pipe.scraper = SimpleNamespace(
        fetch=lambda url: ScrapedPage(
            url="https://kestrel.io",
            domain="kestrel.io",
            title="Kestrel Systems",
            text="Kestrel Systems builds durable queues. Founded by Meera Sen.",
            mailtos=["meera@kestrel.io"],
            pages=["https://kestrel.io"],
            job_boards=[Board("ashby", "kestrel")],
        )
    )
    pipe.extractor = SimpleNamespace(
        extract=lambda page, hint=None: _synthetic_company(),
        model="gemini-3.5-flash-lite",
        usage=SimpleNamespace(calls=1, input_tokens=120, output_tokens=40),
    )
    pipe.boards = SimpleNamespace(
        check=lambda boards: BoardCheck(
            roles=[Role("Backend Systems Intern", "https://jobs.ashbyhq.com/kestrel/1", "ashby:kestrel")]
        )
    )
    pipe.finder = SimpleNamespace(
        find=lambda *args: EmailResult("meera@kestrel.io", "mailto", "on site")
    )
    pipe.gmail = SimpleNamespace(
        create_draft=lambda to, subj, body, **kw: staged_calls.append((to, subj, body)) or "d-101"
    )

    # Compose-only run records company and builds compose_url without touching Gmail OAuth
    res = pipe.process("https://kestrel.io", "yc", "Kestrel")
    assert res.outcome == "drafted"
    assert res.to == "meera@kestrel.io"
    assert res.role == "Backend Systems Intern"
    assert "mail.google.com" in res.compose_url
    assert staged_calls == []

    # Second run against same domain deduplicates immediately
    dup = pipe.process("https://kestrel.io", "yc")
    assert dup.outcome == "duplicate"

    # Do-not-contact domains are permanently skipped
    db.add_do_not_contact("blocked.example", reason="user opt-out")
    dnc = pipe.process("https://blocked.example", "manual")
    assert dnc.outcome == "skipped"
    assert "do_not_contact" in dnc.detail

    # Transient scrape errors return "error" (retryable) rather than marking domain skipped
    pipe.scraper = SimpleNamespace(
        fetch=lambda url: (_ for _ in ()).throw(ScrapeError("HTTP 503 for https://orbitdb.dev", permanent=False))
    )
    err_res = pipe.process("https://orbitdb.dev", "hn")
    assert err_res.outcome == "error"
    assert db.status_of("orbitdb.dev") is None
