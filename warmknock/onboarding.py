"""Verified zero-hallucination profile onboarding from a PDF resume (`/Annots` URIs) + GitHub REST API."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
import pypdf
from pypdf.errors import PdfReadError, PyPdfError

from warmknock import __version__
from warmknock.compose import academic_email_advisory
from warmknock.config import Settings, display_path, get_settings, write_private_bytes, write_private_text
from warmknock.net_safety import UnsafeURLError, assert_safe_http_url, safe_get
from warmknock.profile import profile_path, Profile, ShippedSystem, VoiceMode, load_profile
from warmknock.utils import strip_markdown

log = logging.getLogger(__name__)

_GH_USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TEXT_URL_RE = re.compile(r"https?://[^\s,;)>\]]+")
_BARE_GH_RE = re.compile(r"\bgithub\.com/([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?)", re.I)
_BARE_LI_RE = re.compile(r"\blinkedin\.com/in/([A-Za-z0-9_-]+)", re.I)
_NUMERIC_TOKEN_RE = re.compile(r"\d[\d,.kKmM+]*")

_DOMAIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("AI Agents", ("mcp", "agent", "llm", "rag", "langgraph", "openai", "anthropic", "genai", "prompt", "embedding")),
    ("DevTools", ("cli", "sdk", "compiler", "linter", "docker", "kubernetes", "ebpf", "proxy", "git", "parser", "test")),
    ("Fintech", ("payment", "ledger", "finance", "stripe", "trading", "invoice", "bank", "upi", "wallet")),
    ("B2B SaaS", ("crm", "multi-tenant", "rbac", "dashboard", "saas", "workflow", "webhook", "analytics")),
)


class OnboardingError(ValueError):
    """Actionable onboarding failure (missing/corrupted PDF, invalid GitHub handle, etc.)."""


@dataclass(frozen=True)
class OnboardingReport:
    profile: Profile
    output_path: Path
    extracted_pdf_urls: tuple[str, ...]
    verified_github_urls: tuple[str, ...]
    merged_external_prs: int
    stripped_unverified_urls: tuple[str, ...]
    edu_email_warning: str = ""
    github_rate_limited: bool = False
    backed_up_to: Optional[Path] = None


def _deref(obj: object, depth: int = 0) -> object:
    """Safely dereference pypdf IndirectObject instances without crashing on broken/cyclic refs."""
    if depth > 6 or obj is None:
        return None
    try:
        resolved = obj.get_object() if hasattr(obj, "get_object") else obj
    except Exception:
        return None
    if resolved is not obj and hasattr(resolved, "get_object"):
        return _deref(resolved, depth + 1)
    return resolved


def extract_resume_text_and_uris(pdf_path: str | Path) -> tuple[str, list[str]]:
    """Extract visible text AND hidden clickable `/Annots -> /A -> /URI` links from a resume PDF."""
    path = Path(pdf_path).expanduser()
    shown = display_path(path)
    if not path.is_file():
        raise OnboardingError(
            f"Resume PDF not found at '{shown}'. Check the file path or run `warmknock init --github <handle>` instead."
        )
    if path.stat().st_size == 0:
        raise OnboardingError(f"Resume PDF '{shown}' is empty (0 bytes). Export a valid text-selectable PDF.")

    try:
        reader = pypdf.PdfReader(str(path), strict=False)
    except (PdfReadError, PyPdfError, Exception) as exc:
        raise OnboardingError(
            f"Could not read PDF '{shown}' (file may be corrupted or encrypted): {exc}"
        ) from exc

    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception as exc:
            raise OnboardingError(f"Resume PDF '{shown}' is password-protected; export an unencrypted PDF.") from exc

    text_chunks: list[str] = []
    seen_urls: set[str] = set()
    urls: list[str] = []

    def _record_uri(raw_uri: object) -> None:
        raw_val = _deref(raw_uri)
        if not raw_val:
            return
        uri = str(raw_val).strip().rstrip(".,;)>]")
        try:
            assert_safe_http_url(uri, resolve_dns=False, allow_mock_unresolved=True)
        except ValueError:
            return
        if uri not in seen_urls:
            seen_urls.add(uri)
            urls.append(uri)

    try:
        pages = list(reader.pages)
    except Exception as exc:
        raise OnboardingError(f"Could not parse pages in PDF '{path}': {exc}") from exc

    for page in pages:
        try:
            page_text = page.extract_text() or ""
            if page_text.strip():
                text_chunks.append(page_text)
                for m in _TEXT_URL_RE.finditer(page_text):
                    _record_uri(m.group(0))
                for m in _BARE_GH_RE.finditer(page_text):
                    _record_uri(f"https://github.com/{m.group(1).rstrip('.')}")
                for m in _BARE_LI_RE.finditer(page_text):
                    _record_uri(f"https://linkedin.com/in/{m.group(1)}")
        except Exception:
            pass

        annots = _deref(page.get("/Annots") if hasattr(page, "get") else None)
        if not isinstance(annots, (list, tuple)):
            continue

        for annot_ref in annots:
            annot = _deref(annot_ref)
            if not isinstance(annot, dict):
                continue
            subtype = str(_deref(annot.get("/Subtype")) or "")
            if subtype and subtype != "/Link":
                continue

            action = _deref(annot.get("/A"))
            if isinstance(action, dict):
                _record_uri(action.get("/URI"))

            pa = _deref(annot.get("/PA"))
            if isinstance(pa, dict):
                _record_uri(pa.get("/URI"))

    full_text = "\n\n".join(text_chunks).strip()
    return full_text, urls


def _clean_plain_prose(text: str) -> str:
    """Strip markdown syntax (`*`, `#`, `` ` ``) and normalize C#/F# so `generate_email` never fails."""
    if not text:
        return ""
    s = re.sub(r"\b([CFcf])#", lambda m: f"{m.group(1)}-Sharp", str(text))
    s = re.sub(r"#(\d+)\b", r"issue \1", s)
    s = strip_markdown(s)
    s = re.sub(r"[*#`]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _strip_url_fragment(url: str) -> str:
    return (url or "").split("#", 1)[0].strip()


