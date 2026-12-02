"""Localhost review Studio (`127.0.0.1:7842`) and static showcase exporter (`docs/site/`).

Security invariants:
  - Binds exclusively to `127.0.0.1` (refuses `0.0.0.0` or external interfaces).
  - Enforces `Host` allowlisting against DNS rebinding.
  - Enforces same-origin `Origin` + `hmac.compare_digest` CSRF tokens on every `POST` route.
  - Enforces strict `Path.resolve().relative_to(SITE_DIR.resolve())` traversal guards on static assets.
  - Serves bundled SIL OFL `.woff2` fonts and compiled Vite bundles under strict `Content-Security-Policy`.
"""

from __future__ import annotations

import hmac
import html
import json
import logging
import re
import secrets
import shutil
import time
from importlib.metadata import PackageNotFoundError
from importlib.metadata import metadata as package_metadata
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, unquote, urlparse

from warmknock import __version__
from warmknock.compose import academic_email_advisory, build_gmail_compose_url, recommend_send_window
from warmknock.config import Settings, app_home, get_settings
from warmknock.db import STAGES, Database
from warmknock.intelligence.extractor import CompanyProfile
from warmknock.pdf_renderer import THEMES, build_typst_payload, render_teardown_pdf, select_theme
from warmknock.playbooks import validate_playbook_draft
from warmknock.profile import profile_path, Profile, ProfileError, load_profile
from warmknock.prose_lint import detect_prose_issues
from warmknock.research import CompanyResearch
from warmknock.utils import strip_markdown

log = logging.getLogger(__name__)

_SAFE_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
_EMAIL_ADDR_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MAX_POST_BYTES = 262_144  # 256 KB ceiling on JSON POST bodies

SITE_DIR = Path(__file__).resolve().parent / "static" / "site"
STATIC_FONTS_DIR = SITE_DIR / "fonts"

ALLOWED_FONT_FILES: dict[str, str] = {
    "AtkinsonHyperlegibleNext.woff2": "font/woff2",
    "AtkinsonHyperlegibleMono.woff2": "font/woff2",
    "InstrumentSerif-Regular.woff2": "font/woff2",
    "InstrumentSerif-Italic.woff2": "font/woff2",
    "OFL.txt": "text/plain; charset=utf-8",
    "LICENSE": "text/plain; charset=utf-8",
}

ALLOWED_STATIC_SUBDIRS = ("assets", "fonts", "logos", "mascot", "backdrops")

STATIC_MIME_BY_SUFFIX: dict[str, str] = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain; charset=utf-8",
}

KNOWN_DOMAIN_LOGOS: dict[str, str] = {
    "turso.tech": "./logos/turso.svg",
    "linear.app": "./logos/linear.svg",
    "posthog.com": "./logos/posthog.svg",
    "raycast.com": "./logos/raycast.svg",
    "stripe.com": "./logos/stripe.svg",
    "vercel.com": "./logos/vercel.svg",
    "cloudflare.com": "./logos/cloudflare.svg",
    "notion.so": "./logos/notion.svg",
    "cursor.com": "./logos/cursor.svg",
}

