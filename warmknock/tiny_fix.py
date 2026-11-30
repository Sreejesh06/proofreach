"""Deterministic 'Ship a Tiny Fix First' scanner: 0-PR GitHub issues, broken /docs 404s, and stale README pins.

HARD SAFETY RULE: Writes local `fixes/<slug>/PATCH_BRIEF.md` ONLY. Never auto-opens GitHub issues or PRs.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from warmknock.config import Settings, app_home, get_settings
from warmknock.intelligence.scraper import strip_hidden_dom
from warmknock.net_safety import UnsafeURLError, assert_safe_http_url, safe_get
from warmknock.profile import Profile
from warmknock.utils import domain_of, normalize_url

log = logging.getLogger(__name__)

_REPO_SLUG_RE = re.compile(r"^([A-Za-z0-9_.-]{1,39})/([A-Za-z0-9_.-]{1,100})$")
_GH_URL_RE = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]{1,39})(?:/([A-Za-z0-9_.-]{1,100}))?", re.I)
_GH_INPUT_URL_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]{1,39})(?:/([A-Za-z0-9_.-]{1,100}))?(?:/.*)?$",
    re.I,
)
_IGNORED_OWNERS = {
    "orgs", "topics", "features", "marketplace", "pricing", "login", "join", "about", "security",
    "sponsors", "settings", "notifications", "explore", "trending", "collections", "events", "apps",
}
_PIP_PIN_RE = re.compile(r"\bpip(?:3)?\s+install\s+(?:-[A-Za-z]+\s+)*([A-Za-z0-9_.-]+)==(\d+\.\d+(?:\.\d+)?)")
_NPM_PIN_RE = re.compile(r"\bnpm\s+(?:i|install)\s+(?:-[A-Za-z-]+\s+)*([a-z0-9_.-]+)@(\d+\.\d+(?:\.\d+)?)")
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\((https?://[^\s)#]+)\)")


@dataclass(frozen=True)
class TinyFixCandidate:
    kind: Literal["unclaimed_issue", "broken_doc_link", "stale_package_pin"]
    title: str
    url: str
    evidence: str
    score: int
    repo: str = ""
    issue_number: Optional[int] = None


@dataclass(frozen=True)
class TinyFixReport:
    target: str
    domain: str
    github_owner: str
    candidates: tuple[TinyFixCandidate, ...]
    patch_brief_path: Optional[Path] = None


def _gh_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json"}
    tok = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def _parse_major_minor(ver: str) -> Optional[tuple[int, int]]:
    parts = ver.strip().lstrip("v").split(".")
    if len(parts) < 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    return int(parts[0]), int(parts[1])


def _safe_slug(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9._-]+", "-", (raw or "target").lower()).strip(".-")
    return slug[:80] or "target"


def _issue_has_open_pr(client: httpx.Client, owner: str, repo: str, issue_num: int, headers: dict[str, str]) -> bool:
    """Check GitHub Search for any open PR referencing `issue_num` in `owner/repo`."""
    try:
        q = quote_plus(f"repo:{owner}/{repo} is:pr is:open {issue_num}")
        resp = safe_get(client, f"https://api.github.com/search/issues?q={q}&per_page=3", headers=headers)
        if resp.status_code == 200:
            return int(resp.json().get("total_count") or 0) > 0
    except Exception:
        pass
    return False


def _score_issue(issue: dict, repo_lang: str, profile: Optional[Profile]) -> int:
    score = 2
    if profile and repo_lang and repo_lang.lower() in profile.stack.lower():
        score += 3
    labels = [
        str(lb.get("name") or "").lower()
        for lb in (issue.get("labels") or [])
        if isinstance(lb, dict)
    ]
    if any(k in lbl for lbl in labels for k in ("good first issue", "help wanted", "bug", "documentation", "docs", "sdk", "cli")):
        score += 3
    comments = int(issue.get("comments") or 0)
    if comments <= 4:
        score += 1
    created = str(issue.get("created_at") or "")[:10]
    if created:
        try:
            age_days = (datetime.now(timezone.utc).date() - datetime.fromisoformat(created).date()).days
            if 0 <= age_days <= 60:
                score += 2
        except ValueError:
            pass
    return score


def render_patch_brief_markdown(report: TinyFixReport) -> str:
    lines = [
        f"# Tiny-Fix Engineering Brief — `{report.domain or report.target}`",
        "",
        "> **Human-in-the-Loop Rule:** Reproduce locally, run tests, and review every line by hand before opening any PR.",
        "> WarmKnock never auto-submits pull requests or issues.",
        "",
        f"- **Target:** `{report.target}`",
        f"- **GitHub Org / Owner:** `{report.github_owner or 'not detected'}`",
        f"- **Verified Candidates Found:** `{len(report.candidates)}`",
        "",
    ]
    if not report.candidates:
        lines.append("No unclaimed 0-PR issues, `/docs` 404 links, or stale README pins were detected automatically.")
        lines.append("Tip: Try running their quickstart locally and pass a 1-line `--note` observation when drafting.")
        return "\n".join(lines) + "\n"

    for idx, c in enumerate(report.candidates, 1):
        lines.extend(
            [
                f"## {idx}. [{c.kind}] {c.title} (score: {c.score})",
                f"- **URL:** {c.url}",
                f"- **Evidence:** {c.evidence}",
                "- **Suggested Verification Steps:**",
                "  1. Clone the repository or open the documentation page above and confirm the issue still reproduces.",
                "  2. Keep any patch minimal, idiomatic, and covered by an existing or new unit test.",
                "  3. Reference your verified fix or PR URL (`--mode oss-first-pr --pr-url ...`) when reaching out.",
                "",
            ]
        )
    return "\n".join(lines)


def scan_tiny_fixes(
    url_or_repo: str,
    *,
    settings: Optional[Settings] = None,
    profile: Optional[Profile] = None,
    client: Optional[httpx.Client] = None,
    write_brief: bool = True,
    output_root: Optional[Path] = None,
    max_links: int = 20,
) -> TinyFixReport:
    """Deterministically scan for unclaimed 0-PR GitHub issues, `/docs` 404 links, and stale README pins."""
    cfg = settings or get_settings()
    raw = (url_or_repo or "").strip()
    if not raw:
        raise ValueError("Target URL or GitHub owner/repo must not be empty.")

    owns_client = client is None
    http = client or httpx.Client(
        timeout=min(cfg.http_timeout, 6.0),
        follow_redirects=False,
        headers={"User-Agent": cfg.user_agent},
    )
    headers = _gh_headers()

    owner = ""
    explicit_repo = ""
    site_url = ""
    domain = ""

    slug_m = _REPO_SLUG_RE.fullmatch(raw)
    gh_m = _GH_INPUT_URL_RE.fullmatch(raw.rstrip("/"))
    if slug_m:
        owner, explicit_repo = slug_m.group(1), slug_m.group(2)
        domain = f"{owner}-{explicit_repo}".lower()
    elif gh_m:
        owner = gh_m.group(1)
        if owner.lower() in _IGNORED_OWNERS:
            raise ValueError(f"Unsupported non-repository GitHub URL: {raw!r}")
        explicit_repo = (gh_m.group(2) or "").removesuffix(".git")
        domain = f"{owner}-{explicit_repo}".lower().rstrip("-")
    else:
        site_url = normalize_url(raw)
        assert_safe_http_url(site_url, resolve_dns=True, allow_mock_unresolved=not owns_client)
        domain = domain_of(site_url)

    candidates: list[TinyFixCandidate] = []
    doc_links_to_probe: list[tuple[str, str]] = []  # (source_label, href)
    readme_texts: list[tuple[str, str]] = []        # (repo_or_url, text)

    try:
        # 1. Inspect startup website + /docs if a website URL was given
        if site_url:
            for probe_url in (site_url, site_url.rstrip("/") + "/docs"):
                try:
                    resp = safe_get(http, probe_url)
                    if resp.status_code != 200 or "html" not in resp.headers.get("content-type", "").lower():
                        continue
                    soup = BeautifulSoup(resp.text, "html.parser")
                    strip_hidden_dom(soup)
                    clean_html = str(soup)
                    for m in _GH_URL_RE.finditer(clean_html):
                        cand_owner = m.group(1).strip("/")
                        if cand_owner.lower() not in _IGNORED_OWNERS and not cand_owner.endswith((".png", ".svg", ".js")):
                            if not owner:
                                owner = cand_owner
                                if m.group(2):
                                    explicit_repo = m.group(2).removesuffix(".git")
                    for a in soup.find_all("a", href=True):
                        href = urljoin(str(resp.url), a["href"]).split("#")[0].strip()
                        if href.startswith(("http://", "https://")) and len(doc_links_to_probe) < max_links:
                            if all(h != href for _, h in doc_links_to_probe):
                                doc_links_to_probe.append((str(resp.url), href))
                    readme_texts.append((str(resp.url), soup.get_text("\n")[:6000]))
                except (httpx.HTTPError, UnsafeURLError, ValueError):
                    continue

        # 2. Scan GitHub repositories for unclaimed open issues (`0` open PRs) & README links/pins
        repos_to_scan: list[dict] = []
        if owner and explicit_repo and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", explicit_repo):
            try:
                r = safe_get(http, f"https://api.github.com/repos/{owner}/{explicit_repo}", headers=headers)
                if r.status_code == 200 and isinstance(r.json(), dict):
                    repos_to_scan.append(r.json())
                else:
                    repos_to_scan.append({"name": explicit_repo, "language": ""})
            except Exception:
                repos_to_scan.append({"name": explicit_repo, "language": ""})
        elif owner and re.fullmatch(r"[A-Za-z0-9_.-]{1,39}", owner):
            try:
                r = safe_get(
                    http,
                    f"https://api.github.com/users/{owner}/repos?sort=pushed&per_page=6",
                    headers=headers,
                )
                if r.status_code == 200 and isinstance(r.json(), list):
                    repos_to_scan = [
                        it for it in r.json() if isinstance(it, dict) and not it.get("fork")
                    ][:2]
            except Exception:
                pass

        for repo_obj in repos_to_scan[:2]:
            rname = str(repo_obj.get("name") or "").strip()
            if not rname or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", rname):
                continue
            rlang = str(repo_obj.get("language") or "")
            full_repo = f"{owner}/{rname}"

            # Fetch open issues
            try:
                ir = safe_get(
                    http,
                    f"https://api.github.com/repos/{owner}/{rname}/issues?state=open&per_page=8",
                    headers=headers,
                )
                if ir.status_code == 200 and isinstance(ir.json(), list):
                    for issue in ir.json():
                        if not isinstance(issue, dict) or "pull_request" in issue:
                            continue
                        num = issue.get("number")
                        if not isinstance(num, int):
                            continue
                        if _issue_has_open_pr(http, owner, rname, num, headers):
                            continue
                        title = str(issue.get("title") or "").strip()
                        issue_url = str(issue.get("html_url") or f"https://github.com/{owner}/{rname}/issues/{num}")
                        lbls = ", ".join(
                            str(lb.get("name") or "")
                            for lb in (issue.get("labels") or [])
                            if isinstance(lb, dict) and lb.get("name")
                        )
                        lbl_note = f" [{lbls}]" if lbls else ""
                        sc = _score_issue(issue, rlang, profile)
                        candidates.append(
                            TinyFixCandidate(
                                kind="unclaimed_issue",
                                title=f"{full_repo}#{num}: {title}",
                                url=issue_url,
                                evidence=f"Open issue with 0 open cross-referenced PRs{lbl_note} ({rlang or 'repo'}).",
                                score=sc,
                                repo=full_repo,
                                issue_number=num,
                            )
                        )
            except Exception as exc:
                log.debug("Issue scan skipped for %s: %s", full_repo, exc)

            # Fetch README for dead links & stale pins
            try:
                rm_resp = safe_get(
                    http,
                    f"https://api.github.com/repos/{owner}/{rname}/readme",
                    headers={**headers, "Accept": "application/vnd.github.raw+json"},
                )
                if rm_resp.status_code == 200 and rm_resp.text:
                    readme_texts.append((f"https://github.com/{full_repo}#readme", rm_resp.text[:10000]))
                    for m in _MD_LINK_RE.finditer(rm_resp.text):
                        href = m.group(1).strip().rstrip(".,;)")
                        if len(doc_links_to_probe) < max_links and all(h != href for _, h in doc_links_to_probe):
                            doc_links_to_probe.append((f"{full_repo} README", href))
            except Exception:
                pass

        # 3. Probe extracted /docs & README links for genuine HTTP 404 / 410
        for source_label, link_url in doc_links_to_probe[:max_links]:
            try:
                resp = safe_get(http, link_url)
                if resp.status_code in (404, 410):
                    candidates.append(
                        TinyFixCandidate(
                            kind="broken_doc_link",
                            title=f"Dead link (HTTP {resp.status_code}) in {source_label}",
                            url=link_url,
                            evidence=f"GET {link_url} returned HTTP {resp.status_code} (linked from {source_label}).",
                            score=6,
                        )
                    )
            except (httpx.HTTPError, UnsafeURLError, ValueError):
                # Timeouts and SSRF-blocked links are NEVER reported as broken 404s
                continue

        # 4. Check explicit PyPI / npm pins in README/docs against latest registry release
        checked_pkgs: set[str] = set()
        for src_label, blob in readme_texts:
            for pkg, pinned_ver in _PIP_PIN_RE.findall(blob):
                key = f"pypi:{pkg.lower()}"
                if key in checked_pkgs or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", pkg):
                    continue
                checked_pkgs.add(key)
                pinned_mm = _parse_major_minor(pinned_ver)
                if not pinned_mm:
                    continue
                try:
                    pr = safe_get(http, f"https://pypi.org/pypi/{pkg}/json")
                    if pr.status_code == 200:
                        latest = str((pr.json().get("info") or {}).get("version") or "")
                        latest_mm = _parse_major_minor(latest)
                        if latest_mm and latest_mm > pinned_mm:
                            candidates.append(
                                TinyFixCandidate(
                                    kind="stale_package_pin",
                                    title=f"Stale PyPI pin `{pkg}=={pinned_ver}` (latest `{latest}`)",
                                    url=f"https://pypi.org/project/{pkg}/",
                                    evidence=f"{src_label} pins `{pkg}=={pinned_ver}`, behind current stable `{latest}`.",
                                    score=4,
                                )
                            )
                except Exception:
                    continue

            for pkg, pinned_ver in _NPM_PIN_RE.findall(blob):
                key = f"npm:{pkg.lower()}"
                if key in checked_pkgs or not re.fullmatch(r"[a-z0-9_.-]{1,80}", pkg):
                    continue
                checked_pkgs.add(key)
                pinned_mm = _parse_major_minor(pinned_ver)
                if not pinned_mm:
                    continue
                try:
                    nr = safe_get(http, f"https://registry.npmjs.org/{pkg}/latest")
                    if nr.status_code == 200:
                        latest = str(nr.json().get("version") or "")
                        latest_mm = _parse_major_minor(latest)
                        if latest_mm and latest_mm > pinned_mm:
                            candidates.append(
                                TinyFixCandidate(
                                    kind="stale_package_pin",
                                    title=f"Stale npm pin `{pkg}@{pinned_ver}` (latest `{latest}`)",
                                    url=f"https://www.npmjs.com/package/{pkg}",
                                    evidence=f"{src_label} pins `{pkg}@{pinned_ver}`, behind current stable `{latest}`.",
                                    score=4,
                                )
                            )
                except Exception:
                    continue
    finally:
        if owns_client:
            http.close()

    candidates.sort(key=lambda c: c.score, reverse=True)
    report = TinyFixReport(
        target=raw,
        domain=domain,
        github_owner=owner,
        candidates=tuple(candidates[:10]),
    )

    if write_brief:
        base_root = Path(output_root) if output_root is not None else (app_home() / "fixes")
        root_resolved = base_root.resolve()
        brief_dir = (root_resolved / _safe_slug(domain or raw)).resolve()
        if not brief_dir.is_relative_to(root_resolved):
            raise ValueError("Invalid output directory slug")
        brief_dir.mkdir(parents=True, exist_ok=True)
        brief_path = brief_dir / "PATCH_BRIEF.md"
        brief_path.write_text(render_patch_brief_markdown(report), encoding="utf-8")
        report = TinyFixReport(
            target=report.target,
            domain=report.domain,
            github_owner=report.github_owner,
            candidates=report.candidates,
            patch_brief_path=brief_path,
        )

    return report
