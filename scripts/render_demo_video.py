#!/usr/bin/env python3
"""
Programmatic 1920x1080 60fps product motion renderer for proofreach (Sprint 5 v1.2.0).

Transplants https://tilo.so/'s Risograph + Bauhaus Poster visual identity:
  - Warm newsprint (#f0e9d8) & dark charcoal (#12110f) 3px ink-ruled poster grid
  - Atkinson Hyperlegible Next & Atkinson Hyperlegible Mono typography
  - Ordered 4x4 Bayer pixel dithering (Signal Ring & Bauhaus geometric art strip)
  - [ BRACKETED MONO ] navigation & brutalist 6px offset card shadows
  - Signature cubic-bezier(0.22, 0.7, 0.2, 1) fold easing & critically damped springs
  - Real compiled Typst 0.15 PDF sheets (bauhaus_riso, stripe_rfc, linear_minimal)

4 Crisp Poster Scenes (18.0s @ 60fps = 1,080 frames):
  - Scene 1 (0.0s - 4.2s): `$ proofreach init --resume sreejesh_cv.pdf --github Sreejesh06`
      -> verified ProfileV2 poster sheet (643+ OSS PRs, 5 Shipped Systems, $0 extra keys)
  - Scene 2 (4.2s - 9.0s): `$ proofreach research https://mydatavalue.com --mode internship`
      -> 0-PR GitHub issue & /docs wedge scan + Bayer 4x4 pixel-dithered Signal Radar
  - Scene 3 (9.0s - 14.0s): Perceptual-scale camera glide over real compiled Typst sheets
      cycling `bauhaus_riso` (76ms) -> `stripe_rfc` (78ms) -> `linear_minimal` (74ms)
  - Scene 4 (14.0s - 18.0s): `[ TRIAGE ]` localhost Studio (`86 words · 0 slop findings`)
      -> tactile `[ OPEN GMAIL ↗ ]` offset-press + closing `tilo.so`-styled poster card.
"""

from __future__ import annotations

import argparse
import base64
from collections import defaultdict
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

FONT_SANS = "'Atkinson Hyperlegible Next', 'Atkinson Hyperlegible', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', system-ui, sans-serif"
FONT_MONO = "'Atkinson Hyperlegible Mono', ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace"

# tilo.so Extracted Tokens (Light Newsprint & Dark Charcoal + Bauhaus Primaries)
C_PAPER = "#f0e9d8"
C_SURF1 = "#ebe3cf"
C_SURF2 = "#e3dac3"
C_INSET = "#f7f2e6"
C_INK = "#141412"
C_MUTED = "#5d584e"
C_HAIRLINE = "#c4bcab"

C_NIGHT = "#12110f"
C_NIGHT_S1 = "#181714"
C_NIGHT_S2 = "#211f1b"
C_NIGHT_INK = "#efe8d6"
C_NIGHT_MUTED = "#a59f91"

C_RED = "#d0291c"
C_RED_DARK = "#f0533f"
C_BLUE = "#1f45a6"
C_BLUE_DARK = "#6684ff"
C_YELLOW = "#f2b51c"
C_YELLOW_DARK = "#f5c442"
C_ON_RED = "#f8f2e4"
C_SAGE = "#2d6a4f"
C_SAGE_BG = "#dde9e1"
C_SAGE_DARK = "#52b788"

BAYER_4X4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


# ---------------------------------------------------------------------------
# Frame-deterministic Easing & Spring Physics (tilo.so cubic-bezier(.22,.7,.2,1))
# ---------------------------------------------------------------------------

def clamp01(x: float) -> float:
    return 0.0 if x <= 0.0 else (1.0 if x >= 1.0 else x)


def solve_cubic_bezier(p1x: float, p1y: float, p2x: float, p2y: float, x: float) -> float:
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


def ease_tilo_fold(t: float) -> float:
    """Signature tilo.so fold & surface curve: cubic-bezier(0.22, 0.7, 0.2, 1.0)."""
    return solve_cubic_bezier(0.22, 0.70, 0.20, 1.0, t)


def ease_tilo_exit(t: float) -> float:
    """Extracted tilo.so return curve: cubic-bezier(0.42, 0.0, 0.2, 1.0)."""
    return solve_cubic_bezier(0.42, 0.0, 0.20, 1.0, t)


def spring_critically_damped(t: float, omega: float = 11.5) -> float:
    t = clamp01(t)
    raw = 1.0 - (1.0 + omega * t) * math.exp(-omega * t)
    end = 1.0 - (1.0 + omega) * math.exp(-omega)
    return clamp01(raw / end)


def interp(t: float, t0: float, t1: float, v0: float, v1: float, ease_fn=ease_tilo_fold) -> float:
    if t1 <= t0:
        return v1
    p = clamp01((t - t0) / (t1 - t0))
    return v0 + (v1 - v0) * ease_fn(p)


def perceptual_scale(t: float, t0: float, t1: float, s0: float, s1: float, ease_fn=ease_tilo_fold) -> float:
    if t1 <= t0:
        return s1
    p = clamp01((t - t0) / (t1 - t0))
    return s0 * ((s1 / s0) ** ease_fn(p))


# ---------------------------------------------------------------------------
# Procedural Bayer 4x4 Pixel Dither Precomputations
# ---------------------------------------------------------------------------

def _bayer_th(gx: int, gy: int) -> float:
    return (BAYER_4X4[gy & 3][gx & 3] + 0.5) / 16.0


def _encode_runs(grid: dict[tuple[int, int], str], x0: int, y0: int, px: int) -> str:
    by_color: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    for (gx, gy), col in grid.items():
        by_color[col][gy].append(gx)

    out: list[str] = []
    for col in sorted(by_color.keys()):
        cmds: list[str] = []
        rows = by_color[col]
        for gy in sorted(rows.keys()):
            xs = sorted(rows[gy])
            s = xs[0]
            p = xs[0]
            for x in xs[1:]:
                if x == p + 1:
                    p = x
                else:
                    rx, ry, rw = x0 + s * px, y0 + gy * px, (p - s + 1) * px
                    cmds.append(f"M{rx} {ry}h{rw}v{px}h-{rw}Z")
                    s = p = x
            rx, ry, rw = x0 + s * px, y0 + gy * px, (p - s + 1) * px
            cmds.append(f"M{rx} {ry}h{rw}v{px}h-{rw}Z")
        out.append(f'<path fill="{col}" shape-rendering="crispEdges" d="{"".join(cmds)}"/>')
    return "".join(out)


def build_bauhaus_strip_svg(x0: int, y0: int, width: int, height: int, px: int = 6) -> str:
    gw = int(math.ceil(width / px))
    gh = int(math.ceil(height / px))
    grid: dict[tuple[int, int], str] = {}
    cream = "#f8f2e4"
    for gy in range(gh):
        ny = gy / max(1.0, gh - 1)
        for gx in range(gw):
            nx = gx / max(1.0, gw - 1)
            th = _bayer_th(gx, gy)
            d_arch = math.hypot((nx - 0.90) * 1.15, (ny - 0.30) * 1.55)
            d_lobe1 = math.hypot((nx - 0.08) * 1.35, (ny - 0.34) * 2.3)
            d_lobe2 = math.hypot((nx - 0.06) * 1.35, (ny - 0.55) * 2.4)
            d_sun = math.hypot((nx - 0.18) * 1.05, (ny - 0.78) * 1.35)
            d_corner = math.hypot((nx - 0.96) * 1.2, (ny - 0.98) * 1.6)

            if d_corner < 0.36:
                c = cream if (0.82 - d_corner) > th * 0.55 else C_BLUE_DARK
            elif d_lobe1 < 0.36 or d_lobe2 < 0.34:
                edge = min(d_lobe1, d_lobe2)
                c = C_BLUE_DARK if (0.38 - edge * 0.7) > th * 0.65 else cream
            elif d_sun < 0.48:
                grad = 1.0 - (ny - 0.54) * 1.25
                c = C_YELLOW_DARK if grad > th * 0.45 else C_RED_DARK
            elif ny < 0.14 - 0.05 * nx:
                c = C_YELLOW_DARK if (0.68 - ny * 2.2) > th else C_RED_DARK
            elif 0.14 - 0.05 * nx <= ny < 0.18 - 0.05 * nx:
                c = cream
            elif d_arch < 0.88:
                grad = 0.35 + 0.55 * (1.0 - ny)
                c = C_YELLOW_DARK if grad * 0.55 > th else C_RED_DARK
            else:
                stipple = 0.42 * (1.0 - abs(ny - 0.58))
                c = C_RED_DARK if stipple > th else C_INK
            grid[(gx, gy)] = c
    return _encode_runs(grid, x0, y0, px)


