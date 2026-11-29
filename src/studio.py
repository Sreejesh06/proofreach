"""Localhost review Studio (`127.0.0.1:7842`) and static landing page exporter (`docs/site/index.html`).

Security invariants:
  - Binds exclusively to `127.0.0.1` (refuses `0.0.0.0` or external interfaces).
  - Enforces `Host` allowlisting against DNS rebinding.
  - Enforces same-origin `Origin` + `hmac.compare_digest` CSRF tokens on every `POST` route.
  - Serves bundled SIL OFL `.woff2` fonts locally under strict `font-src 'self'` + script nonce CSP.
"""

from __future__ import annotations

import hmac
import html
import json
import logging
import re
import secrets
import shutil
import time
import tomllib
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, unquote, urlparse

from src.compose import academic_email_advisory, build_gmail_compose_url, recommend_send_window
from src.config import ROOT, Settings, get_settings
from src.db import STAGES, Database
from src.intelligence.extractor import CompanyProfile
from src.pdf_renderer import THEMES, build_typst_payload, render_teardown_pdf, select_theme
from src.playbooks import validate_playbook_draft
from src.profile import PROFILE_PATH, Profile, ProfileError, load_profile
from src.prose_lint import CLIENT_LINT_RULES, detect_prose_issues
from src.research import CompanyResearch, FILLER_PATTERNS
from src.utils import strip_markdown

log = logging.getLogger(__name__)

_SAFE_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
_EMAIL_ADDR_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MAX_POST_BYTES = 262_144  # 256 KB ceiling on JSON POST bodies

STATIC_FONTS_DIR = Path(__file__).resolve().parent / "static" / "fonts"
ALLOWED_FONT_FILES: dict[str, str] = {
    "AtkinsonHyperlegibleNext.woff2": "font/woff2",
    "AtkinsonHyperlegibleMono.woff2": "font/woff2",
    "OFL.txt": "text/plain; charset=utf-8",
    "LICENSE": "text/plain; charset=utf-8",
}
ALLOWED_VIEWS = ("overview", "triage", "pipeline", "lint")
ALLOWED_PIPELINE_STAGES = ("drafted", *STAGES)

THEME_LABELS: dict[str, str] = {
    "stripe_rfc": "Stripe RFC",
    "linear_minimal": "Linear",
    "academic_systems": "Academic",
    "arch_matrix": "Matrix",
}

