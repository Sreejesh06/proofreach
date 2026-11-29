#!/usr/bin/env python3
"""
Programmatic 1920x1080 60fps product motion renderer for proofreach.

Synthesizes Remotion / Emil Kowalski cubic-bezier & overdamped spring physics
with floating-point SVG frame generation -> parallel `rsvg-convert` Cairo
rasterization -> `ffmpeg` H.264 60fps MP4 + 2-pass Lanczos palette GIF.

4 Crisp Scenes (18.0s @ 60fps = 1,080 frames):
  - Scene 1 (0.0s - 4.2s): `$ proofreach init --resume sreejesh_cv.pdf --github Sreejesh06`
      -> instant verified profile card (643+ OSS PRs, 5 Shipped Systems, 0 API Keys via MCP)
  - Scene 2 (4.2s - 9.0s): `$ proofreach research https://mydatavalue.com --mode internship`
      -> live signal radar locking onto GitHub issues (0 open PRs), /docs, HN & quick-fix
  - Scene 3 (9.0s - 14.0s): Smooth perceptual-scale zoom reveal of compiled Typst RFC PDFs
      cycling `Stripe RFC` -> `Linear Minimal` -> `Arch Matrix` in 78ms
  - Scene 4 (14.0s - 18.0s): `proofreach studio` green anti-slop guardrail check
      (`86 words · 0 slop · Draft-Only Guardrail Active`) -> `[Open in Gmail Compose ↗]`
      + closing `github.com/Sreejesh06/proofreach` title card.
"""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ProcessPoolExecutor
import html
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

WIDTH = 1920
HEIGHT = 1080

FONT_SANS = "'Inter', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', 'Segoe UI', Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'JetBrainsMono Nerd Font Mono', ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace"


# ---------------------------------------------------------------------------
# Frame-deterministic Easing & Spring Physics (Remotion / Emil Kowalski curves)
# ---------------------------------------------------------------------------

def clamp01(x: float) -> float:
    return 0.0 if x <= 0.0 else (1.0 if x >= 1.0 else x)


def solve_cubic_bezier(p1x: float, p1y: float, p2x: float, p2y: float, x: float) -> float:
    """Exact Newton-Raphson solver for CSS cubic-bezier(p1x, p1y, p2x, p2y)."""
    x = clamp01(x)
    if x in (0.0, 1.0):
        return x

    cx = 3.0 * p1x
    bx = 3.0 * (p2x - p1x) - cx
    ax = 1.0 - cx - bx

    cy = 3.0 * p1y
    by = 3.0 * (p2y - p1y) - cy
    ay = 1.0 - cy - by

    def sample_x(t_val: float) -> float:
        return ((ax * t_val + bx) * t_val + cx) * t_val

    def sample_dx(t_val: float) -> float:
        return (3.0 * ax * t_val + 2.0 * bx) * t_val + cx

    def sample_y(t_val: float) -> float:
        return ((ay * t_val + by) * t_val + cy) * t_val

    t_est = x
    for _ in range(8):
        err = sample_x(t_est) - x
        if abs(err) < 1e-6:
            break
        dx = sample_dx(t_est)
        if abs(dx) < 1e-6:
            break
        t_est = clamp01(t_est - err / dx)

    return clamp01(sample_y(t_est))


def ease_ui_out(t: float) -> float:
    """Emil Kowalski strong UI ease-out: cubic-bezier(0.23, 1, 0.32, 1)."""
    return solve_cubic_bezier(0.23, 1.0, 0.32, 1.0, t)


def ease_expo_out(t: float) -> float:
    """Remotion snappy entrance curve: cubic-bezier(0.16, 1, 0.3, 1)."""
    return solve_cubic_bezier(0.16, 1.0, 0.3, 1.0, t)


def ease_sheet_glide(t: float) -> float:
    """Linear/iOS sheet glide: cubic-bezier(0.32, 0.72, 0, 1)."""
    return solve_cubic_bezier(0.32, 0.72, 0.0, 1.0, t)


def spring_critically_damped(t: float, omega: float = 11.0) -> float:
    """Overdamped / critically damped spring (damping >= 200, zero cartoon bounce)."""
    t = clamp01(t)
    raw = 1.0 - (1.0 + omega * t) * math.exp(-omega * t)
    end = 1.0 - (1.0 + omega) * math.exp(-omega)
    return clamp01(raw / end)


def interp(t: float, t0: float, t1: float, v0: float, v1: float, ease_fn=ease_ui_out) -> float:
    if t1 <= t0:
        return v1
    p = clamp01((t - t0) / (t1 - t0))
    e = ease_fn(p)
    return v0 + (v1 - v0) * e


def perceptual_scale(t: float, t0: float, t1: float, s0: float, s1: float, ease_fn=ease_expo_out) -> float:
    """Remotion `perceptual-scale` exponential zoom compensation."""
    if t1 <= t0:
        return s1
    p = clamp01((t - t0) / (t1 - t0))
    e = ease_fn(p)
    return s0 * ((s1 / s0) ** e)


# ---------------------------------------------------------------------------
# Optional Typst Pre-Renderer for Scene 3 PDF Sheets
# ---------------------------------------------------------------------------

SAMPLE_TYPST_PAYLOAD = {
    "company_name": "MyDataValue",
    "domain": "mydatavalue.com",
    "company_url": "https://mydatavalue.com",
    "founder_name": "Alex Rivera",
    "target_role_track": "Systems & Data Engineering Intern",
    "doc_title": "Bounded Arrow Batch Sink & Zero-OOM Parquet Sync",
    "doc_subtitle": "Engineering Architecture Teardown & 30-Day Contribution Plan",
    "author_name": "Sreejesh S",
    "author_headline": "Systems & AI Infrastructure Builder · 643+ Merged CNCF & OSS PRs",
    "author_links": [{"label": "github.com/Sreejesh06", "url": "https://github.com/Sreejesh06"}],
    "human_note": "Reproduced worker RSS spike above 10M rows on issue #142; bounded 64MB Arrow ring-buffer eliminates peak allocation.",
    "company_stand": "MyDataValue ingests high-volume customer event streams into warehouse-native Parquet tables for seed & Series A analytics teams.",
    "realtime_signals": [
        "GitHub Issue #142 (0 open PRs): Worker RSS spikes during 10M+ row Parquet compaction.",
        "Changelog v0.8: Shipped DuckDB incremental sync worker & webhook batch router.",
        "Launch HN Thread: Founders highlighted sub-minute warehouse sync latency as top Q4 priority.",
    ],
    "stack_and_architecture": [
        "Ingestion: Python asyncio workers + DuckDB / PyArrow zero-copy record batches.",
        "Storage: Partitioned S3 Parquet lakehouse with checkpoint metadata in PostgreSQL.",
    ],
    "flaws_and_gaps": [
        "Issue #142: Unbounded in-memory batch accumulation before Parquet row-group flush causes OOM kills on bursty tenants.",
        "Docs /quickstart: Retry idempotency key header missing from webhook batch example (duplicate row groups on 502 retry).",
    ],
    "contribution_plan": [
        {"phase": "Week 1–2", "detail": "Ship PR #142 adding bounded 64MB Arrow ring-buffer + spill-to-disk backpressure with memory ceiling tests."},
        {"phase": "Week 2–3", "detail": "Add idempotent row-group checkpointing + fix /docs quickstart retry snippet with integration harness."},
        {"phase": "Week 3–4", "detail": "Ship per-tenant throughput & p99 flush telemetry dashboard with CI regression benchmarks."},
    ],
    "shipped_systems": [
        {"name": "Drake", "domain": "AI & MCP Infrastructure", "impact": "Zero-copy streaming pipeline & MCP tool router handling 14k ops/s at p99 < 4.2ms.", "url": "https://github.com/Sreejesh06"},
        {"name": "CNCF & Open-Source Core", "domain": "Cloud-Native Systems", "impact": "643+ merged upstream PRs across distributed telemetry, CLI tooling, and runtime reliability.", "url": "https://github.com/Sreejesh06"},
    ],
    "proof_metrics": ["643+ Merged OSS PRs", "5 Shipped Production Systems", "p99 < 4.2ms Sink Latency"],
    "call_questions": [
        "Are bursts primarily wide JSON schemas or high-cardinality event spikes per tenant?",
        "Would bounded local NVMe spill fit current worker container limits before S3 multipart upload?",
    ],
}


