"""Persona playbooks (`internship`, `freelance-audit`, `oss-first-pr`, `hackathon-sponsor`) & 15-min call battlecard."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Optional

import httpx

from warmknock.config import Settings, get_settings
from warmknock.db import Database
from warmknock.net_safety import safe_get
from warmknock.pdf_renderer import ThemeName
from warmknock.profile import profile_path, Profile, ProfileError, load_profile
from warmknock.prose_lint import detect_prose_issues
from warmknock.research import LiveIntelCollector, audit_conversational_email, find_filler_violations
from warmknock.utils import domain_of, normalize_url

PlaybookMode = Literal["internship", "freelance-audit", "oss-first-pr", "hackathon-sponsor"]
PLAYBOOK_MODES: tuple[str, ...] = ("internship", "freelance-audit", "oss-first-pr", "hackathon-sponsor")

_GITHUB_PR_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]{1,39})/([A-Za-z0-9_.-]{1,100})/pull/([1-9]\d*)/?$"
)


class PlaybookGateError(ValueError):
    """Raised when a playbook mode guardrail is violated (e.g. missing `--pr-url` in `oss-first-pr`)."""


@dataclass(frozen=True)
class PlaybookSpec:
    mode: PlaybookMode
    doc_subtitle_template: str
    default_theme: ThemeName
    min_words: int
    max_words: int
    required_ask_keywords: tuple[str, ...]
    requires_pr_url: bool = False
    appends_ai_disclosure: bool = False


PLAYBOOKS: dict[str, PlaybookSpec] = {
    "internship": PlaybookSpec(
        mode="internship",
        doc_subtitle_template="30-Day {track} Contribution Plan",
        default_theme="stripe_rfc",
        min_words=30,
        max_words=110,
        required_ask_keywords=("intern", "role", "team", "join", "trial"),
    ),
    "freelance-audit": PlaybookSpec(
        mode="freelance-audit",
        doc_subtitle_template="Technical Bottleneck Audit & Fixed-Scope Proposal",
        default_theme="arch_matrix",
        min_words=30,
        max_words=115,
        required_ask_keywords=("scope", "ship", "pilot", "audit", "weekend", "prototype", "deliver", "engagement", "milestone"),
    ),
    "oss-first-pr": PlaybookSpec(
        mode="oss-first-pr",
        doc_subtitle_template="Open-Source First-PR Reproduction & Design Note",
        default_theme="academic_systems",
        min_words=30,
        max_words=135,
        required_ask_keywords=("pr", "pull", "patch", "review", "feedback", "maintainer", "rfc"),
        requires_pr_url=True,
        appends_ai_disclosure=True,
    ),
    "hackathon-sponsor": PlaybookSpec(
        mode="hackathon-sponsor",
        doc_subtitle_template="Developer Adoption & Hackathon Prize-Track Brief",
        default_theme="arch_matrix",
        min_words=30,
        max_words=115,
        required_ask_keywords=("hackathon", "sponsor", "track", "prize", "builders", "devrel", "sdk", "workshop"),
    ),
}


def get_playbook(mode: str = "internship") -> PlaybookSpec:
    m = (mode or "internship").strip().lower()
    if m not in PLAYBOOKS:
        raise ValueError(f"Unknown playbook mode {mode!r}; choose from: {', '.join(PLAYBOOK_MODES)}")
    return PLAYBOOKS[m]


def validate_oss_pr_url(pr_url: str) -> tuple[str, str, int]:
    """Verify `pr_url` is a real canonical `https://github.com/<owner>/<repo>/pull/<N>` URL."""
    cleaned = (pr_url or "").strip()
    if not cleaned:
        raise PlaybookGateError(
            "Mode 'oss-first-pr' requires a real GitHub pull request URL via `--pr-url https://github.com/<org>/<repo>/pull/<N>`. "
            "Run `warmknock tiny-fix <url>` first to find an unclaimed starter issue and open a human-tested PR."
        )
    m = _GITHUB_PR_URL_RE.fullmatch(cleaned)
    if not m:
        raise PlaybookGateError(
            f"Invalid `--pr-url` {pr_url!r}: must match `https://github.com/<org>/<repo>/pull/<N>` (HTTPS GitHub PR only)."
        )
    return m.group(1), m.group(2), int(m.group(3))


def build_oss_ai_disclosure(pr_url: str, *, lowercase: bool = False) -> str:
    _, _, pr_num = validate_oss_pr_url(pr_url)
    msg = f"[Note: Used WarmKnock to structure repo notes while preparing PR #{pr_num}; patch and tests verified locally by hand.]"
    return msg.lower() if lowercase else msg


def enforce_playbook_gate(mode: str, pr_url: str = "") -> PlaybookSpec:
    spec = get_playbook(mode)
    if spec.requires_pr_url:
        validate_oss_pr_url(pr_url)
    return spec


def apply_playbook_postprocess(
    body: str,
    *,
    mode: str = "internship",
    pr_url: str = "",
    lowercase: bool = False,
) -> tuple[str, str]:
    """Validate playbook gates and return `(updated_body, ai_disclosure)`."""
    spec = enforce_playbook_gate(mode, pr_url)
    if not spec.appends_ai_disclosure:
        return body, ""
    disclosure = build_oss_ai_disclosure(pr_url, lowercase=lowercase)
    # Strip square brackets/hash before plain-text email check if needed, keeping clean plain-text footer
    _, _, pr_num = validate_oss_pr_url(pr_url)
    email_footer = (
        f"note: used warmknock to organize repo signals while preparing pr {pr_num}; patch and tests verified locally by hand."
        if lowercase
        else f"Note: Used WarmKnock to organize repo signals while preparing PR {pr_num}; patch and tests verified locally by hand."
    )
    if body.strip() and "used warmknock" not in body.lower():
        body = body.rstrip() + "\n\n" + email_footer + "\n"
    return body, disclosure


def validate_playbook_draft(
    subject: str,
    body: str,
    *,
    mode: str = "internship",
    pr_url: str = "",
    enforce_lowercase: bool = False,
    max_words: Optional[int] = None,
) -> dict[str, Any]:
    """Run unified playbook and prose lint validation and return self-correcting feedback for MCP & Studio."""
    spec = enforce_playbook_gate(mode, pr_url)
    effective_max = max_words if max_words is not None else spec.max_words
    violations = audit_conversational_email(
        subject,
        body,
        min_words=spec.min_words,
        max_words=effective_max,
        enforce_lowercase=enforce_lowercase,
        required_keywords=spec.required_ask_keywords,
    )
    filler_hits = sorted(set(find_filler_violations(subject) + find_filler_violations(body)))
    lint_issues = [f.to_dict() for f in detect_prose_issues(f"{subject}\n\n{body}", context="short")]
    wc = len(body.split())

    hints: list[str] = []
    if wc > effective_max:
        hints.append(f"Trim {wc - effective_max} word(s) so the email stays <= {effective_max} words for mobile skimming.")
    elif wc < spec.min_words:
        hints.append(f"Add concrete technical context ({wc}w < {spec.min_words}w minimum).")
    if filler_hits:
        hints.append(f"Cut banned phrase(s): {', '.join(filler_hits)} and state a concrete repo, metric, or issue fact.")
    seen_fixes: set[str] = set()
    for finding in lint_issues:
        pat = finding["pattern"]
        if pat not in {"banned_words", "em_dash_overuse"} and pat not in seen_fixes:
            seen_fixes.add(pat)
            hints.append(f"[{pat}] {finding['fix']}")
    if "markdown_chars" in violations:
        hints.append("Strip markdown symbols (*, #, `) - cold emails must be plain text.")
    if "em_or_en_dash" in violations:
        hints.append("Replace em/en-dashes with commas, periods, or plain ASCII hyphens (-).")
    if "missing_call_cta" in violations:
        hints.append("End with a plain 15-min call ask or offer to send the 1-page PDF.")
    if "missing_role_or_mode_ask" in violations:
        hints.append(f"Include a clear ask matching mode '{spec.mode}' ({', '.join(spec.required_ask_keywords[:3])}).")

    return {
        "valid": len(violations) == 0,
        "mode": spec.mode,
        "word_count": wc,
        "target_max_words": effective_max,
        "violations": violations,
        "filler_hits": filler_hits,
        "lint_issues": lint_issues,
        "fix_hint": " ".join(hints) if hints else "Draft passes all prose and length checks.",
    }


@dataclass(frozen=True)
class CallPrepBattlecard:
    domain: str
    company_name: str
    founder_name: str
    sent_at: str
    pitched_subject: str
    memory_recall: tuple[str, ...]
    delta_signals: tuple[str, ...]
    grill_me_defense: tuple[str, ...]
    trial_close_script: str
    markdown: str


def build_call_prep_battlecard(
    domain_or_url: str,
    *,
    db: Optional[Database] = None,
    settings: Optional[Settings] = None,
    profile: Optional[Profile] = None,
    reply_text: str = "",
    http_client: Optional[httpx.Client] = None,
    output_path: Optional[Path] = None,
) -> CallPrepBattlecard:
    """Build a 15-minute Founder Call Prep Battlecard recalling pitched research + live delta commits/news."""
    cfg = settings or get_settings()
    database = db or Database(cfg.db_path)
    norm_url = normalize_url(domain_or_url)
    dom = domain_of(norm_url)

    prof = profile
    if prof is None and profile_path().is_file():
        try:
            prof = load_profile(profile_path())
        except ProfileError:
            prof = None

    # Look up saved company & research dossier from outreach.db if tracked
    saved_row: Optional[dict[str, Any]] = None
    with database._conn() as conn:
        row = conn.execute("SELECT * FROM companies WHERE domain = ?", (dom,)).fetchone()
        if row is not None:
            saved_row = dict(row)

    company_name = str((saved_row or {}).get("company_name") or dom.split(".")[0].title())
    founder_name = str((saved_row or {}).get("founder_name") or f"{company_name} Founder")
    sent_at = str((saved_row or {}).get("sent_at") or (saved_row or {}).get("updated_at") or "not recorded")
    pitched_subject = str((saved_row or {}).get("draft_subject") or "")

    research_dict: dict[str, Any] = {}
    raw_rj = (saved_row or {}).get("research_json")
    if raw_rj:
        try:
            research_dict = json.loads(raw_rj)
        except ValueError:
            research_dict = {}
    if not pitched_subject:
        pitched_subject = str(research_dict.get("email_subject") or f"{company_name} engineering note")

    # 1. Memory Recall ("What You Pitched Them")
    recall: list[str] = []
    human_note = str((saved_row or {}).get("human_note") or "").strip()
    if human_note:
        recall.append(f"Your personal observation hook: \"{human_note}\"")
    for flaw in (research_dict.get("flaws_and_gaps") or [])[:2]:
        recall.append(f"Bottleneck cited: {flaw}")
    for plan_item in (research_dict.get("contribution_plan") or [])[:2]:
        recall.append(f"30-day deliverable promised: {plan_item}")
    if not recall:
        recall.append(f"Review `{dom}` live engineering surface and bring 1 concrete Week-1 deliverable.")

    # 2. Live Delta Signals (recent commits, open issues, HN/news)
    collector = LiveIntelCollector(cfg, client=http_client)
    intel = collector.collect(norm_url, dom, company_name)
    deltas: list[str] = []

    if intel.github_owner and intel.github_repos:
        first_repo_slug = intel.github_repos[0].split(" ", 1)[0]
        if "/" in first_repo_slug:
            owns_http = http_client is None
            http = http_client or httpx.Client(timeout=6.0, follow_redirects=False, headers={"User-Agent": cfg.user_agent})
            try:
                since_param = f"&since={sent_at}" if sent_at and sent_at[:4].isdigit() else ""
                cr = safe_get(
                    http,
                    f"https://api.github.com/repos/{first_repo_slug}/commits?per_page=3{since_param}",
                    headers={"Accept": "application/vnd.github+json"},
                )
                if cr.status_code == 200 and isinstance(cr.json(), list):
                    for cm in cr.json()[:3]:
                        if isinstance(cm, dict):
                            msg = str(((cm.get("commit") or {}).get("message") or "")).splitlines()[0][:100]
                            sha = str(cm.get("sha") or "")[:7]
                            if msg:
                                deltas.append(f"Recent commit `{first_repo_slug}@{sha}`: {msg}")
            except Exception:
                pass
            finally:
                if owns_http:
                    http.close()

    for iss in intel.github_open_issues[:2]:
        deltas.append(f"Live open GitHub issue: {iss}")
    for news in intel.news_items[:2]:
        deltas.append(f"Recent press / announcement: {news}")
    for hn in intel.hn_mentions[:1]:
        deltas.append(f"HN signal: {hn}")
    if not deltas:
        since_label = sent_at[:10] if sent_at and sent_at[:4].isdigit() else sent_at
        deltas.append(f"No public GitHub commits or news bursts detected since `{since_label}`; ask what shipped recently.")

    # 3. "Grill-Me" Technical Defense Matrix (grounded in candidate's own ShippedSystems)
    defense: list[str] = []
    if prof and prof.shipped_systems:
        for sys_item in prof.shipped_systems[:3]:
            defense.append(
                f"**{sys_item.name}** ({sys_item.url or 'local'}): Be ready to explain your key architectural trade-off, "
                f"failure-mode handling, and benchmark methodology ({sys_item.summary})"
            )
    else:
        defense.append(
            "Prepare 2 concrete architecture trade-offs from your top GitHub repository (what broke first under load and how you tested the fix)."
        )

    # 4. Trial Task Close Script
    wedge_focus = (
        (research_dict.get("flaws_and_gaps") or [None])[0]
        or (intel.github_open_issues[0] if intel.github_open_issues else f"a scoped reliability or SDK improvement on {company_name}")
    )
    trial_close = (
        f"\"Before we wrap, instead of a generic take-home, I'd be glad to ship a scoped 48-hour PR or prototype "
        f"around ({wedge_focus[:110]}) so you can review my code directly. Would that be useful?\""
    )

    reply_block = f"\n- **Founder Reply Context:** \"{reply_text.strip()}\"" if reply_text.strip() else ""
    questions_list = list(research_dict.get("call_questions") or [
        f"Which bottleneck on {company_name}'s roadmap is slowing deploys or customers down most this month?",
        "How does your team test and roll out changes across your core pipeline today?",
        "What would make an incoming engineer a clear help by Week 2?",
    ])

    md_lines = [
        f"# 15-Minute Founder Call Prep: {company_name} (`{dom}`)",
        "",
        f"- **Founder / Contact:** {founder_name}",
        f"- **Original Outreach:** `{pitched_subject}` (sent/staged: `{sent_at}`){reply_block}",
        "",
        "## 1. What You Pitched",
        *[f"- {item}" for item in recall],
        "",
        "## 2. What Changed Since You Wrote",
        *[f"- {item}" for item in deltas],
        "",
        "## 3. Know Your Own Code Cold",
        *[f"- {item}" for item in defense],
        "",
        "## 4. Questions Worth Asking",
        *[f"{i}. {q}" for i, q in enumerate(questions_list[:4], 1)],
        "",
        "## 5. Closing on a 48-Hour Trial PR",
        trial_close,
        "",
    ]
    md = "\n".join(md_lines)

    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")

    return CallPrepBattlecard(
        domain=dom,
        company_name=company_name,
        founder_name=founder_name,
        sent_at=sent_at,
        pitched_subject=pitched_subject,
        memory_recall=tuple(recall),
        delta_signals=tuple(deltas),
        grill_me_defense=tuple(defense),
        trial_close_script=trial_close,
        markdown=md,
    )