def build_dither_ring_svg(cx: int, cy: int, r_outer: int, r_inner: int, px: int, phase_deg: float, dark: bool = False) -> str:
    cols = int(math.ceil((2 * r_outer) / px)) + 2
    x0 = cx - (cols * px) // 2
    y0 = cy - (cols * px) // 2
    grid: dict[tuple[int, int], str] = {}
    c_b = C_BLUE_DARK if dark else C_BLUE
    c_r = C_RED_DARK if dark else C_RED
    c_y = C_YELLOW_DARK if dark else C_YELLOW

    for gy in range(cols):
        for gx in range(cols):
            dx = x0 + gx * px + px * 0.5 - cx
            dy = y0 + gy * px + px * 0.5 - cy
            dist = math.hypot(dx, dy)
            if not (r_inner <= dist <= r_outer):
                continue
            ang = (math.degrees(math.atan2(dy, dx)) - phase_deg + 360.0) % 360.0
            rt = (dist - r_inner) / max(1.0, (r_outer - r_inner))
            sweep = 1.0 - (ang / 360.0)
            mix = 0.52 * rt + 0.48 * sweep
            th = _bayer_th(gx, gy)
            if ang < 28.0:
                grid[(gx, gy)] = c_y if rt > th * 0.6 else c_r
            elif mix > th + 0.16:
                grid[(gx, gy)] = c_r
            else:
                grid[(gx, gy)] = c_b
    return _encode_runs(grid, x0, y0, px)


STATIC_SCENE3_ART = build_bauhaus_strip_svg(1716, 86, 174, 964, px=6)
STATIC_OUTRO_ART = build_bauhaus_strip_svg(1520, 92, 372, 656, px=6)
STATIC_OUTRO_RING = build_dither_ring_svg(982, 274, 86, 48, 5, phase_deg=270.0, dark=True)
RADAR_RING_STEPS = [
    build_dither_ring_svg(416, 304, 178, 128, 5, phase_deg=step * 15.0, dark=False)
    for step in range(24)
]


# ---------------------------------------------------------------------------
# Typst Sheet Pre-Renderer (bauhaus_riso, stripe_rfc, linear_minimal)
# ---------------------------------------------------------------------------

SAMPLE_TYPST_PAYLOAD = {
    "company_name": "MyDataValue",
    "domain": "mydatavalue.com",
    "company_url": "https://mydatavalue.com",
    "founder_name": "Alex Rivera",
    "target_role_track": "Systems & Data Engineering Intern",
    "outreach_mode": "internship",
    "doc_title": "Bounded Arrow Batch Sink & Zero-OOM Parquet Sync",
    "doc_subtitle": "Engineering Note & 30-Day Contribution Plan",
    "author_name": "Sreejesh S",
    "author_headline": "Systems & AI Infrastructure Builder · 643+ Merged CNCF & OSS PRs",
    "author_links": [{"label": "github.com/Sreejesh06", "url": "https://github.com/Sreejesh06"}],
    "human_note": "Reproduced worker RSS spike above 10M rows on issue #142; bounded 64MB Arrow ring-buffer caps peak memory.",
    "company_stand": "MyDataValue ingests high-volume customer event streams into warehouse-native Parquet tables for seed and Series A analytics teams.",
    "realtime_signals": [
        "GitHub Issue #142 (0 open PRs): Worker RSS spikes during 10M+ row Parquet compaction.",
        "Changelog v0.8: Shipped DuckDB incremental sync worker and webhook batch router.",
        "Launch HN Thread: Founders named sub-minute warehouse sync latency top Q4 priority.",
    ],
    "stack_and_architecture": [
        "Ingestion: Python asyncio workers + DuckDB / PyArrow zero-copy record batches.",
        "Storage: Partitioned S3 Parquet lakehouse with checkpoint metadata in PostgreSQL.",
    ],
    "flaws_and_gaps": [
        "Issue #142: Unbounded in-memory batch accumulation before Parquet row-group flush causes OOM kills on bursty tenants.",
        "Docs /quickstart: Retry idempotency key header missing from webhook batch snippet (duplicate row groups on 502 retry).",
    ],
    "contribution_plan": [
        {"phase": "Week 1-2", "detail": "Ship PR #142 adding bounded 64MB Arrow ring-buffer and spill-to-disk backpressure with memory ceiling tests."},
        {"phase": "Week 2-3", "detail": "Add idempotent row-group checkpointing and fix /docs quickstart retry snippet with integration harness."},
        {"phase": "Week 3-4", "detail": "Ship per-tenant throughput and p99 flush telemetry check with CI regression benchmarks."},
    ],
    "shipped_systems": [
        {"name": "Drake", "domains": ["AI & MCP Infra"], "summary": "Zero-copy streaming pipeline and MCP tool router handling 14k ops/s at p99 < 4.2ms.", "url": "https://github.com/Sreejesh06"},
        {"name": "CNCF & Open-Source Core", "domains": ["Cloud-Native"], "summary": "643+ merged upstream PRs across distributed telemetry, CLI tooling, and runtime reliability.", "url": "https://github.com/Sreejesh06"},
    ],
    "proof_metrics": ["643+ Merged OSS PRs", "5 Shipped Systems", "p99 < 4.2ms Sink Latency"],
    "call_questions": [
        "Are bursts mainly wide JSON schemas or high-cardinality event spikes per tenant?",
        "Would bounded local NVMe spill fit worker container limits before S3 multipart upload?",
    ],
}


def prepare_typst_sheets(themes_dir: Path | None) -> dict[str, str]:
    """Compile real .typ themes (including bauhaus_riso) to inline base64 PNG data URIs."""
    sheets: dict[str, str] = {}
    try:
        import typst  # type: ignore
    except ImportError:
        return sheets

    candidate_dirs: list[Path] = []
    if themes_dir and themes_dir.is_dir():
        candidate_dirs.append(themes_dir)
    repo_themes = Path(__file__).resolve().parents[1] / "src" / "themes"
    if repo_themes.is_dir():
        candidate_dirs.append(repo_themes)
    spec_themes = Path(__file__).resolve().parents[2] / "specs" / "themes"
    if spec_themes.is_dir():
        candidate_dirs.append(spec_themes)
    hq_spec_themes = Path("/Users/sreejesh/.gemini/antigravity/scratch/proofreach-hq/specs/themes")
    if hq_spec_themes.is_dir():
        candidate_dirs.append(hq_spec_themes)

    for name in ("bauhaus_riso", "stripe_rfc", "linear_minimal"):
        src_typ: Path | None = None
        for d in candidate_dirs:
            cand = d / f"{name}.typ"
            if cand.is_file():
                src_typ = cand
                break
        if not src_typ:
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
# Reusable Bauhaus Stamp Mark & Top Poster Chrome Bar (.bar)
# ---------------------------------------------------------------------------

def stamp_mark_svg(dark: bool = False) -> str:
    bg = C_NIGHT if dark else C_PAPER
    ink = C_NIGHT_INK if dark else C_INK
    sheet = C_NIGHT_S1 if dark else C_INSET
    blue = C_BLUE_DARK if dark else C_BLUE
    red = C_RED_DARK if dark else C_RED
    yellow = C_YELLOW_DARK if dark else C_YELLOW
    riso = C_RED_DARK if dark else C_BLUE
    return f"""
    <rect x="2" y="2" width="44" height="44" rx="2" fill="{bg}" stroke="{ink}" stroke-width="2.5"/>
    <path d="M 21 12 H 34 L 38.5 16.5 V 39 H 21 Z" fill="{riso}" fill-opacity="0.28"/>
    <path d="M 16 14 A 10.5 10.5 0 0 0 16 34 Z" fill="{blue}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>
    <circle cx="14.5" cy="24" r="3.2" fill="{yellow}" stroke="{ink}" stroke-width="1.6"/>
    <path d="M 19 10 H 32 L 36.5 14.5 V 37 H 19 Z" fill="{sheet}" stroke="{ink}" stroke-width="2" stroke-linejoin="round"/>
    <line x1="23" y1="18" x2="30" y2="18" stroke="{blue}" stroke-width="2" stroke-linecap="round"/>
    <line x1="23" y1="22.5" x2="32.5" y2="22.5" stroke="{C_MUTED}" stroke-width="1.8" stroke-linecap="round"/>
    <path d="M 22.5 29.5 L 26.5 33.5 L 41.5 18.5" fill="none" stroke="{red}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M 35.5 18.5 H 41.5 V 24.5" fill="none" stroke="{red}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
    """