def prepare_typst_sheets(themes_dir: Path | None) -> dict[str, str]:
    """Compile real .typ themes to inline base64 PNG data URIs if typst + themes_dir exist."""
    sheets: dict[str, str] = {}
    if not themes_dir or not themes_dir.is_dir():
        return sheets
    try:
        import typst  # type: ignore
    except ImportError:
        return sheets

    for name in ("stripe_rfc", "linear_minimal", "arch_matrix"):
        src_typ = themes_dir / f"{name}.typ"
        if not src_typ.is_file():
            continue
        with tempfile.TemporaryDirectory() as iso_tmp:
            iso_root = Path(iso_tmp)
            dst_typ = iso_root / "doc.typ"
            shutil.copyfile(src_typ, dst_typ)
            rendered = typst.compile(
                input=dst_typ,
                output=None,
                root=iso_root,
                format="png",
                ppi=156.0,
                sys_inputs={"payload": json.dumps(SAMPLE_TYPST_PAYLOAD, ensure_ascii=False)},
            )
            page_bytes = rendered[0] if isinstance(rendered, list) else rendered
            b64 = base64.b64encode(page_bytes).decode("ascii")
            sheets[name] = f"data:image/png;base64,{b64}"
    return sheets


# ---------------------------------------------------------------------------
# Reusable Precision Brand Mark & Top HUD Chrome
# ---------------------------------------------------------------------------

def brand_mark_mini() -> str:
    return """
    <rect x="0" y="0" width="38" height="38" rx="9" fill="#111113" stroke="#27272A" stroke-width="1.5"/>
    <path d="M 9.5 14 A 7 7 0 0 0 9.5 24" fill="none" stroke="#3B82F6" stroke-width="2" stroke-linecap="round"/>
    <circle cx="10.2" cy="19" r="2" fill="#3B82F6"/>
    <path d="M 14.5 8.5 H 25 L 29 12.5 V 29.5 H 14.5 Z" fill="#141418" stroke="#FAFAFA" stroke-width="1.8" stroke-linejoin="round"/>
    <line x1="17.5" y1="15" x2="23.5" y2="15" stroke="#3B82F6" stroke-width="1.6" stroke-linecap="round"/>
    <path d="M 18 23 L 21 26 L 32.5 14.5" fill="none" stroke="#10B981" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M 28 14.5 H 32.5 V 19" fill="none" stroke="#10B981" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
    """


def top_hud_bar(t: float, active_scene: int) -> str:
    steps = [
        (1, "01 · INIT PROFILE"),
        (2, "02 · SIGNAL RADAR"),
        (3, "03 · 78ms TYPST RFC"),
        (4, "04 · DRAFT STUDIO"),
    ]
    pills = []
    px = 930
    for idx, label in steps:
        is_active = idx == active_scene
        bg = "#111C38" if is_active else "#111113"
        border = "#2563EB" if is_active else "#27272A"
        fg = "#FAFAFA" if is_active else "#71717A"
        dot = "#10B981" if idx < active_scene else ("#3B82F6" if is_active else "#3F3F46")
        pills.append(f"""
        <g transform="translate({px}, 16)">
          <rect x="0" y="0" width="212" height="32" rx="6" fill="{bg}" stroke="{border}" stroke-width="1.2"/>
          <circle cx="15" cy="16" r="4" fill="{dot}"/>
          <text x="28" y="20.5" font-family="{FONT_MONO}" font-size="12.5" font-weight="600" fill="{fg}">{label}</text>
        </g>""")
        px += 224

    progress_w = int(1920 * clamp01(t / 18.0))
    return f"""
    <rect x="0" y="0" width="1920" height="64" fill="#0D0D10"/>
    <line x1="0" y1="64" x2="1920" y2="64" stroke="#27272A" stroke-width="1"/>
    <rect x="0" y="63" width="{progress_w}" height="2" fill="#2563EB"/>
    <g transform="translate(48, 13)">
      {brand_mark_mini()}
      <text x="50" y="26" font-family="{FONT_SANS}" font-size="22" font-weight="800" letter-spacing="-0.6" fill="#FAFAFA">proof<tspan fill="#A1A1AA" font-weight="500">reach</tspan></text>
      <rect x="180" y="7" width="196" height="24" rx="5" fill="#09261E" stroke="#065F46" stroke-width="1"/>
      <text x="278" y="23" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" font-weight="600" fill="#34D399">⊘ DRAFT-ONLY ENGINE</text>
    </g>
    {"".join(pills)}
    """


# ---------------------------------------------------------------------------
# SCENE 1 (0.0s - 4.2s): CLI Init -> Verified Provenance Card
# ---------------------------------------------------------------------------

