"""WarmKnock Model Context Protocol (MCP) Server (`warmknock-mcp`).

Exposes 7 deterministic tools over stdio so host coding agents (Claude Code, Cursor, Codex, Windsurf,
Antigravity) can run startup signal research, unclaimed issue discovery, sandboxed Typst PDF compilation,
prose lint validation, draft-only Gmail staging, and CRM tracking with $0 external LLM API keys.
"""

from __future__ import annotations

import argparse
import csv
import logging
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, Optional, Sequence

import httpx
from pydantic import ValidationError

try:
    from mcp.server.mcpserver import MCPServer as FastMCP  # mcp >= 2.0
except ImportError:  # pragma: no cover - fallback for mcp 1.x environments
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

from warmknock import __version__
from warmknock.compose import academic_email_advisory, build_gmail_compose_url, recommend_send_window
from warmknock.config import Settings, app_home, display_path, get_settings
from warmknock.db import Database
from warmknock.enrichment.email_finder import EmailFinder
from warmknock.enrichment.job_boards import JobBoardChecker
from warmknock.intelligence.extractor import CompanyProfile
from warmknock.intelligence.scraper import ScrapeError, Scraper
from warmknock.net_safety import UnsafeURLError, assert_safe_http_url
from warmknock.pdf_renderer import PdfRenderError, build_typst_payload, render_teardown_pdf
from warmknock.pipeline import build_providers
from warmknock.playbooks import (
    PlaybookGateError,
    apply_playbook_postprocess,
    enforce_playbook_gate,
    get_playbook,
    validate_playbook_draft,
)
from warmknock.profile import profile_path, Profile, ProfileError, load_profile
from warmknock.prose_lint import LintContext, detect_prose_issues, format_prose_report
from warmknock.providers import build_scraper_adapter, validate_scraper_provider, validate_search_provider
from warmknock.research import CompanyResearch, LiveIntelCollector
from warmknock.sourcing.yc_directory import yc_founders
from warmknock.tiny_fix import scan_tiny_fixes
from warmknock.utils import domain_of, normalize_url, strip_markdown

# STDIO GOLDEN RULE: Never emit log frames to stdout (reserved strictly for JSON-RPC 2.0).
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
log = logging.getLogger(__name__)

_EMAIL_ADDR_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_SAFE_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")

try:
    mcp = FastMCP("warmknock", version=__version__)
except TypeError:  # pragma: no cover - fallback for older FastMCP signatures
    mcp = FastMCP("warmknock")
    if hasattr(mcp, "_mcp_server") and hasattr(mcp._mcp_server, "version"):
        mcp._mcp_server.version = __version__


def _safe_settings() -> tuple[Optional[Settings], str]:
    try:
        return get_settings(), ""
    except (ValidationError, OSError, ValueError) as exc:
        env_shown = display_path(app_home() / ".env")
        return None, f"Invalid configuration in {env_shown}: {exc}"


def _load_optional_profile_with_hint() -> tuple[Optional[Profile], str]:
    p_path = profile_path()
    shown = display_path(p_path)
    if p_path.is_file():
        try:
            return load_profile(p_path), ""
        except ProfileError as exc:
            return None, f"Profile error in {shown}: {exc}"
    return None, f"No profile at {shown}; run `warmknock init --github <handle>` to ground pitches in your own repos."


def _load_optional_profile() -> Optional[Profile]:
    prof, _ = _load_optional_profile_with_hint()
    return prof


def _profile_summary_dict(prof: Optional[Profile]) -> Optional[dict[str, Any]]:
    if prof is None:
        return None
    return {
        "name": prof.name,
        "email": prof.email,
        "intro": prof.intro,
        "role_pitch": prof.role_pitch,
        "stack": prof.stack,
        "voice": prof.voice,
        "effective_lowercase": prof.effective_lowercase,
        "touch1_max_words": prof.touch1_max_words,
        "portfolio": prof.portfolio,
        "github": prof.github,
        "linkedin": prof.linkedin,
        "proof_metrics": list(prof.proof_metrics),
        "shipped_systems": [
            {"name": s.name, "url": s.url, "domains": list(s.domains), "summary": s.summary}
            for s in prof.shipped_systems
        ],
    }


