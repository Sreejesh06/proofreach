"""Local SQLite WAL state store for warmknock deduplication, artifacts, and pipeline stages."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from warmknock.config import app_home, ensure_private_app_dir
from warmknock.trace import Trace

STAGES: tuple[str, ...] = (
    "draft gone",
    "sent",
    "bounced",
    "replied",
    "interview",
    "offer",
    "closed",
)

WARMKNOCK_SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    domain            TEXT PRIMARY KEY,
    url               TEXT NOT NULL,
    source            TEXT NOT NULL,
    company_name      TEXT,
    founder_name      TEXT,
    founder_email     TEXT,
    email_source      TEXT,
    status            TEXT NOT NULL CHECK (status IN ('queued', 'drafted', 'skipped')),
    draft_id          TEXT,
    reason            TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    stage             TEXT,
    stage_source      TEXT,
    stage_at          TEXT,
    sent_at           TEXT,
    replied_at        TEXT,
    replied_by        TEXT,
    reply_alerted_at  TEXT,
    followup_draft_id TEXT,
    followed_up_at    TEXT,
    linkedin_note     TEXT,
    linkedin_message  TEXT,
    reply_brief       TEXT,
    briefed_at        TEXT,
    research_doc_url  TEXT,
    research_json     TEXT,
    pdf_path          TEXT,
    pdf_theme         TEXT,
    playbook_mode     TEXT DEFAULT 'internship',
    draft_subject     TEXT,
    draft_body        TEXT,
    human_note        TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_drafted_email
    ON companies (founder_email)
    WHERE status = 'drafted' AND founder_email IS NOT NULL;

CREATE TABLE IF NOT EXISTS do_not_contact (
    domain     TEXT PRIMARY KEY,
    reason     TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    level   TEXT NOT NULL,
    domain  TEXT,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS traces (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT NOT NULL,
    ts              TEXT NOT NULL,
    domain          TEXT NOT NULL,
    source          TEXT NOT NULL,
    outcome         TEXT NOT NULL,
    detail          TEXT,
    pages           INTEGER,
    text_chars      INTEGER,
    truncated       INTEGER,
    model           TEXT,
    llm_calls       INTEGER,
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    founder_in_text INTEGER,
    email_source    TEXT,
    scrape_ms       INTEGER,
    extract_ms      INTEGER,
    email_ms        INTEGER,
    draft_ms        INTEGER
);

CREATE INDEX IF NOT EXISTS idx_traces_run ON traces (run_id);

CREATE TABLE IF NOT EXISTS alert_jobs (
    apply_url  TEXT PRIMARY KEY,
    portal     TEXT NOT NULL,
    company    TEXT NOT NULL,
    role       TEXT NOT NULL,
    location   TEXT,
    first_seen TEXT NOT NULL
);
"""

