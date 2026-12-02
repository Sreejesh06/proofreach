"""Tests for WarmKnock React + GSAP + Lenis showcase bundle, packaged assets, 4 Typst themes, CSP/CSRF guards, and `export-site`."""

from __future__ import annotations

import json
import re
import threading
import tomllib
from pathlib import Path

import httpx
import pypdf
import pytest
import yaml
from bs4 import BeautifulSoup
from typer.testing import CliRunner

from warmknock import cli as cli_main
from warmknock.config import Settings
from warmknock.db import Database
from warmknock.pdf_renderer import THEMES, render_teardown_pdf, select_theme
from warmknock.studio import (
    ALLOWED_FONT_FILES,
    SITE_DIR,
    STATIC_FONTS_DIR,
    create_studio_server,
    export_showcase_site,
)

DISALLOWED_HARSH_BLACK_RE = re.compile(
    r"#000000|#09090b|#0b0b0c|#0d0d0d|#0e0e10|#141416|#18181b", re.I
)
DISALLOWED_GREEN_RE = re.compile(
    r"#1e5b47|#2f7a45|#22b074|#137333|#16a34a|#10b981|#34d399|#8fe3b3", re.I
)

ROOT = Path(__file__).resolve().parent.parent  # repository root

EXPECTED_BRAND_LOGOS = {
    "claude.svg",
    "cloudflare.svg",
    "copilot.svg",
    "cursor.svg",
    "gdocs.svg",
    "gemini.svg",
    "github.svg",
    "gmail.svg",
    "linear.svg",
    "notion.svg",
    "openai.svg",
    "posthog.svg",
    "raycast.svg",
    "stripe.svg",
    "turso.svg",
    "vercel.svg",
    "vscode.svg",
    "windsurf.svg",
    "ycombinator.svg",
    "zed.svg",
}

EXPECTED_MASCOT_WEBP = {
    "mascot-deliver.webp",
    "mascot-knock.webp",
    "mascot-scan.webp",
    "mascot-stamp.webp",
}

EXPECTED_BACKDROP_WEBP = {
    "hero-warm-sky.webp",
    "step-warm-1.webp",
    "step-warm-2.webp",
    "step-warm-3.webp",
    "step-warm-4.webp",
}