DEMO_SIGNAL_ENTRIES: tuple[dict[str, Any], ...] = (
    {
        "domain": "kestrel.dev",
        "company_name": "Kestrel",
        "founder_name": "Kiran Rao",
        "to_email": "kiran@kestrel.dev",
        "status": "drafted",
        "stage": "drafted",
        "mode": "internship",
        "theme": "stripe_rfc",
        "note": "Reproduced webhook duplicate callback when upstream returns HTTP 502 on retry.",
        "subject": "Kestrel webhook retry idempotency (issue 142)",
        "body": (
            "Hi Kiran,\n\n"
            "Tested Kestrel's Python changelog webhook locally today and hit issue 142 when an endpoint "
            "times out with a 502 before acknowledging receipt. Ran into the same duplicate delivery race "
            "building my Go event relay and fixed it with a deterministic idempotency lease key.\n\n"
            "Wrote up a 1-page Typst engineering note on how that maps to your worker loop for a backend "
            "intern role. Happy to send the pdf over or hop on a 15-min call next week?\n\n"
            "Alex"
        ),
        "gh_signals": 3,
        "has_hn": True,
        "word_count": 82,
        "updated_at": "2026-11-29",
        "top_signal": "issue #142 · duplicate webhook delivery on 502 retry timeout",
        "send_window": "Tue 8:45 AM PST",
        "compose_url": "https://mail.google.com/mail/?view=cm&fs=1",
    },
    {
        "domain": "headlamp.dev",
        "company_name": "Headlamp",
        "founder_name": "Joaquim Rocha",
        "to_email": "maintainers@headlamp.dev",
        "status": "drafted",
        "stage": "sent",
        "mode": "oss-first-pr",
        "theme": "academic_systems",
        "note": "Verified watch-cache reconnect under kind cluster API restart.",
        "subject": "Headlamp watch-cache reconnect fix (PR 420)",
        "body": (
            "Hi Joaquim,\n\n"
            "Opened https://github.com/cncf/headlamp/pull/420 fixing the informer watch-cache reconnect "
            "stall when a kube-apiserver lease rotates under packet loss. Tested the patch against a 3-node "
            "kind cluster and cut stale table flashes to zero.\n\n"
            "Would appreciate your design feedback on a quick 15-min call next week.\n\n"
            "Note: Used Proofreach to organize repo signals while preparing PR 420; patch and tests verified locally by hand."
        ),
        "gh_signals": 4,
        "has_hn": False,
        "word_count": 71,
        "updated_at": "2026-11-28",
        "top_signal": "PR #420 · kube-apiserver watch-cache reconnect race",
        "send_window": "Wed 9:15 AM CET",
        "compose_url": "https://mail.google.com/mail/?view=cm&fs=1",
    },
    {
        "domain": "turso.tech",
        "company_name": "Turso",
        "founder_name": "Glauber Costa",
        "to_email": "glauber@turso.tech",
        "status": "drafted",
        "stage": "replied",
        "mode": "internship",
        "theme": "linear_minimal",
        "note": "Benchmarked embedded replica sync frame batching over 120ms RTT.",
        "subject": "Turso embedded replica frame batching on high-RTT links",
        "body": (
            "Hi Glauber,\n\n"
            "Benchmarked libSQL embedded replica sync from Bengaluru to us-east today and noticed frame "
            "acknowledgements serialize every 64 pages over high-RTT links. Built a Rust WAL shipping prototype "
            "that pipelines 4 batches in flight and cuts cold sync time from 1.9s to 610ms.\n\n"
            "Put together a 1-page note with the flamegraph and benchmark script for a systems intern role. "
            "Open to a 15-min call next week?\n\n"
            "Alex"
        ),
        "gh_signals": 5,
        "has_hn": True,
        "word_count": 78,
        "updated_at": "2026-11-27",
        "top_signal": "libsql#819 · embedded replica WAL batching over 120ms RTT",
        "send_window": "Thu 9:00 AM EST",
        "compose_url": "https://mail.google.com/mail/?view=cm&fs=1",
    },
    {
        "domain": "hatchet.run",
        "company_name": "Hatchet",
        "founder_name": "Alexander Belanger",
        "to_email": "alex@hatchet.run",
        "status": "drafted",
        "stage": "interview",
        "mode": "freelance-audit",
        "theme": "arch_matrix",
        "note": "Traced Python worker gRPC heartbeat jitter when asyncio loop blocks >500ms.",
        "subject": "Hatchet Python SDK gRPC heartbeat jitter note",
        "body": (
            "Hi Alexander,\n\n"
            "Ran Hatchet's Python worker under CPU-heavy Pydantic validation batches and saw gRPC keepalive "
            "pings queue behind the main event loop when tasks exceed 500ms. Moving heartbeat frames onto a "
            "dedicated background channel kept 200 concurrent slots stable without false evictions.\n\n"
            "Sketched a 1-page architecture note on a scoped weekend audit for the channel patch. Happy to send "
            "the pdf or hop on a 15-min call next week?\n\n"
            "Alex"
        ),
        "gh_signals": 3,
        "has_hn": True,
        "word_count": 79,
        "updated_at": "2026-11-26",
        "top_signal": "hatchet-py#211 · gRPC keepalive starvation under CPU-bound tasks",
        "send_window": "Tue 9:00 AM EST",
        "compose_url": "https://mail.google.com/mail/?view=cm&fs=1",
    },
)


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON escaping `<`, `>`, and `&` so `</script>` inside untrusted data can never break out."""
    raw = json.dumps(obj, ensure_ascii=False)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _load_optional_profile() -> Optional[Profile]:
    if PROFILE_PATH.is_file():
        try:
            return load_profile(PROFILE_PATH)
        except ProfileError:
            return None
    return None


def _resolve_repo_meta() -> tuple[str, str, str]:
    """Read canonical Repository URL, `owner/repo` slug, and version from `pyproject.toml` dynamically."""
    default_url = "https://github.com/org/proofreach"
    repo_url = default_url
    repo_slug = "org/proofreach"
    ver_tag = "v0.3"
    try:
        raw = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        proj = raw.get("project", {})
        raw_ver = str(proj.get("version") or "").strip()
        if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", raw_ver):
            parts = raw_ver.split(".")
            ver_tag = f"v{parts[0]}.{parts[1]}"
        cand = str(proj.get("urls", {}).get("Repository") or "").strip().rstrip("/")
        if cand.startswith(("https://github.com/", "http://github.com/")):
            slug = cand.split("github.com/", 1)[1].strip("/")
            if slug.count("/") == 1 and all(re.fullmatch(r"[A-Za-z0-9_.-]+", seg) for seg in slug.split("/")):
                repo_url = cand
                repo_slug = slug
    except Exception:
        pass
    return repo_url, repo_slug, ver_tag


def _collect_studio_companies(db: Database, settings: Settings, profile: Optional[Profile]) -> list[dict[str, Any]]:
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM companies WHERE status IN ('drafted', 'queued', 'skipped') "
            "ORDER BY CASE status WHEN 'drafted' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END, updated_at DESC LIMIT 200"
        ).fetchall()

    items: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        dom = str(d.get("domain") or "").strip().lower()
        if not dom or not _SAFE_DOMAIN_RE.fullmatch(dom):
            continue
        rj: dict[str, Any] = {}
        if d.get("research_json"):
            try:
                rj = json.loads(d["research_json"])
            except ValueError:
                rj = {}

        co_name = str(d.get("company_name") or "").strip() or dom
        founder_clean = str(d.get("founder_name") or "").strip()
        salutation = (founder_clean or co_name).split()[0] if (founder_clean or co_name).split() else dom
        to_email = str(d.get("founder_email") or "")
        subject = str(d.get("draft_subject") or rj.get("email_subject") or f"{co_name} engineering note")
        body = str(
            d.get("draft_body")
            or rj.get("email_body")
            or (
                f"Hi {salutation},\n\n"
                f"Studied {co_name}'s engineering surface on {dom} and sketched a short 1-page architecture note "
                f"on concrete reliability edges I could help own. Happy to send the pdf over or hop on a quick "
                f"15-min call next week?\n\nBest,\n{profile.first_name if profile else 'Candidate'}"
            )
        )
        theme = str(d.get("pdf_theme") or "stripe_rfc")
        if theme not in THEMES:
            theme = "stripe_rfc"
        mode = str(d.get("playbook_mode") or "internship")
        note = str(d.get("human_note") or "")
        status_val = str(d.get("status") or "queued")
        stage_val = str(d.get("stage") or status_val or "drafted")

        signals = [str(s).strip() for s in (rj.get("realtime_signals") or []) if str(s).strip()]
        gaps = [str(g).strip() for g in (rj.get("flaws_and_gaps") or []) if str(g).strip()]
        gh_count = sum(1 for s in signals if "github" in s.lower() or "#" in s)
        has_hn = any("hn" in s.lower() or "hacker news" in s.lower() for s in signals)
        top_sig = (signals[0] if signals else (gaps[0] if gaps else f"Reviewed public engineering surface on {dom}"))[:140]

        window = recommend_send_window(settings.prefer_regions, dom)
        compose_url = build_gmail_compose_url(to_email, subject, body)
        words = len(body.split())

        items.append(
            {
                "domain": dom,
                "company_name": co_name,
                "founder_name": founder_clean,
                "to_email": to_email,
                "status": status_val,
                "stage": stage_val,
                "mode": mode,
                "theme": theme,
                "note": note,
                "subject": subject,
                "body": body,
                "gh_signals": gh_count or len(gaps),
                "has_hn": has_hn,
                "word_count": words,
                "updated_at": str(d.get("updated_at") or "")[:10],
                "sent_at": str(d.get("sent_at") or "")[:10],
                "replied_at": str(d.get("replied_at") or "")[:10],
                "top_signal": top_sig,
                "send_window": window.summary,
                "compose_url": compose_url,
            }
        )
    return items


def _ensure_company_pdf(
    domain: str,
    theme: str,
    db: Database,
    settings: Settings,
    profile: Optional[Profile],
) -> tuple[bytes, str, int]:
    """Compile or refresh the sandboxed local Typst PDF for `domain` and `theme`."""
    resolved_theme = select_theme(
        profile.email if (profile and profile.email) else (profile.name if profile else "candidate"),
        domain,
        theme,
    )
    saved_row: Optional[dict[str, Any]] = None
    with db._conn() as conn:
        row = conn.execute("SELECT * FROM companies WHERE domain = ?", (domain,)).fetchone()
        if row is not None:
            saved_row = dict(row)

    co_name = strip_markdown(str((saved_row or {}).get("company_name") or "")).strip() or domain.split(".")[0].title() or domain
    founder_full = strip_markdown(str((saved_row or {}).get("founder_name") or "")).strip()
    first, _, last = founder_full.partition(" ")
    human_note = str((saved_row or {}).get("human_note") or "")
    mode = str((saved_row or {}).get("playbook_mode") or "internship")

    rj: dict[str, Any] = {}
    if saved_row and saved_row.get("research_json"):
        try:
            rj = json.loads(saved_row["research_json"])
        except ValueError:
            rj = {}

    clean_summary = strip_markdown(str(rj.get("company_stand") or "")).strip()[:200] or f"{co_name} engineering platform."
    clean_gaps = [strip_markdown(str(g)).strip() for g in (rj.get("flaws_and_gaps") or []) if strip_markdown(str(g)).strip()]
    clean_hook = (clean_gaps[0][:200] if clean_gaps else "") or f"Studied {co_name} workflows."
    try:
        company_obj = CompanyProfile(
            company_name=co_name,
            one_line_summary=clean_summary,
            core_domain="DevTools",
            founder_first_name=first.strip() or None,
            founder_last_name=last.strip() or None,
            personalized_hook=clean_hook,
        )
    except Exception:
        company_obj = CompanyProfile(
            company_name=domain,
            one_line_summary=f"{domain} engineering platform.",
            core_domain="DevTools",
            personalized_hook=f"Studied {domain} workflows.",
        )

    try:
        research_obj = CompanyResearch.model_validate(rj)
    except Exception:
        def _clean_items(key: str, fallback: list[str], min_items: int = 1) -> list[str]:
            vals = [strip_markdown(str(x)).strip() for x in (rj.get(key) or []) if strip_markdown(str(x)).strip()]
            return vals if len(vals) >= min_items else fallback

        stand_clean = strip_markdown(str(rj.get("company_stand") or "")).strip()
        research_obj = CompanyResearch(
            target_role_track="backend engineering intern",
            company_stand=stand_clean or f"{co_name} builds developer and workflow infrastructure at {domain}.",
            realtime_signals=_clean_items("realtime_signals", [f"Reviewed public engineering surface on {domain}."], 1),
            stack_and_architecture=_clean_items("stack_and_architecture", ["Web & API runtime"], 1),
            flaws_and_gaps=_clean_items(
                "flaws_and_gaps",
                [
                    f"Idempotency and retry boundary hardening across {co_name} external integrations.",
                    "End-to-end observability and regression test coverage on core workflows.",
                ],
                2,
            ),
            contribution_plan=_clean_items(
                "contribution_plan",
                [
                    "Week 1-2: Ship deterministic retry and boundary tests across core endpoints.",
                    "Week 2-4: Add latency telemetry and production integration benchmarks.",
                ],
                2,
            ),
            call_questions=_clean_items(
                "call_questions",
                [
                    f"Which reliability or throughput bottleneck on {co_name}'s roadmap is sharpest right now?",
                    "How are integration regressions caught in CI before deploy today?",
                    "What would make an incoming engineer useful in Week 2?",
                ],
                3,
            ),
            email_format_archetype="repo_issue_teardown",
            alignment_rationale="Direct systems match.",
            email_subject=f"{co_name} architecture note",
            email_body=(
                f"Hi {first.strip() or co_name},\n\n"
                f"Studied {co_name}'s public workflows on {domain} and wrote up a short 1-page engineering "
                f"note on retry idempotency and observability edges I could help own right away. "
                f"Would you be open to a quick 15-min call next week to discuss an intern or scoped trial role?\n\n"
                f"Best,\n{profile.first_name if profile else 'Candidate'}"
            ),
        )

    payload = build_typst_payload(
        domain=domain,
        company_url=str((saved_row or {}).get("url") or f"https://{domain}"),
        company=company_obj,
        research=research_obj,
        profile=profile,
        mode=mode,
        theme=resolved_theme,
        human_note=human_note,
    )

    research_dir = settings.research_dir if settings.research_dir.is_absolute() else ROOT / settings.research_dir
    out_pdf = research_dir / "pdfs" / f"{domain}-{resolved_theme}.pdf"
    pdf_path, used_theme, compile_ms, _ = render_teardown_pdf(payload, out_pdf, theme=resolved_theme)
    db.save_artifact_metadata(domain, pdf_path=str(pdf_path), pdf_theme=used_theme)
    return pdf_path.read_bytes(), used_theme, compile_ms


def _shared_warm_stone_css(font_base: str) -> str:
    return f"""
    @font-face {{
      font-family: 'Atkinson Hyperlegible Next';
      src: url('{font_base}/AtkinsonHyperlegibleNext.woff2') format('woff2');
      font-weight: 200 800;
      font-style: normal;
      font-display: swap;
    }}
    @font-face {{
      font-family: 'Atkinson Hyperlegible Mono';
      src: url('{font_base}/AtkinsonHyperlegibleMono.woff2') format('woff2');
      font-weight: 200 800;
      font-style: normal;
      font-display: swap;
    }}
    :root {{
      color-scheme: light;
      --bg-canvas: #F6F5F1;
      --bg-surface: #FCFBF9;
      --bg-subtle: #EEECE6;
      --bg-terminal: #161615;
      --fg-terminal: #ECE9E1;
      --muted-terminal: #8F8A80;
      --ok-terminal: #7EC2A8;
      --ink-primary: #191918;
      --ink-secondary: #57534E;
      --ink-muted: #878279;
      --border-hairline: rgba(25, 25, 24, 0.085);
      --border-strong: rgba(25, 25, 24, 0.15);
      --accent: #1E5B47;
      --accent-soft: #E5EFEA;
      --warn-soft: #F5EFE0;
      --warn-ink: #7C5816;
      --danger-soft: #F6E8E6;
      --danger-ink: #8F2D24;
      --radius-sm: 6px;
      --radius-md: 10px;
      --radius-lg: 12px;
      --shadow-card: 0 1px 2px rgba(25, 25, 24, 0.04), 0 6px 20px -12px rgba(25, 25, 24, 0.06);
      --sans: 'Atkinson Hyperlegible Next', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      --mono: 'Atkinson Hyperlegible Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    *, *::before, *::after {{ box-sizing: border-box; }}
    html {{
      background: var(--bg-canvas);
      color: var(--ink-primary);
      font-family: var(--sans);
      font-size: 16px;
      line-height: 1.55;
      -webkit-font-smoothing: antialiased;
      scroll-behavior: smooth;
    }}
    body {{
      margin: 0;
      background: var(--bg-canvas);
      color: var(--ink-primary);
    }}
    [hidden] {{ display: none !important; }}
    a {{ color: inherit; text-decoration: none; }}
    code, pre, kbd, .mono {{ font-family: var(--mono); font-variant-numeric: tabular-nums; }}
    .num {{ font-variant-numeric: tabular-nums; }}

    /* Top Header */
    .site-header {{
      border-bottom: 1px solid var(--border-hairline);
      background: rgba(246, 245, 241, 0.92);
      backdrop-filter: blur(8px);
      position: sticky;
      top: 0;
      z-index: 30;
    }}
    .header-inner {{
      max-width: 820px;
      margin: 0 auto;
      padding: 0 24px;
      min-height: 64px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }}
    .header-inner.wide {{
      max-width: 1280px;
    }}
    .brand-group {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .brand-link {{
      display: inline-flex;
      align-items: center;
      gap: 9px;
      font-weight: 650;
      font-size: 1.02rem;
      letter-spacing: -0.02em;
      color: var(--ink-primary);
    }}
    .brand-mark {{
      width: 22px;
      height: 22px;
      border-radius: 6px;
      background: var(--bg-terminal);
      color: var(--fg-terminal);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .meta-pill {{
      font-family: var(--mono);
      font-size: 0.75rem;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--bg-subtle);
      color: var(--ink-secondary);
      border: 1px solid var(--border-hairline);
    }}
    .meta-pill.pine {{
      background: var(--accent-soft);
      color: var(--accent);
      border-color: rgba(30, 91, 71, 0.18);
    }}
    .header-nav {{
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }}
    .nav-link, .nav-tab {{
      font-family: var(--sans);
      font-size: 0.88rem;
      font-weight: 500;
      color: var(--ink-secondary);
      background: transparent;
      border: 1px solid transparent;
      border-radius: var(--radius-sm);
      padding: 6px 10px;
      cursor: pointer;
      transition: color 140ms ease, background-color 140ms ease, border-color 140ms ease;
    }}
    .nav-link:hover, .nav-tab:hover {{
      color: var(--ink-primary);
      background: var(--bg-subtle);
    }}
    .nav-tab[aria-current="page"] {{
      color: var(--ink-primary);
      background: var(--bg-surface);
      border-color: var(--border-strong);
      box-shadow: 0 1px 2px rgba(25, 25, 24, 0.04);
    }}

    /* Centered 820px Essential Column */
    .essential-wrap {{
      max-width: 820px;
      margin: 0 auto;
      padding: 56px 24px 72px;
    }}
    .hero {{
      margin-bottom: 52px;
    }}
    .hero h1 {{
      margin: 0 0 16px;
      font-size: clamp(1.95rem, 4vw, 2.75rem);
      line-height: 1.13;
      letter-spacing: -0.03em;
      font-weight: 700;
      color: var(--ink-primary);
      text-wrap: balance;
    }}
    .hero-lead {{
      margin: 0 0 28px;
      font-size: 1.06rem;
      line-height: 1.62;
      color: var(--ink-secondary);
      max-width: 62ch;
    }}

    /* Grounded Dark Terminal Card */
    .terminal-card {{
      background: var(--bg-terminal);
      color: var(--fg-terminal);
      border-radius: var(--radius-lg);
      border: 1px solid rgba(255, 255, 255, 0.08);
      box-shadow: 0 14px 34px -16px rgba(25, 25, 24, 0.28);
      overflow: hidden;
    }}
    .terminal-bar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 10px 14px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
      background: rgba(255, 255, 255, 0.02);
      flex-wrap: wrap;
    }}
    .term-tabs {{
      display: flex;
      align-items: center;
      gap: 4px;
    }}
    .term-tab {{
      font-family: var(--sans);
      font-size: 0.8rem;
      font-weight: 500;
      color: var(--muted-terminal);
      background: transparent;
      border: 1px solid transparent;
      border-radius: var(--radius-sm);
      padding: 4px 10px;
      cursor: pointer;
      transition: color 120ms ease, background-color 120ms ease;
    }}
    .term-tab:hover {{
      color: var(--fg-terminal);
    }}
    .term-tab[aria-selected="true"] {{
      color: var(--fg-terminal);
      background: rgba(255, 255, 255, 0.09);
      border-color: rgba(255, 255, 255, 0.11);
    }}
    .copy-btn {{
      font-family: var(--mono);
      font-size: 0.76rem;
      color: var(--fg-terminal);
      background: rgba(255, 255, 255, 0.07);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: var(--radius-sm);
      padding: 4px 10px;
      cursor: pointer;
      transition: background-color 120ms ease;
    }}
    .copy-btn:hover {{
      background: rgba(255, 255, 255, 0.14);
    }}
    .terminal-cmd-row {{
      padding: 16px 18px 14px;
      font-family: var(--mono);
      font-size: 0.88rem;
      line-height: 1.5;
      overflow-x: auto;
      white-space: nowrap;
    }}
    .term-prompt {{
      color: var(--muted-terminal);
      user-select: none;
      margin-right: 8px;
    }}
    .terminal-log {{
      padding: 13px 18px 16px;
      border-top: 1px solid rgba(255, 255, 255, 0.07);
      font-family: var(--mono);
      font-size: 0.8rem;
      line-height: 1.7;
      color: var(--muted-terminal);
      display: grid;
      gap: 2px;
    }}
    .terminal-log .ok {{
      color: var(--ok-terminal);
      margin-right: 6px;
    }}
    .terminal-log .hi {{
      color: var(--fg-terminal);
    }}

    /* Sections */
    .section-block {{
      margin-top: 48px;
    }}
    .section-heading {{
      font-size: 0.8rem;
      font-family: var(--mono);
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--ink-muted);
      margin: 0 0 14px;
      font-weight: 600;
    }}
    .steps-card {{
      background: var(--bg-surface);
      border: 1px solid var(--border-hairline);
      border-radius: var(--radius-md);
      box-shadow: var(--shadow-card);
      overflow: hidden;
    }}
    .step-row {{
      display: grid;
      grid-template-columns: 38px 1fr;
      gap: 12px;
      padding: 18px 20px;
      border-bottom: 1px solid var(--border-hairline);
      align-items: baseline;
    }}
    .step-row:last-child {{
      border-bottom: none;
    }}
    .step-num {{
      font-family: var(--mono);
      font-size: 0.82rem;
      font-weight: 600;
      color: var(--accent);
      font-variant-numeric: tabular-nums;
    }}
    .step-title {{
      font-weight: 650;
      color: var(--ink-primary);
      font-size: 0.96rem;
      margin: 0 0 4px;
    }}
    .step-desc {{
      margin: 0;
      font-size: 0.91rem;
      color: var(--ink-secondary);
      line-height: 1.55;
    }}
    .step-desc code, .mode-card code, .safety-item code {{
      font-size: 0.82rem;
      padding: 1px 5px;
      border-radius: 4px;
      background: var(--bg-subtle);
      color: var(--ink-primary);
    }}

    /* 2x2 Modes Grid */
    .modes-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }}
    .mode-card {{
      background: var(--bg-surface);
      border: 1px solid var(--border-hairline);
      border-radius: var(--radius-md);
      padding: 16px 18px;
      box-shadow: var(--shadow-card);
    }}
    .mode-top {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
    }}
    .mode-name {{
      font-family: var(--mono);
      font-size: 0.88rem;
      font-weight: 600;
      color: var(--ink-primary);
    }}
    .mode-tag {{
      font-size: 0.74rem;
      color: var(--ink-muted);
      font-family: var(--mono);
    }}
    .mode-desc {{
      margin: 0;
      font-size: 0.89rem;
      color: var(--ink-secondary);
      line-height: 1.52;
    }}

    /* 3-Column Safety Strip */
    .safety-strip {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }}
    .safety-item {{
      background: var(--bg-subtle);
      border: 1px solid var(--border-hairline);
      border-radius: var(--radius-md);
      padding: 14px 16px;
    }}
    .safety-title {{
      font-size: 0.88rem;
      font-weight: 650;
      color: var(--ink-primary);
      margin: 0 0 4px;
    }}
    .safety-desc {{
      margin: 0;
      font-size: 0.84rem;
      color: var(--ink-secondary);
      line-height: 1.5;
    }}

    /* Quiet Footer */
    .site-footer {{
      margin-top: 56px;
      padding-top: 20px;
      border-top: 1px solid var(--border-hairline);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      font-size: 0.82rem;
      color: var(--ink-muted);
    }}
    .site-footer a:hover {{
      color: var(--ink-primary);
    }}

    /* Studio Operational Views (Triage, Pipeline, Draft lint) */
    .studio-wrap {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 24px;
    }}
    .edu-banner {{
      margin-bottom: 16px;
      padding: 10px 14px;
      border-radius: var(--radius-sm);
      background: var(--warn-soft);
      color: var(--warn-ink);
      border: 1px solid rgba(124, 88, 22, 0.18);
      font-size: 0.86rem;
    }}
    .triage-grid {{
      display: grid;
      grid-template-columns: 270px minmax(0, 1fr) minmax(0, 1fr);
      gap: 16px;
      align-items: start;
    }}
    .panel-card {{
      background: var(--bg-surface);
      border: 1px solid var(--border-hairline);
      border-radius: var(--radius-md);
      box-shadow: var(--shadow-card);
      overflow: hidden;
    }}
    .panel-head {{
      padding: 12px 16px;
      border-bottom: 1px solid var(--border-hairline);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .panel-title {{
      font-size: 0.88rem;
      font-weight: 650;
      color: var(--ink-primary);
      margin: 0;
    }}
    .queue-list {{
      max-height: 640px;
      overflow-y: auto;
    }}
    .queue-item {{
      width: 100%;
      text-align: left;
      background: transparent;
      border: none;
      border-bottom: 1px solid var(--border-hairline);
      padding: 12px 16px;
      cursor: pointer;
      font-family: var(--sans);
      transition: background-color 120ms ease;
    }}
    .queue-item:hover {{
      background: var(--bg-subtle);
    }}
    .queue-item[aria-selected="true"] {{
      background: var(--accent-soft);
    }}
    .queue-co {{
      font-size: 0.9rem;
      font-weight: 600;
      color: var(--ink-primary);
      display: flex;
      justify-content: space-between;
      gap: 6px;
    }}
    .queue-sub {{
      font-size: 0.78rem;
      color: var(--ink-muted);
      font-family: var(--mono);
      margin-top: 2px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}
    .editor-body {{
      padding: 16px;
      display: grid;
      gap: 12px;
    }}
    .field-group {{
      display: grid;
      gap: 4px;
    }}
    .field-label {{
      font-size: 0.76rem;
      font-family: var(--mono);
      color: var(--ink-muted);
    }}
    .text-input, .text-area, .select-input {{
      width: 100%;
      font-family: var(--sans);
      font-size: 0.9rem;
      color: var(--ink-primary);
      background: var(--bg-canvas);
      border: 1px solid var(--border-strong);
      border-radius: var(--radius-sm);
      padding: 8px 10px;
    }}
    .text-area {{
      min-height: 220px;
      line-height: 1.55;
      resize: vertical;
      font-family: var(--mono);
      font-size: 0.85rem;
    }}
    .text-input:focus, .text-area:focus, .select-input:focus {{
      outline: 2px solid rgba(30, 91, 71, 0.35);
      outline-offset: 1px;
      border-color: var(--accent);
    }}
    .editor-actions {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      padding-top: 4px;
    }}
    .btn {{
      font-family: var(--sans);
      font-size: 0.86rem;
      font-weight: 600;
      padding: 8px 14px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border-strong);
      background: var(--bg-surface);
      color: var(--ink-primary);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}
    .btn:hover {{
      background: var(--bg-subtle);
    }}
    .btn-primary {{
      background: var(--accent);
      border-color: var(--accent);
      color: #FCFBF9;
    }}
    .btn-primary:hover {{
      background: #174939;
    }}
    .badge {{
      font-family: var(--mono);
      font-size: 0.75rem;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--bg-subtle);
      color: var(--ink-secondary);
      font-variant-numeric: tabular-nums;
    }}
    .badge.ok {{
      background: var(--accent-soft);
      color: var(--accent);
    }}
    .badge.warn {{
      background: var(--warn-soft);
      color: var(--warn-ink);
    }}
    .badge.danger {{
      background: var(--danger-soft);
      color: var(--danger-ink);
    }}
    .theme-pills {{
      display: flex;
      gap: 4px;
      flex-wrap: wrap;
    }}
    .theme-pill {{
      font-family: var(--mono);
      font-size: 0.74rem;
      padding: 4px 8px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border-hairline);
      background: var(--bg-canvas);
      color: var(--ink-secondary);
      cursor: pointer;
    }}
    .theme-pill[aria-pressed="true"] {{
      background: var(--ink-primary);
      color: var(--bg-surface);
      border-color: var(--ink-primary);
    }}
    .pdf-frame {{
      width: 100%;
      height: 540px;
      border: none;
      background: var(--bg-subtle);
      display: block;
    }}
    .data-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.88rem;
    }}
    .data-table th {{
      text-align: left;
      padding: 10px 14px;
      background: var(--bg-subtle);
      color: var(--ink-secondary);
      font-weight: 600;
      font-size: 0.78rem;
      border-bottom: 1px solid var(--border-hairline);
    }}
    .data-table td {{
      padding: 10px 14px;
      border-bottom: 1px solid var(--border-hairline);
      vertical-align: middle;
    }}
    .lint-grid {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 16px;
      align-items: start;
    }}
    .lint-list {{
      padding: 16px;
      display: grid;
      gap: 10px;
    }}
    .lint-card {{
      padding: 12px 14px;
      border-radius: var(--radius-sm);
      background: var(--bg-canvas);
      border: 1px solid var(--border-hairline);
      font-size: 0.86rem;
    }}
    .modal-backdrop {{
      position: fixed;
      inset: 0;
      background: rgba(25, 25, 24, 0.36);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
      z-index: 60;
    }}
    .modal-box {{
      background: var(--bg-surface);
      border: 1px solid var(--border-strong);
      border-radius: var(--radius-md);
      max-width: 440px;
      width: 100%;
      padding: 20px;
      box-shadow: var(--shadow-card);
    }}

    @media (max-width: 980px) {{
      .triage-grid, .lint-grid {{
        grid-template-columns: 1fr;
      }}
    }}
    @media (max-width: 680px) {{
      .essential-wrap {{
        padding: 36px 18px 56px;
      }}
      .modes-grid, .safety-strip {{
        grid-template-columns: 1fr;
      }}
      .step-row {{
        grid-template-columns: 1fr;
        gap: 4px;
      }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{
        transition: none !important;
        scroll-behavior: auto !important;
      }}
    }}
    """


def _essential_overview_markup(repo_url: str, repo_slug: str) -> str:
    esc_url = html.escape(repo_url, quote=True)
    esc_slug = html.escape(repo_slug)
    cmd_skill = f"npx skills add {esc_slug}"
    cmd_cli = "uv tool install proofreach && proofreach init --resume cv.pdf --github you"
    cmd_mcp = "uvx --from proofreach proofreach-mcp"
    return f"""
    <div class="essential-wrap">
      <section class="hero">
        <h1>Cold outreach grounded in a startup's open issues and docs.</h1>
        <p class="hero-lead">
          Point proofreach at a seed startup. It reads their open GitHub issues, <code>/docs</code>, and Launch HN threads, compiles a 1-page Typst engineering note locally in 80ms, and stages a 75-word draft in Gmail without ever auto-sending.
        </p>

        <div class="terminal-card" role="region" aria-label="Quickstart commands">
          <div class="terminal-bar">
            <div class="term-tabs" role="tablist" aria-label="Install method">
              <button type="button" class="term-tab" role="tab" aria-selected="true" data-cmd="{html.escape(cmd_skill, quote=True)}">Agent skill</button>
              <button type="button" class="term-tab" role="tab" aria-selected="false" data-cmd="{html.escape(cmd_cli, quote=True)}">CLI</button>
              <button type="button" class="term-tab" role="tab" aria-selected="false" data-cmd="{html.escape(cmd_mcp, quote=True)}">MCP</button>
            </div>
            <button type="button" class="copy-btn" id="copyCmdBtn">Copy</button>
          </div>
          <div class="terminal-cmd-row">
            <span class="term-prompt">$</span><span id="activeCmdText">{cmd_skill}</span>
          </div>
          <div class="terminal-log" aria-label="Sample run output">
            <div><span class="ok">✓</span><span class="hi">profile verified</span> from cv.pdf + github</div>
            <div><span class="ok">✓</span><span class="hi">found 0-PR issue #142</span> on target repo</div>
            <div><span class="ok">✓</span><span class="hi">compiled 1-page note</span> (stripe_rfc, 78ms)</div>
            <div><span class="ok">✓</span><span class="hi">staged 82-word draft</span> · 0 lint warnings · messages.send absent</div>
          </div>
        </div>
      </section>

      <section class="section-block" id="how-it-works">
        <h2 class="section-heading">How a run works</h2>
        <div class="steps-card">
          <div class="step-row">
            <div class="step-num">01</div>
            <div>
              <p class="step-title">Verify your own work first</p>
              <p class="step-desc"><code>proofreach init</code> reads your PDF resume (including hidden LaTeX links) and public GitHub PRs into a strict URL allowlist so drafts never invent skills.</p>
            </div>
          </div>
          <div class="step-row">
            <div class="step-num">02</div>
            <div>
              <p class="step-title">Read live engineering surface</p>
              <p class="step-desc"><code>tiny-fix</code> and <code>research</code> check open issues with zero open PRs, broken <code>/docs</code> links, <code>/changelog</code> pages, and Hacker News threads.</p>
            </div>
          </div>
          <div class="step-row">
            <div class="step-num">03</div>
            <div>
              <p class="step-title">Compile a 1-page Typst note</p>
              <p class="step-desc">Local <code>typst</code> renders a clean PDF across four layouts (<code>stripe_rfc</code>, <code>linear_minimal</code>, <code>academic_systems</code>, <code>arch_matrix</code>) inside an isolated temp root.</p>
            </div>
          </div>
          <div class="step-row">
            <div class="step-num">04</div>
            <div>
              <p class="step-title">Review and open in Gmail</p>
              <p class="step-desc">Check word count and prose lint rules in <code>studio</code> (<code>127.0.0.1:7842</code>) and open a pre-filled Gmail compose tab with send-window timing.</p>
            </div>
          </div>
        </div>
      </section>

      <section class="section-block" id="modes">
        <h2 class="section-heading">Modes</h2>
        <div class="modes-grid">
          <div class="mode-card">
            <div class="mode-top">
              <span class="mode-name">internship</span>
              <span class="mode-tag">--mode internship</span>
            </div>
            <p class="mode-desc">Pitch under-25-person seed teams with a 30-day contribution plan tied to an open SDK or docs issue.</p>
          </div>
          <div class="mode-card">
            <div class="mode-top">
              <span class="mode-name">freelance-audit</span>
              <span class="mode-tag">--mode freelance-audit</span>
            </div>
            <p class="mode-desc">Propose a fixed-scope weekend reliability, SDK, or MCP integration patch with concrete deliverables.</p>
          </div>
          <div class="mode-card">
            <div class="mode-top">
              <span class="mode-name">oss-first-pr</span>
              <span class="mode-tag">requires --pr-url</span>
            </div>
            <p class="mode-desc">Share maintainer context only after submitting a tested pull request, with automatic tool disclosure.</p>
          </div>
          <div class="mode-card">
            <div class="mode-top">
              <span class="mode-name">hackathon-sponsor</span>
              <span class="mode-tag">--mode hackathon-sponsor</span>
            </div>
            <p class="mode-desc">Draft developer-API prize tracks and workshop briefs for student engineering hackathons.</p>
          </div>
        </div>
      </section>

      <section class="section-block" id="safety">
        <h2 class="section-heading">Safety defaults</h2>
        <div class="safety-strip">
          <div class="safety-item">
            <p class="safety-title">Draft-only client</p>
            <p class="safety-desc"><code>messages.send</code> and <code>drafts.send</code> are absent from the client and blocked in CI.</p>
          </div>
          <div class="safety-item">
            <p class="safety-title">19-rule prose linter</p>
            <p class="safety-desc"><code>proofreach lint</code> flags filler phrases, puffery, weak verbs, and formatting clutter before staging.</p>
          </div>
          <div class="safety-item">
            <p class="safety-title">10 drafts/day ceiling</p>
            <p class="safety-desc">Hard daily cap and MX verification protect personal and university <code>.edu</code> accounts.</p>
          </div>
        </div>
      </section>

      <footer class="site-footer">
        <span>MIT License · Draft-only local outreach tool</span>
        <a href="{esc_url}" target="_blank" rel="noopener noreferrer">github.com/{esc_slug} ↗</a>
      </footer>
    </div>
    """


def _render_static_landing_html(font_base: str = "./fonts") -> str:
    repo_url, repo_slug, ver_tag = _resolve_repo_meta()
    esc_url = html.escape(repo_url, quote=True)
    esc_ver = html.escape(ver_tag)
    css = _shared_warm_stone_css(font_base)
    overview_html = _essential_overview_markup(repo_url, repo_slug)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>proofreach · Cold outreach grounded in open issues and docs</title>
  <meta name="description" content="Read a seed startup's open GitHub issues, /docs, and HN threads, compile a 1-page Typst engineering note locally in 80ms, and stage a plain-text draft in Gmail.">
  <style>{css}</style>
</head>
<body>
  <header class="site-header">
    <div class="header-inner">
      <div class="brand-group">
        <a href="#" class="brand-link">
          <span class="brand-mark" aria-hidden="true">
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
              <path d="M3.5 4.5H12.5M3.5 8H10.5M3.5 11.5H8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
              <circle cx="12" cy="11.5" r="1.5" fill="#7EC2A8"/>
            </svg>
          </span>
          <span>proofreach</span>
        </a>
        <span class="meta-pill">{esc_ver} · MIT</span>
      </div>
      <nav class="header-nav" aria-label="Primary">
        <a class="nav-link" href="#how-it-works">How it works</a>
        <a class="nav-link" href="#modes">Modes</a>
        <a class="nav-link" href="{esc_url}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>
      </nav>
    </div>
  </header>

  <main>
    {overview_html}
  </main>

  <script>
    (function () {{
      var tabs = Array.prototype.slice.call(document.querySelectorAll('.term-tab'));
      var cmdEl = document.getElementById('activeCmdText');
      var copyBtn = document.getElementById('copyCmdBtn');
      tabs.forEach(function (tab) {{
        tab.addEventListener('click', function () {{
          tabs.forEach(function (t) {{ t.setAttribute('aria-selected', 'false'); }});
          tab.setAttribute('aria-selected', 'true');
          if (cmdEl) cmdEl.textContent = tab.getAttribute('data-cmd') || '';
          if (copyBtn) copyBtn.textContent = 'Copy';
        }});
      }});
      if (copyBtn && cmdEl) {{
        copyBtn.addEventListener('click', function () {{
          var text = cmdEl.textContent || '';
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(text).then(function () {{
              copyBtn.textContent = 'Copied';
              setTimeout(function () {{ copyBtn.textContent = 'Copy'; }}, 1600);
            }}).catch(function () {{}});
          }}
        }});
      }}
    }})();
  </script>
</body>
</html>
"""


