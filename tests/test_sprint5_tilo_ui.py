"""Sprint 5 (v1.2.0) tests for `tilo.so` design transplant, offline SIL OFL fonts, `bauhaus_riso` Typst theme, routes, CSP, and `export-site`."""

from __future__ import annotations

import re
import subprocess
import threading
import tomllib
from pathlib import Path

import httpx
import pypdf
from bs4 import BeautifulSoup
from typer.testing import CliRunner

import main as cli_main
from src.config import ROOT, Settings
from src.db import Database
from src.pdf_renderer import THEMES, render_teardown_pdf, select_theme
from src.slop_guard import detect_slop
from src.studio import ALLOWED_FONT_FILES, STATIC_FONTS_DIR, create_studio_server, export_showcase_site

LEGACY_TOKEN_RE = re.compile(r"#09090b|#111113|#2563eb|#27272a|\bInter\b|JetBrains Mono", re.I)


def test_pyproject_v120_and_bundled_sil_ofl_woff2_fonts():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == "1.2.0"
    pkg_data = data["tool"]["setuptools"]["package-data"]["src"]
    assert "themes/*.typ" in pkg_data
    assert any(p.startswith("static/fonts/") for p in pkg_data)

    for fname, mime in ALLOWED_FONT_FILES.items():
        fpath = STATIC_FONTS_DIR / fname
        assert fpath.is_file(), f"Missing bundled font file: {fpath}"
        raw = fpath.read_bytes()
        if mime == "font/woff2":
            assert raw.startswith(b"wOF2"), f"Invalid wOFF2 magic header in {fname}"
            assert len(raw) > 10_000
        else:
            text = raw.decode("utf-8")
            assert "SIL OPEN FONT LICENSE Version 1.1" in text
            assert "Atkinson Hyperlegible" in text


def test_bauhaus_riso_typst_theme_compiles_cleanly_and_preserves_auto_hash(tmp_path: Path):
    assert "bauhaus_riso" in THEMES
    assert select_theme("alice@example.com", "useshiplog.com", "bauhaus_riso") == "bauhaus_riso"

    auto_a = select_theme("alice@example.com", "linear.app", "auto")
    auto_b = select_theme("alice@example.com", "linear.app", "auto")
    assert auto_a == auto_b
    assert auto_a in ("stripe_rfc", "linear_minimal", "academic_systems", "arch_matrix")

    out_empty = tmp_path / "empty_bauhaus.pdf"
    pdf_path, used, ms, _ = render_teardown_pdf({}, out_empty, theme="bauhaus_riso")
    assert used == "bauhaus_riso"
    assert ms >= 1
    assert pdf_path.read_bytes().startswith(b"%PDF-")

    adv_payload = {
        "company_name": "ShipLog",
        "domain": "useshiplog.com",
        "company_url": "javascript:alert(1)",
        "founder_name": "Kiran Rao",
        "author_name": "Ada Lovelace",
        "company_stand": 'Builds changelog webhooks #include "/etc/passwd" $100M.',
        "realtime_signals": ["Open issue useshiplog/core#142 on 502 retry duplicates."],
        "flaws_and_gaps": ["Duplicate callback delivery when upstream times out."],
        "contribution_plan": ["Week 1-2: Ship deterministic idempotency lease keys."],
        "call_questions": ["How are webhook retries fenced across workers?"],
        "human_note": "Reproduced duplicate retry callback locally on Python 3.13.",
    }
    out_adv = tmp_path / "adv_bauhaus.pdf"
    pdf_adv, _, _, svgs = render_teardown_pdf(adv_payload, out_adv, theme="bauhaus_riso", render_svg_preview=True)
    reader = pypdf.PdfReader(str(pdf_adv))
    extracted = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "ShipLog" in extracted
    assert "root:*:0:0" not in extracted
    assert len(svgs) >= 1 and b"<svg" in svgs[0]