def render_scene_1(t: float) -> str:
    cmd = "proofreach init --resume sreejesh_cv.pdf --github Sreejesh06"
    typed_chars = int(interp(t, 0.08, 1.25, 4, len(cmd), ease_fn=lambda p: p))
    shown_cmd = html.escape(cmd[:typed_chars])
    cursor_on = (int(t * 4) % 2 == 0) or (t < 1.28)
    cursor_svg = f'<rect x="{48 + len(shown_cmd) * 10.2:.1f}" y="138" width="9" height="20" fill="#3B82F6"/>' if cursor_on and t < 1.55 else ""

    log_items = [
        (1.32, "#34D399", "✓ Parsed sreejesh_cv.pdf (text + 9 hidden LaTeX /Annots /URI links)"),
        (1.56, "#34D399", "✓ GitHub REST @Sreejesh06 · verified repos, READMEs & merged PRs"),
        (1.80, "#60A5FA", "✓ Provenance allowlist active · 0 unverified metrics permitted"),
        (2.04, "#34D399", "✓ Wrote profile.json (0600 perms · ProfileV2 universal schema)"),
    ]
    logs_svg = []
    for idx, (t_start, color, line) in enumerate(log_items):
        if t >= t_start:
            op = interp(t, t_start, t_start + 0.24, 0.0, 1.0, ease_expo_out)
            dy = interp(t, t_start, t_start + 0.24, 14.0, 0.0, ease_expo_out)
            ly = 204 + idx * 38 + dy
            logs_svg.append(
                f'<text x="32" y="{ly:.1f}" opacity="{op:.3f}" font-family="{FONT_MONO}" font-size="15.5" font-weight="500" fill="{color}">{html.escape(line)}</text>'
            )

    # Right Verified Profile Card springs in at t = 1.85s
    card_op = interp(t, 1.82, 2.22, 0.0, 1.0, ease_expo_out)
    card_sc = perceptual_scale(t, 1.82, 2.30, 0.93, 1.0, spring_critically_damped)
    card_dy = interp(t, 1.82, 2.30, 26.0, 0.0, ease_expo_out)

    prs_val = int(round(interp(t, 2.05, 2.85, 0.0, 643.0, ease_expo_out)))
    sys_val = int(round(interp(t, 2.15, 2.75, 0.0, 5.0, ease_expo_out)))

    exit_op = interp(t, 3.92, 4.20, 1.0, 0.0, ease_sheet_glide) if t > 3.92 else 1.0

    return f"""
    <g opacity="{exit_op:.3f}">
      <!-- Section Headline -->
      <text x="84" y="136" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="#60A5FA" letter-spacing="1.0">STEP 01 · 60-SECOND ZERO-OAUTH ONBOARDING</text>
      <text x="84" y="182" font-family="{FONT_SANS}" font-size="38" font-weight="800" letter-spacing="-1.0" fill="#FAFAFA">Ground every claim in verified code &amp; resume provenance.</text>

      <!-- Left Terminal Window -->
      <g transform="translate(84, 226)">
        <rect x="0" y="0" width="840" height="520" rx="14" fill="#111113" stroke="#27272A" stroke-width="1.5"/>
        <path d="M 0 14 C 0 6.268 6.268 0 14 0 H 826 C 833.732 0 840 6.268 840 14 V 48 H 0 Z" fill="#18181B"/>
        <line x1="0" y1="48" x2="840" y2="48" stroke="#27272A" stroke-width="1"/>
        <circle cx="24" cy="24" r="6" fill="#3F3F46"/>
        <circle cx="44" cy="24" r="6" fill="#3F3F46"/>
        <circle cx="64" cy="24" r="6" fill="#3F3F46"/>
        <text x="420" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="13" fill="#A1A1AA">zsh — proofreach init (zero OAuth required)</text>

        <!-- Prompt Line -->
        <rect x="20" y="72" width="800" height="96" rx="8" fill="#0B0B0E" stroke="#1F1F23" stroke-width="1"/>
        <text x="32" y="106" font-family="{FONT_MONO}" font-size="13" fill="#71717A">~/projects/proofreach</text>
        <text x="32" y="154" font-family="{FONT_MONO}" font-size="16.5" font-weight="600" fill="#60A5FA">$</text>
        <text x="48" y="154" font-family="{FONT_MONO}" font-size="16.5" font-weight="600" fill="#FAFAFA">{shown_cmd}</text>
        {cursor_svg}

        <!-- Verification Output -->
        {"".join(logs_svg)}

        <!-- Bottom Zero-Key Hint Bar -->
        <rect x="24" y="446" width="792" height="50" rx="8" fill="#09261E" stroke="#065F46" stroke-width="1"/>
        <text x="44" y="476" font-family="{FONT_MONO}" font-size="14" font-weight="600" fill="#34D399">● Ready for Claude Code / Cursor / Codex / Antigravity via SKILL.md &amp; MCP</text>
      </g>

      <!-- Right Verified Profile Summary Card -->
      <g opacity="{card_op:.3f}" transform="translate(1408, {486 + card_dy:.1f}) scale({card_sc:.4f}) translate(-448, -260)">
        <rect x="0" y="0" width="896" height="520" rx="14" fill="#111113" stroke="#3F3F46" stroke-width="1.6"/>
        <rect x="0" y="0" width="896" height="5" rx="2.5" fill="#10B981"/>

        <!-- Header -->
        <rect x="32" y="28" width="236" height="28" rx="5" fill="#09261E" stroke="#065F46" stroke-width="1"/>
        <text x="150" y="46.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#34D399">✓ PROVENANCE VERIFIED</text>
        <text x="864" y="46.5" text-anchor="end" font-family="{FONT_MONO}" font-size="12.5" fill="#71717A">ProfileV2 · @Sreejesh06</text>

        <text x="32" y="96" font-family="{FONT_SANS}" font-size="30" font-weight="800" fill="#FAFAFA" letter-spacing="-0.6">Sreejesh S</text>
        <text x="32" y="124" font-family="{FONT_SANS}" font-size="16" fill="#A1A1AA">Systems, AI Agents &amp; Cloud-Native Infrastructure · github.com/Sreejesh06</text>
        <line x1="32" y1="146" x2="864" y2="146" stroke="#27272A" stroke-width="1"/>

        <!-- 3 High-Impact Metric Tiles -->
        <g transform="translate(32, 168)">
          <rect x="0" y="0" width="266" height="136" rx="10" fill="#16161A" stroke="#27272A" stroke-width="1.2"/>
          <text x="22" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#34D399">MERGED UPSTREAM</text>
          <text x="22" y="88" font-family="{FONT_MONO}" font-size="46" font-weight="800" fill="#FAFAFA">{prs_val}+</text>
          <text x="22" y="116" font-family="{FONT_SANS}" font-size="15" font-weight="600" fill="#A1A1AA">OSS PRs (CNCF &amp; Core)</text>

          <rect x="283" y="0" width="266" height="136" rx="10" fill="#16161A" stroke="#27272A" stroke-width="1.2"/>
          <text x="305" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#60A5FA">ALLOWLISTED PROOF</text>
          <text x="305" y="88" font-family="{FONT_MONO}" font-size="46" font-weight="800" fill="#FAFAFA">{sys_val}</text>
          <text x="305" y="116" font-family="{FONT_SANS}" font-size="15" font-weight="600" fill="#A1A1AA">Shipped Systems</text>

          <rect x="566" y="0" width="266" height="136" rx="10" fill="#09261E" stroke="#065F46" stroke-width="1.2"/>
          <text x="588" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#34D399">AGENT NATIVE</text>
          <text x="588" y="88" font-family="{FONT_MONO}" font-size="46" font-weight="800" fill="#34D399">0</text>
          <text x="588" y="116" font-family="{FONT_SANS}" font-size="15" font-weight="600" fill="#D1FAE5">API Keys via MCP</text>
        </g>

        <!-- Indexed Shipped Systems List -->
        <g transform="translate(32, 326)">
          <text x="0" y="20" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#71717A">INDEXED SHIPPED PROOF REPOSITORIES</text>
          <rect x="0" y="34" width="832" height="62" rx="8" fill="#16161A" stroke="#27272A" stroke-width="1"/>
          <text x="20" y="60" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="#FAFAFA">Drake  ·  ContextOps  ·  Finance-RAG  ·  Kaaval  ·  Aegis</text>
          <text x="20" y="82" font-family="{FONT_SANS}" font-size="13.5" fill="#A1A1AA">Every cited URL &amp; latency metric locked to verified GitHub / PDF provenance</text>

          <rect x="0" y="110" width="832" height="54" rx="8" fill="#111C38" stroke="#1E3A8A" stroke-width="1"/>
          <text x="20" y="142" font-family="{FONT_MONO}" font-size="13.5" font-weight="600" fill="#93C5FD">✓ Voice: natural sentence-case  ·  Touch #1 target: 70–95w  ·  Daily cap: 10/day</text>
        </g>
      </g>
    </g>
    """


