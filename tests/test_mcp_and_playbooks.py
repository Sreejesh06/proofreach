"""Unit, integration, security, and UX tests for the MCP server, unclaimed-issue scanner, playbooks, and Studio."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from warmknock import cli as cli_main
from warmknock import mcp_server
from warmknock.config import Settings
from warmknock.db import Database
from warmknock.net_safety import UnsafeURLError
from warmknock.playbooks import (
    PLAYBOOK_MODES,
    PlaybookGateError,
    apply_playbook_postprocess,
    build_call_prep_battlecard,
    enforce_playbook_gate,
    validate_oss_pr_url,
    validate_playbook_draft,
)
from warmknock.sourcing.job_alerts import AlertJob, AlertMessage, jobs_in, parse_internshala
from warmknock.studio import create_studio_server
from warmknock.tiny_fix import scan_tiny_fixes

ROOT = Path(__file__).resolve().parent.parent  # repository root


# ── 1. Agent Skill (`SKILL.md`) Spec & Frontmatter Verification ───────────────


def test_agent_skill_frontmatter_and_single_canonical_path():
    skill_path = ROOT / ".agents" / "skills" / "warmknock" / "SKILL.md"
    assert skill_path.is_file()
    # Must NOT have duplicate non-symlinked skills/warmknock/SKILL.md (skills.ts ambiguity guard)
    dup_path = ROOT / "skills" / "warmknock" / "SKILL.md"
    assert not dup_path.exists() or dup_path.is_symlink()

    raw = skill_path.read_text(encoding="utf-8")
    assert raw.startswith("---\n")
    parts = raw.split("---", 2)
    assert len(parts) == 3
    meta = yaml.safe_load(parts[1])
    assert meta["name"] == "warmknock"
    assert "Use when" in meta["description"]
    assert meta["license"] == "MIT"
    assert isinstance(meta["metadata"]["version"], str)


# ── 2. MCP Server (`warmknock/mcp_server.py`) Registration & In-Process Tool Execution


def test_mcp_server_registers_six_tools_and_executes_self_correcting_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):

    tools = asyncio.run(mcp_server.mcp.list_tools())
    tool_names = {t.name for t in tools}
    assert {
        "discover_startups",
        "inspect_company_signals",
        "find_tiny_fixes",
        "generate_teardown_pdf",
        "draft_outreach_email",
        "sync_crm",
    }.issubset(tool_names)

    # `warmknock-mcp --help` exits 0 cleanly
    with pytest.raises(SystemExit) as exc_info:
        mcp_server.main(["--help"])
    assert exc_info.value.code == 0

    fake_settings = Settings(
        _env_file=None,
        db_path=tmp_path / "mcp.db",
        research_dir=tmp_path / "research",
        max_drafts_per_day=10,
    )
    monkeypatch.setattr(mcp_server, "get_settings", lambda: fake_settings)

    sample_dossier = {
        "target_role_track": "backend engineering intern",
        "company_stand": "VektorDB builds embedded Rust vector indexes for local-first AI apps.",
        "realtime_signals": ["Open issue vektordb/core#19 on mmap page alignment."],
        "stack_and_architecture": ["Rust", "SIMD HNSW", "Python bindings"],
        "flaws_and_gaps": [
            "Unaligned mmap reads on arm64 when segment files cross 4KB boundaries.",
            "Python wheel lacks async batch insert backpressure.",
        ],
        "contribution_plan": [
            "Week 1-2: Fix arm64 mmap alignment in core#19 with property-based tests.",
            "Week 3-4: Ship async batch backpressure benchmarks.",
        ],
        "call_questions": [
            "Are segments memory-mapped read-only across worker processes?",
            "Which distance metric dominates production CPU time?",
            "What is the highest-priority milestone for the next release?",
        ],
    }

    # `oss-first-pr` without pr_url is rejected by generate_teardown_pdf
    bad_oss = mcp_server.generate_teardown_pdf(
        domain="vektordb.dev",
        company_name="VektorDB",
        dossier=sample_dossier,
        mode="oss-first-pr",
        pr_url="",
    )
    assert bad_oss["status"] == "rejected"

    # Valid teardown PDF generation
    pdf_res = mcp_server.generate_teardown_pdf(
        domain="vektordb.dev",
        company_name="VektorDB",
        dossier=sample_dossier,
        theme="stripe_rfc",
        mode="internship",
        founder_name="Linus",
        human_note="tested arm64 wheel on macOS",
    )
    assert pdf_res["status"] == "ok"
    assert Path(pdf_res["pdf_path"]).read_bytes().startswith(b"%PDF-")

    # Self-correcting `draft_outreach_email` rejects filler phrasing WITHOUT touching outreach.db!
    filler_attempt = mcp_server.draft_outreach_email(
        domain="vektordb.dev",
        to_email="linus@vektordb.dev",
        subject="Thrilled by VektorDB",
        body=(
            "Hi Linus, I am thrilled and impressed by your cutting-edge vector database! "
            "Would love to join as an intern and hop on a 15-min call next week to discuss."
        ),
    )
    assert filler_attempt["status"] == "rejected"
    assert filler_attempt["valid"] is False
    assert "thrilled" in filler_attempt["filler_hits"]
    assert Database(fake_settings.db_path).status_of("vektordb.dev") != "drafted"

    # Clean rewrite stages cleanly and records in outreach.db
    clean_body = (
        "Hi Linus,\n\n"
        "Tested VektorDB's Python wheel on arm64 today and noticed core issue 19 around 4KB mmap page alignment. "
        "Built a similar Rust WAL storage engine and wrote up a short 1-page note on a zero-copy alignment fix "
        "for an intern role.\n\n"
        "Happy to send the pdf over or hop on a quick 15-min call next week?\n\n"
        "Alex"
    )
    staged = mcp_server.draft_outreach_email(
        domain="vektordb.dev",
        to_email="linus@vektordb.dev",
        subject="VektorDB arm64 mmap alignment (core issue 19)",
        body=clean_body,
        company_name="VektorDB",
        founder_name="Linus",
        pdf_path=pdf_res["pdf_path"],
    )
    assert staged["status"] == "staged"
    assert staged["gmail_compose_url"].startswith("https://mail.google.com/mail/?view=cm&fs=1")

    crm_status = mcp_server.sync_crm(action="status")
    assert crm_status["totals"]["drafted"] == 1

    # Path traversal outside workspace rejected on CSV export
    bad_csv = mcp_server.sync_crm(action="export_csv", csv_path="/etc/evil_export.csv")
    assert bad_csv["status"] == "error"

    # `discover_startups` passes shared httpx.Client to yc_founders(url, client) cleanly
    from warmknock.sourcing.base import Lead

    class _FakeYCProvider:
        def iter_leads(self):
            yield Lead(
                url="https://orbital-ci.dev",
                source="yc",
                name_hint="Orbital CI",
                regions=("Remote",),
                founders_url="https://www.ycombinator.com/companies/orbital-ci",
            )

    seen_clients: list[httpx.Client] = []

    def _fake_yc_founders(page_url: str, client: httpx.Client) -> list[tuple[str, str]]:
        seen_clients.append(client)
        assert page_url == "https://www.ycombinator.com/companies/orbital-ci"
        return [("Maya Chen", "Founder, CEO")]

    monkeypatch.setattr(mcp_server, "build_providers", lambda cfg, src: [_FakeYCProvider()])
    monkeypatch.setattr(mcp_server, "assert_safe_http_url", lambda url, **kw: url)
    monkeypatch.setattr(mcp_server, "yc_founders", _fake_yc_founders)
    disc = mcp_server.discover_startups(source="yc", limit=3)
    assert disc["status"] == "ok" and disc["count"] == 1
    assert disc["leads"][0]["founders"] == ["Maya Chen (Founder, CEO)"]
    assert len(seen_clients) == 1 and seen_clients[0].is_closed


# ── 3. Tiny-Fix Scanner (`warmknock/tiny_fix.py`) & CLI `tiny-fix` ──────────────────


def test_tiny_fix_scanner_filters_claimed_prs_catches_404_and_stale_pins(tmp_path: Path):
    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url == "https://acme-sdk.dev":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<html><body><a href="https://github.com/acmesdk/py-sdk">GH</a><a href="/docs">Docs</a></body></html>',
            )
        if url == "https://acme-sdk.dev/docs":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<html><body><a href="https://acme-sdk.dev/docs/dead-guide">Dead</a><a href="https://acme-sdk.dev/docs/protected">403</a></body></html>',
            )
        if url == "https://acme-sdk.dev/docs/dead-guide":
            return httpx.Response(404)
        if url == "https://acme-sdk.dev/docs/protected":
            return httpx.Response(403)  # Anti-bot 403 must NOT be flagged as broken 404!
        if url == "https://api.github.com/repos/acmesdk/py-sdk":
            return httpx.Response(200, json={"name": "py-sdk", "language": "Python", "fork": False})
        if "api.github.com/repos/acmesdk/py-sdk/issues" in url:
            return httpx.Response(
                200,
                json=[
                    {"number": 10, "title": "Claimed bug", "created_at": "2026-11-20T00:00:00Z", "labels": [{"name": "bug"}], "comments": 1},
                    {"number": 11, "title": "Unclaimed retry bug", "created_at": "2026-11-22T00:00:00Z", "labels": [{"name": "good first issue"}], "comments": 0},
                ],
            )
        if "api.github.com/search/issues" in url:
            # Issue #10 already has 1 open PR; Issue #11 has 0 open PRs!
            if "10" in url:
                return httpx.Response(200, json={"total_count": 1})
            return httpx.Response(200, json={"total_count": 0})
        if url == "https://api.github.com/repos/acmesdk/py-sdk/readme":
            return httpx.Response(200, text="Install with:\n```bash\npip install acme-client==1.1.0\n```\n")
        if url == "https://pypi.org/pypi/acme-client/json":
            return httpx.Response(200, json={"info": {"version": "2.4.0"}})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    report = scan_tiny_fixes(
        "https://acme-sdk.dev",
        client=client,
        write_brief=True,
        output_root=tmp_path / "fixes",
    )
    kinds = {c.kind for c in report.candidates}
    assert {"unclaimed_issue", "broken_doc_link", "stale_package_pin"} <= kinds
    issue_nums = [c.issue_number for c in report.candidates if c.kind == "unclaimed_issue"]
    assert issue_nums == [11]  # Claimed issue #10 was excluded!
    assert all("protected" not in c.url for c in report.candidates)
    assert report.patch_brief_path is not None and report.patch_brief_path.is_file()

    # SSRF blocked on tiny-fix target
    with pytest.raises((UnsafeURLError, ValueError)):
        scan_tiny_fixes("http://169.254.169.254/latest/meta-data/", write_brief=False)


# ── 4. Playbooks (`--mode`), `oss-first-pr` Gate, `prep` & Internshala Alerts ──


def test_playbooks_modes_and_hard_oss_pr_url_gate_and_cli():
    for mode in PLAYBOOK_MODES:
        if mode != "oss-first-pr":
            assert enforce_playbook_gate(mode).mode == mode

    # Rejects missing or non-GitHub PR URLs on oss-first-pr
    for bad_pr in ("", "https://gitlab.com/org/repo/-/merge_requests/1", "https://github.com/org/repo/issues/12", "http://github.com/org/repo/pull/5"):
        with pytest.raises(PlaybookGateError):
            validate_oss_pr_url(bad_pr)

    owner, repo, pr_num = validate_oss_pr_url("https://github.com/cncf/headlamp/pull/420")
    assert (owner, repo, pr_num) == ("cncf", "headlamp", 420)

    body, disclosure = apply_playbook_postprocess(
        "Hi Maintainer,\n\nOpened PR 420 fixing the watch-cache race and would appreciate your design feedback on a quick 15-min chat.\n\nAlex",
        mode="oss-first-pr",
        pr_url="https://github.com/cncf/headlamp/pull/420",
    )
    assert "Used WarmKnock" in body and "PR #420" in disclosure
    lint = validate_playbook_draft(
        "Headlamp watch-cache race fix (PR 420)",
        body,
        mode="oss-first-pr",
        pr_url="https://github.com/cncf/headlamp/pull/420",
    )
    assert lint["valid"] is True

    # CLI exits 2 cleanly when --mode oss-first-pr lacks --pr-url
    runner = CliRunner()
    res = runner.invoke(cli_main.app, ["research", "https://headlamp.dev", "--mode", "oss-first-pr"])
    assert res.exit_code == 2
    assert "requires a real GitHub pull request URL" in res.output


def test_internshala_alert_parser_and_prep_battlecard(tmp_path: Path):
    fixture = """<!DOCTYPE html>
