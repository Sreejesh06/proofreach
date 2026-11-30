"""Google Sheets Master Tracker sync & live Gmail reconciliation for WarmKnock.

Builds and styles a 2-tab Google Sheet via the `gsheets` CLI:
  1. `Pipeline Tracker` — all tracked startups sorted by stage (`replied` / `sent` /
     `scheduled` / `drafted` / `linkedin_only`), with live `=HYPERLINK(...)` and
     `Follow-Up Due` formulas, dropdown data validation, and color-coded status pills.
  2. `Dashboard & KPIs` — live `COUNTA` / `COUNTIF` / `COUNTIFS` executive metrics
     and role-track breakdown formulas referencing `'Pipeline Tracker'`.

Privacy guardrail: spreadsheets are never shared publicly; access stays private
to the authenticated Google account.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any, Optional, Sequence

from warmknock.config import app_home, display_path

IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_SHEET_TITLE = "WarmKnock — Startup Engineering Outreach & CRM Tracker"
PIPELINE_TAB = "Pipeline Tracker"
DASHBOARD_TAB = "Dashboard & KPIs"

PIPELINE_HEADERS: list[str] = [
    "#",
    "Company",
    "Domain",
    "Website",
    "Founder",
    "Email",
    "Internship Track",
    "Stage",
    "Gmail Status",
    "Sent Date (IST)",
    "Reply Status",
    "Follow-Up Due",
    "Proposal Doc",
    "Email Subject",
    "Technical Wedge & Notes",
]

STAGE_VALIDATION_VALUES: list[str] = [
    "sent",
    "scheduled",
    "drafted",
    "replied",
    "interview",
    "offer",
    "bounced",
    "linkedin_only",
]

REPLY_VALIDATION_VALUES: list[str] = [
    "awaiting_reply",
    "not_sent_yet",
    "positive_reply",
    "call_scheduled",
    "no_openings",
    "bounced",
]

ROLE_TRACKS: list[str] = [
    "AI Agents Engineering Intern",
    "Backend Engineering Intern",
    "Full-Stack Engineering Intern",
    "Data Science & ML Intern",
]

_TRACK_CANONICAL: dict[str, str] = {
    "backend engineering intern": "Backend Engineering Intern",
    "full-stack engineering intern": "Full-Stack Engineering Intern",
    "fullstack engineering intern": "Full-Stack Engineering Intern",
    "ai agents engineering intern": "AI Agents Engineering Intern",
    "data science & ml intern": "Data Science & ML Intern",
    "ml engineering intern": "Data Science & ML Intern",
}

_STAGE_SORT_ORDER: dict[str, int] = {
    "offer": 0,
    "interview": 1,
    "replied": 2,
    "sent": 3,
    "scheduled": 4,
    "drafted": 5,
    "bounced": 6,
    "linkedin_only": 7,
}


class SheetsSyncError(RuntimeError):
    """Raised when `gsheets` or `gmail` CLI execution fails."""


@dataclass(frozen=True)
class TrackerRecord:
    domain: str
    company: str
    url: str
    founder: str
    email: str
    role_track: str
    stage: str
    gmail_status: str
    sent_date_ist: str
    reply_status: str
    gdoc_url: str
    subject: str
    wedge_notes: str
    sort_timestamp: str = ""


def read_env_var(name: str, env_file: Optional[Path] = None) -> str:
    """Read an environment variable from `os.environ`, falling back to `.env`."""
    val = os.environ.get(name, "").strip()
    if val:
        return val
    path = env_file or (app_home() / ".env")
    if not path.is_file():
        return ""
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == name:
            return v.strip().strip('"').strip("'")
    return ""


def resolve_cli_bin(name: str, env_var: str = "") -> str:
    """Locate an Antigravity-managed CLI (`gsheets` or `gmail`), preferring PATH auth wrappers."""
    if env_var:
        configured = read_env_var(env_var)
        if configured:
            return configured
    found = shutil.which(name)
    if found:
        return found
    agy_bin = Path.home() / ".gemini" / "antigravity" / "bin" / name
    if agy_bin.is_file():
        return str(agy_bin)
    env_shown = display_path(app_home() / ".env")
    hint = f" (set {env_var} in {env_shown}, or run `warmknock export --csv tracker.csv`)" if env_var else ""
    raise SheetsSyncError(f"{name!r} CLI binary not found in PATH{hint}")


def normalize_role_track(raw: Optional[str], domain: str = "", text_hint: str = "") -> str:
    """Map raw role track strings to one of the 4 canonical internship tracks."""
    cleaned = (raw or "").strip().lower()
    if cleaned in _TRACK_CANONICAL:
        return _TRACK_CANONICAL[cleaned]
    for key, label in _TRACK_CANONICAL.items():
        if key in cleaned:
            return label
    hint = f"{domain} {cleaned} {text_hint}".lower()
    if any(k in hint for k in ("full-stack", "fullstack", "frontend", "react", "ui", "figma")):
        return "Full-Stack Engineering Intern"
    if any(k in hint for k in ("data science", "ml ", "forecast", "model", "calibration")):
        return "Data Science & ML Intern"
    if any(k in hint for k in ("postgres", "lease", "java", "k8s", "kubernetes", "billing", "edi ")):
        return "Backend Engineering Intern"
    return "AI Agents Engineering Intern"


def _clean_cell_text(text: str, max_len: int = 155) -> str:
    """Collapse whitespace/newlines and trim cleanly for readable spreadsheet cells."""
    compact = re.sub(r"\s+", " ", (text or "").replace("`", "")).strip()
    if len(compact) <= max_len:
        return compact
    cut = compact[: max_len - 1].rsplit(" ", 1)[0]
    return (cut or compact[: max_len - 1]) + "…"


def _extract_wedge_notes(rj: dict[str, Any], reason: str = "") -> str:
    flaws = rj.get("flaws_and_gaps") or []
    plan = rj.get("contribution_plan") or []
    stand = rj.get("company_stand") or ""
    if isinstance(flaws, list) and flaws:
        first_flaw = str(flaws[0]).strip()
        if first_flaw:
            return _clean_cell_text(first_flaw, 160)
    if isinstance(plan, list) and plan:
        first_step = str(plan[0]).strip()
        if first_step:
            return _clean_cell_text(first_step, 160)
    if stand:
        return _clean_cell_text(str(stand), 160)
    if reason:
        return _clean_cell_text(reason, 160)
    return "-"


def _format_ist_from_iso(iso_str: Optional[str]) -> str:
    if not iso_str:
        return "-"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_str[:16]


def load_tracker_records(db_path: Path) -> list[TrackerRecord]:
    """Load all tracked companies from `outreach.db` and sort them for the pipeline sheet."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM companies WHERE status != 'queued' ORDER BY rowid").fetchall()
    finally:
        conn.close()

    records: list[TrackerRecord] = []
    for row in rows:
        domain = row["domain"]
        company = (row["company_name"] or domain).strip()
        url = (row["url"] or f"https://{domain}").strip()
        rj: dict[str, Any] = {}
        if row["research_json"]:
            try:
                rj = json.loads(row["research_json"])
            except ValueError:
                rj = {}

        founder = (row["founder_name"] or "").strip() or "Founding Team"
        email = (row["founder_email"] or "").strip()
        status = row["status"]
        raw_stage = (row["stage"] or "").strip().lower()
        stage_source = (row["stage_source"] or "").strip().lower()
        gmail_state = str(rj.get("gmail_state") or "").strip().lower()

        # Determine canonical tracker Stage, Gmail Status, Sent Date (IST), and Reply Status
        if status == "skipped" or gmail_state == "linkedin_only" or not email:
            stage = "linkedin_only"
            email_display = email or "- (LinkedIn)"
            gmail_status = "LinkedIn DM Queue (No Email)"
            sent_date_ist = "-"
            reply_status = "not_sent_yet"
            sort_ts = ""
        elif raw_stage in ("offer", "interview", "replied", "bounced"):
            stage = raw_stage
            email_display = email
            sent_date_ist = str(rj.get("sent_at_ist") or _format_ist_from_iso(row["sent_at"]))
            if stage == "bounced":
                gmail_status = "Delivery Bounced"
                reply_status = "bounced"
            elif stage == "interview":
                gmail_status = "Founder Replied · Call Scheduled"
                reply_status = "call_scheduled"
            else:
                who = f" ({row['replied_by']})" if row["replied_by"] else ""
                gmail_status = f"Founder Replied{who}"
                reply_status = "positive_reply"
            sort_ts = row["replied_at"] or row["stage_at"] or row["sent_at"] or ""
        elif raw_stage == "sent" or gmail_state == "sent":
            stage = "sent"
            email_display = email
            sent_date_ist = str(rj.get("sent_at_ist") or _format_ist_from_iso(row["sent_at"]))
            gmail_status = "Sent in Gmail"
            reply_status = "awaiting_reply"
            sort_ts = sent_date_ist
        elif stage_source == "scheduled" or gmail_state == "scheduled":
            stage = "scheduled"
            email_display = email
            sched_ist = str(rj.get("scheduled_at_ist") or "-")
            sent_date_ist = f"{sched_ist} (sched)" if sched_ist != "-" and "sched" not in sched_ist else sched_ist
            gmail_status = f"Scheduled ({sched_ist} IST)" if sched_ist != "-" else "Scheduled in Gmail"
            reply_status = "not_sent_yet"
            sort_ts = sched_ist
        else:
            stage = "drafted"
            email_display = email
            sent_date_ist = "-"
            gmail_status = "Ready in Gmail Drafts"
            reply_status = "not_sent_yet"
            sort_ts = ""

        subject = str(rj.get("email_subject") or "").strip() or "-"
        role_track = normalize_role_track(rj.get("target_role_track"), domain=domain, text_hint=subject)
        gdoc_url = (row["research_doc_url"] or "").strip()
        wedge_notes = _extract_wedge_notes(rj, reason=row["reason"] or "")

        records.append(
            TrackerRecord(
                domain=domain,
                company=company,
                url=url,
                founder=founder,
                email=email_display,
                role_track=role_track,
                stage=stage,
                gmail_status=gmail_status,
                sent_date_ist=sent_date_ist,
                reply_status=reply_status,
                gdoc_url=gdoc_url,
                subject=subject,
                wedge_notes=wedge_notes,
                sort_timestamp=sort_ts,
            )
        )

    def _sort_key(rec: TrackerRecord) -> tuple[int, str, str]:
        rank = _STAGE_SORT_ORDER.get(rec.stage, 99)
        if rec.stage == "sent":
            # Newest sent at the very top
            inv_ts = "".join(chr(255 - ord(c)) for c in rec.sort_timestamp[:19]) if rec.sort_timestamp else ""
            return (rank, inv_ts, rec.company.lower())
        if rec.stage == "scheduled":
            # Earliest scheduled send first
            return (rank, rec.sort_timestamp, rec.company.lower())
        return (rank, "", rec.company.lower())

    records.sort(key=_sort_key)
    return records


