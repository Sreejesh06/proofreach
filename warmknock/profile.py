"""Candidate profile (v1 + v2), loaded from profile.json (git-ignored) so zero personal data lives in code."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Literal

from warmknock.config import app_home, display_path


def profile_path() -> Path:
    """<data folder>/profile.json, resolved when called so $WARMKNOCK_HOME and the current folder count."""
    return app_home() / "profile.json"


VoiceMode = Literal["natural", "lowercase"]

_REQUIRED_BASE = ("name", "intro", "role_pitch", "experience", "stack")
_OPTIONAL_STR_FIELDS = (
    "portfolio",
    "github",
    "linkedin",
    "resume",
    "phone",
    "email",
    "subject",
    "closing",
    "ask",
    "call_cta",
)
_URL_IN_TEXT_RE = re.compile(r"https?://[^\s,;)>\]]+")
_BUILT_NAME_RE = re.compile(
    r"(?:\bI\s+(?:built|created|shipped|authored|co-created)\s+([A-Za-z0-9][A-Za-z0-9_.-]{1,38})"
    r"|\b([A-Za-z0-9][A-Za-z0-9_.-]{1,38})\s*\(https?://)",
    re.I,
)
ACADEMIC_EMAIL_RE = re.compile(r"@[^@\s]+\.(?:edu|ac\.[a-z]{2}|edu\.[a-z]{2})$", re.I)


class ProfileError(Exception):
    """profile.json is missing or malformed."""


def is_academic_email(email: str) -> bool:
    """True when `email` belongs to a university domain (.edu, .ac.in, .edu.in, .ac.uk, etc.)."""
    return bool(email and ACADEMIC_EMAIL_RE.search(email.strip()))


@dataclass(frozen=True)
class ShippedSystem:
    name: str
    url: str = ""
    domains: tuple[str, ...] = ("Other",)
    summary: str = ""


def _derive_shipped_systems(projects: dict[str, list[str]]) -> tuple[ShippedSystem, ...]:
    """Auto-migrate v1 `projects` paragraphs into structured `ShippedSystem` records."""
    by_name: dict[str, ShippedSystem] = {}
    order: list[str] = []
    for domain_key, paragraphs in projects.items():
        for raw_p in paragraphs:
            p = str(raw_p).strip()
            if not p:
                continue
            m = _BUILT_NAME_RE.search(p)
            name = (m.group(1) or m.group(2)).rstrip(".,:;") if m else f"{domain_key} Project"
            url_m = _URL_IN_TEXT_RE.search(p)
            url = url_m.group(0).rstrip(".,:;") if url_m else ""
            key = name.lower()
            if key in by_name:
                existing = by_name[key]
                merged_domains = tuple(dict.fromkeys((*existing.domains, domain_key)))
                by_name[key] = ShippedSystem(
                    name=existing.name,
                    url=existing.url or url,
                    domains=merged_domains,
                    summary=existing.summary or p,
                )
            else:
                order.append(key)
                by_name[key] = ShippedSystem(
                    name=name,
                    url=url,
                    domains=(domain_key,),
                    summary=p,
                )
    return tuple(by_name[k] for k in order)


def _derive_projects_dict(systems: tuple[ShippedSystem, ...]) -> dict[str, list[str]]:
    """Auto-populate v1 `projects` dict from v2 `shipped_systems` when `projects` is omitted."""
    grouped: dict[str, list[str]] = {}
    all_lines: list[str] = []
    for sys_item in systems:
        url_part = f" ({sys_item.url})" if sys_item.url else ""
        summary_part = sys_item.summary.strip()
        if summary_part.lower().startswith("i built "):
            line = summary_part
        elif summary_part:
            line = f"I built {sys_item.name}{url_part}, {summary_part[0].lower() + summary_part[1:] if len(summary_part) > 1 else summary_part}"
        else:
            line = f"I built {sys_item.name}{url_part}."
        if not line.endswith((".", "!", "?")):
            line += "."
        all_lines.append(line)
        for dom in sys_item.domains or ("Other",):
            grouped.setdefault(dom, []).append(line)
    if "Other" not in grouped or not grouped["Other"]:
        grouped["Other"] = [all_lines[0]] if all_lines else ["I built production backend and developer tools."]
    return grouped


def _normalize_shipped_systems(raw: Any) -> tuple[ShippedSystem, ...]:
    if not raw:
        return ()
    if not isinstance(raw, (list, tuple)):
        raise ProfileError('"shipped_systems" must be a list of system objects.')
    out: list[ShippedSystem] = []
    for idx, item in enumerate(raw):
        if isinstance(item, ShippedSystem):
            out.append(item)
            continue
        if not isinstance(item, dict):
            raise ProfileError(f'"shipped_systems[{idx}]" must be an object.')
        name = str(item.get("name") or "").strip()
        if not name:
            raise ProfileError(f'"shipped_systems[{idx}].name" must not be empty.')
        url = str(item.get("url") or "").strip()
        raw_domains = item.get("domains") or ["Other"]
        if isinstance(raw_domains, str):
            domains = (raw_domains.strip() or "Other",)
        elif isinstance(raw_domains, (list, tuple)):
            cleaned_doms = tuple(str(d).strip() for d in raw_domains if str(d).strip())
            domains = cleaned_doms or ("Other",)
        else:
            raise ProfileError(f'"shipped_systems[{idx}].domains" must be a list of strings.')
        summary = str(item.get("summary") or "").strip()
        out.append(ShippedSystem(name=name, url=url, domains=domains, summary=summary))
    return tuple(out)


@dataclass(frozen=True)
class Profile:
    name: str
    intro: str  # e.g. "a Computer Science student (graduating 2028) based in Berlin"
    role_pitch: str  # completes "I'd love to join <Company> as ..."
    experience: str  # one or two sentences on your most relevant experience
    stack: str
    projects: dict[str, list[str]]  # core_domain -> paragraphs; "Other" is the required fallback
    portfolio: str = ""
    github: str = ""
    linkedin: str = ""
    resume: str = ""
    phone: str = ""
    email: str = ""
    subject: str = "Internship inquiry - {company}"
    closing: str = "If it would be useful, I'm happy to share more detail or jump on a short call."
    email_style: str = "short"  # "short", "long", or "bespoke"
    ask: str = ""  # the short email's last line; may use {company}. Empty: a default ask
    lowercase: bool = False  # legacy v1 flag: force all prose/subjects/greetings to lowercase
    voice: VoiceMode = "natural"  # v2 voice control: "natural" (default) or "lowercase"
    touch1_max_words: int = 95  # default mobile-skim ceiling for Touch #1 cold emails
    call_cta: str = ""  # custom call-scheduling direction for bespoke outreach
    keywords: dict[str, list[str]] = field(default_factory=dict)
    schema_version: int = 1
    shipped_systems: tuple[ShippedSystem, ...] = ()
    proof_metrics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for fname in _OPTIONAL_STR_FIELDS:
            if getattr(self, fname) is None:
                default_val = (
                    "Internship inquiry - {company}"
                    if fname == "subject"
                    else "If it would be useful, I'm happy to share more detail or jump on a short call."
                    if fname == "closing"
                    else ""
                )
                object.__setattr__(self, fname, default_val)
        normalized_systems = _normalize_shipped_systems(self.shipped_systems)
        if not normalized_systems and self.projects:
            normalized_systems = _derive_shipped_systems(self.projects)
        object.__setattr__(self, "shipped_systems", normalized_systems)
        if isinstance(self.proof_metrics, list):
            object.__setattr__(self, "proof_metrics", tuple(str(m).strip() for m in self.proof_metrics if str(m).strip()))

    @property
    def first_name(self) -> str:
        parts = (self.name or "").strip().split()
        return parts[0] if parts else "Candidate"

    @property
    def effective_lowercase(self) -> bool:
        """True when either legacy `lowercase: true` or v2 `voice: 'lowercase'` is enabled."""
        return bool(self.lowercase or self.voice == "lowercase")

    @property
    def project_links_map(self) -> dict[str, str]:
        """Map `{system.name: system.url}` for inline links in PDFs and Google Docs."""
        return {s.name: s.url for s in self.shipped_systems if s.name and s.url}

    def topic_for(self, text: str) -> str:
        """The first of your `keywords` topics with a word in `text` (whole words, plurals too), or ""."""
        for topic, words in self.keywords.items():
            if topic in self.projects and any(
                re.search(rf"\b{re.escape(w.strip())}s?\b", text, re.I) for w in words if w.strip()
            ):
                return topic
        return ""

    def projects_for(self, core_domain: str, text: str = "") -> list[str]:
        """Paragraphs for a company: a `keywords` topic found in `text` wins over the model's domain."""
        return self.projects.get(self.topic_for(text) or core_domain) or self.projects["Other"]