# ---------------------------------------------------------------------------
# SCENE 2 (4.2s - 9.0s): Live Signal Harvester & Unclaimed Quick-Fix Radar
# ---------------------------------------------------------------------------

def render_scene_2(t: float) -> str:
    st = t - 4.2
    enter_op = interp(st, 0.0, 0.28, 0.0, 1.0, ease_expo_out)
    exit_op = interp(t, 8.72, 9.00, 1.0, 0.0, ease_sheet_glide) if t > 8.72 else 1.0
    op = enter_op * exit_op

    cmd = "proofreach research https://mydatavalue.com --mode internship"
    typed_n = int(interp(st, 0.05, 1.15, 6, len(cmd), ease_fn=lambda p: p))
    shown_cmd = html.escape(cmd[:typed_n])

    signals = [
        (1.20, "GITHUB #142", "#FBBF24", "#291D09", "#78350F", "Worker RSS memory spike on 10M+ Parquet flush", "0 OPEN PRs · UNCLAIMED"),
        (1.75, "/DOCS AUDIT", "#60A5FA", "#111C38", "#1E3A8A", "/docs/quickstart missing retry idempotency header", "TINY-FIX WEDGE"),
        (2.30, "LAUNCH HN", "#34D399", "#09261E", "#065F46", "Founders flagged sub-minute DuckDB sync as #1 priority", "HIGH INTENT"),
        (2.85, "PROOF MATCH", "#34D399", "#09261E", "#065F46", "Mapped -> Drake bounded 64MB Arrow sink (p99 < 4.2ms)", "PROVENANCE LOCKED"),
    ]
    cards_svg = []
    for idx, (t_in, tag, fg, bg_tint, bd_tint, desc, right_pill) in enumerate(signals):
        if st >= t_in:
            c_op = interp(st, t_in, t_in + 0.30, 0.0, 1.0, ease_expo_out)
            c_dx = interp(st, t_in, t_in + 0.30, -22.0, 0.0, ease_expo_out)
            cy = 186 + idx * 88
            cards_svg.append(f"""
            <g opacity="{c_op:.3f}" transform="translate({24 + c_dx:.1f}, {cy})">
              <rect x="0" y="0" width="844" height="74" rx="9" fill="#16161A" stroke="#27272A" stroke-width="1.2"/>
              <rect x="14" y="14" width="136" height="24" rx="4" fill="{bg_tint}" stroke="{bd_tint}" stroke-width="1"/>
              <text x="82" y="30" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{fg}">{html.escape(tag)}</text>
              <text x="164" y="31" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" fill="{fg}">{html.escape(right_pill)}</text>
              <text x="16" y="57" font-family="{FONT_SANS}" font-size="15.5" font-weight="500" fill="#E4E4E7">{html.escape(desc)}</text>
            </g>""")

    # Right Radar HUD sweep
    cx, cy = 416, 272
    angle_deg = (st * 135.0) % 360.0
    angle_rad = math.radians(angle_deg)
    bx = cx + 196 * math.cos(angle_rad)
    by = cy + 196 * math.sin(angle_rad)
    trail_rad = math.radians(angle_deg - 42.0)
    tx = cx + 196 * math.cos(trail_rad)
    ty = cy + 196 * math.sin(trail_rad)

    nodes = [
        (1.25, cx + 108, cy - 86, "#FBBF24", "GH Issue #142 (0 PRs)"),
        (1.80, cx - 128, cy - 58, "#60A5FA", "/docs/quickstart"),
        (2.35, cx - 96, cy + 108, "#34D399", "Launch HN Thread"),
        (2.90, cx + 116, cy + 94, "#10B981", "Drake Proof Wedge"),
    ]
    nodes_svg = []
    for t_lock, nx, ny, ncolor, nlabel in nodes:
        locked = st >= t_lock
        col = ncolor if locked else "#3F3F46"
        ring_sc = interp(st, t_lock, t_lock + 0.35, 1.8, 1.0, ease_expo_out) if locked else 1.0
        nodes_svg.append(f"""
        <g transform="translate({nx}, {ny})">
          <circle cx="0" cy="0" r="{14 * ring_sc:.1f}" fill="none" stroke="{col}" stroke-width="1.6" opacity="{0.85 if locked else 0.3}"/>
          <circle cx="0" cy="0" r="5.5" fill="{col}"/>
          <rect x="-92" y="18" width="184" height="24" rx="5" fill="#0D0D10" stroke="{col}" stroke-width="1"/>
          <text x="0" y="34" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="{col if locked else '#71717A'}">{html.escape(nlabel)}</text>
        </g>""")

    return f"""
    <g opacity="{op:.3f}">
      <text x="84" y="136" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="#FBBF24" letter-spacing="1.0">STEP 02 · LIVE TECHNICAL SIGNAL &amp; UNCLAIMED ISSUE RADAR</text>
      <text x="84" y="182" font-family="{FONT_SANS}" font-size="38" font-weight="800" letter-spacing="-1.0" fill="#FAFAFA">Skip generic marketing copy. Lock onto real engineering bottlenecks.</text>

      <!-- Left Harvester Console -->
      <g transform="translate(84, 226)">
        <rect x="0" y="0" width="892" height="556" rx="14" fill="#111113" stroke="#27272A" stroke-width="1.5"/>
        <path d="M 0 14 C 0 6.268 6.268 0 14 0 H 878 C 885.732 0 892 6.268 892 14 V 48 H 0 Z" fill="#18181B"/>
        <line x1="0" y1="48" x2="892" y2="48" stroke="#27272A" stroke-width="1"/>
        <circle cx="24" cy="24" r="6" fill="#3F3F46"/>
        <circle cx="44" cy="24" r="6" fill="#3F3F46"/>
        <circle cx="64" cy="24" r="6" fill="#3F3F46"/>
        <text x="446" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="13" fill="#A1A1AA">LiveIntelCollector + tiny_fix.py (SSRF &amp; DOM-injection guarded)</text>

        <rect x="24" y="68" width="844" height="96" rx="8" fill="#0B0B0E" stroke="#1F1F23" stroke-width="1"/>
        <text x="40" y="100" font-family="{FONT_MONO}" font-size="12.5" fill="#71717A">TARGET: https://mydatavalue.com  ·  PLAYBOOK: internship</text>
        <text x="40" y="138" font-family="{FONT_MONO}" font-size="16" font-weight="600" fill="#60A5FA">$ <tspan fill="#FAFAFA">{shown_cmd}</tspan></text>

        {"".join(cards_svg)}
      </g>

      <!-- Right Geometric Signal Radar -->
      <g transform="translate(1004, 226)">
        <rect x="0" y="0" width="832" height="556" rx="14" fill="#111113" stroke="#27272A" stroke-width="1.5"/>
        <rect x="0" y="0" width="832" height="48" rx="14" fill="#18181B"/>
        <rect x="0" y="24" width="832" height="24" fill="#18181B"/>
        <line x1="0" y1="48" x2="832" y2="48" stroke="#27272A" stroke-width="1"/>
        <text x="28" y="30" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="#FAFAFA">PUBLIC SURFACE TELEMETRY  ·  mydatavalue.com</text>
        <text x="804" y="30" text-anchor="end" font-family="{FONT_MONO}" font-size="12" font-weight="600" fill="#34D399">ZERO BROWSER SCRAPING</text>

        <!-- Radar Rings & Crosshair -->
        <circle cx="{cx}" cy="{cy}" r="196" fill="#0B0B0E" stroke="#27272A" stroke-width="1.5"/>
        <circle cx="{cx}" cy="{cy}" r="136" fill="none" stroke="#1F1F23" stroke-width="1.2" stroke-dasharray="6 6"/>
        <circle cx="{cx}" cy="{cy}" r="74" fill="none" stroke="#1F1F23" stroke-width="1.2"/>
        <line x1="{cx - 210}" y1="{cy}" x2="{cx + 210}" y2="{cy}" stroke="#18181B" stroke-width="1.2"/>
        <line x1="{cx}" y1="{cy - 206}" x2="{cx}" y2="{cy + 206}" stroke="#18181B" stroke-width="1.2"/>

        <!-- Sweep Sector & Vector Beam -->
        <path d="M {cx} {cy} L {tx:.1f} {ty:.1f} A 196 196 0 0 1 {bx:.1f} {by:.1f} Z" fill="#2563EB" opacity="0.16"/>
        <line x1="{cx}" y1="{cy}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#3B82F6" stroke-width="2.4" stroke-linecap="round"/>
        <circle cx="{cx}" cy="{cy}" r="6" fill="#3B82F6"/>

        {"".join(nodes_svg)}

        <!-- Bottom Patch Brief Status -->
        <rect x="28" y="486" width="776" height="48" rx="8" fill="#291D09" stroke="#78350F" stroke-width="1"/>
        <text x="416" y="515" text-anchor="middle" font-family="{FONT_MONO}" font-size="13.5" font-weight="600" fill="#FBBF24">⚡ Unclaimed Issue #142 + /docs quickstart wedge staged -&gt; compiling Typst RFC...</text>
      </g>
    </g>
    """