_COMPANY_REQUIRED_COLUMNS: tuple[tuple[str, str], ...] = (
    ("stage", "TEXT"),
    ("stage_source", "TEXT"),
    ("stage_at", "TEXT"),
    ("sent_at", "TEXT"),
    ("replied_at", "TEXT"),
    ("replied_by", "TEXT"),
    ("reply_alerted_at", "TEXT"),
    ("followup_draft_id", "TEXT"),
    ("followed_up_at", "TEXT"),
    ("linkedin_note", "TEXT"),
    ("linkedin_message", "TEXT"),
    ("reply_brief", "TEXT"),
    ("briefed_at", "TEXT"),
    ("research_doc_url", "TEXT"),
    ("research_json", "TEXT"),
    ("pdf_path", "TEXT"),
    ("pdf_theme", "TEXT"),
    ("playbook_mode", "TEXT DEFAULT 'internship'"),
    ("draft_subject", "TEXT"),
    ("draft_body", "TEXT"),
    ("human_note", "TEXT"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """Ensure older outreach.db files gain any missing columns without destructive migrations."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(companies)").fetchall()}
    for col_name, col_spec in _COMPANY_REQUIRED_COLUMNS:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE companies ADD COLUMN {col_name} {col_spec}")


class Database:
    """SQLite store managing company deduplication, research artifacts, and outreach stage tracking."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        if self.path.parent == app_home():
            ensure_private_app_dir(self.path.parent)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o600)
            os.close(fd)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        with self._conn() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(WARMKNOCK_SCHEMA)
            _ensure_columns(conn)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def is_known(self, domain: str) -> bool:
        """Return True if domain was already drafted or permanently skipped."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM companies WHERE domain = ? AND status IN ('drafted', 'skipped')",
                (domain,),
            ).fetchone()
        return row is not None

    def status_of(self, domain: str) -> Optional[str]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT status FROM companies WHERE domain = ?",
                (domain,),
            ).fetchone()
        return str(row["status"]) if row else None

    def email_taken(self, email: str) -> bool:
        clean_email = email.strip().lower()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM companies WHERE founder_email = ? AND status = 'drafted'",
                (clean_email,),
            ).fetchone()
        return row is not None

    def is_do_not_contact(self, domain: str) -> bool:
        clean_domain = domain.strip().lower()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM do_not_contact WHERE domain = ?",
                (clean_domain,),
            ).fetchone()
        return row is not None

    def add_do_not_contact(self, domain: str, reason: str = "manual opt-out") -> None:
        clean_domain = domain.strip().lower()
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO do_not_contact (domain, reason, created_at) VALUES (?, ?, ?)",
                (clean_domain, reason, _now()),
            )

    def queue(self, domain: str, url: str, source: str) -> bool:
        """Enqueue a company domain if not yet tracked. Returns True when newly inserted."""
        ts = _now()
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO companies (domain, url, source, status, created_at, updated_at) "
                "VALUES (?, ?, ?, 'queued', ?, ?)",
                (domain, url, source, ts, ts),
            )
        return cur.rowcount == 1

    def _write_company_status(
        self,
        domain: str,
        url: str,
        source: str,
        status: str,
        *,
        company_name: Optional[str] = None,
        founder_name: Optional[str] = None,
        founder_email: Optional[str] = None,
        email_source: Optional[str] = None,
        draft_id: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None:
        ts = _now()
        normalized_email = founder_email.strip().lower() if founder_email else None
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO companies (
                    domain, url, source, status,
                    company_name, founder_name, founder_email, email_source, draft_id, reason,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(domain) DO UPDATE SET
                    status = excluded.status,
                    company_name = excluded.company_name,
                    founder_name = excluded.founder_name,
                    founder_email = excluded.founder_email,
                    email_source = excluded.email_source,
                    draft_id = excluded.draft_id,
                    reason = excluded.reason,
                    updated_at = excluded.updated_at
                """,
                (
                    domain,
                    url,
                    source,
                    status,
                    company_name,
                    founder_name,
                    normalized_email,
                    email_source,
                    draft_id,
                    reason,
                    ts,
                    ts,
                ),
            )

    def mark_drafted(
        self,
        domain: str,
        url: str,
        source: str,
        *,
        company_name: str,
        founder_name: Optional[str],
        founder_email: str,
        email_source: str,
        draft_id: str,
    ) -> None:
        self._write_company_status(
            domain,
            url,
            source,
            "drafted",
            company_name=company_name,
            founder_name=founder_name,
            founder_email=founder_email,
            email_source=email_source,
            draft_id=draft_id,
        )

    def mark_skipped(
        self,
        domain: str,
        url: str,
        source: str,
        reason: str,
        *,
        company_name: Optional[str] = None,
        founder_name: Optional[str] = None,
    ) -> None:
        self._write_company_status(
            domain,
            url,
            source,
            "skipped",
            company_name=company_name,
            founder_name=founder_name,
            reason=reason,
        )

    _skip = mark_skipped

    def alert_job_seen(self, apply_url: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM alert_jobs WHERE apply_url = ?",
                (apply_url,),
            ).fetchone()
        return row is not None

    def add_alert_job(
        self,
        portal: str,
        company: str,
        role: str,
        apply_url: str,
        location: str = "",
    ) -> bool:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO alert_jobs (apply_url, portal, company, role, location, first_seen) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (apply_url, portal, company, role, location, _now()),
            )
        return cur.rowcount == 1

    save_alert_job = add_alert_job

    def log(self, level: str, message: str, domain: Optional[str] = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO events (ts, level, domain, message) VALUES (?, ?, ?, ?)",
                (_now(), level.upper(), domain, message),
            )

    record_event = log

    def record_trace(self, run_id: str, trace: Trace) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO traces (
                    run_id, ts, domain, source, outcome, detail,
                    pages, text_chars, truncated, model, llm_calls,
                    input_tokens, output_tokens, founder_in_text, email_source,
                    scrape_ms, extract_ms, email_ms, draft_ms
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    _now(),
                    trace.domain,
                    trace.source,
                    trace.outcome,
                    trace.detail,
                    trace.pages,
                    trace.text_chars,
                    trace.truncated,
                    trace.model,
                    trace.llm_calls,
                    trace.input_tokens,
                    trace.output_tokens,
                    trace.founder_in_text,
                    trace.email_source,
                    trace.ms.get("scrape"),
                    trace.ms.get("extract"),
                    trace.ms.get("email"),
                    trace.ms.get("draft"),
                ),
            )

    def recent_runs(self, limit: int = 5) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                """
                SELECT
                    run_id,
                    COUNT(*) AS companies,
                    SUM(outcome = 'drafted') AS drafted,
                    SUM(outcome = 'skipped') AS skipped,
                    SUM(outcome = 'error') AS errors,
                    COALESCE(SUM(input_tokens), 0) AS input_tokens,
                    COALESCE(SUM(output_tokens), 0) AS output_tokens,
                    COALESCE(SUM(truncated), 0) AS truncated,
                    COALESCE(SUM(founder_in_text = 0), 0) AS founder_not_in_text,
                    AVG(
                        COALESCE(scrape_ms, 0)
                        + COALESCE(extract_ms, 0)
                        + COALESCE(email_ms, 0)
                        + COALESCE(draft_ms, 0)
                    ) AS avg_ms
                FROM traces
                GROUP BY run_id
                ORDER BY MAX(id) DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

    def pending_queue(self, limit: int) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT domain, url, source FROM companies WHERE status = 'queued' ORDER BY created_at LIMIT ?",
                (limit,),
            ).fetchall()

    def stats(self) -> dict[str, int]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS count FROM companies GROUP BY status"
            ).fetchall()
        by_status = {str(r["status"]): int(r["count"]) for r in rows}
        return {
            "total": sum(by_status.values()),
            "queued": by_status.get("queued", 0),
            "drafted": by_status.get("drafted", 0),
            "skipped": by_status.get("skipped", 0),
        }

    summary = stats

    def needs_contact(self, limit: int = 10) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT domain, company_name, founder_name, reason FROM companies "
                "WHERE status = 'skipped' AND reason LIKE 'needs contact%' "
                "ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()

    def recent_companies(self, limit: int = 10) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT * FROM companies WHERE status != 'queued' ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()

    def to_track(self) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT domain, company_name, founder_email, draft_id, stage, sent_at, updated_at "
                "FROM companies "
                "WHERE status = 'drafted' AND (stage IS NULL OR stage IN ('draft gone', 'sent')) "
                "ORDER BY updated_at"
            ).fetchall()

    def set_stage(
        self,
        domain: str,
        stage: str,
        source: str,
        at: Optional[str] = None,
        who: str = "",
    ) -> bool:
        if stage not in STAGES:
            raise ValueError(f"Unknown stage {stage!r}; choose from: {', '.join(STAGES)}")
        timestamp = at or _now()
        params = {
            "stage": stage,
            "source": source,
            "at": timestamp,
            "domain": domain,
            "who": who,
        }
        sql = "UPDATE companies SET stage = :stage, stage_source = :source, stage_at = :at"
        if stage == "sent":
            sql += ", sent_at = COALESCE(sent_at, :at)"
        elif stage == "replied":
            sql += ", replied_at = COALESCE(replied_at, :at), replied_by = COALESCE(replied_by, NULLIF(:who, ''))"
        sql += " WHERE domain = :domain AND status = 'drafted'"
        with self._conn() as conn:
            cur = conn.execute(sql, params)
        return cur.rowcount == 1

    def stage_counts(self) -> dict[str, int]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT COALESCE(stage, 'drafted') AS bucket, COUNT(*) AS count "
                "FROM companies WHERE status = 'drafted' GROUP BY 1"
            ).fetchall()
        return {str(r["bucket"]): int(r["count"]) for r in rows}

    def tracked(
        self,
        stages: tuple[str, ...] = STAGES,
        limit: Optional[int] = None,
    ) -> list[sqlite3.Row]:
        if not stages:
            return []
        placeholders = ", ".join("?" for _ in stages)
        query = (
            f"SELECT * FROM companies WHERE status = 'drafted' AND stage IN ({placeholders}) "
            "ORDER BY stage_at DESC, rowid DESC"
        )
        with self._conn() as conn:
            if limit is None:
                return conn.execute(query, stages).fetchall()
            return conn.execute(f"{query} LIMIT ?", (*stages, limit)).fetchall()

    def drafted(self) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                """
                SELECT
                    domain,
                    company_name,
                    founder_name,
                    founder_email,
                    email_source,
                    COALESCE(stage, 'drafted') AS stage,
                    stage_source,
                    updated_at AS drafted_at,
                    sent_at,
                    replied_at,
                    stage_at,
                    followed_up_at,
                    reply_brief,
                    replied_by,
                    research_doc_url
                FROM companies
                WHERE status = 'drafted'
                ORDER BY updated_at
                """
            ).fetchall()

    def due_followups(self, sent_before: str, limit: int) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT domain, company_name, founder_name, founder_email, sent_at "
                "FROM companies "
                "WHERE status = 'drafted' AND stage = 'sent' AND followed_up_at IS NULL AND sent_at <= ? "
                "ORDER BY sent_at LIMIT ?",
                (sent_before, limit),
            ).fetchall()

    def mark_followed_up(self, domain: str, draft_id: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE companies SET followup_draft_id = ?, followed_up_at = ? WHERE domain = ?",
                (draft_id, _now(), domain),
            )

    def save_linkedin(self, domain: str, note: str, message: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE companies SET linkedin_note = ?, linkedin_message = ? WHERE domain = ?",
                (note, message, domain),
            )

    def linkedin_texts(self, domain: str = "", limit: int = 10) -> list[sqlite3.Row]:
        base_sql = (
            "SELECT domain, company_name, founder_name, status, reason, linkedin_note, linkedin_message "
            "FROM companies WHERE linkedin_note IS NOT NULL"
        )
        with self._conn() as conn:
            if domain:
                return conn.execute(f"{base_sql} AND domain = ?", (domain,)).fetchall()
            return conn.execute(f"{base_sql} ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()

    def save_research(self, domain: str, gdoc_url: str, research_json: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE companies SET research_doc_url = ?, research_json = ? WHERE domain = ?",
                (gdoc_url or None, research_json, domain),
            )

    def save_artifact_metadata(
        self,
        domain: str,
        *,
        pdf_path: str = "",
        pdf_theme: str = "",
        playbook_mode: str = "",
        draft_subject: str = "",
        draft_body: str = "",
        human_note: str = "",
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE companies
                SET pdf_path = COALESCE(NULLIF(?, ''), pdf_path),
                    pdf_theme = COALESCE(NULLIF(?, ''), pdf_theme),
                    playbook_mode = COALESCE(NULLIF(?, ''), playbook_mode, 'internship'),
                    draft_subject = COALESCE(NULLIF(?, ''), draft_subject),
                    draft_body = COALESCE(NULLIF(?, ''), draft_body),
                    human_note = COALESCE(NULLIF(?, ''), human_note)
                WHERE domain = ?
                """,
                (pdf_path, pdf_theme, playbook_mode, draft_subject, draft_body, human_note, domain),
            )

    def drafts_created_since(self, since_iso: str) -> int:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS count FROM companies WHERE status = 'drafted' AND updated_at >= ?",
                (since_iso,),
            ).fetchone()
        return int(row["count"]) if row else 0

    def reply_alerts_due(self) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT domain, company_name, replied_at, replied_by, reply_brief "
                "FROM companies "
                "WHERE status = 'drafted' AND replied_at IS NOT NULL AND reply_alerted_at IS NULL "
                "ORDER BY replied_at"
            ).fetchall()

    def mark_reply_alerted(self, domain: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE companies SET reply_alerted_at = ? WHERE domain = ?",
                (_now(), domain),
            )

    def company_url(self, domain: str) -> str:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT url FROM companies WHERE domain = ?",
                (domain,),
            ).fetchone()
        saved = str(row["url"]) if row and row["url"] else ""
        return saved or f"https://{domain}"

    def save_brief(self, domain: str, text: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE companies SET reply_brief = ?, briefed_at = ? WHERE domain = ?",
                (text, _now(), domain),
            )

    def recent_alert_jobs(self, limit: int = 10) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT company, role, location, portal, first_seen "
                "FROM alert_jobs ORDER BY first_seen DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()

    def recent_events(self, limit: int = 15) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