def top_poster_bar(t: float, active_scene: int) -> str:
    steps = [
        (1, "01 INIT PROFILE"),
        (2, "02 SIGNAL RADAR"),
        (3, "03 TYPST 78MS"),
        (4, "04 TRIAGE STUDIO"),
    ]
    nav_items: list[str] = []
    px = 918
    for idx, label in steps:
        is_active = idx == active_scene
        is_done = idx < active_scene
        if is_active:
            nav_items.append(f"""
            <g transform="translate({px}, 22)">
              <rect x="3" y="3" width="228" height="38" fill="{C_INK}"/>
              <rect x="0" y="0" width="228" height="38" fill="{C_YELLOW}" stroke="{C_INK}" stroke-width="2.2"/>
              <text x="114" y="24.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" letter-spacing="0.7" fill="{C_INK}">[ {label} ]</text>
            </g>""")
        else:
            fg = C_SAGE if is_done else C_INK
            br = C_SAGE if is_done else C_MUTED
            nav_items.append(f"""
            <g transform="translate({px}, 22)">
              <rect x="0" y="0" width="228" height="38" fill="{C_SURF1}" stroke="{C_INK}" stroke-width="1.8"/>
              <text x="114" y="24.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="13" font-weight="700" letter-spacing="0.7" fill="{br}">[ <tspan fill="{fg}">{label}</tspan> ]</text>
            </g>""")
        px += 240

    prog_w = int(1860 * clamp01(t / 18.0))
    return f"""
    <!-- Top Poster Chrome Bar (.bar) -->
    <rect x="30" y="16" width="76" height="68" fill="{C_PAPER}"/>
    <g transform="translate(44, 26)">
      {stamp_mark_svg(dark=False)}
    </g>
    <line x1="106" y1="16" x2="106" y2="84" stroke="{C_INK}" stroke-width="3"/>

    <rect x="109" y="16" width="1781" height="68" fill="{C_PAPER}"/>
    <text x="134" y="58.5" font-family="{FONT_SANS}" font-size="32" font-weight="800" letter-spacing="-1.2" fill="{C_BLUE}" fill-opacity="0.25">proofreach</text>
    <text x="132" y="57" font-family="{FONT_SANS}" font-size="32" font-weight="800" letter-spacing="-1.2" fill="{C_INK}">proofreach</text>

    <rect x="322" y="32" width="194" height="34" fill="{C_RED}"/>
    <text x="419" y="54" text-anchor="middle" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" letter-spacing="0.8" fill="{C_ON_RED}">[ DRAFT-ONLY ]</text>

    <text x="538" y="54" font-family="{FONT_MONO}" font-size="13" font-weight="600" fill="{C_MUTED}">v1.2  ·  MIT Open-Core</text>

    {"".join(nav_items)}

    <!-- 3px Ink Divider + Bauhaus Red Timeline Spine -->
    <line x1="30" y1="84" x2="1890" y2="84" stroke="{C_INK}" stroke-width="3"/>
    <rect x="30" y="81" width="{prog_w}" height="4" fill="{C_RED}"/>
    """


# ---------------------------------------------------------------------------
# SCENE 1 (0.0s - 4.2s): CLI Init -> Verified ProfileV2 Poster Sheet
# ---------------------------------------------------------------------------

def render_scene_1(t: float) -> str:
    cmd = "proofreach init --resume sreejesh_cv.pdf --github Sreejesh06"
    typed_chars = int(interp(t, 0.08, 1.25, 4, len(cmd), ease_fn=lambda p: p))
    shown_cmd = html.escape(cmd[:typed_chars])
    cursor_on = (int(t * 4) % 2 == 0) or (t < 1.28)
    cursor_svg = (
        f'<rect x="{88 + len(shown_cmd) * 10.1:.1f}" y="393" width="10" height="22" fill="{C_YELLOW_DARK}"/>'
        if cursor_on and t < 1.55
        else ""
    )

    log_items = [
        (1.30, C_SAGE_DARK, "+ Parsed sreejesh_cv.pdf (text + 9 hidden LaTeX /Annots /URI links)"),
        (1.54, C_SAGE_DARK, "+ GitHub REST @Sreejesh06 (verified repos, READMEs, merged PRs)"),
        (1.78, C_YELLOW_DARK, "+ Provenance allowlist active (0 unverified metrics permitted)"),
        (2.02, C_BLUE_DARK, "+ Wrote profile.json (0600 perms · ProfileV2 schema)"),
    ]
    logs_svg = []
    for idx, (t_start, color, line) in enumerate(log_items):
        if t >= t_start:
            op = interp(t, t_start, t_start + 0.24, 0.0, 1.0, ease_tilo_fold)
            dy = interp(t, t_start, t_start + 0.24, 14.0, 0.0, ease_tilo_fold)
            ly = 478 + idx * 44 + dy
            logs_svg.append(
                f'<text x="76" y="{ly:.1f}" opacity="{op:.3f}" font-family="{FONT_MONO}" font-size="15.5" font-weight="600" fill="{color}">{html.escape(line)}</text>'
            )

    card_op = interp(t, 1.78, 2.18, 0.0, 1.0, ease_tilo_fold)
    card_sc = perceptual_scale(t, 1.78, 2.28, 0.94, 1.0, spring_critically_damped)
    card_dy = interp(t, 1.78, 2.28, 24.0, 0.0, ease_tilo_fold)

    prs_val = int(round(interp(t, 2.02, 2.82, 0.0, 643.0, ease_tilo_fold)))
    sys_val = int(round(interp(t, 2.12, 2.72, 0.0, 5.0, ease_tilo_fold)))
    exit_op = interp(t, 3.92, 4.20, 1.0, 0.0, ease_tilo_exit) if t > 3.92 else 1.0

    return f"""
    <g opacity="{exit_op:.3f}">
      <!-- Poster Header Strip (y=87..228) with .spine 01 Node -->
      <rect x="30" y="87" width="1860" height="141" fill="{C_SURF1}"/>
      <line x1="30" y1="228" x2="1890" y2="228" stroke="{C_INK}" stroke-width="3"/>
      <rect x="82" y="87" width="4" height="141" fill="{C_RED}"/>
      <circle cx="84" cy="157" r="24" fill="{C_RED}" stroke="{C_INK}" stroke-width="2.5"/>
      <text x="84" y="162.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="16" font-weight="700" fill="{C_ON_RED}">01</text>

      <text x="132" y="132" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" letter-spacing="1.0" fill="{C_RED}">STEP 01  ·  60-SECOND ZERO-OAUTH ONBOARDING</text>
      <text x="134" y="185" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.6" fill="{C_BLUE}" fill-opacity="0.22">Ground every claim in verified code and resume links.</text>
      <text x="132" y="183" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.6" fill="{C_INK}">Ground every claim in verified code and resume links.</text>

      <!-- Vertical Poster Split (x=948) -->
      <line x1="948" y1="228" x2="948" y2="958" stroke="{C_INK}" stroke-width="3"/>

      <!-- LEFT CELL: Dark Charcoal CLI Window -->
      <rect x="30" y="231" width="918" height="727" fill="{C_PAPER}"/>
      <g>
        <rect x="64" y="274" width="846" height="632" fill="{C_INK}"/>
        <rect x="56" y="266" width="846" height="632" fill="{C_NIGHT}" stroke="{C_INK}" stroke-width="3"/>
        <rect x="56" y="266" width="846" height="52" fill="{C_NIGHT_S1}"/>
        <line x1="56" y1="318" x2="902" y2="318" stroke="{C_NIGHT_S2}" stroke-width="2"/>
        <rect x="78" y="284" width="14" height="14" fill="{C_RED_DARK}"/>
        <rect x="98" y="284" width="14" height="14" fill="{C_YELLOW_DARK}"/>
        <rect x="118" y="284" width="14" height="14" fill="{C_BLUE_DARK}"/>
        <text x="479" y="298" text-anchor="middle" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" fill="{C_NIGHT_MUTED}">[ ZSH ]  proofreach init  ·  zero OAuth</text>

        <!-- Prompt Box -->
        <rect x="76" y="340" width="806" height="92" fill="#0d0c0a" stroke="{C_NIGHT_S2}" stroke-width="2"/>
        <text x="92" y="370" font-family="{FONT_MONO}" font-size="13" font-weight="600" fill="{C_NIGHT_MUTED}">~/projects/proofreach</text>
        <text x="72" y="411" font-family="{FONT_MONO}" font-size="16.5" font-weight="700" fill="{C_RED_DARK}">  $</text>
        <text x="108" y="411" font-family="{FONT_MONO}" font-size="16.5" font-weight="700" fill="{C_NIGHT_INK}">{shown_cmd}</text>
        {cursor_svg}

        {"".join(logs_svg)}

        <!-- Bottom Skill/MCP Banner -->
        <rect x="76" y="814" width="806" height="58" fill="{C_YELLOW_DARK}"/>
        <text x="98" y="849" font-family="{FONT_MONO}" font-size="14.5" font-weight="700" fill="{C_INK}">[ READY ]  Works inside Claude Code, Cursor, Codex &amp; Antigravity ($0 keys)</text>
      </g>

      <!-- RIGHT CELL: Warm Ivory ProfileV2 Provenance Poster Card -->
      <rect x="951" y="231" width="939" height="727" fill="{C_SURF1}"/>
      <g opacity="{card_op:.3f}" transform="translate(1420, {588 + card_dy:.1f}) scale({card_sc:.4f}) translate(-430, -316)">
        <rect x="8" y="8" width="860" height="632" fill="{C_INK}"/>
        <rect x="0" y="0" width="860" height="632" fill="{C_INSET}" stroke="{C_INK}" stroke-width="3"/>

        <!-- Top Provenance Strip -->
        <rect x="0" y="0" width="860" height="54" fill="{C_BLUE}"/>
        <line x1="0" y1="54" x2="860" y2="54" stroke="{C_INK}" stroke-width="2.5"/>
        <text x="28" y="34" font-family="{FONT_MONO}" font-size="14" font-weight="700" letter-spacing="0.8" fill="{C_ON_RED}">[ PROFILEV2 · PROVENANCE ALLOWLISTED ]</text>
        <text x="832" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" fill="{C_YELLOW_DARK}">@Sreejesh06</text>

        <text x="32" y="106" font-family="{FONT_SANS}" font-size="34" font-weight="800" letter-spacing="-0.9" fill="{C_INK}">Sreejesh S</text>
        <text x="32" y="136" font-family="{FONT_SANS}" font-size="17" font-weight="600" fill="{C_MUTED}">Systems, AI Agents &amp; Cloud-Native Infrastructure  ·  github.com/Sreejesh06</text>
        <line x1="32" y1="158" x2="828" y2="158" stroke="{C_INK}" stroke-width="2"/>

        <!-- 3 Bauhaus Primary Metric Tiles (tabular-nums) -->
        <g transform="translate(32, 180)">
          <rect x="4" y="4" width="252" height="150" fill="{C_INK}"/>
          <rect x="0" y="0" width="252" height="150" fill="{C_YELLOW}" stroke="{C_INK}" stroke-width="2.4"/>
          <text x="20" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{C_INK}">MERGED UPSTREAM</text>
          <text x="20" y="96" font-family="{FONT_MONO}" font-size="52" font-weight="800" fill="{C_INK}">{prs_val}+</text>
          <text x="20" y="128" font-family="{FONT_SANS}" font-size="15.5" font-weight="700" fill="{C_INK}">CNCF &amp; Core OSS PRs</text>

          <rect x="276" y="4" width="252" height="150" fill="{C_INK}"/>
          <rect x="272" y="0" width="252" height="150" fill="{C_BLUE}" stroke="{C_INK}" stroke-width="2.4"/>
          <text x="292" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{C_ON_RED}">SHIPPED WORK</text>
          <text x="292" y="96" font-family="{FONT_MONO}" font-size="52" font-weight="800" fill="{C_ON_RED}">{sys_val}</text>
          <text x="292" y="128" font-family="{FONT_SANS}" font-size="15.5" font-weight="700" fill="{C_ON_RED}">Production Repos</text>

          <rect x="548" y="4" width="252" height="150" fill="{C_INK}"/>
          <rect x="544" y="0" width="252" height="150" fill="{C_SAGE_BG}" stroke="{C_INK}" stroke-width="2.4"/>
          <text x="564" y="34" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{C_SAGE}">AGENT SKILL &amp; MCP</text>
          <text x="564" y="96" font-family="{FONT_MONO}" font-size="52" font-weight="800" fill="{C_SAGE}">$0</text>
          <text x="564" y="128" font-family="{FONT_SANS}" font-size="15.5" font-weight="700" fill="{C_INK}">Extra LLM API Keys</text>
        </g>

        <!-- tilo.so dt ·· dd Monospace Index Rows -->
        <g transform="translate(32, 368)">
          <text x="0" y="20" font-family="{FONT_MONO}" font-size="13" font-weight="700" letter-spacing="0.8" fill="{C_RED}">INDEXED PROVENANCE ROWS</text>
          <line x1="0" y1="32" x2="796" y2="32" stroke="{C_INK}" stroke-width="2"/>

          <text x="0" y="64" font-family="{FONT_MONO}" font-size="15" font-weight="600" fill="{C_MUTED}">repos ··</text>
          <text x="136" y="64" font-family="{FONT_MONO}" font-size="15" font-weight="700" fill="{C_INK}">Drake  ·  ContextOps  ·  Finance-RAG  ·  Kaaval  ·  Aegis</text>
          <line x1="0" y1="80" x2="796" y2="80" stroke="{C_HAIRLINE}" stroke-width="1.5"/>

          <text x="0" y="112" font-family="{FONT_MONO}" font-size="15" font-weight="600" fill="{C_MUTED}">metrics ··</text>
          <text x="136" y="112" font-family="{FONT_MONO}" font-size="15" font-weight="700" fill="{C_INK}">14k ops/s  ·  p99 &lt; 4.2ms  ·  9 PDF /Annots verified</text>
          <line x1="0" y1="128" x2="796" y2="128" stroke="{C_HAIRLINE}" stroke-width="1.5"/>

          <text x="0" y="160" font-family="{FONT_MONO}" font-size="15" font-weight="600" fill="{C_MUTED}">guard ··</text>
          <text x="136" y="160" font-family="{FONT_MONO}" font-size="15" font-weight="700" fill="{C_SAGE}">70-95w plain text  ·  no-ai-slop lint  ·  10/day cap</text>
        </g>
      </g>

      <!-- Bottom Coral + Yellow Strip (y=958..1064) -->
      <line x1="30" y1="958" x2="1890" y2="958" stroke="{C_INK}" stroke-width="3"/>
      <rect x="30" y="961" width="664" height="89" fill="{C_RED}"/>
      <text x="58" y="1013" font-family="{FONT_SANS}" font-size="22" font-weight="800" fill="{C_ON_RED}">Zero fabricated metrics. Every number maps to code.</text>
      <line x1="694" y1="958" x2="694" y2="1050" stroke="{C_INK}" stroke-width="3"/>
      <rect x="697" y="961" width="1193" height="89" fill="{C_YELLOW}"/>
      <text x="730" y="1012" font-family="{FONT_MONO}" font-size="16.5" font-weight="700" fill="{C_INK}">input ·· cv.pdf + @github&#160;&#160;&#160;|&#160;&#160;&#160;perms ·· 0600 local&#160;&#160;&#160;|&#160;&#160;&#160;oauth ·· none required</text>
    </g>
    """