# ---------------------------------------------------------------------------
# SCENE 3 (9.0s - 14.0s): Smooth Zoom-In Reveal of Real Compiled Typst RFC PDFs
# ---------------------------------------------------------------------------

def fallback_rfc_sheet_svg(theme_key: str) -> str:
    """Clean vector sheet fallback if typst pre-rendered PNG is unavailable."""
    title_bg = "#09090B" if theme_key == "arch_matrix" else "#EFF6FF"
    title_fg = "#FAFAFA" if theme_key == "arch_matrix" else "#09090B"
    return f"""
    <rect x="0" y="0" width="760" height="980" rx="8" fill="#FFFFFF"/>
    <rect x="36" y="36" width="688" height="96" rx="6" fill="{title_bg}"/>
    <text x="60" y="78" font-family="{FONT_SANS}" font-size="24" font-weight="800" fill="{title_fg}">Bounded Arrow Batch Sink &amp; Zero-OOM Parquet Sync</text>
    <text x="60" y="108" font-family="{FONT_MONO}" font-size="14" fill="#64748B">THEME: {theme_key.upper()}  ·  PREPARED FOR MYDATAVALUE</text>
    """


def render_scene_3(t: float, sheets: dict[str, str]) -> str:
    st = t - 9.0
    enter_op = interp(st, 0.0, 0.28, 0.0, 1.0, ease_expo_out)
    exit_op = interp(t, 13.72, 14.00, 1.0, 0.0, ease_sheet_glide) if t > 13.72 else 1.0
    op = enter_op * exit_op

    # Cycle 3 anti-fingerprint themes across 5.0s:
    # 0.0 - 1.75s: stripe_rfc (78ms)
    # 1.75 - 3.40s: linear_minimal (74ms)
    # 3.40 - 5.00s: arch_matrix (81ms)
    if st < 1.75:
        active_idx = 0
        theme_key = "stripe_rfc"
        ms = 78
        local_t = st
    elif st < 3.40:
        active_idx = 1
        theme_key = "linear_minimal"
        ms = 74
        local_t = st - 1.75
    else:
        active_idx = 2
        theme_key = "arch_matrix"
        ms = 81
        local_t = st - 3.40

    # Smooth perceptual zoom-in + crisp theme swap settle
    base_zoom = perceptual_scale(st, 0.0, 4.8, 0.94, 1.04, ease_ui_out)
    swap_pop = perceptual_scale(local_t, 0.0, 0.34, 0.95, 1.0, spring_critically_damped)
    zoom = base_zoom * swap_pop
    pan_y = interp(st, 0.0, 4.8, 30.0, 4.0, ease_ui_out)

    theme_tabs = [
        ("stripe_rfc", "01 · Stripe RFC", "Engineering RFC metadata + cobalt thesis", "78ms"),
        ("linear_minimal", "02 · Linear Minimal", "Swiss monochrome memo + left rail indices", "74ms"),
        ("arch_matrix", "03 · Arch Matrix", "Obsidian masthead + Bottleneck-Proof grid", "81ms"),
    ]
    tabs_svg = []
    for idx, (_key, name, desc, lat) in enumerate(theme_tabs):
        is_sel = idx == active_idx
        bg = "#111C38" if is_sel else "#141418"
        bd = "#2563EB" if is_sel else "#27272A"
        fg = "#FAFAFA" if is_sel else "#A1A1AA"
        pill_bg = "#09261E" if is_sel else "#18181B"
        pill_fg = "#34D399" if is_sel else "#71717A"
        ty = 324 + idx * 106
        tabs_svg.append(f"""
        <g transform="translate(84, {ty})">
          <rect x="0" y="0" width="560" height="92" rx="10" fill="{bg}" stroke="{bd}" stroke-width="{1.8 if is_sel else 1.1}"/>
          <text x="24" y="36" font-family="{FONT_SANS}" font-size="20" font-weight="700" fill="{fg}">{name}</text>
          <rect x="448" y="16" width="90" height="26" rx="5" fill="{pill_bg}"/>
          <text x="493" y="33.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{pill_fg}">{lat}</text>
          <text x="24" y="66" font-family="{FONT_SANS}" font-size="14.5" fill="#A1A1AA">{desc}</text>
        </g>""")

    sheet_uri = sheets.get(theme_key)
    if sheet_uri:
        sheet_inner = f'<image href="{sheet_uri}" x="0" y="0" width="760" height="984" preserveAspectRatio="xMidYMin meet"/>'
    else:
        sheet_inner = fallback_rfc_sheet_svg(theme_key)

    return f"""
    <g opacity="{op:.3f}">
      <!-- Left Telemetry & Theme Switcher Column -->
      <text x="84" y="136" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="#34D399" letter-spacing="1.0">STEP 03 · SANDBOXED LOCAL TYPST PDF ENGINE</text>
      <text x="84" y="184" font-family="{FONT_SANS}" font-size="38" font-weight="800" letter-spacing="-1.0" fill="#FAFAFA">Bespoke 1-page RFCs</text>
      <text x="84" y="230" font-family="{FONT_SANS}" font-size="38" font-weight="800" letter-spacing="-1.0" fill="#10B981">compiled locally in {ms}ms.</text>
      <text x="84" y="268" font-family="{FONT_SANS}" font-size="16.5" fill="#A1A1AA">4 anti-fingerprint editorial themes hashed per (user, domain)</text>
      <text x="84" y="292" font-family="{FONT_SANS}" font-size="16.5" fill="#71717A">Zero Google Docs OAuth  ·  deterministic offline PDF export</text>

      {"".join(tabs_svg)}

      <!-- Security Invariant Box -->
      <g transform="translate(84, 654)">
        <rect x="0" y="0" width="560" height="128" rx="10" fill="#111113" stroke="#27272A" stroke-width="1.2"/>
        <text x="24" y="34" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="#60A5FA">ZERO-INJECTION SANDBOX CONTRACT</text>
        <text x="24" y="64" font-family="{FONT_MONO}" font-size="13" fill="#D4D4D8">typst.compile(root=isolated_tmp, sys_inputs=...)</text>
        <text x="24" y="90" font-family="{FONT_SANS}" font-size="14" fill="#A1A1AA">Untrusted scraped text enters strictly as byte-decoded JSON —</text>
        <text x="24" y="110" font-family="{FONT_SANS}" font-size="14" fill="#A1A1AA">immune to #include LFI, $math crashes, and template fingerprinting.</text>
      </g>

      <!-- Right Framed PDF Viewport with Smooth Camera Zoom -->
      <defs>
        <clipPath id="pdf-stage-clip">
          <rect x="704" y="104" width="1132" height="916" rx="16"/>
        </clipPath>
      </defs>
      <rect x="704" y="104" width="1132" height="916" rx="16" fill="#121216" stroke="#27272A" stroke-width="1.5"/>

      <g clip-path="url(#pdf-stage-clip)">
        <g transform="translate(1270, {562 + pan_y:.2f}) scale({zoom:.4f}) translate(-380, -450)">
          <rect x="10" y="14" width="760" height="984" rx="8" fill="#000000" opacity="0.55"/>
          <rect x="-2" y="-2" width="764" height="988" rx="9" fill="#FFFFFF" stroke="#D4D4D8" stroke-width="2"/>
          {sheet_inner}
        </g>

        <!-- Floating Live Compile Badge (bottom-right dock, zero overlap with header) -->
        <g transform="translate(1580, 962)">
          <rect x="0" y="0" width="232" height="38" rx="8" fill="#09090B" stroke="#10B981" stroke-width="1.5"/>
          <circle cx="20" cy="19" r="4.5" fill="#10B981"/>
          <text x="34" y="24" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="#34D399">Compiled in {ms}ms</text>
        </g>
      </g>
    </g>
    """


