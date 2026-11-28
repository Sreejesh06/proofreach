"""Publish founder-facing company research & internship proposal docs to Google Docs + exported PDFs.

Creates formatted Google Docs via `gdocs mutate create` + `gdocs mutate batch --replace-all` with uniform
Roboto typography, flush 468pt overview tables, shaded callout boxes, and inline color highlighters; exports
clean PDF attachments via `gdocs readonly export <doc_id> --format pdf`; and archives local Markdown in `research/`.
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

PROJECT_LINKS: dict[str, str] = {
    "Drake": "https://github.com/Bit-Aura/drake",
    "ContextOps": "https://github.com/Sreejesh06/contextOps",
    "Finance-RAG": "https://github.com/Sreejesh06/Finance-Rag",
    "Kaaval": "https://github.com/Sreejesh06/Kaaval",
    "Aegis": "https://aegis-alpha-ebon.vercel.app",
}

EXTRA_REPO_LINKS: dict[str, str] = {
    "Orythm": "https://github.com/Sreejesh06/Orythm",
    "headlamp-nrc-plugin": "https://github.com/Sreejesh06/headlamp-nrc-plugin",
}

MINT_METRICS: tuple[str, ...] = (
    "643+ CNCF & Linux Foundation Commits",
    "643+ upstream CNCF",
    "IIT Bombay Research Intern",
    "IIT Bombay FOSSEE",
    "Top 10 of 18,000+",
    "Top 10/18k Guidewire DevTrails",
    "Top 10/18K Guidewire DevTrails",
    "Rs. 1 Lakh + PPO",
)

_WEEK_PREFIX_RE = re.compile(
    r"^(Weeks?\s*\d+(?:\s*[-–]\s*\d+)?)(\s*\([^)]+\))?\s*:\s*(.+)$",
    re.DOTALL | re.IGNORECASE,
)
_INLINE_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_PAREN_REDUNDANT_URL_RE = re.compile(
    r"\b(Drake|ContextOps|Finance-RAG|Finance-Rag|Kaaval|Aegis|Orythm)\s*\((?:https?://[^\s)]+)\)"
)
_INLINE_TOKEN_RE = re.compile(
    r"(\[[^\]]+\]\(https?://[^\s)]+\)"
    r"|https?://[^\s,;)>\]]+"
    r"|\*\*[^*]+\*\*"
    r"|\b(?:Drake|ContextOps|Finance-RAG|Kaaval|Aegis|Orythm|headlamp-nrc-plugin)\b"
    r"|643\+\s*CNCF\s*&\s*Linux\s*Foundation\s*Commits"
    r"|643\+\s*upstream\s*CNCF"
    r"|IIT\s*Bombay\s*Research\s*Intern"
    r"|IIT\s*Bombay\s*FOSSEE"
    r"|Top\s*10\s*of\s*18,000\+"
    r"|Top\s*10/18[kK]\s*Guidewire\s*DevTrails"
    r"|Rs\.\s*1\s*Lakh\s*\+\s*PPO)"
)


@dataclass(frozen=True)
class ResearchDocResult:
    local_path: Path
    gdoc_url: str = ""
    pdf_path: Optional[Path] = None
    error: str = ""


def _cell(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "-").replace("|", "/")).strip() or "-"


def _strip_backticks_and_normalize(text: str) -> str:
    """Remove inline backticks and normalize project spelling so zero Courier New or raw markdown leaks."""
    cleaned = re.sub(r"`+([^`]*)`+", r"\1", text or "")
    cleaned = cleaned.replace("Finance-Rag", "Finance-RAG")
    # Collapse redundant raw URL parentheticals immediately after a linked project badge
    cleaned = _PAREN_REDUNDANT_URL_RE.sub(lambda m: "Finance-RAG" if m.group(1) == "Finance-Rag" else m.group(1), cleaned)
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


def _pretty_url_label(url: str) -> str:
    label = re.sub(r"^https?://(?:www\.)?", "", url).rstrip("/")
    return label or url


def _inline_runs(text: str, *, font_size: float = BODY_SIZE, base_color: str = COLOR_BODY) -> list[dict]:
    """Parse prose into explicit Roboto rich-text runs with project links, metric highlights, and zero markdown."""
    cleaned = _strip_backticks_and_normalize(text)
    if not cleaned:
        return [_run("", font_size=font_size, text_color=base_color)]

    runs: list[dict] = []
    pos = 0
    for match in _INLINE_TOKEN_RE.finditer(cleaned):
        start, end = match.span()
        if start > pos:
            plain = cleaned[pos:start].replace("**", "")
            if plain:
                runs.append(_run(plain, font_size=font_size, text_color=base_color))
        tok = match.group(0)

        md_link = _INLINE_MD_LINK_RE.fullmatch(tok)
        if md_link:
            lbl, href = md_link.group(1).replace("**", "").strip(), md_link.group(2).strip()
            if lbl in PROJECT_LINKS:
                runs.append(_run(
                    lbl,
                    font_size=font_size,
                    bold=True,
                    text_color=HL_SKY_FG,
                    background_color=HL_SKY_BG,
                    url=href,
                ))
            else:
                runs.append(_run(lbl, font_size=font_size, bold=False, text_color=COLOR_LINK, url=href))
        elif tok.startswith(("http://", "https://")):
            runs.append(_run(
                _pretty_url_label(tok),
                font_size=font_size,
                bold=False,
                text_color=COLOR_LINK,
                url=tok,
            ))
        elif tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            inner = tok[2:-2].strip()
            if inner in PROJECT_LINKS:
                runs.append(_run(
                    inner,
                    font_size=font_size,
                    bold=True,
                    text_color=HL_SKY_FG,
                    background_color=HL_SKY_BG,
                    url=PROJECT_LINKS[inner],
                ))
            else:
                runs.append(_run(inner, font_size=font_size, bold=True, text_color=COLOR_TITLE))
        elif tok in PROJECT_LINKS:
            runs.append(_run(
                tok,
                font_size=font_size,
                bold=True,
                text_color=HL_SKY_FG,
                background_color=HL_SKY_BG,
                url=PROJECT_LINKS[tok],
            ))
        elif tok in EXTRA_REPO_LINKS:
            runs.append(_run(
                tok,
                font_size=font_size,
                bold=True,
                text_color=COLOR_LINK,
                url=EXTRA_REPO_LINKS[tok],
            ))
        else:
            # Mint-highlighted proof metric
            runs.append(_run(
                re.sub(r"\s+", " ", tok),
                font_size=font_size,
                bold=True,
                text_color=HL_MINT_FG,
                background_color=HL_MINT_BG,
            ))
        pos = end

    if pos < len(cleaned):
        tail = cleaned[pos:].replace("**", "")
        if tail:
            runs.append(_run(tail, font_size=font_size, text_color=base_color))

    # Ensure a paragraph never ends on a background_color or url run so trailing newline never inherits highlight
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


def _lower_clause_start(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return stripped
    first_word = stripped.split()[0].rstrip(":,.;")
    if (
        len(first_word) > 1
        and first_word[0].isupper()
        and first_word[1:].islower()
        and first_word not in PROJECT_LINKS
        and first_word not in EXTRA_REPO_LINKS
    ):
        return stripped[0].lower() + stripped[1:]
    return stripped


def _extract_fast_start_summary(contribution_plan: list[str], company_name: str) -> tuple[str, str]:
    """Return (week_badge, concise_deliverable_clause) for the Executive Triage Callout Box."""
    if not contribution_plan:
        return "Week 1–2", f"ship high-leverage engineering fixes across {company_name}'s core stack."
    first = _strip_backticks_and_normalize(contribution_plan[0]).replace("**", "")
    m = _WEEK_PREFIX_RE.match(first)
    if m:
        week_badge = _normalize_week_label(m.group(1))
        rest = _lower_clause_start(m.group(3))
    else:
        week_badge = "Week 1–2"
        rest = _lower_clause_start(first)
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
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
    date_str: Optional[str] = None,
) -> list[dict]:
    """Build a `gdocs mutate batch` operation list with uniform Roboto typography and inline color highlighters."""
    name = display_name(company.company_name)
    founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or f"{name} Engineering Team"
    resolved_date = date_str or datetime.now(timezone.utc).strftime("%B %d, %Y")
    track = research.target_role_track.title()
    role_display = _strip_backticks_and_normalize(role) if role else track
    week1_badge, week1_clause = _extract_fast_start_summary(research.contribution_plan, name)

    ops: list[dict] = [
        {
            "op": "set-default-style",
            "font_family": FONT_FAMILY,
            "font_size": BODY_SIZE,
            "text_color": COLOR_BODY,
            "line_spacing": 115,
            "space_below": 4,
        },
        {
            "op": "delete-bullets",
            "start": 1,
            "end": 2,
        },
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
            "text": f"Prepared for: {_cell(founder)} ({name})  ·  Author: Sreejesh S  ·  Date: {resolved_date}",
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
                _run(
                    "Internship Fit & Fast-Start Summary: ",
                    font_size=CALLOUT_SIZE,
                    bold=True,
                    text_color=COLOR_H2,
                ),
                _run(
                    role_display,
                    font_size=CALLOUT_SIZE,
                    bold=True,
                    text_color=COLOR_BODY,
                    background_color=HL_YELLOW_BG,
                    url=apply_url or "",
                ),
                _run(" — ready to own ", font_size=CALLOUT_SIZE, text_color=COLOR_BODY),
                _run(
                    week1_badge,
                    font_size=CALLOUT_SIZE,
                    bold=True,
                    text_color=HL_MINT_FG,
                    background_color=HL_MINT_BG,
                ),
                _run(": ", font_size=CALLOUT_SIZE, bold=True, text_color=COLOR_BODY),
                *_inline_runs(week1_clause, font_size=CALLOUT_SIZE, base_color=COLOR_BODY),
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
                        _run(
                            role_display,
                            font_size=TABLE_SIZE,
                            bold=True,
                            text_color=COLOR_TITLE,
                            url=apply_url or "",
                        ),
                        _run(" (Backend / Full-Stack / AI Agents / Data Science)", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                    ],
                ],
                [
                    [_run("Candidate", font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE)],
                    [_run(
                        "Sreejesh S  ·  B.E. CSE '28  ·  FOSSEE Research Intern @ IIT Bombay  ·  643+ CNCF OSS Commits",
                        font_size=TABLE_SIZE,
                        text_color=COLOR_BODY,
                    )],
                ],
                [
                    [_run("Links & Contact", font_size=TABLE_SIZE, bold=True, text_color=COLOR_TITLE)],
                    [
                        _run("sreejesh06.me", font_size=TABLE_SIZE, text_color=COLOR_LINK, url="https://www.sreejesh06.me"),
                        _run("  ·  ", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                        _run("github.com/Sreejesh06", font_size=TABLE_SIZE, text_color=COLOR_LINK, url="https://github.com/Sreejesh06"),
                        _run("  ·  ", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                        _run("linkedin.com/in/sreejesh-", font_size=TABLE_SIZE, text_color=COLOR_LINK, url="https://www.linkedin.com/in/sreejesh-"),
                        _run("  ·  sreejesh25122006@gmail.com", font_size=TABLE_SIZE, text_color=COLOR_BODY),
                    ],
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
        return {
            "op": "rich-text",
            "bullet_preset": "BULLET_DISC_CIRCLE_SQUARE",
            "font_family": FONT_FAMILY,
            "font_size": BODY_SIZE,
            "text_color": COLOR_BODY,
            "space_below": space_below,
            "runs": runs,
        }

    # Section 1: Why <Company>'s Wedge Stands Out
    ops.append(_h2(f"1. Why {name}'s Wedge Stands Out"))
    ops.append({
        "op": "rich-text",
        "font_family": FONT_FAMILY,
        "font_size": BODY_SIZE,
        "text_color": COLOR_BODY,
        "space_below": 4,
        "runs": _inline_runs(research.company_stand),
    })

    # Section 2: Live Product & Momentum Signals Studied
    ops.append(_h2("2. Live Product & Momentum Signals Studied"))
    signals = list(research.realtime_signals) if research.realtime_signals else [
        f"Reviewed {name}'s live product workflows and technical surface on {domain}."
    ]
    for sig in signals:
        ops.append(_bullet(_inline_runs(sig)))
    if intel and intel.github_owner:
        gh_url = f"https://github.com/{intel.github_owner}"
        ops.append(_bullet([
            _run("Open-Source / GitHub Footprint: ", bold=True, text_color=COLOR_TITLE),
            _run(f"github.com/{intel.github_owner}", text_color=COLOR_LINK, url=gh_url),
            _run(" "),
        ]))

    # Section 3: Observed Stack & System Architecture
    ops.append(_h2("3. Observed Stack & System Architecture"))
    stack_items = list(research.stack_and_architecture) if research.stack_and_architecture else [
        "Modern web, API, and AI/data application stack inferred from live product workflows."
    ]
    for st in stack_items:
        ops.append(_bullet(_inline_runs(st)))

    # Section 4: High-Leverage Engineering Bottlenecks & Edge Cases
    ops.append(_h2("4. High-Leverage Engineering Bottlenecks & Edge Cases"))
    ops.append({
        "op": "rich-text",
        "font_family": FONT_FAMILY,
        "font_size": CALLOUT_SIZE,
        "text_color": COLOR_BODY,
        "paragraph_bg_color": BG_CALLOUT_AMBER,
        "space_below": 6,
        "runs": [
            _run("Ownership Focus: ", font_size=CALLOUT_SIZE, bold=True, text_color="#854d0e"),
            _run(
                f"While studying {name}'s product and workflows, here are the sharpest engineering edges where an intern can take ownership immediately and free up founder bandwidth:",
                font_size=CALLOUT_SIZE,
                text_color=COLOR_BODY,
            ),
        ],
    })
    for idx, flaw in enumerate(research.flaws_and_gaps, 1):
        cleaned_flaw = _strip_backticks_and_normalize(flaw)
        flaw_runs: list[dict] = [
            _run(
                f"Edge Case {idx}",
                bold=True,
                text_color=COLOR_TITLE,
                background_color=HL_YELLOW_BG,
            ),
            _run(": ", bold=True, text_color=COLOR_TITLE),
            *_inline_runs(cleaned_flaw),
        ]
        ops.append(_bullet(flaw_runs, space_below=4))

    # Section 5: Proposed 30-Day Contribution Plan
    ops.append(_h2(f"5. Proposed 30-Day Contribution Plan ({track})"))
    default_weeks = ("Week 1–2", "Week 2–3", "Week 3–4", "Week 4")
    for idx, item in enumerate(research.contribution_plan):
        cleaned_item = _strip_backticks_and_normalize(item)
        m = _WEEK_PREFIX_RE.match(cleaned_item.replace("**", ""))
        if m:
            week_badge = _normalize_week_label(m.group(1))
            subtitle = (m.group(2) or "").strip()
            body_part = m.group(3).strip()
            plan_runs: list[dict] = [
                _run(
                    week_badge,
                    bold=True,
                    text_color=HL_MINT_FG,
                    background_color=HL_MINT_BG,
                ),
            ]
            if subtitle:
                plan_runs.append(_run(f" {subtitle}: ", bold=True, text_color=COLOR_TITLE))
            else:
                plan_runs.append(_run(": ", bold=True, text_color=COLOR_TITLE))
            plan_runs.extend(_inline_runs(body_part))
        else:
            fallback_badge = default_weeks[min(idx, len(default_weeks) - 1)]
            plan_runs = [
                _run(
                    fallback_badge,
                    bold=True,
                    text_color=HL_MINT_FG,
                    background_color=HL_MINT_BG,
                ),
                _run(": ", bold=True, text_color=COLOR_TITLE),
                *_inline_runs(cleaned_item),
            ]
        ops.append(_bullet(plan_runs, space_below=4))

    # Section 6: Technical Questions I'd Love to Jam On
    ops.append(_h2("6. Technical Questions I'd Love to Jam On"))
    for idx, q in enumerate(research.call_questions, 1):
        ops.append(_bullet([
            _run(f"Q{idx}: ", bold=True, text_color=COLOR_H2),
            *_inline_runs(q),
        ]))

    # Section 7: Relevant Systems I've Built & Shipped
    ops.append(_h2("7. Relevant Systems I've Built & Shipped"))
    ops.append(_bullet([
        _run("Drake", bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=PROJECT_LINKS["Drake"]),
        _run(" ("),
        _run("github.com/Bit-Aura/drake", text_color=COLOR_LINK, url=PROJECT_LINKS["Drake"]),
        _run("): Multi-stage AI workflow engine clustering OpenAPI specs into execution DAGs via Sentence Transformers + Leiden community detection, paired with a policy-enforced MCP proxy and deterministic rollback."),
    ]))
    ops.append(_bullet([
        _run("ContextOps", bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=PROJECT_LINKS["ContextOps"]),
        _run(" ("),
        _run("github.com/Sreejesh06/contextOps", text_color=COLOR_LINK, url=PROJECT_LINKS["ContextOps"]),
        _run("): Stateful LangGraph + MCP + PostgreSQL (pgvector) + Redis incident triage platform."),
    ]))
    ops.append(_bullet([
        _run("Finance-RAG", bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=PROJECT_LINKS["Finance-RAG"]),
        _run(" ("),
        _run("github.com/Sreejesh06/Finance-Rag", text_color=COLOR_LINK, url=PROJECT_LINKS["Finance-RAG"]),
        _run(") & "),
        _run("Kaaval", bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=PROJECT_LINKS["Kaaval"]),
        _run(" ("),
        _run("github.com/Sreejesh06/Kaaval", text_color=COLOR_LINK, url=PROJECT_LINKS["Kaaval"]),
        _run("): Go/ChromaDB v2 autonomous financial table RAG (1200-word chunks) and a zero-hardware 48 kHz browser AudioWorklet ultrasonic DSP & voice triage system."),
    ]))
    ops.append(_bullet([
        _run(
            "643+ CNCF & Linux Foundation Commits",
            bold=True,
            text_color=HL_MINT_FG,
            background_color=HL_MINT_BG,
        ),
        _run(" + "),
        _run(
            "IIT Bombay Research Intern",
            bold=True,
            text_color=HL_MINT_FG,
            background_color=HL_MINT_BG,
        ),
        _run(": Shipped Go, TypeScript, Python, and Java fixes across Kubernetes node-readiness-controller, Headlamp ("),
        _run("headlamp-nrc-plugin", text_color=COLOR_LINK, url=EXTRA_REPO_LINKS["headlamp-nrc-plugin"]),
        _run("), Kubescape, and Hyperledger; Adya AI Hackathon Winner ("),
        _run(
            "Rs. 1 Lakh + PPO",
            bold=True,
            text_color=HL_MINT_FG,
            background_color=HL_MINT_BG,
        ),
        _run("); Guidewire DevTrails "),
        _run(
            "Top 10 of 18,000+",
            bold=True,
            text_color=HL_MINT_FG,
            background_color=HL_MINT_BG,
        ),
        _run(" ("),
        _run("Aegis", bold=True, text_color=HL_SKY_FG, background_color=HL_SKY_BG, url=PROJECT_LINKS["Aegis"]),
        _run("); LeetCode 1844 (Top 15%)."),
    ]))

    return ops


def render_research_markdown(
    domain: str,
    url: str,
    company: CompanyProfile,
    research: CompanyResearch,
    intel: Optional[LiveIntel] = None,
    *,
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
) -> str:
    """Format a polished, founder-facing Engineering Observations & Internship Proposal Markdown document."""
    name = display_name(company.company_name)
    founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or f"{name} Engineering Team"
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    track = research.target_role_track.title()
    role_line = f"[{role}]({apply_url})" if role and apply_url else (role or track)

    lines: list[str] = [
        f"# {name} - Architecture Notes & {track} Proposal",
        "",
        f"**Prepared for:** {_cell(founder)} ({name}) | **Author:** Sreejesh S | **Date:** {date_str}",
        "",
        "| Overview | Details |",
        "| --- | --- |",
        f"| **Company** | {_cell(name)} ([{domain}]({url})) |",
        f"| **Target Internship Track** | **{role_line}** (Backend / Full-Stack / AI Agents / Data Science) |",
        f"| **Candidate** | Sreejesh S - B.E. CSE '28 · FOSSEE Research Intern @ IIT Bombay · 643+ CNCF OSS Commits |",
        "| **Links & Contact** | [sreejesh06.me](https://www.sreejesh06.me) · [github.com/Sreejesh06](https://github.com/Sreejesh06) · [linkedin.com/in/sreejesh-](https://www.linkedin.com/in/sreejesh-) · sreejesh25122006@gmail.com |",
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
        lines.append(f"- **Open-Source / GitHub Footprint:** [github.com/{intel.github_owner}](https://github.com/{intel.github_owner})")
    lines.append("")

    lines += [
        "## 3. Observed Stack & System Architecture",
        "",
    ]
    if research.stack_and_architecture:
        lines += [f"- {s}" for s in research.stack_and_architecture]
    else:
        lines.append("- Modern web, API, and AI/data application stack inferred from live product workflows.")
    lines.append("")

    lines += [
        "## 4. High-Leverage Engineering Bottlenecks & Edge Cases",
        "",
        f"While studying {name}'s product and workflows, here are the sharpest engineering edges where an intern can take ownership and free up founder bandwidth immediately:",
        "",
    ]
    for idx, flaw in enumerate(research.flaws_and_gaps, 1):
        lines.append(f"{idx}. {flaw}")
    lines.append("")

    lines += [
        f"## 5. Proposed 30-Day Contribution Plan ({track})",
        "",
    ]
    for item in research.contribution_plan:
        lines.append(f"- {item}")
    lines.append("")

    lines += [
        "## 6. Technical Questions I'd Love to Jam On",
        "",
    ]
    for idx, q in enumerate(research.call_questions, 1):
        lines.append(f"{idx}. {q}")
    lines.append("")

    lines += [
        "## 7. Relevant Systems I've Built & Shipped",
        "",
        "- **Drake ([github.com/Bit-Aura/drake](https://github.com/Bit-Aura/drake)):** Multi-stage AI workflow engine clustering OpenAPI specs into execution DAGs via Sentence Transformers + Leiden community detection, paired with a policy-enforced MCP proxy and deterministic rollback.",
        "- **ContextOps ([github.com/Sreejesh06/contextOps](https://github.com/Sreejesh06/contextOps)):** Stateful LangGraph + MCP + PostgreSQL (pgvector) + Redis incident triage platform.",
        "- **Finance-RAG ([github.com/Sreejesh06/Finance-Rag](https://github.com/Sreejesh06/Finance-Rag)) & Kaaval ([github.com/Sreejesh06/Kaaval](https://github.com/Sreejesh06/Kaaval)):** Go/ChromaDB v2 autonomous financial table RAG (1200-word chunks) and a zero-hardware 48 kHz browser AudioWorklet ultrasonic DSP & voice triage system.",
        "- **643+ CNCF & Linux Foundation Commits + IIT Bombay Research Intern:** Shipped Go, TypeScript, Python, and Java fixes across Kubernetes node-readiness-controller, Headlamp ([headlamp-nrc-plugin](https://github.com/Sreejesh06/headlamp-nrc-plugin)), Kubescape, and Hyperledger; Adya AI Hackathon Winner (Rs. 1 Lakh + PPO); Guidewire DevTrails Top 10 of 18,000+ ([Aegis](https://aegis-alpha-ebon.vercel.app)); LeetCode 1844 (Top 15%).",
        "",
    ]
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
    """Export a Google Doc ID directly to a clean local PDF for attaching to a Gmail draft."""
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
    """Replace all content in an existing Google Doc with styled batch operations and optionally export PDF."""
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
    """Create a paged Google Doc via `gdocs mutate create` and populate it via `gdocs mutate batch --replace-all`."""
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
            return "", None, batch_err
        return url, exported, ""

    exported = export_gdoc_pdf(gdocs_bin, doc_id, pdf_out) if pdf_out else None
    return url, exported, ""


def _create_via_docs_api(token_file: Path, title: str, markdown: str) -> tuple[str, str]:
    """Fallback when running outside Antigravity with a local OAuth token.json carrying Google Docs scope."""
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
    to_email: str = "",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
) -> ResearchDocResult:
    """Save `research/<domain>.md` locally, create a styled Google Doc, and export a PDF copy for attachment."""
    markdown = render_research_markdown(
        domain, url, company, research, intel,
        to_email=to_email, role=role, apply_url=apply_url, size=size,
    )
    research_dir = settings.research_dir if settings.research_dir.is_absolute() else ROOT / settings.research_dir
    research_dir.mkdir(parents=True, exist_ok=True)
    md_path = research_dir / f"{domain}.md"
    md_path.write_text(markdown, encoding="utf-8")

    if not settings.create_research_gdoc:
        return ResearchDocResult(local_path=md_path)

    ops = build_research_doc_batch_ops(
        domain, url, company, research, intel,
        to_email=to_email, role=role, apply_url=apply_url, size=size,
    )
    clean_slug = re.sub(r"[^a-z0-9]+", "-", display_name(company.company_name).lower()).strip("-") or domain.split(".")[0]
    pdf_target = research_dir / "pdfs" / f"{clean_slug}-engineering-notes-sreejesh.pdf"
    title = f"{display_name(company.company_name)} - Engineering & Internship Proposal (Sreejesh S)"
    gdocs_bin = find_gdocs_binary(settings.gdocs_bin)
    if gdocs_bin:
        gdoc_url, pdf_path, err = _create_via_gdocs_cli(gdocs_bin, md_path, title, pdf_out=pdf_target, ops=ops)
        if gdoc_url:
            return ResearchDocResult(local_path=md_path, gdoc_url=gdoc_url, pdf_path=pdf_path)
        log.warning("Google Doc CLI creation failed for %s (%s); trying Docs API fallback", domain, err)
    else:
        err = "gdocs CLI not found on PATH"

    api_url, api_err = _create_via_docs_api(settings.google_token_file, title, markdown)
    if api_url:
        return ResearchDocResult(local_path=md_path, gdoc_url=api_url)
    return ResearchDocResult(local_path=md_path, error=f"{err}; {api_err}")
