"""Draft a plain-text cold email matching shipped projects to a startup's engineering work, plus one follow-up.

Three styles, chosen by `email_style` in profile.json:
  short             greeting, opener, who you are, one project, one ask, two links: ~80-120 words
  long              every section: role pitch, matching projects, experience, stack, closing, all links
  bespoke (default) grounded in live repo/docs signals and `no-ai-slop` direct prose, ending with a clear call ask
When `voice == "lowercase"` or `lowercase: true` is set in profile.json, all prose, subjects, follow-ups and LinkedIn
notes are lowercased (while keeping case-sensitive URL paths intact) with markdown and dash clutter stripped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from src.intelligence.extractor import CompanyProfile
from src.profile import Profile
from src.research import normalize_typography, to_lowercase_preserving_urls
from src.utils import display_name, strip_markdown

if TYPE_CHECKING:  # pragma: no cover
    from src.research import CompanyResearch

DEFAULT_ASK = "Would you be open to a remote intern at {company}? I'd be glad to start with a short trial task."
DEFAULT_CALL_CTA = (
    "would you be down for a quick 15-min call this week to walk through how i'd ship this with the {company} team?"
)
_SENTENCE = re.compile(r"(.+?[.!?])(?=\s+[A-Z(\"']|\s*$)", re.S)


@dataclass(frozen=True)
class EmailDraft:
    subject: str
    body: str


def _sanitize_plain_text(text: str) -> str:
    """Strip markdown characters (*, #, `) and URL #fragments while preserving paragraph breaks."""
    if not text:
        return text
    has_trailing_nl = text.endswith("\n")
    s = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1 (\2)", text)
    s = re.sub(r"\b([CFcf])#", lambda m: f"{m.group(1)}-Sharp", s)
    s = re.sub(r"(https?://[^\s#]+)#[^\s,;)>\]]*", r"\1", s)
    s = re.sub(r"#(\d+)\b", r"issue \1", s)
    s = re.sub(r"[*#`]+", "", s)
    if has_trailing_nl and not s.endswith("\n"):
        s += "\n"
    return s


def _assert_plain_text(text: str) -> None:
    bad = [c for c in "*#`" if c in text]
    if bad:
        raise ValueError(f"Email contains markdown characters: {bad}")


def _apply_case(text: str, lowercase: bool) -> str:
    if not lowercase:
        return text
    has_trailing_nl = text.endswith("\n")
    out = to_lowercase_preserving_urls(normalize_typography(text))
    return out + ("\n" if has_trailing_nl and not out.endswith("\n") else "")


def _first_sentence(paragraph: str) -> str:
    """'I built X, a Y. It does Z.' -> 'I built X, a Y.' (dots inside names like OSV.dev don't count)."""
    match = _SENTENCE.match(paragraph.strip())
    return match.group(1).strip() if match else paragraph.strip()


def _links(profile: Profile, limit: int) -> list[str]:
    labelled = [("Portfolio", profile.portfolio), ("GitHub", profile.github), ("LinkedIn", profile.linkedin)]
    links = [f"{label}: {value}" for label, value in labelled if value][:limit]
    if profile.resume:
        links.append(f"Resume: {profile.resume}")
    return links


def _role_line(role: Optional[str]) -> str:
    if not role:
        return ""
    title = re.sub(r"\s+", " ", strip_markdown(role)).strip()
    if len(title) > 90:
        title = title[:90].rsplit(" ", 1)[0]
    return f"I saw your {title} opening." if title else ""


def company_text(company: CompanyProfile) -> str:
    return f"{company.company_name}. {company.one_line_summary} {company.personalized_hook}"


def _short(company: CompanyProfile, profile: Profile, name: str, greeting: str, role: str) -> list[str]:
    proof = _first_sentence(profile.projects_for(company.core_domain, company_text(company))[0])
    ask = (profile.ask or DEFAULT_ASK).replace("{company}", name)
    return [
        greeting,
        company.personalized_hook,
        f"I'm {profile.first_name}, {profile.intro.rstrip('.')}. {proof}",
        f"{role} {ask}" if role else ask,
        "\n".join(_links(profile, 2)),
        f"Best,\n{profile.name}",
    ]


def _long(company: CompanyProfile, profile: Profile, name: str, greeting: str, role: str) -> list[str]:
    signature = "\n".join(filter(None, [profile.name, profile.phone]))
    pitch = f"I'm {profile.first_name}, {profile.intro}, and I'd love to join {name} as {profile.role_pitch}"
    return [
        greeting,
        company.personalized_hook,
        f"{role} {pitch}" if role else pitch,
        "\n\n".join(profile.projects_for(company.core_domain, company_text(company))),
        f"{profile.experience} My core stack is {profile.stack}.",
        profile.closing,
        "\n".join(_links(profile, 3)),
        f"Best,\n{signature}",
    ]


def _bespoke_fallback(company: CompanyProfile, profile: Profile, name: str, first: str, role: str) -> EmailDraft:
    """Fallback if `bespoke` is called in offline mode with lowercase voice and without `CompanyResearch`."""
    use_lower = profile.effective_lowercase
    greeting = (f"hey {first}," if first else f"hey {name} team,") if use_lower else (f"Hi {first}," if first else f"Hi {name} team,")
    proof = _first_sentence(profile.projects_for(company.core_domain, company_text(company))[0])
    cta = (profile.call_cta or DEFAULT_CALL_CTA).replace("{company}", name)
    role_part = f"saw the {strip_markdown(role)} role too. " if role else ""
    sections = [
        greeting,
        strip_markdown(company.personalized_hook),
        f"i'm {profile.first_name}, {profile.intro.rstrip('.')}. {proof}",
        f"{role_part}{cta}",
        "\n".join(_links(profile, 2)),
        profile.first_name,
    ]
    subj = _sanitize_plain_text(profile.subject.replace("{company}", name))
    body = _sanitize_plain_text("\n\n".join(s for s in sections if s) + "\n")
    return EmailDraft(
        subject=_apply_case(subj, use_lower),
        body=_apply_case(body, use_lower),
    )


@dataclass(frozen=True)
class LinkedInText:
    note: str
    message: str


NOTE_ASK = "Would love to connect."
_CLAUSE_BREAKS = (", and ", ", so ", "; ", " and I ", ", which ", " - ")


def _fit_sentence(sentence: str, budget: int) -> str:
    s = sentence.strip().rstrip(".?!")
    if len(s) + 1 <= budget:
        return s + "."
    for sep in _CLAUSE_BREAKS:
        head = s.split(sep, 1)[0].rstrip(",")
        if 30 <= len(head) and len(head) + 1 <= budget:
            return head + "."
    return ""


def generate_linkedin(
    company: CompanyProfile,
    profile: Profile,
    limit: int = 200,
    role: Optional[str] = None,
    research: Optional["CompanyResearch"] = None,
) -> Optional[LinkedInText]:
    first = strip_markdown(company.founder_first_name or "").split(" ")[0]
    if not first:
        return None
    use_lower = profile.effective_lowercase
    name = display_name(company.company_name)
    intro = re.sub(r"\s*\([^)]*\)", "", profile.intro).strip().rstrip(".")
    greeting = f"hey {first}," if use_lower else f"Hi {first},"
    me = f"I'm {profile.first_name}, {intro}."
    note_ask = "would love to connect and chat for 10 mins." if use_lower else NOTE_ASK
    if len(f"{greeting} {me} {note_ask}") > limit:
        me = f"I'm {profile.first_name}."
    budget = limit - len(f"{greeting} {me}  {note_ask}")
    hook_src = research.flaws_and_gaps[0] if (research and research.flaws_and_gaps) else company.personalized_hook
    hook = _fit_sentence(strip_markdown(hook_src), budget) or _fit_sentence(f"I came across {name}", budget)
    note = " ".join(p for p in (greeting, me, hook, note_ask) if p)
    if len(note) > limit:
        note = f"{greeting} {note_ask}"[:limit]

    if research is not None:
        lines = research.email_body.strip().splitlines()
        thanks_line = f"hey {first.lower()}, thanks for connecting." if use_lower else f"Hi {first}, thanks for connecting!"
        if lines and lines[0].lower().startswith(("hey ", "hi ")):
            lines[0] = thanks_line
        else:
            lines.insert(0, thanks_line + "\n")
        message = "\n".join(lines).rstrip() + "\n"
    else:
        sections = _short(company, profile, name, f"Hi {first},", _role_line(role))
        sections[0] = f"Hi {first}, thanks for connecting!"
        sections[-1] = profile.first_name
        message = "\n\n".join(s for s in sections if s) + "\n"

    note = _apply_case(_sanitize_plain_text(note), use_lower)[:limit]
    message = _apply_case(_sanitize_plain_text(message), use_lower)
    _assert_plain_text(note)
    _assert_plain_text(message)
    return LinkedInText(note=note, message=message)


def generate_followup(
    company_name: str,
    founder_name: Optional[str],
    profile: Profile,
    sent_at: datetime,
    subject: str = "",
) -> EmailDraft:
    name = display_name(company_name)
    first = strip_markdown(founder_name).split()[0] if founder_name and strip_markdown(founder_name) else ""
    if profile.effective_lowercase:
        cta = (profile.call_cta or DEFAULT_CALL_CTA).replace("{company}", name)
        sections = [
            f"hey {first}," if first else f"hey {name} team,",
            f"bumping my note from {sent_at.day} {sent_at:%B} in case it got buried. {cta}",
            "\n".join(_links(profile, 1 if not profile.resume else 0)),
            profile.first_name,
        ]
        body = _apply_case(_sanitize_plain_text("\n\n".join(s for s in sections if s) + "\n"), True)
        original = _sanitize_plain_text(subject or profile.subject.replace("{company}", name))
        reply_subject = original if re.match(r"\s*re\s*:", original, re.I) else f"re: {original}"
        reply_subject = _apply_case(reply_subject, True)
        _assert_plain_text(body)
        _assert_plain_text(reply_subject)
        return EmailDraft(subject=reply_subject, body=body)

    ask = (profile.ask or DEFAULT_ASK).replace("{company}", name)
    sections = [
        f"Hi {first}," if first else f"Hi {name} team,",
        f"Following up on my email from {sent_at.day} {sent_at:%B}, in case it got buried. {ask}",
        "\n".join(_links(profile, 0)),
        f"Thanks,\n{profile.name}",
    ]
    body = _sanitize_plain_text("\n\n".join(s for s in sections if s) + "\n")
    original = _sanitize_plain_text(subject or profile.subject.replace("{company}", name))
    reply_subject = original if re.match(r"\s*re\s*:", original, re.I) else f"Re: {original}"
    _assert_plain_text(body)
    _assert_plain_text(reply_subject)
    return EmailDraft(subject=reply_subject, body=body)


def generate_email(
    company: CompanyProfile,
    profile: Profile,
    role: Optional[str] = None,
    research: Optional["CompanyResearch"] = None,
) -> EmailDraft:
    """`role`: an open internship read from the company's job board, named in the draft when given."""
    use_lower = profile.effective_lowercase
    if research is not None:
        subject = _apply_case(_sanitize_plain_text(normalize_typography(research.email_subject)), use_lower)
        body = _apply_case(_sanitize_plain_text(normalize_typography(research.email_body)), use_lower)
        if not body.endswith("\n"):
            body += "\n"
        _assert_plain_text(body)
        _assert_plain_text(subject)
        return EmailDraft(subject=subject, body=body)

    name = display_name(company.company_name)
    first = strip_markdown(company.founder_first_name) if company.founder_first_name else ""
    if profile.email_style == "bespoke" and use_lower:
        draft = _bespoke_fallback(company, profile, name, first, role or "")
        _assert_plain_text(draft.body)
        _assert_plain_text(draft.subject)
        return draft

    greeting = f"Hi {first}," if first else f"Hi {name} team,"
    style = _long if profile.email_style == "long" else _short
    sections = style(company, profile, name, greeting, _role_line(role))
    body = _apply_case(_sanitize_plain_text("\n\n".join(s for s in sections if s) + "\n"), use_lower)
    subject = _apply_case(_sanitize_plain_text(profile.subject.replace("{company}", name)), use_lower)
    _assert_plain_text(body)
    _assert_plain_text(subject)
    return EmailDraft(subject=subject, body=body)