# ---------------------------------------------------------------------------
# SCENE 4 (14.0s - 18.0s): Studio Anti-Slop Check -> Gmail CTA + Closing Card
# ---------------------------------------------------------------------------

def render_scene_4(t: float, sheets: dict[str, str]) -> str:
    st = t - 14.0
    enter_op = interp(st, 0.0, 0.26, 0.0, 1.0, ease_expo_out)

    # Sub-phase A (14.0s - 16.45s): Full Studio UI + CTA click
    # Sub-phase B (16.25s - 18.00s): Closing Title Card reveal
    studio_op = enter_op * (interp(t, 16.22, 16.52, 1.0, 0.0, ease_sheet_glide) if t > 16.22 else 1.0)

    # Cursor glide toward [Open in Gmail Compose ↗] button (center ~ 960, 866)
    cur_x = interp(st, 0.35, 1.35, 1180.0, 995.0, ease_ui_out)
    cur_y = interp(st, 0.35, 1.35, 955.0, 866.0, ease_ui_out)
    click_press = 1.0
    click_ring_op = 0.0
    if 1.40 <= st <= 1.72:
        click_press = 0.965 if st < 1.54 else 1.0
        click_ring_op = interp(st, 1.42, 1.72, 0.9, 0.0, ease_expo_out)

    sheet_uri = sheets.get("stripe_rfc")
    mini_pdf = (
        f'<image href="{sheet_uri}" x="24" y="76" width="436" height="564" preserveAspectRatio="xMidYMin meet"/>'
        if sheet_uri
        else '<rect x="24" y="76" width="436" height="564" rx="6" fill="#FFFFFF"/>'
    )

    studio_layer = ""
    if studio_op > 0.005:
        studio_layer = f"""
        <g opacity="{studio_op:.3f}">
          <!-- Studio Window Shell -->
          <g transform="translate(76, 98)">
            <rect x="0" y="0" width="1768" height="916" rx="14" fill="#111113" stroke="#27272A" stroke-width="1.6"/>
            <!-- Top Studio Bar -->
            <path d="M 0 14 C 0 6.268 6.268 0 14 0 H 1754 C 1761.732 0 1768 6.268 1768 14 V 54 H 0 Z" fill="#18181B"/>
            <line x1="0" y1="54" x2="1768" y2="54" stroke="#27272A" stroke-width="1"/>
            <circle cx="24" cy="27" r="5" fill="#10B981"/>
            <text x="40" y="32" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="#FAFAFA">proofreach studio  ·  127.0.0.1:7842 (CSRF &amp; loopback locked)</text>
            <rect x="1450" y="13" width="294" height="28" rx="5" fill="#09261E" stroke="#065F46" stroke-width="1"/>
            <text x="1597" y="31.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#34D399">DAILY CRAFTSMANSHIP: 3 / 10</text>

            <!-- Pane Dividers -->
            <line x1="376" y1="54" x2="376" y2="916" stroke="#27272A" stroke-width="1"/>
            <line x1="1284" y1="54" x2="1284" y2="916" stroke="#27272A" stroke-width="1"/>

            <!-- LEFT PANE: Startup Triage Queue -->
            <text x="24" y="88" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#71717A" letter-spacing="0.8">STARTUP QUEUE (3 READY)</text>
            <g transform="translate(18, 106)">
              <rect x="0" y="0" width="340" height="104" rx="8" fill="#18181B" stroke="#2563EB" stroke-width="1.5"/>
              <rect x="0" y="0" width="4" height="104" rx="2" fill="#2563EB"/>
              <text x="18" y="30" font-family="{FONT_SANS}" font-size="17" font-weight="700" fill="#FAFAFA">MyDataValue</text>
              <text x="322" y="30" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="#34D399">86w · READY</text>
              <text x="18" y="54" font-family="{FONT_MONO}" font-size="12" fill="#A1A1AA">Alex Rivera · Seed · Data Infra</text>
              <rect x="18" y="68" width="112" height="22" rx="4" fill="#291D09"/>
              <text x="74" y="83" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="#FBBF24">GH #142 (0 PRs)</text>
              <rect x="138" y="68" width="92" height="22" rx="4" fill="#111C38"/>
              <text x="184" y="83" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="#60A5FA">Launch HN</text>
            </g>

            <g transform="translate(18, 224)">
              <rect x="0" y="0" width="340" height="88" rx="8" fill="#141418" stroke="#27272A" stroke-width="1"/>
              <text x="18" y="30" font-family="{FONT_SANS}" font-size="16" font-weight="600" fill="#D4D4D8">TraceGrid AI</text>
              <text x="18" y="54" font-family="{FONT_MONO}" font-size="12" fill="#71717A">YC F25 · 2 GH Issues · linear_minimal</text>
            </g>
            <g transform="translate(18, 326)">
              <rect x="0" y="0" width="340" height="88" rx="8" fill="#141418" stroke="#27272A" stroke-width="1"/>
              <text x="18" y="30" font-family="{FONT_SANS}" font-size="16" font-weight="600" fill="#D4D4D8">Kerno Labs</text>
              <text x="18" y="54" font-family="{FONT_MONO}" font-size="12" fill="#71717A">Launch HN · /docs wedge · arch_matrix</text>
            </g>

            <!-- Keyboard Shortcut Legend -->
            <rect x="18" y="836" width="340" height="56" rx="8" fill="#141418" stroke="#27272A" stroke-width="1"/>
            <text x="188" y="869" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" fill="#A1A1AA">[j/k] Navigate  ·  [t] Theme  ·  [o] Compose</text>

            <!-- CENTER PANE: Green Anti-Slop Check + Human-Reviewed Draft -->
            <g transform="translate(408, 76)">
              <!-- Big Emerald Guardrail Banner -->
              <rect x="0" y="0" width="844" height="62" rx="10" fill="#09261E" stroke="#10B981" stroke-width="1.6"/>
              <circle cx="28" cy="31" r="8" fill="#10B981"/>
              <text x="48" y="37" font-family="{FONT_MONO}" font-size="17" font-weight="700" fill="#34D399">86 words · 0 slop · Draft-Only Guardrail Active</text>
              <text x="824" y="36" text-anchor="end" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#A7F3D0">OPTIMAL MOBILE SKIM</text>

              <!-- Metadata Fields -->
              <rect x="0" y="82" width="844" height="48" rx="8" fill="#16161A" stroke="#27272A" stroke-width="1"/>
              <text x="20" y="111" font-family="{FONT_MONO}" font-size="14" fill="#71717A">TO: <tspan fill="#FAFAFA" font-weight="600">alex@mydatavalue.com</tspan>   ·   SUBJECT: <tspan fill="#FAFAFA" font-weight="600">bounded arrow ring-buffer for issue #142</tspan></text>

              <rect x="0" y="142" width="844" height="48" rx="8" fill="#111C38" stroke="#1E3A8A" stroke-width="1"/>
              <text x="20" y="171" font-family="{FONT_MONO}" font-size="13.5" fill="#93C5FD">✓ Human Observation (--note): Reproduced worker RSS spike above 10M Parquet rows</text>

              <!-- Email Body Card -->
              <rect x="0" y="206" width="844" height="398" rx="10" fill="#0D0D10" stroke="#27272A" stroke-width="1.2"/>
              <text x="28" y="252" font-family="{FONT_SANS}" font-size="19" fill="#F4F4F5">Hi Alex,</text>
              <text x="28" y="294" font-family="{FONT_SANS}" font-size="18.5" fill="#E4E4E7">Saw open issue #142 on worker RSS spikes when flushing 10M+ row Parquet</text>
              <text x="28" y="324" font-family="{FONT_SANS}" font-size="18.5" fill="#E4E4E7">batches alongside your DuckDB incremental sync launch on HN.</text>

              <text x="28" y="370" font-family="{FONT_SANS}" font-size="18.5" fill="#E4E4E7">I hit the same memory ceiling building Drake (14k ops/s, p99 &lt; 4.2ms) and</text>
              <text x="28" y="400" font-family="{FONT_SANS}" font-size="18.5" fill="#E4E4E7">put together a 1-page architecture teardown mapping a bounded 64MB Arrow</text>
              <text x="28" y="430" font-family="{FONT_SANS}" font-size="18.5" fill="#E4E4E7">ring-buffer + webhook retry idempotency test plan for MyDataValue.</text>

              <text x="28" y="476" font-family="{FONT_SANS}" font-size="18.5" fill="#E4E4E7">Would you be open to me shipping PR #142 this week as an internship trial?</text>
              <text x="28" y="524" font-family="{FONT_SANS}" font-size="18.5" fill="#A1A1AA">— Sreejesh  ·  github.com/Sreejesh06</text>

              <!-- Timezone Advisor -->
              <text x="4" y="638" font-family="{FONT_MONO}" font-size="13.5" fill="#A1A1AA">Best send window: <tspan fill="#34D399" font-weight="600">Tue 8:45 AM PST / 10:15 PM IST</tspan>  ·  Zero OAuth view=cm ready</text>

              <!-- Primary Cobalt CTA Button -->
              <g transform="translate(422, 688) scale({click_press:.4f}) translate(-422, -32)">
                <rect x="0" y="0" width="844" height="64" rx="10" fill="#2563EB" stroke="#60A5FA" stroke-width="1.4"/>
                <text x="422" y="40" text-anchor="middle" font-family="{FONT_SANS}" font-size="21" font-weight="700" fill="#FFFFFF">Open in Gmail Compose ↗</text>
              </g>
            </g>

            <!-- RIGHT PANE: Embedded Typst PDF Preview -->
            <g transform="translate(1284, 54)">
              <text x="24" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#71717A">ATTACHED TEARDOWN PDF  ·  STRIPE_RFC</text>
              <rect x="22" y="74" width="440" height="568" rx="6" fill="#FFFFFF" stroke="#3F3F46" stroke-width="1.2"/>
              {mini_pdf}
              <rect x="22" y="662" width="440" height="176" rx="8" fill="#141418" stroke="#27272A" stroke-width="1"/>
              <text x="40" y="694" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="#34D399">✓ SAFETY INVARIANTS LOCKED</text>
              <text x="40" y="722" font-family="{FONT_MONO}" font-size="12.5" fill="#D4D4D8">• Gmail messages.send: ABSENT</text>
              <text x="40" y="748" font-family="{FONT_MONO}" font-size="12.5" fill="#D4D4D8">• Zero-CASA 1-click view=cm URL</text>
              <text x="40" y="774" font-family="{FONT_MONO}" font-size="12.5" fill="#D4D4D8">• GSheets + Streak CRM synced</text>
              <text x="40" y="800" font-family="{FONT_MONO}" font-size="12.5" fill="#60A5FA">• Press Send manually in Gmail</text>
            </g>
          </g>

          <!-- Animated Vector Pointer + Click Pulse -->
          <circle cx="{cur_x:.1f}" cy="{cur_y:.1f}" r="28" fill="none" stroke="#60A5FA" stroke-width="2.5" opacity="{click_ring_op:.3f}"/>
          <g transform="translate({cur_x:.1f}, {cur_y:.1f})">
            <path d="M 0 0 L 0 26 L 7 20 L 13 31 L 18 28 L 12 17 L 21 17 Z" fill="#FAFAFA" stroke="#09090B" stroke-width="2" stroke-linejoin="round"/>
          </g>
        </g>
        """

    # Closing Title Card (16.25s - 18.00s)
    outro_layer = ""
    if t >= 16.22:
        o_op = interp(t, 16.25, 16.60, 0.0, 1.0, ease_expo_out)
        o_sc = perceptual_scale(t, 16.25, 16.70, 0.94, 1.0, spring_critically_damped)
        outro_layer = f"""
        <g opacity="{o_op:.3f}" transform="translate(960, 540) scale({o_sc:.4f}) translate(-960, -540)">
          <rect x="260" y="180" width="1400" height="720" rx="22" fill="#111113" stroke="#27272A" stroke-width="1.8"/>
          <rect x="260" y="180" width="840" height="5" fill="#2563EB"/>
          <rect x="1100" y="180" width="560" height="5" fill="#10B981"/>

          <!-- Centered Brand Lockup -->
          <g transform="translate(724, 268)">
            <g transform="scale(2.1)">
              {brand_mark_mini()}
            </g>
            <text x="104" y="62" font-family="{FONT_SANS}" font-size="74" font-weight="800" letter-spacing="-2.4" fill="#FAFAFA">proof<tspan fill="#A1A1AA" font-weight="500">reach</tspan></text>
          </g>

          <text x="960" y="424" text-anchor="middle" font-family="{FONT_SANS}" font-size="30" font-weight="600" fill="#FAFAFA">
            Proof-of-work engineering teardowns for seed startups. <tspan fill="#10B981" font-weight="800">Draft-only. Zero AI slop.</tspan>
          </text>

          <!-- Install Bar -->
          <rect x="470" y="476" width="980" height="68" rx="12" fill="#09090B" stroke="#3F3F46" stroke-width="1.5"/>
          <text x="960" y="518" text-anchor="middle" font-family="{FONT_MONO}" font-size="21" font-weight="600" fill="#FAFAFA">
            <tspan fill="#60A5FA">$</tspan> npx skills add Sreejesh06/proofreach   <tspan fill="#52525B">·</tspan>   <tspan fill="#34D399">uvx proofreach-mcp</tspan>
          </text>

          <!-- Repo URL Hero -->
          <rect x="590" y="582" width="740" height="64" rx="12" fill="#111C38" stroke="#2563EB" stroke-width="1.5"/>
          <text x="960" y="623" text-anchor="middle" font-family="{FONT_MONO}" font-size="26" font-weight="700" fill="#93C5FD">
            github.com/Sreejesh06/proofreach
          </text>

          <text x="960" y="704" text-anchor="middle" font-family="{FONT_MONO}" font-size="15" fill="#71717A">
            MIT Open-Core  ·  80ms Sandboxed Typst RFCs  ·  Triage Studio  ·  GSheets &amp; Streak CRM
          </text>
        </g>
        """

    return studio_layer + outro_layer