def load_profile(path: Path | None = None) -> Profile:
    path = path or profile_path()
    shown = display_path(path)
    if not path.exists():
        raise ProfileError(
            f"{shown} not found. Run `warmknock init --github <handle>` "
            "or `warmknock init --resume cv.pdf --github <handle>` to create it."
        )
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProfileError(f"{shown} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileError(f"{shown} must contain a JSON object.")

    # Normalize optional `resume_path` alias into `resume` before checking unknown keys
    if "resume_path" in data:
        resume_alias = data.pop("resume_path")
        if not data.get("resume") and isinstance(resume_alias, str):
            data["resume"] = resume_alias

    known = {f.name for f in fields(Profile)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ProfileError(f"Unknown field(s) in {path.name}: {', '.join(unknown)}")

    systems = _normalize_shipped_systems(data.get("shipped_systems"))
    has_projects_key = "projects" in data
    if not has_projects_key and systems:
        data["projects"] = _derive_projects_dict(systems)

    missing: list[str] = []
    for k in _REQUIRED_BASE:
        val = data.get(k)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(k)
        elif not isinstance(val, str):
            raise ProfileError(f'"{k}" in {path.name} must be a non-empty string.')
        else:
            data[k] = val.strip()
    if not data.get("projects"):
        missing.append("projects")
    if missing:
        raise ProfileError(f"Missing required field(s) in {path.name}: {', '.join(missing)}")

    for k in _OPTIONAL_STR_FIELDS:
        if k in data:
            if data[k] is None:
                data.pop(k)
            elif not isinstance(data[k], str):
                raise ProfileError(f'"{k}" in {path.name} must be a string.')

    if data.get("email_style", "short") not in ("short", "long", "bespoke"):
        raise ProfileError(f'"email_style" in {path.name} must be "short", "long", or "bespoke".')
    if "lowercase" in data and not isinstance(data["lowercase"], bool):
        raise ProfileError(f'"lowercase" in {path.name} must be true or false.')
    voice = data.get("voice", "natural")
    if voice not in ("natural", "lowercase"):
        raise ProfileError(f'"voice" in {path.name} must be "natural" or "lowercase".')
    if "touch1_max_words" in data:
        max_w = data["touch1_max_words"]
        if isinstance(max_w, bool) or not isinstance(max_w, int) or not (45 <= max_w <= 220):
            raise ProfileError(f'"touch1_max_words" in {path.name} must be an integer between 45 and 220.')
    if "schema_version" in data:
        sv = data["schema_version"]
        if isinstance(sv, bool) or not isinstance(sv, int) or sv not in (1, 2):
            raise ProfileError(f'"schema_version" in {path.name} must be 1 or 2.')

    projects = data["projects"]
    if not isinstance(projects, dict) or "Other" not in projects:
        raise ProfileError('"projects" must be an object that includes an "Other" fallback entry.')
    norm_projects: dict[str, list[str]] = {}
    for k, v in projects.items():
        if isinstance(v, str):
            norm_projects[str(k)] = [v]
        elif isinstance(v, (list, tuple)) and all(isinstance(p, str) for p in v):
            norm_projects[str(k)] = [p for p in v if p.strip()]
        else:
            raise ProfileError(f'"projects.{k}" in {path.name} must be a string or list of strings.')
    data["projects"] = norm_projects
    empty = [k for k, v in data["projects"].items() if not any(p.strip() for p in v)]
    if empty:
        raise ProfileError(f'"projects" entries need at least one paragraph; empty: {", ".join(empty)}.')

    keywords = data.get("keywords") or {}
    if not isinstance(keywords, dict) or set(keywords) - set(data["projects"]):
        raise ProfileError('Every topic under "keywords" needs an entry of the same name under "projects".')
    norm_kw: dict[str, list[str]] = {}
    for k, v in keywords.items():
        if isinstance(v, str):
            norm_kw[str(k)] = [v]
        elif isinstance(v, (list, tuple)) and all(isinstance(w, str) for w in v):
            norm_kw[str(k)] = list(v)
        else:
            raise ProfileError(f'"keywords.{k}" in {path.name} must be a string or list of strings.')
    data["keywords"] = norm_kw

    raw_metrics = data.get("proof_metrics", ())
    if not isinstance(raw_metrics, (list, tuple)):
        raise ProfileError(f'"proof_metrics" in {path.name} must be a list of strings.')
    data["proof_metrics"] = tuple(str(m).strip() for m in raw_metrics if str(m).strip())
    data["shipped_systems"] = systems or _derive_shipped_systems(data["projects"])
    return Profile(**data)
