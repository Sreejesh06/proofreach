"""Plain-text outreach email, follow-up, and LinkedIn note synthesis for WarmKnock."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from warmknock.intelligence.extractor import CompanyProfile
from warmknock.profile import Profile
from warmknock.research import normalize_typography, to_lowercase_preserving_urls
from warmknock.utils import display_name, strip_markdown

if TYPE_CHECKING:  # pragma: no cover
    from warmknock.research import CompanyResearch

DEFAULT_ASK = "Would you be open to a remote intern at {company}? I'd be glad to start with a short trial task."
DEFAULT_CALL_CTA = (
    "would you be down for a quick 15-min call this week to walk through how i'd ship this with the {company} team?"
)
NOTE_ASK = "Would love to connect."

_LEAD_SENTENCE_RE = re.compile(r"(.+?[.!?])(?=\s+[A-Z(\"']|\s*$)", re.S)
_CLAUSE_SPLITTERS = (", and ", ", so ", "; ", " and I ", ", which ", " - ")


@dataclass(frozen=True)
class EmailDraft:
    """Plain-text outreach email subject and body."""

    subject: str
    body: str


@dataclass(frozen=True)
class LinkedInText:
    """Short connection note and post-accept message for LinkedIn outreach."""

    note: str
    message: str


def _strip_markdown_artifacts(raw_text: str) -> str:
    """Convert markdown links, C#/issue hashes, URL fragments, and `*`/`#`/`` ` `` tokens to plain text."""
    if not raw_text:
        return raw_text
    keep_newline = raw_text.endswith("\n")
    cleaned = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1 (\2)", raw_text)
    cleaned = re.sub(r"\b([CFcf])#", lambda match: f"{match.group(1)}-Sharp", cleaned)
    cleaned = re.sub(r"(https?://[^\s#]+)#[^\s,;)>\]]*", r"\1", cleaned)
    cleaned = re.sub(r"#(\d+)\b", r"issue \1", cleaned)
    cleaned = re.sub(r"[*#`]+", "", cleaned)
    if keep_newline and not cleaned.endswith("\n"):
        cleaned += "\n"
    return cleaned


def _verify_no_markdown(text: str) -> None:
    forbidden = [ch for ch in "*#`" if ch in text]
    if forbidden:
        raise ValueError(f"Outreach copy still contains markdown symbols: {forbidden}")


def _format_voice_case(text: str, use_lowercase: bool) -> str:
    if not use_lowercase:
        return text
    keep_newline = text.endswith("\n")
    lowered = to_lowercase_preserving_urls(normalize_typography(text))
    if keep_newline and not lowered.endswith("\n"):
        lowered += "\n"
    return lowered


def _first_sentence(paragraph: str) -> str:
    """Extract the opening sentence while ignoring dots inside package/domain names."""
    trimmed = (paragraph or "").strip()
    match = _LEAD_SENTENCE_RE.match(trimmed)
    return match.group(1).strip() if match else trimmed


def _format_profile_links(profile: Profile, max_primary: int) -> list[str]:
    candidates = [
        ("Portfolio", profile.portfolio),
        ("GitHub", profile.github),
        ("LinkedIn", profile.linkedin),
    ]
    lines = [f"{label}: {url}" for label, url in candidates if url][:max_primary]
    if profile.resume:
        lines.append(f"Resume: {profile.resume}")
    return lines


def _format_role_mention(role_title: Optional[str]) -> str:
    if not role_title:
        return ""
    compact = re.sub(r"\s+", " ", strip_markdown(role_title)).strip()
    if len(compact) > 90:
        compact = compact[:90].rsplit(" ", 1)[0]
    return f"I saw your {compact} opening." if compact else ""


def company_text(company: CompanyProfile) -> str:
    """Combine company name, summary, and hook for project-matching relevance scoring."""
    return f"{company.company_name}. {company.one_line_summary} {company.personalized_hook}"


def _build_short_sections(
    company: CompanyProfile,
    profile: Profile,
    clean_company: str,
    salutation: str,
    role_sentence: str,
) -> list[str]:
    top_project = _first_sentence(profile.projects_for(company.core_domain, company_text(company))[0])
    ask_copy = (profile.ask or DEFAULT_ASK).replace("{company}", clean_company)
    closing_ask = f"{role_sentence} {ask_copy}" if role_sentence else ask_copy
    return [
        salutation,
        company.personalized_hook,
        f"I'm {profile.first_name}, {profile.intro.rstrip('.')}. {top_project}",
        closing_ask,
        "\n".join(_format_profile_links(profile, 2)),
        f"Best,\n{profile.name}",
    ]