# ---------------------------------------------------------------------------
# Frame Composer & Parallel Rasterizer
# ---------------------------------------------------------------------------

def build_frame_svg(frame_idx: int, fps: int, sheets: dict[str, str]) -> str:
    t = frame_idx / float(fps)
    if t < 4.2:
        active_scene = 1
        body = render_scene_1(t)
    elif t < 9.0:
        active_scene = 2
        body = render_scene_2(t)
    elif t < 14.0:
        active_scene = 3
        body = render_scene_3(t, sheets)
    else:
        active_scene = 4
        body = render_scene_4(t, sheets)

    hud = top_hud_bar(t, active_scene) if t < 16.35 else ""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" fill="none">
  <defs>
    <pattern id="bg-grid" width="40" height="40" patternUnits="userSpaceOnUse">
      <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#131317" stroke-width="1"/>
    </pattern>
  </defs>
  <rect width="{WIDTH}" height="{HEIGHT}" fill="#09090B"/>
  <rect width="{WIDTH}" height="{HEIGHT}" fill="url(#bg-grid)"/>
  {hud}
  {body}
</svg>
"""


def _rasterize_one(args: tuple[int, int, dict[str, str], str, str]) -> int:
    frame_idx, fps, sheets, frames_dir_str, rsvg_bin = args
    frames_dir = Path(frames_dir_str)
    svg_path = frames_dir / f"frame_{frame_idx:04d}.svg"
    png_path = frames_dir / f"frame_{frame_idx:04d}.png"
    svg_path.write_text(build_frame_svg(frame_idx, fps, sheets), encoding="utf-8")
    subprocess.run(
        [rsvg_bin, "-w", str(WIDTH), "-h", str(HEIGHT), str(svg_path), "-o", str(png_path)],
        check=True,
    )
    svg_path.unlink(missing_ok=True)
    return frame_idx


def main() -> None:
    parser = argparse.ArgumentParser(description="Render proofreach 1080p 60fps product demo MP4 and README GIF.")
    parser.add_argument("--mp4-out", type=Path, help="Output path for 1920x1080 60fps H.264 MP4.")
    parser.add_argument("--gif-out", type=Path, help="Output path for 960px optimized README GIF.")
    parser.add_argument("--themes-dir", type=Path, default=None, help="Directory containing .typ templates for Scene 3.")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--duration", type=float, default=18.0)
    parser.add_argument("--preview-frames", type=str, default="", help="Comma-separated frame indices for fast still inspection.")
    parser.add_argument("--preview-dir", type=Path, default=None, help="Output directory for --preview-frames.")
    args = parser.parse_args()

    rsvg_bin = shutil.which("rsvg-convert") or "/opt/homebrew/bin/rsvg-convert"
    ffmpeg_bin = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

    with tempfile.TemporaryDirectory(prefix="proofreach_motion_") as tmp_str:
        work_dir = Path(tmp_str)
        sheets = prepare_typst_sheets(args.themes_dir)

        if args.preview_frames:
            preview_dir = args.preview_dir or Path("preview_stills")
            preview_dir.mkdir(parents=True, exist_ok=True)
            indices = [int(x.strip()) for x in args.preview_frames.split(",") if x.strip()]
            for idx in indices:
                _rasterize_one((idx, args.fps, sheets, str(preview_dir), rsvg_bin))
            print(f"Rendered {len(indices)} preview frames to {preview_dir}")
            return

        total_frames = int(round(args.fps * args.duration))
        frames_dir = work_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        workers = min(os.cpu_count() or 4, 8)
        tasks = [(i, args.fps, sheets, str(frames_dir), rsvg_bin) for i in range(total_frames)]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            done = 0
            for _ in pool.map(_rasterize_one, tasks, chunksize=12):
                done += 1
                if done % 240 == 0 or done == total_frames:
                    print(f"Rasterized {done}/{total_frames} frames...")

        if args.mp4_out:
            args.mp4_out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-framerate",
                    str(args.fps),
                    "-i",
                    str(frames_dir / "frame_%04d.png"),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "slow",
                    "-crf",
                    "18",
                    "-tune",
                    "animation",
                    "-pix_fmt",
                    "yuv420p",
                    "-profile:v",
                    "high",
                    "-movflags",
                    "+faststart",
                    "-r",
                    str(args.fps),
                    str(args.mp4_out),
                ],
                check=True,
            )
            print(f"Encoded MP4: {args.mp4_out} ({args.mp4_out.stat().st_size / 1024:.1f} KB)")

            if args.gif_out:
                args.gif_out.parent.mkdir(parents=True, exist_ok=True)
                palette_path = work_dir / "palette.png"
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(args.mp4_out),
                        "-vf",
                        "fps=10,scale=960:-1:flags=lanczos,palettegen=max_colors=128:stats_mode=full",
                        "-update",
                        "1",
                        str(palette_path),
                    ],
                    check=True,
                )
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(args.mp4_out),
                        "-i",
                        str(palette_path),
                        "-lavfi",
                        "fps=10,scale=960:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                        "-loop",
                        "0",
                        str(args.gif_out),
                    ],
                    check=True,
                )
                print(f"Encoded GIF: {args.gif_out} ({args.gif_out.stat().st_size / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