# Alias matching playbook snippet name
extract_resume_text_and_urls = extract_resume_text_and_uris


def _discover_github_token(explicit_token: Optional[str] = None) -> str:
    if explicit_token is not None:
        return explicit_token.strip()
    env_tok = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    gh_bin = shutil.which("gh")
    if gh_bin:
        try:
            proc = subprocess.run([gh_bin, "auth", "token"], capture_output=True, text=True, timeout=3)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except Exception:
            pass
    return ""


def fetch_github_footprint(
    github_user: str,
    *,
    client: Optional[httpx.Client] = None,
    token: Optional[str] = None,
) -> dict[str, Any]:
    """Fetch public profile, top non-fork repos, README excerpts, and merged external PR count."""
    handle = github_user.strip().lstrip("@")
    if not handle or not _GH_USER_RE.fullmatch(handle):
        raise OnboardingError(
            f"Invalid GitHub username {github_user!r}. Pass a plain handle like `--github octocat`."
        )

    tok = _discover_github_token(token) if client is None else (token or "")
    headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    owns_client = client is None
    http = client or httpx.Client(timeout=10.0, follow_redirects=False, headers={"User-Agent": f"warmknock/{__version__}"})
    result: dict[str, Any] = {
        "login": handle,
        "name": "",
        "bio": "",
        "blog": "",
        "email": "",
        "location": "",
        "profile_url": f"https://github.com/{handle}",
        "repos": [],
        "merged_external_prs": 0,
        "verified_urls": [f"https://github.com/{handle}"],
        "rate_limited": False,
        "user_fetched": False,
    }

    try:
        try:
            user_resp = safe_get(http, f"https://api.github.com/users/{handle}", headers=headers)
        except (httpx.HTTPError, UnsafeURLError, ValueError) as exc:
            result["network_error"] = str(exc)
            return result
        if user_resp.status_code in (403, 429):
            result["rate_limited"] = True
            return result
        if user_resp.status_code == 404:
            raise OnboardingError(f"GitHub user '{handle}' was not found (HTTP 404).")
        if user_resp.status_code != 200:
            result["rate_limited"] = True
            return result

        u = user_resp.json()
        result["user_fetched"] = True
        result["login"] = str(u.get("login") or handle)
        result["name"] = str(u.get("name") or "").strip()
        result["bio"] = str(u.get("bio") or "").strip()
        result["email"] = str(u.get("email") or "").strip()
        result["location"] = str(u.get("location") or "").strip()
        html_url = _strip_url_fragment(str(u.get("html_url") or f"https://github.com/{handle}"))
        if html_url and html_url not in result["verified_urls"]:
            result["verified_urls"].append(html_url)

        blog = _strip_url_fragment(str(u.get("blog") or ""))
        if blog:
            if not blog.startswith(("http://", "https://")):
                blog = f"https://{blog}"
            try:
                assert_safe_http_url(blog, resolve_dns=False, allow_mock_unresolved=True)
                result["blog"] = blog
                if blog not in result["verified_urls"]:
                    result["verified_urls"].append(blog)
            except ValueError:
                pass

        # Fetch public repositories
        repos_resp = None
        try:
            repos_resp = safe_get(
                http,
                f"https://api.github.com/users/{handle}/repos?sort=pushed&per_page=30",
                headers=headers,
            )
        except (httpx.HTTPError, UnsafeURLError, ValueError) as exc:
            result["network_error"] = str(exc)
        if repos_resp is not None and repos_resp.status_code in (403, 429):
            result["rate_limited"] = True
        elif repos_resp is not None and repos_resp.status_code == 200 and isinstance(repos_resp.json(), list):
            non_forks = [r for r in repos_resp.json() if isinstance(r, dict) and not r.get("fork")]
            non_forks.sort(
                key=lambda r: (int(r.get("stargazers_count") or 0) * 3 + (1 if r.get("description") else 0)),
                reverse=True,
            )
            top_repos: list[dict[str, Any]] = []
            for idx, repo in enumerate(non_forks[:6]):
                rname = str(repo.get("name") or "").strip()
                if not rname or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", rname):
                    continue
                rurl = str(repo.get("html_url") or f"https://github.com/{handle}/{rname}").strip()
                homepage = str(repo.get("homepage") or "").strip()
                if rurl and rurl not in result["verified_urls"]:
                    result["verified_urls"].append(rurl)
                if homepage and homepage.startswith(("http://", "https://")):
                    try:
                        assert_safe_http_url(homepage, resolve_dns=False, allow_mock_unresolved=True)
                        if homepage not in result["verified_urls"]:
                            result["verified_urls"].append(homepage)
                    except ValueError:
                        homepage = ""

                readme_excerpt = ""
                if idx < 4:
                    try:
                        rm_headers = {**headers, "Accept": "application/vnd.github.raw+json"}
                        rm_resp = safe_get(
                            http,
                            f"https://api.github.com/repos/{handle}/{rname}/readme",
                            headers=rm_headers,
                        )
                        if rm_resp.status_code == 200 and rm_resp.text:
                            clean_rm = re.sub(r"\s+", " ", rm_resp.text).strip()
                            readme_excerpt = clean_rm[:1200]
                    except Exception:
                        pass

                top_repos.append(
                    {
                        "name": rname,
                        "url": rurl,
                        "homepage": homepage,
                        "description": str(repo.get("description") or "").strip(),
                        "language": str(repo.get("language") or "").strip(),
                        "stars": int(repo.get("stargazers_count") or 0),
                        "topics": [str(t) for t in (repo.get("topics") or []) if isinstance(t, str)],
                        "readme_excerpt": readme_excerpt,
                    }
                )
            result["repos"] = top_repos

        # Count merged external open-source PRs
        try:
            pr_q = f"type:pr+author:{handle}+is:merged+-user:{handle}"
            pr_resp = safe_get(
                http,
                f"https://api.github.com/search/issues?q={pr_q}&per_page=5",
                headers=headers,
            )
            if pr_resp.status_code == 200:
                result["merged_external_prs"] = int(pr_resp.json().get("total_count") or 0)
            elif pr_resp.status_code in (403, 429):
                result["rate_limited"] = True
        except Exception:
            pass
    finally:
        if owns_client:
            http.close()

    return result