@mcp.tool(description="Discover uncontacted early-stage startups from YC, Launch HN, HN Who's Hiring, or Product Hunt (0 API keys).")
def discover_startups(
    source: str = "yc",
    regions: str = "",
    max_team_size: int = 25,
    limit: int = 5,
) -> dict[str, Any]:
    """Query public startup feeds, deduplicate against outreach.db, and return ranked leads."""
    base_cfg, cfg_err = _safe_settings()
    if base_cfg is None:
        return {"status": "error", "error": cfg_err, "leads": [], "count": 0}
    cfg = base_cfg.model_copy(
        update={
            "yc_regions": regions or base_cfg.yc_regions,
            "prefer_regions": regions or base_cfg.prefer_regions,
            "yc_max_team_size": max(1, min(max_team_size, 250)),
        }
    )
    try:
        db = Database(cfg.db_path)
    except (OSError, sqlite3.Error) as exc:
        return {"status": "error", "error": f"Database unavailable ({display_path(cfg.db_path)}): {exc}", "leads": [], "count": 0}
    capped_limit = max(1, min(limit, 25))
    try:
        providers = build_providers(cfg, source)
    except ValueError as exc:
        return {"status": "error", "error": str(exc), "leads": [], "count": 0}

    leads_out: list[dict[str, Any]] = []
    seen: set[str] = set()
    yc_http = httpx.Client(
        timeout=min(cfg.http_timeout, 6.0),
        follow_redirects=False,
        headers={"User-Agent": cfg.user_agent},
    )
    try:
        for provider in providers:
            for lead in provider.iter_leads():
                if len(leads_out) >= capped_limit:
                    break
                try:
                    dom = domain_of(lead.url)
                except ValueError:
                    continue
                if dom in seen or db.is_known(dom) or db.is_do_not_contact(dom):
                    continue
                seen.add(dom)
                founders: list[str] = []
                if lead.founders_url:
                    try:
                        assert_safe_http_url(lead.founders_url, resolve_dns=True)
                        founders = [
                            f"{nm} ({rl})" if rl else nm
                            for nm, rl in yc_founders(lead.founders_url, yc_http)[:3]
                        ]
                    except (UnsafeURLError, ValueError, httpx.HTTPError):
                        founders = []
                leads_out.append(
                    {
                        "domain": dom,
                        "url": lead.url,
                        "name_hint": lead.name_hint or "",
                        "source": lead.source,
                        "regions": list(lead.regions or ()),
                        "founders": founders,
                    }
                )
            if len(leads_out) >= capped_limit:
                break
    except Exception as exc:
        return {"status": "error", "error": f"Startup feed discovery failed: {exc}", "leads": leads_out, "count": len(leads_out)}
    finally:
        yc_http.close()

    return {"status": "ok", "count": len(leads_out), "leads": leads_out}


@mcp.tool(description="Harvest SSRF-safe website text, /docs subpages, GitHub repos/issues, HN threads, open roles, and contact email for a startup URL.")
def inspect_company_signals(url: str, scraper: str = "", search: str = "") -> dict[str, Any]:
    """Deterministically collect public technical signals and candidate profile context (0 LLM spend)."""
    cfg, cfg_err = _safe_settings()
    if cfg is None:
        return {"status": "error", "error": cfg_err}
    updates: dict[str, Any] = {}
    try:
        if scraper.strip():
            updates["scraper_provider"] = validate_scraper_provider(scraper)
        if search.strip():
            updates["search_provider"] = validate_search_provider(search)
        if updates:
            cfg = cfg.model_copy(update=updates)
        norm_url = normalize_url(url)
        dom = domain_of(norm_url)
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}

    base_scraper = Scraper(cfg)
    try:
        if cfg.scraper_provider in ("firecrawl", "jina"):
            page = build_scraper_adapter(cfg.scraper_provider, cfg, fallback=base_scraper).fetch_page(norm_url)
        else:
            page = base_scraper.fetch(norm_url)
    except (ScrapeError, ValueError, httpx.HTTPError) as exc:
        return {"status": "error", "domain": dom, "error": str(exc)}

    try:
        collector = LiveIntelCollector(cfg)
        intel = collector.collect(page.url, page.domain, page.title or dom, page=page)
    except Exception as exc:
        return {"status": "error", "domain": dom, "error": f"Signal collection failed: {exc}"}

    open_roles: list[dict[str, str]] = []
    if page.job_boards and cfg.check_job_boards:
        try:
            checked = JobBoardChecker(cfg.http_timeout).check(page.job_boards)
            for r in checked.recent(checked.engineering_roles(), cfg.max_role_age_days)[:5]:
                open_roles.append({"title": r.title, "url": r.url or "", "posted": str(r.posted or "")})
        except Exception:
            pass

    try:
        contact_res = EmailFinder(cfg).find(page.domain, page.title or dom, None, None, page.mailtos)
    except Exception:
        contact_res = None
    prof, prof_hint = _load_optional_profile_with_hint()
    window = recommend_send_window(cfg.prefer_regions, dom)

    out: dict[str, Any] = {
        "status": "ok",
        "domain": page.domain,
        "company_url": page.url,
        "scraped_page": {
            "title": page.title,
            "meta": page.meta,
            "text_excerpt": page.text[:8000],
            "pages": page.pages,
            "mailtos": page.mailtos,
        },
        "live_intel": {
            "github_owner": intel.github_owner,
            "github_repos": intel.github_repos,
            "github_open_issues": intel.github_open_issues,
            "tech_pages": [{"url": u, "excerpt": ex[:1500]} for u, ex in intel.tech_pages],
            "hn_mentions": intel.hn_mentions,
            "news_items": intel.news_items,
        },
        "open_roles": open_roles,
        "contact": (
            {
                "email": contact_res.email,
                "source": contact_res.source,
                "confidence": contact_res.confidence,
                "is_guess": contact_res.is_guess,
            }
            if contact_res
            else None
        ),
        "send_window": window.summary,
        "profile": _profile_summary_dict(prof),
    }
    if prof_hint:
        out["profile_hint"] = prof_hint
    return out