def reconcile_live_gmail(db_path: Path, gmail_bin: Optional[str] = None) -> dict[str, int]:
    """Reconcile `outreach.db` against live Gmail Sent, Scheduled, Drafts, Replies, and Bounces."""
    gbin = gmail_bin or resolve_cli_bin("gmail", "GMAIL_BIN")

    def _run_gmail(args: list[str]) -> Any:
        proc = subprocess.run([gbin, *args, "--json"], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise SheetsSyncError(f"gmail {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
        out = proc.stdout.strip()
        return json.loads(out) if out else []

    sent_msgs = _run_gmail(["readonly", "read", "in:sent newer_than:14d", "--max", "100"])
    sched_stubs = _run_gmail(["readonly", "search", "label:scheduled", "--max", "50"])
    draft_stubs = _run_gmail(["readonly", "drafts", "--max", "100"])
    bounce_msgs = _run_gmail(["readonly", "read", "(from:mailer-daemon OR from:postmaster) newer_than:14d", "--max", "30"])
    inbox_msgs = _run_gmail(["readonly", "read", "in:inbox -from:me newer_than:14d", "--max", "60"])

    sent_by_to: dict[str, dict[str, str]] = {}
    for msg in sent_msgs:
        hdrs = {h["name"].lower(): h.get("value", "") for h in msg.get("payload", {}).get("headers", [])}
        to_email = parseaddr(hdrs.get("to", ""))[1].lower().strip()
        if not to_email or to_email in sent_by_to:
            continue
        dt = parsedate_to_datetime(hdrs["date"]) if hdrs.get("date") else datetime.now(timezone.utc)
        sent_by_to[to_email] = {
            "iso_utc": dt.astimezone(timezone.utc).isoformat(timespec="seconds"),
            "ist_str": dt.astimezone(IST).strftime("%Y-%m-%d %H:%M"),
            "subject": hdrs.get("subject", ""),
            "message_id": msg.get("id", ""),
            "thread_id": msg.get("threadId", ""),
        }

    scheduled_by_to: dict[str, dict[str, str]] = {}
    for stub in sched_stubs:
        mid = stub.get("id", "")
        if not mid:
            continue
        msg = _run_gmail(["readonly", "get", mid])
        hdrs = {h["name"].lower(): h.get("value", "") for h in msg.get("payload", {}).get("headers", [])}
        to_email = parseaddr(hdrs.get("to", ""))[1].lower().strip()
        if not to_email:
            continue
        dt = parsedate_to_datetime(hdrs["date"]) if hdrs.get("date") else datetime.now(timezone.utc)
        scheduled_by_to[to_email] = {
            "ist_str": dt.astimezone(IST).strftime("%Y-%m-%d %H:%M"),
            "subject": hdrs.get("subject", ""),
            "message_id": mid,
            "thread_id": msg.get("threadId", ""),
        }

    draft_ids_live = {d.get("id", "") for d in draft_stubs if d.get("id")}
    bounced_text = " ".join(json.dumps(m) for m in bounce_msgs).lower()

    replies_by_domain: dict[str, tuple[str, str]] = {}
    for msg in inbox_msgs:
        hdrs = {h["name"].lower(): h.get("value", "") for h in msg.get("payload", {}).get("headers", [])}
        subj = hdrs.get("subject", "")
        if not re.match(r"\s*re\s*:", subj, re.I):
            continue
        if hdrs.get("auto-submitted", "no").strip().lower() != "no":
            continue
        sender_name, sender_email = parseaddr(hdrs.get("from", ""))
        if "@" not in sender_email:
            continue
        host = sender_email.lower().rsplit("@", 1)[-1]
        dt = parsedate_to_datetime(hdrs["date"]) if hdrs.get("date") else datetime.now(timezone.utc)
        replies_by_domain[host] = (dt.astimezone(timezone.utc).isoformat(timespec="seconds"), sender_name)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    counts = {"sent": 0, "scheduled": 0, "drafted": 0, "replied": 0, "bounced": 0, "linkedin_only": 0}
    try:
        rows = conn.execute("SELECT * FROM companies WHERE status != 'queued' ORDER BY rowid").fetchall()
        with conn:
            for r in rows:
                dom = r["domain"]
                em = (r["founder_email"] or "").lower().strip()
                rj = json.loads(r["research_json"]) if r["research_json"] else {}
                if r["status"] == "skipped" or not em:
                    rj["gmail_state"] = "linkedin_only"
                    conn.execute("UPDATE companies SET research_json = ? WHERE domain = ?", (json.dumps(rj), dom))
                    counts["linkedin_only"] += 1
                    continue
                if em in bounced_text:
                    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    rj["gmail_state"] = "bounced"
                    conn.execute(
                        "UPDATE companies SET stage = 'bounced', stage_source = 'mailbox', stage_at = ?, research_json = ? WHERE domain = ?",
                        (now_iso, json.dumps(rj), dom),
                    )
                    counts["bounced"] += 1
                elif dom in replies_by_domain:
                    rep_iso, who = replies_by_domain[dom]
                    rj["gmail_state"] = "replied"
                    conn.execute(
                        "UPDATE companies SET stage = 'replied', stage_source = 'mailbox', stage_at = ?, replied_at = COALESCE(replied_at, ?), replied_by = COALESCE(replied_by, ?), research_json = ? WHERE domain = ?",
                        (rep_iso, rep_iso, who or None, json.dumps(rj), dom),
                    )
                    counts["replied"] += 1
                elif em in sent_by_to:
                    s = sent_by_to[em]
                    rj["gmail_state"] = "sent"
                    rj["sent_at_ist"] = s["ist_str"]
                    if s["subject"]:
                        rj["email_subject"] = s["subject"]
                    conn.execute(
                        "UPDATE companies SET stage = 'sent', stage_source = 'mailbox', stage_at = ?, sent_at = ?, research_json = ? WHERE domain = ?",
                        (s["iso_utc"], s["iso_utc"], json.dumps(rj), dom),
                    )
                    counts["sent"] += 1
                elif em in scheduled_by_to:
                    sc = scheduled_by_to[em]
                    rj["gmail_state"] = "scheduled"
                    rj["scheduled_at_ist"] = sc["ist_str"]
                    if sc["subject"]:
                        rj["email_subject"] = sc["subject"]
                    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    conn.execute(
                        "UPDATE companies SET stage = 'draft gone', stage_source = 'scheduled', stage_at = ?, research_json = ? WHERE domain = ?",
                        (now_iso, json.dumps(rj), dom),
                    )
                    counts["scheduled"] += 1
                else:
                    if r["draft_id"] in draft_ids_live:
                        rj["gmail_state"] = "drafted"
                    conn.execute("UPDATE companies SET research_json = ? WHERE domain = ?", (json.dumps(rj), dom))
                    counts["drafted"] += 1
    finally:
        conn.close()
    return counts


def _escape_formula_str(val: str) -> str:
    return val.replace('"', '""')


def build_pipeline_rows(records: Sequence[TrackerRecord]) -> list[list[Any]]:
    """Build the 2D array (header + all company rows) for `'Pipeline Tracker'`."""
    rows: list[list[Any]] = [list(PIPELINE_HEADERS)]
    for idx, rec in enumerate(records, start=1):
        row_num = idx + 1  # Row 1 is header, data starts at Row 2
        website_formula = f'=HYPERLINK("{_escape_formula_str(rec.url)}", "{_escape_formula_str(rec.domain)}")'
        followup_formula = (
            f'=IF(AND(H{row_num}="sent", K{row_num}="awaiting_reply", J{row_num}<>"", J{row_num}<>"-"), '
            f'TEXT(IF(ISNUMBER(J{row_num}), INT(J{row_num}), DATEVALUE(LEFT(J{row_num}, 10))) + 5, "yyyy-mm-dd"), "-")'
        )
        gdoc_formula = (
            f'=HYPERLINK("{_escape_formula_str(rec.gdoc_url)}", "Open GDoc")'
            if rec.gdoc_url
            else "-"
        )
        rows.append([
            idx,
            rec.company,
            rec.domain,
            website_formula,
            rec.founder,
            rec.email,
            rec.role_track,
            rec.stage,
            rec.gmail_status,
            rec.sent_date_ist,
            rec.reply_status,
            followup_formula,
            gdoc_formula,
            rec.subject,
            rec.wedge_notes,
        ])
    return rows


def build_dashboard_rows(
    total_companies: int,
    *,
    owner_name: str = "",
    owner_email: str = "",
) -> list[list[Any]]:
    """Build the 2D array (`A1:F14`) for `'Dashboard & KPIs'` using live formulas."""
    end_row = max(2, total_companies + 1)
    pt = f"'{PIPELINE_TAB}'"
    title_prefix = f"{owner_name.strip()} — " if owner_name.strip() else ""
    account_part = f"  ·  Account: {owner_email.strip()}" if owner_email.strip() else ""

    def _track_breakdown_formula(row_num: int) -> str:
        return (
            f'=COUNTIFS({pt}!G2:G{end_row}, D{row_num}, {pt}!H2:H{end_row}, "sent") & " sent · " & '
            f'COUNTIFS({pt}!G2:G{end_row}, D{row_num}, {pt}!H2:H{end_row}, "scheduled") & " sched · " & '
            f'COUNTIFS({pt}!G2:G{end_row}, D{row_num}, {pt}!H2:H{end_row}, "drafted") & " draft"'
            f' & IF(COUNTIFS({pt}!G2:G{end_row}, D{row_num}, {pt}!H2:H{end_row}, "linkedin_only")>0, '
            f'" · " & COUNTIFS({pt}!G2:G{end_row}, D{row_num}, {pt}!H2:H{end_row}, "linkedin_only") & " LI", "")'
        )

    return [
        [f"{title_prefix}WarmKnock Startup Engineering Outreach & CRM Executive Dashboard", "", "", "", "", ""],
        [
            f"Live Formula Rollup from {pt} ({total_companies} Startups){account_part}  ·  IST (+05:30)",
            "", "", "", "", "",
        ],
        ["", "", "", "", "", ""],
        ["Pipeline KPI", "Live Count", "Share / Operational Notes", "Internship Role Track", "Total", "Sent / Draft Breakdown"],
        [
            "Total Startups Tracked",
            f"=COUNTA({pt}!B2:B{end_row})",
            "100% bespoke GDoc proposal + technical teardown",
            "AI Agents Engineering Intern",
            f"=COUNTIF({pt}!G2:G{end_row}, D5)",
            _track_breakdown_formula(5),
        ],
        [
            "Emails Sent (Live)",
            f'=COUNTIF({pt}!H2:H{end_row}, "sent")',
            '=IF($B$5>0, TEXT(B6/$B$5, "0.0%") & " delivered in Gmail Sent", "-")',
            "Backend Engineering Intern",
            f"=COUNTIF({pt}!G2:G{end_row}, D6)",
            _track_breakdown_formula(6),
        ],
        [
            "Scheduled in Gmail (Queued)",
            f'=COUNTIF({pt}!H2:H{end_row}, "scheduled")',
            '=IF($B$5>0, TEXT(B7/$B$5, "0.0%") & " queued in Scheduled Send", "-")',
            "Full-Stack Engineering Intern",
            f"=COUNTIF({pt}!G2:G{end_row}, D7)",
            _track_breakdown_formula(7),
        ],
        [
            "Ready in Gmail Drafts",
            f'=COUNTIF({pt}!H2:H{end_row}, "drafted")',
            '=IF($B$5>0, TEXT(B8/$B$5, "0.0%") & " ready for manual send", "-")',
            "Data Science & ML Intern",
            f"=COUNTIF({pt}!G2:G{end_row}, D8)",
            _track_breakdown_formula(8),
        ],
        [
            "Replies Received",
            f'=COUNTIF({pt}!H2:H{end_row}, "replied")+COUNTIF({pt}!H2:H{end_row}, "interview")+COUNTIF({pt}!H2:H{end_row}, "offer")',
            '=IF(B6>0, TEXT(B9/B6, "0.0%") & " reply rate on sent", "0.0% reply rate")',
            "All Tracks Total",
            "=SUM(E5:E8)",
            f'=COUNTIF({pt}!H2:H{end_row}, "sent") & " sent · " & COUNTIF({pt}!H2:H{end_row}, "scheduled") & " sched · " & COUNTIF({pt}!H2:H{end_row}, "drafted") & " draft · " & COUNTIF({pt}!H2:H{end_row}, "linkedin_only") & " LI"',
        ],
        [
            "Calls / Interviews Scheduled",
            f'=COUNTIF({pt}!K2:K{end_row}, "call_scheduled")+COUNTIF({pt}!H2:H{end_row}, "interview")',
            "15-minute founder intro chats booked",
            "", "", "",
        ],
        [
            "Bounced / Undeliverable",
            f'=COUNTIF({pt}!H2:H{end_row}, "bounced")',
            "Mailer-daemon / postmaster delivery checks",
            "CRM & Guardrail Integration",
            "Status",
            "Endpoint / Sync Command",
        ],
        [
            "LinkedIn Queue (No Email)",
            f'=COUNTIF({pt}!H2:H{end_row}, "linkedin_only")',
            "Founder LinkedIn DM + GDoc teardown ready",
            "Gmail Outbound Policy",
            "Draft-Only",
            "Zero auto-send; human-reviewed sends only",
        ],
        [
            "Follow-Ups Due Now",
            f'=COUNTIFS({pt}!H2:H{end_row}, "sent", {pt}!K2:K{end_row}, "awaiting_reply", {pt}!L2:L{end_row}, "<=" & TEXT(TODAY(), "yyyy-mm-dd"))',
            f'=COUNTIFS({pt}!H2:H{end_row}, "sent", {pt}!K2:K{end_row}, "awaiting_reply") & " active threads (+5d follow-up window)"',
            "Streak CRM MCP Server",
            "Configured",
            "https://api.streak.com/mcp (OAuth + 58-box CSV)",
        ],
        [
            "",
            "",
            "",
            "Google Sheets Live Sync",
            "Active",
            "warmknock sync-sheet  |  warmknock sync-streak",
        ],
    ]


def hex_to_rgb(hex_color: str) -> dict[str, float]:
    """Convert `#RRGGBB` hex string to Google Sheets v4 float RGB dict."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected 6-char hex color, got {hex_color!r}")
    return {
        "red": round(int(h[0:2], 16) / 255.0, 4),
        "green": round(int(h[2:4], 16) / 255.0, 4),
        "blue": round(int(h[4:6], 16) / 255.0, 4),
    }


def _border_side(hex_color: str = "#e2e8f0", style: str = "SOLID") -> dict[str, Any]:
    return {"style": style, "color": hex_to_rgb(hex_color)}


def build_styling_raw_batch(
    pipeline_sheet_id: int,
    dashboard_sheet_id: int,
    total_companies: int,
    existing_cond_rule_counts: Optional[dict[int, int]] = None,
) -> dict[str, Any]:
    """Build a complete Google Sheets v4 `BatchUpdateSpreadsheetRequest` for both tabs."""
    end_row = max(2, total_companies + 1)  # 0-based exclusive endRowIndex for data rows (header=0, 58 rows -> 59)
    reqs: list[dict[str, Any]] = []

    # Remove stale conditional formatting rules on re-sync so rules stay idempotent
    for sid, count in (existing_cond_rule_counts or {}).items():
        for idx in range(count - 1, -1, -1):
            reqs.append({"deleteConditionalFormatRule": {"sheetId": sid, "index": idx}})

    # Set spreadsheet timezone to IST and clean Roboto theme
    reqs.append({
        "updateSpreadsheetProperties": {
            "properties": {"locale": "en_US", "timeZone": "Asia/Kolkata"},
            "fields": "locale,timeZone",
        }
    })

    # 1. Pipeline Tracker sheet properties: freeze Row 1 + Columns A-B (Company), trim grid cleanly, Navy tab color
    reqs.append({
        "updateSheetProperties": {
            "properties": {
                "sheetId": pipeline_sheet_id,
                "gridProperties": {
                    "rowCount": max(end_row + 15, 75),
                    "columnCount": 15,
                    "frozenRowCount": 1,
                    "frozenColumnCount": 2,
                },
                "tabColor": hex_to_rgb("#1e40af"),
            },
            "fields": "gridProperties(rowCount,columnCount,frozenRowCount,frozenColumnCount),tabColor",
        }
    })

    # 2. Dashboard & KPIs sheet properties
    reqs.append({
        "updateSheetProperties": {
            "properties": {
                "sheetId": dashboard_sheet_id,
                "gridProperties": {
                    "rowCount": 24,
                    "columnCount": 6,
                    "frozenRowCount": 2,
                    "hideGridlines": True,
                },
                "tabColor": hex_to_rgb("#166534"),
            },
            "fields": "gridProperties(rowCount,columnCount,frozenRowCount,hideGridlines),tabColor",
        }
    })

    # 3. Pipeline Tracker base body style (A2:O{end_row}) + alternating soft row backgrounds
    reqs.append({
        "repeatCell": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 1,
                "endRowIndex": end_row,
                "startColumnIndex": 0,
                "endColumnIndex": 15,
            },
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb("#ffffff"),
                    "verticalAlignment": "MIDDLE",
                    "wrapStrategy": "CLIP",
                    "padding": {"top": 4, "bottom": 4, "left": 6, "right": 6},
                    "textFormat": {
                        "fontFamily": "Roboto",
                        "fontSize": 10,
                        "bold": False,
                        "foregroundColor": hex_to_rgb("#1f2937"),
                    },
                }
            },
            "fields": "userEnteredFormat(backgroundColor,verticalAlignment,wrapStrategy,padding,textFormat)",
        }
    })

    # Subtle zebra tint on even index rows (row 3, 5, 7... -> 0-based index 2, 4, 6...)
    for r_idx in range(2, end_row, 2):
        reqs.append({
            "repeatCell": {
                "range": {
                    "sheetId": pipeline_sheet_id,
                    "startRowIndex": r_idx,
                    "endRowIndex": r_idx + 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": 15,
                },
                "cell": {"userEnteredFormat": {"backgroundColor": hex_to_rgb("#f8fafc")}},
                "fields": "userEnteredFormat.backgroundColor",
            }
        })

    # 4. Pipeline Tracker Header Row (A1:O1): Dark Navy #0f172a bg, #ffffff bold 10.5pt Roboto
    reqs.append({
        "repeatCell": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 0,
                "endRowIndex": 1,
                "startColumnIndex": 0,
                "endColumnIndex": 15,
            },
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb("#0f172a"),
                    "verticalAlignment": "MIDDLE",
                    "horizontalAlignment": "LEFT",
                    "wrapStrategy": "WRAP",
                    "padding": {"top": 6, "bottom": 6, "left": 6, "right": 6},
                    "textFormat": {
                        "fontFamily": "Roboto",
                        "fontSize": 11,
                        "bold": True,
                        "foregroundColor": hex_to_rgb("#ffffff"),
                    },
                }
            },
            "fields": "userEnteredFormat(backgroundColor,verticalAlignment,horizontalAlignment,wrapStrategy,padding,textFormat)",
        }
    })
    # Exact 10.5pt isn't an int in Google Sheets `fontSize` (int32 in Sheets v4 REST proto! Note: Google Docs supports 10.5 float, Google Sheets v4 proto `TextFormat.fontSize` is int32!). Let's use 11pt on header and 10pt on body so raw-batch never rejects float fontSize!

    # Center-aligned columns on Pipeline Tracker: A(0), H(7), J(9), K(10), L(11), M(12)
    for col_idx in (0, 7, 9, 10, 11, 12):
        reqs.append({
            "repeatCell": {
                "range": {
                    "sheetId": pipeline_sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": end_row,
                    "startColumnIndex": col_idx,
                    "endColumnIndex": col_idx + 1,
                },
                "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
                "fields": "userEnteredFormat.horizontalAlignment",
            }
        })

    # Bold Company names (Column B = index 1)
    reqs.append({
        "repeatCell": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 1,
                "endRowIndex": end_row,
                "startColumnIndex": 1,
                "endColumnIndex": 2,
            },
            "cell": {"userEnteredFormat": {"textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": True, "foregroundColor": hex_to_rgb("#0f172a")}}},
            "fields": "userEnteredFormat.textFormat",
        }
    })

    # Hyperlink styling on Website (D=3) and Proposal Doc (M=12)
    for col_idx in (3, 12):
        reqs.append({
            "repeatCell": {
                "range": {
                    "sheetId": pipeline_sheet_id,
                    "startRowIndex": 1,
                    "endRowIndex": end_row,
                    "startColumnIndex": col_idx,
                    "endColumnIndex": col_idx + 1,
                },
                "cell": {
                    "userEnteredFormat": {
                        "textFormat": {
                            "fontFamily": "Roboto",
                            "fontSize": 10,
                            "bold": col_idx == 12,
                            "underline": True,
                            "foregroundColor": hex_to_rgb("#1d4ed8"),
                        }
                    }
                },
                "fields": "userEnteredFormat.textFormat",
            }
        })

    # Wrap text on Subject (N=13) and Technical Wedge & Notes (O=14)
    reqs.append({
        "repeatCell": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 1,
                "endRowIndex": end_row,
                "startColumnIndex": 13,
                "endColumnIndex": 15,
            },
            "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP"}},
            "fields": "userEnteredFormat.wrapStrategy",
        }
    })

    # 5. Explicit Column Widths & Row Heights on Pipeline Tracker
    col_widths = [44, 150, 148, 152, 180, 210, 208, 125, 220, 155, 140, 120, 108, 320, 420]
    for c_idx, px in enumerate(col_widths):
        reqs.append({
            "updateDimensionProperties": {
                "range": {
                    "sheetId": pipeline_sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": c_idx,
                    "endIndex": c_idx + 1,
                },
                "properties": {"pixelSize": px},
                "fields": "pixelSize",
            }
        })
    # Header row height 38px, body rows 36px
    reqs.append({
        "updateDimensionProperties": {
            "range": {"sheetId": pipeline_sheet_id, "dimension": "ROWS", "startIndex": 0, "endIndex": 1},
            "properties": {"pixelSize": 38},
            "fields": "pixelSize",
        }
    })
    reqs.append({
        "updateDimensionProperties": {
            "range": {"sheetId": pipeline_sheet_id, "dimension": "ROWS", "startIndex": 1, "endIndex": end_row},
            "properties": {"pixelSize": 36},
            "fields": "pixelSize",
        }
    })

    # 6. Subtle borders across A1:O{end_row}
    reqs.append({
        "updateBorders": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 0,
                "endRowIndex": end_row,
                "startColumnIndex": 0,
                "endColumnIndex": 15,
            },
            "top": _border_side("#cbd5e1"),
            "bottom": _border_side("#cbd5e1"),
            "left": _border_side("#e2e8f0"),
            "right": _border_side("#e2e8f0"),
            "innerHorizontal": _border_side("#e2e8f0"),
            "innerVertical": _border_side("#f1f5f9"),
        }
    })

    # 7. Dropdown Data Validation on Stage (H2:H{end_row}) and Reply Status (K2:K{end_row})
    reqs.append({
        "setDataValidation": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 1,
                "endRowIndex": end_row,
                "startColumnIndex": 7,
                "endColumnIndex": 8,
            },
            "rule": {
                "condition": {
                    "type": "ONE_OF_LIST",
                    "values": [{"userEnteredValue": v} for v in STAGE_VALIDATION_VALUES],
                },
                "strict": True,
                "showCustomUi": True,
            },
        }
    })
    reqs.append({
        "setDataValidation": {
            "range": {
                "sheetId": pipeline_sheet_id,
                "startRowIndex": 1,
                "endRowIndex": end_row,
                "startColumnIndex": 10,
                "endColumnIndex": 11,
            },
            "rule": {
                "condition": {
                    "type": "ONE_OF_LIST",
                    "values": [{"userEnteredValue": v} for v in REPLY_VALIDATION_VALUES],
                },
                "strict": True,
                "showCustomUi": True,
            },
        }
    })

    # 8. Conditional Formatting Rules on Stage (col 7) & Reply Status (col 10)
    status_ranges = [
        {"sheetId": pipeline_sheet_id, "startRowIndex": 1, "endRowIndex": end_row, "startColumnIndex": 7, "endColumnIndex": 8},
        {"sheetId": pipeline_sheet_id, "startRowIndex": 1, "endRowIndex": end_row, "startColumnIndex": 10, "endColumnIndex": 11},
    ]
    color_rules = [
        # Soft blue: sent & awaiting_reply
        ("sent", "#dbeafe", "#1e40af"),
        ("awaiting_reply", "#dbeafe", "#1e40af"),
        # Soft indigo: scheduled
        ("scheduled", "#e0e7ff", "#3730a3"),
        # Soft amber: drafted
        ("drafted", "#fef3c7", "#92400e"),
        # Soft neutral slate: not_sent_yet / no_openings
        ("not_sent_yet", "#f1f5f9", "#475569"),
        ("no_openings", "#f3f4f6", "#6b7280"),
        # Soft emerald: replied / interview / offer / positive_reply / call_scheduled
        ("replied", "#dcfce7", "#166534"),
        ("interview", "#dcfce7", "#166534"),
        ("offer", "#dcfce7", "#166534"),
        ("positive_reply", "#dcfce7", "#166534"),
        ("call_scheduled", "#dcfce7", "#166534"),
        # Soft red: bounced
        ("bounced", "#fee2e2", "#991b1b"),
        # Soft purple: linkedin_only
        ("linkedin_only", "#f3e8ff", "#6b21a8"),
    ]
    for idx, (val, bg_hex, fg_hex) in enumerate(color_rules):
        reqs.append({
            "addConditionalFormatRule": {
                "rule": {
                    "ranges": status_ranges,
                    "booleanRule": {
                        "condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": val}]},
                        "format": {
                            "backgroundColor": hex_to_rgb(bg_hex),
                            "textFormat": {"bold": True, "foregroundColor": hex_to_rgb(fg_hex)},
                        },
                    },
                },
                "index": idx,
            }
        })

    # 9. Dashboard & KPIs styling (A1:F14)
    # Unmerge A1:F2 first so re-syncs never fail on already-merged cells, then merge A1:F1 and A2:F2
    reqs.append({
        "unmergeCells": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 0, "endRowIndex": 3, "startColumnIndex": 0, "endColumnIndex": 6}
        }
    })
    reqs.append({
        "mergeCells": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 6},
            "mergeType": "MERGE_ALL",
        }
    })
    reqs.append({
        "mergeCells": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 1, "endRowIndex": 2, "startColumnIndex": 0, "endColumnIndex": 6},
            "mergeType": "MERGE_ALL",
        }
    })

    # Base Dashboard canvas A1:F20
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 0, "endRowIndex": 20, "startColumnIndex": 0, "endColumnIndex": 6},
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb("#ffffff"),
                    "verticalAlignment": "MIDDLE",
                    "padding": {"top": 5, "bottom": 5, "left": 10, "right": 10},
                    "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "foregroundColor": hex_to_rgb("#1f2937")},
                }
            },
            "fields": "userEnteredFormat(backgroundColor,verticalAlignment,padding,textFormat)",
        }
    })
    # Title Banner A1:F1
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 6},
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb("#0f172a"),
                    "horizontalAlignment": "LEFT",
                    "textFormat": {"fontFamily": "Roboto", "fontSize": 13, "bold": True, "foregroundColor": hex_to_rgb("#ffffff")},
                }
            },
            "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
        }
    })
    # Subtitle Bar A2:F2
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 1, "endRowIndex": 2, "startColumnIndex": 0, "endColumnIndex": 6},
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb("#f1f5f9"),
                    "horizontalAlignment": "LEFT",
                    "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": False, "foregroundColor": hex_to_rgb("#475569")},
                }
            },
            "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
        }
    })
    # Section Table Headers: A4:C4 and D4:F4 and D11:F11
    for sr, er, sc, ec in ((3, 4, 0, 3), (3, 4, 3, 6), (10, 11, 3, 6)):
        reqs.append({
            "repeatCell": {
                "range": {"sheetId": dashboard_sheet_id, "startRowIndex": sr, "endRowIndex": er, "startColumnIndex": sc, "endColumnIndex": ec},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": hex_to_rgb("#1e293b"),
                        "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": True, "foregroundColor": hex_to_rgb("#ffffff")},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat)",
            }
        })

    # KPI Metric Labels bold (A5:A13) & Live Counts bold centered (B5:B13)
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 4, "endRowIndex": 13, "startColumnIndex": 0, "endColumnIndex": 1},
            "cell": {"userEnteredFormat": {"backgroundColor": hex_to_rgb("#f8fafc"), "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": True, "foregroundColor": hex_to_rgb("#0f172a")}}},
            "fields": "userEnteredFormat(backgroundColor,textFormat)",
        }
    })
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 4, "endRowIndex": 13, "startColumnIndex": 1, "endColumnIndex": 2},
            "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER", "textFormat": {"fontFamily": "Roboto", "fontSize": 11, "bold": True, "foregroundColor": hex_to_rgb("#1e3a8a")}}},
            "fields": "userEnteredFormat(horizontalAlignment,textFormat)",
        }
    })
    # Color-accent key KPI count cells: Sent (B6 -> soft blue), Scheduled (B7 -> soft indigo), Drafts (B8 -> soft amber), Replies (B9 -> soft emerald), LinkedIn (B12 -> soft purple)
    kpi_accents = [
        (5, "#dbeafe", "#1e40af"),
        (6, "#e0e7ff", "#3730a3"),
        (7, "#fef3c7", "#92400e"),
        (8, "#dcfce7", "#166534"),
        (11, "#f3e8ff", "#6b21a8"),
    ]
    for r_i, bg_c, fg_c in kpi_accents:
        reqs.append({
            "repeatCell": {
                "range": {"sheetId": dashboard_sheet_id, "startRowIndex": r_i, "endRowIndex": r_i + 1, "startColumnIndex": 1, "endColumnIndex": 2},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": hex_to_rgb(bg_c),
                        "horizontalAlignment": "CENTER",
                        "textFormat": {"fontFamily": "Roboto", "fontSize": 11, "bold": True, "foregroundColor": hex_to_rgb(fg_c)},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
            }
        })

    # Track Breakdown counts centered bold (E5:E9) & Totals row (D9:F9)
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 4, "endRowIndex": 9, "startColumnIndex": 4, "endColumnIndex": 5},
            "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER", "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": True, "foregroundColor": hex_to_rgb("#0f172a")}}},
            "fields": "userEnteredFormat(horizontalAlignment,textFormat)",
        }
    })
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 8, "endRowIndex": 9, "startColumnIndex": 3, "endColumnIndex": 6},
            "cell": {"userEnteredFormat": {"backgroundColor": hex_to_rgb("#eff6ff"), "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": True, "foregroundColor": hex_to_rgb("#1e3a8a")}}},
            "fields": "userEnteredFormat(backgroundColor,textFormat)",
        }
    })
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 8, "endRowIndex": 9, "startColumnIndex": 4, "endColumnIndex": 5},
            "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
            "fields": "userEnteredFormat.horizontalAlignment",
        }
    })
    # Status pill column on CRM card (E12:E14)
    reqs.append({
        "repeatCell": {
            "range": {"sheetId": dashboard_sheet_id, "startRowIndex": 11, "endRowIndex": 14, "startColumnIndex": 4, "endColumnIndex": 5},
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb("#dcfce7"),
                    "horizontalAlignment": "CENTER",
                    "textFormat": {"fontFamily": "Roboto", "fontSize": 10, "bold": True, "foregroundColor": hex_to_rgb("#166534")},
                }
            },
            "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
        }
    })

    # Borders around Dashboard tables: A4:C13, D4:F9, D11:F14
    for sr, er, sc, ec in ((3, 13, 0, 3), (3, 9, 3, 6), (10, 14, 3, 6)):
        reqs.append({
            "updateBorders": {
                "range": {"sheetId": dashboard_sheet_id, "startRowIndex": sr, "endRowIndex": er, "startColumnIndex": sc, "endColumnIndex": ec},
                "top": _border_side("#cbd5e1"),
                "bottom": _border_side("#cbd5e1"),
                "left": _border_side("#cbd5e1"),
                "right": _border_side("#cbd5e1"),
                "innerHorizontal": _border_side("#e2e8f0"),
                "innerVertical": _border_side("#e2e8f0"),
            }
        })

    # Dashboard column widths & row heights
    dash_widths = [235, 115, 340, 245, 110, 380]
    for c_idx, px in enumerate(dash_widths):
        reqs.append({
            "updateDimensionProperties": {
                "range": {"sheetId": dashboard_sheet_id, "dimension": "COLUMNS", "startIndex": c_idx, "endIndex": c_idx + 1},
                "properties": {"pixelSize": px},
                "fields": "pixelSize",
            }
        })
    reqs.append({
        "updateDimensionProperties": {
            "range": {"sheetId": dashboard_sheet_id, "dimension": "ROWS", "startIndex": 0, "endIndex": 1},
            "properties": {"pixelSize": 42},
            "fields": "pixelSize",
        }
    })
    reqs.append({
        "updateDimensionProperties": {
            "range": {"sheetId": dashboard_sheet_id, "dimension": "ROWS", "startIndex": 1, "endIndex": 2},
            "properties": {"pixelSize": 28},
            "fields": "pixelSize",
        }
    })
    reqs.append({
        "updateDimensionProperties": {
            "range": {"sheetId": dashboard_sheet_id, "dimension": "ROWS", "startIndex": 2, "endIndex": 3},
            "properties": {"pixelSize": 14},
            "fields": "pixelSize",
        }
    })
    reqs.append({
        "updateDimensionProperties": {
            "range": {"sheetId": dashboard_sheet_id, "dimension": "ROWS", "startIndex": 3, "endIndex": 14},
            "properties": {"pixelSize": 32},
            "fields": "pixelSize",
        }
    })

    return {"requests": reqs}


@dataclass(frozen=True)
class SyncResult:
    spreadsheet_id: str
    spreadsheet_url: str
    total: int
    stage_counts: dict[str, int]
    track_counts: dict[str, int]


def _run_gsheets(gsheets_bin: str, args: list[str], expect_json: bool = False) -> Any:
    proc = subprocess.run([gsheets_bin, *args], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise SheetsSyncError(f"gsheets {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    if expect_json:
        return json.loads(proc.stdout)
    return proc.stdout.strip()


def ensure_spreadsheet_tabs(gsheets_bin: str, spreadsheet_id: str) -> tuple[int, int, dict[int, int]]:
    """Ensure `Pipeline Tracker` and `Dashboard & KPIs` tabs exist and return their sheet IDs."""
    info = _run_gsheets(gsheets_bin, ["readonly", "info", spreadsheet_id, "--json"], expect_json=True)
    sheets = info.get("sheets", [])
    by_title: dict[str, int] = {}
    cond_counts: dict[int, int] = {}
    for s in sheets:
        props = s.get("properties", {})
        sid = int(props.get("sheetId", 0))
        by_title[props.get("title", "")] = sid
        cond_counts[sid] = len(s.get("conditionalFormats", []) or [])

    if PIPELINE_TAB not in by_title:
        if "Sheet1" in by_title:
            sid0 = by_title.pop("Sheet1")
            _run_gsheets(gsheets_bin, ["mutate", "rename-sheet", spreadsheet_id, "--sheet-id", str(sid0), "--title", PIPELINE_TAB])
            by_title[PIPELINE_TAB] = sid0
        elif "Sheet 1" in by_title:
            sid0 = by_title.pop("Sheet 1")
            _run_gsheets(gsheets_bin, ["mutate", "rename-sheet", spreadsheet_id, "--sheet-id", str(sid0), "--title", PIPELINE_TAB])
            by_title[PIPELINE_TAB] = sid0
        else:
            _run_gsheets(gsheets_bin, ["mutate", "add-sheet", spreadsheet_id, "--title", PIPELINE_TAB])

    if DASHBOARD_TAB not in by_title:
        _run_gsheets(gsheets_bin, ["mutate", "add-sheet", spreadsheet_id, "--title", DASHBOARD_TAB])

    # Re-fetch to guarantee exact sheetIds
    info = _run_gsheets(gsheets_bin, ["readonly", "info", spreadsheet_id, "--json"], expect_json=True)
    by_title = {}
    cond_counts = {}
    for s in info.get("sheets", []):
        props = s.get("properties", {})
        sid = int(props.get("sheetId", 0))
        by_title[props.get("title", "")] = sid
        cond_counts[sid] = len(s.get("conditionalFormats", []) or [])

    return by_title[PIPELINE_TAB], by_title[DASHBOARD_TAB], cond_counts


def create_tracker_spreadsheet(gsheets_bin: Optional[str] = None, title: str = DEFAULT_SHEET_TITLE) -> str:
    """Create a brand-new private Google Sheet and return its spreadsheet ID."""
    gbin = gsheets_bin or resolve_cli_bin("gsheets", "GSHEETS_BIN")
    out = _run_gsheets(gbin, ["mutate", "create", "--title", title])
    m = re.search(r"ID:\s*([A-Za-z0-9_-]+)", out)
    if not m:
        raise SheetsSyncError(f"Could not parse spreadsheet ID from gsheets output: {out!r}")
    return m.group(1)


def summarize_records(records: Sequence[TrackerRecord]) -> tuple[dict[str, int], dict[str, int]]:
    stage_counts = {s: 0 for s in STAGE_VALIDATION_VALUES}
    track_counts = {t: 0 for t in ROLE_TRACKS}
    for r in records:
        stage_counts[r.stage] = stage_counts.get(r.stage, 0) + 1
        track_counts[r.role_track] = track_counts.get(r.role_track, 0) + 1
    return stage_counts, track_counts


def sync_google_sheet(
    db_path: Path,
    spreadsheet_id: Optional[str] = None,
    *,
    gsheets_bin: Optional[str] = None,
    create_if_missing: bool = False,
    dry_run: bool = False,
) -> SyncResult:
    """Sync all companies from `outreach.db` into the Master Google Sheet."""
    records = load_tracker_records(db_path)
    stage_counts, track_counts = summarize_records(records)
    sid = (spreadsheet_id or read_env_var("GSHEET_TRACKER_ID")).strip()

    if dry_run:
        fake_id = sid or "DRY_RUN_SHEET_ID"
        return SyncResult(
            spreadsheet_id=fake_id,
            spreadsheet_url=f"https://docs.google.com/spreadsheets/d/{fake_id}/edit",
            total=len(records),
            stage_counts=stage_counts,
            track_counts=track_counts,
        )

    gbin = gsheets_bin or resolve_cli_bin("gsheets", "GSHEETS_BIN")
    if not sid:
        if not create_if_missing:
            env_shown = display_path(app_home() / ".env")
            raise SheetsSyncError(
                f"No Google Sheet ID configured. Set GSHEET_TRACKER_ID in {env_shown} or pass --sheet-id / --create."
            )
        sid = create_tracker_spreadsheet(gbin, DEFAULT_SHEET_TITLE)

    pipeline_sid, dashboard_sid, cond_counts = ensure_spreadsheet_tabs(gbin, sid)
    pipeline_rows = build_pipeline_rows(records)
    dashboard_rows = build_dashboard_rows(len(records))

    batch_ops = [
        {"op": "write", "range": f"'{PIPELINE_TAB}'!A1:O{len(pipeline_rows)}", "data": pipeline_rows},
        {"op": "write", "range": f"'{DASHBOARD_TAB}'!A1:F{len(dashboard_rows)}", "data": dashboard_rows},
    ]
    raw_style = build_styling_raw_batch(pipeline_sid, dashboard_sid, len(records), cond_counts)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        batch_file = tmp / "batch_write.json"
        style_file = tmp / "raw_style.json"
        batch_file.write_text(json.dumps(batch_ops, ensure_ascii=False), encoding="utf-8")
        style_file.write_text(json.dumps(raw_style, ensure_ascii=False), encoding="utf-8")
        _run_gsheets(gbin, ["mutate", "batch", sid, "-f", str(batch_file)])
        _run_gsheets(gbin, ["mutate", "raw-batch", sid, "-f", str(style_file)])

    return SyncResult(
        spreadsheet_id=sid,
        spreadsheet_url=f"https://docs.google.com/spreadsheets/d/{sid}/edit",
        total=len(records),
        stage_counts=stage_counts,
        track_counts=track_counts,
    )
