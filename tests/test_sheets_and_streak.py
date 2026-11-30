"""Unit tests for Google Sheets Master Tracker (`warmknock/sheets_tracker.py`), Streak CRM (`warmknock/streak_sync.py`), and CLI."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from warmknock import cli as cli_main
from warmknock.db import Database
from warmknock.sheets_tracker import (
    DASHBOARD_TAB,
    PIPELINE_HEADERS,
    PIPELINE_TAB,
    REPLY_VALIDATION_VALUES,
    ROLE_TRACKS,
    STAGE_VALIDATION_VALUES,
    build_dashboard_rows,
    build_pipeline_rows,
    build_styling_raw_batch,
    hex_to_rgb,
    load_tracker_records,
    normalize_role_track,
    sync_google_sheet,
)
from warmknock.streak_sync import (
    STREAK_CSV_COLUMNS,
    STREAK_MCP_URL,
    StreakClient,
    build_streak_mcp_payloads,
    compute_followup_due,
    export_streak_csv,
    split_contact_name,
    sync_to_streak,
)


def _seed_sample_db(db_path: Path) -> Database:
    db = Database(db_path)

    # 1. Drafted startup
    db.mark_drafted(
        "macadamialabs.com",
        "https://macadamialabs.com",
        "yc",
        company_name="Macadamia",
        founder_name="Abel Van Steenweghen",
        founder_email="founders@macadamialabs.com",
        email_source="site",
        draft_id="r-draft-1",
    )
    db.save_research(
        "macadamialabs.com",
        "https://docs.google.com/document/d/doc_macadamia/edit",
        json.dumps({
            "target_role_track": "ai agents engineering intern",
            "email_subject": "autocad p&id spec sync + ai agents intern at macadamia",
            "flaws_and_gaps": ["DWG layer validation race under concurrent revisions"],
            "gmail_state": "drafted",
        }),
    )

    # 2. Sent startup (older)
    db.mark_drafted(
        "infer.so",
        "https://infer.so",
        "yc",
        company_name="Infer",
        founder_name="Vaibhav",
        founder_email="vaibhav@infer.so",
        email_source="site",
        draft_id="r-sent-1",
    )
    db.set_stage("infer.so", "sent", "mailbox", at="2026-11-28T09:01:02+00:00")
    db.save_research(
        "infer.so",
        "https://docs.google.com/document/d/doc_infer/edit",
        json.dumps({
            "target_role_track": "AI Agents Engineering Intern",
            "email_subject": "guidewire / applied epic portal drift + voice tool latency at infer",
            "sent_at_ist": "2026-11-28 14:31",
            "flaws_and_gaps": ["Mid-endorsement carrier portal DOM drift without rollback"],
            "gmail_state": "sent",
        }),
    )

    # 3. Sent startup (newer -> should sort above Infer)
    db.mark_drafted(
        "superset.sh",
        "https://superset.sh",
        "hn",
        company_name="Superset",
        founder_name="Kiet Ho",
        founder_email="kiet@superset.sh",
        email_source="site",
        draft_id="r-sent-2",
    )
    db.set_stage("superset.sh", "sent", "mailbox", at="2026-11-28T10:04:20+00:00")
    db.save_research(
        "superset.sh",
        "https://docs.google.com/document/d/doc_superset/edit",
        json.dumps({
            "target_role_track": "full-stack engineering intern",
            "email_subject": "pty backpressure + worktree port isolation - intern pitch for superset",
            "sent_at_ist": "2026-11-28 15:34",
            "flaws_and_gaps": ["Frame-budgeted PTY stream coalescing across 6+ parallel agents"],
            "gmail_state": "sent",
        }),
    )

    # 4. Scheduled startup
    db.mark_drafted(
        "hyperspell.com",
        "https://hyperspell.com",
        "yc",
        company_name="Hyperspell",
        founder_name="Conor",
        founder_email="hello@hyperspell.com",
        email_source="site",
        draft_id="r-sched-1",
    )
    db.set_stage("hyperspell.com", "draft gone", "scheduled", at="2026-11-28T10:10:00+00:00")
    db.save_research(
        "hyperspell.com",
        "https://docs.google.com/document/d/doc_hyperspell/edit",
        json.dumps({
            "target_role_track": "backend engineering intern",
            "email_subject": "acl-safe context graph writebacks + backend intern",
            "scheduled_at_ist": "2026-11-28 16:16",
            "flaws_and_gaps": ["OAuth token scope isolation across 50+ context connectors"],
            "gmail_state": "scheduled",
        }),
    )

    # 5. LinkedIn-only skipped startup
    db.mark_skipped(
        "bolna.ai",
        "https://bolna.ai",
        "manual",
        "needs contact: no founder address on site",
        company_name="Bolna",
        founder_name="Maitreya",
    )
    db.save_research(
        "bolna.ai",
        "https://docs.google.com/document/d/doc_bolna/edit",
        json.dumps({
            "target_role_track": "Data Science & ML Intern",
            "email_subject": "quick fix for rag tool state in bolna-ai/bolna (#1254)",
            "flaws_and_gaps": ["Issue #1254 post-tool RAG query corruption"],
            "gmail_state": "linkedin_only",
        }),
    )
    return db


def test_normalize_role_track_variants() -> None:
    assert normalize_role_track("backend engineering intern") == "Backend Engineering Intern"
    assert normalize_role_track("Full-Stack Engineering Intern") == "Full-Stack Engineering Intern"
    assert normalize_role_track("data science & ml intern") == "Data Science & ML Intern"
    assert normalize_role_track("ai agents engineering intern") == "AI Agents Engineering Intern"
    assert normalize_role_track("", domain="aethergrid.co.ke", text_hint="postgres lease") == "Backend Engineering Intern"
    assert normalize_role_track(None, domain="kaida.dev", text_hint="react ui figma") == "Full-Stack Engineering Intern"


def test_load_tracker_records_sorting_and_fields(tmp_path: Path) -> None:
    db_path = tmp_path / "outreach.db"
    _seed_sample_db(db_path)

    records = load_tracker_records(db_path)
    assert len(records) == 5

    # Expected order: sent (newest first: Superset -> Infer), scheduled (Hyperspell), drafted (Macadamia), linkedin_only (Bolna)
    assert [r.domain for r in records] == [
        "superset.sh",
        "infer.so",
        "hyperspell.com",
        "macadamialabs.com",
        "bolna.ai",
    ]
    assert [r.stage for r in records] == ["sent", "sent", "scheduled", "drafted", "linkedin_only"]
    assert records[0].reply_status == "awaiting_reply"
    assert records[2].reply_status == "not_sent_yet"
    assert records[3].reply_status == "not_sent_yet"
    assert records[4].email == "- (LinkedIn)"


def test_build_pipeline_and_dashboard_formulas(tmp_path: Path) -> None:
    db_path = tmp_path / "outreach.db"
    _seed_sample_db(db_path)
    records = load_tracker_records(db_path)

    p_rows = build_pipeline_rows(records)
    assert p_rows[0] == PIPELINE_HEADERS
    assert len(p_rows) == 6  # 1 header + 5 companies
    assert all(len(row) == 15 for row in p_rows)

    # Row 2 (Superset, sent): check HYPERLINK formulas & +5d Follow-Up Due formula
    row2 = p_rows[1]
    assert row2[0] == 1
    assert row2[1] == "Superset"
    assert row2[3] == '=HYPERLINK("https://superset.sh", "superset.sh")'
    assert 'H2="sent"' in row2[11] and 'K2="awaiting_reply"' in row2[11] and "+ 5" in row2[11]
    assert row2[12] == '=HYPERLINK("https://docs.google.com/document/d/doc_superset/edit", "Open GDoc")'

    d_rows = build_dashboard_rows(len(records))
    assert len(d_rows) == 14
    assert all(len(r) == 6 for r in d_rows)
    flat_dash = "\n".join(str(cell) for r in d_rows for cell in r)
    assert "=COUNTA('Pipeline Tracker'!B2:B6)" in flat_dash
    assert '=COUNTIF(\'Pipeline Tracker\'!H2:H6, "sent")' in flat_dash
    assert '=COUNTIF(\'Pipeline Tracker\'!H2:H6, "drafted")' in flat_dash
    for track in ROLE_TRACKS:
        assert track in flat_dash


def test_styling_raw_batch_structure() -> None:
    rgb = hex_to_rgb("#0f172a")
    assert 0.05 <= rgb["red"] <= 0.07

    raw = build_styling_raw_batch(
        pipeline_sheet_id=0,
        dashboard_sheet_id=99,
        total_companies=58,
        existing_cond_rule_counts={0: 3},
    )
    reqs = raw["requests"]
    # First 3 requests delete prior conditional format rules in reverse index order (2, 1, 0)
    assert [r["deleteConditionalFormatRule"]["index"] for r in reqs[:3]] == [2, 1, 0]

    # Check frozen row 1 & frozen cols 2 on Pipeline Tracker
    sheet_props = [r["updateSheetProperties"]["properties"] for r in reqs if "updateSheetProperties" in r]
    pipe_props = next(p for p in sheet_props if p["sheetId"] == 0)
    assert pipe_props["gridProperties"]["frozenRowCount"] == 1
    assert pipe_props["gridProperties"]["frozenColumnCount"] == 2

    # Check dropdown validations on H (col 7) and K (col 10)
    dvs = [r["setDataValidation"] for r in reqs if "setDataValidation" in r]
    assert len(dvs) == 2
    stage_vals = [v["userEnteredValue"] for v in dvs[0]["rule"]["condition"]["values"]]
    reply_vals = [v["userEnteredValue"] for v in dvs[1]["rule"]["condition"]["values"]]
    assert stage_vals == STAGE_VALIDATION_VALUES
    assert reply_vals == REPLY_VALIDATION_VALUES

    # Check conditional formatting rules cover sent, drafted, replied, bounced, linkedin_only
    cf_vals = {
        r["addConditionalFormatRule"]["rule"]["booleanRule"]["condition"]["values"][0]["userEnteredValue"]
        for r in reqs
        if "addConditionalFormatRule" in r
    }
    assert {"sent", "scheduled", "drafted", "replied", "bounced", "linkedin_only"}.issubset(cf_vals)


def test_sync_google_sheet_with_mocked_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "outreach.db"
    _seed_sample_db(db_path)

    calls: list[list[str]] = []
    captured_files: dict[str, Any] = {}

    def fake_run_gsheets(gbin: str, args: list[str], expect_json: bool = False) -> Any:
        calls.append(args)
        if args[:2] == ["readonly", "info"]:
            return {
                "sheets": [
                    {"properties": {"sheetId": 0, "title": PIPELINE_TAB}, "conditionalFormats": []},
                    {"properties": {"sheetId": 42, "title": DASHBOARD_TAB}, "conditionalFormats": []},
                ]
            }
        if args[:2] == ["mutate", "batch"]:
            fpath = Path(args[args.index("-f") + 1])
            captured_files["batch"] = json.loads(fpath.read_text(encoding="utf-8"))
            return "OK"
        if args[:2] == ["mutate", "raw-batch"]:
            fpath = Path(args[args.index("-f") + 1])
            captured_files["raw_batch"] = json.loads(fpath.read_text(encoding="utf-8"))
            return "OK"
        return "OK"

    monkeypatch.setattr("warmknock.sheets_tracker._run_gsheets", fake_run_gsheets)

    res = sync_google_sheet(db_path, "SHEET_123", gsheets_bin="/usr/bin/gsheets")
    assert res.spreadsheet_id == "SHEET_123"
    assert res.total == 5
    assert res.stage_counts["sent"] == 2
    assert res.stage_counts["scheduled"] == 1
    assert res.stage_counts["drafted"] == 1
    assert res.stage_counts["linkedin_only"] == 1

    assert len(captured_files["batch"]) == 2
    assert captured_files["batch"][0]["op"] == "write"
    assert len(captured_files["batch"][0]["data"]) == 6
    assert "requests" in captured_files["raw_batch"]


def test_streak_csv_mcp_payloads_and_api_sync(tmp_path: Path) -> None:
    db_path = tmp_path / "outreach.db"
    _seed_sample_db(db_path)
    records = load_tracker_records(db_path)

    assert split_contact_name("Abel Van Steenweghen") == ("Abel", "Van Steenweghen")
    assert split_contact_name("Vaibhav") == ("Vaibhav", "")
    assert split_contact_name("Engineering / Founding Team") == ("Founding", "Team")
    assert compute_followup_due(records[0]) == "2026-12-03"
    assert compute_followup_due(records[3]) == "-"

    csv_out = tmp_path / "streak_boxes.csv"
    export_streak_csv(records, csv_out)
    with csv_out.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 5
    assert tuple(rows[0].keys()) == STREAK_CSV_COLUMNS
    assert rows[0]["Box Name"] == "Superset"
    assert rows[0]["Stage"] == "Sent"
    assert rows[0]["Follow-Up Due"] == "2026-12-03"

    mcp_payload = build_streak_mcp_payloads(records)
    assert mcp_payload["mcp_server"] == STREAK_MCP_URL
    assert mcp_payload["boxes_count"] == 5
    assert mcp_payload["boxes"][0]["fields"]["Proposal Doc"].startswith("https://docs.google.com/document/d/")

    # Test StreakClient + sync_to_streak with MockTransport
    api_calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.replace("/api/v1", "")
        api_calls.append((request.method, path))
        if request.method == "GET" and path == "/pipelines":
            return httpx.Response(200, json=[{
                "pipelineKey": "pipe_1",
                "name": "Startup Internship Outreach",
                "stages": {"st_sent": {"name": "Sent"}, "st_draft": {"name": "Drafted"}},
                "fields": [{"name": "Domain", "key": "f_dom"}],
            }])
        if request.method == "PUT" and path == "/pipelines/pipe_1/stages":
            return httpx.Response(200, json={"key": f"st_new_{len(api_calls)}"})
        if request.method == "PUT" and path == "/pipelines/pipe_1/fields":
            return httpx.Response(200, json={"key": f"f_new_{len(api_calls)}"})
        if request.method == "GET" and path == "/pipelines/pipe_1/boxes":
            return httpx.Response(200, json=[{"boxKey": "box_existing", "name": "Superset"}])
        if request.method == "PUT" and path == "/pipelines/pipe_1/boxes":
            return httpx.Response(200, json={"boxKey": f"box_{len(api_calls)}"})
        if request.method == "POST" and path.startswith("/boxes/"):
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404, text="not found")

    mock_client = StreakClient("test_streak_key", transport=httpx.MockTransport(handler))
    summary = sync_to_streak(db_path, client=mock_client, api_sync=True)
    mock_client.close()

    assert summary.total_boxes == 5
    assert summary.updated == 1  # Superset existed
    assert summary.created == 4  # 4 new boxes created
    assert summary.pipeline_key == "pipe_1"


def test_cli_sync_sheet_and_sync_streak(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "outreach.db"
    _seed_sample_db(db_path)

    class DummySettings:
        log_level = "WARNING"
        db_path = tmp_path / "outreach.db"

    monkeypatch.setattr(cli_main, "get_settings", lambda: DummySettings())
    runner = CliRunner()

    r1 = runner.invoke(cli_main.app, ["sync-sheet", "--sheet-id", "TEST_SHEET_999", "--dry-run"])
    assert r1.exit_code == 0, r1.output
    assert "TEST_SHEET_999" in r1.output
    assert "Synced 5 startups" in r1.output

    csv_file = tmp_path / "cli_streak.csv"
    json_file = tmp_path / "cli_streak_mcp.json"
    r2 = runner.invoke(
        cli_main.app,
        ["sync-streak", "--csv", str(csv_file), "--json-payload", str(json_file), "--no-api-sync"],
    )
    assert r2.exit_code == 0, r2.output
    assert csv_file.is_file()
    assert json_file.is_file()
    data = json.loads(json_file.read_text(encoding="utf-8"))
    assert data["boxes_count"] == 5