# ---------------------------------------------------------------------------
# SCENE 2 (4.2s - 9.0s): Live Signal Harvester & Bayer 4x4 Signal Radar
# ---------------------------------------------------------------------------

def render_scene_2(t: float) -> str:
    st = t - 4.2
    enter_op = interp(st, 0.0, 0.28, 0.0, 1.0, ease_tilo_fold)
    exit_op = interp(t, 8.72, 9.00, 1.0, 0.0, ease_tilo_exit) if t > 8.72 else 1.0
    op = enter_op * exit_op

    cmd = "proofreach research https://mydatavalue.com --mode internship"
    typed_n = int(interp(st, 0.05, 1.12, 6, len(cmd), ease_fn=lambda p: p))
    shown_cmd = html.escape(cmd[:typed_n])

    signals = [
        (1.18, "GITHUB #142", C_YELLOW, C_INK, "Worker RSS memory spike on 10M+ Parquet flush", "0 OPEN PRS"),
        (1.72, "/DOCS AUDIT", C_BLUE, C_ON_RED, "/docs/quickstart missing retry idempotency header", "TINY-FIX WEDGE"),
        (2.26, "LAUNCH HN", C_SAGE, C_ON_RED, "Founders named sub-minute DuckDB sync top Q4 goal", "LIVE THREAD"),
        (2.80, "PROOF MATCH", C_RED, C_ON_RED, "Mapped to Drake bounded 64MB Arrow sink (p99 < 4.2ms)", "ALLOWLISTED"),
    ]
    cards_svg = []
    for idx, (t_in, tag, pill_bg, pill_fg, desc, right_pill) in enumerate(signals):
        if st >= t_in:
            c_op = interp(st, t_in, t_in + 0.30, 0.0, 1.0, ease_tilo_fold)
            c_dx = interp(st, t_in, t_in + 0.30, -24.0, 0.0, ease_tilo_fold)
            cy = 442 + idx * 110
            cards_svg.append(f"""
            <g opacity="{c_op:.3f}" transform="translate({62 + c_dx:.1f}, {cy})">
              <rect x="4" y="4" width="888" height="92" fill="{C_INK}"/>
              <rect x="0" y="0" width="888" height="92" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2.4"/>
              <rect x="16" y="14" width="148" height="26" fill="{pill_bg}" stroke="{C_INK}" stroke-width="1.6"/>
              <text x="90" y="32" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{pill_fg}">{html.escape(tag)}</text>
              <text x="180" y="32" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_RED}">[ {html.escape(right_pill)} ]</text>
              <text x="16" y="68" font-family="{FONT_SANS}" font-size="18.5" font-weight="700" fill="{C_INK}">{html.escape(desc)}</text>
            </g>""")

    cx, cy = 416, 304
    step_idx = int((st * 8.0)) % 24
    ring_svg = RADAR_RING_STEPS[step_idx]
    angle_rad = math.radians((step_idx * 15.0) % 360.0)
    bx = cx + 174 * math.cos(angle_rad)
    by = cy + 174 * math.sin(angle_rad)

    nodes = [
        (1.24, cx + 112, cy - 92, C_YELLOW, C_INK, "GH #142 · 0 PRs"),
        (1.78, cx - 126, cy - 68, C_BLUE, C_ON_RED, "/docs/quickstart"),
        (2.32, cx - 108, cy + 98, C_SAGE, C_ON_RED, "Launch HN Thread"),
        (2.86, cx + 114, cy + 92, C_RED, C_ON_RED, "Drake Sink Match"),
    ]
    nodes_svg = []
    for t_lock, nx, ny, nbg, nfg, nlabel in nodes:
        if st >= t_lock:
            n_op = interp(st, t_lock, t_lock + 0.25, 0.0, 1.0, ease_tilo_fold)
            n_sc = perceptual_scale(st, t_lock, t_lock + 0.32, 0.88, 1.0, spring_critically_damped)
            nodes_svg.append(f"""
            <g opacity="{n_op:.3f}" transform="translate({nx}, {ny}) scale({n_sc:.3f})">
              <circle cx="0" cy="0" r="8" fill="{nbg}" stroke="{C_INK}" stroke-width="2.5"/>
              <rect x="-86" y="14" width="178" height="28" fill="{C_INK}"/>
              <rect x="-90" y="10" width="178" height="28" fill="{nbg}" stroke="{C_INK}" stroke-width="2"/>
              <text x="-1" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{nfg}">{html.escape(nlabel)}</text>
            </g>""")

    return f"""
    <g opacity="{op:.3f}">
      <!-- Poster Header Strip -->
      <rect x="30" y="87" width="1860" height="141" fill="{C_SURF1}"/>
      <line x1="30" y1="228" x2="1890" y2="228" stroke="{C_INK}" stroke-width="3"/>
      <rect x="82" y="87" width="4" height="141" fill="{C_RED}"/>
      <circle cx="84" cy="157" r="24" fill="{C_RED}" stroke="{C_INK}" stroke-width="2.5"/>
      <text x="84" y="162.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="16" font-weight="700" fill="{C_ON_RED}">02</text>

      <text x="132" y="132" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" letter-spacing="1.0" fill="{C_BLUE}">STEP 02  ·  PUBLIC SURFACE &amp; UNCLAIMED ISSUE RADAR</text>
      <text x="134" y="185" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.6" fill="{C_RED}" fill-opacity="0.22">Skip generic intros. Lock onto live codebase bottlenecks.</text>
      <text x="132" y="183" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.6" fill="{C_INK}">Skip generic intros. Lock onto live codebase bottlenecks.</text>

      <line x1="1018" y1="228" x2="1018" y2="958" stroke="{C_INK}" stroke-width="3"/>

      <!-- LEFT CELL: Harvester Feed -->
      <rect x="30" y="231" width="988" height="727" fill="{C_PAPER}"/>
      <rect x="66" y="266" width="888" height="146" fill="{C_INK}"/>
      <rect x="60" y="260" width="888" height="146" fill="{C_NIGHT}" stroke="{C_INK}" stroke-width="2.6"/>
      <text x="84" y="300" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_YELLOW_DARK}">TARGET ·· https://mydatavalue.com&#160;&#160;|&#160;&#160;MODE ·· internship&#160;&#160;|&#160;&#160;SSRF GUARD ·· ON</text>
      <line x1="84" y1="318" x2="924" y2="318" stroke="{C_NIGHT_S2}" stroke-width="2"/>
      <text x="84" y="366" font-family="{FONT_MONO}" font-size="17" font-weight="700" fill="{C_RED_DARK}">$ <tspan fill="{C_NIGHT_INK}">{shown_cmd}</tspan></text>

      {"".join(cards_svg)}

      <!-- RIGHT CELL: Bayer 4x4 Pixel-Dithered Signal Ring -->
      <rect x="1021" y="231" width="869" height="727" fill="{C_SURF1}"/>
      <g transform="translate(1039, 254)">
        <rect x="6" y="6" width="832" height="674" fill="{C_INK}"/>
        <rect x="0" y="0" width="832" height="674" fill="{C_PAPER}" stroke="{C_INK}" stroke-width="2.6"/>
        <rect x="0" y="0" width="832" height="52" fill="{C_NIGHT}"/>
        <text x="24" y="32" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" fill="{C_NIGHT_INK}">[ BAYER SIGNAL RING ]  mydatavalue.com</text>
        <text x="808" y="32" text-anchor="end" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_YELLOW_DARK}">ZERO BROWSER SCRAPING</text>

        <!-- Crosshairs & Inner Circles -->
        <circle cx="{cx}" cy="{cy}" r="190" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2.2"/>
        <circle cx="{cx}" cy="{cy}" r="122" fill="none" stroke="{C_HAIRLINE}" stroke-width="1.6" stroke-dasharray="6 6"/>
        <circle cx="{cx}" cy="{cy}" r="62" fill="none" stroke="{C_HAIRLINE}" stroke-width="1.6"/>
        <line x1="{cx - 205}" y1="{cy}" x2="{cx + 205}" y2="{cy}" stroke="{C_HAIRLINE}" stroke-width="1.5"/>
        <line x1="{cx}" y1="{cy - 205}" x2="{cx}" y2="{cy + 205}" stroke="{C_HAIRLINE}" stroke-width="1.5"/>

        <!-- Bayer 4x4 Dithered Ring + Vector Sweep Needle -->
        {ring_svg}
        <line x1="{cx}" y1="{cy}" x2="{bx:.1f}" y2="{by:.1f}" stroke="{C_INK}" stroke-width="3" stroke-linecap="round"/>
        <circle cx="{cx}" cy="{cy}" r="9" fill="{C_RED}" stroke="{C_INK}" stroke-width="2.5"/>

        {"".join(nodes_svg)}

        <rect x="28" y="592" width="776" height="54" fill="{C_YELLOW}" stroke="{C_INK}" stroke-width="2.2"/>
        <text x="416" y="625" text-anchor="middle" font-family="{FONT_MONO}" font-size="14.5" font-weight="700" fill="{C_INK}">[ LOCKED ]  Issue #142 (0 PRs) + /docs retry wedge -&gt; compiling Typst PDF</text>
      </g>

      <!-- Bottom Strip -->
      <line x1="30" y1="958" x2="1890" y2="958" stroke="{C_INK}" stroke-width="3"/>
      <rect x="30" y="961" width="680" height="89" fill="{C_BLUE}"/>
      <text x="64" y="1014" font-family="{FONT_SANS}" font-size="23" font-weight="800" fill="{C_ON_RED}">Checks cross-referenced PRs before claiming an issue.</text>
      <line x1="710" y1="958" x2="710" y2="1050" stroke="{C_INK}" stroke-width="3"/>
      <rect x="713" y="961" width="1177" height="89" fill="{C_PAPER}"/>
      <text x="746" y="1012" font-family="{FONT_MONO}" font-size="16.5" font-weight="700" fill="{C_INK}">sources ·· github rest / hn / docs&#160;&#160;&#160;|&#160;&#160;&#160;dom-strip ·· hidden prompt-injection removed</text>
    </g>
    """