<html>
  <body>
    <h2>New internships matching your preferences on Internshala</h2>
    <table class="internship_card">
      <tr>
        <td>
          <a href="https://internshala.com/internship/detail/backend-engineering-internship-at-fluxpay1732800001?utm_source=email_alert&amp;uid=student_secret_token_99">Backend Engineering Internship</a>
          <p class="company_name">FluxPay Systems</p>
          <span class="location">Work From Home</span>
          <span>₹ 35,000 /month</span>
          <a href="https://internshala.com/internship/detail/backend-engineering-internship-at-fluxpay1732800001?utm_source=btn">View details</a>
        </td>
      </tr>
    </table>
    <table class="internship_card">
      <tr>
        <td>
          <a href="https://internshala.com/internship/detail/ai-agents-intern-in-bengaluru-at-kairoslab1732800002?utm_medium=alert&amp;login_key=xyz">AI Agents Engineering Intern</a>
          <div>KairosLab AI</div>
          <div>Bengaluru</div>
          <div>₹ 45,000 /month</div>
        </td>
      </tr>
    </table>
    <table class="internship_card">
      <tr>
        <td>
          <a href="https://internshala.com/job/detail/senior-account-executive-at-salescorp1732800003?utm_source=email">Senior Account Executive</a>
          <div>SalesCorp India</div>
          <div>Mumbai</div>
        </td>
      </tr>
    </table>
  </body>