ALLOWED_VIEWS = ("overview", "docs")
ALLOWED_PIPELINE_STAGES = ("drafted", *STAGES)


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON escaping `<`, `>`, and `&` so `</script>` inside untrusted data can never break out."""
    raw = json.dumps(obj, ensure_ascii=False)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _load_optional_profile() -> Optional[Profile]:
    if profile_path().is_file():
        try:
            return load_profile(profile_path())
        except ProfileError:
            return None
    return None


def _resolve_repo_meta() -> tuple[str, str, str, str]:
    """Read canonical Repository URL, `owner/repo` slug, version, and author from the installed package metadata."""
    default_url = "https://github.com/warmknock/warmknock"
    repo_url = default_url
    repo_slug = "warmknock/warmknock"
    ver_tag = f"v{__version__}"
    author_name = "WarmKnock Contributors"
    try:
        raw_ver = __version__
        meta = None
        try:
            meta = package_metadata("warmknock")
            raw_ver = str(meta.get("Version") or raw_ver)
        except PackageNotFoundError:  # running from a checkout that was never installed
            pass
        if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", raw_ver.strip()):
            ver_tag = f"v{raw_ver.strip()}"
        if meta is None:
            return repo_url, repo_slug, ver_tag, author_name
        # Hatch writes a name-only author as "Author-email: Name"; older tools use "Author"
        cand_author = str(meta.get("Author") or meta.get("Author-email") or "").split("<")[0].strip().strip('"')
        if cand_author:
            author_name = cand_author
        urls = dict(u.split(", ", 1) for u in (meta.get_all("Project-URL") or []) if ", " in u)
        cand = str(urls.get("Repository") or "").strip().rstrip("/")
        if cand.startswith(("https://github.com/", "http://github.com/")):
            slug = cand.split("github.com/", 1)[1].strip("/")
            if slug.count("/") == 1 and all(re.fullmatch(r"[A-Za-z0-9_.-]+", seg) for seg in slug.split("/")):
                repo_url = cand
                repo_slug = slug
    except Exception:
        pass
    return repo_url, repo_slug, ver_tag, author_name


def _stamp_html_repo_meta(html_doc: str, *, repo_slug: str, author_name: str) -> str:
    safe_slug = html.escape(repo_slug, quote=True)
    safe_author = html.escape(author_name, quote=True)
    stamped = re.sub(
        r'<meta\s+name="wk-repo"\s+content="[^"]*"\s*/?>',
        f'<meta name="wk-repo" content="{safe_slug}" />',
        html_doc,
        count=1,
    )
    stamped = re.sub(
        r'<meta\s+name="wk-author"\s+content="[^"]*"\s*/?>',
        f'<meta name="wk-author" content="{safe_author}" />',
        stamped,
        count=1,
    )
    return stamped


def _render_studio_index_html(
    *,
    csrf_token: str,
    csp_nonce: str,
    companies: list[dict[str, Any]],
    drafts_today: int,
    max_daily: int,
    voice_label: str,
    edu_warning: str,
    initial_view: str,
) -> str:
    """Inject nonce-guarded `window.__WARMKNOCK_BOOT__` state into the compiled Vite `index.html`."""
    index_file = SITE_DIR / "index.html"
    if not index_file.is_file():
        raise FileNotFoundError(f"Bundled Studio frontend missing at {index_file}")

    _, repo_slug, _, author_name = _resolve_repo_meta()
    raw_html = _stamp_html_repo_meta(
        index_file.read_text(encoding="utf-8"),
        repo_slug=repo_slug,
        author_name=author_name,
    )

    boot_payload: dict[str, Any] = {
        "csrfToken": csrf_token,
        "repoSlug": repo_slug,
        "authorName": author_name,
        "guardrailStatus": "Draft-Only Guardrail Active",
        "liveStudio": True,
        "draftsToday": drafts_today,
        "maxDaily": max_daily,
        "voiceLabel": voice_label,
        "eduWarning": edu_warning,
        "initialView": initial_view if initial_view in ALLOWED_VIEWS else "overview",
        "companies": companies,
    }
    boot_script = (
        f'<script nonce="{html.escape(csp_nonce, quote=True)}">'
        f"window.__WARMKNOCK_BOOT__ = {_safe_json_for_script(boot_payload)};"
        "</script>"
    )

    safe_nonce = html.escape(csp_nonce, quote=True)
    if '<script type="module"' in raw_html:
        return raw_html.replace(
            '<script type="module"',
            f'{boot_script}\n    <script nonce="{safe_nonce}" type="module"',
            1,
        )
    return raw_html.replace("</head>", f"    {boot_script}\n  </head>", 1)


def export_showcase_site(output_dir: Path) -> Path:
    """Copy the compiled self-contained Studio showcase (`warmknock/static/site/`) into `output_dir`."""
    if not SITE_DIR.is_dir() or not (SITE_DIR / "index.html").is_file():
        raise FileNotFoundError(f"Compiled showcase bundle not found in {SITE_DIR}")

    dest_dir = output_dir if output_dir.is_absolute() else (Path.cwd() / output_dir)
    src_resolved = SITE_DIR.resolve()
    dest_resolved = dest_dir.resolve()

    if dest_resolved != src_resolved:
        if dest_dir.exists():
            for child in dest_dir.iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        else:
            dest_dir.mkdir(parents=True, exist_ok=True)

        shutil.copytree(SITE_DIR, dest_dir, dirs_exist_ok=True)

    index_path = dest_dir / "index.html"
    _, repo_slug, _, author_name = _resolve_repo_meta()
    stamped_html = _stamp_html_repo_meta(
        index_path.read_text(encoding="utf-8"),
        repo_slug=repo_slug,
        author_name=author_name,
    )
    index_path.write_text(stamped_html, encoding="utf-8")

    docs_html_path = dest_dir / "docs.html"
    if docs_html_path.is_file():
        stamped_docs = _stamp_html_repo_meta(
            docs_html_path.read_text(encoding="utf-8"),
            repo_slug=repo_slug,
            author_name=author_name,
        )
        docs_html_path.write_text(stamped_docs, encoding="utf-8")
    return index_path


def _collect_studio_companies(db: Database, settings: Settings, profile: Optional[Profile]) -> list[dict[str, Any]]:
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM companies WHERE status IN ('drafted', 'queued', 'skipped') "
            "ORDER BY CASE status WHEN 'drafted' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END, updated_at DESC LIMIT 200"
        ).fetchall()

    items: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        dom = str(d.get("domain") or "").strip().lower()
        if not dom or not _SAFE_DOMAIN_RE.fullmatch(dom):
            continue
        rj: dict[str, Any] = {}
        if d.get("research_json"):
            try:
                rj = json.loads(d["research_json"])
            except ValueError:
                rj = {}

        co_name = str(d.get("company_name") or "").strip() or dom
        founder_clean = str(d.get("founder_name") or "").strip()
        salutation = (founder_clean or co_name).split()[0] if (founder_clean or co_name).split() else dom
        to_email = str(d.get("founder_email") or "")
        subject = str(d.get("draft_subject") or rj.get("email_subject") or f"{co_name} engineering note")
        body = str(
            d.get("draft_body")
            or rj.get("email_body")
            or (
                f"Hi {salutation},\n\n"
                f"Studied {co_name}'s engineering surface on {dom} and sketched a short 1-page architecture note "
                f"on concrete reliability edges I could help own. Happy to send the pdf over or hop on a quick "
                f"15-min call next week?\n\nBest,\n{profile.first_name if profile else 'Candidate'}"
            )
        )
        theme = str(d.get("pdf_theme") or "stripe_rfc")
        if theme not in THEMES:
            theme = "stripe_rfc"
        mode = str(d.get("playbook_mode") or "internship")
        note = str(d.get("human_note") or "")
        status_val = str(d.get("status") or "queued")
        stage_val = str(d.get("stage") or status_val or "drafted")

        signals = [str(s).strip() for s in (rj.get("realtime_signals") or []) if str(s).strip()]
        gaps = [str(g).strip() for g in (rj.get("flaws_and_gaps") or []) if str(g).strip()]
        gh_count = sum(1 for s in signals if "github" in s.lower() or "#" in s)
        has_hn = any("hn" in s.lower() or "hacker news" in s.lower() for s in signals)
        top_sig = (signals[0] if signals else (gaps[0] if gaps else f"Reviewed public engineering surface on {dom}"))[:140]

        window = recommend_send_window(settings.prefer_regions, dom)
        compose_url = build_gmail_compose_url(to_email, subject, body)
        words = len(body.split())

        record: dict[str, Any] = {
            "domain": dom,
            "company_name": co_name,
            "founder_name": founder_clean,
            "to_email": to_email,
            "status": status_val,
            "stage": stage_val,
            "mode": mode,
            "theme": theme,
            "note": note,
            "subject": subject,
            "body": body,
            "gh_signals": gh_count or len(gaps),
            "has_hn": has_hn,
            "word_count": words,
            "updated_at": str(d.get("updated_at") or "")[:10],
            "sent_at": str(d.get("sent_at") or "")[:10],
            "replied_at": str(d.get("replied_at") or "")[:10],
            "top_signal": top_sig,
            "send_window": window.summary,
            "compose_url": compose_url,
        }
        if dom in KNOWN_DOMAIN_LOGOS:
            record["logo"] = KNOWN_DOMAIN_LOGOS[dom]
        items.append(record)
    return items


def _ensure_company_pdf(
    domain: str,
    theme: str,
    db: Database,
    settings: Settings,
    profile: Optional[Profile],
) -> tuple[bytes, str, int]:
    """Compile or refresh the sandboxed local Typst PDF for `domain` and `theme`."""
    resolved_theme = select_theme(
        profile.email if (profile and profile.email) else (profile.name if profile else "candidate"),
        domain,
        theme,
    )
    saved_row: Optional[dict[str, Any]] = None
    with db._conn() as conn:
        row = conn.execute("SELECT * FROM companies WHERE domain = ?", (domain,)).fetchone()
        if row is not None:
            saved_row = dict(row)

    co_name = strip_markdown(str((saved_row or {}).get("company_name") or "")).strip() or domain.split(".")[0].title() or domain
    founder_full = strip_markdown(str((saved_row or {}).get("founder_name") or "")).strip()
    first, _, last = founder_full.partition(" ")
    human_note = str((saved_row or {}).get("human_note") or "")
    mode = str((saved_row or {}).get("playbook_mode") or "internship")

    rj: dict[str, Any] = {}
    if saved_row and saved_row.get("research_json"):
        try:
            rj = json.loads(saved_row["research_json"])
        except ValueError:
            rj = {}

    clean_summary = strip_markdown(str(rj.get("company_stand") or "")).strip()[:200] or f"{co_name} engineering platform."
    clean_gaps = [strip_markdown(str(g)).strip() for g in (rj.get("flaws_and_gaps") or []) if strip_markdown(str(g)).strip()]
    clean_hook = (clean_gaps[0][:200] if clean_gaps else "") or f"Studied {co_name} workflows."
    try:
        company_obj = CompanyProfile(
            company_name=co_name,
            one_line_summary=clean_summary,
            core_domain="DevTools",
            founder_first_name=first.strip() or None,
            founder_last_name=last.strip() or None,
            personalized_hook=clean_hook,
        )
    except Exception:
        company_obj = CompanyProfile(
            company_name=domain,
            one_line_summary=f"{domain} engineering platform.",
            core_domain="DevTools",
            personalized_hook=f"Studied {domain} workflows.",
        )

    try:
        research_obj = CompanyResearch.model_validate(rj)
    except Exception:
        def _clean_items(key: str, fallback: list[str], min_items: int = 1) -> list[str]:
            vals = [strip_markdown(str(x)).strip() for x in (rj.get(key) or []) if strip_markdown(str(x)).strip()]
            return vals if len(vals) >= min_items else fallback

        stand_clean = strip_markdown(str(rj.get("company_stand") or "")).strip()
        research_obj = CompanyResearch(
            target_role_track="backend engineering intern",
            company_stand=stand_clean or f"{co_name} builds developer and workflow infrastructure at {domain}.",
            realtime_signals=_clean_items("realtime_signals", [f"Reviewed public engineering surface on {domain}."], 1),
            stack_and_architecture=_clean_items("stack_and_architecture", ["Web & API runtime"], 1),
            flaws_and_gaps=_clean_items(
                "flaws_and_gaps",
                [
                    f"Idempotency and retry boundary hardening across {co_name} external integrations.",
                    "End-to-end observability and regression test coverage on core workflows.",
                ],
                2,
            ),
            contribution_plan=_clean_items(
                "contribution_plan",
                [
                    "Week 1-2: Ship deterministic retry and boundary tests across core endpoints.",
                    "Week 2-4: Add latency telemetry and production integration benchmarks.",
                ],
                2,
            ),
            call_questions=_clean_items(
                "call_questions",
                [
                    f"Which reliability or throughput bottleneck on {co_name}'s roadmap is sharpest right now?",
                    "How are integration regressions caught in CI before deploy today?",
                    "What would make an incoming engineer useful in Week 2?",
                ],
                3,
            ),
            email_format_archetype="repo_issue_teardown",
            alignment_rationale="Direct systems match.",
            email_subject=f"{co_name} architecture note",
            email_body=(
                f"Hi {first.strip() or co_name},\n\n"
                f"Studied {co_name}'s public workflows on {domain} and wrote up a short 1-page engineering "
                f"note on retry idempotency and observability edges I could help own right away. "
                f"Would you be open to a quick 15-min call next week to discuss an intern or scoped trial role?\n\n"
                f"Best,\n{profile.first_name if profile else 'Candidate'}"
            ),
        )

    payload = build_typst_payload(
        domain=domain,
        company_url=str((saved_row or {}).get("url") or f"https://{domain}"),
        company=company_obj,
        research=research_obj,
        profile=profile,
        mode=mode,
        theme=resolved_theme,
        human_note=human_note,
    )

    research_dir = settings.research_dir if settings.research_dir.is_absolute() else app_home() / settings.research_dir
    out_pdf = research_dir / "pdfs" / f"{domain}-{resolved_theme}.pdf"
    pdf_path, used_theme, compile_ms, _ = render_teardown_pdf(payload, out_pdf, theme=resolved_theme)
    db.save_artifact_metadata(domain, pdf_path=str(pdf_path), pdf_theme=used_theme)
    return pdf_path.read_bytes(), used_theme, compile_ms


def _resolve_static_site_asset(raw_path: str) -> Optional[tuple[Path, str]]:
    """Resolve a static asset inside `SITE_DIR` with strict path-traversal and MIME allowlisting."""
    decoded = unquote(raw_path)
    if "\\" in decoded or "\x00" in decoded:
        return None

    # Support legacy `/static/fonts/<name>` lookups alongside root `/fonts/<name>`
    if decoded.startswith("/static/fonts/"):
        decoded = "/fonts/" + decoded[len("/static/fonts/") :]

    segments = [seg for seg in decoded.split("/") if seg != ""]
    if len(segments) != 2 or any(seg in (".", "..") for seg in segments):
        return None

    subdir, filename = segments
    if subdir not in ALLOWED_STATIC_SUBDIRS:
        return None

    site_root = SITE_DIR.resolve()
    sub_root = (site_root / subdir).resolve()
    candidate = (sub_root / filename).resolve()

    try:
        candidate.relative_to(site_root)
        candidate.relative_to(sub_root)
    except ValueError:
        return None

    if not candidate.is_file() or candidate.is_symlink():
        return None

    if subdir == "fonts":
        mime = ALLOWED_FONT_FILES.get(filename)
        if not mime:
            return None
        return candidate, mime

    mime = STATIC_MIME_BY_SUFFIX.get(candidate.suffix.lower())
    if not mime:
        return None
    return candidate, mime


class StudioHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        *,
        settings: Settings,
        db: Database,
    ) -> None:
        if server_address[0] != "127.0.0.1":
            raise ValueError(f"Studio binds exclusively to 127.0.0.1 (got {server_address[0]!r})")
        super().__init__(server_address, handler_cls)
        self.settings = settings
        self.db = db
        self.csrf_token = secrets.token_urlsafe(32)
        self.bound_port = int(self.server_address[1])


class _StudioHandler(BaseHTTPRequestHandler):
    server: StudioHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # pragma: no cover - quiet local HTTP logs
        log.debug("studio: " + format, *args)

    def _allowed_hosts(self) -> set[str]:
        p = self.server.bound_port
        return {f"127.0.0.1:{p}", f"localhost:{p}", "127.0.0.1", "localhost"}

    def _allowed_origins(self) -> set[str]:
        p = self.server.bound_port
        return {f"http://127.0.0.1:{p}", f"http://localhost:{p}"}

    def _check_host_header(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if not host or host not in self._allowed_hosts():
            self._send_json(403, {"error": "Forbidden Host header (DNS rebinding guard)"})
            return False
        return True

    def _check_csrf_and_origin(self, body_dict: dict[str, Any]) -> bool:
        origin = (self.headers.get("Origin") or "").strip().lower().rstrip("/")
        if not origin or origin not in self._allowed_origins():
            self._send_json(403, {"error": "Forbidden or missing Origin header"})
            return False
        provided = (self.headers.get("X-CSRF-Token") or str(body_dict.get("csrf_token") or "")).strip()
        if not provided or not hmac.compare_digest(provided, self.server.csrf_token):
            self._send_json(403, {"error": "Invalid or missing CSRF token"})
            return False
        return True

    def _send_security_headers(self, nonce: str = "", *, cache_control: str = "no-store") -> None:
        script_policy = f"'self' 'nonce-{nonce}'" if nonce else "'self'"
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'none'; script-src {script_policy}; style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; img-src 'self' data:; connect-src 'self' https://ungh.cc https://img.shields.io https://api.github.com; frame-src 'self'; "
            "object-src 'self'; base-uri 'self'; form-action 'self'",
        )
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", cache_control)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if not self._check_host_header():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        route_views = {
            "/": "overview",
            "/index.html": "overview",
            "/overview": "overview",
            "/docs": "docs",
            "/docs.html": "docs",
        }
        is_docs_subpath = (
            path.startswith("/docs/")
            and len(path) > len("/docs/")
            and bool(re.fullmatch(r"/docs/[a-z0-9-]+/?", path.lower()))
        )
        if path in route_views or is_docs_subpath:
            default_view = "docs" if is_docs_subpath else route_views[path]
            requested_view = (qs.get("view") or [default_view])[0].strip().lower()
            if requested_view not in ALLOWED_VIEWS:
                requested_view = default_view
            prof = _load_optional_profile()
            companies = _collect_studio_companies(self.server.db, self.server.settings, prof)
            since_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
            drafts_today = self.server.db.drafts_created_since(since_24h)
            nonce = secrets.token_urlsafe(16)
            voice_lbl = "lowercase" if (prof and prof.effective_lowercase) else "natural"
            edu_warn = academic_email_advisory(prof.email) if (prof and prof.email) else ""
            doc = _render_studio_index_html(
                csrf_token=self.server.csrf_token,
                csp_nonce=nonce,
                companies=companies,
                drafts_today=drafts_today,
                max_daily=self.server.settings.max_drafts_per_day,
                voice_label=voice_lbl,
                edu_warning=edu_warn,
                initial_view=requested_view,
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(doc)))
            self._send_security_headers(nonce=nonce)
            self.end_headers()
            self.wfile.write(doc)
            return

        if path == "/api/companies":
            prof = _load_optional_profile()
            companies = _collect_studio_companies(self.server.db, self.server.settings, prof)
            self._send_json(200, {"companies": companies})
            return

        if path.startswith("/api/pdf/"):
            dom = unquote(path[len("/api/pdf/") :]).strip().lower()
            if not _SAFE_DOMAIN_RE.fullmatch(dom) or ".." in dom:
                self._send_json(400, {"error": "Invalid company domain"})
                return
            theme = (qs.get("theme") or ["stripe_rfc"])[0]
            try:
                prof = _load_optional_profile()
                pdf_bytes, _, _ = _ensure_company_pdf(dom, theme, self.server.db, self.server.settings, prof)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(500, {"error": f"PDF render failed: {exc}"})
                return

            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            disp = "attachment" if (qs.get("download") == ["1"]) else "inline"
            self.send_header("Content-Disposition", f'{disp}; filename="{dom}-teardown.pdf"')
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(pdf_bytes)
            return

        resolved_static = _resolve_static_site_asset(path)
        if resolved_static is not None:
            fpath, mime = resolved_static
            raw_asset = fpath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(raw_asset)))
            self._send_security_headers(cache_control="public, max-age=86400, immutable")
            self.end_headers()
            self.wfile.write(raw_asset)
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if not self._check_host_header():
            return
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return
        if length < 0 or length > MAX_POST_BYTES:
            self._send_json(413, {"error": "Request payload too large"})
            return

        raw_body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw_body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
        except Exception:
            self._send_json(400, {"error": "Invalid JSON payload"})
            return

        if not self._check_csrf_and_origin(data):
            return

        if parsed.path == "/api/draft/update":
            dom = str(data.get("domain") or "").strip().lower()
            if not _SAFE_DOMAIN_RE.fullmatch(dom):
                self._send_json(400, {"error": "Invalid domain"})
                return
            subj = str(data.get("subject") or "").strip()
            body = str(data.get("body") or "")
            note = str(data.get("note") or "").strip()
            theme = str(data.get("theme") or "stripe_rfc").strip()
            to_email = str(data.get("to_email") or "").strip()
            if to_email and not _EMAIL_ADDR_RE.fullmatch(to_email):
                self._send_json(400, {"error": "Invalid recipient email address"})
                return
            try:
                select_theme("check", dom, theme)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return

            saved_mode = "internship"
            with self.server.db._conn() as conn:
                row = conn.execute("SELECT playbook_mode FROM companies WHERE domain = ?", (dom,)).fetchone()
                if row and row["playbook_mode"]:
                    saved_mode = str(row["playbook_mode"])

            pr_url_for_lint = ""
            if saved_mode == "oss-first-pr":
                m_pr = re.search(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9]\d*", body)
                pr_url_for_lint = m_pr.group(0) if m_pr else "https://github.com/org/repo/pull/1"

            prof = _load_optional_profile()
            lint = validate_playbook_draft(
                subj,
                body,
                mode=saved_mode,
                pr_url=pr_url_for_lint,
                enforce_lowercase=prof.effective_lowercase if prof else False,
                max_words=145 if saved_mode == "oss-first-pr" else None,
            )
            if self.server.db.status_of(dom) is None:
                self.server.db.queue(dom, f"https://{dom}", "studio")
            if to_email:
                with self.server.db._conn() as conn:
                    conn.execute("UPDATE companies SET founder_email = ? WHERE domain = ?", (to_email.lower(), dom))
            self.server.db.save_artifact_metadata(
                dom,
                pdf_theme=theme,
                draft_subject=subj,
                draft_body=body,
                human_note=note,
            )
            self._send_json(
                200,
                {
                    "status": "saved",
                    "lint": lint,
                    "compose_url": build_gmail_compose_url(to_email, subj, body),
                },
            )
            return

        if parsed.path == "/api/render-pdf":
            dom = str(data.get("domain") or "").strip().lower()
            theme = str(data.get("theme") or "stripe_rfc").strip()
            if not _SAFE_DOMAIN_RE.fullmatch(dom):
                self._send_json(400, {"error": "Invalid domain"})
                return
            if "note" in data:
                self.server.db.save_artifact_metadata(dom, human_note=str(data.get("note") or "").strip())
            try:
                prof = _load_optional_profile()
                _, used_theme, compile_ms = _ensure_company_pdf(
                    dom, theme, self.server.db, self.server.settings, prof
                )
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "domain": dom, "theme": used_theme, "compile_ms": compile_ms})
            return

        if parsed.path == "/api/stage/update":
            dom = str(data.get("domain") or "").strip().lower()
            stage = str(data.get("stage") or "").strip().lower()
            if not _SAFE_DOMAIN_RE.fullmatch(dom):
                self._send_json(400, {"error": "Invalid domain"})
                return
            if stage not in ALLOWED_PIPELINE_STAGES:
                self._send_json(400, {"error": f"Invalid stage {stage!r}"})
                return
            if stage == "drafted":
                now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
                with self.server.db._conn() as conn:
                    cur = conn.execute(
                        "UPDATE companies SET stage = NULL, stage_source = 'manual', stage_at = ? "
                        "WHERE domain = ? AND status = 'drafted'",
                        (now_iso, dom),
                    )
                updated = cur.rowcount == 1
            else:
                updated = self.server.db.set_stage(dom, stage, "manual")
            if not updated:
                self._send_json(404, {"error": f"No drafted company found for {dom}"})
                return
            self._send_json(200, {"status": "ok", "domain": dom, "stage": stage})
            return

        if parsed.path == "/api/lint":
            raw_val = data.get("text", "")
            if raw_val is None:
                raw_text = ""
            elif isinstance(raw_val, str):
                raw_text = raw_val
            else:
                self._send_json(400, {"error": "Field 'text' must be a string"})
                return
            if len(raw_text) > 100_000:
                self._send_json(413, {"error": "Text exceeds 100 KB inspector limit"})
                return
            ctx = str(data.get("context") or "auto").strip().lower()
            if ctx not in ("auto", "short", "document"):
                self._send_json(400, {"error": "Invalid context; choose auto, short, or document"})
                return
            t0 = time.perf_counter()
            issues = detect_prose_issues(raw_text, context=ctx)  # type: ignore[arg-type]
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            words = len(raw_text.split()) if raw_text.strip() else 0
            serialized = [f.to_dict() for f in issues]
            self._send_json(
                200,
                {
                    "status": "ok",
                    "clean": len(issues) == 0,
                    "issue_count": len(issues),
                    "finding_count": len(issues),
                    "word_count": words,
                    "scan_ms": elapsed_ms,
                    "issues": serialized,
                    "findings": serialized,
                },
            )
            return

        self._send_json(404, {"error": "Not found"})


def create_studio_server(
    host: str = "127.0.0.1",
    port: int = 7842,
    *,
    settings: Optional[Settings] = None,
    db: Optional[Database] = None,
) -> StudioHTTPServer:
    """Create a loopback-bound `StudioHTTPServer` (`port=0` selects an ephemeral free port for tests)."""
    if host != "127.0.0.1":
        raise ValueError(f"Security violation: Studio binds exclusively to 127.0.0.1, never {host!r}.")
    cfg = settings or get_settings()
    database = db or Database(cfg.db_path)
    return StudioHTTPServer(("127.0.0.1", port), _StudioHandler, settings=cfg, db=database)