# ---------------------------------------------------------------------------
# SCENE 3 (9.0s - 14.0s): Smooth Zoom Reveal of Real Compiled Typst PDFs
# ---------------------------------------------------------------------------

def fallback_rfc_sheet_svg(theme_key: str) -> str:
    is_riso = theme_key == "bauhaus_riso"
    bg = "#f0e9d8" if is_riso else "#ffffff"
    bar = C_RED if is_riso else C_BLUE
    return f"""
    <rect x="0" y="0" width="760" height="984" fill="{bg}"/>
    <rect x="32" y="32" width="696" height="104" fill="{bar}"/>
    <text x="56" y="78" font-family="{FONT_SANS}" font-size="26" font-weight="800" fill="{C_ON_RED}">Bounded Arrow Batch Sink &amp; Zero-OOM Parquet Sync</text>
    <text x="56" y="112" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="{C_ON_RED}">THEME: {html.escape(theme_key.upper())}  ·  MYDATAVALUE</text>
    """


def render_scene_3(t: float, sheets: dict[str, str]) -> str:
    st = t - 9.0
    enter_op = interp(st, 0.0, 0.28, 0.0, 1.0, ease_tilo_fold)
    exit_op = interp(t, 13.72, 14.00, 1.0, 0.0, ease_tilo_exit) if t > 13.72 else 1.0
    op = enter_op * exit_op

    # Lead with the new tilo.so-styled bauhaus_riso theme!
    if st < 1.85:
        active_idx = 0
        theme_key = "bauhaus_riso"
        ms = 76
        local_t = st
    elif st < 3.45:
        active_idx = 1
        theme_key = "stripe_rfc"
        ms = 78
        local_t = st - 1.85
    else:
        active_idx = 2
        theme_key = "linear_minimal"
        ms = 74
        local_t = st - 3.45

    base_zoom = perceptual_scale(st, 0.0, 4.8, 0.92, 1.03, ease_tilo_fold)
    swap_pop = perceptual_scale(local_t, 0.0, 0.32, 0.96, 1.0, spring_critically_damped)
    zoom = base_zoom * swap_pop
    pan_y = interp(st, 0.0, 4.8, 28.0, 2.0, ease_tilo_fold)

    theme_tabs = [
        ("bauhaus_riso", "01 · Bauhaus Riso", "Warm #f0e9d8 newsprint + red spine nodes", "76ms"),
        ("stripe_rfc", "02 · Stripe RFC", "Engineering note header + cobalt summary", "78ms"),
        ("linear_minimal", "03 · Linear Minimal", "Swiss monochrome memo + left rail indices", "74ms"),
    ]
    tabs_svg = []
    for idx, (_key, name, desc, lat) in enumerate(theme_tabs):
        is_sel = idx == active_idx
        ty = 368 + idx * 116
        if is_sel:
            tabs_svg.append(f"""
            <g transform="translate(64, {ty})">
              <rect x="6" y="6" width="584" height="98" fill="{C_INK}"/>
              <rect x="0" y="0" width="584" height="98" fill="{C_YELLOW}" stroke="{C_INK}" stroke-width="2.6"/>
              <text x="24" y="40" font-family="{FONT_SANS}" font-size="22" font-weight="800" fill="{C_INK}">{name}</text>
              <rect x="464" y="16" width="98" height="30" fill="{C_INK}"/>
              <text x="513" y="36" text-anchor="middle" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" fill="{C_YELLOW_DARK}">{lat}</text>
              <text x="24" y="74" font-family="{FONT_SANS}" font-size="15.5" font-weight="600" fill="{C_INK}">{desc}</text>
            </g>""")
        else:
            tabs_svg.append(f"""
            <g transform="translate(64, {ty})">
              <rect x="0" y="0" width="584" height="98" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2"/>
              <text x="24" y="40" font-family="{FONT_SANS}" font-size="21" font-weight="700" fill="{C_INK}">{name}</text>
              <rect x="464" y="16" width="98" height="30" fill="{C_SURF2}" stroke="{C_INK}" stroke-width="1.5"/>
              <text x="513" y="36" text-anchor="middle" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_INK}">{lat}</text>
              <text x="24" y="74" font-family="{FONT_SANS}" font-size="15" font-weight="500" fill="{C_MUTED}">{desc}</text>
            </g>""")

    sheet_uri = sheets.get(theme_key)
    sheet_inner = (
        f'<image href="{sheet_uri}" x="0" y="0" width="760" height="984" preserveAspectRatio="xMidYMin meet"/>'
        if sheet_uri
        else fallback_rfc_sheet_svg(theme_key)
    )

    return f"""
    <g opacity="{op:.3f}">
      <!-- Left Poster Column (x=30..704) -->
      <rect x="30" y="87" width="674" height="963" fill="{C_PAPER}"/>
      <line x1="704" y1="84" x2="704" y2="1050" stroke="{C_INK}" stroke-width="3"/>

      <!-- Spine 03 Badge -->
      <circle cx="88" cy="144" r="24" fill="{C_RED}" stroke="{C_INK}" stroke-width="2.5"/>
      <text x="88" y="149.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="16" font-weight="700" fill="{C_ON_RED}">03</text>
      <text x="128" y="150" font-family="{FONT_MONO}" font-size="14" font-weight="700" letter-spacing="0.9" fill="{C_RED}">SANDBOXED LOCAL TYPST ENGINE</text>

      <text x="66" y="218" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.6" fill="{C_INK}">1-page engineering</text>
      <text x="66" y="268" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.6" fill="{C_BLUE}">notes in {ms}ms.</text>
      <text x="66" y="310" font-family="{FONT_SANS}" font-size="17.5" font-weight="600" fill="{C_MUTED}">5 anti-fingerprint themes  ·  zero Google Docs OAuth</text>
      <text x="66" y="338" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="{C_SAGE}">[ REAL COMPILED TYPST 0.15 PDF PREVIEW -&gt; ]</text>

      {"".join(tabs_svg)}

      <!-- Sandbox Contract Callout -->
      <g transform="translate(64, 738)">
        <rect x="6" y="6" width="584" height="270" fill="{C_INK}"/>
        <rect x="0" y="0" width="584" height="270" fill="{C_NIGHT}" stroke="{C_INK}" stroke-width="2.5"/>
        <rect x="0" y="0" width="584" height="44" fill="{C_RED}"/>
        <text x="22" y="28" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_ON_RED}">[ ZERO-INJECTION SANDBOX CONTRACT ]</text>
        <text x="22" y="84" font-family="{FONT_MONO}" font-size="14.5" font-weight="700" fill="{C_YELLOW_DARK}">typst.compile(root=iso_tmp, sys_inputs=...)</text>
        <text x="22" y="122" font-family="{FONT_SANS}" font-size="16" fill="{C_NIGHT_INK}">Scraped text enters strictly as byte-decoded JSON.</text>
        <text x="22" y="150" font-family="{FONT_SANS}" font-size="16" fill="{C_NIGHT_MUTED}">Blocks #include LFI, $math syntax panics, and</text>
        <text x="22" y="178" font-family="{FONT_SANS}" font-size="16" fill="{C_NIGHT_MUTED}">raw javascript: links via safe-link() allowlist.</text>
        <text x="22" y="232" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" fill="{C_SAGE_DARK}">pages ·· 1&#160;&#160;&#160;|&#160;&#160;&#160;warnings ·· 0&#160;&#160;&#160;|&#160;&#160;&#160;network ·· offline</text>
      </g>

      <!-- Center PDF Drafting Stage (x=707..1713) -->
      <defs>
        <clipPath id="pdf-stage-clip">
          <rect x="707" y="87" width="1006" height="963"/>
        </clipPath>
        <clipPath id="s3-art-clip">
          <rect x="1716" y="87" width="174" height="963"/>
        </clipPath>
      </defs>
      <rect x="707" y="87" width="1006" height="963" fill="{C_NIGHT_S1}"/>

      <g clip-path="url(#pdf-stage-clip)">
        <g transform="translate(1210, {568 + pan_y:.2f}) scale({zoom:.4f}) translate(-380, -455)">
          <rect x="12" y="12" width="764" height="988" fill="#000000" fill-opacity="0.65"/>
          <rect x="-3" y="-3" width="766" height="990" fill="#ffffff" stroke="{C_INK}" stroke-width="3"/>
          {sheet_inner}
        </g>

        <!-- Brutalist Stamp Badge -->
        <g transform="translate(1414, 976)">
          <rect x="5" y="5" width="268" height="46" fill="#000000"/>
          <rect x="0" y="0" width="268" height="46" fill="{C_YELLOW_DARK}" stroke="{C_INK}" stroke-width="2.5"/>
          <text x="134" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="14.5" font-weight="700" fill="{C_INK}">[ COMPILED IN {ms}MS ]</text>
        </g>
      </g>

      <!-- Right Bayer-Dithered Bauhaus Art Strip (x=1716..1890) -->
      <line x1="1713" y1="84" x2="1713" y2="1050" stroke="{C_INK}" stroke-width="3"/>
      <g clip-path="url(#s3-art-clip)">
        <rect x="1716" y="87" width="174" height="963" fill="{C_INK}"/>
        {STATIC_SCENE3_ART}
      </g>
    </g>
    """