@mcp.tool(description="Scan a startup URL or GitHub owner/repo for unclaimed 0-PR issues, broken /docs 404 links, and stale README package pins.")
def find_tiny_fixes(url_or_repo: str, write_patch_brief: bool = False) -> dict[str, Any]:
    """Find concrete starter engineering wedges and optionally write a local PATCH_BRIEF.md."""
    cfg, cfg_err = _safe_settings()
    if cfg is None:
        return {"status": "error", "error": cfg_err, "candidates": []}
    prof = _load_optional_profile()
    try:
        report = scan_tiny_fixes(
            url_or_repo,
            settings=cfg,
            profile=prof,
            write_brief=write_patch_brief,
            output_root=app_home() / "fixes",
        )
    except Exception as exc:
        return {"status": "error", "error": str(exc), "candidates": []}

    return {
        "status": "ok",
        "target": report.target,
        "domain": report.domain,
        "github_owner": report.github_owner,
        "patch_brief_path": str(report.patch_brief_path) if report.patch_brief_path else "",
        "candidates": [
            {
                "kind": c.kind,
                "title": c.title,
                "url": c.url,
                "evidence": c.evidence,
                "score": c.score,
                "repo": c.repo,
                "issue_number": c.issue_number,
            }
            for c in report.candidates
        ],
    }


