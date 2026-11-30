"""Unit tests for SQLite state, stage reconciliation, follow-ups, briefs, digests, and notifications."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from warmknock.briefs import CompanyBrief, ReplyBrief, deliver_replies
from warmknock.config import Settings, app_home
from warmknock.db import Database, _ensure_columns
from warmknock.digest import build_digest
from warmknock.followups import draft_followups
from warmknock.notify import DISCORD_LIMIT, TELEGRAM_LIMIT, build_summary, configured, send_summary
from warmknock.outreach.generator import EmailDraft, LinkedInText
from warmknock.pipeline import Result, interleave, ranked_interleave
from warmknock.profile import load_profile
from warmknock.sourcing.base import Lead
from warmknock.trace import Trace, name_in_text
from warmknock.tracker import is_human_reply, update_stages
from warmknock.utils import (
    display_name,
    domain_of,
    is_company_host,
    linkedin_people_search,
    non_company_kind,
    normalize_url,
    registered_domain,
    strip_markdown,
)

ROOT = Path(__file__).resolve().parent.parent  # repository root


def test_utils_domain_and_text_helpers() -> None:
    assert normalize_url("northstar.example") == "https://northstar.example"
    assert domain_of("https://www.kestrel.io/docs") == "kestrel.io"
    assert registered_domain("demo.vercel.app") == "demo.vercel.app"
    assert registered_domain("portal.orbitdb.co.uk") == "orbitdb.co.uk"
    assert non_company_kind("jobs.lever.co") == "job_board"
    assert non_company_kind("techcrunch.com") == "news"
    assert non_company_kind("github.com") == "other"
    assert is_company_host("kestrel.io") is True
    assert is_company_host("boards.greenhouse.io") is False
    assert display_name("Northstar Systems, Inc.") == "Northstar Systems"
    assert display_name("Kestrel Labs Pvt. Ltd.") == "Kestrel Labs"
    assert strip_markdown("**Fast** `SQLite` #heading") == "Fast SQLite heading"
    assert "keywords=Ada+Lovelace+Northstar+Systems" in linkedin_people_search(
        "Ada Lovelace", "Northstar Systems, Inc."
    )
    with pytest.raises(ValueError):
        normalize_url("ftp://invalid")


def test_settings_resolves_relative_paths() -> None:
    cfg = Settings(db_path=Path("custom.db"), research_dir=Path("/tmp/abs-research"))
    assert cfg.db_path == app_home() / "custom.db"
    assert cfg.research_dir == Path("/tmp/abs-research")


def test_trace_timing_and_name_check() -> None:
    tr = Trace(domain="kestrel.io", source="yc")
    with tr.timed("scrape"):
        _ = sum(range(100))
    assert "scrape" in tr.ms
    assert name_in_text("Elena", "Rostova", "Founded by Elena Rostova in 2025.") is True
    assert name_in_text("Elena", "Rostova", "Built by our distributed team.") is False
    assert name_in_text(None, None, "Anything") is None


def test_database_lifecycle_dedupe_and_columns(tmp_path: Path) -> None:
    db_file = tmp_path / "state.db"
    db = Database(db_file)

    assert db.queue("kestrel.io", "https://kestrel.io", "yc") is True
    assert db.queue("kestrel.io", "https://kestrel.io", "yc") is False
    assert db.status_of("kestrel.io") == "queued"
    assert db.is_known("kestrel.io") is False
    assert len(db.pending_queue(5)) == 1

    db.mark_drafted(
        "kestrel.io",
        "https://kestrel.io",
        "yc",
        company_name="Kestrel",
        founder_name="Elena Rostova",
        founder_email="Elena@Kestrel.io",
        email_source="mailto (high)",
        draft_id="d-101",
    )
    assert db.is_known("kestrel.io") is True
    assert db.email_taken("elena@kestrel.io") is True
    assert db.drafts_created_since("2020-01-01T00:00:00+00:00") == 1

    db.save_artifact_metadata(
        "kestrel.io",
        pdf_path="/tmp/kestrel.pdf",
        pdf_theme="stripe_rfc",
        playbook_mode="internship",
        draft_subject="kestrel query planner note",
        draft_body="Hi Elena, noticed an index scan issue.",
        human_note="checked benchmark cli",
    )
    db.save_linkedin("kestrel.io", "Short note", "Follow-up after accept")
    assert len(db.linkedin_texts("kestrel.io")) == 1

    db.mark_skipped(
        "orbitdb.dev",
        "https://orbitdb.dev",
        "hn",
        "needs contact: only generic inbox",
        company_name="OrbitDB",
        founder_name="Marcus Vance",
    )
    assert len(db.needs_contact()) == 1

    db.add_do_not_contact("Northstar.Example", "requested opt-out")
    assert db.is_do_not_contact("northstar.example") is True

    summary = db.summary()
    assert summary == {"total": 2, "queued": 0, "drafted": 1, "skipped": 1}

    assert db.save_alert_job("LinkedIn", "Lattice", "Systems Intern", "https://lattice.dev/jobs/1", "Remote") is True
    assert db.alert_job_seen("https://lattice.dev/jobs/1") is True
    assert len(db.recent_alert_jobs()) == 1

    db.record_event("info", "staged draft", "kestrel.io")
    assert len(db.recent_events()) == 1

    tr = Trace(
        domain="kestrel.io",
        source="yc",
        outcome="drafted",
        pages=2,
        text_chars=1800,
        input_tokens=400,
        output_tokens=120,
        founder_in_text=True,
    )
    tr.ms = {"scrape": 120, "extract": 340, "email": 20, "draft": 80}
    db.record_trace("2026-11-29T10:00:00Z", tr)
    runs = db.recent_runs()
    assert len(runs) == 1
    assert runs[0]["drafted"] == 1

    with db._conn() as conn:
        _ensure_columns(conn)


def test_tracker_stage_transitions_and_reply_detection(tmp_path: Path) -> None:
    db = Database(tmp_path / "track.db")
    db.mark_drafted(
        "kestrel.io",
        "https://kestrel.io",
        "yc",
        company_name="Kestrel",
        founder_name="Elena Rostova",
        founder_email="elena@kestrel.io",
        email_source="mailto",
        draft_id="draft-1",
    )

    assert is_human_reply(
        {"From": "Elena Rostova <elena@kestrel.io>", "Subject": "Re: kestrel note"},
        "kestrel.io",
    )
    assert not is_human_reply(
        {
            "From": "Elena Rostova <elena@kestrel.io>",
            "Subject": "Re: kestrel note",
            "Auto-Submitted": "auto-replied",
        },
        "kestrel.io",
    )

    sent_dt = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)

    class FakeMailbox:
        def __init__(self) -> None:
            self.phase = "sent"

        def draft_exists(self, draft_id: str) -> bool:
            return False

        def message_dates(self, query: str, limit: int = 5) -> list[datetime]:
            if "in:sent" in query:
                return [sent_dt]
            return []

        def message_headers(self, query: str, names: list[str], limit: int = 5) -> list[dict[str, str]]:
            if self.phase == "replied":
                return [
                    {
                        "Date": "Sat, 21 Nov 2026 14:30:00 +0000",
                        "From": '"Elena Rostova" <elena@kestrel.io>',
                        "Subject": "Re: kestrel note",
                    }
                ]
            return []

    mb = FakeMailbox()
    changes = update_stages(db, mb, can_read=True)
    assert len(changes) == 1
    assert changes[0].stage == "sent"

    mb.phase = "replied"
    changes_reply = update_stages(db, mb, can_read=True)
    assert len(changes_reply) == 1
    assert changes_reply[0].stage == "replied"
    assert changes_reply[0].who == "Elena Rostova"
    assert db.stage_counts()["replied"] == 1


def test_followups_and_reply_briefs(tmp_path: Path) -> None:
    db = Database(tmp_path / "follow.db")
    db.mark_drafted(
        "orbitdb.dev",
        "https://orbitdb.dev",
        "hn",
        company_name="OrbitDB",
        founder_name="Marcus Vance",
        founder_email="marcus@orbitdb.dev",
        email_source="mailto",
        draft_id="d-2",
    )
    db.set_stage("orbitdb.dev", "sent", "mailbox", at="2026-11-10T10:00:00+00:00")

    class FakeDrafts:
        def first_sent(self, to: str, after: str):
            return SimpleNamespace(subject="orbitdb storage engine note", thread_id="th-1", message_id="<m1>")

        def create_draft(self, to: str, subject: str, body: str, reply_to=None) -> str:
            return "followup-draft-1"

    prof = load_profile(ROOT / "profile.example.json")
    now = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
    fups = draft_followups(db, FakeDrafts(), prof, after_days=7, limit=5, dry_run=False, now=now)
    assert len(fups) == 1
    assert fups[0].draft_id == "followup-draft-1"
    assert draft_followups(db, FakeDrafts(), prof, after_days=7, limit=5, dry_run=False, now=now) == []

    db.set_stage("orbitdb.dev", "replied", "mailbox", at="2026-11-22T08:00:00+00:00", who="Marcus Vance")
    brief_obj = CompanyBrief(
        what_they_build="Distributed embedded key-value engine for edge workloads.",
        stack_signals=["Rust", "io_uring"],
        recent=["Released v0.4 snapshot replication"],
        project_angle="Connects directly to your WAL compaction benchmark tool.",
        questions=["Q1?", "Q2?", "Q3?", "Q4?", "Q5?"],
    )
    db.save_brief("orbitdb.dev", brief_obj.model_dump_json())

    dispatched: list[ReplyBrief] = []
    brief_dir = tmp_path / "briefs"
    delivered = deliver_replies(
        db,
        lambda: (_ for _ in ()).throw(RuntimeError("not called when saved")),
        lambda: prof,
        brief_dir,
        lambda rb: dispatched.append(rb) or True,
    )
    assert len(delivered) == 1
    assert delivered[0].text().startswith("warmknock: Marcus Vance at OrbitDB replied")
    assert "warmknock never sends email automatically." in delivered[0].markdown()
    assert (brief_dir / "orbitdb.dev.md").is_file()


def test_digest_and_notify_formatting() -> None:
    r_draft = Result(
        domain="kestrel.io",
        outcome="drafted",
        detail="mailto: high",
        draft=EmailDraft(subject="kestrel note", body="Hi Elena"),
        to="elena@kestrel.io",
        company="Kestrel Labs, Inc.",
        founder="Elena Rostova",
        role="Systems Engineering Intern",
        apply_url="https://kestrel.io/jobs/1",
        role_posted=date(2026, 11, 15),
        research_doc_url="https://docs.google.com/document/d/abc",
        linkedin=LinkedInText(note="Hi Elena, built a query benchmark.", message="Thanks for connecting."),
    )
    r_skip = Result(
        domain="northstar.example",
        outcome="skipped",
        detail="needs contact: only generic inbox",
        company="Northstar",
        founder="Samir Patel",
    )

    md = build_digest([r_draft, r_skip], dry_run=True)
    assert "### Apply" in md
    assert "### Reach the founder on LinkedIn" in md
    assert "### Drafts to review in Gmail" in md
    assert "### LinkedIn notes" in md
    assert "elena@kestrel.io" not in md
    assert "—" not in md

    summary = build_summary([r_draft, r_skip], alert_count=2)
    assert summary == "warmknock: 1 new draft: Kestrel Labs · 1 skipped · 2 new from job alerts"

    cfg = Settings(
        telegram_bot_token="tok123",
        telegram_chat_id="chat456",
        discord_webhook_url="https://discord.example/webhook",
    )
    assert configured(cfg) is True

    sent_payloads: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        sent_payloads.append((str(request.url), json.loads(request.content.decode())))
        return httpx.Response(200, json={"ok": True})

    long_text = "\n".join([f"line {i} 🚀" for i in range(600)])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        ok_channels = send_summary(long_text, cfg, client=client)
    assert ok_channels == ["Telegram", "Discord"]
    assert len(sent_payloads[0][1]["text"].encode("utf-16-le")) // 2 <= TELEGRAM_LIMIT
    assert len(sent_payloads[1][1]["content"].encode("utf-16-le")) // 2 <= DISCORD_LIMIT


def test_pipeline_stream_interleavers() -> None:
    s1 = iter([Lead("https://a.example", "yc", regions=("Remote",)), Lead("https://b.example", "yc", regions=("US",))])
    s2 = iter([Lead("https://c.example", "hn", regions=("India",))])
    rr = [lead.url for lead in interleave([s1, s2])]
    assert rr == ["https://a.example", "https://c.example", "https://b.example"]

    r1 = iter([Lead("https://us.example", "yc", regions=("US",))])
    r2 = iter([Lead("https://in.example", "yc", regions=("India",))])
    ranked = [lead.url for lead in ranked_interleave([r1, r2], lambda ld: 0 if "India" in ld.regions else 1)]
    assert ranked == ["https://in.example", "https://us.example"]