def test_pyproject_ci_and_packaged_site_assets():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["name"] == "warmknock"
    assert data["project"]["scripts"]["warmknock"] == "warmknock.cli:main"
    assert data["project"]["scripts"]["warmknock-mcp"] == "warmknock.mcp_server:main"
    # hatchling ships every file inside the package, so themes and the site bundle need no package-data list
    assert data["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["warmknock"]
    assert (ROOT / "warmknock" / "themes").is_dir() and (SITE_DIR / "index.html").is_file()

    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert "verify" in ci["jobs"]
    assert "package" in ci["jobs"]
    assert "web-build" in ci["jobs"]

    assert (ROOT / "web" / "package.json").is_file()
    assert not (ROOT / "web" / "src" / "components" / "StudioWorkspace.tsx").exists()
    assert (SITE_DIR / "index.html").is_file()

    # 1. Verify bundled SIL OFL .woff2 webfonts + licenses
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
            assert "Instrument Serif" in text

    # 2. Verify 20 brand SVG logos
    logos_dir = SITE_DIR / "logos"
    actual_logos = {p.name for p in logos_dir.glob("*.svg")}
    assert actual_logos == EXPECTED_BRAND_LOGOS
    assert len(actual_logos) == 20
    for logo_name in EXPECTED_BRAND_LOGOS:
        svg_text = (logos_dir / logo_name).read_text(encoding="utf-8")
        assert "<svg" in svg_text

    # 3. Verify 4 Ember mascot .webp poses + warmknock-mark.png
    mascot_dir = SITE_DIR / "mascot"
    for m_webp in EXPECTED_MASCOT_WEBP:
        mbuf = (mascot_dir / m_webp).read_bytes()
        assert mbuf[:4] == b"RIFF" and mbuf[8:12] == b"WEBP"
        assert len(mbuf) > 1_000
    mark_png = (mascot_dir / "warmknock-mark.png").read_bytes()
    assert mark_png.startswith(b"\x89PNG\r\n\x1a\n")

    # 4. Verify 5 warm sky/step .webp backdrops + JPEG fallback
    backdrops_dir = SITE_DIR / "backdrops"
    actual_webp_backdrops = {p.name for p in backdrops_dir.glob("*.webp")}
    assert actual_webp_backdrops == EXPECTED_BACKDROP_WEBP
    assert len(actual_webp_backdrops) == 5
    for b_webp in EXPECTED_BACKDROP_WEBP:
        bbuf = (backdrops_dir / b_webp).read_bytes()
        assert bbuf[:4] == b"RIFF" and bbuf[8:12] == b"WEBP"
        assert len(bbuf) > 5_000
    assert (backdrops_dir / "hero-warm-sky.jpg").read_bytes().startswith(b"\xff\xd8\xff")

    # 5. Verify compiled Vite JS and CSS bundles
    assets_dir = SITE_DIR / "assets"
    js_bundles = list(assets_dir.glob("*.js"))
    css_bundles = list(assets_dir.glob("*.css"))
    assert len(js_bundles) >= 3
    assert len(css_bundles) >= 1


def test_four_typst_themes_compile_cleanly_with_warm_palette_and_sandbox(tmp_path: Path):
    assert THEMES == ("stripe_rfc", "linear_minimal", "academic_systems", "arch_matrix")
    auto_a = select_theme("alice@example.com", "linear.app", "auto")
    auto_b = select_theme("alice@example.com", "linear.app", "auto")
    assert auto_a == auto_b
    assert auto_a in THEMES

    for theme_name in THEMES:
        typ_src = (ROOT / "warmknock" / "themes" / f"{theme_name}.typ").read_text(encoding="utf-8")
        assert DISALLOWED_HARSH_BLACK_RE.findall(typ_src) == []
        assert DISALLOWED_GREEN_RE.findall(typ_src) == []

    adv_payload = {
        "company_name": "Kestrel",
        "domain": "kestrel.dev",
        "company_url": "javascript:alert(1)",
        "founder_name": "Kiran Rao",
        "author_name": "Ada Lovelace",
        "company_stand": 'Builds changelog webhooks #include "/etc/passwd" $100M.',
        "realtime_signals": ["Open issue kestrel-hq/core#142 on 502 retry duplicates."],
        "flaws_and_gaps": ["Duplicate callback delivery when upstream times out."],
        "contribution_plan": ["Week 1-2: Ship deterministic idempotency lease keys."],
        "call_questions": ["How are webhook retries fenced across workers?"],
        "human_note": "Reproduced duplicate retry callback locally on Python 3.13.",
    }
    for theme_name in THEMES:
        out_pdf = tmp_path / f"note_{theme_name}.pdf"
        pdf_path, used, ms, svgs = render_teardown_pdf(
            adv_payload, out_pdf, theme=theme_name, render_svg_preview=True
        )
        assert used == theme_name
        assert ms >= 1
        assert pdf_path.read_bytes().startswith(b"%PDF-")
        reader = pypdf.PdfReader(str(pdf_path))
        extracted = "\n".join(p.extract_text() or "" for p in reader.pages)
        assert "Kestrel" in extracted
        assert "root:*:0:0" not in extracted
        assert len(svgs) >= 1 and b"<svg" in svgs[0]


def test_warm_palette_scroll_choreography_and_zero_crud_tabs(tmp_path: Path):
    studio_src = (ROOT / "warmknock" / "studio.py").read_text(encoding="utf-8")
    assert DISALLOWED_HARSH_BLACK_RE.findall(studio_src) == []
    assert DISALLOWED_GREEN_RE.findall(studio_src) == []

    exported_index = export_showcase_site(tmp_path / "site")
    assert exported_index.is_file()

    for bundle_root in (SITE_DIR, ROOT / "docs" / "site", tmp_path / "site"):
        html_doc = (bundle_root / "index.html").read_text(encoding="utf-8")
        assert (bundle_root / "docs.html").is_file()
        docs_html_doc = (bundle_root / "docs.html").read_text(encoding="utf-8")
        assert DISALLOWED_HARSH_BLACK_RE.findall(docs_html_doc) == []
        assert DISALLOWED_GREEN_RE.findall(docs_html_doc) == []
        assert DISALLOWED_HARSH_BLACK_RE.findall(html_doc) == []
        assert DISALLOWED_GREEN_RE.findall(html_doc) == []
        assert "#FAF6F0" in html_doc

        css_files = list((bundle_root / "assets").glob("*.css"))
        assert len(css_files) >= 1
        for css_file in css_files:
            css_text = css_file.read_text(encoding="utf-8")
            assert DISALLOWED_HARSH_BLACK_RE.findall(css_text) == []
            assert DISALLOWED_GREEN_RE.findall(css_text) == []
            for token in (
                "--wk-canvas: #FAF6F0",
                "--wk-ink: #261F1D",
                "--wk-terracotta: #C85A32",
                "--wk-amber: #D9822B",
                "Instrument Serif",
                "Atkinson Hyperlegible Next",
                "Atkinson Hyperlegible Mono",
                ".wk-scroll-progress-fill",
                ".wk-split-left",
                ".wk-showcase-track",
                ".wk-warm-curtain",
                ".wk-hood-card",
                ".wk-footer-monument",
            ):
                assert token in css_text, f"Missing expected design/choreography token {token!r} in {css_file}"
            for removed_selector in (".wk-triage-grid", ".wk-kanban-grid", ".wk-studio-wrap", ".wk-cursor", ".wk-workbench-dialog"):
                assert removed_selector not in css_text
            for added_selector in (".wk-gh-repo-actions", ".wk-motion-copy-btn"):
                assert added_selector in css_text
            assert re.search(r"prefers-reduced-motion:\s*reduce", css_text) is not None

        for js_file in (bundle_root / "assets").glob("*.js"):
            js_text = js_file.read_text(encoding="utf-8")
            for removed_label in ("Open Triage Studio", "Stage Pipeline Board", "Open Draft Prose Linter"):
                assert removed_label not in js_text


def test_studio_routes_assets_traversal_csp_csrf_pdf_and_lint(tmp_path: Path):
    db_path = tmp_path / "studio_routes.db"
    db = Database(db_path)

    with pytest.raises(ValueError, match="127.0.0.1"):
        create_studio_server("0.0.0.0", 0, db=db)

    db.mark_drafted(
        "kestrel.dev",
        "https://kestrel.dev",
        "yc",
        company_name="Kestrel </script>",
        founder_name="Kiran",
        founder_email="kiran@kestrel.dev",
        email_source="mailto",
        draft_id="d-kestrel",
    )
    settings = Settings(_env_file=None, db_path=db_path, research_dir=tmp_path / "research")
    server = create_studio_server("127.0.0.1", 0, settings=settings, db=db)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.bound_port}"

    try:
        with httpx.Client() as client:
            # DNS rebinding Host guard
            assert client.get(f"{base_url}/", headers={"Host": "evil.example"}).status_code == 403

            # Streamlined showcase shell routes + nonce CSP + boot state injection
            for route in ("/", "/overview"):
                r = client.get(f"{base_url}{route}")
                assert r.status_code == 200
                csp = r.headers.get("Content-Security-Policy", "")
                for directive in (
                    "default-src 'none'",
                    "style-src 'self' 'unsafe-inline'",
                    "font-src 'self'",
                    "img-src 'self' data:",
                    "connect-src 'self' https://ungh.cc https://img.shields.io https://api.github.com",
                    "frame-src 'self'",
                    "base-uri 'self'",
                    "form-action 'self'",
                ):
                    assert directive in csp
                nonce_match = re.search(r"script-src 'self' 'nonce-([^']+)'", csp)
                assert nonce_match is not None
                nonce_val = nonce_match.group(1)

                soup = BeautifulSoup(r.text, "html.parser")
                assert soup.find(id="root") is not None
                scripts = soup.find_all("script")
                assert len(scripts) == 2
                for sc in scripts:
                    assert sc.get("nonce") == nonce_val

                boot_inline = scripts[0].string or ""
                assert boot_inline.startswith("window.__WARMKNOCK_BOOT__ = ")
                assert "</script>" not in boot_inline
                boot_json = json.loads(boot_inline[len("window.__WARMKNOCK_BOOT__ = ") : -1])
                assert boot_json["initialView"] == "overview"
                assert boot_json["liveStudio"] is True
                assert boot_json["csrfToken"] == server.csrf_token
                assert boot_json["companies"][0]["domain"] == "kestrel.dev"

            # Standalone documentation portal routes
            for docs_route in ("/docs", "/docs.html"):
                rd = client.get(f"{base_url}{docs_route}")
                assert rd.status_code == 200
                soup_d = BeautifulSoup(rd.text, "html.parser")
                boot_d_inline = (soup_d.find_all("script")[0].string or "")
                boot_d_json = json.loads(boot_d_inline[len("window.__WARMKNOCK_BOOT__ = ") : -1])
                assert boot_d_json["initialView"] == "docs"

            # Removed mock CRUD routes cleanly return 404
            for removed_route in ("/triage", "/pipeline", "/lint"):
                assert client.get(f"{base_url}{removed_route}").status_code == 404

            # Compiled JS & CSS bundles under /assets/*
            for asset_file in (SITE_DIR / "assets").iterdir():
                ra = client.get(f"{base_url}/assets/{asset_file.name}")
                assert ra.status_code == 200
                if asset_file.suffix == ".js":
                    assert "javascript" in ra.headers["content-type"]
                elif asset_file.suffix == ".css":
                    assert "text/css" in ra.headers["content-type"]

            # Bundled SIL OFL fonts under /fonts/*
            for fname, mime in ALLOWED_FONT_FILES.items():
                rf = client.get(f"{base_url}/fonts/{fname}")
                assert rf.status_code == 200
                assert rf.headers["content-type"] == mime
                if mime == "font/woff2":
                    assert rf.content.startswith(b"wOF2")

            # 14 SVG brand logos under /logos/*
            for logo_name in EXPECTED_BRAND_LOGOS:
                rl = client.get(f"{base_url}/logos/{logo_name}")
                assert rl.status_code == 200
                assert rl.headers["content-type"] == "image/svg+xml"
                assert b"<svg" in rl.content

            # Mascot assets under /mascot/*
            for m_webp in EXPECTED_MASCOT_WEBP:
                rm = client.get(f"{base_url}/mascot/{m_webp}")
                assert rm.status_code == 200
                assert rm.headers["content-type"] == "image/webp"
                assert rm.content[:4] == b"RIFF"
            rm_png = client.get(f"{base_url}/mascot/warmknock-mark.png")
            assert rm_png.status_code == 200
            assert rm_png.headers["content-type"] == "image/png"

            # Backdrop assets under /backdrops/*
            for b_webp in EXPECTED_BACKDROP_WEBP:
                rb = client.get(f"{base_url}/backdrops/{b_webp}")
                assert rb.status_code == 200
                assert rb.headers["content-type"] == "image/webp"
                assert rb.content[:4] == b"RIFF"

            # Strict path-traversal 404 guards across every static prefix
            for traversal in (
                "/..%2Fpyproject.toml",
                "/assets/..%2F..%2Fpyproject.toml",
                "/fonts/..%2F..%2Fpyproject.toml",
                "/logos/..%2F..%2Fpyproject.toml",
                "/mascot/..%2F..%2Fpyproject.toml",
                "/backdrops/..%2F..%2Fpyproject.toml",
                "/assets/nonexistent.js",
                "/fonts/nonexistent.woff2",
                "/logos/nonexistent.svg",
            ):
                assert client.get(f"{base_url}{traversal}").status_code == 404, traversal

            # Companies & Typst PDF preview endpoints
            r_cos = client.get(f"{base_url}/api/companies")
            assert r_cos.status_code == 200
            assert r_cos.json()["companies"][0]["domain"] == "kestrel.dev"

            r_pdf = client.get(f"{base_url}/api/pdf/kestrel.dev?theme=stripe_rfc")
            assert r_pdf.status_code == 200
            assert r_pdf.headers["content-type"] == "application/pdf"
            assert r_pdf.content.startswith(b"%PDF-")

            # CSRF + Origin enforcement on POST endpoints
            headers = {"Origin": base_url, "X-CSRF-Token": server.csrf_token}
            assert (
                client.post(
                    f"{base_url}/api/stage/update",
                    headers={"Origin": base_url},
                    json={"domain": "kestrel.dev", "stage": "sent"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"{base_url}/api/stage/update",
                    headers={"Origin": "https://evil.example", "X-CSRF-Token": server.csrf_token},
                    json={"domain": "kestrel.dev", "stage": "sent"},
                ).status_code
                == 403
            )

            # Prose lint API CSRF + inspection checks
            assert (
                client.post(
                    f"{base_url}/api/lint",
                    headers={"Origin": base_url},
                    json={"text": "hi"},
                ).status_code
                == 403
            )
            r_bad = client.post(
                f"{base_url}/api/lint",
                headers=headers,
                json={
                    "text": "Here's the thing: we leverage cutting-edge synergy — game-changer!",
                    "context": "short",
                },
            )
            assert r_bad.status_code == 200
            bad_json = r_bad.json()
            assert bad_json["clean"] is False
            assert {"throat_clearing", "banned_words", "em_dash_overuse"} <= {
                f["pattern"] for f in bad_json["issues"]
            }
            assert bad_json["scan_ms"] < 50.0

            r_clean = client.post(
                f"{base_url}/api/lint",
                headers=headers,
                json={
                    "text": "Tested Kestrel issue 142 on macOS today and reproduced the duplicate retry callback when upstream returns 502.",
                    "context": "short",
                },
            )
            assert r_clean.status_code == 200
            assert r_clean.json()["clean"] is True
            assert r_clean.json()["issue_count"] == 0
    finally:
        server.shutdown()
        server.server_close()


def test_cli_export_site_command(tmp_path: Path):
    runner = CliRunner()
    out_site = tmp_path / "exported_site"
    res = runner.invoke(cli_main.app, ["export-site", "--output-dir", str(out_site)])
    assert res.exit_code == 0, res.output
    assert (out_site / "index.html").is_file()
    for fname in ALLOWED_FONT_FILES:
        assert (out_site / "fonts" / fname).is_file()
    for logo_name in EXPECTED_BRAND_LOGOS:
        assert (out_site / "logos" / logo_name).is_file()
    for m_webp in EXPECTED_MASCOT_WEBP:
        assert (out_site / "mascot" / m_webp).is_file()
    assert (out_site / "mascot" / "warmknock-mark.png").is_file()
    for b_webp in EXPECTED_BACKDROP_WEBP:
        assert (out_site / "backdrops" / b_webp).is_file()
    assert len(list((out_site / "assets").glob("*.js"))) >= 3
    assert len(list((out_site / "assets").glob("*.css"))) >= 1


def test_cloudflare_static_assets_config_headers_and_workflow(tmp_path: Path):
    from warmknock.prose_lint import detect_prose_issues

    wrangler_path = ROOT / "wrangler.jsonc"
    assert wrangler_path.is_file()
    raw_jsonc = wrangler_path.read_text(encoding="utf-8")
    stripped_json = re.sub(r"^\s*//.*$", "", raw_jsonc, flags=re.MULTILINE)
    cfg = json.loads(stripped_json)

    assert cfg["name"] == "warmknock"
    assert cfg["compatibility_date"] == "2026-11-29"
    assert cfg["workers_dev"] is True
    assert cfg["observability"]["enabled"] is True
    assert cfg["observability"]["logs"]["enabled"] is True
    assert cfg["observability"]["traces"]["enabled"] is True
    assert cfg["assets"]["directory"] == "./docs/site"
    assert cfg["assets"]["not_found_handling"] == "single-page-application"

    # Guarantee $0.00/mo pure static-asset serving with 0 Worker invocations and 0 paid bindings
    assert "main" not in cfg
    assert "run_worker_first" not in cfg["assets"]
    for forbidden_binding in (
        "r2_buckets",
        "containers",
        "durable_objects",
        "queues",
        "kv_namespaces",
        "d1_databases",
        "hyperdrive",
        "vectorize",
        "ai",
        "analytics_engine_datasets",
        "services",
        "workflows",
        "mtls_certificates",
        "send_email",
    ):
        assert forbidden_binding not in cfg, f"Paid or stateful binding {forbidden_binding!r} must not be configured"

    web_pkg = json.loads((ROOT / "web" / "package.json").read_text(encoding="utf-8"))
    assert "wrangler" in web_pkg["devDependencies"]
    for script_name in ("sync-site", "cf:dev", "cf:dry-run", "cf:deploy"):
        assert script_name in web_pkg["scripts"]

    exported_index = export_showcase_site(tmp_path / "cf_site")
    src_headers_path = ROOT / "web" / "public" / "_headers"
    assert src_headers_path.is_file()
    expected_headers = src_headers_path.read_text(encoding="utf-8")

    for target_headers in (
        SITE_DIR / "_headers",
        ROOT / "docs" / "site" / "_headers",
        exported_index.parent / "_headers",
    ):
        assert target_headers.is_file(), f"Missing synced _headers at {target_headers}"
        assert target_headers.read_text(encoding="utf-8") == expected_headers

    for line in expected_headers.splitlines():
        assert len(line) < 2000

    for required_snippet in (
        "Content-Security-Policy:",
        "default-src 'none'",
        "script-src 'self'",
        "font-src 'self'",
        "img-src 'self' data:",
        "connect-src 'self' https://ungh.cc https://img.shields.io https://api.github.com",
        "frame-ancestors 'none'",
        "X-Content-Type-Options: nosniff",
        "X-Frame-Options: DENY",
        "Referrer-Policy: strict-origin-when-cross-origin",
        "Permissions-Policy:",
        "/assets/*",
        "/fonts/*.woff2",
        "! Cache-Control",
        "Cache-Control: public, max-age=31536000, immutable",
    ):
        assert required_snippet in expected_headers

    wf_path = ROOT / ".github" / "workflows" / "deploy-cloudflare.yml"
    assert wf_path.is_file()
    wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    job = wf["jobs"]["cloudflare-static-assets"]
    assert "secrets." not in str(job.get("if", ""))

    step_runs = "\n".join(str(step.get("run", "")) for step in job["steps"])
    assert "npm --prefix web run cf:dry-run" in step_runs
    assert 'if [ -z "${CLOUDFLARE_API_TOKEN:-}" ] || [ -z "${CLOUDFLARE_ACCOUNT_ID:-}" ]; then' in step_runs
    assert "exit 0" in step_runs

    deploy_doc = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert detect_prose_issues(deploy_doc, context="document") == []