</html>"""
    parsed = parse_internshala(fixture)
    assert parsed == [
        AlertJob(
            "Internshala",
            "FluxPay Systems",
            "Backend Engineering Internship",
            "https://internshala.com/internship/detail/backend-engineering-internship-at-fluxpay1732800001",
            "Remote",
        ),
        AlertJob(
            "Internshala",
            "KairosLab AI",
            "AI Agents Engineering Intern",
            "https://internshala.com/internship/detail/ai-agents-intern-in-bengaluru-at-kairoslab1732800002",
            "Bengaluru",
        ),
        AlertJob(
            "Internshala",
            "SalesCorp India",
            "Senior Account Executive",
            "https://internshala.com/job/detail/senior-account-executive-at-salescorp1732800003",
            "Mumbai",
        ),
    ]
    assert all("?" not in j.apply_url and "uid" not in j.apply_url for j in parsed)
    kept = jobs_in([AlertMessage("student@internshala.com", fixture)], internships_only=True)
    assert [j.company for j in kept] == ["FluxPay Systems", "KairosLab AI"]

    # Prep battlecard recalls saved research + live delta commits
    db = Database(tmp_path / "prep.db")
    db.mark_drafted(
        "fluxpay.in",
        "https://fluxpay.in",
        "yc",
        company_name="FluxPay",
        founder_name="Rohan",
        founder_email="rohan@fluxpay.in",
        email_source="mailto",
        draft_id="d1",
    )
    db.save_research(
        "fluxpay.in",
        "",
        json.dumps(
            {
                "email_subject": "FluxPay UPI webhook idempotency",
                "flaws_and_gaps": ["Duplicate settlement callbacks on bank timeout"],
                "contribution_plan": ["Week 1-2: Ship idempotent settlement ledger"],
                "call_questions": ["How do you fence settlement retries across replicas?"],
            }
        ),
    )
    db.save_artifact_metadata("fluxpay.in", human_note="tested sandbox UPI webhook")

    def gh_delta(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url == "https://fluxpay.in":
            return httpx.Response(200, headers={"content-type": "text/html"}, text='<a href="https://github.com/fluxpay/core">GH</a>')
        if "api.github.com/users/fluxpay/repos" in url:
            return httpx.Response(200, json=[{"name": "core", "fork": False, "language": "Go", "stargazers_count": 12}])
        if "api.github.com/repos/fluxpay/core/commits" in url:
            return httpx.Response(200, json=[{"sha": "a1b2c3d4", "commit": {"message": "add settlement retry metric"}}])
        return httpx.Response(200, json=[])

    out_md = tmp_path / "battlecard.md"
    card = build_call_prep_battlecard(
        "fluxpay.in",
        db=db,
        settings=Settings(_env_file=None, db_path=tmp_path / "prep.db"),
        reply_text="Hey! Free Thursday at 4pm IST?",
        http_client=httpx.Client(transport=httpx.MockTransport(gh_delta)),
        output_path=out_md,
    )
    assert out_md.is_file()
    assert "tested sandbox UPI webhook" in card.markdown
    assert "Duplicate settlement callbacks" in card.markdown
    assert "add settlement retry metric" in card.markdown


# ── 5. Localhost Studio (`warmknock/studio.py`) Loopback, Host, CSRF, XSS & PDF ─────


def test_studio_loopback_binding_csrf_host_rebinding_xss_and_pdf_preview(tmp_path: Path):
    # Must refuse binding to 0.0.0.0
    with pytest.raises(ValueError, match="127.0.0.1"):
        create_studio_server("0.0.0.0", 0)

    db_path = tmp_path / "studio.db"
    db = Database(db_path)
    db.mark_drafted(
        "xss-co.dev",
        "https://xss-co.dev",
        "yc",
        company_name='Acme </script><script>alert("xss")</script>',
        founder_name="Ada",
        founder_email="ada@xss-co.dev",
        email_source="mailto",
        draft_id="d-xss",
    )
    settings = Settings(_env_file=None, db_path=db_path, research_dir=tmp_path / "research")
    server = create_studio_server("127.0.0.1", 0, settings=settings, db=db)
    port = server.bound_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    try:
        with httpx.Client() as client:
            # 1. GET / renders 200 OK with security headers and escaped </script>
            r_home = client.get(f"{base_url}/")
            assert r_home.status_code == 200
            assert "Draft-Only Guardrail Active" in r_home.text
            assert "Content-Security-Policy" in r_home.headers
            assert '</script><script>alert("xss")' not in r_home.text

            # 2. DNS-rebinding Host header rejected with 403
            r_rebind = client.get(f"{base_url}/", headers={"Host": "evil.attacker.com"})
            assert r_rebind.status_code == 403

            # 3. Embedded PDF preview streams valid %PDF- bytes; path traversal rejected with 400
            r_pdf = client.get(f"{base_url}/api/pdf/xss-co.dev?theme=linear_minimal")
            assert r_pdf.status_code == 200
            assert r_pdf.headers["content-type"] == "application/pdf"
            assert r_pdf.content.startswith(b"%PDF-")

            r_trav = client.get(f"{base_url}/api/pdf/..%2F..%2Fetc%2Fpasswd")
            assert r_trav.status_code == 400

            # 4. Cross-origin or missing-CSRF POSTs rejected with 403!
            payload = {
                "domain": "xss-co.dev",
                "to_email": "ada@xss-co.dev",
                "subject": "Updated subject",
                "body": "Hi Ada,\n\nUpdated body for intern role - open to a 15-min call next week?\n\nAlex",
                "note": "verified note",
                "theme": "arch_matrix",
            }
            r_no_csrf = client.post(
                f"{base_url}/api/draft/update",
                headers={"Origin": base_url},
                json=payload,
            )
            assert r_no_csrf.status_code == 403

            r_bad_origin = client.post(
                f"{base_url}/api/draft/update",
                headers={"Origin": "https://evil.example", "X-CSRF-Token": server.csrf_token},
                json=payload,
            )
            assert r_bad_origin.status_code == 403

            # 5. Authenticated same-origin POST succeeds and persists to SQLite!
            r_ok = client.post(
                f"{base_url}/api/draft/update",
                headers={"Origin": base_url, "X-CSRF-Token": server.csrf_token},
                json=payload,
            )
            assert r_ok.status_code == 200
            assert r_ok.json()["status"] == "saved"

            companies = client.get(f"{base_url}/api/companies").json()["companies"]
            assert companies[0]["subject"] == "Updated subject"
            assert companies[0]["note"] == "verified note"
    finally:
        server.shutdown()
        server.server_close()


def test_mcp_studio_and_playbook_edge_cases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_settings = Settings(
        _env_file=None,
        db_path=tmp_path / "reg.db",
        research_dir=tmp_path / "research",
    )
    monkeypatch.setattr(mcp_server, "get_settings", lambda: fake_settings)

    # 1. `cwd == "/"` path containment check
    monkeypatch.chdir("/")
    bad_csv_from_root = mcp_server.sync_crm(action="export_csv", csv_path="/etc/evil_export.csv")
    assert bad_csv_from_root["status"] == "error"

    # 2. Whitespace `founder_name` & markdown-only `company_name`
    sample_dossier = {
        "target_role_track": "backend engineering intern",
        "company_stand": "EdgeKV builds replicated consensus state stores.",
        "realtime_signals": ["Open issue edgekv/core#7 on raft snapshot truncation."],
        "stack_and_architecture": ["Rust", "Raft"],
        "flaws_and_gaps": [
            "Snapshot truncation blocks follower append entries.",
            "Client retry lacks jitter.",
        ],
        "contribution_plan": [
            "Week 1-2: Decouple snapshot compaction onto background worker.",
            "Week 3-4: Add chaos tests.",
        ],
        "call_questions": [
            "How large are snapshots in production?",
            "Are followers catching up over gRPC streams?",
            "Which stability milestone matters most next month?",
        ],
    }
    res_ws = mcp_server.generate_teardown_pdf(
        domain="edgekv.dev",
        company_name="***",
        founder_name="   ",
        dossier=sample_dossier,
        theme="linear_minimal",
    )
    assert res_ws["status"] == "ok"

    # 3. Deep GitHub sub-URL parsing
    def gh_sub_handler(req: httpx.Request) -> httpx.Response:
        if "api.github.com/repos/acmesdk/py-sdk/issues" in str(req.url):
            return httpx.Response(200, json=[{"number": 42, "title": "Fix timeout", "created_at": "2026-11-25T00:00:00Z", "labels": [], "comments": 0}])
        if "api.github.com/search/issues" in str(req.url):
            return httpx.Response(200, json={"total_count": 0})
        return httpx.Response(200, json={"name": "py-sdk", "language": "Python", "fork": False})

    deep_report = scan_tiny_fixes(
        "https://github.com/acmesdk/py-sdk/issues",
        client=httpx.Client(transport=httpx.MockTransport(gh_sub_handler)),
        write_brief=False,
    )
    assert deep_report.github_owner == "acmesdk"
    assert deep_report.domain == "acmesdk-py-sdk"
    assert [c.issue_number for c in deep_report.candidates] == [42]

    # 4. `"jam on"` filler phrase & `--lowercase` CLI flag
    jam_lint = validate_playbook_draft(
        "Quick note",
        "Hi Ada,\n\nWould love to jam on a 15-min call next week about distributed consensus internals and testing.\n\nAlex",
    )
    assert jam_lint["valid"] is False and "jam on" in jam_lint["filler_hits"]

    runner = CliRunner()
    for subcmd in ("run", "target", "research"):
        help_res = runner.invoke(cli_main.app, [subcmd, "--help"])
        plain_help = __import__("re").sub(r"\x1b\[[0-9;]*m", "", help_res.output)
        assert help_res.exit_code == 0 and "--lowercase" in plain_help

    # 5. Studio whitespace founder, malformed `flaws_and_gaps: [""]`, `?download=1`, `note` sync & `oss-first-pr` lint
    db = Database(fake_settings.db_path)
    db.mark_drafted(
        "ws-co.dev",
        "https://ws-co.dev",
        "research",
        company_name="   ",
        founder_name="   ",
        founder_email="maintainer@ws-co.dev",
        email_source="mailto",
        draft_id="d-ws",
    )
    db.save_research("ws-co.dev", "", json.dumps({"flaws_and_gaps": [""]}))
    db.save_artifact_metadata("ws-co.dev", playbook_mode="oss-first-pr")

    srv = create_studio_server("127.0.0.1", 0, settings=fake_settings, db=db)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    burl = f"http://127.0.0.1:{srv.bound_port}"
    try:
        with httpx.Client() as c:
            assert c.get(f"{burl}/").status_code == 200
            dl = c.get(f"{burl}/api/pdf/ws-co.dev?theme=stripe_rfc&download=1")
            assert dl.status_code == 200
            assert "attachment;" in dl.headers.get("content-disposition", "")

            r_render = c.post(
                f"{burl}/api/render-pdf",
                headers={"Origin": burl, "X-CSRF-Token": srv.csrf_token},
                json={"domain": "ws-co.dev", "theme": "academic_systems", "note": "live studio note"},
            )
            assert r_render.status_code == 200
            assert c.get(f"{burl}/api/companies").json()["companies"][0]["note"] == "live studio note"

            r_oss = c.post(
                f"{burl}/api/draft/update",
                headers={"Origin": burl, "X-CSRF-Token": srv.csrf_token},
                json={
                    "domain": "ws-co.dev",
                    "to_email": "maintainer@ws-co.dev",
                    "subject": "Follow-up on PR 12",
                    "body": (
                        "Hi Maintainer,\n\nOpened https://github.com/wsco/core/pull/12 fixing the retry race in the worker pool "
                        "and would appreciate a quick 15-min design chat on the follow-up benchmarks.\n\n"
                        "Note: Used WarmKnock to organize repo signals while preparing PR 12; patch and tests verified locally by hand."
                    ),
                    "note": "live studio note",
                    "theme": "academic_systems",
                },
            )
            assert r_oss.status_code == 200
            assert r_oss.json()["lint"]["mode"] == "oss-first-pr"
            assert r_oss.json()["lint"]["valid"] is True
    finally:
        srv.shutdown()
        srv.server_close()
