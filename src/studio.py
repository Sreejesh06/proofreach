"""Zero-build localhost 3-pane triage Studio (`127.0.0.1:7842` ONLY, DNS-rebinding & CSRF hardened)."""

from __future__ import annotations

import hmac
import html
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, unquote, urlparse

from src.compose import academic_email_advisory, build_gmail_compose_url, recommend_send_window
from src.config import ROOT, Settings, get_settings
from src.db import Database
from src.intelligence.extractor import CompanyProfile
from src.pdf_renderer import THEMES, build_typst_payload, render_teardown_pdf, select_theme
from src.playbooks import validate_playbook_draft
from src.profile import PROFILE_PATH, Profile, ProfileError, load_profile
from src.research import CompanyResearch, SLOP_PATTERNS
from src.slop_guard import CLIENT_SLOP_RULES
from src.utils import strip_markdown

log = logging.getLogger(__name__)

_SAFE_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
_EMAIL_ADDR_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MAX_POST_BYTES = 262_144  # 256 KB ceiling on JSON POST bodies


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


def _collect_studio_companies(db: Database, settings: Settings, profile: Optional[Profile]) -> list[dict[str, Any]]:
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM companies WHERE status IN ('drafted', 'queued', 'skipped') "
            "ORDER BY CASE status WHEN 'drafted' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END, updated_at DESC LIMIT 60"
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
        subject = str(d.get("draft_subject") or rj.get("email_subject") or f"Engineering note - {co_name}")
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

        signals = list(rj.get("realtime_signals") or [])
        gh_count = sum(1 for s in signals if "github" in s.lower() or "#" in s)
        has_hn = any("hn" in s.lower() or "hacker news" in s.lower() for s in signals)

        window = recommend_send_window(settings.prefer_regions, dom)
        compose_url = build_gmail_compose_url(to_email, subject, body)

        items.append(
            {
                "domain": dom,
                "company_name": co_name,
                "founder_name": str(d.get("founder_name") or ""),
                "to_email": to_email,
                "stage": str(d.get("stage") or d.get("status") or "drafted"),
                "mode": mode,
                "theme": theme,
                "note": note,
                "subject": subject,
                "body": body,
                "gh_signals": gh_count or (len(rj.get("flaws_and_gaps") or []) if rj else 0),
                "has_hn": has_hn,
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
            stack_and_architecture=_clean_items("stack_and_architecture", ["Modern web & API stack"], 1),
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
                    f"Which reliability or velocity bottleneck on {co_name}'s roadmap is sharpest right now?",
                    "How are integration regressions caught in CI before deploy today?",
                    "What would make an incoming engineer an immediate multiplier in Week 2?",
                ],
                3,
            ),
            email_format_archetype="repo_issue_teardown",
            alignment_rationale="Direct systems match.",
            email_subject=f"{co_name} architecture note",
            email_body=(
                f"Hi {first.strip() or co_name},\n\n"
                f"Studied {co_name}'s public workflows on {domain} and wrote up a concise 1-page engineering "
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
) -> str:
    state_json = _safe_json_for_script(
        {
            "companies": companies,
            "slopPatterns": list(SLOP_PATTERNS),
            "slopRules": CLIENT_SLOP_RULES,
            "themes": list(THEMES),
        }
    )
    esc_csrf = html.escape(csrf_token, quote=True)
    esc_voice = html.escape(voice_label, quote=True)
    esc_edu = html.escape(edu_warning, quote=True)
    edu_banner = (
        f'<div class="edu-banner">⚠ {esc_edu}</div>'
        if edu_warning
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="csrf-token" content="{esc_csrf}" />
  <title>proofreach studio · 127.0.0.1:{bound_port}</title>
  <style>
    :root, [data-theme="dark"] {{
      --pr-bg-canvas: #09090B;
      --pr-bg-surface: #111113;
      --pr-bg-elevated: #18181B;
      --pr-bg-muted: #202024;
      --pr-border-subtle: #1F1F23;
      --pr-border-base: #27272A;
      --pr-border-strong: #3F3F46;
      --pr-ink-primary: #FAFAFA;
      --pr-ink-secondary: #A1A1AA;
      --pr-ink-muted: #71717A;
      --pr-cobalt: #2563EB;
      --pr-cobalt-hover: #1D4ED8;
      --pr-cobalt-fg: #60A5FA;
      --pr-cobalt-tint: rgba(37, 99, 235, 0.14);
      --pr-emerald: #059669;
      --pr-emerald-fg: #34D399;
      --pr-emerald-tint: rgba(5, 150, 105, 0.16);
      --pr-amber: #D97706;
      --pr-amber-fg: #FBBF24;
      --pr-amber-tint: rgba(217, 119, 6, 0.15);
      --pr-rose: #E11D48;
      --pr-rose-fg: #FB7185;
      --pr-rose-tint: rgba(225, 29, 72, 0.15);
      --pr-font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Segoe UI", sans-serif;
      --pr-font-mono: "JetBrains Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, "DejaVu Sans Mono", monospace;
      --pr-radius-sm: 4px;
      --pr-radius-md: 6px;
    }}
    [data-theme="light"] {{
      --pr-bg-canvas: #FAFAFA;
      --pr-bg-surface: #FFFFFF;
      --pr-bg-elevated: #F4F4F5;
      --pr-bg-muted: #E4E4E7;
      --pr-border-subtle: #F4F4F5;
      --pr-border-base: #E4E4E7;
      --pr-border-strong: #D4D4D8;
      --pr-ink-primary: #09090B;
      --pr-ink-secondary: #3F3F46;
      --pr-ink-muted: #71717A;
      --pr-cobalt-fg: #1D4ED8;
      --pr-cobalt-tint: #EFF6FF;
      --pr-emerald-fg: #065F46;
      --pr-emerald-tint: #ECFDF5;
      --pr-amber-fg: #92400E;
      --pr-amber-tint: #FFFBEB;
      --pr-rose-fg: #9F1239;
      --pr-rose-tint: #FFF1F2;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0; padding: 0; height: 100%;
      background: var(--pr-bg-canvas);
      color: var(--pr-ink-primary);
      font-family: var(--pr-font-sans);
      font-size: 13.5px; line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }}
    .tabular, .mono, kbd, .pill {{
      font-family: var(--pr-font-mono);
      font-variant-numeric: tabular-nums lining-nums;
    }}
    .studio-shell {{
      display: grid;
      grid-template-rows: 44px auto 1fr 30px;
      height: 100vh;
      overflow: hidden;
    }}
    .topbar {{
      display: flex; align-items: center; justify-content: space-between;
      padding: 0 14px;
      background: var(--pr-bg-canvas);
      border-bottom: 1px solid var(--pr-border-base);
    }}
    .brand {{
      display: flex; align-items: center; gap: 8px;
      font-family: var(--pr-font-mono); font-weight: 600; font-size: 13px;
    }}
    .live-dot {{
      width: 8px; height: 8px; border-radius: 50%; background: #10B981;
    }}
    .topbar-right {{ display: flex; align-items: center; gap: 8px; }}
    .edu-banner {{
      padding: 6px 14px; font-size: 12px;
      background: var(--pr-amber-tint); color: var(--pr-amber-fg);
      border-bottom: 1px solid var(--pr-border-base);
    }}
    .studio-main {{
      display: grid;
      grid-template-columns: 280px minmax(420px, 1fr) 440px;
      overflow: hidden;
      min-height: 0;
    }}
    .pane {{
      background: var(--pr-bg-surface);
      border-right: 1px solid var(--pr-border-base);
      display: flex; flex-direction: column; min-height: 0;
    }}
    .pane:last-child {{ border-right: none; }}
    .pane-header {{
      display: flex; align-items: center; justify-content: space-between;
      padding: 10px 14px;
      border-bottom: 1px solid var(--pr-border-base);
      font-family: var(--pr-font-mono);
      font-size: 11px; font-weight: 600; letter-spacing: 0.06em;
      text-transform: uppercase; color: var(--pr-ink-muted);
    }}
    .queue-list {{ overflow-y: auto; flex: 1; }}
    .queue-row {{
      padding: 10px 14px; cursor: pointer;
      border-bottom: 1px solid var(--pr-border-subtle);
      border-left: 2px solid transparent;
    }}
    .queue-row:hover {{ background: var(--pr-bg-elevated); }}
    .queue-row.active {{
      background: var(--pr-bg-elevated);
      border-left-color: var(--pr-cobalt);
    }}
    .queue-title {{
      display: flex; justify-content: space-between; align-items: baseline;
      font-weight: 600; font-size: 13.5px; margin-bottom: 4px;
    }}
    .queue-domain {{ font-size: 11.5px; color: var(--pr-ink-muted); font-family: var(--pr-font-mono); }}
    .badge-row {{ display: flex; gap: 5px; flex-wrap: wrap; }}
    .pill {{
      display: inline-flex; align-items: center; gap: 5px;
      padding: 2px 8px; border-radius: var(--pr-radius-sm);
      font-size: 11px; font-weight: 500; line-height: 16px; white-space: nowrap;
    }}
    .pill-cobalt {{ background: var(--pr-cobalt-tint); color: var(--pr-cobalt-fg); }}
    .pill-emerald {{ background: var(--pr-emerald-tint); color: var(--pr-emerald-fg); }}
    .pill-amber {{ background: var(--pr-amber-tint); color: var(--pr-amber-fg); }}
    .pill-rose {{ background: var(--pr-rose-tint); color: var(--pr-rose-fg); }}
    .editor-scroll {{
      padding: 14px 16px; overflow-y: auto; flex: 1;
      display: flex; flex-direction: column; gap: 10px;
    }}
    label.field-lbl {{
      display: block; font-size: 11.5px; font-weight: 600;
      color: var(--pr-ink-secondary); margin-bottom: 4px;
    }}
    input.pr-input, textarea.pr-textarea {{
      width: 100%; background: var(--pr-bg-elevated);
      color: var(--pr-ink-primary);
      border: 1px solid var(--pr-border-base);
      border-radius: var(--pr-radius-md);
      padding: 8px 10px; font-family: var(--pr-font-sans); font-size: 13px;
    }}
    textarea.pr-textarea {{
      font-family: var(--pr-font-mono); font-size: 13px; line-height: 1.55;
      min-height: 220px; resize: vertical; flex: 1;
    }}
    input.pr-input:focus, textarea.pr-textarea:focus {{
      outline: none; border-color: var(--pr-cobalt);
    }}
    .meter-bar {{
      display: flex; align-items: center; justify-content: space-between;
      gap: 8px; flex-wrap: wrap; padding-top: 4px;
    }}
    .preview-wrap {{
      padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0;
    }}
    .theme-tabs {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px;
      background: var(--pr-bg-elevated); padding: 3px; border-radius: var(--pr-radius-md);
      border: 1px solid var(--pr-border-base);
    }}
    .theme-tab {{
      background: transparent; border: none; color: var(--pr-ink-secondary);
      padding: 5px 6px; font-size: 11px; font-family: var(--pr-font-mono);
      border-radius: var(--pr-radius-sm); cursor: pointer;
    }}
    .theme-tab.active {{
      background: var(--pr-bg-surface); color: var(--pr-ink-primary);
      border: 1px solid var(--pr-border-strong); font-weight: 600;
    }}
    .pdf-frame {{
      flex: 1; width: 100%; min-height: 260px;
      border: 1px solid var(--pr-border-base); border-radius: var(--pr-radius-md);
      background: #FFFFFF;
    }}
    .btn-primary {{
      display: inline-flex; align-items: center; justify-content: center; gap: 6px;
      width: 100%; padding: 9px 14px;
      background: var(--pr-cobalt); color: #FFFFFF;
      border: 1px solid var(--pr-cobalt); border-radius: var(--pr-radius-md);
      font-weight: 600; font-size: 13px; text-decoration: none; cursor: pointer;
    }}
    .btn-primary:hover {{ background: var(--pr-cobalt-hover); }}
    .btn-secondary {{
      background: var(--pr-bg-elevated); color: var(--pr-ink-primary);
      border: 1px solid var(--pr-border-strong); border-radius: var(--pr-radius-md);
      padding: 6px 12px; font-size: 12px; font-weight: 500; cursor: pointer;
    }}
    .footer-bar {{
      display: flex; align-items: center; justify-content: space-between;
      padding: 0 14px; background: var(--pr-bg-canvas);
      border-top: 1px solid var(--pr-border-base);
      font-size: 11.5px; color: var(--pr-ink-muted);
    }}
    kbd {{
      display: inline-block; padding: 1px 5px; font-size: 10.5px;
      border-radius: 3px; background: var(--pr-bg-muted);
      border: 1px solid var(--pr-border-strong); color: var(--pr-ink-secondary);
    }}
    .empty-state {{
      padding: 28px 18px; color: var(--pr-ink-secondary); font-size: 13px; line-height: 1.6;
    }}
  </style>