# ---------------------------------------------------------------------------
# SCENE 4 (14.0s - 18.0s): [ TRIAGE ] Studio -> [ OPEN GMAIL ↗ ] + Closing Poster
# ---------------------------------------------------------------------------

def render_scene_4(t: float, sheets: dict[str, str]) -> str:
    st = t - 14.0
    enter_op = interp(st, 0.0, 0.26, 0.0, 1.0, ease_tilo_fold)
    studio_op = enter_op * (interp(t, 16.18, 16.48, 1.0, 0.0, ease_tilo_exit) if t > 16.18 else 1.0)

    # Cursor glides to [ OPEN GMAIL ↗ ] button (center ~ 845, 922) and depresses brutalist offset shadow!
    cur_x = interp(st, 0.32, 1.28, 1140.0, 880.0, ease_tilo_fold)
    cur_y = interp(st, 0.32, 1.28, 995.0, 924.0, ease_tilo_fold)
    is_pressed = 1.32 <= st <= 1.68
    btn_dx = 4.0 if (1.34 <= st <= 1.56) else 0.0
    btn_dy = 4.0 if (1.34 <= st <= 1.56) else 0.0
    btn_bg = C_BLUE if is_pressed else C_RED
    click_ring_op = interp(st, 1.35, 1.72, 0.95, 0.0, ease_tilo_fold) if is_pressed else 0.0

    sheet_uri = sheets.get("bauhaus_riso") or sheets.get("stripe_rfc")
    mini_pdf = (
        f'<image href="{sheet_uri}" x="28" y="82" width="438" height="568" preserveAspectRatio="xMidYMin meet"/>'
        if sheet_uri
        else f'<rect x="28" y="82" width="438" height="568" fill="{C_PAPER}"/>'
    )

    studio_layer = ""
    if studio_op > 0.005:
        studio_layer = f"""
        <g opacity="{studio_op:.3f}">
          <!-- Operational Studio App Bar (y=87..146) -->
          <rect x="30" y="87" width="1860" height="59" fill="{C_SURF1}"/>
          <line x1="30" y1="146" x2="1890" y2="146" stroke="{C_INK}" stroke-width="2.5"/>
          <g font-family="{FONT_MONO}" font-size="13" font-weight="700" letter-spacing="0.8">
            <text x="58" y="122" fill="{C_MUTED}">[ OVERVIEW ]</text>
            <rect x="194" y="99" width="128" height="34" fill="{C_INK}"/>
            <text x="258" y="121" text-anchor="middle" fill="{C_PAPER}">[ TRIAGE ]</text>
            <text x="348" y="122" fill="{C_MUTED}">[ PIPELINE ]</text>
            <text x="488" y="122" fill="{C_MUTED}">[ SLOP CHECK ]</text>
          </g>
          <text x="1160" y="122" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_MUTED}">127.0.0.1:7842  ·  Host/Origin/CSRF Guarded</text>
          <rect x="1584" y="99" width="282" height="34" fill="{C_SAGE_BG}" stroke="{C_SAGE}" stroke-width="1.8"/>
          <text x="1725" y="121" text-anchor="middle" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_SAGE}">DAILY SEND CAP: 3 / 10</text>

          <!-- 3-Pane Operational Triage Workspace (y=148..1050) -->
          <!-- LEFT RAIL (x=30..418) -->
          <rect x="30" y="148" width="388" height="902" fill="{C_SURF1}"/>
          <line x1="418" y1="146" x2="418" y2="1050" stroke="{C_INK}" stroke-width="2"/>
          <text x="54" y="186" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" letter-spacing="0.8" fill="{C_MUTED}">QUEUE  ·  3 DRAFTS READY</text>

          <!-- Active Queue Item -->
          <g transform="translate(48, 206)">
            <rect x="4" y="4" width="352" height="118" fill="{C_INK}"/>
            <rect x="0" y="0" width="352" height="118" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2.2"/>
            <rect x="0" y="0" width="7" height="118" fill="{C_RED}"/>
            <text x="22" y="34" font-family="{FONT_SANS}" font-size="19" font-weight="800" fill="{C_INK}">MyDataValue</text>
            <text x="334" y="33" text-anchor="end" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{C_SAGE}">86W · 0 SLOP</text>
            <text x="22" y="60" font-family="{FONT_MONO}" font-size="12.5" font-weight="600" fill="{C_MUTED}">Alex Rivera · Seed · Data Infra</text>
            <rect x="22" y="76" width="128" height="24" fill="{C_YELLOW}" stroke="{C_INK}" stroke-width="1.4"/>
            <text x="86" y="92" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{C_INK}">GH #142 (0 PRS)</text>
            <rect x="160" y="76" width="114" height="24" fill="{C_BLUE}"/>
            <text x="217" y="92" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{C_ON_RED}">BAUHAUS_RISO</text>
          </g>

          <g transform="translate(48, 344)">
            <rect x="0" y="0" width="352" height="94" fill="{C_PAPER}" stroke="{C_HAIRLINE}" stroke-width="1.6"/>
            <text x="20" y="34" font-family="{FONT_SANS}" font-size="17" font-weight="700" fill="{C_INK}">TraceGrid</text>
            <text x="334" y="33" text-anchor="end" font-family="{FONT_MONO}" font-size="12" font-weight="600" fill="{C_MUTED}">82W · DRAFTED</text>
            <text x="20" y="62" font-family="{FONT_MONO}" font-size="12" fill="{C_MUTED}">YC F25 · 2 open issues · stripe_rfc</text>
          </g>

          <g transform="translate(48, 454)">
            <rect x="0" y="0" width="352" height="94" fill="{C_PAPER}" stroke="{C_HAIRLINE}" stroke-width="1.6"/>
            <text x="20" y="34" font-family="{FONT_SANS}" font-size="17" font-weight="700" fill="{C_INK}">Kerno Labs</text>
            <text x="334" y="33" text-anchor="end" font-family="{FONT_MONO}" font-size="12" font-weight="600" fill="{C_MUTED}">79W · DRAFTED</text>
            <text x="20" y="62" font-family="{FONT_MONO}" font-size="12" fill="{C_MUTED}">Launch HN · /docs fix · linear_minimal</text>
          </g>

          <rect x="48" y="972" width="352" height="52" fill="{C_PAPER}" stroke="{C_INK}" stroke-width="1.8"/>
          <text x="224" y="1003" text-anchor="middle" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_INK}">[J/K] QUEUE  ·  [T] THEME  ·  [?] KEYS</text>

          <!-- CENTER EDITOR PANE (x=420..1388) -->
          <rect x="420" y="148" width="968" height="902" fill="{C_PAPER}"/>
          <line x1="1388" y1="146" x2="1388" y2="1050" stroke="{C_INK}" stroke-width="2"/>

          <g transform="translate(454, 178)">
            <!-- Sage no-ai-slop Clean Strip -->
            <rect x="0" y="0" width="900" height="58" fill="{C_SAGE_BG}" stroke="{C_SAGE}" stroke-width="2.2"/>
            <rect x="0" y="0" width="10" height="58" fill="{C_SAGE}"/>
            <text x="28" y="36" font-family="{FONT_MONO}" font-size="16.5" font-weight="700" fill="{C_SAGE}">86 words  ·  0 no-ai-slop findings  ·  Draft-only guardrail active</text>
            <text x="878" y="35" text-anchor="end" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_INK}">70-95W TARGET</text>

            <!-- To / Subject Row -->
            <rect x="0" y="76" width="900" height="48" fill="{C_INSET}" stroke="{C_INK}" stroke-width="1.8"/>
            <text x="20" y="106" font-family="{FONT_MONO}" font-size="14" font-weight="600" fill="{C_MUTED}">to ·· <tspan fill="{C_INK}" font-weight="700">alex@mydatavalue.com</tspan>&#160;&#160;&#160;|&#160;&#160;&#160;subject ·· <tspan fill="{C_INK}" font-weight="700">bounded arrow ring-buffer for issue #142</tspan></text>

            <!-- Human Note Strip -->
            <rect x="0" y="136" width="900" height="46" fill="#faecc8" stroke="{C_INK}" stroke-width="1.6"/>
            <text x="20" y="165" font-family="{FONT_MONO}" font-size="13.5" font-weight="700" fill="{C_INK}">note ·· Reproduced worker RSS spike above 10M Parquet rows locally</text>

            <!-- Plain-Text Draft Canvas (inset, 0 em-dashes, 0 slop) -->
            <rect x="0" y="198" width="900" height="432" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2.2"/>
            <text x="32" y="248" font-family="{FONT_SANS}" font-size="20" font-weight="600" fill="{C_INK}">Hi Alex,</text>
            <text x="32" y="294" font-family="{FONT_SANS}" font-size="19.5" fill="{C_INK}">Saw open issue #142 on worker RSS spikes when flushing 10M+ row</text>
            <text x="32" y="326" font-family="{FONT_SANS}" font-size="19.5" fill="{C_INK}">Parquet batches right after your DuckDB sync launch on HN.</text>

            <text x="32" y="376" font-family="{FONT_SANS}" font-size="19.5" fill="{C_INK}">I hit the same memory ceiling building Drake (14k ops/s, p99 &lt; 4.2ms)</text>
            <text x="32" y="408" font-family="{FONT_SANS}" font-size="19.5" fill="{C_INK}">and wrote a 1-page engineering note mapping a bounded 64MB Arrow</text>
            <text x="32" y="440" font-family="{FONT_SANS}" font-size="19.5" fill="{C_INK}">ring-buffer and webhook retry idempotency test for MyDataValue.</text>

            <text x="32" y="490" font-family="{FONT_SANS}" font-size="19.5" fill="{C_INK}">Open to me sending a PR on #142 this week as an internship trial?</text>
            <text x="32" y="544" font-family="{FONT_MONO}" font-size="16" font-weight="600" fill="{C_MUTED}">Sreejesh  ·  github.com/Sreejesh06</text>

            <text x="4" y="668" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="{C_MUTED}">send window ·· <tspan fill="{C_SAGE}">Tue 8:45 AM PST / 10:15 PM IST</tspan>&#160;&#160;&#160;|&#160;&#160;&#160;delivery ·· manual click in Gmail</text>

            <!-- Primary [ OPEN GMAIL ↗ ] CTA with Tactile Brutalist Offset Press -->
            <rect x="6" y="706" width="900" height="68" fill="{C_INK}"/>
            <g transform="translate({btn_dx:.1f}, {700 + btn_dy:.1f})">
              <rect x="0" y="0" width="900" height="68" fill="{btn_bg}" stroke="{C_INK}" stroke-width="2.5"/>
              <text x="450" y="43" text-anchor="middle" font-family="{FONT_MONO}" font-size="22" font-weight="700" letter-spacing="1.0" fill="{C_ON_RED}">[ OPEN IN GMAIL COMPOSE ↗ ]</text>
            </g>
          </g>

          <!-- RIGHT PDF SHEET PANE (x=1390..1890) -->
          <rect x="1390" y="148" width="500" height="902" fill="{C_SURF1}"/>
          <g transform="translate(1396, 156)">
            <text x="28" y="34" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_MUTED}">ATTACHED PDF  ·  BAUHAUS_RISO.TYP</text>
            <rect x="32" y="86" width="442" height="572" fill="{C_INK}"/>
            <rect x="26" y="80" width="442" height="572" fill="#ffffff" stroke="{C_INK}" stroke-width="2.2"/>
            {mini_pdf}

            <rect x="26" y="678" width="442" height="190" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2"/>
            <text x="46" y="712" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" fill="{C_RED}">SAFETY INVARIANTS</text>
            <line x1="46" y1="724" x2="448" y2="724" stroke="{C_HAIRLINE}" stroke-width="1.5"/>
            <text x="46" y="754" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_INK}">messages.send ·· absent from code</text>
            <text x="46" y="784" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_INK}">compose ·· 1-click view=cm URL</text>
            <text x="46" y="814" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_INK}">crm ·· SQLite + GSheets + Streak</text>
            <text x="46" y="844" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{C_SAGE}">human gate ·· you press Send</text>
          </g>

          <!-- Cursor + Click Ring -->
          <circle cx="{cur_x:.1f}" cy="{cur_y:.1f}" r="32" fill="none" stroke="{C_BLUE}" stroke-width="3" opacity="{click_ring_op:.3f}"/>
          <g transform="translate({cur_x:.1f}, {cur_y:.1f})">
            <path d="M 0 0 L 0 28 L 7.5 21.5 L 14 33 L 19.5 30 L 13 18.5 L 22.5 18.5 Z" fill="{C_INSET}" stroke="{C_INK}" stroke-width="2.4" stroke-linejoin="round"/>
          </g>
        </g>
        """

    outro_layer = ""
    if t >= 16.18:
        o_op = interp(t, 16.22, 16.58, 0.0, 1.0, ease_tilo_fold)
        o_sc = perceptual_scale(t, 16.22, 16.68, 0.95, 1.0, spring_critically_damped)
        outro_layer = f"""
        <g opacity="{o_op:.3f}" transform="translate(960, 540) scale({o_sc:.4f}) translate(-960, -540)">
          <defs>
            <clipPath id="outro-art-clip">
              <rect x="1520" y="92" width="370" height="654"/>
            </clipPath>
          </defs>
          <!-- Full-Frame Dark Charcoal tilo.so Poster Finale -->
          <rect x="26" y="16" width="1868" height="1048" fill="{C_NIGHT_INK}"/>
          <rect x="30" y="20" width="1860" height="70" fill="{C_NIGHT}"/>
          <g transform="translate(48, 31)">
            {stamp_mark_svg(dark=True)}
          </g>
          <text x="114" y="62" font-family="{FONT_MONO}" font-size="16" font-weight="700" letter-spacing="1.0" fill="{C_NIGHT_MUTED}">PROOFREACH  ·  V1.2  ·  OPEN-SOURCE PROOF-OF-WORK ENGINE</text>
          <rect x="1638" y="34" width="224" height="42" fill="{C_YELLOW_DARK}"/>
          <text x="1750" y="61" text-anchor="middle" font-family="{FONT_MONO}" font-size="16" font-weight="700" fill="{C_NIGHT}">[ DRAFT-ONLY ]</text>

          <!-- Main Wordmark + Bayer Signal Ring Cell -->
          <rect x="30" y="93" width="1487" height="653" fill="{C_NIGHT}"/>
          <text x="92" y="316" font-family="{FONT_SANS}" font-size="154" font-weight="800" letter-spacing="-6.8" fill="{C_RED_DARK}" fill-opacity="0.32">proofreach</text>
          <text x="86" y="312" font-family="{FONT_SANS}" font-size="154" font-weight="800" letter-spacing="-6.8" fill="{C_NIGHT_INK}">proofreach</text>

          {STATIC_OUTRO_RING}
          <text x="982" y="271" text-anchor="middle" font-family="{FONT_MONO}" font-size="16" font-weight="700" fill="{C_NIGHT_INK}">0-PR</text>
          <text x="982" y="292" text-anchor="middle" font-family="{FONT_MONO}" font-size="13.5" font-weight="600" fill="{C_NIGHT_MUTED}">RADAR</text>

          <text x="92" y="408" font-family="{FONT_SANS}" font-size="34" font-weight="700" fill="{C_NIGHT_INK}">Show up in a founder's inbox with a reproducible read on their codebase.</text>

          <!-- Install Strip -->
          <rect x="98" y="466" width="1140" height="84" fill="{C_NIGHT_INK}"/>
          <rect x="90" y="458" width="1140" height="84" fill="{C_NIGHT_S1}" stroke="{C_NIGHT_INK}" stroke-width="3"/>
          <text x="124" y="510" font-family="{FONT_MONO}" font-size="25" font-weight="700" fill="{C_NIGHT_INK}">
            <tspan fill="{C_RED_DARK}">$</tspan> npx skills add Sreejesh06/proofreach    <tspan fill="{C_NIGHT_MUTED}">·</tspan>    <tspan fill="{C_YELLOW_DARK}">uvx proofreach-mcp</tspan>
          </text>

          <!-- Repo URL Stamp -->
          <rect x="90" y="582" width="760" height="76" fill="{C_BLUE_DARK}"/>
          <text x="470" y="630" text-anchor="middle" font-family="{FONT_MONO}" font-size="30" font-weight="700" fill="{C_NIGHT}">github.com/Sreejesh06/proofreach</text>

          <!-- Right Bayer Bauhaus Art Strip -->
          <g clip-path="url(#outro-art-clip)">
            <rect x="1520" y="93" width="370" height="653" fill="{C_INK}"/>
            {STATIC_OUTRO_ART}
          </g>

          <!-- Bottom Coral .sub-cell + Yellow .lead-cell -->
          <rect x="30" y="749" width="660" height="311" fill="{C_RED_DARK}"/>
          <circle cx="88" cy="904" r="28" fill="{C_NIGHT}"/>
          <text x="88" y="911" text-anchor="middle" font-family="{FONT_MONO}" font-size="18" font-weight="700" fill="{C_NIGHT_INK}">01</text>
          <text x="138" y="886" font-family="{FONT_SANS}" font-size="32" font-weight="800" fill="{C_NIGHT}">80ms local Typst PDFs.</text>
          <text x="138" y="934" font-family="{FONT_SANS}" font-size="32" font-weight="800" fill="{C_NIGHT}">Zero auto-send. MIT Open-Core.</text>

          <rect x="693" y="749" width="1197" height="311" fill="{C_YELLOW_DARK}"/>
          <text x="742" y="866" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.4" fill="{C_INK}">Read open issues, compile a 1-page note,</text>
          <text x="742" y="922" font-family="{FONT_SANS}" font-size="44" font-weight="800" letter-spacing="-1.4" fill="{C_RED}">and review every word before Gmail.</text>
          <text x="742" y="994" font-family="{FONT_MONO}" font-size="19" font-weight="700" fill="{C_INK}">skill ·· claude / cursor / codex&#160;&#160;&#160;|&#160;&#160;&#160;mcp ·· 7 local tools&#160;&#160;&#160;|&#160;&#160;&#160;lint ·· no-ai-slop</text>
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

    hud = top_poster_bar(t, active_scene) if t < 16.22 else ""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" fill="none">
  <!-- Outer Warm Newsprint Margin + 3px Ink Poster Frame -->
  <rect width="{WIDTH}" height="{HEIGHT}" fill="{C_PAPER}"/>
  <rect x="27" y="13" width="1866" height="1040" fill="{C_PAPER}" stroke="{C_INK}" stroke-width="3"/>
  {hud}
  {body}
</svg>
"""