def _render_studio_html(
    *,
    csrf_token: str,
    csp_nonce: str,
    bound_port: int,
    companies: list[dict[str, Any]],
    drafts_today: int,
    max_daily: int,
    voice_label: str,
    edu_warning: str,
    initial_view: str = "overview",
    static_export: bool = False,
) -> str:
    if static_export:
        return _render_static_landing_html("./fonts")

    view_key = initial_view if initial_view in ALLOWED_VIEWS else "overview"
    repo_url, repo_slug, ver_tag = _resolve_repo_meta()
    esc_url = html.escape(repo_url, quote=True)
    esc_ver = html.escape(ver_tag)
    script_nonce_attr = f' nonce="{html.escape(csp_nonce, quote=True)}"' if csp_nonce else ""
    css = _shared_warm_stone_css("/static/fonts")
    overview_html = _essential_overview_markup(repo_url, repo_slug)

    active_records = companies if companies else list(DEMO_SIGNAL_ENTRIES)
    state_json = _safe_json_for_script(
        {
            "csrfToken": csrf_token,
            "initialView": view_key,
            "usingDemo": len(companies) == 0,
            "companies": active_records,
            "stages": list(ALLOWED_PIPELINE_STAGES),
            "themes": [{"id": t, "label": THEME_LABELS.get(t, t)} for t in THEMES],
            "lintRules": CLIENT_LINT_RULES,
            "fillerPatterns": list(FILLER_PATTERNS),
            "voice": voice_label,
        }
    )

    edu_html = f'<div class="edu-banner">{html.escape(edu_warning)}</div>' if edu_warning else ""
    theme_buttons = "".join(
        f'<button type="button" class="theme-pill" data-theme-id="{html.escape(t, quote=True)}" '
        f'aria-pressed="{"true" if idx == 0 else "false"}">{html.escape(THEME_LABELS.get(t, t))}</button>'
        for idx, t in enumerate(THEMES)
    )

    def _nav_attrs(name: str) -> str:
        cur = ' aria-current="page"' if view_key == name else ""
        return f'data-nav-view="{name}"{cur}'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>proofreach studio · 127.0.0.1:{bound_port}</title>
  <style>{css}</style>