@mcp.tool(description="Compile a sandboxed ~80ms local Typst architecture teardown PDF across 4 anti-fingerprint themes.")
def generate_teardown_pdf(
    domain: str,
    company_name: str,
    dossier: dict[str, Any],
    theme: str = "auto",
    mode: str = "internship",
    founder_name: str = "",
    company_url: str = "",
    pr_url: str = "",
    human_note: str = "",
) -> dict[str, Any]:
    """Validate `dossier` + playbook gates, render a sandboxed local Typst PDF, and persist research in SQLite."""
    cfg, cfg_err = _safe_settings()
    if cfg is None:
        return {"status": "error", "error": cfg_err}
    try:
        clean_dom = domain_of(normalize_url(domain))
    except ValueError as exc:
        return {"status": "error", "error": f"Invalid domain {domain!r}: {exc}"}
    if not _SAFE_DOMAIN_RE.fullmatch(clean_dom):
        return {"status": "error", "error": f"Unsafe domain {clean_dom!r}"}

    try:
        spec = enforce_playbook_gate(mode, pr_url)
    except (PlaybookGateError, ValueError) as exc:
        return {"status": "rejected", "error": str(exc)}

    prof, prof_hint = _load_optional_profile_with_hint()
    use_lower = prof.effective_lowercase if prof else False

    clean_co_name = strip_markdown(company_name or "").strip() or clean_dom
    clean_founder = strip_markdown(founder_name or "").strip()
    salutation = clean_founder.split()[0] if clean_founder.split() else clean_co_name

    # Prepare CompanyResearch with sensible defaults if caller supplied partial email fields
    dossier_in = dict(dossier or {})
    dossier_in.setdefault("email_format_archetype", "repo_issue_teardown")
    dossier_in.setdefault("alignment_rationale", f"Aligned engineering teardown for {clean_co_name}.")
    dossier_in.setdefault("email_subject", f"{clean_co_name} architecture note")
    if "email_body" not in dossier_in:
        dossier_in["email_body"] = (
            f"Hi {salutation},\n\n"
            f"Studied {clean_co_name}'s engineering surface on {clean_dom} and put together a 1-page technical "
            f"architecture note mapping concrete bottlenecks to shipped systems across our stack. "
            f"Would you be open to a quick 15-min call next week to discuss how I could help out as an intern "
            f"or ship a scoped starter fix?\n\nBest,\n{prof.first_name if prof else 'Candidate'}"
        )

    try:
        validated_research = CompanyResearch.model_validate(dossier_in)
    except Exception as exc:
        return {"status": "rejected", "error": f"Dossier schema validation failed: {exc}"}

    _, ai_disclosure = apply_playbook_postprocess(
        validated_research.email_body,
        mode=spec.mode,
        pr_url=pr_url,
        lowercase=use_lower,
    )

    first_name, _, last_name = clean_founder.partition(" ")
    clean_summary = strip_markdown(validated_research.company_stand).strip()[:200] or f"{clean_co_name} engineering platform."
    clean_hook = strip_markdown(validated_research.flaws_and_gaps[0]).strip()[:220] or f"Studied {clean_co_name} workflows."
    try:
        company_obj = CompanyProfile(
            company_name=clean_co_name,
            one_line_summary=clean_summary,
            core_domain="DevTools",
            founder_first_name=first_name.strip() or None,
            founder_last_name=last_name.strip() or None,
            personalized_hook=clean_hook,
        )
    except Exception as exc:
        return {"status": "rejected", "error": f"Company metadata validation failed: {exc}"}

    chosen_theme = spec.default_theme if theme == "auto" and spec.mode != "internship" else theme
    research_dir = cfg.research_dir if cfg.research_dir.is_absolute() else app_home() / cfg.research_dir
    pdf_out = research_dir / "pdfs" / f"{clean_dom}-teardown.pdf"
    md_out = research_dir / f"{clean_dom}.md"

    try:
        research_dir.mkdir(parents=True, exist_ok=True)
        payload = build_typst_payload(
            domain=clean_dom,
            company_url=company_url or f"https://{clean_dom}",
            company=company_obj,
            research=validated_research,
            profile=prof,
            mode=spec.mode,
            theme=chosen_theme if chosen_theme != "auto" else "stripe_rfc",
            pr_url=pr_url,
            ai_disclosure=ai_disclosure,
            human_note=human_note,
            doc_subtitle=spec.doc_subtitle_template.format(track=validated_research.target_role_track.title()),
        )
        pdf_path, actual_theme, compile_ms, _ = render_teardown_pdf(payload, pdf_out, theme=chosen_theme)
    except (ValueError, PdfRenderError, OSError) as exc:
        return {"status": "error", "error": str(exc)}

    from warmknock.gdocs_client import render_research_markdown

    try:
        md_text = render_research_markdown(
            clean_dom,
            company_url or f"https://{clean_dom}",
            company_obj,
            validated_research,
            profile=prof,
        )
        md_out.write_text(md_text, encoding="utf-8")

        db = Database(cfg.db_path)
        if db.status_of(clean_dom) is None:
            db.queue(clean_dom, company_url or f"https://{clean_dom}", "mcp")
        db.save_research(clean_dom, "", validated_research.model_dump_json())
        db.save_artifact_metadata(
            clean_dom,
            pdf_path=str(pdf_path),
            pdf_theme=actual_theme,
            playbook_mode=spec.mode,
            human_note=human_note,
        )
    except (OSError, sqlite3.Error) as exc:
        return {"status": "error", "error": f"Failed to persist teardown artifact: {exc}"}

    res_out: dict[str, Any] = {
        "status": "ok",
        "domain": clean_dom,
        "pdf_path": str(pdf_path),
        "markdown_path": str(md_out),
        "theme_used": actual_theme,
        "compile_ms": compile_ms,
    }
    if prof_hint:
        res_out["profile_hint"] = prof_hint
    return res_out