def _build_long_sections(
    company: CompanyProfile,
    profile: Profile,
    clean_company: str,
    salutation: str,
    role_sentence: str,
) -> list[str]:
    signoff = "\n".join(part for part in (profile.name, profile.phone) if part)
    intro_pitch = f"I'm {profile.first_name}, {profile.intro}, and I'd love to join {clean_company} as {profile.role_pitch}"
    return [
        salutation,
        company.personalized_hook,
        f"{role_sentence} {intro_pitch}" if role_sentence else intro_pitch,
        "\n\n".join(profile.projects_for(company.core_domain, company_text(company))),
        f"{profile.experience} My core stack is {profile.stack}.",
        profile.closing,
        "\n".join(_format_profile_links(profile, 3)),
        f"Best,\n{signoff}",
    ]


def _build_bespoke_offline_draft(
    company: CompanyProfile,
    profile: Profile,
    clean_company: str,
    founder_first: str,
    role_title: str,
) -> EmailDraft:
    use_lower = profile.effective_lowercase
    if use_lower:
        salutation = f"hey {founder_first}," if founder_first else f"hey {clean_company} team,"
    else:
        salutation = f"Hi {founder_first}," if founder_first else f"Hi {clean_company} team,"
    top_project = _first_sentence(profile.projects_for(company.core_domain, company_text(company))[0])
    cta_line = (profile.call_cta or DEFAULT_CALL_CTA).replace("{company}", clean_company)
    role_prefix = f"saw the {strip_markdown(role_title)} role too. " if role_title else ""
    paragraphs = [
        salutation,
        strip_markdown(company.personalized_hook),
        f"i'm {profile.first_name}, {profile.intro.rstrip('.')}. {top_project}",
        f"{role_prefix}{cta_line}",
        "\n".join(_format_profile_links(profile, 2)),
        profile.first_name,
    ]
    raw_subject = _strip_markdown_artifacts(profile.subject.replace("{company}", clean_company))
    raw_body = _strip_markdown_artifacts("\n\n".join(p for p in paragraphs if p) + "\n")
    return EmailDraft(
        subject=_format_voice_case(raw_subject, use_lower),
        body=_format_voice_case(raw_body, use_lower),
    )


def _trim_clause_to_budget(sentence: str, char_budget: int) -> str:
    core = (sentence or "").strip().rstrip(".?!")
    if not core:
        return ""
    if len(core) + 1 <= char_budget:
        return core + "."
    for delimiter in _CLAUSE_SPLITTERS:
        prefix = core.split(delimiter, 1)[0].rstrip(",")
        if 30 <= len(prefix) and len(prefix) + 1 <= char_budget:
            return prefix + "."
    return ""


def generate_linkedin(
    company: CompanyProfile,
    profile: Profile,
    limit: int = 200,
    role: Optional[str] = None,
    research: Optional["CompanyResearch"] = None,
) -> Optional[LinkedInText]:
    """Generate a character-bounded LinkedIn connection note and follow-up message when a founder is known."""
    founder_first = strip_markdown(company.founder_first_name or "").split(" ")[0]
    if not founder_first:
        return None

    use_lower = profile.effective_lowercase
    clean_company = display_name(company.company_name)
    short_intro = re.sub(r"\s*\([^)]*\)", "", profile.intro).strip().rstrip(".")
    salutation = f"hey {founder_first}," if use_lower else f"Hi {founder_first},"
    self_line = f"I'm {profile.first_name}, {short_intro}."
    closing_note = "would love to connect and chat for 10 mins." if use_lower else NOTE_ASK

    if len(f"{salutation} {self_line} {closing_note}") > limit:
        self_line = f"I'm {profile.first_name}."

    remaining = limit - len(f"{salutation} {self_line}  {closing_note}")
    raw_hook = (
        research.flaws_and_gaps[0]
        if (research is not None and research.flaws_and_gaps)
        else company.personalized_hook
    )
    fitted_hook = _trim_clause_to_budget(strip_markdown(raw_hook), remaining) or _trim_clause_to_budget(
        f"I came across {clean_company}",
        remaining,
    )
    assembled_note = " ".join(part for part in (salutation, self_line, fitted_hook, closing_note) if part)
    if len(assembled_note) > limit:
        assembled_note = f"{salutation} {closing_note}"[:limit]

    if research is not None:
        body_lines = research.email_body.strip().splitlines()
        opener = (
            f"hey {founder_first.lower()}, thanks for connecting."
            if use_lower
            else f"Hi {founder_first}, thanks for connecting!"
        )
        if body_lines and body_lines[0].lower().startswith(("hey ", "hi ")):
            body_lines[0] = opener
        else:
            body_lines.insert(0, opener + "\n")
        direct_msg = "\n".join(body_lines).rstrip() + "\n"
    else:
        blocks = _build_short_sections(
            company,
            profile,
            clean_company,
            f"Hi {founder_first},",
            _format_role_mention(role),
        )
        blocks[0] = f"Hi {founder_first}, thanks for connecting!"
        blocks[-1] = profile.first_name
        direct_msg = "\n\n".join(b for b in blocks if b) + "\n"

    clean_note = _format_voice_case(_strip_markdown_artifacts(assembled_note), use_lower)[:limit]
    clean_msg = _format_voice_case(_strip_markdown_artifacts(direct_msg), use_lower)
    _verify_no_markdown(clean_note)
    _verify_no_markdown(clean_msg)
    return LinkedInText(note=clean_note, message=clean_msg)


