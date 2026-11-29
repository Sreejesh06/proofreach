"""Publish founder-facing company research & proposal docs to local Typst PDFs (default) + optional Google Docs.

Zero personal strings live in this module: author metadata, links, inline sky-blue shipped-system pills,
mint-green proof-metric pills, and Section 7 are rendered 100% dynamically from `Profile`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.config import ROOT, Settings
from src.intelligence.extractor import CompanyProfile
from src.pdf_renderer import build_typst_payload, render_teardown_pdf, select_theme
from src.profile import PROFILE_PATH, Profile, ProfileError, load_profile
from src.research import CompanyResearch, LiveIntel
from src.utils import display_name

log = logging.getLogger(__name__)

DOCS_SCOPE = "https://www.googleapis.com/auth/documents"
_GDOC_URL_RE = re.compile(r"https://docs\.google\.com/document/d/([A-Za-z0-9_-]+)(?:/[^\s)]*)?")
_DEFAULT_GDOCS_PATHS = (
    Path.home() / ".gemini" / "antigravity" / "bin" / "gdocs",
    Path("/usr/local/bin/gdocs"),
)

# Uniform typography & tasteful highlighter palette
FONT_FAMILY = "Roboto"
TITLE_SIZE = 16.5
H2_SIZE = 12.5
BODY_SIZE = 10.5
CALLOUT_SIZE = 10.0
TABLE_SIZE = 10.0
META_SIZE = 9.5

COLOR_TITLE = "#0f172a"
COLOR_H2 = "#1e3a8a"
COLOR_BODY = "#1f2937"
COLOR_MUTED = "#475569"
COLOR_LINK = "#1d4ed8"

BG_META = "#f1f5f9"
BG_CALLOUT_BLUE = "#eff6ff"
BG_CALLOUT_AMBER = "#fefce8"
BG_TABLE_HEADER = "#0f172a"
BG_TABLE_LABEL = "#f8fafc"
BG_TABLE_TRACK = "#fef9c3"
BORDER_TABLE = "#cbd5e1"

HL_YELLOW_BG = "#fef08a"
HL_MINT_BG = "#dcfce7"
HL_MINT_FG = "#14532d"
HL_SKY_BG = "#dbeafe"
HL_SKY_FG = "#1e3a8a"

# Preserved empty constants for backward-compatible symbol imports; dynamic maps come from `Profile`.
PROJECT_LINKS: dict[str, str] = {}
EXTRA_REPO_LINKS: dict[str, str] = {}
MINT_METRICS: tuple[str, ...] = ()

_WEEK_PREFIX_RE = re.compile(
    r"^(Weeks?\s*\d+(?:\s*[-–]\s*\d+)?)(\s*\([^)]+\))?\s*:\s*(.+)$",
    re.DOTALL | re.IGNORECASE,
)
_INLINE_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")


@dataclass(frozen=True)
class ResearchDocResult:
    local_path: Path
    gdoc_url: str = ""
    pdf_path: Optional[Path] = None
    theme_used: str = ""
    compile_ms: int = 0
    error: str = ""


def _resolve_profile(profile: Optional[Profile]) -> Optional[Profile]:
    if profile is not None:
        return profile
    if PROFILE_PATH.is_file():
        try:
            return load_profile(PROFILE_PATH)
        except ProfileError:
            return None
    return None


def _cell(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "-").replace("|", "/")).strip() or "-"


def _pretty_url_label(url: str) -> str:
    label = re.sub(r"^https?://(?:www\.)?", "", url).rstrip("/")
    return label or url


def _build_dynamic_token_regex(project_links: dict[str, str], mint_metrics: tuple[str, ...]) -> re.Pattern[str]:
    parts: list[str] = [
        r"\[[^\]]+\]\(https?://[^\s)]+\)",
        r"https?://[^\s,;)>\]]+",
        r"\*\*[^*]+\*\*",
    ]
    if project_links:
        escaped_names = sorted((re.escape(k) for k in project_links if k), key=len, reverse=True)
        if escaped_names:
            parts.append(r"\b(?:" + "|".join(escaped_names) + r")\b")
    for metric in sorted((m for m in mint_metrics if m), key=len, reverse=True):
        flex = r"\s+".join(re.escape(tok) for tok in metric.split())
        if flex:
            parts.append(flex)
    return re.compile("(" + "|".join(parts) + ")")


def _strip_backticks_and_normalize(text: str, project_links: Optional[dict[str, str]] = None) -> str:
    """Remove inline backticks and collapse redundant URL parentheticals after a linked project name."""
    cleaned = re.sub(r"`+([^`]*)`+", r"\1", text or "")
    links = project_links or PROJECT_LINKS
    if links:
        escaped = "|".join(re.escape(k) for k in sorted(links, key=len, reverse=True) if k)
        if escaped:
            cleaned = re.sub(rf"\b({escaped})\s*\((?:https?://[^\s)]+)\)", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()
    return cleaned


def _run(
    text: str,
    *,
    font_size: float = BODY_SIZE,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    text_color: str = COLOR_BODY,
    background_color: str = "",
    url: str = "",
) -> dict:
    item: dict = {
        "text": text,
        "font_family": FONT_FAMILY,
        "font_size": font_size,
        "bold": bold,
        "italic": italic,
        "underline": underline,
        "text_color": text_color,
    }
    if background_color:
        item["background_color"] = background_color
    if url:
        item["url"] = url
    return item


def _inline_runs(
    text: str,
    *,
    font_size: float = BODY_SIZE,
    base_color: str = COLOR_BODY,
    project_links: Optional[dict[str, str]] = None,
    mint_metrics: Optional[tuple[str, ...]] = None,
) -> list[dict]:
    """Parse prose into explicit Roboto rich-text runs with dynamic project links & metric highlights."""
    links = project_links if project_links is not None else PROJECT_LINKS
    metrics = mint_metrics if mint_metrics is not None else MINT_METRICS
    cleaned = _strip_backticks_and_normalize(text, links)
    if not cleaned:
        return [_run("", font_size=font_size, text_color=base_color)]

    token_re = _build_dynamic_token_regex(links, metrics)
    runs: list[dict] = []
    pos = 0
    for match in token_re.finditer(cleaned):
        start, end = match.span()
        if start > pos:
            plain = cleaned[pos:start].replace("**", "")
            if plain:
                runs.append(_run(plain, font_size=font_size, text_color=base_color))
        tok = match.group(0)

        md_link = _INLINE_MD_LINK_RE.fullmatch(tok)
        if md_link:
            lbl, href = md_link.group(1).replace("**", "").strip(), md_link.group(2).strip()
            if lbl in links:
                runs.append(
                    _run(lbl, font_size=font_size, bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=href)
                )
            else:
                runs.append(_run(lbl, font_size=font_size, bold=False, text_color=COLOR_LINK, url=href))
        elif tok.startswith(("http://", "https://")):
            runs.append(_run(_pretty_url_label(tok), font_size=font_size, bold=False, text_color=COLOR_LINK, url=tok))
        elif tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            inner = tok[2:-2].strip()
            if inner in links:
                runs.append(
                    _run(
                        inner,
                        font_size=font_size,
                        bold=True,
                        text_color=HL_SKY_FG,
                        background_color=HL_SKY_BG,
                        url=links[inner],
                    )
                )
            else:
                runs.append(_run(inner, font_size=font_size, bold=True, text_color=COLOR_TITLE))
        elif tok in links:
            runs.append(
                _run(tok, font_size=font_size, bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=links[tok])
            )
        else:
            runs.append(
                _run(
                    re.sub(r"\s+", " ", tok),
                    font_size=font_size,
                    bold=True,
                    text_color=HL_MINT_FG,
                    background_color=HL_MINT_BG,
                )
            )
        pos = end

    if pos < len(cleaned):
        tail = cleaned[pos:].replace("**", "")
        if tail:
            runs.append(_run(tail, font_size=font_size, text_color=base_color))

    if runs and ("background_color" in runs[-1] or "url" in runs[-1]):
        runs.append(_run(" ", font_size=font_size, text_color=base_color))

    return runs


def _normalize_week_label(raw_week: str) -> str:
    compact = re.sub(r"\s+", " ", raw_week.strip())
    compact = re.sub(r"(\d)\s*-\s*(\d)", r"\1–\2", compact)
    if compact.lower().startswith("weeks "):
        return "Weeks " + compact[6:].strip()
    if compact.lower().startswith("week "):
        return "Week " + compact[5:].strip()
    return compact


def _lower_clause_start(text: str, project_links: dict[str, str]) -> str:
    stripped = text.strip()
    if not stripped:
        return stripped
    first_word = stripped.split()[0].rstrip(":,.;")
    if len(first_word) > 1 and first_word[0].isupper() and first_word[1:].islower() and first_word not in project_links:
        return stripped[0].lower() + stripped[1:]
    return stripped


def _extract_fast_start_summary(
    contribution_plan: list[str],
    company_name: str,
    project_links: dict[str, str],
) -> tuple[str, str]:
    if not contribution_plan:
        return "Week 1–2", f"ship high-leverage engineering fixes across {company_name}'s core stack."
    first = _strip_backticks_and_normalize(contribution_plan[0], project_links).replace("**", "")
    m = _WEEK_PREFIX_RE.match(first)
    if m:
        week_badge = _normalize_week_label(m.group(1))
        rest = _lower_clause_start(m.group(3), project_links)
    else:
        week_badge = "Week 1–2"
        rest = _lower_clause_start(first, project_links)
    if not rest.endswith("."):
        rest += "."
    return week_badge, rest


def build_research_doc_batch_ops(
    domain: str,
    url: str,
    company: CompanyProfile,
    research: CompanyResearch,
    intel: Optional[LiveIntel] = None,
    *,
    profile: Optional[Profile] = None,
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
    date_str: Optional[str] = None,
) -> list[dict]:
    """Build a `gdocs mutate batch` operation list dynamically from `profile` (zero hardcoded identity)."""
    prof = _resolve_profile(profile)
    proj_links = dict(PROJECT_LINKS)
    if prof is not None:
        proj_links.update(prof.project_links_map)
    mint_metrics = tuple(dict.fromkeys((*MINT_METRICS, *(prof.proof_metrics if prof else ()))))

    author_name = prof.name if prof else "Candidate"
    candidate_line_parts = [author_name]
    if prof:
        if prof.intro:
            candidate_line_parts.append(prof.intro.rstrip("."))
        if prof.proof_metrics:
            candidate_line_parts.extend(prof.proof_metrics[:2])
    candidate_summary = "  ·  ".join(candidate_line_parts)

    contact_runs: list[dict] = []
    if prof is not None:
        for url_val in (prof.portfolio, prof.github, prof.linkedin):
            if url_val:
                if contact_runs:
                    contact_runs.append(_run("  ·  ", font_size=TABLE_SIZE, text_color=COLOR_BODY))
                contact_runs.append(
                    _run(_pretty_url_label(url_val), font_size=TABLE_SIZE, text_color=COLOR_LINK, url=url_val)
                )
        if prof.email:
            if contact_runs:
                contact_runs.append(_run(f"  ·  {prof.email}", font_size=TABLE_SIZE, text_color=COLOR_BODY))
            else:
                contact_runs.append(_run(prof.email, font_size=TABLE_SIZE, text_color=COLOR_BODY))
    if not contact_runs:
        contact_runs.append(_run("-", font_size=TABLE_SIZE, text_color=COLOR_BODY))

    name = display_name(company.company_name)
    founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or f"{name} Engineering Team"
    resolved_date = date_str or datetime.now(timezone.utc).strftime("%B %d, %Y")
    track = research.target_role_track.title()
    role_display = _strip_backticks_and_normalize(role, proj_links) if role else track
    week1_badge, week1_clause = _extract_fast_start_summary(research.contribution_plan, name, proj_links)

    def _ir(txt: str, *, fsize: float = BODY_SIZE, bcolor: str = COLOR_BODY) -> list[dict]:
        return _inline_runs(txt, font_size=fsize, base_color=bcolor, project_links=proj_links, mint_metrics=mint_metrics)

    ops: list[dict] = [
        {
            "op": "set-default-style",
            "font_family": FONT_FAMILY,
            "font_size": BODY_SIZE,
            "text_color": COLOR_BODY,
            "line_spacing": 115,
            "space_below": 4,
        },
        {"op": "delete-bullets", "start": 1, "end": 2},
        {
            "op": "heading",
            "level": "1",
            "text": f"{name} - Architecture Notes & {track} Proposal",
            "font_family": FONT_FAMILY,
            "font_size": TITLE_SIZE,
            "bold": True,
            "italic": False,
            "text_color": COLOR_TITLE,
            "space_above": 0,
            "space_below": 4,
        },
        {
            "op": "append",
            "text": f"Prepared for: {_cell(founder)} ({name})  ·  Author: {author_name}  ·  Date: {resolved_date}",
            "font_family": FONT_FAMILY,
            "font_size": META_SIZE,
            "bold": False,
            "italic": False,
            "text_color": COLOR_MUTED,
            "paragraph_bg_color": BG_META,
            "space_below": 8,
        },
        {
            "op": "rich-text",
            "font_family": FONT_FAMILY,
            "font_size": CALLOUT_SIZE,
            "text_color": COLOR_BODY,
            "paragraph_bg_color": BG_CALLOUT_BLUE,
            "space_below": 10,
            "runs": [
                _run("Internship Fit & Fast-Start Summary: ", font_size=CALLOUT_SIZE, bold=True, text_color=COLOR_H2),
                _run(
                    role_display,
                    font_size=CALLOUT_SIZE,
                    bold=True,
                    text_color=COLOR_BODY,
                    background_color=HL_YELLOW_BG,
                    url=apply_url or "",
                ),
                _run(" — ready to own ", font_size=CALLOUT_SIZE, text_color=COLOR_BODY),
                _run(week1_badge, font_size=CALLOUT_SIZE, bold=True, text_color=HL_MINT_FG, background_color=HL_MINT_BG),
                _run(": ", font_size=CALLOUT_SIZE, bold=True, text_color=COLOR_BODY),
                *_ir(week1_clause, fsize=CALLOUT_SIZE, bcolor=COLOR_BODY),
            ],
        },
        {
            "op": "insert-table",
            "table_rich_data": [
                [
                    [_run("Overview", font_size=TABLE_SIZE, bold=True, text_color="#ffffff")],
                    [_run("Details", font_size=TABLE_SIZE, bold=True, text_color="#ffffff")],
                ],
                [
                    [_run("Company", font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE)],
                    [
                        _run(f"{_cell(name)} (", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                        _run(domain, font_size=TABLE_SIZE, text_color=COLOR_LINK, url=url or ""),
                        _run(")", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                    ],
                ],
                [
                    [_run("Target Internship Track", font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE)],
                    [
                        _run(role_display, font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE, url=apply_url or ""),
                        _run(" (Backend / Full-Stack / AI Agents / Data Science)", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                    ],
                ],
                [
                    [_run("Candidate", font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE)],
                    [_run(candidate_summary, font_size=TABLE_SIZE, text_color=COLOR_BODY)],
                ],
                [
                    [_run("Links & Contact", font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE)],
                    contact_runs,
                ],
            ],
            "table_col_widths": [130, 338],
            "table_font_family": FONT_FAMILY,
            "table_font_size": TABLE_SIZE,
            "table_header_bg_color": BG_TABLE_HEADER,
            "table_header_text_color": "#ffffff",
            "table_header_bold": True,
            "table_border_color": BORDER_TABLE,
            "table_border_width": 0.5,
            "table_cell_colors": [
                ["", ""],
                [BG_TABLE_LABEL, ""],
                [BG_TABLE_LABEL, BG_TABLE_TRACK],
                [BG_TABLE_LABEL, ""],
                [BG_TABLE_LABEL, ""],
            ],
        },
    ]

    def _h2(heading_text: str) -> dict:
        return {
            "op": "heading",
            "level": "2",
            "text": heading_text,
            "font_family": FONT_FAMILY,
            "font_size": H2_SIZE,
            "bold": True,
            "italic": False,
            "text_color": COLOR_H2,
            "space_above": 12,
            "space_below": 4,
        }

    def _bullet(runs: list[dict], *, space_below: float = 3) -> dict:
        if runs and ("background_color" in runs[-1] or "url" in runs[-1]):
            runs = [*runs, _run(" ", font_size=BODY_SIZE, text_color=COLOR_BODY)]
        return {
            "op": "rich-text",
            "bullet_preset": "BULLET_DISC_CIRCLE_SQUARE",
            "font_family": FONT_FAMILY,
            "font_size": BODY_SIZE,
            "text_color": COLOR_BODY,
            "space_below": space_below,
            "runs": runs,
        }

    ops.append(_h2(f"1. Why {name}'s Wedge Stands Out"))
    ops.append(
        {
            "op": "rich-text",
            "font_family": FONT_FAMILY,
            "font_size": BODY_SIZE,
            "text_color": COLOR_BODY,
            "space_below": 4,
            "runs": _ir(research.company_stand),
        }
    )

    ops.append(_h2("2. Live Product & Momentum Signals Studied"))
    signals = list(research.realtime_signals) if research.realtime_signals else [
        f"Reviewed {name}'s live product workflows and technical surface on {domain}."
    ]
    for sig in signals:
        ops.append(_bullet(_ir(sig)))
    if intel and intel.github_owner:
        gh_url = f"https://github.com/{intel.github_owner}"
        ops.append(
            _bullet(
                [
                    _run("Open-Source / GitHub Footprint: ", bold=True, text_color=COLOR_TITLE),
                    _run(f"github.com/{intel.github_owner}", text_color=COLOR_LINK, url=gh_url),
                    _run(" "),
                ]
            )
        )

    ops.append(_h2("3. Observed Stack & System Architecture"))
    stack_items = list(research.stack_and_architecture) if research.stack_and_architecture else [
        "Modern web, API, and AI/data application stack inferred from live product workflows."
    ]
    for st in stack_items:
        ops.append(_bullet(_ir(st)))

    ops.append(_h2("4. High-Leverage Engineering Bottlenecks & Edge Cases"))
    ops.append(
        {
            "op": "rich-text",
            "font_family": FONT_FAMILY,
            "font_size": CALLOUT_SIZE,
            "text_color": COLOR_BODY,
            "paragraph_bg_color": BG_CALLOUT_AMBER,
            "space_below": 6,
            "runs": [
                _run("Ownership Focus: ", font_size=CALLOUT_SIZE, bold=True, text_color="#854d0e"),
                _run(
                    f"While studying {name}'s product and workflows, here are the sharpest engineering edges where I can take ownership immediately and free up founder bandwidth:",
                    font_size=CALLOUT_SIZE,
                    text_color=COLOR_BODY,
                ),
            ],
        }
    )
    for idx, flaw in enumerate(research.flaws_and_gaps, 1):
        cleaned_flaw = _strip_backticks_and_normalize(flaw, proj_links)
        ops.append(
            _bullet(
                [
                    _run(f"Edge Case {idx}", bold=True, text_color=COLOR_TITLE, background_color=HL_YELLOW_BG),
                    _run(": ", bold=True, text_color=COLOR_TITLE),
                    *_ir(cleaned_flaw),
                ],
                space_below=4,
            )
        )

    ops.append(_h2(f"5. Proposed 30-Day Contribution Plan ({track})"))
    default_weeks = ("Week 1–2", "Week 2–3", "Week 3–4", "Week 4")
    for idx, item in enumerate(research.contribution_plan):
        cleaned_item = _strip_backticks_and_normalize(item, proj_links)
        m = _WEEK_PREFIX_RE.match(cleaned_item.replace("**", ""))
        if m:
            week_badge = _normalize_week_label(m.group(1))
            subtitle = (m.group(2) or "").strip()
            body_part = m.group(3).strip()
            plan_runs: list[dict] = [_run(week_badge, bold=True, text_color=HL_MINT_FG, background_color=HL_MINT_BG)]
            plan_runs.append(_run(f" {subtitle}: " if subtitle else ": ", bold=True, text_color=COLOR_TITLE))
            plan_runs.extend(_ir(body_part))
        else:
            fallback_badge = default_weeks[min(idx, len(default_weeks) - 1)]
            plan_runs = [
                _run(fallback_badge, bold=True, text_color=HL_MINT_FG, background_color=HL_MINT_BG),
                _run(": ", bold=True, text_color=COLOR_TITLE),
                *_ir(cleaned_item),
            ]
        ops.append(_bullet(plan_runs, space_below=4))

    ops.append(_h2("6. Technical Questions I'd Love to Discuss"))
    for idx, q in enumerate(research.call_questions, 1):
        ops.append(_bullet([_run(f"Q{idx}: ", bold=True, text_color=COLOR_H2), *_ir(q)]))

    ops.append(_h2("7. Relevant Systems I've Built & Shipped"))
    if prof and prof.shipped_systems:
        for sys_item in prof.shipped_systems:
            sys_runs: list[dict] = [
                _run(
                    sys_item.name,
                    bold=True,
                    text_color=HL_SKY_FG,
                    background_color=HL_SKY_BG,
                    url=sys_item.url,
                )
            ]
            if sys_item.url:
                sys_runs.extend(
                    [
                        _run(" ("),
                        _run(_pretty_url_label(sys_item.url), text_color=COLOR_LINK, url=sys_item.url),
                        _run(")"),
                    ]
                )
            if sys_item.summary:
                sys_runs.append(_run(f": {_strip_backticks_and_normalize(sys_item.summary, proj_links)}"))
            else:
                sys_runs.append(_run(" "))
            ops.append(_bullet(sys_runs))
    elif prof and prof.projects:
        for para in prof.projects.get("Other", []):
            ops.append(_bullet(_ir(para)))
    else:
        ops.append(_bullet([_run("Production engineering and open-source systems.")]))

    if mint_metrics:
        metric_runs: list[dict] = []
        for idx, metric in enumerate(mint_metrics):
            if idx > 0:
                metric_runs.append(_run("  ·  "))
            metric_runs.append(_run(metric, bold=True, text_color=HL_MINT_FG, background_color=HL_MINT_BG))
        if prof and prof.experience:
            metric_runs.append(_run(f" — {_strip_backticks_and_normalize(prof.experience, proj_links)}"))
        else:
            metric_runs.append(_run(" "))
        ops.append(_bullet(metric_runs))

    return ops


def render_research_markdown(
    domain: str,
    url: str,
    company: CompanyProfile,
    research: CompanyResearch,
    intel: Optional[LiveIntel] = None,
    *,
    profile: Optional[Profile] = None,
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
) -> str:
    """Format a polished, founder-facing Engineering Observations & Proposal Markdown document."""
    prof = _resolve_profile(profile)
    author_name = prof.name if prof else "Candidate"
    candidate_parts = [author_name]
    if prof:
        if prof.intro:
            candidate_parts.append(prof.intro.rstrip("."))
        if prof.proof_metrics:
            candidate_parts.extend(prof.proof_metrics[:2])
    candidate_cell = _cell(" · ".join(candidate_parts))

    link_items: list[str] = []
    if prof:
        for u in (prof.portfolio, prof.github, prof.linkedin):
            if u:
                link_items.append(f"[{_pretty_url_label(u)}]({u})")
        if prof.email:
            link_items.append(prof.email)
    links_cell = " · ".join(link_items) if link_items else "-"

    name = display_name(company.company_name)
    founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or f"{name} Engineering Team"
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    track = research.target_role_track.title()
    role_line = f"[{role}]({apply_url})" if role and apply_url else (role or track)

    lines: list[str] = [
        f"# {name} - Architecture Notes & {track} Proposal",
        "",
        f"**Prepared for:** {_cell(founder)} ({name}) | **Author:** {author_name} | **Date:** {date_str}",
        "",
        "| Overview | Details |",
        "| --- | --- |",
        f"| **Company** | {_cell(name)} ([{domain}]({url})) |",
        f"| **Target Internship Track** | **{role_line}** (Backend / Full-Stack / AI Agents / Data Science) |",
        f"| **Candidate** | {candidate_cell} |",
        f"| **Links & Contact** | {links_cell} |",
        "",
        f"## 1. Why {name}'s Wedge Stands Out",
        "",
        research.company_stand,
        "",
        "## 2. Live Product & Momentum Signals Studied",
        "",
    ]

    if research.realtime_signals:
        lines += [f"- {item}" for item in research.realtime_signals]
    else:
        lines.append(f"- Reviewed {name}'s live product workflows and technical surface on {domain}.")
    if intel and intel.github_owner:
        lines.append(
            f"- **Open-Source / GitHub Footprint:** [github.com/{intel.github_owner}](https://github.com/{intel.github_owner})"
        )
    lines.append("")

    lines += ["## 3. Observed Stack & System Architecture", ""]
    if research.stack_and_architecture:
        lines += [f"- {s}" for s in research.stack_and_architecture]
    else:
        lines.append("- Modern web, API, and AI/data application stack inferred from live product workflows.")
    lines.append("")

    lines += [
        "## 4. High-Leverage Engineering Bottlenecks & Edge Cases",
        "",
        f"While studying {name}'s product and workflows, here are the sharpest engineering edges where an incoming engineer can take ownership immediately:",
        "",
    ]
    for idx, flaw in enumerate(research.flaws_and_gaps, 1):
        lines.append(f"{idx}. {flaw}")
    lines.append("")

    lines += [f"## 5. Proposed 30-Day Contribution Plan ({track})", ""]
    for item in research.contribution_plan:
        lines.append(f"- {item}")
    lines.append("")

    lines += ["## 6. Technical Questions to Discuss", ""]
    for idx, q in enumerate(research.call_questions, 1):
        lines.append(f"{idx}. {q}")
    lines.append("")

    lines += ["## 7. Relevant Systems Built & Shipped", ""]
    if prof and prof.shipped_systems:
        for sys_item in prof.shipped_systems:
            url_md = f" ([{_pretty_url_label(sys_item.url)}]({sys_item.url}))" if sys_item.url else ""
            lines.append(f"- **{sys_item.name}**{url_md}: {sys_item.summary}")
    if prof and prof.proof_metrics:
        lines.append(f"- **Proof Highlights:** {' · '.join(prof.proof_metrics)}")
    lines.append("")
    return "\n".join(lines)


def find_gdocs_binary(configured: str = "") -> Optional[str]:
    if configured:
        p = Path(configured).expanduser()
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        found = shutil.which(configured)
        if found:
            return found
    found = shutil.which("gdocs")
    if found:
        return found
    for candidate in _DEFAULT_GDOCS_PATHS:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _gdocs_env_and_cmd(gdocs_bin: str) -> tuple[dict[str, str], str]:
    env = os.environ.copy()
    bin_dir = str(Path(gdocs_bin).parent)
    existing_path = env.get("PATH", "")
    env["PATH"] = f"{bin_dir}:{existing_path}" if existing_path else bin_dir
    cmd_name = "gdocs" if Path(gdocs_bin).name == "gdocs" else gdocs_bin
    return env, cmd_name


def export_gdoc_pdf(gdocs_bin: str, doc_id: str, output_pdf: Path) -> Optional[Path]:
    env, cmd_name = _gdocs_env_and_cmd(gdocs_bin)
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [cmd_name, "readonly", "export", doc_id, "--format", "pdf", "-o", str(output_pdf)],
            capture_output=True,
            text=True,
            timeout=45,
            env=env,
        )
        if proc.returncode == 0 and output_pdf.is_file():
            return output_pdf
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("PDF export failed for %s: %s", doc_id, exc)
    return None


def restyle_existing_gdoc(
    gdocs_bin: str,
    doc_id: str,
    ops: list[dict],
    pdf_out: Optional[Path] = None,
    ops_path: Optional[Path] = None,
) -> tuple[bool, Optional[Path], str]:
    env, cmd_name = _gdocs_env_and_cmd(gdocs_bin)
    cleanup_tmp = False
    if ops_path is None:
        fd, tmp_name = tempfile.mkstemp(prefix=f"gdoc_ops_{doc_id[:8]}_", suffix=".json")
        os.close(fd)
        target_ops_path = Path(tmp_name)
        cleanup_tmp = True
    else:
        target_ops_path = ops_path
        target_ops_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        target_ops_path.write_text(json.dumps(ops, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = subprocess.run(
            [cmd_name, "mutate", "batch", doc_id, "--replace-all", "-f", str(target_ops_path)],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        if proc.returncode != 0:
            combined = f"{proc.stdout}\n{proc.stderr}"
            snippet = re.sub(r"\s+", " ", combined).strip()[-280:]
            return False, None, f"gdocs mutate batch exited {proc.returncode}: {snippet}"
        exported = export_gdoc_pdf(gdocs_bin, doc_id, pdf_out) if pdf_out else None
        return True, exported, ""
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, None, f"gdocs batch failed: {exc}"
    finally:
        if cleanup_tmp:
            target_ops_path.unlink(missing_ok=True)


def _create_via_gdocs_cli(
    gdocs_bin: str,
    md_path: Path,
    title: str,
    pdf_out: Optional[Path] = None,
    ops: Optional[list[dict]] = None,
) -> tuple[str, Optional[Path], str]:
    env, cmd_name = _gdocs_env_and_cmd(gdocs_bin)
    try:
        proc = subprocess.run(
            [cmd_name, "mutate", "create", "--title", title, "--pageless=false"],
            capture_output=True,
            text=True,
            timeout=45,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "", None, f"gdocs CLI failed: {exc}"

    combined = f"{proc.stdout}\n{proc.stderr}"
    match = _GDOC_URL_RE.search(combined)
    if proc.returncode != 0 or not match:
        snippet = re.sub(r"\s+", " ", combined).strip()[:240]
        return "", None, f"gdocs create exited {proc.returncode}: {snippet}"

    url = match.group(0)
    doc_id = match.group(1)
    if ops:
        ok, exported, batch_err = restyle_existing_gdoc(gdocs_bin, doc_id, ops, pdf_out=pdf_out)
        if not ok:
            return url, None, batch_err
        return url, exported, ""

    exported = export_gdoc_pdf(gdocs_bin, doc_id, pdf_out) if pdf_out else None
    return url, exported, ""


def _create_via_docs_api(token_file: Path, title: str, markdown: str) -> tuple[str, str]:
    if not token_file.exists():
        return "", "no token.json with Google Docs scope"
    try:
        granted = json.loads(token_file.read_text(encoding="utf-8")).get("scopes") or []
    except (OSError, ValueError):
        return "", "unreadable token.json"
    if DOCS_SCOPE not in granted:
        return "", "token.json lacks https://www.googleapis.com/auth/documents scope"
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(str(token_file), granted)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_file.write_text(creds.to_json(), encoding="utf-8")
            try:
                os.chmod(token_file, 0o600)
            except OSError:
                pass
        service = build("docs", "v1", credentials=creds, cache_discovery=False)
        doc = service.documents().create(body={"title": title}).execute()
        doc_id = doc["documentId"]
        service.documents().batchUpdate(
            documentId=doc_id,
            body={"requests": [{"insertText": {"location": {"index": 1}, "text": markdown}}]},
        ).execute()
        return f"https://docs.google.com/document/d/{doc_id}/edit", ""
    except Exception as exc:
        return "", f"Google Docs API error: {exc}"


def publish_research_doc(
    domain: str,
    url: str,
    company: CompanyProfile,
    research: CompanyResearch,
    settings: Settings,
    intel: Optional[LiveIntel] = None,
    *,
    profile: Optional[Profile] = None,
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
    theme: str = "auto",
    mode: str = "internship",
    pr_url: str = "",
    ai_disclosure: str = "",
    human_note: str = "",
) -> ResearchDocResult:
    """Save `research/<domain>.md`, compile sandboxed local Typst PDF (~80ms), and optionally sync Google Docs."""
    prof = _resolve_profile(profile)
    markdown = render_research_markdown(
        domain,
        url,
        company,
        research,
        intel,
        profile=prof,
        to_email=to_email,
        role=role,
        apply_url=apply_url,
        size=size,
    )
    research_dir = settings.research_dir if settings.research_dir.is_absolute() else ROOT / settings.research_dir
    research_dir.mkdir(parents=True, exist_ok=True)
    md_path = research_dir / f"{domain}.md"
    md_path.write_text(markdown, encoding="utf-8")

    clean_slug = re.sub(r"[^a-z0-9]+", "-", display_name(company.company_name).lower()).strip("-") or domain.split(".")[0]
    author_slug = re.sub(r"[^a-z0-9]+", "-", (prof.first_name if prof else "notes").lower()).strip("-") or "notes"
    pdf_target = research_dir / "pdfs" / f"{clean_slug}-architecture-{author_slug}.pdf"

    # Validate requested theme up front so invalid `--theme bogus` raises ValueError immediately
    select_theme("check", domain, theme)

    local_pdf: Optional[Path] = None
    theme_used = ""
    compile_ms = 0
    try:
        payload = build_typst_payload(
            domain=domain,
            company_url=url,
            company=company,
            research=research,
            profile=prof,
            intel=intel,
            mode=mode,
            theme=theme if theme != "auto" else "stripe_rfc",
            role=role,
            apply_url=apply_url,
            size=size,
            pr_url=pr_url,
            ai_disclosure=ai_disclosure,
            human_note=human_note,
        )
        local_pdf, theme_used, compile_ms, _ = render_teardown_pdf(payload, pdf_target, theme=theme)
    except ValueError:
        raise
    except Exception as exc:
        log.warning("Local Typst PDF render warning for %s: %s", domain, exc)

    if not settings.create_research_gdoc:
        return ResearchDocResult(
            local_path=md_path,
            pdf_path=local_pdf,
            theme_used=theme_used,
            compile_ms=compile_ms,
        )

    ops = build_research_doc_batch_ops(
        domain,
        url,
        company,
        research,
        intel,
        profile=prof,
        to_email=to_email,
        role=role,
        apply_url=apply_url,
        size=size,
    )
    author_label = prof.name if prof else "Candidate"
    title = f"{display_name(company.company_name)} - Engineering & Proposal ({author_label})"
    gdocs_bin = find_gdocs_binary(settings.gdocs_bin)
    if gdocs_bin:
        gdoc_pdf_out = research_dir / "pdfs" / f"{clean_slug}-gdoc-export.pdf" if local_pdf is None else None
        gdoc_url, exported_pdf, err = _create_via_gdocs_cli(gdocs_bin, md_path, title, pdf_out=gdoc_pdf_out or pdf_target, ops=ops)
        if gdoc_url:
            return ResearchDocResult(
                local_path=md_path,
                gdoc_url=gdoc_url,
                pdf_path=exported_pdf or local_pdf,
                theme_used=theme_used,
                compile_ms=compile_ms,
                error=err,
            )
        log.warning("Google Doc CLI creation failed for %s (%s); trying Docs API fallback", domain, err)
    else:
        err = "gdocs CLI not found on PATH"

    api_url, api_err = _create_via_docs_api(settings.google_token_file, title, markdown)
    if api_url:
        return ResearchDocResult(
            local_path=md_path,
            gdoc_url=api_url,
            pdf_path=local_pdf,
            theme_used=theme_used,
            compile_ms=compile_ms,
        )
    return ResearchDocResult(
        local_path=md_path,
        pdf_path=local_pdf,
        theme_used=theme_used,
        compile_ms=compile_ms,
        error=f"{err}; {api_err}",
    )