def _discover_fonts_conf(explicit_conf: Path | None) -> str:
    if explicit_conf and explicit_conf.is_file():
        return str(explicit_conf)
    prep_conf = Path("/Users/sreejesh/.gemini/antigravity/scratch/proofreach-hq/specs/tilo_assets_prep/fonts/fonts.conf")
    if prep_conf.is_file():
        return str(prep_conf)
    return ""


def _rasterize_one(args: tuple[int, int, dict[str, str], str, str, str]) -> int:
    frame_idx, fps, sheets, frames_dir_str, rsvg_bin, fonts_conf_str = args
    frames_dir = Path(frames_dir_str)
    svg_path = frames_dir / f"frame_{frame_idx:04d}.svg"
    png_path = frames_dir / f"frame_{frame_idx:04d}.png"
    svg_path.write_text(build_frame_svg(frame_idx, fps, sheets), encoding="utf-8")
    env = os.environ.copy()
    if fonts_conf_str:
        env["PANGOCAIRO_BACKEND"] = "fc"
        env["FONTCONFIG_FILE"] = fonts_conf_str
    subprocess.run(
        [rsvg_bin, "-w", str(WIDTH), "-h", str(HEIGHT), str(svg_path), "-o", str(png_path)],
        check=True,
        env=env,
    )
    svg_path.unlink(missing_ok=True)
    return frame_idx