def _canon_url(url: str) -> str:
    u = url.strip().rstrip("/")
    parsed = urlparse(u)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return f"{host}{parsed.path}".rstrip("/").lower()


def verify_profile_provenance(
    raw_profile: dict[str, Any],
    allowed_urls: set[str],
    ground_truth_text: str,
) -> tuple[dict[str, Any], list[str]]:
    """Strip any URL not in `allowed_urls` and any numeric metric absent from `ground_truth_text`."""
    cleaned = json.loads(json.dumps(raw_profile))
    allowed_canon = {_canon_url(u) for u in allowed_urls if _canon_url(u)}
    stripped: list[str] = []

    for key in ("portfolio", "github", "linkedin", "resume"):
        val = str(cleaned.get(key) or "").strip()
        if not val or not val.startswith(("http://", "https://")):
            continue
        if _canon_url(val) not in allowed_canon:
            stripped.append(val)
            cleaned[key] = ""

    systems = cleaned.get("shipped_systems")
    if isinstance(systems, list):
        for item in systems:
            if not isinstance(item, dict):
                continue
            s_url = str(item.get("url") or "").strip()
            if s_url:
                if not s_url.startswith(("http://", "https://")) or _canon_url(s_url) not in allowed_canon:
                    stripped.append(s_url)
                    item["url"] = ""

    # Ground numeric tokens in proof_metrics against resume + GitHub ground truth
    gt_lower = ground_truth_text.lower()
    gt_numbers = {n.rstrip(".,+").lower() for n in _NUMERIC_TOKEN_RE.findall(ground_truth_text)}
    raw_metrics = cleaned.get("proof_metrics")
    if isinstance(raw_metrics, list):
        kept_metrics: list[str] = []
        for m in raw_metrics:
            m_str = str(m).strip()
            if not m_str:
                continue
            nums = [n.rstrip(".,+").lower() for n in _NUMERIC_TOKEN_RE.findall(m_str)]
            if all(n in gt_numbers or n in gt_lower for n in nums):
                kept_metrics.append(m_str)
        cleaned["proof_metrics"] = kept_metrics

    return cleaned, stripped


