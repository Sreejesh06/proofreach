"""URL normalization, registrable domain extraction, and plain-text helpers."""

from __future__ import annotations

import re
from urllib.parse import urlencode, urlparse

_HOSTED_APP_SUFFIXES: tuple[str, ...] = (
    "vercel.app",
    "netlify.app",
    "github.io",
    "herokuapp.com",
    "pages.dev",
    "web.app",
    "notion.site",
    "carrd.co",
    "framer.website",
    "webflow.io",
    "replit.app",
    "onrender.com",
    "fly.dev",
    "railway.app",
    "streamlit.app",
)

_MULTIPART_CCTLD_LABELS: frozenset[str] = frozenset(
    {"co", "com", "org", "net", "gov", "edu", "ac"}
)

JOB_BOARD_HOSTS: tuple[str, ...] = (
    "lever.co",
    "greenhouse.io",
    "ashbyhq.com",
    "workable.com",
    "bamboohr.com",
    "smartrecruiters.com",
    "recruitee.com",
    "breezy.hr",
    "myworkdayjobs.com",
    "workatastartup.com",
    "jobs.gem.com",
    "rippling.com",
    "teamtailor.com",
    "factorialhr.com",
    "personio.com",
    "personio.de",
    "join.com",
    "wellfound.com",
    "angel.co",
    "ycombinator.com",
    "linkedin.com",
    "lnkd.in",
    "naukri.com",
    "internshala.com",
    "grnh.se",
)

NEWS_HOSTS: tuple[str, ...] = (
    "techcrunch.com",
    "mercurynews.com",
    "forbes.com",
    "businessinsider.com",
    "theverge.com",
    "wired.com",
    "venturebeat.com",
    "bloomberg.com",
    "reuters.com",
    "yourstory.com",
    "inc42.com",
    "economictimes.com",
    "medium.com",
    "substack.com",
)

_EXTERNAL_PLATFORM_HOSTS: tuple[str, ...] = (
    "github.com",
    "twitter.com",
    "x.com",
    "notion.site",
    "notion.so",
    "docs.google.com",
    "drive.google.com",
    "calendly.com",
    "forms.gle",
    "typeform.com",
    "youtube.com",
    "t.me",
    "discord.gg",
)

_SCHEME_PREFIX_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)
_CORP_SUFFIX_RE = re.compile(
    r"[,\s]+(?:inc|llc|ltd|limited|gmbh|oy|ab|corp|corporation|co|"
    r"pvt\.?\s*ltd|private limited|s\.?a\.?s?|b\.?v)\.?$",
    re.IGNORECASE,
)
_MARKDOWN_TOKENS_RE = re.compile(r"[*#`]+")
_WHITESPACE_RE = re.compile(r"\s+")


def _matches_domain_list(host: str, suffixes: tuple[str, ...]) -> bool:
    return any(host == item or host.endswith(f".{item}") for item in suffixes)


def non_company_kind(host: str) -> str | None:
    """Classify hosts that are job boards, press outlets, or shared platforms rather than a company site."""
    clean = host.strip().lower().rstrip(".")
    if not clean:
        return None
    if _matches_domain_list(clean, JOB_BOARD_HOSTS) or clean.startswith(("jobs.", "careers.")):
        return "job_board"
    if _matches_domain_list(clean, NEWS_HOSTS):
        return "news"
    if _matches_domain_list(clean, _EXTERNAL_PLATFORM_HOSTS):
        return "other"
    return None


def is_company_host(host: str) -> bool:
    return bool(host) and non_company_kind(host) is None


def normalize_url(raw: str) -> str:
    """Ensure `raw` is a valid http(s) URL, prepending `https://` when omitted."""
    candidate = raw.strip()
    if not _SCHEME_PREFIX_RE.match(candidate):
        candidate = f"https://{candidate}"
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or "." not in parsed.hostname:
        raise ValueError(f"Not a valid website URL: {raw!r}")
    return candidate


def registered_domain(host: str) -> str:
    """Extract the registrable domain while keeping tenant subdomains on shared hosting platforms."""
    clean = host.strip().lower().rstrip(".")
    if clean.startswith("www."):
        clean = clean[4:]
    if any(clean.endswith(f".{sfx}") or clean == sfx for sfx in _HOSTED_APP_SUFFIXES):
        return clean
    parts = clean.split(".")
    if len(parts) <= 2:
        return clean
    if len(parts[-1]) == 2 and parts[-2] in _MULTIPART_CCTLD_LABELS:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def domain_of(url: str) -> str:
    parsed = urlparse(normalize_url(url))
    return registered_domain(parsed.hostname or "")


def display_name(company: str) -> str:
    """Strip trailing legal entity designators from a company name."""
    cleaned = company.strip()
    while cleaned:
        updated = _CORP_SUFFIX_RE.sub("", cleaned)
        if updated == cleaned or not updated:
            break
        cleaned = updated
    return cleaned


def strip_markdown(text: str) -> str:
    """Remove inline markdown markers and collapse whitespace for plain-text output."""
    without_markers = _MARKDOWN_TOKENS_RE.sub("", text)
    return _WHITESPACE_RE.sub(" ", without_markers).strip()


def linkedin_people_search(name: str, company: str = "") -> str:
    """Build a LinkedIn people-search URL for manual lookup in a browser."""
    org = display_name(company) if company else ""
    query = " ".join(f"{name} {org}".split())
    return "https://www.linkedin.com/search/results/people/?" + urlencode({"keywords": query})