@mcp.tool(description="Validate an outreach email against prose lint, word-count, and playbook gates; returns actionable feedback or stages a Gmail Compose link.")
def draft_outreach_email(
    domain: str,
    to_email: str,
    subject: str,
    body: str,
    company_name: str = "",
    founder_name: str = "",
    mode: str = "internship",
    pr_url: str = "",
    human_note: str = "",
    pdf_path: str = "",
) -> dict[str, Any]:
    """Self-correcting prose and playbook gatekeeper + Gmail Web Compose stager (never auto-sends)."""
    cfg, cfg_err = _safe_settings()
    if cfg is None:
        return {"status": "error", "valid": False, "error": cfg_err}
    try:
        clean_dom = domain_of(normalize_url(domain))
    except ValueError as exc:
        return {"status": "rejected", "valid": False, "violations": ["invalid_domain"], "fix_hint": str(exc)}

    addr = (to_email or "").strip().lower()
    if not _EMAIL_ADDR_RE.fullmatch(addr):
        return {
            "status": "rejected",
            "valid": False,
            "violations": ["invalid_email"],
            "fix_hint": f"Provide a valid recipient email address instead of {to_email!r}.",
        }

    prof, prof_hint = _load_optional_profile_with_hint()
    use_lower = prof.effective_lowercase if prof else False
    max_words = prof.touch1_max_words if (prof and mode == "internship") else None

    try:
        processed_body, ai_disclosure = apply_playbook_postprocess(
            body,
            mode=mode,
            pr_url=pr_url,
            lowercase=use_lower,
        )
        lint = validate_playbook_draft(
            subject,
            processed_body,
            mode=mode,
            pr_url=pr_url,
            enforce_lowercase=use_lower,
            max_words=max_words if mode != "oss-first-pr" else 145,
        )
    except (PlaybookGateError, ValueError) as exc:
        return {
            "status": "rejected",
            "valid": False,
            "violations": ["playbook_gate_failed"],
            "fix_hint": str(exc),
        }

    if not lint["valid"]:
        return {
            "status": "rejected",
            **lint,
        }

    try:
        db = Database(cfg.db_path)
        if db.is_do_not_contact(clean_dom):
            return {
                "status": "rejected",
                "valid": False,
                "violations": ["do_not_contact"],
                "fix_hint": f"{clean_dom} is on the permanent do_not_contact list.",
            }
        if db.email_taken(addr) and db.status_of(clean_dom) != "drafted":
            return {
                "status": "rejected",
                "valid": False,
                "violations": ["duplicate_recipient"],
                "fix_hint": f"Email {addr} already has an active draft in outreach.db.",
            }

        since_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
        if cfg.max_drafts_per_day > 0 and db.drafts_created_since(since_24h) >= cfg.max_drafts_per_day:
            return {
                "status": "rejected",
                "valid": False,
                "violations": ["daily_cap_reached"],
                "fix_hint": f"Daily craftsmanship cap reached ({cfg.max_drafts_per_day}/day). Review today's drafts before staging more.",
            }

        db.mark_drafted(
            clean_dom,
            f"https://{clean_dom}",
            "mcp",
            company_name=company_name or clean_dom,
            founder_name=founder_name or None,
            founder_email=addr,
            email_source="mcp (verified)",
            draft_id=f"mcp:{clean_dom}",
        )
        db.save_artifact_metadata(
            clean_dom,
            pdf_path=pdf_path,
            playbook_mode=get_playbook(mode).mode,
            draft_subject=subject.strip(),
            draft_body=processed_body,
            human_note=human_note,
        )
    except (OSError, sqlite3.Error) as exc:
        return {"status": "error", "valid": False, "error": f"Database error ({display_path(cfg.db_path)}): {exc}"}

    compose_url = build_gmail_compose_url(addr, subject.strip(), processed_body)
    window = recommend_send_window(cfg.prefer_regions, clean_dom)
    edu_warn = academic_email_advisory(prof.email) if (prof and prof.email) else ""

    staged_out: dict[str, Any] = {
        "status": "staged",
        "valid": True,
        "domain": clean_dom,
        "to_email": addr,
        "word_count": lint["word_count"],
        "gmail_compose_url": compose_url,
        "send_window": window.summary,
        "ai_disclosure": ai_disclosure,
        "academic_email_warning": edu_warn,
    }
    if prof_hint:
        staged_out["profile_hint"] = prof_hint
    return staged_out