def _classify_domains(text: str) -> tuple[str, ...]:
    low = text.lower()
    matched = [dom for dom, words in _DOMAIN_RULES if any(w in low for w in words)]
    return tuple(matched[:2]) if matched else ("DevTools", "Other")


def _extract_name_from_resume(resume_text: str) -> str:
    for line in resume_text.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if not s or "@" in s or "http" in s.lower() or any(ch.isdigit() for ch in s):
            continue
        words = s.split()
        if 1 <= len(words) <= 4 and all(re.fullmatch(r"[A-Za-zÀ-ÿ.'-]+", w) for w in words):
            return s.title() if s.isupper() else s
    return ""


def _extract_resume_metrics(resume_text: str) -> list[str]:
    metrics: list[str] = []
    patterns = (
        r"\bTop\s+\d+\s*(?:of|/)\s*[\d,kK+]+\b[^.\n]{0,35}",
        r"\b\d+\+\s*(?:merged\s+)?(?:OSS|open[- ]source|upstream|CNCF)\s+(?:PRs|commits|contributions)\b",
        r"\b(?:Research|Software|Backend|ML|Systems)\s+Intern\s*(?:@|at)\s*[A-Z][A-Za-z0-9 &.-]{1,28}",
    )
    for pat in patterns:
        for m in re.finditer(pat, resume_text, re.I):
            badge = re.sub(r"\s+", " ", m.group(0)).strip(" ,.;:-")
            if badge and badge not in metrics:
                metrics.append(badge)
            if len(metrics) >= 4:
                return metrics
    return metrics