def main() -> None:
    parser = argparse.ArgumentParser(description="Render proofreach 1080p 60fps tilo.so Risograph + Bauhaus demo MP4 and GIF.")
    parser.add_argument("--mp4-out", type=Path, help="Output path for 1920x1080 60fps H.264 MP4.")
    parser.add_argument("--gif-out", type=Path, help="Output path for <4MB 960px optimized README GIF.")
    parser.add_argument("--themes-dir", type=Path, default=None, help="Directory containing .typ templates for Scene 3.")
    parser.add_argument("--fonts-conf", type=Path, default=None, help="Optional Fontconfig XML file for Atkinson Hyperlegible TTFs.")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--duration", type=float, default=18.0)
    parser.add_argument("--preview-frames", type=str, default="", help="Comma-separated frame indices for fast still inspection.")
    parser.add_argument("--preview-dir", type=Path, default=None, help="Output directory for --preview-frames.")
    args = parser.parse_args()

    rsvg_bin = shutil.which("rsvg-convert") or "/opt/homebrew/bin/rsvg-convert"
    ffmpeg_bin = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    fonts_conf_str = _discover_fonts_conf(args.fonts_conf)

    with tempfile.TemporaryDirectory(prefix="proofreach_motion_") as tmp_str:
        work_dir = Path(tmp_str)
        sheets = prepare_typst_sheets(args.themes_dir)

        if args.preview_frames:
            preview_dir = args.preview_dir or Path("preview_stills")
            preview_dir.mkdir(parents=True, exist_ok=True)
            indices = [int(x.strip()) for x in args.preview_frames.split(",") if x.strip()]
            for idx in indices:
                _rasterize_one((idx, args.fps, sheets, str(preview_dir), rsvg_bin, fonts_conf_str))
            print(f"Rendered {len(indices)} preview frames to {preview_dir} (Typst sheets loaded: {sorted(sheets.keys())})")
            return

        total_frames = int(round(args.fps * args.duration))
        frames_dir = work_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        workers = min(os.cpu_count() or 4, 8)
        tasks = [(i, args.fps, sheets, str(frames_dir), rsvg_bin, fonts_conf_str) for i in range(total_frames)]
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