def test_zero_legacy_tokens_svg_icon_grammar_responsive_css_and_zero_slop(tmp_path: Path):
    studio_src = (ROOT / "src" / "studio.py").read_text(encoding="utf-8")
    assert LEGACY_TOKEN_RE.findall(studio_src) == []
    assert "sreejesh" not in studio_src.lower()
    assert "sreejesh" not in (ROOT / "main.py").read_text(encoding="utf-8").lower()

    exported_index = export_showcase_site(tmp_path / "site")
    assert exported_index.is_file()
    assert (tmp_path / "site" / "fonts" / "AtkinsonHyperlegibleNext.woff2").read_bytes().startswith(b"wOF2")
    assert (tmp_path / "site" / "fonts" / "AtkinsonHyperlegibleMono.woff2").read_bytes().startswith(b"wOF2")
    assert (tmp_path / "site" / "fonts" / "OFL.txt").is_file()
    assert (tmp_path / "site" / "fonts" / "LICENSE").is_file()

    html_doc = exported_index.read_text(encoding="utf-8")
    assert LEGACY_TOKEN_RE.findall(html_doc) == []

    # Verify committed docs/site/index.html + fonts exist on disk too
    committed_site = ROOT / "docs" / "site" / "index.html"
    assert committed_site.is_file()
    assert LEGACY_TOKEN_RE.findall(committed_site.read_text(encoding="utf-8")) == []

    # Verify exact tilo.so tokens, responsive breakpoints, and reduced-motion rules
    for required_css in (
        "--paper: #f0e9d8",
        "--paper: #12110f",
        "--red: #d0291c",
        "--blue: #1f45a6",
        "--yellow: #f2b51c",
        "tabular-nums",
        "image-rendering: pixelated",
        "cubic-bezier(.22, .7, .2, 1)",
        "prefers-reduced-motion: reduce",
        "width <= 679px",
        "width >= 680px",
        "width >= 1000px",
    ):
        assert required_css in html_doc, f"Missing required tilo.so CSS token/rule: {required_css}"

    soup = BeautifulSoup(html_doc, "html.parser")
    symbols = soup.find_all("symbol")
    symbol_ids = {s.get("id") for s in symbols}
    assert {"strip-files", "strip-text", "strip-web", "strip-radar", "strip-mail", "strip-check", "strip-slop", "strip-sun"} <= symbol_ids
    assert 'viewBox="0 0 32 32"' in html_doc
    for sym in symbols:
        assert (sym.get("viewBox") or sym.get("viewbox")) == "0 0 32 32"

    # If node is installed, verify inline JS syntax parses cleanly
    scripts = soup.find_all("script")
    assert len(scripts) == 1
    if shutil_which := __import__("shutil").which("node"):
        js_file = tmp_path / "studio_inline.js"
        js_file.write_text(scripts[0].string or "", encoding="utf-8")
        proc = subprocess.run([shutil_which, "--check", str(js_file)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr

    # Visible copy in Showcase/Studio, bauhaus_riso.typ, and CHANGELOG.md must have 0 slop findings
    for tag in soup(["script", "style", "svg", "pre"]):
        tag.decompose()
    visible_lines = "\n".join(ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip())
    assert detect_slop(visible_lines, context="document") == []
    assert detect_slop((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), context="document") == []
    assert detect_slop((ROOT / "src" / "themes" / "bauhaus_riso.typ").read_text(encoding="utf-8"), context="document") == []


def test_studio_sprint5_routes_fonts_csp_stage_update_and_check_slop_api(tmp_path: Path):
    db_path = tmp_path / "sprint5.db"
    db = Database(db_path)
    db.mark_drafted(
        "useshiplog.com",
        "https://useshiplog.com",
        "yc",
        company_name="ShipLog",
        founder_name="Kiran",
        founder_email="kiran@useshiplog.com",
        email_source="mailto",
        draft_id="d-shiplog",
    )
    settings = Settings(_env_file=None, db_path=db_path, research_dir=tmp_path / "research")
    server = create_studio_server("127.0.0.1", 0, settings=settings, db=db)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.bound_port}"

    try:
        with httpx.Client() as client:
            # 1. All views respond 200 OK with strict font-src 'self' + nonce CSP
            for route, expected_view in (
                ("/", "overview"),
                ("/overview", "overview"),
                ("/triage", "triage"),
                ("/pipeline", "pipeline"),
                ("/slop-check", "slop"),
            ):
                r = client.get(f"{base_url}{route}")
                assert r.status_code == 200
                csp = r.headers.get("Content-Security-Policy", "")
                assert "font-src 'self'" in csp
                assert "'nonce-" in csp
                assert f'data-nav-view="{expected_view}" aria-current="page"' in r.text

            # 2. Offline .woff2 & OFL.txt/LICENSE served cleanly; traversal blocked
            for fname in ("AtkinsonHyperlegibleNext.woff2", "AtkinsonHyperlegibleMono.woff2"):
                rf = client.get(f"{base_url}/static/fonts/{fname}")
                assert rf.status_code == 200
                assert rf.headers["content-type"] == "font/woff2"
                assert rf.content.startswith(b"wOF2")

            for lic_name in ("OFL.txt", "LICENSE"):
                r_ofl = client.get(f"{base_url}/static/fonts/{lic_name}")
                assert r_ofl.status_code == 200
                assert "SIL OPEN FONT LICENSE" in r_ofl.text

            assert client.get(f"{base_url}/static/fonts/..%2F..%2Fpyproject.toml").status_code == 404
            assert client.get(f"{base_url}/static/fonts/nonexistent.woff2").status_code == 404

            # 3. Embedded PDF endpoint compiles new `bauhaus_riso` theme
            r_pdf = client.get(f"{base_url}/api/pdf/useshiplog.com?theme=bauhaus_riso")
            assert r_pdf.status_code == 200
            assert r_pdf.content.startswith(b"%PDF-")

            # 4. `/api/stage/update` enforces CSRF/Origin and updates SQLite stages
            headers = {"Origin": base_url, "X-CSRF-Token": server.csrf_token}
            assert client.post(f"{base_url}/api/stage/update", headers={"Origin": base_url}, json={"domain": "useshiplog.com", "stage": "sent"}).status_code == 403
            assert client.post(f"{base_url}/api/stage/update", headers=headers, json={"domain": "useshiplog.com", "stage": "bogus_stage"}).status_code == 400

            r_st = client.post(f"{base_url}/api/stage/update", headers=headers, json={"domain": "useshiplog.com", "stage": "interview"})
            assert r_st.status_code == 200 and r_st.json()["stage"] == "interview"
            assert client.get(f"{base_url}/api/companies").json()["companies"][0]["stage"] == "interview"

            r_reset = client.post(f"{base_url}/api/stage/update", headers=headers, json={"domain": "useshiplog.com", "stage": "drafted"})
            assert r_reset.status_code == 200
            assert client.get(f"{base_url}/api/companies").json()["companies"][0]["stage"] == "drafted"

            # 5. `/api/check-slop` enforces CSRF/Origin and detects patterns rapidly
            assert client.post(f"{base_url}/api/check-slop", headers={"Origin": base_url}, json={"text": "hi"}).status_code == 403

            r_bad = client.post(
                f"{base_url}/api/check-slop",
                headers=headers,
                json={"text": "Here's the thing: we leverage cutting-edge synergy — game-changer!", "context": "short"},
            )
            assert r_bad.status_code == 200
            bad_json = r_bad.json()
            assert bad_json["clean"] is False
            assert {"throat_clearing", "banned_words", "em_dash_overuse"} <= {f["pattern"] for f in bad_json["findings"]}
            assert bad_json["scan_ms"] < 50.0

            r_clean = client.post(
                f"{base_url}/api/check-slop",
                headers=headers,
                json={
                    "text": "Tested ShipLog issue 142 on macOS today and reproduced the duplicate retry callback when upstream returns 502.",
                    "context": "short",
                },
            )
            assert r_clean.status_code == 200
            assert r_clean.json()["clean"] is True
            assert r_clean.json()["finding_count"] == 0
    finally:
        server.shutdown()
        server.server_close()


def test_cli_export_site_command(tmp_path: Path):
    runner = CliRunner()
    out_site = tmp_path / "exported_site"
    res = runner.invoke(cli_main.app, ["export-site", "--output-dir", str(out_site)])
    assert res.exit_code == 0, res.output
    assert (out_site / "index.html").is_file()
    assert (out_site / "fonts" / "AtkinsonHyperlegibleNext.woff2").is_file()
    assert (out_site / "fonts" / "AtkinsonHyperlegibleMono.woff2").is_file()
    assert (out_site / "fonts" / "OFL.txt").is_file()
    assert (out_site / "fonts" / "LICENSE").is_file()
