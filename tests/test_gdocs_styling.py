from __future__ import annotations

import json
import os
from pathlib import Path

from warmknock.config import Settings
from warmknock.gdocs_client import (
    BG_CALLOUT_AMBER,
    BG_CALLOUT_BLUE,
    BG_META,
    BG_TABLE_HEADER,
    BG_TABLE_LABEL,
    BG_TABLE_TRACK,
    BORDER_TABLE,
    FONT_FAMILY,
    HL_MINT_BG,
    HL_MINT_FG,
    HL_SKY_BG,
    HL_SKY_FG,
    HL_YELLOW_BG,
    PROJECT_LINKS,
    build_research_doc_batch_ops,
    publish_research_doc,
    restyle_existing_gdoc,
)
from warmknock.intelligence.extractor import CompanyProfile
from warmknock.profile import Profile, ShippedSystem
from warmknock.research import CompanyResearch, LiveIntel


def _sample_profile() -> Profile:
    return Profile(
        name="Jordan Builder",
        email="jordan@builder.dev",
        intro="a Systems CS undergrad",
        role_pitch="a Full-Stack or AI Systems Engineering Intern.",
        experience="Shipped Go, TypeScript, and Python fixes across upstream CNCF repositories.",
        stack="Go, TypeScript, Python, PostgreSQL",
        portfolio="https://builder.dev",
        github="https://github.com/jordanbuilder",
        linkedin="https://linkedin.com/in/jordanbuilder",
        email_style="bespoke",
        projects={"Other": ["I built Drake (https://github.com/Bit-Aura/drake), a policy-enforced MCP proxy."]},
        shipped_systems=(
            ShippedSystem("Drake", "https://github.com/Bit-Aura/drake", ("AI Agents",), "Policy-enforced MCP proxy with rollback."),
            ShippedSystem("ContextOps", "https://github.com/example/contextops", ("DevTools",), "Stateful LangGraph + pgvector triage."),
            ShippedSystem("Aegis", "https://aegis.example.dev", ("Fintech",), "Pricing invariant engine."),
        ),
        proof_metrics=(
            "643+ CNCF & Linux Foundation Commits",
            "643+ upstream CNCF",
            "IIT Bombay Research Intern",
            "Top 10 of 18,000+",
            "Top 10/18k Guidewire DevTrails",
            "Rs. 1 Lakh + PPO",
        ),
    )


def _sample_company() -> CompanyProfile:
    return CompanyProfile(
        company_name="myDataValue",
        one_line_summary="AI revenue-management agents for hospitality portfolios.",
        core_domain="AI Agents",
        founder_first_name="Martin",
        personalized_hook="Curious how myDataValue enforces pricing floors across MCP mutations.",
    )


def _sample_research() -> CompanyResearch:
    return CompanyResearch(
        target_role_track="full-stack engineering intern",
        company_stand=(
            "myDataValue builds AI revenue-management agents across Booking.com, Airbnb, and `PMS` integrations, "
            "exposing an [MCP connector](https://www.mydatavalue.com/mcp) for operators."
        ),
        realtime_signals=[
            "Ships live `Booking.com` price simulator and parallel `Claude Code` workflows.",
            "Tracked open issue [sdk#14](https://github.com/kestrel-hq/sdk/issues/14) on webhook retries.",
        ],
        stack_and_architecture=[
            "Multi-channel hospitality pricing engine with `PostgreSQL` and `48 kHz` telemetry",
            "Customer-facing MCP server for Claude and ChatGPT",
        ],
        flaws_and_gaps=[
            "Stacked promotions across Booking.com and Airbnb can compound below floor pricing.",
            "Exposing live portfolio mutations over `MCP` risks bulk overwrites without dry-run diffs.",
            "Parallel coding agent sessions can introduce subtle duplicated business rules.",
        ],
        contribution_plan=[
            "Week 1-2: Harden the MCP connector with dry-run diffs and rollback using patterns from Drake (https://github.com/Bit-Aura/drake).",
            "Week 2-3: Build stacked-promotion invariant checks modeled on Aegis (https://aegis-alpha-ebon.vercel.app) and Top 10/18k Guidewire DevTrails.",
            "Week 3-4: Add automated boundary lint checks backed by 643+ upstream CNCF reviews and ContextOps.",
        ],
        call_questions=[
            "Which layer acts as canonical source of truth when OTA promotions stack?",
            "Do MCP write actions stage a simulated revenue diff before mutating rates?",
            "What CI checks catch wrong-layer agent patches most reliably today?",
        ],
        email_format_archetype="repo_issue_teardown",
        alignment_rationale="Direct overlap with Drake MCP proxy and Aegis pricing invariants.",
        email_subject="booking/airbnb rate invariants + mcp guardrails",
        email_body=(
            "hey martin,\n\n"
            "read up on how mydatavalue runs booking.com and airbnb pricing agents alongside an mcp connector. "
            "stacked ota promos and live mcp rate writes are tricky boundaries to keep deterministic. "
            "i built drake (https://github.com/Bit-Aura/drake) with a policy-enforced mcp proxy and rollback "
            "plus 643+ cncf commits, and attached a short proposal note with my resume. "
            "open to a full-stack engineering intern and free for a quick 15-min call this week?\n\n"
            "sreejesh\nhttps://www.sreejesh06.me\n"
        ),
    )