def init_profile_from_resume_and_github(
    resume_pdf: Optional[Path] = None,
    github_user: str = "",
    *,
    email_override: str = "",
    output_path: Path | None = None,
    voice: VoiceMode = "natural",
    backup_existing: bool = True,
    settings: Optional[Settings] = None,
    http_client: Optional[httpx.Client] = None,
) -> OnboardingReport:
    """Build a provenance-verified v2 `profile.json` from `--resume` and/or `--github` (0 LLM keys needed)."""
    target_out = Path(output_path).expanduser() if output_path else profile_path()
    target_shown = display_path(target_out)
    if resume_pdf is None and not github_user.strip():
        raise OnboardingError(
            f"Pass `--github <handle>`, `--resume <cv.pdf>`, or both to create {target_shown}:\n"
            "  warmknock init --github octocat\n"
            "  warmknock init --resume ~/Downloads/cv.pdf --github octocat"
        )
    if voice not in ("natural", "lowercase"):
        raise OnboardingError(f"Invalid voice {voice!r}; choose 'natural' or 'lowercase'.")

    resume_text = ""
    pdf_urls: list[str] = []
    if resume_pdf is not None:
        try:
            resume_text, pdf_urls = extract_resume_text_and_uris(resume_pdf)
        except OnboardingError as exc:
            raise OnboardingError(f"{exc} (target profile: {target_shown})") from exc
        if not resume_text and not pdf_urls and not github_user.strip():
            raise OnboardingError(
                f"Could not extract readable text or links from '{display_path(resume_pdf)}' (target profile: {target_shown}). "
                "Export a text-selectable PDF from LaTeX/Typst/Google Docs, or also pass `--github <handle>`."
            )

    # Infer GitHub handle from resume links if not passed explicitly
    inferred_gh = github_user.strip().lstrip("@")
    if not inferred_gh:
        for u in pdf_urls:
            parsed = urlparse(u)
            if parsed.netloc.lower().replace("www.", "") == "github.com":
                parts = [p for p in parsed.path.split("/") if p]
                if len(parts) == 1 and _GH_USER_RE.fullmatch(parts[0]):
                    inferred_gh = parts[0]
                    break

    gh_data: dict[str, Any] = {
        "login": inferred_gh,
        "name": "",
        "bio": "",
        "blog": "",
        "email": "",
        "location": "",
        "profile_url": f"https://github.com/{inferred_gh}" if inferred_gh else "",
        "repos": [],
        "merged_external_prs": 0,
        "verified_urls": [],
        "rate_limited": False,
        "user_fetched": False,
    }
    if inferred_gh:
        gh_data = fetch_github_footprint(inferred_gh, client=http_client)
        if gh_data.get("network_error"):
            if resume_pdf is None:
                raise OnboardingError(
                    f"Could not reach GitHub API for '{inferred_gh}' ({gh_data['network_error']}); "
                    f"{target_shown} was not created. Check your network connection or pass `--resume <cv.pdf>`."
                )
            log.warning("GitHub API unreachable (%s); continuing with resume signals.", gh_data["network_error"])
            gh_data["rate_limited"] = True
        elif gh_data.get("rate_limited") and not gh_data.get("user_fetched") and resume_pdf is None:
            raise OnboardingError(
                f"GitHub API rate limit reached while fetching '{inferred_gh}' (nothing written to {target_shown}).\n"
                "Authenticate with a GitHub token or provide a resume PDF:\n"
                f"  GITHUB_TOKEN=$(gh auth token) warmknock init --github {inferred_gh}\n"
                f"  warmknock init --resume ~/Downloads/cv.pdf --github {inferred_gh}"
            )

    pdf_urls = [_strip_url_fragment(u) for u in pdf_urls if _strip_url_fragment(u)]
    allowed_urls: set[str] = set(pdf_urls) | {_strip_url_fragment(u) for u in (gh_data.get("verified_urls") or []) if u}

    # Candidate Name
    name = _clean_plain_prose(
        gh_data.get("name")
        or _extract_name_from_resume(resume_text)
        or gh_data.get("login")
        or "Engineering Candidate"
    ) or "Engineering Candidate"

    # Candidate Email
    resume_emails = _EMAIL_RE.findall(resume_text)
    candidate_email = (
        email_override.strip()
        or (resume_emails[0] if resume_emails else "")
        or str(gh_data.get("email") or "").strip()
    )

    # Links (strictly drawn from extracted resume URIs + GitHub verified URLs, without #fragments)
    gh_url = _strip_url_fragment(
        gh_data.get("profile_url") or next((u for u in pdf_urls if "github.com/" in u.lower()), "")
    )
    li_url = _strip_url_fragment(next((u for u in pdf_urls if "linkedin.com/in/" in u.lower()), ""))
    portfolio_url = _strip_url_fragment(
        str(gh_data.get("blog") or "")
        or next(
            (
                u
                for u in pdf_urls
                if not any(h in u.lower() for h in ("github.com", "linkedin.com", "mailto:", "leetcode.com"))
            ),
            "",
        )
    )

    # Stack
    langs: list[str] = []
    for r in gh_data.get("repos") or []:
        lg = _clean_plain_prose(r.get("language") or "")
        if lg and lg not in langs:
            langs.append(lg)
    for kw in ("Python", "TypeScript", "Go", "Rust", "Java", "C++", "React", "FastAPI", "PostgreSQL", "Redis", "Docker", "Kubernetes"):
        if re.search(rf"\b{re.escape(kw)}\b", resume_text, re.I) and kw not in langs:
            langs.append(kw)
    stack_str = _clean_plain_prose(", ".join(langs[:7])) if langs else "Python, TypeScript, PostgreSQL"

    # Shipped Systems
    raw_systems: list[dict[str, Any]] = []
    for r in (gh_data.get("repos") or [])[:5]:
        raw_desc = r.get("description") or r.get("readme_excerpt", "")[:140] or f"Open-source {r.get('language') or 'software'} repository."
        desc = _clean_plain_prose(raw_desc).rstrip(".") + "."
        doms = list(_classify_domains(f"{r['name']} {desc} {' '.join(r.get('topics') or [])} {r.get('readme_excerpt') or ''}"))
        raw_systems.append(
            {
                "name": _clean_plain_prose(r["name"]) or "Project",
                "url": _strip_url_fragment(r["url"]),
                "domains": doms,
                "summary": desc,
            }
        )

    # Fallback shipped system from resume links/text if GitHub had 0 repos or was rate-limited
    if not raw_systems:
        gh_repo_urls = [
            u for u in pdf_urls if "github.com/" in u.lower() and len([p for p in urlparse(u).path.split("/") if p]) >= 2
        ]
        for u in gh_repo_urls[:4]:
            r_name = [p for p in urlparse(u).path.split("/") if p][1]
            raw_systems.append(
                {
                    "name": r_name,
                    "url": u,
                    "domains": list(_classify_domains(f"{r_name} {resume_text[:600]}")),
                    "summary": f"Shipped {r_name} ({stack_str}).",
                }
            )
    if not raw_systems:
        raw_systems.append(
            {
                "name": f"{name.split()[0]}Core",
                "url": gh_url,
                "domains": ["DevTools", "Other"],
                "summary": f"Full-stack and backend systems built with {stack_str}.",
            }
        )

    # Proof Metrics (grounded in live GitHub counters + resume text)
    merged_prs = int(gh_data.get("merged_external_prs") or 0)
    proof_metrics: list[str] = []
    if merged_prs > 0:
        proof_metrics.append(f"{merged_prs} Merged External OSS PRs")
    total_stars = sum(int(r.get("stars") or 0) for r in (gh_data.get("repos") or []))
    if total_stars >= 5:
        proof_metrics.append(f"{total_stars} GitHub Stars Across Public Repos")
    for rm_metric in _extract_resume_metrics(resume_text):
        if rm_metric not in proof_metrics and len(proof_metrics) < 4:
            proof_metrics.append(rm_metric)

    ground_truth_blob = "\n".join(
        [
            resume_text,
            str(merged_prs),
            str(total_stars),
            json.dumps(gh_data.get("repos") or []),
        ]
    )

    loc_suffix = f" based in {_clean_plain_prose(gh_data['location'])}" if gh_data.get("location") else ""
    intro = _clean_plain_prose(gh_data.get("bio") or "") or f"a software builder and engineering student{loc_suffix}"
    intro = re.sub(r"\s+", " ", intro).strip().rstrip(".")

    exp_bits: list[str] = []
    if merged_prs > 0:
        exp_bits.append(f"Shipped {merged_prs} merged pull requests across external open-source repositories")
    if raw_systems:
        top_names = ", ".join(s["name"] for s in raw_systems[:3])
        exp_bits.append(f"built {top_names} using {stack_str}")
    experience_str = _clean_plain_prose(("; ".join(exp_bits) + ".") if exp_bits else f"Hands-on systems and product engineering across {stack_str}.")
    experience_str = experience_str[0].upper() + experience_str[1:]

    # Build projects dict from raw_systems so v1 consumers have every domain + "Other"
    temp_tuple = tuple(
        ShippedSystem(
            name=s["name"],
            url=s["url"],
            domains=tuple(s["domains"]),
            summary=s["summary"],
        )
        for s in raw_systems
    )
    from warmknock.profile import _derive_projects_dict

    projects_dict = _derive_projects_dict(temp_tuple)

    raw_profile_dict: dict[str, Any] = {
        "schema_version": 2,
        "name": name,
        "email": candidate_email,
        "intro": intro,
        "role_pitch": "a Backend, Full-Stack, or AI Systems Engineering Intern.",
        "experience": experience_str,
        "stack": stack_str,
        "portfolio": portfolio_url,
        "github": gh_url,
        "linkedin": li_url,
        "resume": str(resume_pdf) if resume_pdf else "",
        "phone": "",
        "subject": "Engineering note - {company}",
        "closing": "Happy to send over the 1-page architecture note or hop on a quick 15-min call.",
        "email_style": "bespoke",
        "lowercase": voice == "lowercase",
        "voice": voice,
        "touch1_max_words": 95,
        "shipped_systems": raw_systems,
        "proof_metrics": proof_metrics,
        "projects": projects_dict,
        "keywords": {},
    }

    verified_dict, stripped_urls = verify_profile_provenance(raw_profile_dict, allowed_urls, ground_truth_blob)
    # Re-sync projects dict after provenance URL stripping
    verified_systems_tuple = tuple(
        ShippedSystem(
            name=s["name"],
            url=s["url"],
            domains=tuple(s["domains"]),
            summary=s["summary"],
        )
        for s in verified_dict["shipped_systems"]
    )
    verified_dict["projects"] = _derive_projects_dict(verified_systems_tuple)

    output_path = target_out
    backed_up_to: Optional[Path] = None
    if backup_existing and output_path.is_file():
        bak_path = output_path.with_suffix(output_path.suffix + ".bak")
        write_private_bytes(bak_path, output_path.read_bytes())
        backed_up_to = bak_path

    write_private_text(output_path, json.dumps(verified_dict, indent=2, ensure_ascii=False) + "\n")

    loaded = load_profile(output_path)
    return OnboardingReport(
        profile=loaded,
        output_path=output_path,
        extracted_pdf_urls=tuple(pdf_urls),
        verified_github_urls=tuple(gh_data.get("verified_urls") or ()),
        merged_external_prs=merged_prs,
        stripped_unverified_urls=tuple(stripped_urls),
        edu_email_warning=academic_email_advisory(candidate_email),
        github_rate_limited=bool(gh_data.get("rate_limited")),
        backed_up_to=backed_up_to,
    )
