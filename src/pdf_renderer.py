"""Sandboxed local Typst PDF & SVG renderer with 4 anti-fingerprint themes (`rendercv #598` hardened)."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Optional

import typst

from src.profile import Profile
from src.utils import display_name

if TYPE_CHECKING:  # pragma: no cover
    from src.intelligence.extractor import CompanyProfile
    from src.research import CompanyResearch, LiveIntel

AUTO_THEMES: tuple[str, ...] = ("stripe_rfc", "linear_minimal", "academic_systems", "arch_matrix")
THEMES: tuple[str, ...] = ("stripe_rfc", "linear_minimal", "academic_systems", "arch_matrix", "bauhaus_riso")
ThemeName = Literal["stripe_rfc", "linear_minimal", "academic_systems", "arch_matrix", "bauhaus_riso", "auto"]
THEMES_DIR = Path(__file__).resolve().parent / "themes"

_PHASE_PREFIX_RE = re.compile(
    r"^(Weeks?\s*\d+(?:\s*[-–]\s*\d+)?|Days?\s*\d+(?:\s*[-–]\s*\d+)?|Phase\s*\d+|Sprint\s*\d+)"
    r"(?:\s*\([^)]+\))?\s*:\s*(.+)$",
    re.DOTALL | re.IGNORECASE,
)


class PdfRenderError(RuntimeError):
    """Typst compilation failed or produced invalid output."""


@dataclass(frozen=True)
class RenderedArtifact:
    pdf_path: Path
    markdown_path: Path
    theme_used: str
    compile_ms: int
    gdoc_url: str = ""
    svg_pages: tuple[bytes, ...] = ()


def select_theme(user_key: str, domain: str, requested: str = "auto") -> str:
    """Deterministically choose one of the 4 default themes via SHA-256(user:domain), or honor any of the 5 built-in themes."""
    req = (requested or "auto").strip().lower()
    if req != "auto":
        if req not in THEMES:
            raise ValueError(f"Unknown theme {requested!r}; choose from: auto, {', '.join(THEMES)}")
        return req
    seed = f"{(user_key or 'candidate').lower().strip()}:{(domain or 'startup').lower().strip()}".encode("utf-8")
    digest = hashlib.sha256(seed).digest()
    return AUTO_THEMES[digest[0] % len(AUTO_THEMES)]


def _pretty_url(url: str) -> str:
    return re.sub(r"^https?://(?:www\.)?", "", (url or "").strip()).rstrip("/")


def _normalize_plan_items(raw_items: Any) -> list[dict[str, str]]:
    if not isinstance(raw_items, (list, tuple)):
        return []
    default_phases = ("Week 1–2", "Week 2–3", "Week 3–4", "Week 4+")
    out: list[dict[str, str]] = []
    for idx, item in enumerate(raw_items):
        fallback = default_phases[min(idx, len(default_phases) - 1)]
        if isinstance(item, dict):
            phase = str(item.get("phase") or fallback).strip() or fallback
            detail = str(item.get("detail") or item.get("raw") or "").strip()
            raw_txt = str(item.get("raw") or f"{phase}: {detail}").strip()
            if detail:
                out.append({"phase": phase, "detail": detail, "raw": raw_txt})
            continue
        if item is None:
            continue
        text = re.sub(r"`+([^`]*)`+", r"\1", str(item)).replace("**", "").strip()
        if not text:
            continue
        m = _PHASE_PREFIX_RE.match(text)
        if m:
            phase = re.sub(r"(\d)\s*-\s*(\d)", r"\1–\2", m.group(1).strip())
            detail = m.group(2).strip()
        else:
            phase = fallback
            detail = text
        out.append({"phase": phase, "detail": detail, "raw": text})
    return out


def _clean_str_list(raw: Any) -> list[str]:
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    for item in raw:
        if item is None:
            continue
        s = re.sub(r"`+([^`]*)`+", r"\1", str(item)).replace("**", "").strip()
        if s:
            out.append(s)
    return out


def normalize_typst_payload(raw: dict[str, Any], *, resolved_theme: str = "stripe_rfc") -> dict[str, Any]:
    """Guarantee every canonical key in `sys.inputs.payload` is present and type-safe (never None)."""
    def _s(key: str, default: str = "") -> str:
        val = raw.get(key)
        return str(val).strip() if val is not None else default

    raw_links = raw.get("author_links")
    links: list[dict[str, str]] = []
    if isinstance(raw_links, (list, tuple)):
        for lk in raw_links:
            if isinstance(lk, dict):
                u = str(lk.get("url") or "").strip()
                lbl = str(lk.get("label") or "Link").strip()
                disp = str(lk.get("display") or _pretty_url(u) or lbl).strip()
                if u or disp:
                    links.append({"label": lbl, "url": u, "display": disp})
            elif isinstance(lk, str) and lk.strip():
                u = lk.strip()
                links.append({"label": "Link", "url": u, "display": _pretty_url(u) or u})

    raw_systems = raw.get("shipped_systems")
    systems: list[dict[str, Any]] = []
    if isinstance(raw_systems, (list, tuple)):
        for sys_it in raw_systems:
            if isinstance(sys_it, dict):
                nm = str(sys_it.get("name") or "").strip()
                if not nm:
                    continue
                doms = sys_it.get("domains")
                dom_list = [str(d).strip() for d in doms if str(d).strip()] if isinstance(doms, (list, tuple)) else []
                systems.append({
                    "name": nm,
                    "url": str(sys_it.get("url") or "").strip(),
                    "domains": dom_list,
                    "summary": str(sys_it.get("summary") or "").strip(),
                })
            elif hasattr(sys_it, "name"):
                systems.append({
                    "name": str(getattr(sys_it, "name", "")).strip(),
                    "url": str(getattr(sys_it, "url", "")).strip(),
                    "domains": list(getattr(sys_it, "domains", ())),
                    "summary": str(getattr(sys_it, "summary", "")).strip(),
                })

    company_name = _s("company_name", "Target Startup")
    role_track = _s("target_role_track", "Software Engineering Intern")

    return {
        "schema_version": 1,
        "mode": _s("mode", "internship"),
        "theme": resolved_theme,
        "date_str": _s("date_str", datetime.now(timezone.utc).strftime("%B %d, %Y")),
        "doc_title": _s("doc_title", f"{company_name} — Engineering Architecture Notes & Proposal"),
        "doc_subtitle": _s("doc_subtitle", f"30-Day {role_track} Contribution Plan"),
        "company_name": company_name,
        "domain": _s("domain"),
        "company_url": _s("company_url"),
        "founder_name": _s("founder_name", f"{company_name} Engineering Team"),
        "target_role_track": role_track,
        "open_role": _s("open_role"),
        "open_role_url": _s("open_role_url"),
        "company_size": _s("company_size"),
        "github_owner": _s("github_owner"),
        "github_url": _s("github_url"),
        "author_name": _s("author_name", "Candidate"),
        "author_email": _s("author_email"),
        "author_headline": _s("author_headline"),
        "author_stack": _s("author_stack"),
        "author_links": links,
        "company_stand": _s("company_stand"),
        "realtime_signals": _clean_str_list(raw.get("realtime_signals")),
        "stack_and_architecture": _clean_str_list(raw.get("stack_and_architecture")),
        "flaws_and_gaps": _clean_str_list(raw.get("flaws_and_gaps")),
        "contribution_plan": _normalize_plan_items(raw.get("contribution_plan")),
        "call_questions": _clean_str_list(raw.get("call_questions")),
        "shipped_systems": systems,
        "proof_metrics": _clean_str_list(raw.get("proof_metrics")),
        "pr_url": _s("pr_url"),
        "ai_disclosure": _s("ai_disclosure"),
        "human_note": _s("human_note"),
    }


def build_typst_payload(
    *,
    domain: str,
    company_url: str,
    company: "CompanyProfile",
    research: "CompanyResearch",
    profile: Optional[Profile] = None,
    intel: Optional["LiveIntel"] = None,
    mode: str = "internship",
    theme: str = "stripe_rfc",
    role: Optional[str] = None,
    apply_url: Optional[str] = None,
    size: str = "",
    pr_url: str = "",
    ai_disclosure: str = "",
    human_note: str = "",
    doc_subtitle: str = "",
    date_str: Optional[str] = None,
) -> dict[str, Any]:
    """Build the canonical `sys.inputs.payload` JSON dictionary from domain models and `Profile`."""
    co_name = display_name(company.company_name)
    founder = " ".join(p for p in (company.founder_first_name, company.founder_last_name) if p) or f"{co_name} Engineering Team"
    track_title = research.target_role_track.title()

    author_links: list[dict[str, str]] = []
    if profile is not None:
        for label, val in (
            ("Portfolio", profile.portfolio or ""),
            ("GitHub", profile.github or ""),
            ("LinkedIn", profile.linkedin or ""),
            ("Resume", (profile.resume or "") if (profile.resume or "").startswith(("http://", "https://")) else ""),
        ):
            if val:
                author_links.append({"label": label, "url": val, "display": _pretty_url(val) or val})

    gh_owner = intel.github_owner if intel and intel.github_owner else ""
    gh_url = f"https://github.com/{gh_owner}" if gh_owner else ""

    headline_parts: list[str] = []
    if profile is not None:
        if profile.intro:
            headline_parts.append(profile.intro.rstrip("."))
        if profile.proof_metrics:
            headline_parts.extend(profile.proof_metrics[:2])

    subtitle = doc_subtitle or (
        f"Technical Bottleneck Audit & Sprint Proposal" if mode == "freelance-audit"
        else f"Open-Source First-PR Technical Note" if mode == "oss-first-pr"
        else f"Developer Adoption & Hackathon Track Brief" if mode == "hackathon-sponsor"
        else f"30-Day {track_title} Contribution Plan"
    )

    raw = {
        "mode": mode,
        "theme": theme,
        "date_str": date_str or datetime.now(timezone.utc).strftime("%B %d, %Y"),
        "doc_title": f"{co_name} — Engineering Architecture Notes & Proposal",
        "doc_subtitle": subtitle,
        "company_name": co_name,
        "domain": domain,
        "company_url": company_url,
        "founder_name": founder,
        "target_role_track": track_title,
        "open_role": role or "",
        "open_role_url": apply_url or "",
        "company_size": size,
        "github_owner": gh_owner,
        "github_url": gh_url,
        "author_name": profile.name if profile else "Candidate",
        "author_email": profile.email if profile else "",
        "author_headline": " · ".join(headline_parts),
        "author_stack": profile.stack if profile else "",
        "author_links": author_links,
        "company_stand": research.company_stand,
        "realtime_signals": list(research.realtime_signals),
        "stack_and_architecture": list(research.stack_and_architecture),
        "flaws_and_gaps": list(research.flaws_and_gaps),
        "contribution_plan": list(research.contribution_plan),
        "call_questions": list(research.call_questions),
        "shipped_systems": [
            {"name": s.name, "url": s.url, "domains": list(s.domains), "summary": s.summary}
            for s in (profile.shipped_systems if profile else ())
        ],
        "proof_metrics": list(profile.proof_metrics) if profile else [],
        "pr_url": pr_url,
        "ai_disclosure": ai_disclosure,
        "human_note": human_note,
    }
    return normalize_typst_payload(raw, resolved_theme=theme)


def render_teardown_pdf(
    payload: dict[str, Any],
    output_pdf: Path,
    *,
    theme: str = "auto",
    render_svg_preview: bool = False,
) -> tuple[Path, str, int, tuple[bytes, ...]]:
    """Compile PDF (and optional SVG pages) inside an isolated empty TemporaryDirectory passed as `root=`.

    Security (`rendercv #598` & OWASP LLM05):
      - `sandbox_dir` contains ONLY the static `.typ` template copied as `doc.typ` (zero host files or symlinks).
      - All dynamic strings enter exclusively via `sys_inputs={"payload": json.dumps(...)}` — zero code interpolation.
    """
    user_key = str(payload.get("author_email") or payload.get("author_name") or "candidate")
    domain_key = str(payload.get("domain") or payload.get("company_name") or "startup")
    resolved_theme = select_theme(user_key, domain_key, theme)

    template_src = (THEMES_DIR / f"{resolved_theme}.typ").resolve()
    if not template_src.is_relative_to(THEMES_DIR.resolve()) or not template_src.is_file():
        raise PdfRenderError(f"Built-in Typst theme template not found: {resolved_theme}")

    sanitized = normalize_typst_payload(payload, resolved_theme=resolved_theme)
    payload_json = json.dumps(sanitized, ensure_ascii=False)
    template_text = template_src.read_text(encoding="utf-8")

    t0 = time.perf_counter()
    svg_pages: tuple[bytes, ...] = ()
    try:
        with tempfile.TemporaryDirectory(prefix="proofreach_typst_") as sandbox_dir:
            sandbox_root = Path(sandbox_dir).resolve()
            sandbox_doc = sandbox_root / "doc.typ"
            sandbox_doc.write_text(template_text, encoding="utf-8")

            pdf_raw = typst.compile(
                input=str(sandbox_doc),
                output=None,
                root=str(sandbox_root),
                format="pdf",
                sys_inputs={"payload": payload_json},
            )
            pdf_bytes = bytes(pdf_raw) if isinstance(pdf_raw, (bytes, bytearray)) else b""
            if not pdf_bytes.startswith(b"%PDF-"):
                raise PdfRenderError("Typst compiler did not return valid %PDF- bytes")

            if render_svg_preview:
                svg_raw = typst.compile(
                    input=str(sandbox_doc),
                    output=None,
                    root=str(sandbox_root),
                    format="svg",
                    sys_inputs={"payload": payload_json},
                )
                if isinstance(svg_raw, (bytes, bytearray)):
                    svg_pages = (bytes(svg_raw),)
                elif isinstance(svg_raw, list):
                    svg_pages = tuple(bytes(p) for p in svg_raw if isinstance(p, (bytes, bytearray)))
    except PdfRenderError:
        raise
    except Exception as exc:
        raise PdfRenderError(f"Typst compilation failed ({resolved_theme}): {exc}") from exc

    compile_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
    output_pdf = Path(output_pdf)
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    output_pdf.write_bytes(pdf_bytes)
    return output_pdf, resolved_theme, compile_ms, svg_pages