def _iter_all_text_runs(ops: list[dict]) -> list[dict]:
    runs: list[dict] = []
    for op in ops:
        if op["op"] == "rich-text":
            runs.extend(op["runs"])
        elif op["op"] == "insert-table":
            for row in op.get("table_rich_data", []):
                for cell in row:
                    runs.extend(cell)
    return runs


def test_uniform_roboto_hierarchy_and_zero_markdown_leakage():
    prof = _sample_profile()
    ops = build_research_doc_batch_ops(
        "mydatavalue.com",
        "https://www.mydatavalue.com",
        _sample_company(),
        _sample_research(),
        intel=LiveIntel(github_owner="mydatavalue"),
        profile=prof,
        date_str="November 28, 2026",
    )

    assert ops[0] == {
        "op": "set-default-style",
        "font_family": FONT_FAMILY,
        "font_size": 10.5,
        "text_color": "#1f2937",
        "line_spacing": 115,
        "space_below": 4,
    }

    assert ops[1] == {"op": "delete-bullets", "start": 1, "end": 2}

    title_op = ops[2]
    assert title_op["op"] == "heading" and title_op["level"] == "1"
    assert title_op["font_family"] == "Roboto" and title_op["font_size"] == 16.5
    assert title_op["bold"] is True and title_op["text_color"] == "#0f172a"

    meta_op = ops[3]
    assert meta_op["op"] == "append"
    assert meta_op["font_family"] == "Roboto" and meta_op["font_size"] == 9.5
    assert meta_op["paragraph_bg_color"] == BG_META
    assert "Prepared for: Martin (myDataValue)  ·  Author: Jordan Builder  ·  Date: November 28, 2026" == meta_op["text"]

    h2_ops = [op for op in ops if op["op"] == "heading" and op["level"] == "2"]
    assert len(h2_ops) == 7
    for h2 in h2_ops:
        assert h2["font_family"] == "Roboto"
        assert h2["font_size"] == 12.5
        assert h2["bold"] is True
        assert h2["text_color"] == "#1e3a8a"
        assert h2["space_above"] == 12 and h2["space_below"] == 4

    # Zero numbered-list ops (which reset numbering in Google Docs)
    assert all(op["op"] != "numbered-list" for op in ops)

    # Every op and every run uses Roboto, with zero backticks or raw markdown link syntax
    for op in ops:
        if "font_family" in op:
            assert op["font_family"] == "Roboto"
        if "table_font_family" in op:
            assert op["table_font_family"] == "Roboto"
        if "text" in op:
            assert "`" not in op["text"]
            assert "](" not in op["text"]

    all_runs = _iter_all_text_runs(ops)
    assert len(all_runs) > 30
    for run in all_runs:
        assert run["font_family"] == "Roboto"
        assert isinstance(run["bold"], bool)
        assert isinstance(run["italic"], bool)
        assert "`" not in run["text"]
        assert "](" not in run["text"]
        assert "**" not in run["text"]


def test_flush_overview_table_and_shaded_callouts():
    ops = build_research_doc_batch_ops(
        "mydatavalue.com",
        "https://www.mydatavalue.com",
        _sample_company(),
        _sample_research(),
    )

    triage_op = ops[4]
    assert triage_op["op"] == "rich-text"
    assert triage_op["paragraph_bg_color"] == BG_CALLOUT_BLUE
    assert triage_op["font_size"] == 10.0

    amber_callouts = [op for op in ops if op.get("paragraph_bg_color") == BG_CALLOUT_AMBER]
    assert len(amber_callouts) >= 1

    table_ops = [op for op in ops if op["op"] == "insert-table"]
    assert len(table_ops) == 1
    tbl = table_ops[0]
    assert tbl["table_col_widths"] == [130, 338]
    assert sum(tbl["table_col_widths"]) == 468
    assert tbl["table_font_family"] == "Roboto"
    assert tbl["table_font_size"] == 10.0
    assert tbl["table_header_bg_color"] == BG_TABLE_HEADER
    assert tbl["table_header_text_color"] == "#ffffff"
    assert tbl["table_header_bold"] is True
    assert tbl["table_border_color"] == BORDER_TABLE
    assert tbl["table_border_width"] == 0.5
    assert tbl["table_cell_colors"][1][0] == BG_TABLE_LABEL
    assert tbl["table_cell_colors"][2] == [BG_TABLE_LABEL, BG_TABLE_TRACK]