def generate_followup(
    company_name: str,
    founder_name: Optional[str],
    profile: Profile,
    sent_at: datetime,
    subject: str = "",
) -> EmailDraft:
    """Draft a polite single-touch follow-up referencing the date of the initial email."""
    clean_company = display_name(company_name)
    cleaned_founder = strip_markdown(founder_name) if founder_name else ""
    founder_first = cleaned_founder.split()[0] if cleaned_founder else ""
    base_subject = _strip_markdown_artifacts(subject or profile.subject.replace("{company}", clean_company))

    if profile.effective_lowercase:
        cta_copy = (profile.call_cta or DEFAULT_CALL_CTA).replace("{company}", clean_company)
        blocks = [
            f"hey {founder_first}," if founder_first else f"hey {clean_company} team,",
            f"bumping my note from {sent_at.day} {sent_at:%B} in case it got buried. {cta_copy}",
            "\n".join(_format_profile_links(profile, 1 if not profile.resume else 0)),
            profile.first_name,
        ]
        body_out = _format_voice_case(_strip_markdown_artifacts("\n\n".join(b for b in blocks if b) + "\n"), True)
        threaded = base_subject if re.match(r"\s*re\s*:", base_subject, re.I) else f"re: {base_subject}"
        subj_out = _format_voice_case(threaded, True)
        _verify_no_markdown(body_out)
        _verify_no_markdown(subj_out)
        return EmailDraft(subject=subj_out, body=body_out)

    ask_copy = (profile.ask or DEFAULT_ASK).replace("{company}", clean_company)
    blocks = [
        f"Hi {founder_first}," if founder_first else f"Hi {clean_company} team,",
        f"Following up on my email from {sent_at.day} {sent_at:%B}, in case it got buried. {ask_copy}",
        "\n".join(_format_profile_links(profile, 0)),
        f"Thanks,\n{profile.name}",
    ]
    body_out = _strip_markdown_artifacts("\n\n".join(b for b in blocks if b) + "\n")
    threaded = base_subject if re.match(r"\s*re\s*:", base_subject, re.I) else f"Re: {base_subject}"
    _verify_no_markdown(body_out)
    _verify_no_markdown(threaded)
    return EmailDraft(subject=threaded, body=body_out)


def generate_email(
    company: CompanyProfile,
    profile: Profile,
    role: Optional[str] = None,
    research: Optional["CompanyResearch"] = None,
) -> EmailDraft:
    """Build a plain-text cold outreach email from `research` or deterministic profile templates."""
    use_lower = profile.effective_lowercase
    if research is not None:
        subj = _format_voice_case(_strip_markdown_artifacts(normalize_typography(research.email_subject)), use_lower)
        body = _format_voice_case(_strip_markdown_artifacts(normalize_typography(research.email_body)), use_lower)
        if not body.endswith("\n"):
            body += "\n"
        _verify_no_markdown(body)
        _verify_no_markdown(subj)
        return EmailDraft(subject=subj, body=body)

    clean_company = display_name(company.company_name)
    founder_first = strip_markdown(company.founder_first_name) if company.founder_first_name else ""

    if profile.email_style == "bespoke" and use_lower:
        draft = _build_bespoke_offline_draft(company, profile, clean_company, founder_first, role or "")
        _verify_no_markdown(draft.body)
        _verify_no_markdown(draft.subject)
        return draft

    salutation = f"Hi {founder_first}," if founder_first else f"Hi {clean_company} team,"
    builder = _build_long_sections if profile.email_style == "long" else _build_short_sections
    blocks = builder(company, profile, clean_company, salutation, _format_role_mention(role))
    body_text = _format_voice_case(_strip_markdown_artifacts("\n\n".join(b for b in blocks if b) + "\n"), use_lower)
    subj_text = _format_voice_case(
        _strip_markdown_artifacts(profile.subject.replace("{company}", clean_company)),
        use_lower,
    )
    _verify_no_markdown(body_text)
    _verify_no_markdown(subj_text)
    return EmailDraft(subject=subj_text, body=body_text)
