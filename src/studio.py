"""Zero-build localhost Studio & static showcase (`127.0.0.1:7842` ONLY, tilo.so Design DNA, DNS-rebinding & CSRF hardened)."""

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
from src.research import CompanyResearch, SLOP_PATTERNS
from src.slop_guard import CLIENT_SLOP_RULES, detect_slop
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
ALLOWED_VIEWS = ("overview", "triage", "pipeline", "slop")
ALLOWED_PIPELINE_STAGES = ("drafted", *STAGES)

THEME_LABELS: dict[str, str] = {
    "stripe_rfc": "Stripe RFC",
    "linear_minimal": "Linear",
    "academic_systems": "Academic",
    "arch_matrix": "Matrix",
    "bauhaus_riso": "Bauhaus Riso",
}

DEMO_SIGNAL_ENTRIES: tuple[dict[str, Any], ...] = (
    {
        "domain": "useshiplog.com",
        "company_name": "ShipLog",
        "founder_name": "Kiran Rao",
        "to_email": "kiran@useshiplog.com",
        "status": "drafted",
        "stage": "drafted",
        "mode": "internship",
        "theme": "bauhaus_riso",
        "note": "Reproduced webhook duplicate callback when upstream returns HTTP 502 on retry.",
        "subject": "ShipLog webhook retry idempotency (issue 142)",
        "body": (
            "Hi Kiran,\n\n"
            "Tested ShipLog's Python changelog webhook locally today and hit issue 142 when an endpoint "
            "times out with a 502 before acknowledging receipt. Ran into the same duplicate delivery race "
            "building my Go event relay and fixed it with a deterministic idempotency lease key.\n\n"
            "Wrote up a 1-page Typst engineering note on how that maps to your worker loop for a backend "
            "intern sprint. Happy to send the pdf over or hop on a 15-min call next week?\n\n"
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
        "theme": "stripe_rfc",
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
            "Sketched a 1-page architecture note on the thread-isolated channel patch. Happy to send the pdf "
            "or hop on a 15-min call next week?\n\n"
            "Alex"
        ),
        "gh_signals": 3,
        "has_hn": True,
        "word_count": 76,
        "updated_at": "2026-11-26",
        "top_signal": "hatchet-py#211 · gRPC keepalive starvation under CPU-bound tasks",
        "send_window": "Tue 9:00 AM EST",
        "compose_url": "https://mail.google.com/mail/?view=cm&fs=1",
    },
)


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON escaping `<`, `>`, and `&` so `</script>` inside untrusted data can NEVER break out."""
    raw = json.dumps(obj, ensure_ascii=False)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _load_optional_profile() -> Optional[Profile]:
    if PROFILE_PATH.is_file():
        try:
            return load_profile(PROFILE_PATH)
        except ProfileError:
            return None
    return None


def _resolve_repo_meta() -> tuple[str, str]:
    """Read canonical Repository URL and `owner/repo` slug from `pyproject.toml` without hardcoding handles."""
    default_url = "https://github.com/org/proofreach"
    try:
        raw = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        cand = str(raw.get("project", {}).get("urls", {}).get("Repository") or "").strip().rstrip("/")
        if cand.startswith(("https://github.com/", "http://github.com/")):
            slug = cand.split("github.com/", 1)[1].strip("/")
            if slug.count("/") == 1:
                return cand, slug
    except Exception:
        pass
    return default_url, "org/proofreach"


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
                f"Would you be open to a quick 15-min call next week to discuss an intern or starter sprint?\n\n"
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
    view_key = initial_view if initial_view in ALLOWED_VIEWS else "overview"
    font_base = "./fonts" if static_export else "/static/fonts"
    script_nonce_attr = "" if static_export else f' nonce="{html.escape(csp_nonce, quote=True)}"'
    page_title = (
        "proofreach · proof-of-work startup outreach engine"
        if static_export
        else f"proofreach studio · 127.0.0.1:{bound_port}"
    )

    state_json = _safe_json_for_script(
        {
            "companies": companies,
            "demoSignals": list(DEMO_SIGNAL_ENTRIES),
            "slopPatterns": list(SLOP_PATTERNS),
            "slopRules": CLIENT_SLOP_RULES,
            "themes": list(THEMES),
            "stages": list(ALLOWED_PIPELINE_STAGES),
            "initialView": view_key,
            "staticExport": static_export,
            "draftsToday": drafts_today,
            "maxDaily": max_daily,
        }
    )
    esc_csrf = html.escape(csrf_token, quote=True)
    esc_voice = html.escape(voice_label, quote=True)
    esc_edu = html.escape(edu_warning, quote=True)
    edu_banner = (
        f'<div class="edu-banner" role="status">'
        f'<svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-slop"></use></svg>'
        f"<span>{esc_edu}</span></div>"
        if edu_warning
        else ""
    )
    theme_buttons_html = "\n".join(
        f'            <button type="button" class="theme-tab" data-theme-id="{tid}">{html.escape(THEME_LABELS.get(tid, tid))}</button>'
        for tid in THEMES
    )
    host_badge = "static preview · docs/site" if static_export else f"127.0.0.1:{bound_port}"
    repo_url, repo_slug = _resolve_repo_meta()
    esc_repo_url = html.escape(repo_url, quote=True)
    esc_repo_slug = html.escape(repo_slug, quote=True)

    def _nav_attrs(v: str) -> str:
        cur = ' aria-current="page"' if v == view_key else ""
        href = f"#{v}" if static_export else ("/" if v == "overview" else f"/{'slop-check' if v == 'slop' else v}")
        return f'href="{href}" data-nav-view="{v}"{cur}'

    def _view_hidden(v: str) -> str:
        return "" if v == view_key else " hidden"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="color-scheme" content="light dark" />
  <meta name="theme-color" content="#f0e9d8" media="(prefers-color-scheme: light)" />
  <meta name="theme-color" content="#12110f" media="(prefers-color-scheme: dark)" />
  <meta name="csrf-token" content="{esc_csrf}" />
  <title>{html.escape(page_title)}</title>
  <style>
    @font-face {{
      font-family: "Atkinson Hyperlegible Next";
      src: url("{font_base}/AtkinsonHyperlegibleNext.woff2") format("woff2");
      font-weight: 200 800;
      font-style: normal;
      font-display: swap;
    }}
    @font-face {{
      font-family: "Atkinson Hyperlegible Mono";
      src: url("{font_base}/AtkinsonHyperlegibleMono.woff2") format("woff2");
      font-weight: 200 800;
      font-style: normal;
      font-display: swap;
    }}

    :root, [data-theme="light"] {{
      color-scheme: light dark;
      --paper: #f0e9d8;
      --surface-1: #ebe3cf;
      --surface-2: #e3dac3;
      --inset: #f7f2e6;
      --ink: #141412;
      --muted: #5d584e;
      --red: #d0291c;
      --blue: #1f45a6;
      --yellow: #f2b51c;
      --sage: #2d6a4f;
      --on-red: #f8f2e4;
      --on-blue: #f8f2e4;
      --on-yellow: #141412;
      --on-sage: #f8f2e4;
      --logo: #1f45a6;
      --machine: #8d877a;
      --night: #12110f;
      --riso-ghost: #1f45a642;
      --hairline: color-mix(in srgb, var(--ink) 22%, transparent);
      --hairline-soft: color-mix(in srgb, var(--ink) 14%, transparent);
      --text: "Atkinson Hyperlegible Next", "Atkinson Hyperlegible", system-ui, sans-serif;
      --mono: "Atkinson Hyperlegible Mono", ui-monospace, monospace;
      --u: clamp(1rem, 1.05vw, 1.2rem);
      --rule: 3px;
      --pad: clamp(1rem, 2vw, 1.75rem);
      --ease: cubic-bezier(.22, .7, .2, 1);
      --riso-grain: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='g'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .08 0 0 0 0 .08 0 0 0 0 .07 0 0 0 1.6 -.82'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23g)'/%3E%3C/svg%3E");
    }}

    @media (prefers-color-scheme: dark) {{
      :root:where(:not([data-theme="light"])) {{
        --paper: #12110f;
        --surface-1: #181714;
        --surface-2: #211f1b;
        --inset: #0d0c0a;
        --ink: #efe8d6;
        --muted: #a59f91;
        --red: #f0533f;
        --blue: #6684ff;
        --yellow: #f5c442;
        --sage: #52b788;
        --on-red: #12110f;
        --on-blue: #12110f;
        --on-yellow: #12110f;
        --on-sage: #12110f;
        --logo: #6684ff;
        --machine: #6b665c;
        --night: #12110f;
        --riso-ghost: #f0533f4d;
      }}
    }}

    [data-theme="dark"] {{
      --paper: #12110f;
      --surface-1: #181714;
      --surface-2: #211f1b;
      --inset: #0d0c0a;
      --ink: #efe8d6;
      --muted: #a59f91;
      --red: #f0533f;
      --blue: #6684ff;
      --yellow: #f5c442;
      --sage: #52b788;
      --on-red: #12110f;
      --on-blue: #12110f;
      --on-yellow: #12110f;
      --on-sage: #12110f;
      --logo: #6684ff;
      --machine: #6b665c;
      --night: #12110f;
      --riso-ghost: #f0533f4d;
    }}

    *, *::before, *::after {{ box-sizing: border-box; }}
    [hidden] {{ display: none !important; }}

    html, body {{
      margin: 0;
      padding: 0;
      min-height: 100%;
      background: var(--paper);
      color: var(--ink);
      font: 400 1rem/1.5 var(--text);
      -webkit-font-smoothing: antialiased;
      text-rendering: optimizeLegibility;
      overflow-x: hidden;
    }}

    body::after {{
      content: "";
      position: fixed;
      inset: 0;
      z-index: 90;
      pointer-events: none;
      background-image: var(--riso-grain);
      opacity: .34;
    }}
    @media (prefers-color-scheme: dark) {{
      :root:where(:not([data-theme="light"])) body::after {{
        opacity: .22;
        filter: invert();
      }}
    }}
    [data-theme="dark"] body::after {{
      opacity: .22;
      filter: invert();
    }}

    ::selection {{
      background: var(--yellow);
      color: var(--on-yellow);
    }}

    a {{
      color: inherit;
      text-underline-offset: .2em;
      text-decoration-thickness: 1px;
    }}
    a:hover {{ text-decoration-thickness: 2px; }}
    :focus-visible {{
      outline: 2px solid var(--ink);
      outline-offset: 3px;
    }}

    .tabular, .mono, kbd, .badge, .kpi-num {{
      font-family: var(--mono);
      font-variant-numeric: tabular-nums lining-nums;
    }}

    .ico {{
      width: 1.15rem;
      height: 1.15rem;
      flex: none;
      fill: none;
      stroke: currentColor;
      stroke-width: 1.6;
      stroke-linecap: round;
      stroke-linejoin: round;
      vertical-align: -0.2em;
    }}

    /* ── Outer Architectural Frame & Top Poster Chrome Bar (.bar) ────────── */
    .app-frame {{
      margin: clamp(.45rem, 1.2vw, 1.1rem);
      border: var(--rule) solid var(--ink);
      background: var(--ink);
      display: flex;
      flex-direction: column;
      gap: var(--rule);
    }}

    .bar {{
      background: var(--paper);
      padding: calc(.52 * var(--pad)) var(--pad);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: .85rem 1.25rem;
      flex-wrap: wrap;
    }}

    .brand-cluster {{
      display: flex;
      align-items: center;
      gap: .75rem;
      min-width: 0;
      flex-wrap: wrap;
    }}

    .brand-home {{
      display: inline-flex;
      align-items: center;
      gap: .6rem;
      text-decoration: none;
      font-weight: 800;
      font-size: 1.08rem;
      letter-spacing: -0.03em;
    }}

    .brand-mark {{
      width: 2rem;
      height: 2rem;
      display: block;
      flex: none;
    }}
    .brand-mark .plane-main {{
      fill: var(--logo);
      transition: transform 150ms var(--ease);
    }}
    .brand-mark .plane-signal {{
      fill: var(--red);
      transition: transform 150ms var(--ease);
    }}
    .brand-mark .plane-wedge {{
      fill: var(--yellow);
      transition: transform 150ms var(--ease);
    }}
    .brand-home:hover .plane-signal {{ transform: translate(2px, -2px); }}
    .brand-home:hover .plane-wedge {{ transform: translate(-2px, 2px); }}

    .guardrail-tag {{
      font: 400 11.5px/1.3 var(--mono);
      padding: 3px 8px;
      border: 1px solid var(--hairline);
      background: var(--surface-1);
      color: var(--muted);
      white-space: nowrap;
    }}

    .bar-nav {{
      display: flex;
      align-items: center;
      justify-content: flex-end;
      flex-wrap: wrap;
      gap: .35rem .75rem;
      font: 400 12.5px/1.45 var(--mono);
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }}

    .nav-btn {{
      appearance: none;
      border: 0;
      background: transparent;
      color: var(--ink);
      font: inherit;
      letter-spacing: inherit;
      text-transform: inherit;
      text-decoration: none;
      padding: 4px 4px;
      cursor: pointer;
      min-height: 32px;
      display: inline-flex;
      align-items: center;
      gap: .3em;
      transition: background-color 120ms var(--ease), color 120ms var(--ease);
    }}
    .nav-btn::before {{ content: "["; color: var(--muted); margin-right: .22em; }}
    .nav-btn::after {{ content: "]"; color: var(--muted); margin-left: .22em; }}
    .nav-btn:hover {{
      background: var(--yellow);
      color: var(--on-yellow);
    }}
    .nav-btn:hover::before, .nav-btn:hover::after {{ color: inherit; }}
    .nav-btn[aria-current="page"] {{
      background: var(--ink);
      color: var(--paper);
      font-weight: 700;
    }}
    .nav-btn[aria-current="page"]::before, .nav-btn[aria-current="page"]::after {{ color: inherit; }}

    @keyframes cta-poster-blink {{
      0%, 49.9% {{ background: var(--red); color: var(--on-red); }}
      50%, 100% {{ background: var(--yellow); color: var(--on-yellow); }}
    }}

    .nav-cta {{
      background: var(--red);
      color: var(--on-red);
      font-weight: 700;
      padding: 4px 8px;
      text-decoration: none;
      min-height: 32px;
      display: inline-flex;
      align-items: center;
      transition: background-color 120ms var(--ease), color 120ms var(--ease);
    }}
    .nav-cta::before {{ content: "["; opacity: .78; margin-right: .28em; }}
    .nav-cta::after {{ content: "]"; opacity: .78; margin-left: .28em; }}
    html[data-active-view="overview"] .nav-cta {{
      animation: 2s step-end infinite cta-poster-blink;
    }}
    .nav-cta:hover {{
      background: var(--blue);
      color: var(--on-blue);
      animation: none !important;
    }}
    .nav-cta:hover::before, .nav-cta:hover::after {{ color: inherit; opacity: 1; }}

    .edu-banner {{
      background: var(--yellow);
      color: var(--on-yellow);
      padding: 8px var(--pad);
      font: 700 12.5px/1.4 var(--mono);
      display: flex;
      align-items: center;
      gap: 8px;
    }}

    /* ── Route 1: [ OVERVIEW ] Full 12-Col tilo.so Poster Grid ───────────── */
    .poster-grid {{
      display: grid;
      grid-template-columns: repeat(12, minmax(0, 1fr));
      gap: var(--rule);
      background: var(--ink);
      font-size: var(--u);
    }}

    .cell {{
      min-width: 0;
      padding: var(--pad);
      background: var(--paper);
      grid-column: 1 / -1;
      position: relative;
    }}

    .mark-cell {{
      display: grid;
      grid-template-columns: minmax(0, 1.25fr) minmax(180px, .9fr);
      align-items: center;
      gap: clamp(1rem, 2.4vw, 2.2rem);
      padding-block: calc(1.35 * var(--pad));
    }}

    .hero-kicker {{
      font: 400 calc(.76 * var(--u))/1.4 var(--mono);
      text-transform: uppercase;
      letter-spacing: .06em;
      color: var(--muted);
      margin: 0 0 .65rem;
      display: flex;
      flex-wrap: wrap;
      gap: .4rem 1rem;
    }}

    .hero-display {{
      font: 800 calc(4.6 * var(--u))/.96 var(--text);
      letter-spacing: -0.045em;
      text-wrap: balance;
      text-shadow: 2px 1.5px 0 var(--riso-ghost);
      margin: 0 0 .75rem;
    }}

    .hero-summary {{
      font: 400 calc(1.02 * var(--u))/1.48 var(--text);
      color: var(--muted);
      max-width: 48ch;
      text-wrap: pretty;
      margin: 0 0 1.1rem;
    }}

    .hero-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: .65rem;
    }}

    .btn-brutal {{
      appearance: none;
      border: 2px solid var(--ink);
      background: var(--red);
      color: var(--on-red);
      font: 700 13px/1.2 var(--mono);
      letter-spacing: 0.04em;
      text-transform: uppercase;
      text-decoration: none;
      padding: 10px 14px;
      min-height: 38px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      box-shadow: 6px 6px 0 var(--ink);
      transition: transform 120ms var(--ease), box-shadow 120ms var(--ease), background-color 120ms var(--ease), color 120ms var(--ease);
    }}
    .btn-brutal:hover {{
      background: var(--blue);
      color: var(--on-blue);
    }}
    .btn-brutal:active {{
      transform: translate(3px, 3px);
      box-shadow: 3px 3px 0 var(--ink);
    }}

    .btn-outline {{
      appearance: none;
      border: 2px solid var(--ink);
      background: var(--surface-1);
      color: var(--ink);
      font: 700 12.5px/1.2 var(--mono);
      letter-spacing: 0.04em;
      text-transform: uppercase;
      text-decoration: none;
      padding: 8px 12px;
      min-height: 36px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: background-color 120ms var(--ease), color 120ms var(--ease);
    }}
    .btn-outline:hover {{
      background: var(--yellow);
      color: var(--on-yellow);
    }}

    .signal-ring-wrap {{
      position: relative;
      width: min(100%, 290px);
      aspect-ratio: 1;
      justify-self: center;
      cursor: crosshair;
    }}
    .signal-ring-wrap canvas {{
      width: 100%;
      height: 100%;
      display: block;
      image-rendering: pixelated;
    }}
    .ring-peek {{
      margin-top: .55rem;
      padding: .55rem .7rem;
      background: var(--inset);
      border: 2px solid var(--ink);
      box-shadow: 6px 6px 0 var(--ink);
      font: 400 12px/1.4 var(--mono);
    }}
    .ring-peek-top {{
      display: flex;
      justify-content: space-between;
      gap: .5rem;
      font-weight: 700;
      color: var(--ink);
    }}
    .ring-peek-sig {{
      color: var(--muted);
      margin-top: .2rem;
      overflow-wrap: anywhere;
    }}

    .art-cell {{
      min-height: 18rem;
      padding: 0;
      overflow: hidden;
      background: var(--surface-1);
    }}
    .art-cell canvas {{
      width: 100%;
      height: 100%;
      display: block;
      image-rendering: pixelated;
      position: absolute;
      inset: 0;
    }}

    .sub-cell {{
      background: var(--red);
      color: var(--on-red);
      display: flex;
      align-items: center;
    }}
    .sub-copy {{
      font: 700 calc(1.25 * var(--u))/1.22 var(--text);
      letter-spacing: -0.015em;
      text-wrap: balance;
      margin: 0;
    }}

    .notes-cell {{
      display: flex;
      align-items: center;
    }}
    .notes-layout {{
      width: 100%;
      display: grid;
      gap: .75rem;
    }}
    .dither-legend {{
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: .65rem 1.4rem;
      font: 400 calc(.8 * var(--u))/1.4 var(--mono);
      color: var(--muted);
    }}
    .dither-key {{
      width: 4.5rem;
      height: .8rem;
      image-rendering: pixelated;
      border: 1px solid var(--ink);
      display: inline-block;
    }}
    .notes-kpis {{
      display: flex;
      flex-wrap: wrap;
      gap: .5rem 1.25rem;
      font: 700 calc(.9 * var(--u))/1.4 var(--mono);
      font-variant-numeric: tabular-nums;
    }}

    .step {{
      --node: calc(2.5 * var(--u));
      --thread: 4px;
      grid-column: 1 / -1;
      display: grid;
      gap: var(--rule);
      background: var(--ink);
      position: relative;
    }}
    .step::before {{
      content: "";
      z-index: 2;
      position: absolute;
      left: calc(var(--pad) + var(--node) / 2 - var(--thread) / 2);
      top: calc(-1 * var(--rule));
      bottom: calc(-1 * var(--rule));
      width: var(--thread);
      background: var(--red);
      pointer-events: none;
    }}
    .step.end::before {{
      height: calc(var(--rule) + var(--pad) + var(--node) / 2);
      bottom: auto;
    }}
    .spine {{
      display: flex;
      align-items: center;
      align-content: flex-start;
      gap: .9rem;
      flex-wrap: wrap;
    }}
    .node {{
      z-index: 3;
      width: var(--node);
      height: var(--node);
      border-radius: 50%;
      background: var(--red);
      color: var(--on-red);
      font: 700 calc(.8 * var(--u))/1 var(--mono);
      display: grid;
      place-items: center;
      flex: none;
    }}
    .step.end .node {{
      width: calc(var(--node) * .58);
      height: calc(var(--node) * .58);
      margin: calc(var(--node) * .21);
      border-radius: 0;
    }}
    .spine-label {{
      font: 700 calc(1.2 * var(--u))/1.2 var(--text);
      letter-spacing: -0.015em;
      margin: 0;
    }}

    .lead-cell {{
      background: var(--yellow);
      color: var(--on-yellow);
    }}
    .lead-cell .lead {{
      font: 700 calc(2.2 * var(--u))/1.1 var(--text);
      letter-spacing: -0.025em;
      max-width: 22ch;
      text-wrap: balance;
      text-shadow: 2px 1.5px #d0291c38;
      margin: 0;
    }}

    .principles-intro {{
      font-size: calc(1.05 * var(--u));
      max-width: 58ch;
      text-wrap: pretty;
      margin: 0 0 1rem;
      color: var(--muted);
    }}
    .beliefs {{
      border-top: var(--rule) solid var(--ink);
      margin: 0;
      padding: 0;
      list-style: none;
    }}
    .beliefs li {{
      border-bottom: 1px solid var(--hairline);
      font-size: calc(1.12 * var(--u));
      line-height: 1.38;
      padding: .78em 0;
      display: flex;
      align-items: center;
      gap: 1rem;
    }}
    .beliefs li:last-child {{ border-bottom: 0; }}
    .beliefs canvas {{
      width: 31px;
      height: 31px;
      flex: none;
      display: block;
      image-rendering: pixelated;
    }}

    .where-cell {{
      background: var(--blue);
      color: var(--on-blue);
    }}
    .rows {{
      font: 400 calc(.92 * var(--u))/1.5 var(--mono);
      display: grid;
      grid-template-columns: auto minmax(0, 1fr);
      gap: .55em 1.4em;
      margin: 0;
    }}
    .rows dt {{
      text-transform: lowercase;
      letter-spacing: 0.05em;
      opacity: .82;
    }}
    .rows dt::after {{ content: " ··"; }}
    .rows dd {{
      margin: 0;
      overflow-wrap: anywhere;
    }}
    .rows a, .rows button.link-jump {{
      appearance: none;
      border: 0;
      background: none;
      padding: 0;
      color: inherit;
      font: inherit;
      cursor: pointer;
      text-decoration: underline;
      text-underline-offset: .2em;
      text-decoration-thickness: 1px;
    }}
    .rows a:hover, .rows button.link-jump:hover {{
      text-decoration-thickness: 2px;
      background: var(--yellow);
      color: var(--on-yellow);
    }}

    .credits-copy {{
      font: 400 calc(.82 * var(--u))/1.6 var(--mono);
      color: var(--muted);
      max-width: 66ch;
      text-wrap: pretty;
      margin: 0;
    }}

    .foot {{
      background: var(--night);
      color: #9e9889;
      padding: calc(1.15 * var(--pad)) var(--pad) calc(2.4 * var(--pad));
      position: relative;
      overflow: hidden;
    }}
    .ascii-mark {{
      font: 400 clamp(9px, calc(.66 * var(--u)), 12.5px)/1.15 var(--mono);
      white-space: pre;
      margin: 0;
      max-width: 100%;
      overflow: hidden;
      cursor: ew-resize;
      user-select: none;
    }}
    .ascii-mark .d {{ color: #4a463f; }}
    .ascii-mark .r {{ color: #f0533f; }}
    .ascii-mark .b {{ color: #6684ff; }}
    .ascii-mark .y {{ color: #f5c442; }}
    .ascii-mark .p {{ color: #efe8d6; }}
    .foot-bar {{
      margin-top: .9rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: .5rem 1rem;
      font: 400 12px/1.4 var(--mono);
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }}
    .foot-links {{
      display: flex;
      flex-wrap: wrap;
      gap: .35rem .9rem;
    }}
    .foot-links a {{
      color: #efe8d6;
      text-decoration: none;
    }}
    .foot-links a::before {{ content: "["; color: #9e9889; margin-right: .25em; }}
    .foot-links a::after {{ content: "]"; color: #9e9889; margin-left: .25em; }}
    .foot-links a:hover {{
      background: var(--yellow);
      color: var(--on-yellow);
    }}
    .foot-links a:hover::before, .foot-links a:hover::after {{ color: inherit; }}

    /* ── Extrapolated Operational Views ([ TRIAGE ], [ PIPELINE ], [ SLOP CHECK ]) */
    .op-view {{
      background: var(--paper);
      display: flex;
      flex-direction: column;
      min-height: calc(100vh - 118px);
    }}

    .op-subbar {{
      background: var(--surface-1);
      border-bottom: 1px solid var(--hairline);
      padding: 12px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px 16px;
    }}
    .op-title-group {{
      display: flex;
      align-items: baseline;
      flex-wrap: wrap;
      gap: 8px 14px;
    }}
    .op-title {{
      font: 700 22px/1.15 var(--text);
      letter-spacing: -0.025em;
      margin: 0;
    }}
    .op-subtitle {{
      font: 400 12.5px/1.4 var(--mono);
      color: var(--muted);
    }}

    .mobile-pane-tabs {{
      display: none;
      background: var(--surface-1);
      border-bottom: 1px solid var(--hairline);
      padding: 6px 12px;
      gap: 6px;
    }}
    .mobile-pane-btn {{
      flex: 1;
      min-height: 36px;
      border: 1px solid var(--ink);
      background: var(--inset);
      color: var(--ink);
      font: 700 12px/1 var(--mono);
      text-transform: uppercase;
      cursor: pointer;
    }}
    .mobile-pane-btn.active {{
      background: var(--ink);
      color: var(--paper);
    }}

    .studio-main {{
      display: grid;
      grid-template-columns: 264px minmax(360px, 1fr) 430px;
      flex: 1;
      min-height: 620px;
    }}

    .pane {{
      background: var(--surface-1);
      border-right: 1px solid var(--hairline);
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 0;
    }}
    .pane-center {{ background: var(--paper); }}
    .pane:last-child {{ border-right: 0; }}

    .pane-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 10px 16px;
      border-bottom: 1px solid var(--hairline);
      font: 700 11.5px/1.3 var(--mono);
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--muted);
      background: var(--surface-1);
    }}

    .filter-strip {{
      display: flex;
      gap: 4px;
      flex-wrap: wrap;
      padding: 8px 12px;
      border-bottom: 1px solid var(--hairline-soft);
      background: var(--inset);
    }}
    .chip-btn {{
      appearance: none;
      border: 1px solid var(--hairline);
      background: var(--paper);
      color: var(--muted);
      font: 400 11.5px/1.2 var(--mono);
      padding: 4px 8px;
      min-height: 28px;
      cursor: pointer;
      transition: background-color 120ms var(--ease), color 120ms var(--ease);
    }}
    .chip-btn:hover {{
      background: var(--surface-2);
      color: var(--ink);
    }}
    .chip-btn.active {{
      background: var(--ink);
      color: var(--paper);
      border-color: var(--ink);
      font-weight: 700;
    }}

    .queue-list {{
      overflow-y: auto;
      flex: 1;
    }}
    .queue-row {{
      padding: 12px 16px;
      cursor: pointer;
      border-bottom: 1px solid var(--hairline-soft);
      border-left: 3px solid transparent;
      transition: background-color 120ms var(--ease);
    }}
    .queue-row:hover {{ background: var(--surface-2); }}
    .queue-row.active {{
      background: var(--inset);
      border-left-color: var(--red);
    }}
    .queue-title {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 6px;
      font-weight: 700;
      font-size: 14px;
      margin-bottom: 5px;
    }}
    .queue-domain {{
      font: 400 11.5px/1.3 var(--mono);
      color: var(--muted);
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .badge-row {{
      display: flex;
      gap: 5px;
      flex-wrap: wrap;
    }}

    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 7px;
      font: 700 11px/1.35 var(--mono);
      border: 1px solid var(--hairline);
      white-space: nowrap;
    }}
    .badge-blue {{
      background: color-mix(in srgb, var(--blue) 14%, var(--paper));
      color: var(--blue);
      border-color: color-mix(in srgb, var(--blue) 35%, transparent);
    }}
    .badge-yellow {{
      background: var(--yellow);
      color: var(--on-yellow);
      border-color: var(--ink);
    }}
    .badge-red {{
      background: var(--red);
      color: var(--on-red);
      border-color: var(--ink);
    }}
    .badge-sage {{
      background: color-mix(in srgb, var(--sage) 15%, var(--paper));
      color: var(--sage);
      border-color: color-mix(in srgb, var(--sage) 38%, transparent);
    }}
    .badge-neutral {{
      background: var(--surface-2);
      color: var(--ink);
    }}

    .editor-scroll {{
      padding: 16px 20px;
      overflow-y: auto;
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    label.field-lbl {{
      display: block;
      font: 700 12px/1.35 var(--text);
      color: var(--ink);
      margin-bottom: 4px;
    }}
    .field-sub {{
      font: 400 11.5px/1.3 var(--mono);
      color: var(--muted);
      margin-left: 4px;
    }}
    input.pr-input, textarea.pr-textarea, select.pr-select {{
      width: 100%;
      background: var(--inset);
      color: var(--ink);
      border: 1.5px solid var(--ink);
      border-radius: 0;
      padding: 8px 10px;
      font: 400 13.5px/1.45 var(--text);
      transition: border-color 120ms var(--ease), box-shadow 120ms var(--ease);
    }}
    input.pr-input.mono, textarea.pr-textarea {{
      font-family: var(--mono);
      font-size: 13px;
      line-height: 1.55;
    }}
    textarea.pr-textarea {{
      min-height: 210px;
      resize: vertical;
      flex: 1;
    }}
    input.pr-input:focus, textarea.pr-textarea:focus, select.pr-select:focus {{
      outline: none;
      border-color: var(--blue);
      box-shadow: 3px 3px 0 var(--ink);
    }}

    .recipient-grid {{
      display: grid;
      grid-template-columns: 1fr 1.35fr;
      gap: 10px;
    }}

    .meter-card {{
      background: var(--surface-1);
      border: 1px solid var(--hairline);
      padding: 10px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px;
    }}
    .kpi-readout {{
      display: flex;
      align-items: baseline;
      gap: 8px;
    }}
    .kpi-num {{
      font-size: 26px;
      font-weight: 700;
      line-height: 1;
      letter-spacing: -0.02em;
    }}

    .hint-box {{
      padding: 8px 12px;
      border-left: 3px solid var(--red);
      background: var(--surface-1);
      font: 400 12px/1.45 var(--mono);
      color: var(--ink);
    }}
    .hint-box.warn {{ border-left-color: var(--yellow); }}

    .editor-actions {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px;
      padding-top: 4px;
    }}

    .preview-wrap {{
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      flex: 1;
      min-height: 0;
    }}
    .theme-tabs {{
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 4px;
      background: var(--inset);
      padding: 4px;
      border: 1.5px solid var(--ink);
    }}
    .theme-tab {{
      appearance: none;
      background: transparent;
      border: 1px solid transparent;
      color: var(--muted);
      padding: 6px 4px;
      min-height: 32px;
      font: 400 11px/1.15 var(--mono);
      cursor: pointer;
      text-align: center;
      transition: background-color 120ms var(--ease), color 120ms var(--ease);
    }}
    .theme-tab:hover {{
      background: var(--yellow);
      color: var(--on-yellow);
    }}
    .theme-tab.active {{
      background: var(--ink);
      color: var(--paper);
      font-weight: 700;
    }}

    .pdf-sheet {{
      flex: 1;
      min-height: 300px;
      background: #f8f5ec;
      border: 1.5px solid var(--ink);
      border-radius: 4px;
      box-shadow: 0 12px 30px -22px color-mix(in srgb, var(--ink) 45%, transparent);
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }}
    .pdf-frame {{
      flex: 1;
      width: 100%;
      min-height: 300px;
      border: 0;
      background: #ffffff;
    }}

    /* ── Route 3: [ PIPELINE ] Master Startup Table ──────────────────────── */
    .table-toolbar {{
      padding: 12px 18px;
      background: var(--paper);
      border-bottom: 1px solid var(--hairline);
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px 16px;
    }}
    .search-box {{
      position: relative;
      width: min(340px, 100%);
    }}
    .table-scroll {{
      overflow-x: auto;
      flex: 1;
    }}
    table.pr-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13.5px;
    }}
    .pr-table th {{
      position: sticky;
      top: 0;
      z-index: 2;
      background: var(--surface-1);
      color: var(--muted);
      font: 700 11px/1.3 var(--mono);
      text-transform: uppercase;
      letter-spacing: 0.06em;
      text-align: left;
      padding: 10px 14px;
      border-bottom: 2px solid var(--ink);
      white-space: nowrap;
    }}
    .pr-table td {{
      padding: 11px 14px;
      border-bottom: 1px solid var(--hairline-soft);
      vertical-align: middle;
    }}
    .pr-table tbody tr:hover {{
      background: var(--surface-2);
    }}
    .stage-select {{
      width: auto;
      min-width: 122px;
      padding: 5px 8px;
      min-height: 32px;
      font: 700 11.5px/1.2 var(--mono);
      background: var(--inset);
      color: var(--ink);
      border: 1.5px solid var(--ink);
    }}

    /* ── Route 4: [ SLOP CHECK ] Interactive Inspector ───────────────────── */
    .slop-grid {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      flex: 1;
      min-height: 540px;
    }}
    .slop-col {{
      padding: 18px 20px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      border-right: 1px solid var(--hairline);
      min-width: 0;
    }}
    .slop-col:last-child {{
      border-right: 0;
      background: var(--surface-1);
    }}
    .finding-list {{
      display: flex;
      flex-direction: column;
      gap: 10px;
      overflow-y: auto;
    }}
    .finding-card {{
      background: var(--paper);
      border: 1.5px solid var(--ink);
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .finding-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .finding-quote {{
      font: 400 12.5px/1.5 var(--mono);
      background: var(--inset);
      border-left: 3px solid var(--red);
      padding: 6px 10px;
      overflow-wrap: anywhere;
    }}
    .finding-fix {{
      font: 400 13px/1.45 var(--text);
      color: var(--ink);
    }}

    /* ── Empty State, Footer Status Bar, Modal & Toast ───────────────────── */
    .empty-state {{
      padding: 28px 20px;
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 10px;
      color: var(--muted);
      font-size: 13.5px;
      line-height: 1.55;
    }}
    .empty-state canvas {{
      width: 48px;
      height: 48px;
      image-rendering: pixelated;
      border: 1.5px solid var(--ink);
    }}
    .empty-cmd {{
      font: 400 12px/1.45 var(--mono);
      background: var(--inset);
      color: var(--ink);
      border: 1px solid var(--ink);
      padding: 6px 10px;
      max-width: 100%;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }}

    .status-strip {{
      background: var(--surface-1);
      padding: 8px var(--pad);
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 6px 14px;
      font: 400 11.5px/1.4 var(--mono);
      color: var(--muted);
    }}

    kbd {{
      display: inline-block;
      padding: 1px 5px;
      font-size: 10.5px;
      background: var(--inset);
      border: 1px solid var(--ink);
      color: var(--ink);
    }}

    .modal-backdrop {{
      position: fixed;
      inset: 0;
      z-index: 80;
      background: color-mix(in srgb, var(--night) 62%, transparent);
      display: grid;
      place-items: center;
      padding: 1rem;
    }}
    .modal-card {{
      width: min(520px, 100%);
      background: var(--paper);
      color: var(--ink);
      border: var(--rule) solid var(--ink);
      box-shadow: 6px 6px 0 var(--ink);
      padding: 20px;
    }}
    .modal-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 2px solid var(--ink);
      padding-bottom: 10px;
      margin-bottom: 12px;
    }}
    .shortcut-dl {{
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 8px 16px;
      margin: 0;
      font-size: 13.5px;
    }}
    .shortcut-dl dt {{ font-family: var(--mono); }}
    .shortcut-dl dd {{ margin: 0; color: var(--muted); }}

    .toast {{
      position: fixed;
      right: 1.25rem;
      bottom: 1.25rem;
      z-index: 85;
      background: var(--paper);
      color: var(--ink);
      border: 2px solid var(--ink);
      box-shadow: 6px 6px 0 var(--ink);
      padding: 10px 14px;
      font: 700 12.5px/1.35 var(--mono);
      max-width: min(380px, calc(100vw - 2.5rem));
    }}

    /* ── Desktop (>=1000px), Tablet (680-999px), Mobile (<=679px) ────────── */
    @media (width >= 1000px) {{
      .poster-grid {{ --rule: 3px; grid-auto-flow: dense; }}
      .mark-cell {{ grid-column: 1 / span 8; }}
      .art-cell {{ grid-column: 9 / span 4; }}
      .sub-cell {{ grid-column: 1 / span 4; }}
      .notes-cell {{ grid-column: 5 / span 8; }}
      .step {{ grid-template-columns: subgrid; }}
      .step .spine {{ grid-column: 1 / span 4; margin-top: calc(-1 * var(--rule)); }}
      .step .spine + .cell {{ grid-column: 5 / span 8; }}
    }}

    @media (width >= 680px) and (width <= 999px) {{
      .app-frame {{ --rule: 2.5px; }}
      .poster-grid {{ --rule: 2.5px; grid-auto-flow: dense; }}
      .mark-cell {{ grid-column: 1 / span 7; grid-template-columns: 1fr; }}
      .art-cell {{ grid-column: 8 / span 5; min-height: 14rem; }}
      .sub-cell {{ grid-column: 1 / span 5; }}
      .notes-cell {{ grid-column: 6 / span 7; }}
      .step {{ grid-template-columns: subgrid; }}
      .step .spine {{ grid-column: 1 / span 3; margin-top: calc(-1 * var(--rule)); }}
      .step .spine + .cell {{ grid-column: 4 / span 9; }}
      .hero-display {{ font-size: calc(3.6 * var(--u)); }}
      .lead-cell .lead {{ font-size: calc(1.8 * var(--u)); }}
      .mobile-pane-tabs {{ display: flex; }}
      .studio-main {{ grid-template-columns: 1fr; min-height: 0; }}
      .studio-main .pane {{ border-right: 0; display: none; }}
      .studio-main .pane.mobile-active {{ display: flex; }}
      .slop-grid {{ grid-template-columns: 1fr; }}
      .slop-col {{ border-right: 0; border-bottom: 1px solid var(--hairline); }}
    }}

    @media (width <= 679px) {{
      .app-frame {{
        --rule: 2px;
        --pad: clamp(.95rem, 4.2vw, 1.25rem);
        margin: 0;
        border-left: 0;
        border-right: 0;
      }}
      .bar {{ gap: .55rem; }}
      .guardrail-tag {{ display: none; }}
      .bar-nav {{
        width: 100%;
        justify-content: flex-start;
        font-size: 11.5px;
        gap: .3rem .5rem;
      }}
      .nav-btn, .nav-cta {{
        min-height: 36px;
        padding-inline: 6px;
      }}
      .nav-btn::before, .nav-btn::after, .nav-cta::before, .nav-cta::after {{ content: none; }}
      .mark-cell {{ grid-template-columns: 1fr; }}
      .hero-display {{ font-size: calc(3.1 * var(--u)); }}
      .art-cell {{ aspect-ratio: 16 / 10; min-height: 0; }}
      .step {{ display: block; }}
      .step::before, .step > .spine {{ display: none; }}
      .lead-cell .lead {{ font-size: calc(1.6 * var(--u)); }}
      .rows {{ font-size: .86rem; gap: .5em 1em; }}
      .mobile-pane-tabs {{ display: flex; }}
      .studio-main {{ grid-template-columns: 1fr; min-height: 0; }}
      .studio-main .pane {{ border-right: 0; display: none; }}
      .studio-main .pane.mobile-active {{ display: flex; }}
      .recipient-grid {{ grid-template-columns: 1fr; }}
      .theme-tabs {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
      .slop-grid {{ grid-template-columns: 1fr; }}
      .slop-col {{ border-right: 0; border-bottom: 1px solid var(--hairline); }}
      .btn-brutal, .btn-outline, .chip-btn, .stage-select {{ min-height: 36px; }}
    }}

    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{
        animation: none !important;
        transition: none !important;
      }}
    }}
  </style>
</head>
<body>
  <!-- Shared 32x32 1.6px round-cap/join vector sprite extracted & harmonized with tilo.so -->
  <svg hidden aria-hidden="true">
    <defs>
      <symbol id="strip-files" viewBox="0 0 32 32">
        <path d="M4 10V7Q4 5 6 5H13L16 9H26Q28 9 28 11V25Q28 27 26 27H6Q4 27 4 25Z"></path>
        <path d="M4 13H28"></path>
      </symbol>
      <symbol id="strip-text" viewBox="0 0 32 32">
        <path d="M9 4H24Q26 4 26 6V26Q26 28 24 28H9Q7 28 7 26V6Q7 4 9 4Z"></path>
        <path d="M12 11H21M12 16H21M12 21H17"></path>
      </symbol>
      <symbol id="strip-web" viewBox="0 0 32 32">
        <circle cx="16" cy="16" r="12"></circle>
        <ellipse cx="16" cy="16" rx="5" ry="12"></ellipse>
        <path d="M4 16H28M7 9H25M7 23H25"></path>
      </symbol>
      <symbol id="strip-radar" viewBox="0 0 32 32">
        <circle cx="16" cy="16" r="12"></circle>
        <circle cx="16" cy="16" r="6"></circle>
        <path d="M16 16L24.5 7.5"></path>
      </symbol>
      <symbol id="strip-mail" viewBox="0 0 32 32">
        <rect x="4" y="7" width="24" height="18" rx="2"></rect>
        <path d="M4 9.5L16 17.5L28 9.5"></path>
      </symbol>
      <symbol id="strip-check" viewBox="0 0 32 32">
        <circle cx="16" cy="16" r="12"></circle>
        <path d="M10.5 16.5L14.2 20.2L21.8 12.2"></path>
      </symbol>
      <symbol id="strip-slop" viewBox="0 0 32 32">
        <circle cx="14.5" cy="14.5" r="9.5"></circle>
        <path d="M21.5 21.5L27.5 27.5M11.5 14.5H17.5"></path>
      </symbol>
      <symbol id="strip-sun" viewBox="0 0 32 32">
        <circle cx="16" cy="16" r="6.2"></circle>
        <path d="M16 4V7M16 25V28M4 16H7M25 16H28M7.5 7.5L9.7 9.7M22.3 22.3L24.5 24.5M24.5 7.5L22.3 9.7M9.7 22.3L7.5 24.5"></path>
      </symbol>
    </defs>
  </svg>

  <div class="app-frame">
    <header class="bar">
      <div class="brand-cluster">
        <a class="brand-home" {_nav_attrs("overview")} aria-label="proofreach overview">
          <svg class="brand-mark" viewBox="0 0 100 100" aria-hidden="true">
            <rect class="plane-main" x="12" y="14" width="46" height="72" rx="4"></rect>
            <circle class="plane-signal" cx="74" cy="32" r="16"></circle>
            <polygon class="plane-wedge" points="58,86 90,86 74,56"></polygon>
          </svg>
          <span>proofreach</span>
        </a>
        <span class="guardrail-tag">Draft-Only Guardrail Active</span>
      </div>

      <nav class="bar-nav" aria-label="Studio views">
        <a class="nav-btn" {_nav_attrs("overview")}>Overview</a>
        <a class="nav-btn" {_nav_attrs("triage")}>Triage</a>
        <a class="nav-btn" {_nav_attrs("pipeline")}>Pipeline</a>
        <a class="nav-btn" {_nav_attrs("slop")}>Slop check</a>
        <button id="themeToggleBtn" type="button" class="nav-btn" aria-label="Switch paper or night theme">
          <span id="themeToggleLabel">Theme: Paper</span>
        </button>
        <button id="shortcutsBtn" type="button" class="nav-btn" aria-label="Keyboard shortcuts">Shortcuts ?</button>
        <a id="topComposeCta" class="nav-cta" href="https://mail.google.com/mail/?view=cm&amp;fs=1" target="_blank" rel="noopener noreferrer">Open Gmail ↗</a>
      </nav>
    </header>

    {edu_banner}

    <!-- ── VIEW 1: [ OVERVIEW ] tilo.so Poster Grid ─────────────────────── -->
    <main id="view-overview" class="poster-grid"{_view_hidden("overview")}>
      <div class="cell mark-cell">
        <div>
          <p class="hero-kicker">
            <span>CLI · SKILL.MD · MCP</span>
            <span>TYPST 1-PAGE NOTES</span>
            <span>DRAFT-ONLY</span>
          </p>
          <h1 class="hero-display">proofreach</h1>
          <p class="hero-summary">
            Inspect a startup's live GitHub issues and docs, compile a sandboxed 1-page Typst engineering note in ~80ms, and stage a plain-text Gmail draft you review by hand.
          </p>
          <div class="hero-actions">
            <button type="button" class="btn-brutal" data-jump-view="triage">
              <svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-text"></use></svg>
              <span>Open triage studio</span>
            </button>
            <button type="button" class="btn-outline" data-jump-view="slop">
              <svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-slop"></use></svg>
              <span>Run slop check</span>
            </button>
          </div>
        </div>

        <div>
          <div id="signalRingWrap" class="signal-ring-wrap" tabindex="0" role="slider" aria-label="Researched startup signal rings. Hover or press arrow keys to inspect." aria-valuemin="1" aria-valuemax="4" aria-valuenow="1">
            <canvas id="signalRingCanvas" width="144" height="144"></canvas>
          </div>
          <div id="ringPeekCard" class="ring-peek" aria-live="polite">
            <div class="ring-peek-top">
              <span id="ringPeekName">useshiplog.com</span>
              <span id="ringPeekStage" class="tabular">3 signals</span>
            </div>
            <div id="ringPeekSignal" class="ring-peek-sig">Hover or use ←/→ on the Bayer signal ring to inspect targets.</div>
          </div>
        </div>
      </div>

      <div class="cell art-cell" aria-hidden="true">
        <canvas id="heroArtCanvas" data-bauhaus="hero"></canvas>
      </div>

      <div class="cell sub-cell">
        <p class="sub-copy">Read public code and open issues first. Send a 1-page engineering note instead of a mass-mailed resume.</p>
      </div>

      <div class="cell notes-cell">
        <div class="notes-layout">
          <div class="dither-legend">
            <span><canvas id="ditherKeyCanvas" class="dither-key" width="64" height="12" aria-hidden="true"></canvas> Signal density, quiet -> active repo</span>
            <span id="ringDatasetCaption">Plotting live startup queue</span>
          </div>
          <div class="notes-kpis tabular">
            <span id="overviewTrackedKpi">{len(companies)} tracked</span>
            <span>{drafts_today}/{max_daily} drafts today</span>
            <span>voice: {esc_voice}</span>
            <span>5 Typst themes</span>
          </div>
        </div>
      </div>

      <section class="step" aria-labelledby="step-premise">
        <div class="cell spine">
          <span class="node" aria-hidden="true">01</span>
          <h2 class="spine-label" id="step-premise">Premise</h2>
        </div>
        <div class="cell lead-cell">
          <p class="lead">Seed CTOs archive 1,000 auto-applied resumes and reply to one concrete note on open issue #142.</p>
        </div>
      </section>

      <section class="step" aria-labelledby="step-principles">
        <div class="cell spine">
          <span class="node" aria-hidden="true">02</span>
          <h2 class="spine-label" id="step-principles">Principles</h2>
        </div>
        <div class="cell">
          <p class="principles-intro">Four hard rules govern every research run, PDF build, and staged email:</p>
          <ul class="beliefs">
            <li>
              <canvas data-bauhaus="pair" width="31" height="31" aria-hidden="true"></canvas>
              <span>drafts stage in gmail or 1-click web compose and never send on their own</span>
            </li>
            <li>
              <canvas data-bauhaus="triangle" width="31" height="31" aria-hidden="true"></canvas>
              <span>every proof metric traces to a real commit, merged pr, or resume annotation</span>
            </li>
            <li>
              <canvas data-bauhaus="half" width="31" height="31" aria-hidden="true"></canvas>
              <span>typst compiles 1-page engineering notes offline inside an empty temp sandbox</span>
            </li>
            <li>
              <canvas data-bauhaus="square" width="31" height="31" aria-hidden="true"></canvas>
              <span>19 named no-ai-slop checks flag filler words and fake contrasts before save</span>
            </li>
          </ul>
        </div>
      </section>

      <section class="step" aria-labelledby="step-index">
        <div class="cell spine">
          <span class="node" aria-hidden="true">03</span>
          <h2 class="spine-label" id="step-index">Quickstart &amp; index</h2>
        </div>
        <div class="cell where-cell">
          <dl class="rows">
            <dt>triage studio</dt>
            <dd><button type="button" class="link-jump" data-jump-view="triage">open 3-pane queue, plain-text editor &amp; Typst preview -></button></dd>
            <dt>pipeline</dt>
            <dd><button type="button" class="link-jump" data-jump-view="pipeline">filter drafted, sent &amp; replied startups ({len(companies)} rows) -></button></dd>
            <dt>slop check</dt>
            <dd><button type="button" class="link-jump" data-jump-view="slop">inspect any cold email or markdown file in &lt;15ms -></button></dd>
            <dt>agent skill</dt>
            <dd>npx skills add {esc_repo_slug}</dd>
            <dt>cli run</dt>
            <dd>proofreach research https://useshiplog.com --theme bauhaus_riso</dd>
            <dt>source</dt>
            <dd><a href="{esc_repo_url}" target="_blank" rel="noopener noreferrer">github.com/{esc_repo_slug} ↗</a></dd>
          </dl>
        </div>
      </section>

      <div class="step end">
        <div class="cell spine" aria-hidden="true">
          <span class="node"></span>
        </div>
        <div class="cell">
          <p class="credits-copy">
            Built with Python 3.11+, sandboxed Typst 0.15, pypdf /Annots provenance verification, SQLite WAL state, MCP stdio tools, Peter Yang's MIT-licensed no-ai-slop rules, and SIL OFL Atkinson Hyperlegible Next &amp; Mono typefaces.
          </p>
        </div>
      </div>

      <footer class="cell foot">
        <pre id="asciiFooterMark" class="ascii-mark" aria-hidden="true"></pre>
        <div class="foot-bar">
          <span>proofreach v1.2.0 · MIT License · {html.escape(host_badge)}</span>
          <nav class="foot-links" aria-label="Footer">
            <a {_nav_attrs("triage")}>Triage</a>
            <a {_nav_attrs("pipeline")}>Pipeline</a>
            <a {_nav_attrs("slop")}>Slop check</a>
            <a href="{font_base}/OFL.txt" target="_blank" rel="noopener noreferrer">Fonts OFL</a>
            <a href="{esc_repo_url}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>
          </nav>
        </div>
      </footer>
    </main>

    <!-- ── VIEW 2: [ TRIAGE ] Extrapolated 3-Pane Operational Studio ────── -->
    <section id="view-triage" class="op-view" aria-label="Triage Studio"{_view_hidden("triage")}>
      <div class="op-subbar">
        <div class="op-title-group">
          <h2 class="op-title">Triage studio</h2>
          <span class="op-subtitle tabular">{drafts_today}/{max_daily} daily cap · voice: {esc_voice} · <kbd>j</kbd>/<kbd>k</kbd> queue · <kbd>t</kbd> theme</span>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <button type="button" class="btn-outline" data-jump-view="pipeline">
            <svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-files"></use></svg>
            <span>Pipeline table</span>
          </button>
          <button type="button" class="btn-outline" id="auditActiveInSlopBtn">
            <svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-slop"></use></svg>
            <span>Inspect in slop check</span>
          </button>
        </div>
      </div>

      <div class="mobile-pane-tabs" role="tablist" aria-label="Triage panes">
        <button type="button" class="mobile-pane-btn active" data-mobile-pane="queue">Queue</button>
        <button type="button" class="mobile-pane-btn" data-mobile-pane="editor">Editor</button>
        <button type="button" class="mobile-pane-btn" data-mobile-pane="pdf">PDF sheet</button>
      </div>

      <div class="studio-main">
        <section id="triagePaneQueue" class="pane mobile-active" aria-label="Startup queue">
          <div class="pane-header">
            <span id="queueHeaderCount" class="tabular">STARTUP QUEUE ({len(companies)})</span>
            <span><kbd>j</kbd> <kbd>k</kbd></span>
          </div>
          <div class="filter-strip" id="queueFilterStrip">
            <button type="button" class="chip-btn active" data-qfilter="all">All</button>
            <button type="button" class="chip-btn" data-qfilter="drafted">Drafted</button>
            <button type="button" class="chip-btn" data-qfilter="queued">Queued</button>
            <button type="button" class="chip-btn" data-qfilter="skipped">Skipped</button>
          </div>
          <div id="queueContainer" class="queue-list"></div>
        </section>

        <section id="triagePaneEditor" class="pane pane-center" aria-label="Draft editor">
          <div class="pane-header">
            <span>PLAIN-TEXT DRAFT &amp; NOTE</span>
            <span><kbd>e</kbd> edit · <kbd>Esc</kbd> blur</span>
          </div>
          <div class="editor-scroll">
            <div>
              <label class="field-lbl" for="noteInput">
                Your 1-line observation
                <span class="field-sub">(from trying their docs, CLI, or repo)</span>
              </label>
              <input id="noteInput" class="pr-input" type="text" placeholder="e.g. reproduced retry race in python sdk issue 142 on macOS" />
            </div>

            <div class="recipient-grid">
              <div>
                <label class="field-lbl" for="toInput">Recipient</label>
                <input id="toInput" class="pr-input mono" type="email" placeholder="founder@startup.dev" />
              </div>
              <div>
                <label class="field-lbl" for="subjectInput">Subject</label>
                <input id="subjectInput" class="pr-input" type="text" placeholder="Short, concrete technical subject" />
              </div>
            </div>

            <div style="display:flex;flex-direction:column;flex:1;">
              <label class="field-lbl" for="bodyInput">
                Touch #1 plain-text body
                <span class="field-sub">(target: 70-95 words, fits one phone screen)</span>
              </label>
              <textarea id="bodyInput" class="pr-textarea"></textarea>
            </div>

            <div id="densityHint" class="hint-box warn" hidden>
              Long paragraph (&gt;280 chars): add a blank line so it skims cleanly on a phone.
            </div>
            <div id="slopFixHint" class="hint-box" hidden></div>

            <div class="meter-card">
              <div class="kpi-readout">
                <span id="wordCountBig" class="kpi-num">0w</span>
                <span id="wordMeterBadge" class="badge badge-sage tabular">70-95w target</span>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
                <span id="slopMeterBadge" class="badge badge-sage">0 slop patterns</span>
              </div>
            </div>

            <div class="editor-actions">
              <div style="display:flex;gap:10px;align-items:center;">
                <button id="saveBtn" type="button" class="btn-outline">Save edits</button>
                <span id="saveStatus" class="mono" style="font-size:12px;color:var(--muted);"></span>
              </div>
              <a id="openComposeBtn" class="btn-brutal" href="https://mail.google.com/mail/?view=cm&amp;fs=1" target="_blank" rel="noopener noreferrer">
                <svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-mail"></use></svg>
                <span>Open Gmail ↗ [o]</span>
              </a>
            </div>
          </div>
        </section>

        <section id="triagePanePdf" class="pane" aria-label="Typst PDF preview">
          <div class="pane-header">
            <span>TYPST 1-PAGE NOTE</span>
            <span><kbd>t</kbd> cycle theme</span>
          </div>
          <div class="preview-wrap">
            <div class="theme-tabs" id="themeTabs">
{theme_buttons_html}
            </div>

            <div class="pdf-sheet">
              <iframe id="pdfFrame" class="pdf-frame" title="Typst Engineering Note PDF Preview"></iframe>
              <div id="pdfEmptyCard" class="empty-state" hidden>
                <canvas data-bauhaus="triangle" width="48" height="48" aria-hidden="true"></canvas>
                <div>Select or research a startup to compile a 1-page Typst engineering note here in ~80ms.</div>
              </div>
            </div>

            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font:400 12px/1.4 var(--mono);color:var(--muted);">
              <span id="sendWindowText">Best send window: Tue 8:45 AM PST</span>
              <span id="compileLatencyBadge" class="tabular">~80ms Typst</span>
            </div>

            <div style="display:flex;justify-content:space-between;align-items:center;font:400 12px/1.4 var(--mono);">
              <a id="downloadPdfLink" href="#" download style="color:var(--blue);font-weight:700;">Download PDF ↓</a>
              <span style="color:var(--muted);">Never auto-sends mail</span>
            </div>
          </div>
        </section>
      </div>
    </section>

    <!-- ── VIEW 3: [ PIPELINE ] Scannable Master Startup Table ──────────── -->
    <section id="view-pipeline" class="op-view" aria-label="Startup pipeline"{_view_hidden("pipeline")}>
      <div class="op-subbar">
        <div class="op-title-group">
          <h2 class="op-title">Startup pipeline</h2>
          <span id="pipelineCountSummary" class="op-subtitle tabular">{len(companies)} companies tracked in SQLite</span>
        </div>
        <button type="button" class="btn-outline" data-jump-view="triage">Back to triage editor</button>
      </div>

      <div class="table-toolbar">
        <div style="display:flex;gap:5px;flex-wrap:wrap;" id="pipelineStageFilters">
          <button type="button" class="chip-btn active" data-pstage="all">All</button>
          <button type="button" class="chip-btn" data-pstage="drafted">Drafted</button>
          <button type="button" class="chip-btn" data-pstage="sent">Sent</button>
          <button type="button" class="chip-btn" data-pstage="replied">Replied</button>
          <button type="button" class="chip-btn" data-pstage="interview">Interview</button>
          <button type="button" class="chip-btn" data-pstage="bounced">Bounced</button>
        </div>
        <div class="search-box">
          <input id="pipelineSearchInput" class="pr-input mono" type="search" placeholder="Filter domain, company, or founder..." aria-label="Filter startups" />
        </div>
      </div>

      <div class="table-scroll">
        <table class="pr-table">
          <thead>
            <tr>
              <th>Company</th>
              <th>Founder &amp; recipient</th>
              <th>Signals</th>
              <th>Words</th>
              <th>PDF theme</th>
              <th>Updated</th>
              <th>Stage</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody id="pipelineTableBody"></tbody>
        </table>
        <div id="pipelineEmptyState" class="empty-state" hidden>
          <canvas data-bauhaus="half" width="48" height="48" aria-hidden="true"></canvas>
          <div>No startups match this filter yet. Research a target URL to populate SQLite and generate a local Typst PDF:</div>
          <code class="empty-cmd">python main.py research https://useshiplog.com --theme bauhaus_riso --note "your observation"</code>
        </div>
      </div>
    </section>

    <!-- ── VIEW 4: [ SLOP CHECK ] Live no-ai-slop Inspector ─────────────── -->
    <section id="view-slop" class="op-view" aria-label="No-AI-slop inspector"{_view_hidden("slop")}>
      <div class="op-subbar">
        <div class="op-title-group">
          <h2 class="op-title">Slop check inspector</h2>
          <span class="op-subtitle">19 named prose &amp; formatting checks from Peter Yang's no-ai-slop skill · quotes exact lines &amp; fixes without fake AI-% scores</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button type="button" class="chip-btn" id="loadTriageDraftBtn">Load active triage draft</button>
          <button type="button" class="chip-btn" id="loadBadSampleBtn">Load flagged sample</button>
          <button type="button" class="chip-btn" id="clearSlopBtn">Clear</button>
        </div>
      </div>

      <div class="slop-grid">
        <div class="slop-col">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <label class="field-lbl" for="slopCheckInput" style="margin:0;">Paste cold email, README, or launch post</label>
            <div style="display:flex;gap:4px;" id="slopContextGroup">
              <button type="button" class="chip-btn active" data-sctx="auto">Auto</button>
              <button type="button" class="chip-btn" data-sctx="short">Short email</button>
              <button type="button" class="chip-btn" data-sctx="document">Document</button>
            </div>
          </div>

          <textarea id="slopCheckInput" class="pr-textarea" placeholder="Paste any draft here. Fenced code blocks and URLs are skipped; spoken phrases like 'I think' and 'maybe' pass cleanly."></textarea>

          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <span id="slopStatsText" class="mono tabular" style="font-size:12px;color:var(--muted);">0 words · 0.0ms scan</span>
            <button type="button" id="runSlopCheckBtn" class="btn-brutal">
              <svg class="ico" viewBox="0 0 32 32" aria-hidden="true"><use href="#strip-slop"></use></svg>
              <span>Run check</span>
            </button>
          </div>
        </div>

        <div class="slop-col">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="mono" style="font-weight:700;font-size:12px;text-transform:uppercase;letter-spacing:0.06em;color:var(--muted);">Findings report</span>
            <span id="slopSummaryBadge" class="badge badge-sage tabular">0 findings</span>
          </div>
          <div id="slopFindingsList" class="finding-list"></div>
        </div>
      </div>
    </section>

    <footer class="status-strip">
      <span>Shortcuts: <kbd>1</kbd>-<kbd>4</kbd> views · <kbd>j</kbd>/<kbd>k</kbd> queue · <kbd>e</kbd> edit · <kbd>t</kbd> theme · <kbd>o</kbd> Gmail · <kbd>?</kbd> help</span>
      <span class="mono">Sandboxed Typst · Loopback Only · {html.escape(host_badge)}</span>
    </footer>
  </div>

  <!-- Keyboard Shortcuts Modal (?) -->
  <div id="shortcutsModal" class="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="shortcutsModalTitle" hidden>
    <div class="modal-card">
      <div class="modal-head">
        <h2 id="shortcutsModalTitle" style="margin:0;font-size:18px;letter-spacing:-0.02em;">Keyboard shortcuts</h2>
        <button type="button" id="closeShortcutsBtn" class="btn-outline">Close [Esc]</button>
      </div>
      <dl class="shortcut-dl">
        <dt><kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> <kbd>4</kbd></dt>
        <dd>Switch Overview, Triage, Pipeline, and Slop check views</dd>
        <dt><kbd>j</kbd> / <kbd>k</kbd></dt>
        <dd>Select next or previous startup in the triage queue</dd>
        <dt><kbd>e</kbd> / <kbd>Esc</kbd></dt>
        <dd>Focus plain-text body editor / blur active input</dd>
        <dt><kbd>t</kbd></dt>
        <dd>Cycle across all 5 sandboxed Typst PDF themes</dd>
        <dt><kbd>s</kbd></dt>
        <dd>Save current note, recipient, subject, and body edits</dd>
        <dt><kbd>o</kbd></dt>
        <dd>Open active draft in 1-Click Gmail Web Compose</dd>
        <dt><kbd>?</kbd></dt>
        <dd>Open or close this keyboard reference</dd>
      </dl>
    </div>
  </div>

  <div id="studioToast" class="toast" role="status" aria-live="polite" hidden></div>

  <script{script_nonce_attr}>
    const STATE = {state_json};
    const CSRF = document.querySelector('meta[name="csrf-token"]').getAttribute('content');
    const SLOP_RULES = (STATE.slopRules || []).map((r) => ({{
      pattern: r.pattern,
      rx: new RegExp(r.regex, r.flags === undefined ? 'i' : r.flags),
      fix: r.fix
    }}));
    const BARE_DOMAIN_RE = /(?<![a-z0-9.-])(?:[a-z0-9-]{{1,38}}\\.){{1,3}}(?:com|io|dev|ai|xyz|so|app|co|org|net|sh|me|edu|in|uk|tech|cloud|gg)\\b(?:\\/[A-Za-z0-9_./~%+-]{{1,120}})?/gi;
    const BAYER4 = [
      [0, 8, 2, 10],
      [12, 4, 14, 6],
      [3, 11, 1, 9],
      [15, 7, 13, 5]
    ];

    let activeView = STATE.initialView || 'overview';
    let activeIdx = 0;
    let queueFilter = 'all';
    let pipelineStageFilter = 'all';
    let slopContext = 'auto';
    let focusedRingIdx = 0;
    let heroPointer = {{ x: 0.62, y: 0.38 }};
    let toastTimer = null;
    let slopDebounce = null;

    const rootEl = document.documentElement;
    const queueContainer = document.getElementById('queueContainer');
    const queueHeaderCount = document.getElementById('queueHeaderCount');
    const noteInput = document.getElementById('noteInput');
    const toInput = document.getElementById('toInput');
    const subjectInput = document.getElementById('subjectInput');
    const bodyInput = document.getElementById('bodyInput');
    const wordCountBig = document.getElementById('wordCountBig');
    const wordMeterBadge = document.getElementById('wordMeterBadge');
    const slopMeterBadge = document.getElementById('slopMeterBadge');
    const slopFixHint = document.getElementById('slopFixHint');
    const densityHint = document.getElementById('densityHint');
    const sendWindowText = document.getElementById('sendWindowText');
    const compileLatencyBadge = document.getElementById('compileLatencyBadge');
    const openComposeBtn = document.getElementById('openComposeBtn');
    const topComposeCta = document.getElementById('topComposeCta');
    const downloadPdfLink = document.getElementById('downloadPdfLink');
    const pdfFrame = document.getElementById('pdfFrame');
    const saveStatus = document.getElementById('saveStatus');
    const toastEl = document.getElementById('studioToast');
    const shortcutsModal = document.getElementById('shortcutsModal');

    function showToast(msg) {{
      if (!toastEl) return;
      toastEl.textContent = msg;
      toastEl.hidden = false;
      if (toastTimer) clearTimeout(toastTimer);
      toastTimer = setTimeout(() => {{ toastEl.hidden = true; }}, 2600);
    }}

    /* ── Theme Management (Light Newsprint <-> Dark Charcoal) ───────────── */
    function isDarkActive() {{
      const explicit = rootEl.getAttribute('data-theme');
      if (explicit === 'dark') return true;
      if (explicit === 'light') return false;
      return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    }}

    function syncThemeLabel() {{
      const lbl = document.getElementById('themeToggleLabel');
      if (lbl) lbl.textContent = isDarkActive() ? 'Theme: Night' : 'Theme: Paper';
    }}

    function applyTheme(themeName, persist) {{
      rootEl.setAttribute('data-theme', themeName);
      if (persist) {{
        try {{ localStorage.setItem('pr_tilo_theme', themeName); }} catch (_) {{}}
      }}
      syncThemeLabel();
      paintAllCanvases();
    }}

    (function initTheme() {{
      const qsScheme = new URLSearchParams(location.search).get('scheme');
      if (qsScheme === 'dark' || qsScheme === 'light') {{
        rootEl.setAttribute('data-theme', qsScheme);
      }} else {{
        try {{
          const saved = localStorage.getItem('pr_tilo_theme');
          if (saved === 'dark' || saved === 'light') rootEl.setAttribute('data-theme', saved);
        }} catch (_) {{}}
      }}
      syncThemeLabel();
    }})();

    /* ── Procedural Bayer 4x4 Pixel-Dithered Canvas Engine ──────────────── */
    function hexToRgb(hex) {{
      const clean = (hex || '').trim().replace('#', '');
      if (clean.length === 3) {{
        return [
          parseInt(clean[0] + clean[0], 16),
          parseInt(clean[1] + clean[1], 16),
          parseInt(clean[2] + clean[2], 16)
        ];
      }}
      if (clean.length >= 6) {{
        return [
          parseInt(clean.slice(0, 2), 16),
          parseInt(clean.slice(2, 4), 16),
          parseInt(clean.slice(4, 6), 16)
        ];
      }}
      return [20, 20, 18];
    }}

    function readPalette() {{
      const cs = getComputedStyle(rootEl);
      return {{
        paper: hexToRgb(cs.getPropertyValue('--paper')),
        ink: hexToRgb(cs.getPropertyValue('--ink')),
        red: hexToRgb(cs.getPropertyValue('--red')),
        blue: hexToRgb(cs.getPropertyValue('--blue')),
        yellow: hexToRgb(cs.getPropertyValue('--yellow'))
      }};
    }}

    function bayerPick(x, y, t, cA, cB) {{
      const threshold = (BAYER4[y & 3][x & 3] + 0.5) / 16;
      return t > threshold ? cB : cA;
    }}

    function putPx(buf, idx, rgb) {{
      buf[idx] = rgb[0];
      buf[idx + 1] = rgb[1];
      buf[idx + 2] = rgb[2];
      buf[idx + 3] = 255;
    }}

    function getSignalDataset() {{
      return STATE.companies.length ? STATE.companies : (STATE.demoSignals || []);
    }}

    function paintDitherKey() {{
      const cv = document.getElementById('ditherKeyCanvas');
      if (!cv || !cv.getContext) return;
      const pal = readPalette();
      const w = 64, h = 12;
      cv.width = w; cv.height = h;
      const ctx = cv.getContext('2d');
      const img = ctx.createImageData(w, h);
      for (let y = 0; y < h; y++) {{
        for (let x = 0; x < w; x++) {{
          const t = x / (w - 1);
          const c = bayerPick(x, y, t, pal.blue, pal.red);
          putPx(img.data, (y * w + x) * 4, c);
        }}
      }}
      ctx.putImageData(img, 0, 0);
    }}

    function paintSignalRing() {{
      const cv = document.getElementById('signalRingCanvas');
      if (!cv || !cv.getContext) return;
      const pal = readPalette();
      const items = getSignalDataset();
      const n = Math.max(1, Math.min(items.length, 10));
      const size = 120;
      cv.width = size;
      cv.height = size;
      const ctx = cv.getContext('2d');
      const img = ctx.createImageData(size, size);
      const cx = size / 2, cy = size / 2;
      const innerR = 25, outerR = 56;
      const band = (outerR - innerR) / n;

      for (let y = 0; y < size; y++) {{
        for (let x = 0; x < size; x++) {{
          const dx = x - cx + 0.5;
          const dy = y - cy + 0.5;
          const r = Math.hypot(dx, dy);
          let col = pal.paper;
          if (r >= innerR && r <= outerR) {{
            const ringIdx = Math.min(n - 1, Math.floor((r - innerR) / band));
            const item = items[ringIdx] || {{}};
            const sigWeight = Math.min(1, ((item.gh_signals || 2) / 5));
            const angle = (Math.atan2(dy, dx) + Math.PI) / (2 * Math.PI);
            const wave = 0.28 + 0.55 * sigWeight + 0.17 * Math.sin(angle * Math.PI * 6 + ringIdx);
            if (ringIdx === focusedRingIdx) {{
              col = bayerPick(x, y, 0.72, pal.yellow, pal.red);
            }} else {{
              col = bayerPick(x, y, wave, pal.blue, pal.red);
            }}
          }} else if (Math.abs(r - innerR) < 1.1 || Math.abs(r - outerR) < 1.1) {{
            col = pal.ink;
          }}
          putPx(img.data, (y * size + x) * 4, col);
        }}
      }}
      ctx.putImageData(img, 0, 0);

      const cap = document.getElementById('ringDatasetCaption');
      if (cap) {{
        cap.textContent = STATE.companies.length
          ? ('Plotting ' + STATE.companies.length + ' startup(s) from outreach.db')
          : 'Example repo signals (run proofreach research <url> to plot your SQLite queue)';
      }}
      updateRingPeek(focusedRingIdx);
    }}

    function updateRingPeek(idx) {{
      const items = getSignalDataset();
      if (!items.length) return;
      const clamped = ((idx % items.length) + items.length) % items.length;
      focusedRingIdx = clamped;
      const it = items[clamped];
      const nm = document.getElementById('ringPeekName');
      const st = document.getElementById('ringPeekStage');
      const sg = document.getElementById('ringPeekSignal');
      const wrap = document.getElementById('signalRingWrap');
      if (nm) nm.textContent = it.company_name + ' (' + it.domain + ')';
      if (st) st.textContent = (it.gh_signals || 1) + ' signals · ' + (it.stage || 'drafted');
      if (sg) sg.textContent = it.top_signal || it.note || it.subject || '';
      if (wrap) {{
        wrap.setAttribute('aria-valuemax', String(items.length));
        wrap.setAttribute('aria-valuenow', String(clamped + 1));
      }}
    }}

    function paintBauhausCanvas(cv) {{
      if (!cv || !cv.getContext) return;
      const kind = cv.getAttribute('data-bauhaus') || 'square';
      const pal = readPalette();
      const w = kind === 'hero' ? 96 : 31;
      const h = kind === 'hero' ? 120 : 31;
      cv.width = w;
      cv.height = h;
      const ctx = cv.getContext('2d');
      const img = ctx.createImageData(w, h);

      for (let y = 0; y < h; y++) {{
        for (let x = 0; x < w; x++) {{
          const nx = x / w;
          const ny = y / h;
          let col = pal.paper;

          if (kind === 'hero') {{
            const sunDist = Math.hypot(nx - heroPointer.x, (ny - heroPointer.y) * 1.15);
            const lowArc = Math.hypot(nx - 0.18, (ny - 0.82) * 1.1);
            if (sunDist < 0.34) {{
              col = bayerPick(x, y, 1 - sunDist / 0.34, pal.yellow, pal.red);
            }} else if (lowArc < 0.48) {{
              col = bayerPick(x, y, 0.72 - lowArc, pal.paper, pal.yellow);
            }} else if (nx > 0.56 && ny > 0.44) {{
              col = bayerPick(x, y, (nx + ny) * 0.55, pal.ink, pal.blue);
            }} else {{
              col = bayerPick(x, y, 0.35 + ny * 0.4, pal.paper, pal.red);
            }}
            if ((x === Math.floor(w * 0.56) && y > h * 0.44) || y === Math.floor(h * 0.44)) {{
              col = pal.ink;
            }}
          }} else if (kind === 'pair') {{
            const d1 = Math.hypot(nx - 0.36, ny - 0.5);
            const d2 = Math.hypot(nx - 0.66, ny - 0.5);
            if (d1 < 0.3 && d2 < 0.3) col = pal.yellow;
            else if (d1 < 0.3) col = bayerPick(x, y, 0.78, pal.paper, pal.blue);
            else if (d2 < 0.3) col = bayerPick(x, y, 0.78, pal.paper, pal.red);
          }} else if (kind === 'triangle') {{
            if (ny > 0.16 && ny < 0.86 && Math.abs(nx - 0.5) < (ny - 0.12) * 0.56) {{
              col = bayerPick(x, y, 0.82 - ny * 0.35, pal.red, pal.yellow);
            }}
          }} else if (kind === 'half') {{
            const d = Math.hypot(nx - 0.5, ny - 0.5);
            if (d < 0.4) {{
              col = nx < 0.5 ? pal.blue : bayerPick(x, y, 0.72, pal.paper, pal.yellow);
            }}
          }} else {{
            if (nx > 0.16 && nx < 0.84 && ny > 0.16 && ny < 0.84) {{
              col = (nx + ny < 1.0) ? bayerPick(x, y, 0.76, pal.paper, pal.red) : pal.blue;
            }}
          }}
          putPx(img.data, (y * w + x) * 4, col);
        }}
      }}
      ctx.putImageData(img, 0, 0);
    }}

    function renderAsciiFooter(scrubX) {{
      const pre = document.getElementById('asciiFooterMark');
      if (!pre) return;
      pre.textContent = '';
      const rows = [
        '╔══════════════════════════════════════════════════════════════════════════╗',
        '║  ██████╗ ██████╗  ██████╗  ██████╗ ███████╗██████╗ ███████╗ █████╗  ██╗  ║',
        '║  ██╔══██╗██╔══██╗██╔═══██╗██╔═══██╗██╔════╝██╔══██╗██╔════╝██╔══██╗ ██║  ║',
        '║  ██████╔╝██████╔╝██║   ██║██║   ██║█████╗  ██████╔╝█████╗  ███████║ ██║  ║',
        '║  ██╔═══╝ ██╔══██╗██║   ██║██║   ██║██╔══╝  ██╔══██╗██╔══╝  ██╔══██║ ██║  ║',
        '║  ██║     ██║  ██║╚██████╔╝╚██████╔╝██║     ██║  ██║███████╗██║  ██║ ██║  ║',
        '║  ╚═╝     ╚═╝  ╚═╝ ╚═════╝  ╚═════╝ ╚═╝     ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝ ╚═╝  ║',
        '╚══════════════════════════════════════════════════════════════════════════╝'
      ];
      const classes = ['b', 'r', 'y', 'p'];
      const shift = Math.floor((scrubX || 0) * 24);
      rows.forEach((line, rIdx) => {{
        for (let cIdx = 0; cIdx < line.length; cIdx++) {{
          const ch = line[cIdx];
          const sp = document.createElement('span');
          if (ch === ' ') {{
            sp.textContent = ' ';
          }} else if (rIdx === 0 || rIdx === rows.length - 1 || cIdx < 3 || cIdx > line.length - 4) {{
            sp.className = 'd';
            sp.textContent = ch;
          }} else {{
            sp.className = classes[Math.floor((cIdx + rIdx * 3 + shift) / 14) % classes.length];
            sp.textContent = ch;
          }}
          pre.appendChild(sp);
        }}
        if (rIdx + 1 < rows.length) pre.appendChild(document.createTextNode('\\n'));
      }});
    }}

    function paintAllCanvases() {{
      paintDitherKey();
      paintSignalRing();
      document.querySelectorAll('canvas[data-bauhaus]').forEach(paintBauhausCanvas);
    }}

    /* ── View Navigation ([ OVERVIEW ] · [ TRIAGE ] · [ PIPELINE ] · [ SLOP CHECK ]) */
    function setView(viewName, pushUrl) {{
      if (!['overview', 'triage', 'pipeline', 'slop'].includes(viewName)) return;
      activeView = viewName;
      rootEl.setAttribute('data-active-view', viewName);

      ['overview', 'triage', 'pipeline', 'slop'].forEach((v) => {{
        const sec = document.getElementById('view-' + v);
        if (sec) sec.hidden = (v !== viewName);
      }});

      document.querySelectorAll('[data-nav-view]').forEach((el) => {{
        if (el.classList.contains('nav-btn')) {{
          if (el.getAttribute('data-nav-view') === viewName) {{
            el.setAttribute('aria-current', 'page');
          }} else {{
            el.removeAttribute('aria-current');
          }}
        }}
      }});

      if (viewName === 'pipeline') renderPipelineTable();
      if (viewName === 'overview') paintAllCanvases();

      if (pushUrl && !STATE.staticExport && window.history && window.history.replaceState) {{
        const urlPath = viewName === 'overview' ? '/' : (viewName === 'slop' ? '/slop-check' : '/' + viewName);
        window.history.replaceState(null, '', urlPath);
      }}
    }}

    /* ── Triage Studio Logic (Queue, Word Meter, Slop Guard, Typst PDF) ─── */
    function buildComposeUrl(to, su, body) {{
      const enc = (v) => encodeURIComponent(v || '');
      return 'https://mail.google.com/mail/?view=cm&fs=1&to=' + enc(to) + '&su=' + enc(su) + '&body=' + enc(body);
    }}

    function normalizeForClientSlop(raw) {{
      return (raw || '')
        .slice(0, 4096)
        .replace(/[\\u2018\\u2019]/g, "'")
        .replace(/`[^`\\n]{{1,240}}`/g, ' code ')
        .replace(/https?:\\/\\/\\S+/gi, ' url ')
        .replace(BARE_DOMAIN_RE, ' domain ');
    }}

    function updateMeters() {{
      const body = bodyInput.value || '';
      const subj = subjectInput.value || '';
      const words = body.trim() ? body.trim().split(/\\s+/).filter(Boolean).length : 0;

      wordCountBig.textContent = words + 'w';
      wordMeterBadge.className = 'badge tabular ';
      if (words < 35) {{
        wordMeterBadge.className += 'badge-yellow';
        wordMeterBadge.textContent = words + 'w · too short (aim for 70-95w)';
      }} else if (words < 70) {{
        wordMeterBadge.className += 'badge-blue';
        wordMeterBadge.textContent = words + 'w · short read';
      }} else if (words <= 95) {{
        wordMeterBadge.className += 'badge-sage';
        wordMeterBadge.textContent = words + 'w · fits one phone screen';
      }} else if (words <= 115) {{
        wordMeterBadge.className += 'badge-yellow';
        wordMeterBadge.textContent = words + 'w · slightly long (aim <=95w)';
      }} else {{
        wordMeterBadge.className += 'badge-red';
        wordMeterBadge.textContent = words + 'w · trim ' + (words - 95) + 'w for mobile';
      }}

      const combined = normalizeForClientSlop(subj + '\\n' + body);
      let hitPattern = '';
      let hitText = '';
      let hitFix = '';
      for (const rule of SLOP_RULES) {{
        const m = combined.match(rule.rx);
        if (m) {{
          hitPattern = rule.pattern;
          hitText = m[0].trim().slice(0, 32);
          hitFix = rule.fix;
          break;
        }}
      }}
      if (!hitPattern && /[*#`]/.test(combined)) {{
        hitPattern = 'markdown_chars';
        hitText = '* # `';
        hitFix = 'Strip markdown symbols so the email sends as plain text.';
      }}
      if (!hitPattern && (combined.includes('\\u2014') || /\\s\\u2013\\s/.test(combined))) {{
        hitPattern = 'em_dash_overuse';
        hitText = 'em/en dash';
        hitFix = 'Use zero em/en dashes in short emails; use commas, periods, or hyphens.';
      }}

      if (hitPattern) {{
        slopMeterBadge.className = 'badge badge-red';
        slopMeterBadge.textContent = hitPattern + ': "' + hitText + '"';
        slopFixHint.textContent = 'Fix [' + hitPattern + ']: ' + hitFix;
        slopFixHint.hidden = false;
      }} else {{
        slopMeterBadge.className = 'badge badge-sage';
        slopMeterBadge.textContent = '0 slop patterns';
        slopFixHint.textContent = '';
        slopFixHint.hidden = true;
      }}

      const paras = body.split(/\\n\\s*\\n/);
      densityHint.hidden = !paras.some((p) => p.trim().length > 280);

      const composeHref = buildComposeUrl(toInput.value.trim(), subj.trim(), body);
      openComposeBtn.href = composeHref;
      if (topComposeCta) topComposeCta.href = composeHref;
    }}

    function getActiveRecords() {{
      return STATE.staticExport && !STATE.companies.length ? STATE.demoSignals : STATE.companies;
    }}

    function renderQueue() {{
      queueContainer.textContent = '';
      const records = getActiveRecords();
      const filtered = records
        .map((co, idx) => ({{ co, idx }}))
        .filter((entry) => queueFilter === 'all' || entry.co.status === queueFilter || entry.co.stage === queueFilter);

      if (queueHeaderCount) {{
        queueHeaderCount.textContent = 'STARTUP QUEUE (' + filtered.length + ')';
      }}

      if (!filtered.length) {{
        const empty = document.createElement('div');
        empty.className = 'empty-state';
        const cv = document.createElement('canvas');
        cv.setAttribute('data-bauhaus', 'pair');
        cv.width = 48; cv.height = 48;
        paintBauhausCanvas(cv);
        const txt = document.createElement('div');
        txt.textContent = 'No researched startups in this view yet. Run a local research pass:';
        const cmd = document.createElement('code');
        cmd.className = 'empty-cmd';
        cmd.textContent = 'python main.py research https://useshiplog.com --theme bauhaus_riso';
        empty.appendChild(cv);
        empty.appendChild(txt);
        empty.appendChild(cmd);
        queueContainer.appendChild(empty);
        return;
      }}

      filtered.forEach(({{ co, idx }}) => {{
        const row = document.createElement('div');
        row.className = 'queue-row' + (idx === activeIdx ? ' active' : '');
        row.addEventListener('click', () => selectCompany(idx));

        const title = document.createElement('div');
        title.className = 'queue-title';
        const nm = document.createElement('span');
        nm.textContent = co.company_name;
        const dm = document.createElement('span');
        dm.className = 'queue-domain';
        dm.textContent = co.domain;
        title.appendChild(nm);
        title.appendChild(dm);

        const badges = document.createElement('div');
        badges.className = 'badge-row';
        if (co.gh_signals > 0) {{
          const b1 = document.createElement('span');
          b1.className = 'badge badge-blue tabular';
          b1.textContent = co.gh_signals + ' signals';
          badges.appendChild(b1);
        }}
        if (co.has_hn) {{
          const b2 = document.createElement('span');
          b2.className = 'badge badge-yellow';
          b2.textContent = 'HN';
          badges.appendChild(b2);
        }}
        const b3 = document.createElement('span');
        b3.className = 'badge badge-sage';
        b3.textContent = co.stage || co.status || 'drafted';
        badges.appendChild(b3);

        row.appendChild(title);
        row.appendChild(badges);
        queueContainer.appendChild(row);
      }});
    }}

    function syncThemeButtons(themeId) {{
      document.querySelectorAll('.theme-tab').forEach((btn) => {{
        btn.classList.toggle('active', btn.getAttribute('data-theme-id') === themeId);
      }});
    }}

    function renderStaticSheetFallback(co, themeId) {{
      const docText = [
        '<!DOCTYPE html><html><head><meta charset="utf-8"><style>',
        'body{{margin:0;padding:22px;background:#f0e9d8;color:#141412;font:13px/1.5 ui-monospace,monospace;}}',
        '.box{{border:2px solid #141412;background:#f7f2e6;padding:16px;}}',
        '.k{{background:#f2b51c;display:inline-block;padding:2px 6px;font-weight:700;font-size:11px;margin-bottom:8px;}}',
        'h3{{margin:4px 0 8px;font-size:16px;}}p{{margin:6px 0;color:#5d584e;}}',
        '</style></head><body><div class="box">',
        '<div class="k">[ ' + themeId.toUpperCase() + ' PREVIEW ]</div>',
        '<h3 id="t"></h3><p id="s"></p><p>Run <code>python main.py studio</code> locally to compile live sandboxed Typst PDFs in ~80ms.</p>',
        '</div></body></html>'
      ].join('');
      pdfFrame.srcdoc = docText;
      pdfFrame.addEventListener('load', function onLoad() {{
        pdfFrame.removeEventListener('load', onLoad);
        try {{
          const d = pdfFrame.contentDocument;
          if (d) {{
            const tEl = d.getElementById('t');
            const sEl = d.getElementById('s');
            if (tEl) tEl.textContent = co.company_name + ' (' + co.domain + ')';
            if (sEl) sEl.textContent = co.top_signal || co.note || '';
          }}
        }} catch (_) {{}}
      }});
    }}

    function selectCompany(idx) {{
      const records = getActiveRecords();
      if (!records.length) return;
      activeIdx = ((idx % records.length) + records.length) % records.length;
      const co = records[activeIdx];
      noteInput.value = co.note || '';
      toInput.value = co.to_email || '';
      subjectInput.value = co.subject || '';
      bodyInput.value = co.body || '';
      sendWindowText.textContent = co.send_window || 'Tue 8:45 AM recipient local';
      const th = co.theme || 'stripe_rfc';
      syncThemeButtons(th);
      const pdfEmpty = document.getElementById('pdfEmptyCard');
      if (pdfEmpty) pdfEmpty.hidden = true;
      pdfFrame.hidden = false;

      if (STATE.staticExport) {{
        renderStaticSheetFallback(co, th);
        downloadPdfLink.removeAttribute('href');
      }} else {{
        const pdfUrl = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(th) + '&v=' + Date.now();
        pdfFrame.src = pdfUrl;
        downloadPdfLink.href = pdfUrl + '&download=1';
      }}
      renderQueue();
      updateMeters();
    }}

    async function saveCurrentDraft() {{
      const records = getActiveRecords();
      if (!records.length) return;
      const co = records[activeIdx];
      co.note = noteInput.value;
      co.to_email = toInput.value;
      co.subject = subjectInput.value;
      co.body = bodyInput.value;
      co.word_count = co.body.trim() ? co.body.trim().split(/\\s+/).filter(Boolean).length : 0;

      if (STATE.staticExport) {{
        saveStatus.textContent = 'Updated in browser preview';
        showToast('Saved preview edits for ' + co.domain);
        return;
      }}

      saveStatus.textContent = 'Saving...';
      const resp = await fetch('/api/draft/update', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }},
        body: JSON.stringify({{
          domain: co.domain,
          to_email: co.to_email,
          subject: co.subject,
          body: co.body,
          note: co.note,
          theme: co.theme || 'stripe_rfc'
        }})
      }});
      if (resp.ok) {{
        saveStatus.textContent = 'Saved';
        const pdfUrl = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(co.theme || 'stripe_rfc') + '&v=' + Date.now();
        pdfFrame.src = pdfUrl;
        downloadPdfLink.href = pdfUrl + '&download=1';
        showToast('Saved draft & refreshed PDF for ' + co.domain);
      }} else {{
        saveStatus.textContent = 'Save error';
        showToast('Could not save draft edits');
      }}
    }}

    async function setTheme(themeId) {{
      const records = getActiveRecords();
      if (!records.length) return;
      const co = records[activeIdx];
      co.theme = themeId;
      co.note = noteInput.value;
      syncThemeButtons(themeId);

      if (STATE.staticExport) {{
        renderStaticSheetFallback(co, themeId);
        showToast('Switched preview theme to ' + themeId);
        return;
      }}

      compileLatencyBadge.textContent = 'Compiling...';
      const resp = await fetch('/api/render-pdf', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }},
        body: JSON.stringify({{ domain: co.domain, theme: themeId, note: co.note }})
      }});
      if (resp.ok) {{
        const data = await resp.json();
        compileLatencyBadge.textContent = data.compile_ms + 'ms Typst';
        showToast('Compiled ' + themeId + ' in ' + data.compile_ms + 'ms');
      }}
      const pdfUrl = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(themeId) + '&v=' + Date.now();
      pdfFrame.src = pdfUrl;
      downloadPdfLink.href = pdfUrl + '&download=1';
    }}

    function cycleTheme() {{
      const records = getActiveRecords();
      if (!records.length) return;
      const cur = records[activeIdx].theme || 'stripe_rfc';
      const next = STATE.themes[(STATE.themes.indexOf(cur) + 1) % STATE.themes.length];
      setTheme(next);
    }}

    /* ── Route 3: [ PIPELINE ] Table Rendering & Inline Stage Updates ───── */
    async function updateCompanyStage(co, newStage) {{
      if (STATE.staticExport) {{
        co.stage = newStage;
        renderPipelineTable();
        renderQueue();
        showToast(co.domain + ' -> ' + newStage);
        return;
      }}
      const resp = await fetch('/api/stage/update', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }},
        body: JSON.stringify({{ domain: co.domain, stage: newStage }})
      }});
      if (resp.ok) {{
        co.stage = newStage;
        renderPipelineTable();
        renderQueue();
        showToast('Updated ' + co.domain + ' stage -> ' + newStage);
      }} else {{
        showToast('Stage update rejected');
      }}
    }}

    function renderPipelineTable() {{
      const tbody = document.getElementById('pipelineTableBody');
      const emptyEl = document.getElementById('pipelineEmptyState');
      const q = ((document.getElementById('pipelineSearchInput') || {{}}).value || '').trim().toLowerCase();
      if (!tbody) return;
      tbody.textContent = '';

      const records = getActiveRecords();
      const rows = records.filter((co) => {{
        const st = (co.stage || co.status || 'drafted').toLowerCase();
        if (pipelineStageFilter !== 'all' && st !== pipelineStageFilter) return false;
        if (!q) return true;
        return (
          (co.company_name || '').toLowerCase().includes(q) ||
          (co.domain || '').toLowerCase().includes(q) ||
          (co.founder_name || '').toLowerCase().includes(q) ||
          (co.to_email || '').toLowerCase().includes(q)
        );
      }});

      if (emptyEl) emptyEl.hidden = rows.length > 0;

      rows.forEach((co) => {{
        const tr = document.createElement('tr');

        const tdCo = document.createElement('td');
        const strong = document.createElement('div');
        strong.style.fontWeight = '700';
        strong.textContent = co.company_name;
        const subDom = document.createElement('div');
        subDom.className = 'mono';
        subDom.style.fontSize = '11.5px';
        subDom.style.color = 'var(--muted)';
        subDom.textContent = co.domain;
        tdCo.appendChild(strong);
        tdCo.appendChild(subDom);

        const tdWho = document.createElement('td');
        const fn = document.createElement('div');
        fn.textContent = co.founder_name || '-';
        const em = document.createElement('div');
        em.className = 'mono';
        em.style.fontSize = '11.5px';
        em.style.color = 'var(--muted)';
        em.textContent = co.to_email || 'needs contact';
        tdWho.appendChild(fn);
        tdWho.appendChild(em);

        const tdSig = document.createElement('td');
        tdSig.className = 'tabular';
        const sigBadge = document.createElement('span');
        sigBadge.className = 'badge badge-blue tabular';
        sigBadge.textContent = String(co.gh_signals || 0);
        tdSig.appendChild(sigBadge);

        const tdWords = document.createElement('td');
        tdWords.className = 'tabular';
        const wc = co.word_count || (co.body ? co.body.trim().split(/\\s+/).filter(Boolean).length : 0);
        tdWords.textContent = wc + 'w';

        const tdTheme = document.createElement('td');
        tdTheme.className = 'mono';
        tdTheme.style.fontSize = '12px';
        tdTheme.textContent = co.theme || 'stripe_rfc';

        const tdDate = document.createElement('td');
        tdDate.className = 'tabular';
        tdDate.style.fontSize = '12px';
        tdDate.style.color = 'var(--muted)';
        tdDate.textContent = co.updated_at || '-';

        const tdStage = document.createElement('td');
        if (co.status === 'drafted' || STATE.staticExport) {{
          const sel = document.createElement('select');
          sel.className = 'stage-select';
          sel.setAttribute('aria-label', 'Stage for ' + co.domain);
          (STATE.stages || ['drafted', 'sent', 'replied']).forEach((stName) => {{
            const opt = document.createElement('option');
            opt.value = stName;
            opt.textContent = stName;
            if ((co.stage || 'drafted') === stName) opt.selected = true;
            sel.appendChild(opt);
          }});
          sel.addEventListener('change', () => updateCompanyStage(co, sel.value));
          tdStage.appendChild(sel);
        }} else {{
          const stPill = document.createElement('span');
          stPill.className = 'badge badge-neutral';
          stPill.textContent = co.status || 'queued';
          tdStage.appendChild(stPill);
        }}

        const tdAct = document.createElement('td');
        const actWrap = document.createElement('div');
        actWrap.style.display = 'flex';
        actWrap.style.gap = '6px';
        actWrap.style.flexWrap = 'wrap';

        const editBtn = document.createElement('button');
        editBtn.type = 'button';
        editBtn.className = 'chip-btn';
        editBtn.textContent = 'Edit';
        editBtn.addEventListener('click', () => {{
          const origIdx = records.indexOf(co);
          if (origIdx >= 0) selectCompany(origIdx);
          setView('triage', true);
        }});
        actWrap.appendChild(editBtn);

        if (!STATE.staticExport) {{
          const pdfLink = document.createElement('a');
          pdfLink.className = 'chip-btn';
          pdfLink.style.textDecoration = 'none';
          pdfLink.href = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(co.theme || 'stripe_rfc') + '&download=1';
          pdfLink.setAttribute('download', '');
          pdfLink.textContent = 'PDF ↓';
          actWrap.appendChild(pdfLink);
        }}

        const gmLink = document.createElement('a');
        gmLink.className = 'chip-btn';
        gmLink.style.textDecoration = 'none';
        gmLink.href = buildComposeUrl(co.to_email, co.subject, co.body);
        gmLink.target = '_blank';
        gmLink.rel = 'noopener noreferrer';
        gmLink.textContent = 'Gmail ↗';
        actWrap.appendChild(gmLink);

        tdAct.appendChild(actWrap);

        tr.appendChild(tdCo);
        tr.appendChild(tdWho);
        tr.appendChild(tdSig);
        tr.appendChild(tdWords);
        tr.appendChild(tdTheme);
        tr.appendChild(tdDate);
        tr.appendChild(tdStage);
        tr.appendChild(tdAct);
        tbody.appendChild(tr);
      }});
    }}

    /* ── Route 4: [ SLOP CHECK ] Inspector (/api/check-slop + Offline Fallback) */
    function renderSlopFindings(findings, wordCount, scanMs) {{
      const listEl = document.getElementById('slopFindingsList');
      const badgeEl = document.getElementById('slopSummaryBadge');
      const statsEl = document.getElementById('slopStatsText');
      if (!listEl || !badgeEl || !statsEl) return;

      statsEl.textContent = wordCount + ' words · ' + scanMs + 'ms scan';
      listEl.textContent = '';

      if (!findings.length) {{
        badgeEl.className = 'badge badge-sage tabular';
        badgeEl.textContent = '0 findings · clean';
        const cleanCard = document.createElement('div');
        cleanCard.className = 'finding-card';
        const h = document.createElement('div');
        h.style.fontWeight = '700';
        h.textContent = 'No AI-slop patterns flagged.';
        const p = document.createElement('div');
        p.style.color = 'var(--muted)';
        p.style.fontSize = '13px';
        p.textContent = 'Checked 19 lexical, structural, and formatting rules (banned hype words, binary contrasts, throat-clearing openers, colon reveals, superficial -ing clauses, em-dash overuse, and decorative bolding).';
        cleanCard.appendChild(h);
        cleanCard.appendChild(p);
        listEl.appendChild(cleanCard);
        return;
      }}

      badgeEl.className = 'badge badge-red tabular';
      badgeEl.textContent = findings.length + (findings.length === 1 ? ' pattern flagged' : ' patterns flagged');

      findings.forEach((f) => {{
        const card = document.createElement('div');
        card.className = 'finding-card';

        const head = document.createElement('div');
        head.className = 'finding-head';
        const patBadge = document.createElement('span');
        patBadge.className = 'badge badge-red';
        patBadge.textContent = f.pattern;
        const lineSpan = document.createElement('span');
        lineSpan.className = 'mono tabular';
        lineSpan.style.fontSize = '11.5px';
        lineSpan.style.color = 'var(--muted)';
        lineSpan.textContent = 'Line ' + f.line_number + (f.matched ? ' · matched: "' + f.matched + '"' : '');
        head.appendChild(patBadge);
        head.appendChild(lineSpan);

        const quote = document.createElement('div');
        quote.className = 'finding-quote';
        quote.textContent = '"' + (f.quote || '') + '"';

        const fix = document.createElement('div');
        fix.className = 'finding-fix';
        fix.textContent = 'Fix: ' + (f.fix || '');

        card.appendChild(head);
        card.appendChild(quote);
        card.appendChild(fix);
        listEl.appendChild(card);
      }});
    }}

    function clientFallbackSlopScan(text) {{
      const t0 = performance.now();
      const findings = [];
      const lines = (text || '').split(/\\r?\\n/);
      let inFence = false;
      lines.forEach((rawLine, idx) => {{
        const trimmed = rawLine.trim();
        if (trimmed.startsWith('```') || trimmed.startsWith('~~~')) {{
          inFence = !inFence;
          return;
        }}
        if (inFence || !trimmed) return;
        const masked = normalizeForClientSlop(rawLine);
        for (const rule of SLOP_RULES) {{
          const m = masked.match(rule.rx);
          if (m) {{
            findings.push({{
              pattern: rule.pattern,
              line_number: idx + 1,
              quote: trimmed.slice(0, 160),
              matched: m[0].trim(),
              fix: rule.fix
            }});
          }}
        }}
        if (slopContext !== 'document' && (masked.includes('\\u2014') || /\\s\\u2013\\s/.test(masked))) {{
          findings.push({{
            pattern: 'em_dash_overuse',
            line_number: idx + 1,
            quote: trimmed.slice(0, 160),
            matched: 'em/en dash',
            fix: 'Use zero em/en dashes in short copy; replace with commas, periods, or hyphens.'
          }});
        }}
      }});
      const ms = (performance.now() - t0).toFixed(2);
      const words = text.trim() ? text.trim().split(/\\s+/).filter(Boolean).length : 0;
      renderSlopFindings(findings, words, ms);
    }}

    async function runSlopInspector() {{
      const input = document.getElementById('slopCheckInput');
      if (!input) return;
      const text = input.value || '';
      const words = text.trim() ? text.trim().split(/\\s+/).filter(Boolean).length : 0;
      if (!text.trim()) {{
        renderSlopFindings([], 0, '0.0');
        return;
      }}
      if (STATE.staticExport) {{
        clientFallbackSlopScan(text);
        return;
      }}
      try {{
        const resp = await fetch('/api/check-slop', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }},
          body: JSON.stringify({{ text: text, context: slopContext }})
        }});
        if (resp.ok) {{
          const data = await resp.json();
          renderSlopFindings(data.findings || [], data.word_count || words, data.scan_ms);
          return;
        }}
      }} catch (_) {{}}
      clientFallbackSlopScan(text);
    }}

    /* ── Wire Interactive Controls & Keyboard Shortcuts ─────────────────── */
    document.querySelectorAll('[data-nav-view]').forEach((el) => {{
      el.addEventListener('click', (ev) => {{
        ev.preventDefault();
        setView(el.getAttribute('data-nav-view'), true);
      }});
    }});
    document.querySelectorAll('[data-jump-view]').forEach((el) => {{
      el.addEventListener('click', () => setView(el.getAttribute('data-jump-view'), true));
    }});

    document.querySelectorAll('.mobile-pane-btn').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        const target = btn.getAttribute('data-mobile-pane');
        document.querySelectorAll('.mobile-pane-btn').forEach((b) => b.classList.toggle('active', b === btn));
        document.getElementById('triagePaneQueue').classList.toggle('mobile-active', target === 'queue');
        document.getElementById('triagePaneEditor').classList.toggle('mobile-active', target === 'editor');
        document.getElementById('triagePanePdf').classList.toggle('mobile-active', target === 'pdf');
      }});
    }});

    document.querySelectorAll('#queueFilterStrip .chip-btn').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        queueFilter = btn.getAttribute('data-qfilter') || 'all';
        document.querySelectorAll('#queueFilterStrip .chip-btn').forEach((b) => b.classList.toggle('active', b === btn));
        renderQueue();
      }});
    }});

    document.querySelectorAll('#pipelineStageFilters .chip-btn').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        pipelineStageFilter = btn.getAttribute('data-pstage') || 'all';
        document.querySelectorAll('#pipelineStageFilters .chip-btn').forEach((b) => b.classList.toggle('active', b === btn));
        renderPipelineTable();
      }});
    }});

    const pipelineSearch = document.getElementById('pipelineSearchInput');
    if (pipelineSearch) pipelineSearch.addEventListener('input', renderPipelineTable);

    document.querySelectorAll('.theme-tab').forEach((btn) => {{
      btn.addEventListener('click', () => setTheme(btn.getAttribute('data-theme-id')));
    }});
    [noteInput, toInput, subjectInput, bodyInput].forEach((el) => el.addEventListener('input', updateMeters));
    document.getElementById('saveBtn').addEventListener('click', saveCurrentDraft);

    document.getElementById('themeToggleBtn').addEventListener('click', () => {{
      applyTheme(isDarkActive() ? 'light' : 'dark', true);
    }});
    if (window.matchMedia) {{
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {{
        syncThemeLabel();
        paintAllCanvases();
      }});
    }}

    document.getElementById('shortcutsBtn').addEventListener('click', () => {{
      shortcutsModal.hidden = false;
    }});
    document.getElementById('closeShortcutsBtn').addEventListener('click', () => {{
      shortcutsModal.hidden = true;
    }});
    shortcutsModal.addEventListener('click', (ev) => {{
      if (ev.target === shortcutsModal) shortcutsModal.hidden = true;
    }});

    /* Signal Ring Hover, Click & Arrow Keys */
    const ringWrap = document.getElementById('signalRingWrap');
    if (ringWrap) {{
      ringWrap.addEventListener('pointermove', (ev) => {{
        const items = getSignalDataset();
        if (!items.length) return;
        const rect = ringWrap.getBoundingClientRect();
        const dx = (ev.clientX - rect.left) / rect.width - 0.5;
        const dy = (ev.clientY - rect.top) / rect.height - 0.5;
        const r = Math.hypot(dx, dy);
        if (r >= 0.18 && r <= 0.49) {{
          const n = Math.max(1, Math.min(items.length, 10));
          const idx = Math.min(n - 1, Math.max(0, Math.floor(((r - 0.18) / 0.31) * n)));
          if (idx !== focusedRingIdx) {{
            focusedRingIdx = idx;
            paintSignalRing();
          }}
        }}
      }});
      ringWrap.addEventListener('click', () => {{
        selectCompany(focusedRingIdx);
        setView('triage', true);
      }});
      ringWrap.addEventListener('keydown', (ev) => {{
        const items = getSignalDataset();
        if (!items.length) return;
        if (ev.key === 'ArrowRight' || ev.key === 'ArrowUp') {{
          ev.preventDefault();
          focusedRingIdx = (focusedRingIdx + 1) % items.length;
          paintSignalRing();
        }} else if (ev.key === 'ArrowLeft' || ev.key === 'ArrowDown') {{
          ev.preventDefault();
          focusedRingIdx = (focusedRingIdx - 1 + items.length) % items.length;
          paintSignalRing();
        }} else if (ev.key === 'Enter') {{
          ev.preventDefault();
          selectCompany(focusedRingIdx);
          setView('triage', true);
        }}
      }});
    }}

    const heroArt = document.getElementById('heroArtCanvas');
    if (heroArt && heroArt.parentElement) {{
      heroArt.parentElement.addEventListener('pointermove', (ev) => {{
        if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        const rect = heroArt.parentElement.getBoundingClientRect();
        heroPointer.x = Math.max(0.15, Math.min(0.85, (ev.clientX - rect.left) / rect.width));
        heroPointer.y = Math.max(0.15, Math.min(0.85, (ev.clientY - rect.top) / rect.height));
        paintBauhausCanvas(heroArt);
      }});
    }}

    const asciiPre = document.getElementById('asciiFooterMark');
    if (asciiPre) {{
      asciiPre.addEventListener('pointermove', (ev) => {{
        const rect = asciiPre.getBoundingClientRect();
        renderAsciiFooter((ev.clientX - rect.left) / Math.max(1, rect.width));
      }});
    }}

    /* Slop Check Inspector Controls */
    document.querySelectorAll('#slopContextGroup .chip-btn').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        slopContext = btn.getAttribute('data-sctx') || 'auto';
        document.querySelectorAll('#slopContextGroup .chip-btn').forEach((b) => b.classList.toggle('active', b === btn));
        runSlopInspector();
      }});
    }});
    document.getElementById('runSlopCheckBtn').addEventListener('click', runSlopInspector);
    document.getElementById('slopCheckInput').addEventListener('input', () => {{
      if (slopDebounce) clearTimeout(slopDebounce);
      slopDebounce = setTimeout(runSlopInspector, 120);
    }});
    document.getElementById('loadTriageDraftBtn').addEventListener('click', () => {{
      const txt = ((subjectInput.value || '') + '\\n\\n' + (bodyInput.value || '')).trim();
      document.getElementById('slopCheckInput').value = txt;
      runSlopInspector();
    }});
    document.getElementById('auditActiveInSlopBtn').addEventListener('click', () => {{
      const txt = ((subjectInput.value || '') + '\\n\\n' + (bodyInput.value || '')).trim();
      document.getElementById('slopCheckInput').value = txt;
      setView('slop', true);
      runSlopInspector();
    }});
    document.getElementById('loadBadSampleBtn').addEventListener('click', () => {{
      const badLines = [
        "Here's the thing: I am thrilled by what your team is building!",
        "This isn't just another queue \u2014 it's a cutting-edge paradigm shift, highlighting your focus on scale.",
        "The best part: we can leverage synergy to supercharge velocity."
      ];
      document.getElementById('slopCheckInput').value = badLines.join('\\n\\n');
      runSlopInspector();
    }});
    document.getElementById('clearSlopBtn').addEventListener('click', () => {{
      document.getElementById('slopCheckInput').value = '';
      renderSlopFindings([], 0, '0.0');
    }});

    /* Global Focus-Safe Keyboard Shortcuts */
    document.addEventListener('keydown', (ev) => {{
      const tag = (ev.target && ev.target.tagName) || '';
      const isEditing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (ev.target && ev.target.isContentEditable);
      if (ev.key === 'Escape') {{
        if (!shortcutsModal.hidden) {{
          shortcutsModal.hidden = true;
          return;
        }}
        if (isEditing) {{
          ev.target.blur();
          return;
        }}
      }}
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's') {{
        ev.preventDefault();
        saveCurrentDraft();
        return;
      }}
      if (isEditing || ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (ev.key === '1') setView('overview', true);
      else if (ev.key === '2') setView('triage', true);
      else if (ev.key === '3') setView('pipeline', true);
      else if (ev.key === '4') setView('slop', true);
      else if (ev.key === 'j') selectCompany(activeIdx + 1);
      else if (ev.key === 'k') selectCompany(activeIdx - 1);
      else if (ev.key === 't') cycleTheme();
      else if (ev.key === 's') saveCurrentDraft();
      else if (ev.key === 'o') window.open(openComposeBtn.href, '_blank', 'noopener,noreferrer');
      else if (ev.key === 'e') {{
        ev.preventDefault();
        setView('triage', true);
        bodyInput.focus();
      }}
      else if (ev.key === '?') {{
        ev.preventDefault();
        shortcutsModal.hidden = !shortcutsModal.hidden;
      }}
    }});

    /* Initial Boot */
    renderAsciiFooter(0.25);
    paintAllCanvases();
    renderSlopFindings([], 0, '0.0');
    setView(activeView, false);
    if (getActiveRecords().length) {{
      selectCompany(0);
    }} else {{
      pdfFrame.hidden = true;
      const pdfEmpty = document.getElementById('pdfEmptyCard');
      if (pdfEmpty) pdfEmpty.hidden = false;
      renderQueue();
      updateMeters();
    }}
    renderPipelineTable();
  </script>
</body>
</html>
"""


def export_showcase_site(
    output_dir: Optional[Path] = None,
    *,
    companies: Optional[list[dict[str, Any]]] = None,
) -> Path:
    """Export the standalone `tilo.so`-styled interactive showcase (`docs/site/index.html` + SIL OFL `.woff2` fonts)."""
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
            "/slop-check": "slop",
            "/slop": "slop",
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

        if parsed.path == "/api/check-slop":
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
            findings = detect_slop(raw_text, context=ctx)  # type: ignore[arg-type]
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            words = len(raw_text.split()) if raw_text.strip() else 0
            self._send_json(
                200,
                {
                    "status": "ok",
                    "clean": len(findings) == 0,
                    "finding_count": len(findings),
                    "word_count": words,
                    "scan_ms": elapsed_ms,
                    "findings": [f.to_dict() for f in findings],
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