</head>
<body>
  <header class="site-header">
    <div class="header-inner wide">
      <div class="brand-group">
        <a href="/overview" class="brand-link" data-link-view="overview">
          <span class="brand-mark" aria-hidden="true">
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
              <path d="M3.5 4.5H12.5M3.5 8H10.5M3.5 11.5H8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
              <circle cx="12" cy="11.5" r="1.5" fill="#7EC2A8"/>
            </svg>
          </span>
          <span>proofreach</span>
        </a>
        <span class="meta-pill">{esc_ver} · MIT</span>
        <span class="meta-pill pine" title="Draft-Only Guardrail Active">Draft-Only Guardrail Active · <span class="num">{drafts_today}/{max_daily}</span> today</span>
      </div>
      <nav class="header-nav" aria-label="Studio views">
        <button type="button" class="nav-tab" {_nav_attrs("overview")}>Overview</button>
        <button type="button" class="nav-tab" {_nav_attrs("triage")}>Triage</button>
        <button type="button" class="nav-tab" {_nav_attrs("pipeline")}>Pipeline</button>
        <button type="button" class="nav-tab" {_nav_attrs("lint")}>Draft lint</button>
        <button type="button" class="nav-tab" id="shortcutsBtn" title="Keyboard shortcuts (?)">?</button>
        <a class="nav-link" href="{esc_url}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>
      </nav>
    </div>
  </header>

  <main>
    <section id="view-overview"{"" if view_key == "overview" else " hidden"}>
      {overview_html}
    </section>

    <section id="view-triage" class="studio-wrap"{"" if view_key == "triage" else " hidden"}>
      {edu_html}
      <div class="triage-grid">
        <div class="panel-card">
          <div class="panel-head">
            <h2 class="panel-title">Targets</h2>
            <span class="badge num" id="queueCountBadge">0</span>
          </div>
          <div class="queue-list" id="queueList" role="listbox" aria-label="Target startups"></div>
        </div>

        <div class="panel-card">
          <div class="panel-head">
            <h2 class="panel-title" id="editorCompanyTitle">Draft</h2>
            <div style="display:flex;gap:6px;align-items:center;">
              <span class="badge num" id="wordCountBadge">0 words</span>
              <span class="badge ok" id="lintStatusBadge">Clean prose</span>
            </div>
          </div>
          <div class="editor-body">
            <div class="field-group">
              <label class="field-label" for="toEmailInput">Recipient</label>
              <input id="toEmailInput" class="text-input mono" type="email" autocomplete="off">
            </div>
            <div class="field-group">
              <label class="field-label" for="subjectInput">Subject</label>
              <input id="subjectInput" class="text-input" type="text" autocomplete="off">
            </div>
            <div class="field-group">
              <label class="field-label" for="noteInput">Observation note</label>
              <input id="noteInput" class="text-input" type="text" autocomplete="off" placeholder="1-line note from testing their repo or /docs">
            </div>
            <div class="field-group">
              <label class="field-label" for="bodyInput">Plain-text body</label>
              <textarea id="bodyInput" class="text-area"></textarea>
            </div>
            <div class="editor-actions">
              <div style="display:flex;gap:8px;align-items:center;">
                <button type="button" class="btn" id="saveDraftBtn">Save draft</button>
                <span class="field-label" id="saveFeedback"></span>
              </div>
              <a id="openComposeBtn" class="btn btn-primary" href="https://mail.google.com/mail/?view=cm&amp;fs=1" target="_blank" rel="noopener noreferrer">Open in Gmail ↗</a>
            </div>
          </div>
        </div>

        <div class="panel-card">
          <div class="panel-head">
            <h2 class="panel-title">Typst 1-page note</h2>
            <div class="theme-pills" id="themePills">{theme_buttons}</div>
          </div>
          <iframe id="pdfFrame" class="pdf-frame" title="Compiled Typst engineering note preview"></iframe>
        </div>
      </div>
    </section>

    <section id="view-pipeline" class="studio-wrap"{"" if view_key == "pipeline" else " hidden"}>
      <div class="panel-card">
        <div class="panel-head">
          <h2 class="panel-title">Outreach pipeline</h2>
          <span class="badge" id="pipelineSummaryBadge">Local SQLite</span>
        </div>
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr>
                <th>Company</th>
                <th>Recipient</th>
                <th>Top signal</th>
                <th>Words</th>
                <th>Send window</th>
                <th>Stage</th>
              </tr>
            </thead>
            <tbody id="pipelineTableBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section id="view-lint" class="studio-wrap"{"" if view_key == "lint" else " hidden"}>
      <div class="lint-grid">
        <div class="panel-card">
          <div class="panel-head">
            <h2 class="panel-title">Draft lint</h2>
            <button type="button" class="btn" id="runLintBtn">Check prose</button>
          </div>
          <div class="editor-body">
            <label class="field-label" for="lintInput">Paste an outreach email or markdown note</label>
            <textarea id="lintInput" class="text-area" placeholder="Paste draft text to check for filler phrases, weak verbs, binary contrasts, and formatting clutter."></textarea>
          </div>
        </div>
        <div class="panel-card">
          <div class="panel-head">
            <h2 class="panel-title">Findings</h2>
            <span class="badge ok" id="lintSummaryBadge">0 lint warnings</span>
          </div>
          <div class="lint-list" id="lintFindingsList"></div>
        </div>
      </div>
    </section>
  </main>

  <div class="modal-backdrop" id="shortcutsModal" hidden>
    <div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="shortcutsTitle">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
        <h2 class="panel-title" id="shortcutsTitle">Keyboard shortcuts</h2>
        <button type="button" class="btn" id="closeShortcutsBtn">Close</button>
      </div>
      <div style="display:grid;gap:8px;font-size:0.86rem;color:var(--ink-secondary);">
        <div><kbd>1</kbd>–<kbd>4</kbd> Switch Overview, Triage, Pipeline, Draft lint</div>
        <div><kbd>j</kbd> / <kbd>k</kbd> Next / previous target in Triage</div>
        <div><kbd>t</kbd> Cycle Typst PDF layout</div>
        <div><kbd>s</kbd> or <kbd>Cmd+S</kbd> Save draft</div>
        <div><kbd>o</kbd> Open current draft in Gmail Compose</div>
        <div><kbd>?</kbd> / <kbd>Esc</kbd> Toggle this dialog</div>
      </div>
    </div>
  </div>

  <script{script_nonce_attr}>
    (function () {{
      const STATE = {state_json};
      let activeView = STATE.initialView || 'overview';
      let records = Array.isArray(STATE.companies) ? STATE.companies.slice() : [];
      let selectedIndex = 0;

      const compiledRules = (STATE.lintRules || []).map(function (r) {{
        try {{ return {{ pattern: r.pattern, regex: new RegExp(r.regex, r.flags || 'i'), fix: r.fix }}; }}
        catch (_e) {{ return null; }}
      }}).filter(Boolean);

      const navButtons = Array.from(document.querySelectorAll('[data-nav-view]'));
      const views = {{
        overview: document.getElementById('view-overview'),
        triage: document.getElementById('view-triage'),
        pipeline: document.getElementById('view-pipeline'),
        lint: document.getElementById('view-lint')
      }};

      /* Hero Terminal Tabs */
      const termTabs = Array.from(document.querySelectorAll('.term-tab'));
      const activeCmdText = document.getElementById('activeCmdText');
      const copyCmdBtn = document.getElementById('copyCmdBtn');
      termTabs.forEach(function (tab) {{
        tab.addEventListener('click', function () {{
          termTabs.forEach(function (t) {{ t.setAttribute('aria-selected', 'false'); }});
          tab.setAttribute('aria-selected', 'true');
          if (activeCmdText) activeCmdText.textContent = tab.getAttribute('data-cmd') || '';
          if (copyCmdBtn) copyCmdBtn.textContent = 'Copy';
        }});
      }});
      if (copyCmdBtn && activeCmdText) {{
        copyCmdBtn.addEventListener('click', function () {{
          const txt = activeCmdText.textContent || '';
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(txt).then(function () {{
              copyCmdBtn.textContent = 'Copied';
              setTimeout(function () {{ copyCmdBtn.textContent = 'Copy'; }}, 1600);
            }}).catch(function () {{}});
          }}
        }});
      }}

      function setView(viewName, pushUrl) {{
        const target = views[viewName] ? viewName : 'overview';
        activeView = target;
        Object.keys(views).forEach(function (k) {{
          if (views[k]) views[k].hidden = (k !== target);
        }});
        navButtons.forEach(function (btn) {{
          if (btn.getAttribute('data-nav-view') === target) {{
            btn.setAttribute('aria-current', 'page');
          }} else {{
            btn.removeAttribute('aria-current');
          }}
        }});
        if (pushUrl && window.history && window.history.pushState) {{
          const path = target === 'overview' ? '/' : '/' + target;
          window.history.pushState({{ view: target }}, '', path);
        }}
      }}

      navButtons.forEach(function (btn) {{
        btn.addEventListener('click', function () {{
          setView(btn.getAttribute('data-nav-view') || 'overview', true);
        }});
      }});

      const overviewLink = document.querySelector('[data-link-view="overview"]');
      if (overviewLink) {{
        overviewLink.addEventListener('click', function (ev) {{
          ev.preventDefault();
          setView('overview', true);
        }});
      }}

      /* Client-side live lint check for Triage editor */
      function quickLintCount(text) {{
        if (!text || !text.trim()) return 0;
        let hits = 0;
        if (text.indexOf('\\u2014') !== -1) hits += 1;
        const sample = text.slice(0, 4096);
        for (let i = 0; i < compiledRules.length; i++) {{
          if (compiledRules[i].regex.test(sample)) hits += 1;
        }}
        return hits;
      }}

      const queueList = document.getElementById('queueList');
      const queueCountBadge = document.getElementById('queueCountBadge');
      const editorCompanyTitle = document.getElementById('editorCompanyTitle');
      const toEmailInput = document.getElementById('toEmailInput');
      const subjectInput = document.getElementById('subjectInput');
      const noteInput = document.getElementById('noteInput');
      const bodyInput = document.getElementById('bodyInput');
      const wordCountBadge = document.getElementById('wordCountBadge');
      const lintStatusBadge = document.getElementById('lintStatusBadge');
      const saveDraftBtn = document.getElementById('saveDraftBtn');
      const saveFeedback = document.getElementById('saveFeedback');
      const openComposeBtn = document.getElementById('openComposeBtn');
      const pdfFrame = document.getElementById('pdfFrame');
      const themeButtons = Array.from(document.querySelectorAll('[data-theme-id]'));

      function buildGmailUrl(to, subj, body) {{
        const params = new URLSearchParams();
        params.set('view', 'cm');
        params.set('fs', '1');
        if (to) params.set('to', to);
        if (subj) params.set('su', subj);
        if (body) params.set('body', body);
        return 'https://mail.google.com/mail/?' + params.toString().replace(/\\+/g, '%20');
      }}

      function updateEditorMeters() {{
        const subj = subjectInput ? subjectInput.value : '';
        const body = bodyInput ? bodyInput.value : '';
        const to = toEmailInput ? toEmailInput.value.trim() : '';
        const words = body.trim() ? body.trim().split(/\\s+/).length : 0;
        if (wordCountBadge) {{
          wordCountBadge.textContent = words + ' words';
          wordCountBadge.className = 'badge num ' + (words >= 45 && words <= 110 ? 'ok' : 'warn');
        }}
        const warnings = quickLintCount(subj + '\\n' + body);
        if (lintStatusBadge) {{
          if (warnings === 0) {{
            lintStatusBadge.textContent = 'Clean prose';
            lintStatusBadge.className = 'badge ok';
          }} else {{
            lintStatusBadge.textContent = warnings + (warnings === 1 ? ' lint warning' : ' lint warnings');
            lintStatusBadge.className = 'badge warn';
          }}
        }}
        if (openComposeBtn) {{
          openComposeBtn.href = buildGmailUrl(to, subj, body);
        }}
      }}

      function renderQueue() {{
        if (!queueList) return;
        queueList.textContent = '';
        if (queueCountBadge) queueCountBadge.textContent = String(records.length);
        records.forEach(function (rec, idx) {{
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'queue-item';
          btn.setAttribute('role', 'option');
          btn.setAttribute('aria-selected', idx === selectedIndex ? 'true' : 'false');

          const top = document.createElement('div');
          top.className = 'queue-co';
          const nm = document.createElement('span');
          nm.textContent = rec.company_name || rec.domain;
          const st = document.createElement('span');
          st.className = 'badge';
          st.textContent = rec.stage || rec.status || 'drafted';
          top.appendChild(nm);
          top.appendChild(st);

          const sub = document.createElement('div');
          sub.className = 'queue-sub';
          sub.textContent = rec.top_signal || rec.domain;

          btn.appendChild(top);
          btn.appendChild(sub);
          btn.addEventListener('click', function () {{ selectCompany(idx); }});
          queueList.appendChild(btn);
        }});
      }}

      function selectCompany(idx) {{
        if (!records.length) return;
        selectedIndex = Math.max(0, Math.min(idx, records.length - 1));
        const rec = records[selectedIndex];
        renderQueue();
        if (editorCompanyTitle) editorCompanyTitle.textContent = (rec.company_name || rec.domain) + ' · ' + rec.domain;
        if (toEmailInput) toEmailInput.value = rec.to_email || '';
        if (subjectInput) subjectInput.value = rec.subject || '';
        if (noteInput) noteInput.value = rec.note || '';
        if (bodyInput) bodyInput.value = rec.body || '';
        if (saveFeedback) saveFeedback.textContent = '';
        themeButtons.forEach(function (b) {{
          b.setAttribute('aria-pressed', b.getAttribute('data-theme-id') === (rec.theme || 'stripe_rfc') ? 'true' : 'false');
        }});
        updateEditorMeters();
        if (pdfFrame && !STATE.usingDemo) {{
          pdfFrame.src = '/api/pdf/' + encodeURIComponent(rec.domain) + '?theme=' + encodeURIComponent(rec.theme || 'stripe_rfc');
        }}
      }}

      [toEmailInput, subjectInput, noteInput, bodyInput].forEach(function (el) {{
        if (el) el.addEventListener('input', updateEditorMeters);
      }});

      async function postJson(url, payload) {{
        const res = await fetch(url, {{
          method: 'POST',
          headers: {{
            'Content-Type': 'application/json',
            'X-CSRF-Token': STATE.csrfToken
          }},
          body: JSON.stringify(payload)
        }});
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
        return data;
      }}

      async function saveCurrentDraft() {{
        if (!records.length) return;
        const rec = records[selectedIndex];
        const activeThemeBtn = themeButtons.find(function (b) {{ return b.getAttribute('aria-pressed') === 'true'; }});
        const chosenTheme = activeThemeBtn ? activeThemeBtn.getAttribute('data-theme-id') : (rec.theme || 'stripe_rfc');
        try {{
          const data = await postJson('/api/draft/update', {{
            domain: rec.domain,
            to_email: toEmailInput ? toEmailInput.value.trim() : '',
            subject: subjectInput ? subjectInput.value : '',
            body: bodyInput ? bodyInput.value : '',
            note: noteInput ? noteInput.value : '',
            theme: chosenTheme
          }});
          rec.to_email = toEmailInput.value.trim();
          rec.subject = subjectInput.value;
          rec.body = bodyInput.value;
          rec.note = noteInput.value;
          rec.theme = chosenTheme;
          STATE.usingDemo = false;
          if (openComposeBtn && data.compose_url) openComposeBtn.href = data.compose_url;
          if (saveFeedback) saveFeedback.textContent = 'Saved';
        }} catch (err) {{
          if (saveFeedback) saveFeedback.textContent = err.message || 'Save failed';
        }}
      }}

      if (saveDraftBtn) saveDraftBtn.addEventListener('click', saveCurrentDraft);

      themeButtons.forEach(function (btn) {{
        btn.addEventListener('click', async function () {{
          if (!records.length) return;
          const themeId = btn.getAttribute('data-theme-id') || 'stripe_rfc';
          themeButtons.forEach(function (b) {{ b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'); }});
          const rec = records[selectedIndex];
          rec.theme = themeId;
          try {{
            await postJson('/api/render-pdf', {{
              domain: rec.domain,
              theme: themeId,
              note: noteInput ? noteInput.value : ''
            }});
            if (pdfFrame) {{
              pdfFrame.src = '/api/pdf/' + encodeURIComponent(rec.domain) + '?theme=' + encodeURIComponent(themeId) + '&t=' + Date.now();
            }}
          }} catch (_e) {{}}
        }});
      }});

      /* Pipeline Table */
      const pipelineTableBody = document.getElementById('pipelineTableBody');
      function renderPipelineTable() {{
        if (!pipelineTableBody) return;
        pipelineTableBody.textContent = '';
        records.forEach(function (rec) {{
          const tr = document.createElement('tr');
          const tdCo = document.createElement('td');
          tdCo.textContent = (rec.company_name || rec.domain) + ' (' + rec.domain + ')';

          const tdTo = document.createElement('td');
          tdTo.className = 'mono';
          tdTo.textContent = rec.to_email || '-';

          const tdSig = document.createElement('td');
          tdSig.textContent = rec.top_signal || '-';

          const tdWords = document.createElement('td');
          tdWords.className = 'num';
          tdWords.textContent = String(rec.word_count || 0);

          const tdWin = document.createElement('td');
          tdWin.textContent = rec.send_window || '-';

          const tdStage = document.createElement('td');
          const sel = document.createElement('select');
          sel.className = 'select-input';
          (STATE.stages || []).forEach(function (st) {{
            const opt = document.createElement('option');
            opt.value = st;
            opt.textContent = st;
            if ((rec.stage || 'drafted') === st) opt.selected = true;
            sel.appendChild(opt);
          }});
          sel.addEventListener('change', async function () {{
            try {{
              await postJson('/api/stage/update', {{ domain: rec.domain, stage: sel.value }});
              rec.stage = sel.value;
              renderQueue();
            }} catch (_e) {{}}
          }});
          tdStage.appendChild(sel);

          tr.appendChild(tdCo);
          tr.appendChild(tdTo);
          tr.appendChild(tdSig);
          tr.appendChild(tdWords);
          tr.appendChild(tdWin);
          tr.appendChild(tdStage);
          pipelineTableBody.appendChild(tr);
        }});
      }}

      /* Draft Lint View */
      const lintInput = document.getElementById('lintInput');
      const runLintBtn = document.getElementById('runLintBtn');
      const lintSummaryBadge = document.getElementById('lintSummaryBadge');
      const lintFindingsList = document.getElementById('lintFindingsList');

      function renderLintFindings(issues, scanMs) {{
        if (!lintFindingsList || !lintSummaryBadge) return;
        lintFindingsList.textContent = '';
        if (!issues.length) {{
          lintSummaryBadge.textContent = '0 lint warnings · ' + scanMs + 'ms';
          lintSummaryBadge.className = 'badge ok';
          const cleanBox = document.createElement('div');
          cleanBox.className = 'lint-card';
          cleanBox.textContent = 'Clean prose. No filler phrases, weak verbs, or formatting clutter flagged.';
          lintFindingsList.appendChild(cleanBox);
          return;
        }}
        lintSummaryBadge.textContent = issues.length + (issues.length === 1 ? ' lint warning' : ' lint warnings');
        lintSummaryBadge.className = 'badge warn';
        issues.forEach(function (item) {{
          const card = document.createElement('div');
          card.className = 'lint-card';
          const head = document.createElement('div');
          head.className = 'mono';
          head.style.fontWeight = '600';
          head.textContent = 'L' + item.line_number + ' · ' + item.pattern;
          const quote = document.createElement('div');
          quote.style.color = 'var(--ink-secondary)';
          quote.style.margin = '4px 0';
          quote.textContent = '"' + item.quote + '"';
          const fix = document.createElement('div');
          fix.textContent = item.fix;
          card.appendChild(head);
          card.appendChild(quote);
          card.appendChild(fix);
          lintFindingsList.appendChild(card);
        }});
      }}

      if (runLintBtn && lintInput) {{
        runLintBtn.addEventListener('click', async function () {{
          try {{
            const res = await postJson('/api/lint', {{ text: lintInput.value || '', context: 'auto' }});
            renderLintFindings(res.issues || [], res.scan_ms || 0);
          }} catch (_e) {{}}
        }});
      }}

      /* Shortcuts Modal */
      const shortcutsModal = document.getElementById('shortcutsModal');
      const shortcutsBtn = document.getElementById('shortcutsBtn');
      const closeShortcutsBtn = document.getElementById('closeShortcutsBtn');
      if (shortcutsBtn && shortcutsModal) {{
        shortcutsBtn.addEventListener('click', function () {{ shortcutsModal.hidden = false; }});
      }}
      if (closeShortcutsBtn && shortcutsModal) {{
        closeShortcutsBtn.addEventListener('click', function () {{ shortcutsModal.hidden = true; }});
      }}

      document.addEventListener('keydown', function (ev) {{
        if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's') {{
          ev.preventDefault();
          saveCurrentDraft();
          return;
        }}
        if (ev.key === 'Escape' && shortcutsModal && !shortcutsModal.hidden) {{
          shortcutsModal.hidden = true;
          return;
        }}
        const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toUpperCase() : '';
        if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (ev.target && ev.target.isContentEditable)) {{
          return;
        }}
        if (ev.key === '1') setView('overview', true);
        else if (ev.key === '2') setView('triage', true);
        else if (ev.key === '3') setView('pipeline', true);
        else if (ev.key === '4') setView('lint', true);
        else if (ev.key === 'j') selectCompany(selectedIndex + 1);
        else if (ev.key === 'k') selectCompany(selectedIndex - 1);
        else if (ev.key === 't' && themeButtons.length) {{
          const curIdx = themeButtons.findIndex(function (b) {{ return b.getAttribute('aria-pressed') === 'true'; }});
          const nextBtn = themeButtons[(curIdx + 1) % themeButtons.length];
          if (nextBtn) nextBtn.click();
        }}
        else if (ev.key === 's') saveCurrentDraft();
        else if (ev.key === 'o' && openComposeBtn) window.open(openComposeBtn.href, '_blank', 'noopener,noreferrer');
        else if (ev.key === '?' && shortcutsModal) {{
          ev.preventDefault();
          shortcutsModal.hidden = !shortcutsModal.hidden;
        }}
      }});

      renderLintFindings([], 0);
      setView(activeView, false);
      if (records.length) selectCompany(0);
      renderPipelineTable();
    }})();
  </script>