@mcp.tool(description="Inspect outreach pipeline status, mark company stages, list due follow-ups, or export tracker CSV.")
def sync_crm(
    action: Literal["status", "mark_stage", "export_csv", "due_followups"] = "status",
    domain: str = "",
    stage: str = "",
    csv_path: str = "",
) -> dict[str, Any]:
    """Manage local SQLite outreach CRM state safely."""
    cfg, cfg_err = _safe_settings()
    if cfg is None:
        return {"status": "error", "error": cfg_err}
    try:
        db = Database(cfg.db_path)
    except (OSError, sqlite3.Error) as exc:
        return {"status": "error", "error": f"Database unavailable ({display_path(cfg.db_path)}): {exc}"}

    if action == "status":
        return {
            "status": "ok",
            "totals": db.stats(),
            "stages": db.stage_counts(),
            "recent": [
                {
                    "domain": r["domain"],
                    "company_name": r["company_name"] or r["domain"],
                    "status": r["status"],
                    "stage": r["stage"] or "drafted",
                    "founder_email": r["founder_email"] or "",
                }
                for r in db.recent_companies(10)
            ],
        }

    if action == "mark_stage":
        if not domain or not stage:
            return {"status": "error", "error": "Both `domain` and `stage` are required for `mark_stage`."}
        try:
            clean_dom = domain_of(normalize_url(domain))
            updated = db.set_stage(clean_dom, stage.strip().lower(), "manual")
        except ValueError as exc:
            return {"status": "error", "error": str(exc)}
        return {"status": "ok" if updated else "not_found", "domain": clean_dom, "stage": stage.strip().lower()}

    if action == "due_followups":
        cutoff = (datetime.now(timezone.utc) - timedelta(days=cfg.follow_up_after_days)).isoformat(timespec="seconds")
        due = db.due_followups(cutoff, cfg.follow_ups_per_run)
        return {
            "status": "ok",
            "count": len(due),
            "due": [
                {
                    "domain": r["domain"],
                    "company_name": r["company_name"] or r["domain"],
                    "founder_email": r["founder_email"],
                    "sent_at": r["sent_at"],
                }
                for r in due
            ],
        }

    if action == "export_csv":
        if csv_path.strip():
            raw_p = Path(csv_path.strip())
            target_csv = raw_p if raw_p.is_absolute() else (app_home() / raw_p)
        else:
            target_csv = app_home() / "tracker_export.csv"
        resolved = target_csv.resolve()
        allowed_roots = tuple(
            r for r in (app_home().resolve(), cfg.db_path.resolve().parent) if r != Path(r.anchor)
        )
        if not any(resolved.is_relative_to(r) for r in allowed_roots):
            return {"status": "error", "error": "CSV export path must stay inside the workspace directory."}

        def _csv_safe(val: Any) -> Any:
            if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
                return f"'{val}"
            return val

        rows = db.drafted()
        cols = (
            "domain",
            "company_name",
            "founder_name",
            "founder_email",
            "email_source",
            "stage",
            "stage_source",
            "drafted_at",
            "sent_at",
            "replied_at",
            "stage_at",
            "followed_up_at",
            "research_doc_url",
        )
        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            with resolved.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(cols)
                writer.writerows([_csv_safe(r[c]) for c in cols] for r in rows)
        except OSError as exc:
            return {"status": "error", "error": f"Could not write CSV export: {exc}"}
        return {"status": "ok", "csv_path": str(resolved), "rows_written": len(rows)}

    return {"status": "error", "error": f"Unknown CRM action {action!r}"}


@mcp.tool(description="Check an outreach draft or markdown string for filler phrases, puffery, weak verbs, binary contrasts, colon reveals, and formatting clutter without rewriting or scoring.")
def lint_draft(
    text: str,
    context: LintContext = "auto",
) -> dict[str, Any]:
    """Run linear-time prose lint rules on `text` (never reads filesystem paths)."""
    clean_ctx = (context or "auto").strip().lower()
    if clean_ctx not in ("auto", "short", "document"):
        return {
            "status": "error",
            "error": f"Invalid context {context!r}. Choose 'auto', 'short', or 'document'.",
        }
    issues = detect_prose_issues(text or "", context=clean_ctx)  # type: ignore[arg-type]
    serialized = [f.to_dict() for f in issues]
    return {
        "status": "ok",
        "clean": len(issues) == 0,
        "issue_count": len(issues),
        "finding_count": len(issues),
        "patterns": sorted({f.pattern for f in issues}),
        "issues": serialized,
        "findings": serialized,
        "report": format_prose_report(issues),
    }


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        prog="warmknock-mcp",
        description="WarmKnock 7-tool Model Context Protocol (MCP) server over stdio.",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio",),
        default="stdio",
        help="MCP transport protocol (default: stdio).",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, force=True)
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