def test_inline_color_highlighters_hyperlinks_and_no_bleed():
    prof = _sample_profile()
    ops = build_research_doc_batch_ops(
        "mydatavalue.com",
        "https://www.mydatavalue.com",
        _sample_company(),
        _sample_research(),
        profile=prof,
    )
    runs = _iter_all_text_runs(ops)

    yellow_texts = {r["text"] for r in runs if r.get("background_color") == HL_YELLOW_BG}
    assert {"Full-Stack Engineering Intern", "Edge Case 1", "Edge Case 2", "Edge Case 3"}.issubset(yellow_texts)

    mint_runs = [r for r in runs if r.get("background_color") == HL_MINT_BG]
    mint_texts = {r["text"] for r in mint_runs}
    assert {"Week 1–2", "Week 2–3", "Week 3–4"}.issubset(mint_texts)
    assert {
        "643+ CNCF & Linux Foundation Commits",
        "IIT Bombay Research Intern",
        "Top 10 of 18,000+",
        "Rs. 1 Lakh + PPO",
    }.issubset(mint_texts)
    assert all(r["text_color"] == HL_MINT_FG and r["bold"] is True for r in mint_runs)

    sky_runs = [r for r in runs if r.get("background_color") == HL_SKY_BG]
    sky_by_name = {r["text"]: r for r in sky_runs}
    for proj_name, expected_url in prof.project_links_map.items():
        assert proj_name in sky_by_name
        assert sky_by_name[proj_name]["url"] == expected_url
        assert sky_by_name[proj_name]["text_color"] == HL_SKY_FG
        assert sky_by_name[proj_name]["bold"] is True

    # Ensure no rich-text paragraph ends on a background_color or url run (prevents newline bleed)
    for op in ops:
        if op["op"] == "rich-text" and op["runs"]:
            last = op["runs"][-1]
            assert "background_color" not in last
            assert "url" not in last


def test_cli_create_and_restyle_workflow(tmp_path: Path):
    log_file = tmp_path / "gdocs_calls.log"
    fake_gdocs = tmp_path / "gdocs"
    fake_gdocs.write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{log_file}"\n'
        'case "$1 $2" in\n'
        '  "mutate create") echo "Link: https://docs.google.com/document/d/1StyledDoc42/edit" ;;\n'
        '  "mutate batch") echo "Updated batch." ;;\n'
        '  "readonly export")\n'
        '    while [ "$#" -gt 0 ]; do\n'
        '      if [ "$1" = "-o" ]; then shift; printf "%%PDF-1.4 mock" > "$1"; fi\n'
        '      shift\n'
        '    done\n'
        '    ;;\n'
        'esac\n',
        encoding="utf-8",
    )
    os.chmod(fake_gdocs, 0o755)

    settings = Settings(
        _env_file=None,
        create_research_gdoc=True,
        gdocs_bin=str(fake_gdocs),
        research_dir=tmp_path / "research",
    )
    res = publish_research_doc(
        "mydatavalue.com",
        "https://www.mydatavalue.com",
        _sample_company(),
        _sample_research(),
        settings,
    )
    assert res.gdoc_url == "https://docs.google.com/document/d/1StyledDoc42/edit"
    assert res.pdf_path is not None and res.pdf_path.is_file()

    ops = build_research_doc_batch_ops("mydatavalue.com", "https://www.mydatavalue.com", _sample_company(), _sample_research())
    ops_out = tmp_path / "ops.json"
    reexported_pdf = tmp_path / "reexported.pdf"
    ok, pdf_p, err = restyle_existing_gdoc(str(fake_gdocs), "1ExistingDoc99", ops, pdf_out=reexported_pdf, ops_path=ops_out)
    assert ok and err == ""
    assert pdf_p == reexported_pdf and reexported_pdf.is_file()
    assert json.loads(ops_out.read_text(encoding="utf-8"))[0]["op"] == "set-default-style"

    calls = log_file.read_text(encoding="utf-8").splitlines()
    assert any("mutate create --title" in c for c in calls)
    assert any("mutate batch 1StyledDoc42 --replace-all -f" in c for c in calls)
    assert any("mutate batch 1ExistingDoc99 --replace-all -f" in c for c in calls)