</body>
</html>
"""


def export_showcase_site(
    output_dir: Optional[Path] = None,
    *,
    companies: Optional[list[dict[str, Any]]] = None,
) -> Path:
    """Export the standalone Warm-Stone Light landing page (`docs/site/index.html` + SIL OFL `.woff2` fonts)."""
    dest_dir = Path(output_dir) if output_dir is not None else (ROOT / "docs" / "site")
    fonts_dest = dest_dir / "fonts"
    fonts_dest.mkdir(parents=True, exist_ok=True)

    for fname in ALLOWED_FONT_FILES:
        src_file = STATIC_FONTS_DIR / fname
        if not src_file.is_file():
            raise FileNotFoundError(f"Missing bundled offline font asset: {src_file}")
        shutil.copy2(src_file, fonts_dest / fname)

    html_doc = _render_studio_html(
        csrf_token="static-preview",
        csp_nonce="",
        bound_port=7842,
        companies=list(companies) if companies is not None else [],
        drafts_today=len(DEMO_SIGNAL_ENTRIES),
        max_daily=10,
        voice_label="natural",
        edu_warning="",
        initial_view="overview",
        static_export=True,
    )
    index_path = dest_dir / "index.html"
    index_path.write_text(html_doc, encoding="utf-8")
    return index_path


class StudioHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        *,
        settings: Settings,
        db: Database,
    ) -> None:
        if server_address[0] != "127.0.0.1":
            raise ValueError(f"Studio binds exclusively to 127.0.0.1 (got {server_address[0]!r})")
        super().__init__(server_address, handler_cls)
        self.settings = settings
        self.db = db
        self.csrf_token = secrets.token_urlsafe(32)
        self.bound_port = int(self.server_address[1])


class _StudioHandler(BaseHTTPRequestHandler):
    server: StudioHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # pragma: no cover - quiet local HTTP logs
        log.debug("studio: " + format, *args)

    def _allowed_hosts(self) -> set[str]:
        p = self.server.bound_port
        return {f"127.0.0.1:{p}", f"localhost:{p}", "127.0.0.1", "localhost"}

    def _allowed_origins(self) -> set[str]:
        p = self.server.bound_port
        return {f"http://127.0.0.1:{p}", f"http://localhost:{p}"}

    def _check_host_header(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if not host or host not in self._allowed_hosts():
            self._send_json(403, {"error": "Forbidden Host header (DNS rebinding guard)"})
            return False
        return True

    def _check_csrf_and_origin(self, body_dict: dict[str, Any]) -> bool:
        origin = (self.headers.get("Origin") or "").strip().lower().rstrip("/")
        if not origin or origin not in self._allowed_origins():
            self._send_json(403, {"error": "Forbidden or missing Origin header"})
            return False
        provided = (self.headers.get("X-CSRF-Token") or str(body_dict.get("csrf_token") or "")).strip()
        if not provided or not hmac.compare_digest(provided, self.server.csrf_token):
            self._send_json(403, {"error": "Invalid or missing CSRF token"})
            return False
        return True

    def _send_security_headers(self, nonce: str = "", *, cache_control: str = "no-store") -> None:
        script_policy = f"'self' 'nonce-{nonce}'" if nonce else "'none'"
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'self'; font-src 'self'; style-src 'self' 'unsafe-inline'; script-src {script_policy}; "
            "frame-src 'self'; img-src 'self' data:; object-src 'self'; base-uri 'self'",
        )
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", cache_control)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if not self._check_host_header():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        route_views = {
            "/": "overview",
            "/overview": "overview",
            "/triage": "triage",
            "/pipeline": "pipeline",
            "/lint": "lint",
        }
        if path in route_views:
            requested_view = (qs.get("view") or [route_views[path]])[0].strip().lower()
            if requested_view not in ALLOWED_VIEWS:
                requested_view = route_views[path]
            prof = _load_optional_profile()
            companies = _collect_studio_companies(self.server.db, self.server.settings, prof)
            since_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
            drafts_today = self.server.db.drafts_created_since(since_24h)
            nonce = secrets.token_urlsafe(16)
            voice_lbl = "lowercase" if (prof and prof.effective_lowercase) else "natural"
            edu_warn = academic_email_advisory(prof.email) if (prof and prof.email) else ""
            doc = _render_studio_html(
                csrf_token=self.server.csrf_token,
                csp_nonce=nonce,
                bound_port=self.server.bound_port,
                companies=companies,
                drafts_today=drafts_today,
                max_daily=self.server.settings.max_drafts_per_day,
                voice_label=voice_lbl,
                edu_warning=edu_warn,
                initial_view=requested_view,
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(doc)))
            self._send_security_headers(nonce=nonce)
            self.end_headers()
            self.wfile.write(doc)
            return

        if path.startswith("/static/fonts/"):
            fname = unquote(path[len("/static/fonts/") :]).strip()
            mime = ALLOWED_FONT_FILES.get(fname)
            if not mime or "/" in fname or "\\" in fname or ".." in fname:
                self._send_json(404, {"error": "Font asset not found"})
                return
            fpath = (STATIC_FONTS_DIR / fname).resolve()
            if not fpath.is_relative_to(STATIC_FONTS_DIR.resolve()) or not fpath.is_file():
                self._send_json(404, {"error": "Font file missing on disk"})
                return
            raw_font = fpath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(raw_font)))
            self._send_security_headers(cache_control="public, max-age=86400, immutable")
            self.end_headers()
            self.wfile.write(raw_font)
            return

        if path == "/api/companies":
            prof = _load_optional_profile()
            companies = _collect_studio_companies(self.server.db, self.server.settings, prof)
            self._send_json(200, {"companies": companies})
            return

        if path.startswith("/api/pdf/"):
            dom = unquote(path[len("/api/pdf/") :]).strip().lower()
            if not _SAFE_DOMAIN_RE.fullmatch(dom) or ".." in dom:
                self._send_json(400, {"error": "Invalid company domain"})
                return
            theme = (qs.get("theme") or ["stripe_rfc"])[0]
            try:
                prof = _load_optional_profile()
                pdf_bytes, _, _ = _ensure_company_pdf(dom, theme, self.server.db, self.server.settings, prof)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(500, {"error": f"PDF render failed: {exc}"})
                return

            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            disp = "attachment" if (qs.get("download") == ["1"]) else "inline"
            self.send_header("Content-Disposition", f'{disp}; filename="{dom}-teardown.pdf"')
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(pdf_bytes)
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if not self._check_host_header():
            return
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return
        if length < 0 or length > MAX_POST_BYTES:
            self._send_json(413, {"error": "Request payload too large"})
            return

        raw_body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw_body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
        except Exception:
            self._send_json(400, {"error": "Invalid JSON payload"})
            return

        if not self._check_csrf_and_origin(data):
            return

        if parsed.path == "/api/draft/update":
            dom = str(data.get("domain") or "").strip().lower()
            if not _SAFE_DOMAIN_RE.fullmatch(dom):
                self._send_json(400, {"error": "Invalid domain"})
                return
            subj = str(data.get("subject") or "").strip()
            body = str(data.get("body") or "")
            note = str(data.get("note") or "").strip()
            theme = str(data.get("theme") or "stripe_rfc").strip()
            to_email = str(data.get("to_email") or "").strip()
            if to_email and not _EMAIL_ADDR_RE.fullmatch(to_email):
                self._send_json(400, {"error": "Invalid recipient email address"})
                return
            try:
                select_theme("check", dom, theme)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return

            saved_mode = "internship"
            with self.server.db._conn() as conn:
                row = conn.execute("SELECT playbook_mode FROM companies WHERE domain = ?", (dom,)).fetchone()
                if row and row["playbook_mode"]:
                    saved_mode = str(row["playbook_mode"])

            pr_url_for_lint = ""
            if saved_mode == "oss-first-pr":
                m_pr = re.search(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9]\d*", body)
                pr_url_for_lint = m_pr.group(0) if m_pr else "https://github.com/org/repo/pull/1"

            prof = _load_optional_profile()
            lint = validate_playbook_draft(
                subj,
                body,
                mode=saved_mode,
                pr_url=pr_url_for_lint,
                enforce_lowercase=prof.effective_lowercase if prof else False,
                max_words=145 if saved_mode == "oss-first-pr" else None,
            )
            if self.server.db.status_of(dom) is None:
                self.server.db.queue(dom, f"https://{dom}", "studio")
            if to_email:
                with self.server.db._conn() as conn:
                    conn.execute("UPDATE companies SET founder_email = ? WHERE domain = ?", (to_email.lower(), dom))
            self.server.db.save_artifact_metadata(
                dom,
                pdf_theme=theme,
                draft_subject=subj,
                draft_body=body,
                human_note=note,
            )
            self._send_json(
                200,
                {
                    "status": "saved",
                    "lint": lint,
                    "compose_url": build_gmail_compose_url(to_email, subj, body),
                },
            )
            return

        if parsed.path == "/api/render-pdf":
            dom = str(data.get("domain") or "").strip().lower()
            theme = str(data.get("theme") or "stripe_rfc").strip()
            if not _SAFE_DOMAIN_RE.fullmatch(dom):
                self._send_json(400, {"error": "Invalid domain"})
                return
            if "note" in data:
                self.server.db.save_artifact_metadata(dom, human_note=str(data.get("note") or "").strip())
            try:
                prof = _load_optional_profile()
                _, used_theme, compile_ms = _ensure_company_pdf(
                    dom, theme, self.server.db, self.server.settings, prof
                )
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "domain": dom, "theme": used_theme, "compile_ms": compile_ms})
            return

        if parsed.path == "/api/stage/update":
            dom = str(data.get("domain") or "").strip().lower()
            stage = str(data.get("stage") or "").strip().lower()
            if not _SAFE_DOMAIN_RE.fullmatch(dom):
                self._send_json(400, {"error": "Invalid domain"})
                return
            if stage not in ALLOWED_PIPELINE_STAGES:
                self._send_json(400, {"error": f"Invalid stage {stage!r}"})
                return
            if stage == "drafted":
                now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
                with self.server.db._conn() as conn:
                    cur = conn.execute(
                        "UPDATE companies SET stage = NULL, stage_source = 'manual', stage_at = ? "
                        "WHERE domain = ? AND status = 'drafted'",
                        (now_iso, dom),
                    )
                updated = cur.rowcount == 1
            else:
                updated = self.server.db.set_stage(dom, stage, "manual")
            if not updated:
                self._send_json(404, {"error": f"No drafted company found for {dom}"})
                return
            self._send_json(200, {"status": "ok", "domain": dom, "stage": stage})
            return

        if parsed.path == "/api/lint":
            raw_val = data.get("text", "")
            if raw_val is None:
                raw_text = ""
            elif isinstance(raw_val, str):
                raw_text = raw_val
            else:
                self._send_json(400, {"error": "Field 'text' must be a string"})
                return
            if len(raw_text) > 100_000:
                self._send_json(413, {"error": "Text exceeds 100 KB inspector limit"})
                return
            ctx = str(data.get("context") or "auto").strip().lower()
            if ctx not in ("auto", "short", "document"):
                self._send_json(400, {"error": "Invalid context; choose auto, short, or document"})
                return
            t0 = time.perf_counter()
            issues = detect_prose_issues(raw_text, context=ctx)  # type: ignore[arg-type]
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            words = len(raw_text.split()) if raw_text.strip() else 0
            serialized = [f.to_dict() for f in issues]
            self._send_json(
                200,
                {
                    "status": "ok",
                    "clean": len(issues) == 0,
                    "issue_count": len(issues),
                    "finding_count": len(issues),
                    "word_count": words,
                    "scan_ms": elapsed_ms,
                    "issues": serialized,
                    "findings": serialized,
                },
            )
            return

        self._send_json(404, {"error": "Not found"})


def create_studio_server(
    host: str = "127.0.0.1",
    port: int = 7842,
    *,
    settings: Optional[Settings] = None,
    db: Optional[Database] = None,
) -> StudioHTTPServer:
    """Create a loopback-bound `StudioHTTPServer` (`port=0` selects an ephemeral free port for tests)."""
    if host != "127.0.0.1":
        raise ValueError(f"Security violation: Studio binds exclusively to 127.0.0.1, never {host!r}.")
    cfg = settings or get_settings()
    database = db or Database(cfg.db_path)
    return StudioHTTPServer(("127.0.0.1", port), _StudioHandler, settings=cfg, db=database)