</head>
<body>
  <div class="studio-shell">
    <header class="topbar">
      <div class="brand">
        <span class="live-dot"></span>
        <span>proofreach studio</span>
        <span class="pill pill-emerald">Draft-Only Guardrail Active</span>
      </div>
      <div class="topbar-right">
        <span class="pill pill-cobalt tabular">{drafts_today}/{max_daily} today</span>
        <span class="pill pill-emerald">Voice: {esc_voice}</span>
        <button id="themeToggleBtn" type="button" class="btn-secondary">Light / Dark</button>
        <span class="mono" style="font-size:11.5px;color:var(--pr-ink-muted);">127.0.0.1:{bound_port}</span>
      </div>
    </header>
    {edu_banner}
    <main class="studio-main">
      <section class="pane" aria-label="Startup Queue">
        <div class="pane-header">
          <span id="queueHeaderCount">STARTUP QUEUE ({len(companies)})</span>
          <span><kbd>j</kbd> <kbd>k</kbd></span>
        </div>
        <div id="queueContainer" class="queue-list"></div>
      </section>

      <section class="pane" aria-label="Draft Editor">
        <div class="pane-header">
          <span>DRAFT EDITOR</span>
          <span><kbd>e</kbd> edit · <kbd>Esc</kbd> blur</span>
        </div>
        <div class="editor-scroll">
          <div>
            <label class="field-lbl" for="noteInput">Your 1-line note (what you noticed in their product, docs, or repo)</label>
            <input id="noteInput" class="pr-input" type="text" placeholder="e.g. reproduced retry race in python sdk issue 142 on macOS" />
          </div>
          <div style="display:grid;grid-template-columns:1fr 1.4fr;gap:8px;">
            <div>
              <label class="field-lbl" for="toInput">Recipient</label>
              <input id="toInput" class="pr-input mono" type="email" placeholder="founder@startup.com" />
            </div>
            <div>
              <label class="field-lbl" for="subjectInput">Subject</label>
              <input id="subjectInput" class="pr-input" type="text" placeholder="Short, concrete technical subject" />
            </div>
          </div>
          <div style="display:flex;flex-direction:column;flex:1;">
            <label class="field-lbl" for="bodyInput">Touch #1 Plain-Text Body (70-95 words)</label>
            <textarea id="bodyInput" class="pr-textarea"></textarea>
          </div>
          <div id="densityHint" style="font-size:11.5px;color:var(--pr-amber-fg);display:none;">
            Long paragraph (>280 chars): add a blank line so it skims cleanly on a phone.
          </div>
          <div id="slopFixHint" style="font-size:11.5px;color:var(--pr-rose-fg);display:none;"></div>
          <div class="meter-bar">
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <span id="wordMeterBadge" class="pill pill-emerald tabular">0w</span>
              <span id="slopMeterBadge" class="pill pill-emerald">0 slop patterns flagged</span>
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
              <span id="saveStatus" class="mono" style="font-size:11.5px;color:var(--pr-ink-muted);"></span>
              <button id="saveBtn" type="button" class="btn-secondary">Save Edits</button>
            </div>
          </div>
        </div>
      </section>

      <section class="pane" aria-label="Teardown RFC Preview">
        <div class="pane-header">
          <span>TEARDOWN RFC PREVIEW</span>
          <span><kbd>t</kbd> cycle theme</span>
        </div>
        <div class="preview-wrap">
          <div class="theme-tabs" id="themeTabs">
            <button type="button" class="theme-tab" data-theme-id="stripe_rfc">Stripe RFC</button>
            <button type="button" class="theme-tab" data-theme-id="linear_minimal">Linear</button>
            <button type="button" class="theme-tab" data-theme-id="academic_systems">Academic</button>
            <button type="button" class="theme-tab" data-theme-id="arch_matrix">Matrix</button>
          </div>
          <iframe id="pdfFrame" class="pdf-frame" title="Typst Teardown PDF Preview"></iframe>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;color:var(--pr-ink-secondary);">
            <span id="sendWindowText">Best send window: Tue 8:45 AM PST</span>
            <span id="compileLatencyBadge" class="mono" style="color:var(--pr-ink-muted);">~80ms Typst</span>
          </div>
          <a id="openComposeBtn" class="btn-primary" href="https://mail.google.com/mail/?view=cm&amp;fs=1" target="_blank" rel="noopener noreferrer">
            Open in Gmail Compose ↗ [o]
          </a>
          <div style="display:flex;justify-content:space-between;font-size:11.5px;color:var(--pr-ink-muted);">
            <a id="downloadPdfLink" href="#" download style="color:var(--pr-cobalt-fg);text-decoration:none;">Download PDF ↓</a>
            <span>Never auto-sends mail</span>
          </div>
        </div>
      </section>
    </main>

    <footer class="footer-bar">
      <span>Shortcuts: <kbd>j</kbd>/<kbd>k</kbd> Navigate queue · <kbd>e</kbd> Edit draft (<kbd>Esc</kbd> blur) · <kbd>t</kbd> Cycle PDF theme · <kbd>o</kbd> Open Gmail Compose</span>
      <span class="mono">Sandboxed Typst · Loopback Only</span>
    </footer>
  </div>

  <script nonce="{csp_nonce}">
    const STATE = {state_json};
    const CSRF = document.querySelector('meta[name="csrf-token"]').getAttribute('content');
    const SLOP_RULES = (STATE.slopRules || []).map((r) => ({{
      pattern: r.pattern,
      rx: new RegExp(r.regex, r.flags === undefined ? 'i' : r.flags),
      fix: r.fix
    }}));
    let activeIdx = 0;

    const queueContainer = document.getElementById('queueContainer');
    const noteInput = document.getElementById('noteInput');
    const toInput = document.getElementById('toInput');
    const subjectInput = document.getElementById('subjectInput');
    const bodyInput = document.getElementById('bodyInput');
    const wordMeterBadge = document.getElementById('wordMeterBadge');
    const slopMeterBadge = document.getElementById('slopMeterBadge');
    const slopFixHint = document.getElementById('slopFixHint');
    const densityHint = document.getElementById('densityHint');
    const sendWindowText = document.getElementById('sendWindowText');
    const compileLatencyBadge = document.getElementById('compileLatencyBadge');
    const openComposeBtn = document.getElementById('openComposeBtn');
    const downloadPdfLink = document.getElementById('downloadPdfLink');
    const pdfFrame = document.getElementById('pdfFrame');
    const saveStatus = document.getElementById('saveStatus');

    function buildComposeUrl(to, su, body) {{
      const enc = (v) => encodeURIComponent(v || '');
      return 'https://mail.google.com/mail/?view=cm&fs=1&to=' + enc(to) + '&su=' + enc(su) + '&body=' + enc(body);
    }}

    function updateMeters() {{
      const body = bodyInput.value || '';
      const subj = subjectInput.value || '';
      const words = body.trim() ? body.trim().split(/\\s+/).filter(Boolean).length : 0;

      wordMeterBadge.className = 'pill tabular ';
      if (words < 35) {{
        wordMeterBadge.className += 'pill-amber';
        wordMeterBadge.textContent = words + 'w · too short (aim for 70-95w)';
      }} else if (words < 70) {{
        wordMeterBadge.className += 'pill-cobalt';
        wordMeterBadge.textContent = words + 'w · short read';
      }} else if (words <= 95) {{
        wordMeterBadge.className += 'pill-emerald';
        wordMeterBadge.textContent = words + 'w · fits one phone screen';
      }} else if (words <= 115) {{
        wordMeterBadge.className += 'pill-amber';
        wordMeterBadge.textContent = words + 'w · slightly long (aim <=95w)';
      }} else {{
        wordMeterBadge.className += 'pill-rose';
        wordMeterBadge.textContent = words + 'w · trim ' + (words - 95) + 'w for mobile';
      }}

      const combined = (subj + '\\n' + body)
        .slice(0, 4096)
        .replace(/https?:\\/\\/\\S+/gi, ' url ')
        .replace(/(?<![a-z0-9.-])(?:[a-z0-9-]{1,38}\\.){1,3}(?:com|io|dev|ai|xyz|so|app|co|org|net|sh|me|edu|in|uk|tech|cloud|gg)\\b(?:\\/[A-Za-z0-9_./~%+-]{1,120})?/gi, ' url ')
        .replace(/[\\u2018\\u2019]/g, "'");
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
      if (!hitPattern && /[\\u2014\\u2013]/.test(combined)) {{
        hitPattern = 'em_dash_overuse';
        hitText = '—';
        hitFix = 'Use zero em/en dashes in short emails; use commas, periods, or hyphens.';
      }}

      if (hitPattern) {{
        slopMeterBadge.className = 'pill pill-rose';
        slopMeterBadge.textContent = hitPattern + ': "' + hitText + '"';
        slopFixHint.textContent = hitPattern + ': "' + hitText + '" -> ' + hitFix;
        slopFixHint.style.display = 'block';
      }} else {{
        slopMeterBadge.className = 'pill pill-emerald';
        slopMeterBadge.textContent = '0 slop patterns flagged';
        slopFixHint.textContent = '';
        slopFixHint.style.display = 'none';
      }}

      const paras = body.split(/\\n\\s*\\n/);
      densityHint.style.display = paras.some((p) => p.trim().length > 280) ? 'block' : 'none';
      openComposeBtn.href = buildComposeUrl(toInput.value.trim(), subj.trim(), body);
    }}

    function renderQueue() {{
      queueContainer.textContent = '';
      if (!STATE.companies.length) {{
        const empty = document.createElement('div');
        empty.className = 'empty-state';
        empty.textContent = 'No researched startups yet. Run: python main.py research https://useshiplog.com --note "your observation"';
        queueContainer.appendChild(empty);
        return;
      }}
      STATE.companies.forEach((co, idx) => {{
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
          b1.className = 'pill pill-cobalt tabular';
          b1.textContent = co.gh_signals + ' GH Signals';
          badges.appendChild(b1);
        }}
        if (co.has_hn) {{
          const b2 = document.createElement('span');
          b2.className = 'pill pill-amber';
          b2.textContent = 'HN';
          badges.appendChild(b2);
        }}
        const b3 = document.createElement('span');
        b3.className = 'pill pill-emerald';
        b3.textContent = co.stage;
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

    function selectCompany(idx) {{
      if (!STATE.companies.length) return;
      activeIdx = (idx + STATE.companies.length) % STATE.companies.length;
      const co = STATE.companies[activeIdx];
      noteInput.value = co.note || '';
      toInput.value = co.to_email || '';
      subjectInput.value = co.subject || '';
      bodyInput.value = co.body || '';
      sendWindowText.textContent = co.send_window || '';
      syncThemeButtons(co.theme || 'stripe_rfc');
      const pdfUrl = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(co.theme || 'stripe_rfc') + '&v=' + Date.now();
      pdfFrame.src = pdfUrl;
      downloadPdfLink.href = pdfUrl + '&download=1';
      renderQueue();
      updateMeters();
    }}

    async function saveCurrentDraft() {{
      if (!STATE.companies.length) return;
      const co = STATE.companies[activeIdx];
      co.note = noteInput.value;
      co.to_email = toInput.value;
      co.subject = subjectInput.value;
      co.body = bodyInput.value;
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
          theme: co.theme
        }})
      }});
      if (resp.ok) {{
        saveStatus.textContent = 'Saved ✓';
        const pdfUrl = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(co.theme || 'stripe_rfc') + '&v=' + Date.now();
        pdfFrame.src = pdfUrl;
        downloadPdfLink.href = pdfUrl + '&download=1';
      }} else {{
        saveStatus.textContent = 'Save error';
      }}
    }}

    async function setTheme(themeId) {{
      if (!STATE.companies.length) return;
      const co = STATE.companies[activeIdx];
      co.theme = themeId;
      co.note = noteInput.value;
      syncThemeButtons(themeId);
      compileLatencyBadge.textContent = 'Compiling...';
      const resp = await fetch('/api/render-pdf', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }},
        body: JSON.stringify({{ domain: co.domain, theme: themeId, note: co.note }})
      }});
      if (resp.ok) {{
        const data = await resp.json();
        compileLatencyBadge.textContent = 'Compiled in ' + data.compile_ms + 'ms';
      }}
      const pdfUrl = '/api/pdf/' + encodeURIComponent(co.domain) + '?theme=' + encodeURIComponent(themeId) + '&v=' + Date.now();
      pdfFrame.src = pdfUrl;
      downloadPdfLink.href = pdfUrl + '&download=1';
    }}

    function cycleTheme() {{
      if (!STATE.companies.length) return;
      const cur = STATE.companies[activeIdx].theme || 'stripe_rfc';
      const next = STATE.themes[(STATE.themes.indexOf(cur) + 1) % STATE.themes.length];
      setTheme(next);
    }}

    document.querySelectorAll('.theme-tab').forEach((btn) => {{
      btn.addEventListener('click', () => setTheme(btn.getAttribute('data-theme-id')));
    }});
    [noteInput, toInput, subjectInput, bodyInput].forEach((el) => el.addEventListener('input', updateMeters));
    document.getElementById('saveBtn').addEventListener('click', saveCurrentDraft);
    document.getElementById('themeToggleBtn').addEventListener('click', () => {{
      const root = document.documentElement;
      root.setAttribute('data-theme', root.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
    }});

    document.addEventListener('keydown', (ev) => {{
      const tag = (ev.target && ev.target.tagName) || '';
      const isEditing = tag === 'INPUT' || tag === 'TEXTAREA' || (ev.target && ev.target.isContentEditable);
      if (ev.key === 'Escape' && isEditing) {{
        ev.target.blur();
        return;
      }}
      if (isEditing || ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (ev.key === 'j') selectCompany(activeIdx + 1);
      else if (ev.key === 'k') selectCompany(activeIdx - 1);
      else if (ev.key === 't') cycleTheme();
      else if (ev.key === 'o') window.open(openComposeBtn.href, '_blank', 'noopener,noreferrer');
      else if (ev.key === 'e') {{ ev.preventDefault(); bodyInput.focus(); }}
    }});

    if (STATE.companies.length) {{
      selectCompany(0);
    }} else {{
      renderQueue();
      updateMeters();
    }}
  </script>
</body>
</html>
"""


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

    def _send_security_headers(self, nonce: str = "") -> None:
        script_policy = f"'self' 'nonce-{nonce}'" if nonce else "'none'"
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src {script_policy}; "
            "frame-src 'self'; img-src 'self' data:; object-src 'self'; base-uri 'self'",
        )
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")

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

        if path == "/":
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
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(doc)))
            self._send_security_headers(nonce=nonce)
            self.end_headers()
            self.wfile.write(doc)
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
            qs = parse_qs(parsed.query)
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
