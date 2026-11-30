"""warmknock CLI.

    warmknock init --github octocat
    warmknock init --resume cv.pdf --github octocat
    warmknock doctor
    warmknock research https://kestrel.dev --theme stripe_rfc
    warmknock tiny-fix https://kestrel.dev
    warmknock lint draft.txt
    warmknock target https://kestrel.dev --compose-only
    warmknock run --limit 5 --compose-only
    warmknock studio
    warmknock status
    warmknock prep kestrel.dev
    warmknock mark kestrel.dev interview
    warmknock export --csv tracker.csv

Drafts are only ever saved to Gmail Drafts or opened via 1-Click Gmail Web Compose; nothing is sent automatically.
"""

from __future__ import annotations

import csv as csv_mod
import json
import logging
import sqlite3
import sys
import tempfile
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.logging import RichHandler
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from warmknock import __version__
from warmknock.config import app_home, display_path, get_settings, resolve_home, write_private_text

if TYPE_CHECKING:
    from warmknock.briefs import ReplyBrief, Tools
    from warmknock.config import Settings
    from warmknock.db import Database
    from warmknock.followups import FollowUp
    from warmknock.intelligence.extractor import Extractor
    from warmknock.intelligence.scraper import Scraper
    from warmknock.pipeline import Pipeline, Result
    from warmknock.trace import Trace
    from warmknock.tracker import Change

_STAGE_NAMES: tuple[str, ...] = (
    "draft gone",
    "sent",
    "bounced",
    "replied",
    "interview",
    "offer",
    "closed",
)
_DEFAULT_STREAK_PIPELINE = "Internships & Outreach"

_PANEL_SETUP = "Setup & Diagnostics"
_PANEL_OUTREACH = "Research & Outreach"
_PANEL_TRACKING = "Tracking, Replies & CRM"

app = typer.Typer(
    add_completion=False,
    help=(
        "Warm, proof-first engineering briefs & draft-only startup outreach engine.\n\n"
        "First-time quickstart:\n"
        "  1. warmknock init --github <handle>        # or --resume cv.pdf\n"
        "  2. warmknock doctor                        # verify profile, key & Typst\n"
        "  3. warmknock research https://kestrel.dev  # PDF brief + Gmail Compose link"
    ),
)
console = Console()
_STYLE = {"drafted": "green", "skipped": "yellow", "duplicate": "dim", "error": "red"}


def _print_version(value: bool) -> None:
    if value:
        console.print(f"warmknock {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def _setup(
    ctx: typer.Context,
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Debug logging."),
    version: bool = typer.Option(
        False,
        "--version",
        callback=lambda v: _print_version(v),
        is_eager=True,
        help="Print the version and exit.",
    ),
) -> None:
    if ctx.invoked_subcommand is None:
        console.print(ctx.get_help())
        raise typer.Exit(0)
    if verbose:
        level = logging.DEBUG
    else:
        try:
            level = getattr(logging, str(get_settings().log_level).upper(), logging.INFO)
        except Exception:
            level = logging.INFO
    logging.basicConfig(level=level, format="%(message)s", handlers=[RichHandler(console=console, show_path=False)])
    for noisy in ("httpx", "httpcore", "googleapiclient", "urllib3", "anthropic", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


BRIEFS_OPTION = typer.Option(
    None,
    "--briefs",
    help="Also write each new reply's company brief here, one <domain>.md each, e.g. for a scheduler.",
)


def _load_settings_or_exit() -> Settings:
    try:
        return get_settings()
    except (ValidationError, OSError, ValueError) as exc:
        env_shown = display_path(app_home() / ".env")
        console.print(
            Panel(
                f"Could not load configuration from [bold]{escape(env_shown)}[/bold]:\n{escape(str(exc))}\n\n"
                f"Fix the invalid value in `{escape(env_shown)}` or run `warmknock doctor` to inspect your setup.",
                title="Configuration Error",
                border_style="red",
                expand=False,
            )
        )
        raise typer.Exit(1)


def _db() -> Database:
    from warmknock.db import Database

    settings = _load_settings_or_exit()
    try:
        return Database(settings.db_path)
    except (OSError, sqlite3.Error) as exc:
        shown_db = display_path(settings.db_path)
        console.print(
            f"[red]Database error at {escape(shown_db)}:[/red] {escape(str(exc))} "
            "(check folder permissions or set WARMKNOCK_HOME to a writable directory)."
        )
        raise typer.Exit(1)


def _env_template() -> Path:
    """.env.example: shipped inside the wheel, or at the repo root in a source checkout."""
    packaged = Path(__file__).resolve().parent / "templates" / "env.example"
    return packaged if packaged.is_file() else Path(__file__).resolve().parent.parent / ".env.example"


def _ensure_env_file() -> str:
    """Create <data folder>/.env from the template once; return a note for the user, or "" if it existed."""
    env_path = app_home() / ".env"
    template = _env_template()
    if env_path.exists() or not template.is_file():
        return ""
    try:
        write_private_text(env_path, template.read_text(encoding="utf-8"))
    except OSError:
        return ""
    shown = display_path(env_path)
    return f"Created {shown}: add GEMINI_API_KEY or ANTHROPIC_API_KEY there for LLM-backed commands."


def _render_friendly_setup_error(exc: Exception) -> None:
    from warmknock.profile import ProfileError, profile_path

    msg = str(exc)
    if isinstance(exc, ProfileError):
        shown_prof = display_path(profile_path())
        console.print(
            Panel(
                f"{escape(msg)}\n\n"
                "Create or refresh your profile (no LLM API key needed):\n"
                "  [bold cyan]warmknock init --github <handle>[/bold cyan]\n"
                "  [bold cyan]warmknock init --resume ~/Downloads/cv.pdf --github <handle>[/bold cyan]\n\n"
                f"Profile path: `{escape(shown_prof)}`",
                title="Profile Required",
                border_style="yellow",
                expand=False,
            )
        )
        return
    if "API_KEY is not set" in msg:
        _ensure_env_file()
        env_shown = display_path(app_home() / ".env")
        console.print(
            Panel(
                f"Standalone CLI drafting needs [bold]GEMINI_API_KEY[/bold] or [bold]ANTHROPIC_API_KEY[/bold] in `{escape(env_shown)}`.\n\n"
                "-> [bold cyan]Option 1 (No API key needed):[/bold cyan] Run WarmKnock inside Claude Code, Cursor, "
                "or Antigravity via the MCP server (`warmknock-mcp`).\n"
                "-> [bold green]Option 2 (Free Gemini Key):[/bold green] Get a free key at https://aistudio.google.com/apikey "
                f"and add it to `{escape(env_shown)}`:\n"
                f"   `echo 'GEMINI_API_KEY=your_key' >> {escape(env_shown)}`",
                title="Missing LLM API Key",
                border_style="yellow",
                expand=False,
            )
        )
        return
    if "credentials.json not found" in msg:
        try:
            creds_shown = display_path(get_settings().google_credentials_file)
        except Exception:
            creds_shown = display_path(app_home() / "credentials.json")
        console.print(
            Panel(
                f"Google Cloud OAuth (`{escape(creds_shown)}`) is optional!\n\n"
                "-> [bold green]Zero-OAuth Instant Path:[/bold green] Re-run with `--compose-only` or `--dry-run`, "
                "or use `warmknock research <url>` to get a 1-Click Gmail Web Compose link + local Typst PDF.\n"
                f"-> [bold cyan]Direct Gmail Drafts:[/bold cyan] Save a Desktop OAuth client JSON to `{escape(creds_shown)}`.",
                title="Gmail OAuth Not Configured (Zero-OAuth Available)",
                border_style="yellow",
                expand=False,
            )
        )
        return
    console.print(f"[red]Setup failed:[/red] {escape(msg)}")


def _pipeline(db: Database, dry_run: bool, **kwargs: Any) -> Pipeline:
    from warmknock.compose import academic_email_advisory
    from warmknock.pipeline import Pipeline

    settings = _load_settings_or_exit()
    settings_updates: dict[str, Any] = {}
    if kwargs.pop("gdoc", False):
        settings_updates["create_research_gdoc"] = True
    if scraper_prov := kwargs.pop("scraper_provider", None):
        settings_updates["scraper_provider"] = scraper_prov
    if search_prov := kwargs.pop("search_provider", None):
        settings_updates["search_provider"] = search_prov
    if settings_updates:
        settings = settings.model_copy(update=settings_updates)
    try:
        pipe = Pipeline(settings, db, dry_run=dry_run, **kwargs)
    except Exception as exc:
        _render_friendly_setup_error(exc)
        raise typer.Exit(1)
    if getattr(pipe.profile, "email", ""):
        edu_warn = academic_email_advisory(pipe.profile.email)
        if edu_warn:
            console.print(f"[yellow]⚠ {escape(edu_warn)}[/yellow]")
    return pipe


def _report(result: Result) -> None:
    style = _STYLE.get(result.outcome, "white")
    to = f" -> {result.to}" if result.to else ""
    console.print(f"[{style}]{result.outcome.upper():9}[/{style}] {result.domain}{to}  [dim]{result.detail}[/dim]")
    if getattr(result, "pdf_path", ""):
        theme_note = f" ({result.pdf_theme})" if getattr(result, "pdf_theme", "") else ""
        console.print(f"[green]PDF      [/green] {result.domain} -> {display_path(result.pdf_path)}{theme_note}")
    if result.research_doc_url:
        console.print(f"[cyan]GDOC     [/cyan] {result.domain} -> {result.research_doc_url}")
    elif result.research_local_path:
        console.print(f"[cyan]RESEARCH [/cyan] {result.domain} -> {display_path(result.research_local_path)}")
    if getattr(result, "send_window", "") and result.outcome == "drafted":
        console.print(f"[blue]TIMING   [/blue] {escape(result.send_window)}")
    if getattr(result, "compose_url", "") and (
        "dry run" in result.detail or "compose" in result.detail or result.outcome == "drafted"
    ):
        console.print(f"[dim]Gmail ↗  [/dim] {result.compose_url}")
    if result.draft and "dry run" in result.detail:
        console.print(Panel(result.draft.body, title=f"Subject: {result.draft.subject}", expand=False))
    if result.linkedin and result.outcome in ("drafted", "skipped") and "dry run" in result.detail:
        console.print(
            Panel(
                escape(result.linkedin.note),
                expand=False,
                title=f"LinkedIn note ({len(result.linkedin.note)} characters)",
            )
        )


def _summary(results: list[Result], dry_run: bool) -> dict[str, int]:
    counts = {k: sum(r.outcome == k for r in results) for k in ("drafted", "skipped", "error")}
    console.print(f"\nDone: {counts['drafted']} drafted, {counts['skipped']} skipped, {counts['error']} errors.")
    if dry_run:
        console.print("Dry run: nothing was saved to Gmail or the database.")
    elif counts["drafted"]:
        console.print("Review them in Gmail > Drafts (or open the 1-Click Compose links above). Nothing has been sent.")
    return counts


def _cost(input_tokens: int, output_tokens: int) -> str:
    s = _load_settings_or_exit()
    if not (s.llm_price_input_per_m or s.llm_price_output_per_m):
        return "-"
    return f"${(input_tokens * s.llm_price_input_per_m + output_tokens * s.llm_price_output_per_m) / 1e6:.4f}"


def _run_stats(traces: list[Trace]) -> None:
    if not traces:
        return
    tokens_in, tokens_out = sum(t.input_tokens for t in traces), sum(t.output_tokens for t in traces)
    seconds = sum(sum(t.ms.values()) for t in traces) / 1000
    console.print(
        f"[dim]{len(traces)} companies in {seconds:.0f}s ({seconds / len(traces):.1f}s each), "
        f"{tokens_in:,} tokens in / {tokens_out:,} out, cost {_cost(tokens_in, tokens_out)}[/dim]"
    )
    cut = [t.domain for t in traces if t.truncated]
    unseen = [t.domain for t in traces if t.founder_in_text is False]
    retried = [t.domain for t in traces if t.llm_calls > 1]
    for label, domains in (
        ("text cut at the length limit", cut),
        ("founder name not on the page", unseen),
        ("LLM output retried", retried),
    ):
        if domains:
            console.print(f"[dim]  {label}: {', '.join(domains)}[/dim]")


# ── Setup & Diagnostics ──────────────────────────────────────────────────────


@app.command(rich_help_panel=_PANEL_SETUP)
def init(
    resume: Optional[Path] = typer.Option(None, "--resume", "-r", help="Path to your resume PDF (extracts text + /Annots URIs)."),
    github: str = typer.Option("", "--github", "-g", help="Your GitHub username (verifies repos, READMEs & merged external PRs)."),
    email: str = typer.Option("", "--email", help="Candidate contact email override."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Where to write profile.json (default: ~/.warmknock/profile.json)."),
    voice: str = typer.Option("natural", "--voice", help="Voice style: natural (default) | lowercase."),
    yes: bool = typer.Option(False, "--yes", "-y", "--non-interactive", help="Overwrite non-interactively without prompting."),
) -> None:
    """Initialize a provenance-verified v2 profile.json from your PDF resume and/or GitHub handle."""
    from warmknock.onboarding import OnboardingError, init_profile_from_resume_and_github
    from warmknock.profile import ProfileError

    try:
        report = init_profile_from_resume_and_github(
            resume_pdf=resume,
            github_user=github,
            email_override=email,
            output_path=output,
            voice=voice,  # type: ignore[arg-type]
            backup_existing=not yes,
        )
    except (OnboardingError, ProfileError, ValueError, OSError) as exc:
        console.print(Panel(escape(str(exc)), title="Onboarding Check", border_style="red", expand=False))
        raise typer.Exit(1)

    p = report.profile
    shown_out = display_path(report.output_path)
    email_disp = f" <{p.email}>" if p.email else ""
    voice_disp = "Lowercase builder voice" if p.effective_lowercase else "Natural sentence case"
    excl_count = len(report.stripped_unverified_urls)

    lines = [
        f"[bold]Candidate[/bold]      {escape(p.name)}{escape(email_disp)}",
        f"[bold]Profile File[/bold]   {escape(shown_out)}",
        f"[bold]Voice & Cap[/bold]    {voice_disp} · <={p.touch1_max_words}w Touch #1 · 10 drafts/day cap",
        "",
        "[bold]Verified Proof Anchors (Provenance-Checked)[/bold]",
        f"  [bold green]✓[/bold green] {report.merged_external_prs} merged external PRs · {len(p.shipped_systems)} systems verified",
        f"  [bold green]✓[/bold green] {len(p.proof_metrics)} proof metrics grounded · {excl_count} unverified URL(s) excluded",
        "",
        "[bold]Top Shipped Systems[/bold]",
    ]
    for idx, sys_item in enumerate(p.shipped_systems[:4], 1):
        doms = ", ".join(sys_item.domains)
        lines.append(f"  {idx}. [bold]{escape(sys_item.name)}[/bold] [{escape(doms)}]: {escape(sys_item.summary[:80])}")

    lines.extend(
        [
            "",
            "[bold]Ready Capabilities[/bold]",
            "  [bold blue]●[/bold blue] Local Typst RFC PDF Engine   Ready (~80ms, 4 anti-fingerprint themes)",
            "  [bold blue]●[/bold blue] 1-Click Gmail Web Compose    Ready (Zero OAuth / Zero CASA required)",
            "  [bold blue]●[/bold blue] Agent Skill & MCP Server     Ready (Zero API key inside Claude Code / Cursor / Antigravity)",
        ]
    )

    if report.backed_up_to:
        console.print(f"[dim]Backed up previous profile -> {escape(display_path(report.backed_up_to))}[/dim]")
    if report.github_rate_limited:
        gh_flag = f" --github {github.strip().lstrip('@')}" if github.strip() else ""
        res_flag = f" --resume {display_path(resume)}" if resume else ""
        console.print(
            f"[yellow]GitHub API rate limit reached (unauthenticated). Saved profile to {escape(shown_out)} "
            f"from available signals; run `GITHUB_TOKEN=$(gh auth token) warmknock init{res_flag}{gh_flag} --yes` "
            "to enrich repository metrics.[/yellow]"
        )
    console.print(
        Panel(
            "\n".join(lines),
            title=f"WarmKnock Profile Verified ({escape(shown_out)})",
            border_style="bright_black",
            expand=False,
        )
    )
    if report.edu_email_warning:
        console.print(Panel(escape(report.edu_email_warning), title="Academic Address Safety Nudge", border_style="yellow", expand=False))
    if not p.email:
        console.print("[dim]Tip: pass --email you@domain.com if you want your contact address included in PDF headers.[/dim]")
    env_note = _ensure_env_file() if output is None else ""
    if env_note:
        console.print(f"[dim]{escape(env_note)}[/dim]")
    console.print("[dim]Next step -> warmknock doctor   (or: warmknock research https://kestrel.dev --theme stripe_rfc)[/dim]")


def _collect_doctor_checks() -> dict[str, Any]:
    from warmknock.db import Database
    from warmknock.outreach.gmail_client import token_can_read
    from warmknock.profile import ProfileError, load_profile, profile_path

    home_dir, home_reason = resolve_home()
    shown_home = display_path(home_dir)
    reason_labels = {
        "default": "default; override with $WARMKNOCK_HOME or a local profile.json",
        "$WARMKNOCK_HOME": "set via $WARMKNOCK_HOME",
        "profile.json in the current folder": "profile.json found in current folder",
    }
    reason_human = reason_labels.get(home_reason, home_reason)
    checks: list[dict[str, Any]] = []

    # 1. Data folder
    if home_dir.exists() and not home_dir.is_dir():
        checks.append(
            {
                "name": "Data folder",
                "status": "fail",
                "required": True,
                "detail": f"{shown_home} ({reason_human}) exists as a file, not a directory",
            }
        )
    else:
        checks.append(
            {
                "name": "Data folder",
                "status": "ok",
                "required": True,
                "detail": f"{shown_home} ({reason_human})",
            }
        )

    # Load settings safely (a broken .env must be reported cleanly, never crash doctor)
    settings = None
    settings_err = ""
    try:
        settings = get_settings()
    except (ValidationError, OSError, ValueError) as exc:
        settings_err = str(exc)

    # 2. profile.json validity (required)
    prof_file = profile_path()
    shown_prof = display_path(prof_file)
    if not prof_file.exists():
        checks.append(
            {
                "name": "Profile",
                "status": "fail",
                "required": True,
                "detail": f"{shown_prof} missing — run `warmknock init --github <handle>` (or `--resume cv.pdf`)",
            }
        )
    elif not prof_file.is_file():
        checks.append(
            {
                "name": "Profile",
                "status": "fail",
                "required": True,
                "detail": f"{shown_prof} is not a regular file",
            }
        )
    else:
        try:
            prof = load_profile(prof_file)
            email_note = f" <{prof.email}>" if prof.email else ""
            checks.append(
                {
                    "name": "Profile",
                    "status": "ok",
                    "required": True,
                    "detail": (
                        f"{shown_prof} — {prof.name}{email_note} "
                        f"({len(prof.shipped_systems)} systems, voice={prof.voice})"
                    ),
                }
            )
        except (ProfileError, OSError) as exc:
            checks.append(
                {
                    "name": "Profile",
                    "status": "fail",
                    "required": True,
                    "detail": f"{shown_prof} invalid — {exc}",
                }
            )

    # 3. LLM provider key (required for standalone CLI drafting)
    env_file = home_dir / ".env"
    shown_env = display_path(env_file)
    if settings is None:
        checks.append(
            {
                "name": "LLM API key",
                "status": "fail",
                "required": True,
                "detail": f"invalid configuration in {shown_env}: {settings_err}",
            }
        )
    else:
        provider = getattr(settings, "llm_provider", "gemini")
        if provider == "anthropic":
            key_name = "ANTHROPIC_API_KEY"
            key_val = getattr(settings, "anthropic_api_key", "")
            model_name = getattr(settings, "anthropic_model", "")
        else:
            key_name = "GEMINI_API_KEY"
            key_val = getattr(settings, "gemini_api_key", "")
            model_name = getattr(settings, "gemini_model", "")
        if key_val and key_val.strip():
            checks.append(
                {
                    "name": "LLM API key",
                    "status": "ok",
                    "required": True,
                    "detail": f"{key_name} present (provider={provider}, model={model_name})",
                }
            )
        else:
            checks.append(
                {
                    "name": "LLM API key",
                    "status": "fail",
                    "required": True,
                    "detail": (
                        f"{key_name} missing — set it in {shown_env} for CLI drafting "
                        "(MCP mode `warmknock-mcp` needs no API key)"
                    ),
                }
            )

    # 4. Typst compiler availability (required)
    try:
        import typst

        from warmknock.pdf_renderer import THEMES, THEMES_DIR

        missing_themes = [t for t in THEMES if not (THEMES_DIR / f"{t}.typ").is_file()]
        if missing_themes:
            raise RuntimeError(f"missing theme template(s): {', '.join(missing_themes)}")
        with tempfile.TemporaryDirectory(prefix="warmknock_doc_check_") as tmp_dir:
            probe_typ = Path(tmp_dir) / "probe.typ"
            probe_typ.write_text("#set page(width: 120pt, height: 60pt)\nok\n", encoding="utf-8")
            compiled = typst.compile(input=str(probe_typ), output=None, root=tmp_dir, format="pdf")
        if not isinstance(compiled, (bytes, bytearray)) or not bytes(compiled).startswith(b"%PDF-"):
            raise RuntimeError("typst.compile did not return valid PDF bytes")
        typst_ver = getattr(typst, "__version__", "").strip()
        ver_str = f" {typst_ver}" if typst_ver else ""
        checks.append(
            {
                "name": "Typst compiler",
                "status": "ok",
                "required": True,
                "detail": f"typst{ver_str} ready ({len(THEMES)} built-in themes)",
            }
        )
    except Exception as exc:
        checks.append(
            {
                "name": "Typst compiler",
                "status": "fail",
                "required": True,
                "detail": f"unavailable — {exc}",
            }
        )

    # 5. Writable database (required)
    db_file = getattr(settings, "db_path", home_dir / "outreach.db") if settings is not None else (home_dir / "outreach.db")
    shown_db = display_path(db_file)
    try:
        if db_file.exists():
            if not db_file.is_file():
                raise OSError(f"{shown_db} is not a regular file")
            db = Database(db_file)
            with db._conn() as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("ROLLBACK")
            total = db.stats()["total"]
            checks.append(
                {
                    "name": "Database",
                    "status": "ok",
                    "required": True,
                    "detail": f"{shown_db} (writable, {total} compan{'y' if total == 1 else 'ies'} tracked)",
                }
            )
        else:
            anc = db_file.parent
            while not anc.exists():
                if anc.parent == anc:
                    break
                anc = anc.parent
            if anc.exists() and not anc.is_dir():
                raise OSError(f"{display_path(anc)} exists as a file, not a directory")
            with tempfile.NamedTemporaryFile(prefix=".warmknock-probe-", dir=anc, delete=True) as fh:
                fh.write(b"ok")
                fh.flush()
            checks.append(
                {
                    "name": "Database",
                    "status": "ok",
                    "required": True,
                    "detail": f"{shown_db} (writable; created on first run)",
                }
            )
    except (OSError, sqlite3.Error) as exc:
        checks.append(
            {
                "name": "Database",
                "status": "fail",
                "required": True,
                "detail": f"{shown_db} not writable — {exc}",
            }
        )

    # 6. Optional Google OAuth files (optional)
    creds_file = (
        getattr(settings, "google_credentials_file", home_dir / "credentials.json")
        if settings is not None
        else (home_dir / "credentials.json")
    )
    tok_file = (
        getattr(settings, "google_token_file", home_dir / "token.json")
        if settings is not None
        else (home_dir / "token.json")
    )
    shown_creds = display_path(creds_file)
    shown_tok = display_path(tok_file)
    if not creds_file.is_file() and not tok_file.is_file():
        checks.append(
            {
                "name": "Google OAuth",
                "status": "optional",
                "required": False,
                "detail": f"not configured ({shown_creds}) — optional; 1-Click Gmail Web Compose works without OAuth",
            }
        )
    else:
        oauth_parts: list[str] = []
        oauth_status = "ok"
        if creds_file.is_file():
            try:
                json.loads(creds_file.read_text(encoding="utf-8"))
                oauth_parts.append(f"{shown_creds} present")
            except (OSError, ValueError):
                oauth_status = "warn"
                oauth_parts.append(f"{shown_creds} invalid JSON")
        else:
            oauth_parts.append(f"{shown_creds} missing")
        if tok_file.is_file():
            try:
                json.loads(tok_file.read_text(encoding="utf-8"))
                scope_label = "compose + read" if token_can_read(tok_file) else "compose-only"
                oauth_parts.append(f"{shown_tok} ({scope_label})")
            except (OSError, ValueError):
                oauth_status = "warn"
                oauth_parts.append(f"{shown_tok} invalid JSON")
        else:
            oauth_parts.append(f"{shown_tok} not authorized yet")
        checks.append(
            {
                "name": "Google OAuth",
                "status": oauth_status,
                "required": False,
                "detail": "; ".join(oauth_parts),
            }
        )

    failed_required = sum(1 for c in checks if c["required"] and c["status"] != "ok")
    return {
        "ok": failed_required == 0,
        "version": __version__,
        "data_dir": str(home_dir),
        "data_dir_display": shown_home,
        "data_dir_reason": home_reason,
        "failed_required": failed_required,
        "checks": checks,
    }


@app.command(rich_help_panel=_PANEL_SETUP)
def doctor(
    as_json: bool = typer.Option(False, "--json", help="Print structured JSON diagnostic output."),
) -> None:
    """Check your data folder, profile.json, LLM key, Typst compiler, database, and optional Google OAuth files."""
    report = _collect_doctor_checks()
    if as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
        if not report["ok"]:
            raise typer.Exit(1)
        return

    badges = {
        "ok": r"[bold green]\[OK]  [/bold green]",
        "fail": r"[bold red]\[FAIL][/bold red]",
        "optional": r"[dim]\[OPT] [/dim]",
        "warn": r"[bold yellow]\[WARN][/bold yellow]",
    }
    console.print(f"[bold]WarmKnock Doctor[/bold] [dim](v{__version__})[/dim]")
    for item in report["checks"]:
        badge = badges.get(item["status"], r"\[INFO]")
        name_col = f"{item['name']:15}"
        console.print(f"  {badge} {name_col} {escape(item['detail'])}")

    if report["ok"]:
        console.print("\n[green]All required checks passed.[/green]")
        return

    n_fail = report["failed_required"]
    console.print(
        f"\n[red]{n_fail} required check{'s' if n_fail != 1 else ''} failed.[/red] "
        r"Address the \[FAIL] items above and re-run `warmknock doctor`."
    )
    raise typer.Exit(1)


# ── Research & Outreach ──────────────────────────────────────────────────────


@app.command(rich_help_panel=_PANEL_OUTREACH)
def research(
    url: str = typer.Argument(..., help="Startup website to research, render local Typst PDF, and draft for."),
    mode: str = typer.Option("internship", "--mode", help="Playbook: internship | freelance-audit | oss-first-pr | hackathon-sponsor"),
    pr_url: str = typer.Option("", "--pr-url", help="Required GitHub PR URL when --mode oss-first-pr is used."),
    theme: str = typer.Option("auto", "--theme", help="Typst PDF theme: auto | stripe_rfc | linear_minimal | academic_systems | arch_matrix"),
    gdoc: bool = typer.Option(False, "--gdoc", help="Also create a styled Google Doc via gdocs CLI / Docs API."),
    lowercase: bool = typer.Option(False, "--lowercase", help="Opt into lowercase founder-peer voice for this run."),
    scraper: Optional[str] = typer.Option(None, "--scraper", help="Subpage scraper: http | firecrawl | jina"),
    search: Optional[str] = typer.Option(None, "--search", help="Signal search: default | hn | tavily | serpapi"),
    note: str = typer.Option("", "--note", "-m", help="1-line observation from trying their product/repo."),
    attach_pdf: bool = typer.Option(False, "--attach-pdf", help="Phrase email for direct PDF attachment."),
    open_compose: bool = typer.Option(False, "--open-compose", help="Open the 1-Click Gmail Web Compose URL in your browser."),
) -> None:
    """Inspect a startup's public signals, compile an ~80ms local Typst PDF, and stage a plain-text draft + Gmail Compose link."""
    from warmknock.compose import build_gmail_compose_url, recommend_send_window
    from warmknock.intelligence.extractor import ExtractionError
    from warmknock.intelligence.scraper import ScrapeError
    from warmknock.pdf_renderer import select_theme
    from warmknock.playbooks import PlaybookGateError, enforce_playbook_gate
    from warmknock.providers import validate_scraper_provider, validate_search_provider

    try:
        select_theme("check", "check", theme)
        enforce_playbook_gate(mode, pr_url)
        clean_scraper = validate_scraper_provider(scraper) if scraper is not None else None
        clean_search = validate_search_provider(search) if search is not None else None
    except (PlaybookGateError, ValueError) as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(2)
    res_kw: dict[str, Any] = {"include_large": True, "gdoc": gdoc}
    if lowercase:
        res_kw["lowercase"] = True
    if clean_scraper is not None:
        res_kw["scraper_provider"] = clean_scraper
    if clean_search is not None:
        res_kw["search_provider"] = clean_search
    pipe = _pipeline(_db(), dry_run=True, **res_kw)
    if not note and sys.stdin.isatty():
        try:
            note = input("What caught your eye on their site/repo? (1 line boosts replies 2x, Enter to auto-harvest): ").strip()
        except EOFError:
            note = ""
    try:
        domain, company, dossier, doc_res, draft = pipe.research_company(
            url,
            theme=theme,
            mode=mode,
            pr_url=pr_url,
            human_note=note,
            attach_pdf=attach_pdf,
        )
    except (ValueError, ScrapeError, ExtractionError, OSError) as exc:
        console.print(f"[red]Research failed:[/red] {escape(str(exc))}")
        raise typer.Exit(1)

    settings = _load_settings_or_exit()
    to_email = getattr(pipe, "_last_research_email", "")
    console.print(
        f"[green]RESEARCH [/green] {escape(company.company_name)} ({domain})  "
        f"[dim]archetype={dossier.email_format_archetype}[/dim]"
    )
    if to_email:
        console.print(f"[green]TO       [/green] {escape(to_email)}")
    if doc_res.pdf_path:
        console.print(
            f"[green]PDF      [/green] {escape(display_path(doc_res.pdf_path))}  "
            f"[dim](theme={doc_res.theme_used or theme}, compiled in {doc_res.compile_ms}ms)[/dim]"
        )
    if doc_res.gdoc_url:
        console.print(f"[cyan]GDOC     [/cyan] {doc_res.gdoc_url}")
    console.print(f"[dim]Markdown [/dim] {escape(display_path(doc_res.local_path))}")
    if doc_res.error and (gdoc or settings.create_research_gdoc):
        console.print(f"[yellow]GDoc warning:[/yellow] {escape(doc_res.error)}")

    compose_url = build_gmail_compose_url(to_email, draft.subject, draft.body)
    window = recommend_send_window(settings.prefer_regions, domain)
    console.print(f"[blue]TIMING   [/blue] {escape(window.summary)}")
    console.print(f"[cyan]GMAIL ↗  [/cyan] {compose_url}")
    console.print(Panel(escape(draft.body), title=escape(f"Subject: {draft.subject}"), expand=False))
    if open_compose:
        webbrowser.open(compose_url)


@app.command("tiny-fix", rich_help_panel=_PANEL_OUTREACH)
def tiny_fix(
    target: str = typer.Argument(..., help="Startup URL (https://acme.dev) or GitHub owner/repo."),
    output_dir: Optional[Path] = typer.Option(
        None,
        "--output-dir",
        help="Directory where PATCH_BRIEF.md is written (default: ~/.warmknock/fixes).",
    ),
    max_links: int = typer.Option(20, "--max-links", min=1, max=50, help="Maximum /docs & README links to probe."),
) -> None:
    """Scan unclaimed 0-PR GitHub issues, broken /docs 404 links, and stale README pins -> PATCH_BRIEF.md."""
    import httpx

    from warmknock.profile import ProfileError, load_profile, profile_path
    from warmknock.tiny_fix import scan_tiny_fixes

    settings = _load_settings_or_exit()
    prof = None
    if profile_path().is_file():
        try:
            prof = load_profile(profile_path())
        except ProfileError:
            prof = None
    try:
        report = scan_tiny_fixes(
            target,
            settings=settings,
            profile=prof,
            write_brief=True,
            output_root=output_dir,
            max_links=max_links,
        )
    except ValueError as exc:
        console.print(f"[red]Tiny-fix scan failed:[/red] {escape(str(exc))}")
        raise typer.Exit(2)
    except (httpx.HTTPError, OSError) as exc:
        console.print(f"[red]Tiny-fix scan failed:[/red] {escape(str(exc))}")
        raise typer.Exit(1)

    console.print(
        f"[green]TINY-FIX [/green] {escape(report.domain or report.target)}  "
        f"[dim](github={escape(report.github_owner or 'n/a')}, found={len(report.candidates)})[/dim]"
    )
    for idx, c in enumerate(report.candidates, 1):
        console.print(f"  {idx}. [bold cyan][{c.kind}][/bold cyan] {escape(c.title)}  [dim]{c.url}[/dim]")
    if report.patch_brief_path:
        console.print(f"[dim]Brief    [/dim] {escape(display_path(report.patch_brief_path))} (local only; never auto-opens PRs)")


@app.command("lint", rich_help_panel=_PANEL_OUTREACH)
def lint_cmd(
    path_or_text: str = typer.Argument(..., help="File path or inline draft text to check for prose and formatting issues."),
    context: str = typer.Option("auto", "--context", "-c", help="Scan context: auto | short | document"),
    as_json: bool = typer.Option(False, "--json", help="Print structured JSON lint warnings."),
) -> None:
    """Check outreach drafts or markdown docs for filler phrases, weak verbs, and formatting clutter."""
    from warmknock.prose_lint import detect_prose_issues, format_prose_report

    clean_ctx = (context or "auto").strip().lower()
    if clean_ctx not in ("auto", "short", "document"):
        console.print(f"[red]Invalid --context {context!r}. Choose 'auto', 'short', or 'document'.[/red]")
        raise typer.Exit(2)

    text = path_or_text
    source_label = "<inline>"
    if len(path_or_text) <= 1024 and "\n" not in path_or_text and "\x00" not in path_or_text:
        try:
            cand = Path(path_or_text)
            if cand.is_file():
                if cand.stat().st_size > 2_097_152:
                    console.print("[red]File exceeds 2 MB scan limit.[/red]")
                    raise typer.Exit(2)
                text = cand.read_text(encoding="utf-8", errors="replace")
                source_label = str(cand)
        except OSError:
            pass

    issues = detect_prose_issues(text, context=clean_ctx)  # type: ignore[arg-type]
    if as_json:
        serialized = [f.to_dict() for f in issues]
        payload = {
            "source": source_label,
            "clean": len(issues) == 0,
            "issue_count": len(issues),
            "finding_count": len(issues),
            "issues": serialized,
            "findings": serialized,
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    elif not issues:
        console.print(f"[green]CLEAN[/green] ({escape(source_label)}): 0 lint warnings.")
    else:
        console.print(escape(format_prose_report(issues)))

    if issues:
        raise typer.Exit(1)


@app.command(rich_help_panel=_PANEL_OUTREACH)
def target(
    url: str = typer.Argument(..., help="Startup website, e.g. https://kestrel.dev"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the draft; skip Gmail and the database."),
    force: bool = typer.Option(False, "--force", help="Retry a company previously skipped."),
    include_large: bool = typer.Option(False, "--include-large", help="Process growth/large companies instead of skipping them."),
    mode: str = typer.Option("internship", "--mode", help="Playbook: internship | freelance-audit | oss-first-pr | hackathon-sponsor"),
    pr_url: str = typer.Option("", "--pr-url", help="Required GitHub PR URL when --mode oss-first-pr is used."),
    theme: str = typer.Option("auto", "--theme", help="Typst PDF theme: auto | stripe_rfc | linear_minimal | academic_systems | arch_matrix"),
    attach_pdf: bool = typer.Option(False, "--attach-pdf", help="Attach compiled Typst PDF via MIME multipart/mixed."),
    compose_only: bool = typer.Option(False, "--compose-only", help="Zero-OAuth mode: emit 1-Click Gmail Web Compose URL without credentials.json."),
    lowercase: bool = typer.Option(False, "--lowercase", help="Opt into lowercase founder-peer voice for this run."),
    scraper: Optional[str] = typer.Option(None, "--scraper", help="Subpage scraper: http | firecrawl | jina"),
    search: Optional[str] = typer.Option(None, "--search", help="Signal search: default | hn | tavily | serpapi"),
    note: str = typer.Option("", "--note", "-m", help="1-line observation from trying their product/repo."),
) -> None:
    """Run the full pipeline for one specific startup."""
    from warmknock.pdf_renderer import select_theme
    from warmknock.playbooks import PlaybookGateError, enforce_playbook_gate
    from warmknock.providers import validate_scraper_provider, validate_search_provider

    try:
        select_theme("check", "check", theme)
        enforce_playbook_gate(mode, pr_url)
        clean_scraper = validate_scraper_provider(scraper) if scraper is not None else None
        clean_search = validate_search_provider(search) if search is not None else None
    except (PlaybookGateError, ValueError) as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(2)
    extra_kw: dict[str, Any] = {"include_large": include_large}
    if mode != "internship":
        extra_kw["mode"] = mode
    if pr_url:
        extra_kw["pr_url"] = pr_url
    if theme != "auto":
        extra_kw["theme"] = theme
    if attach_pdf:
        extra_kw["attach_pdf"] = True
    if compose_only:
        extra_kw["compose_only"] = True
    if lowercase:
        extra_kw["lowercase"] = True
    if clean_scraper is not None:
        extra_kw["scraper_provider"] = clean_scraper
    if clean_search is not None:
        extra_kw["search_provider"] = clean_search
    if note:
        extra_kw["human_note"] = note
    pipe = _pipeline(_db(), dry_run, **extra_kw)
    if not note and sys.stdin.isatty():
        try:
            note = input("What caught your eye on their site/repo? (1 line boosts replies 2x, Enter to auto-harvest): ").strip()
        except EOFError:
            note = ""
        if note:
            pipe.human_note = note
    result = pipe.process(url, "manual", force=force)
    _report(result)
    if result.outcome == "error":
        raise typer.Exit(1)


@app.command("add-target", rich_help_panel=_PANEL_OUTREACH)
def add_target(
    urls: Optional[list[str]] = typer.Argument(None, help="One or more startup URLs or domains."),
    csv: Optional[Path] = typer.Option(None, "--csv", "-c", help="Import URLs from a CSV file with a url or website column."),
) -> None:
    """Queue URLs/domains; the next `run` processes them before any sourced leads."""
    from warmknock.utils import domain_of, normalize_url

    if not urls and not csv:
        console.print("[red]Provide at least one URL or specify a CSV file with --csv.[/red]")
        raise typer.Exit(2)

    db = _db()
    queued = 0
    already_tracked = 0
    invalid = 0

    def _enqueue(raw: str, prefix: str = "") -> None:
        nonlocal queued, already_tracked, invalid
        raw = raw.strip()
        if not raw:
            if prefix:
                console.print(f"[yellow]{prefix}empty URL, skipping[/yellow]")
            else:
                console.print("[red]Empty URL provided[/red]")
            invalid += 1
            return
        try:
            url = normalize_url(raw)
        except ValueError as exc:
            console.print(f"[red]{prefix}{exc}[/red]")
            invalid += 1
            return
        domain = domain_of(url)
        if db.queue(domain, url, "manual"):
            queued += 1
            console.print(f"[green]queued[/green]  {domain}")
        else:
            already_tracked += 1
            console.print(f"[yellow]already tracked[/yellow]  {domain} ({db.status_of(domain)})")

    if csv is not None:
        if not csv.is_file():
            console.print(f"[red]File not found: {escape(display_path(csv))}[/red]")
            raise typer.Exit(1)
        with csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv_mod.DictReader(f)
            if not reader.fieldnames:
                console.print(f"[red]Empty CSV file: {escape(display_path(csv))}[/red]")
                raise typer.Exit(1)
            url_col = None
            for candidate in ("url", "website"):
                for col in reader.fieldnames:
                    if col and col.strip().lower() == candidate:
                        url_col = col
                        break
                if url_col:
                    break
            if not url_col:
                console.print(f"[red]No 'url' or 'website' column found in {escape(display_path(csv))}[/red]")
                raise typer.Exit(1)
            for row in reader:
                _enqueue(row.get(url_col) or "", prefix=f"Row {reader.line_num}: ")

    if urls:
        for raw in urls:
            _enqueue(raw)

    console.print(f"\nDone: {queued} queued, {already_tracked} already tracked, {invalid} invalid.")


@app.command(rich_help_panel=_PANEL_OUTREACH)
def run(
    limit: int = typer.Option(5, "--limit", "-n", min=1, help="Stop after this many drafts."),
    source: str = typer.Option("all", "--source", "-s", help="all | yc | launchhn | hn | producthunt"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print drafts; skip Gmail and don't touch the database."),
    include_large: bool = typer.Option(False, "--include-large", help="Process growth/large companies instead of skipping them."),
    mode: str = typer.Option("internship", "--mode", help="Playbook: internship | freelance-audit | oss-first-pr | hackathon-sponsor"),
    pr_url: str = typer.Option("", "--pr-url", help="Required GitHub PR URL when --mode oss-first-pr is used."),
    theme: str = typer.Option("auto", "--theme", help="Typst PDF theme: auto | stripe_rfc | linear_minimal | academic_systems | arch_matrix"),
    attach_pdf: bool = typer.Option(False, "--attach-pdf", help="Attach compiled Typst PDF directly via MIME multipart/mixed."),
    compose_only: bool = typer.Option(False, "--compose-only", help="Zero-OAuth mode: stage locally & emit 1-Click Gmail Web Compose links."),
    lowercase: bool = typer.Option(False, "--lowercase", help="Opt into lowercase founder-peer voice for this run."),
    scraper: Optional[str] = typer.Option(None, "--scraper", help="Subpage scraper: http | firecrawl | jina"),
    search: Optional[str] = typer.Option(None, "--search", help="Signal search: default | hn | tavily | serpapi"),
    note: str = typer.Option("", "--note", "-m", help="Optional 1-line human observation anchor."),
    digest: Optional[Path] = typer.Option(None, "--digest", help="Also write a short Markdown summary here."),
    briefs: Optional[Path] = BRIEFS_OPTION,
) -> None:
    """Fetch new leads, enrich them, compile Typst teardown PDFs, and save drafts."""
    from warmknock.digest import build_digest
    from warmknock.notify import build_summary, send_summary
    from warmknock.pdf_renderer import select_theme
    from warmknock.playbooks import PlaybookGateError, enforce_playbook_gate
    from warmknock.providers import validate_scraper_provider, validate_search_provider

    try:
        select_theme("check", "check", theme)
        enforce_playbook_gate(mode, pr_url)
        clean_scraper = validate_scraper_provider(scraper) if scraper is not None else None
        clean_search = validate_search_provider(search) if search is not None else None
    except (PlaybookGateError, ValueError) as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(2)
    extra_kw: dict[str, Any] = {"include_large": include_large}
    if mode != "internship":
        extra_kw["mode"] = mode
    if pr_url:
        extra_kw["pr_url"] = pr_url
    if theme != "auto":
        extra_kw["theme"] = theme
    if attach_pdf:
        extra_kw["attach_pdf"] = True
    if compose_only:
        extra_kw["compose_only"] = True
    if lowercase:
        extra_kw["lowercase"] = True
    if clean_scraper is not None:
        extra_kw["scraper_provider"] = clean_scraper
    if clean_search is not None:
        extra_kw["search_provider"] = clean_search
    if note:
        extra_kw["human_note"] = note
    pipe = _pipeline(_db(), dry_run, **extra_kw)
    try:
        results = pipe.run(limit, source, on_result=_report)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(2)
    alerts = pipe.job_alerts()
    if alerts:
        console.print(f"\n[bold]{len(alerts)} new from your job alerts[/bold] (apply yourself; no draft is made)")
        for a in alerts:
            console.print(f"  {a.company}: {a.role}{', ' + a.location if a.location else ''}  [dim]{a.apply_url}[/dim]")
    if not dry_run and not compose_only:
        _print_changes(pipe.track())
        _reply_alerts(pipe.db, lambda: (pipe.scraper, pipe.extractor), lambda: pipe.profile, briefs)
        _print_followups(pipe.follow_up())
    if digest is not None:
        digest.parent.mkdir(parents=True, exist_ok=True)
        digest.write_text(build_digest(results, dry_run=dry_run, alerts=alerts), encoding="utf-8")
    counts = _summary(results, dry_run)
    if not dry_run:
        send_summary(build_summary(results, len(alerts)), _load_settings_or_exit())
    _run_stats(pipe.traces)
    if counts["error"] and not counts["drafted"]:
        raise typer.Exit(1)


@app.command(rich_help_panel=_PANEL_OUTREACH)
def studio(
    port: int = typer.Option(7842, "--port", min=1024, max=65535, help="Localhost port (binds strictly to 127.0.0.1)."),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not auto-open browser tab on startup."),
) -> None:
    """Launch the localhost 3-pane triage Studio at http://127.0.0.1:7842 (CSRF-guarded, Draft-Only)."""
    from warmknock.profile import profile_path
    from warmknock.studio import create_studio_server

    settings = _load_settings_or_exit()
    db = _db()
    try:
        server = create_studio_server("127.0.0.1", port, settings=settings, db=db)
    except (OSError, ValueError) as exc:
        console.print(
            f"[red]Could not start Studio on 127.0.0.1:{port}:[/red] {escape(str(exc))} "
            "(try `warmknock studio --port 7843`)."
        )
        raise typer.Exit(1)
    url = f"http://127.0.0.1:{server.bound_port}"
    console.print(
        f"[bold yellow]●[/bold yellow] WarmKnock Studio running at [bold cyan]{url}[/bold cyan] "
        "[dim](Draft-Only · press Ctrl+C to stop)[/dim]"
    )
    if not profile_path().is_file():
        console.print(
            f"[dim]Tip: no {escape(display_path(profile_path()))} yet — run `warmknock init --github <handle>` "
            "to personalize PDFs with your own repos.[/dim]"
        )
    if not no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("\n[dim]Studio stopped.[/dim]")
    finally:
        server.server_close()


# ── Tracking, Replies & CRM ──────────────────────────────────────────────────


def _brief_tools() -> tuple[Scraper, Extractor]:
    from warmknock.intelligence.extractor import Extractor
    from warmknock.intelligence.scraper import Scraper

    settings = _load_settings_or_exit()
    return Scraper(settings), Extractor(settings)


def _send_alert(b: ReplyBrief) -> bool:
    from warmknock.notify import configured, send_summary

    console.print(Panel(escape(b.text()), title=escape(b.title), expand=False))
    settings = _load_settings_or_exit()
    return bool(send_summary(b.text(), settings)) or not configured(settings)


def _reply_alerts(db: Database, tools: Tools, profile: Any, folder: Optional[Path]) -> list[ReplyBrief]:
    from warmknock.briefs import deliver_replies

    return deliver_replies(db, tools, profile, folder, _send_alert)


def _print_changes(changes: list[Change]) -> None:
    if changes:
        console.print(f"\n[bold]Tracker[/bold]: {len(changes)} update{'s' if len(changes) != 1 else ''}")
        for c in changes:
            console.print(f"  {escape(c.company)}: [bold]{c.stage}[/bold] [dim]({c.at[:10]})[/dim]")


def _print_followups(done: list[FollowUp], dry_run: bool = False) -> None:
    if not done:
        return
    verb = "would be drafted" if dry_run else "drafted (review them in Gmail > Drafts)"
    console.print(
        f"\n[bold]{len(done)} follow-up{'s' if len(done) != 1 else ''}[/bold] {verb}: "
        + ", ".join(escape(f.company) for f in done)
    )
    if dry_run:
        for f in done:
            console.print(Panel(escape(f.draft.body), title=escape(f"Subject: {f.draft.subject}"), expand=False))


@app.command(rich_help_panel=_PANEL_TRACKING)
def status(events: int = typer.Option(10, "--events", "-e", help="How many recent log events to show.")) -> None:
    """Show totals, the tracker, recent drafts, job alerts, recent runs and the event log."""
    from warmknock.db import STAGES
    from warmknock.profile import profile_path
    from warmknock.utils import linkedin_people_search

    db = _db()
    s = db.stats()
    console.print(
        f"Companies tracked: [bold]{s['total']}[/bold]   Drafts created: [green]{s['drafted']}[/green]   "
        f"Skipped: [yellow]{s['skipped']}[/yellow]   Queued: {s['queued']}"
    )
    if s["total"] == 0 and not profile_path().is_file():
        console.print(
            f"[dim]No profile at {escape(display_path(profile_path()))} yet — start with `warmknock init --github <handle>`.[/dim]"
        )
    stages = db.stage_counts()
    if set(stages) - {"drafted"}:
        console.print("Tracker: " + "   ".join(f"{k}: {stages[k]}" for k in ("drafted", *STAGES) if stages.get(k)))
        moving = db.tracked(("replied", "interview", "offer", "bounced"), 10)
        if moving:
            table = Table(title="Replies and next steps")
            for col in ("Company", "Stage", "Since", "Address"):
                table.add_column(col)
            for r in moving:
                table.add_row(
                    escape(r["company_name"] or r["domain"]),
                    r["stage"],
                    (r["stage_at"] or "")[:10],
                    escape(r["founder_email"] or "-"),
                )
            console.print(table)
    recent = db.recent_companies(10)
    if recent:
        has_gdoc = any(r["research_doc_url"] for r in recent if "research_doc_url" in r.keys())
        table = Table(title="Recent companies")
        cols = ("Domain", "Status", "Founder email", "Email source", "Reason") + (("Research GDoc",) if has_gdoc else ())
        for col in cols:
            table.add_column(col)
        for r in recent:
            row = (r["domain"], r["status"], r["founder_email"] or "-", r["email_source"] or "-", r["reason"] or "")
            if has_gdoc:
                row = row + (r["research_doc_url"] or "-",)
            table.add_row(*row)
        console.print(table)
    runs = db.recent_runs(5)
    if runs:
        table = Table(
            title="Recent runs",
            caption="Done: drafted/skipped/errors. Tokens: in/out. Cut: text past the length limit. Off-page: founder named but not on the site.",
        )
        for col in ("Run (UTC)", "Done", "Tokens", "Cost", "Avg", "Cut", "Off-page"):
            table.add_column(col)
        for r in runs:
            table.add_row(
                r["run_id"][5:16].replace("T", " "),
                f"{r['drafted']}/{r['skipped']}/{r['errors']}",
                f"{r['input_tokens'] / 1000:.1f}k/{r['output_tokens'] / 1000:.1f}k",
                _cost(r["input_tokens"], r["output_tokens"]),
                f"{(r['avg_ms'] or 0) / 1000:.1f}s",
                str(r["truncated"]),
                str(r["founder_not_in_text"]),
            )
        console.print(table)
    waiting = db.needs_contact(10)
    if waiting:
        table = Table(
            title="Needs a contact",
            caption="Reach the founder directly (the LinkedIn link searches for them), or find an address you trust, then: warmknock target <url> --force",
        )
        for col in ("Domain", "Company", "Founder", "Why", "Find them"):
            table.add_column(col)
        for r in waiting:
            find = linkedin_people_search(r["founder_name"], r["company_name"] or "") if r["founder_name"] else "-"
            table.add_row(r["domain"], r["company_name"] or "-", r["founder_name"] or "-", r["reason"], find)
        console.print(table)
    alerts = db.recent_alert_jobs(10)
    if alerts:
        table = Table(title="From your job alerts")
        for col in ("Company", "Role", "Location", "Portal", "First seen"):
            table.add_column(col)
        for row in alerts:
            table.add_row(
                escape(row["company"]),
                escape(row["role"]),
                escape(row["location"] or "-"),
                row["portal"],
                row["first_seen"][:10],
            )
        console.print(table)
    log_rows = db.recent_events(events)
    if log_rows:
        console.print("\n[bold]Recent events[/bold]")
        for e in reversed(log_rows):
            console.print(f"[dim]{e['ts']}[/dim] {e['level']:5} {e['domain'] or ''} {e['message']}")


@app.command(rich_help_panel=_PANEL_TRACKING)
def prep(
    domain: str = typer.Argument(..., help="Startup domain or URL to generate a 15-minute call battlecard for."),
    reply: str = typer.Option("", "--reply", help="Optional snippet of the founder's reply email."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Optional Markdown file path to save the battlecard."),
) -> None:
    """Generate a 15-minute Founder Call Battlecard recalling your exact pitch + live GitHub/news deltas."""
    import httpx

    from warmknock.playbooks import build_call_prep_battlecard
    from warmknock.profile import ProfileError, profile_path

    settings = _load_settings_or_exit()
    db = _db()
    try:
        card = build_call_prep_battlecard(
            domain,
            db=db,
            settings=settings,
            reply_text=reply,
            output_path=output,
        )
    except ValueError as exc:
        console.print(f"[red]Prep failed:[/red] {escape(str(exc))}")
        raise typer.Exit(2)
    except (ProfileError, httpx.HTTPError, OSError, sqlite3.Error) as exc:
        console.print(f"[red]Prep failed:[/red] {escape(str(exc))}")
        raise typer.Exit(1)

    console.print(
        Panel(
            escape(card.markdown),
            title=escape(f"15-Min Call Battlecard · {card.company_name} ({card.domain})"),
            border_style="blue",
            expand=False,
        )
    )
    if not profile_path().is_file():
        console.print(
            f"[dim]Tip: run `warmknock init --github <handle>` to populate Section 3 from {escape(display_path(profile_path()))}.[/dim]"
        )
    if output:
        console.print(f"[dim]Saved battlecard -> {escape(display_path(output))}[/dim]")


@app.command(rich_help_panel=_PANEL_TRACKING)
def brief(
    domain: str = typer.Argument(..., help="The company's website or domain."),
    new: bool = typer.Option(False, "--new", help="Write a fresh brief even if one is saved."),
) -> None:
    """Show the brief written when a company replied, or write one now."""
    from warmknock.briefs import CompanyBrief, ReplyBrief, write_brief
    from warmknock.intelligence.extractor import ExtractionError
    from warmknock.intelligence.scraper import ScrapeError
    from warmknock.profile import ProfileError, load_profile
    from warmknock.utils import domain_of, normalize_url

    try:
        name = domain_of(normalize_url(domain))
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(2)
    db = _db()
    row = next((r for r in db.drafted() if r["domain"] == name), None)
    if row is None:
        console.print(f"[red]{name} has no draft, so there's nothing to brief.[/red]")
        raise typer.Exit(1)
    company, who, when = row["company_name"] or name, row["replied_by"] or "", row["replied_at"] or ""
    saved = None
    if row["reply_brief"] and not new:
        try:
            saved = CompanyBrief.model_validate_json(row["reply_brief"])
        except ValueError:
            saved = None
    if saved is None:
        try:
            profile = load_profile()
            scraper, extractor = _brief_tools()
            saved = write_brief(db.company_url(name), company, scraper, extractor, profile)
        except (ProfileError, ExtractionError) as exc:
            _render_friendly_setup_error(exc)
            raise typer.Exit(1)
        except ScrapeError as exc:
            console.print(f"[red]No brief:[/red] {escape(str(exc))}")
            raise typer.Exit(1)
        db.save_brief(name, saved.model_dump_json())
    console.print(escape(ReplyBrief(name, company, who, when, saved).text()))


@app.command(rich_help_panel=_PANEL_TRACKING)
def mark(
    domain: str = typer.Argument(..., help="The company's website or domain."),
    stage: str = typer.Argument(..., help=" | ".join(_STAGE_NAMES)),
) -> None:
    """Set where a drafted company stands yourself, e.g. interview, offer or closed."""
    from warmknock.utils import domain_of, normalize_url

    try:
        name = domain_of(normalize_url(domain))
        found = _db().set_stage(name, stage.lower(), "manual")
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(2)
    if not found:
        console.print(f"[yellow]{name} has no draft, so there's nothing to track.[/yellow]")
        raise typer.Exit(1)
    console.print(f"{name}: [bold]{stage.lower()}[/bold]")


@app.command(rich_help_panel=_PANEL_TRACKING)
def track(
    briefs: Optional[Path] = BRIEFS_OPTION,
    auth_read: bool = typer.Option(False, "--auth-read", help="Request gmail.readonly scope interactively if missing."),
) -> None:
    """Check your mailbox for drafts you've sent, and for replies and bounces; record each company's stage."""
    from warmknock.outreach.gmail_client import GmailDraftClient, GmailError, token_can_read
    from warmknock.profile import load_profile
    from warmknock.tracker import update_stages

    settings = _load_settings_or_exit()
    if not settings.track_mailbox:
        console.print("TRACK_MAILBOX is off, so nothing is checked.")
        return
    can_read = auth_read or settings.job_alerts or token_can_read(settings.google_token_file)
    gmail = GmailDraftClient(
        settings.google_credentials_file,
        settings.google_token_file,
        settings.headless,
        read_mail=can_read,
    )
    try:
        gmail.ensure_authenticated()
    except GmailError as exc:
        shown_creds = display_path(settings.google_credentials_file)
        if not settings.google_credentials_file.exists() and not settings.headless:
            console.print(
                f"[yellow]`warmknock track` needs Gmail OAuth (`{escape(shown_creds)}`) to inspect your mailbox.[/yellow]\n"
                f"Save a Google Cloud Desktop OAuth client JSON to `{escape(shown_creds)}`, "
                "or update stages manually without OAuth via `warmknock mark <domain> sent|replied|interview`."
            )
        else:
            console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1)
    if not can_read:
        console.print(
            "[yellow]Your Gmail token can only write drafts, so only drafts that left Drafts are seen "
            "('draft gone'). Sent, replies and bounces need read access: run `warmknock track --auth-read` "
            "or set JOB_ALERTS=1.[/yellow]"
        )
    db = _db()
    changes = update_stages(db, gmail, can_read)
    _print_changes(changes)
    if not changes:
        console.print("No changes.")
    _reply_alerts(db, _brief_tools, lambda: load_profile(), briefs)


@app.command(rich_help_panel=_PANEL_TRACKING)
def followups(
    after_days: Optional[int] = typer.Option(None, "--after-days", help="Follow up on emails sent at least this many days ago."),
    limit: Optional[int] = typer.Option(None, "--limit", "-n", help="At most this many."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the follow-ups; create no drafts, record nothing."),
) -> None:
    """Draft one short follow-up, in the same Gmail conversation, for companies that haven't replied."""
    from warmknock.followups import draft_followups
    from warmknock.outreach.gmail_client import GmailDraftClient, GmailError, token_can_read
    from warmknock.profile import ProfileError, load_profile

    settings = _load_settings_or_exit()
    if not (settings.job_alerts or token_can_read(settings.google_token_file)):
        console.print(
            "[yellow]Follow-ups need to know which emails you sent, which needs Gmail read access. "
            "Run `warmknock track --auth-read` first.[/yellow]"
        )
        raise typer.Exit(1)
    try:
        profile = load_profile()
    except ProfileError as exc:
        _render_friendly_setup_error(exc)
        raise typer.Exit(2)
    gmail = GmailDraftClient(
        settings.google_credentials_file, settings.google_token_file, settings.headless, read_mail=True
    )
    try:
        gmail.ensure_authenticated()
    except GmailError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1)
    days = settings.follow_up_after_days if after_days is None else after_days
    done = draft_followups(
        _db(),
        gmail,
        profile,
        days,
        settings.follow_ups_per_run if limit is None else limit,
        dry_run=dry_run,
    )
    _print_followups(done, dry_run)
    if not done:
        console.print(
            f"No follow-ups due: nobody emailed {days}+ days ago is waiting without one. "
            "(Run `warmknock track` first so recent sends and replies are known.)"
        )


@app.command(rich_help_panel=_PANEL_TRACKING)
def linkedin(
    domain: Optional[str] = typer.Argument(None, help="One company's website or domain; omit for the latest ones."),
    limit: int = typer.Option(10, "--limit", "-n", help="How many companies to show without a domain."),
) -> None:
    """Show LinkedIn connection notes and after-accept messages to paste yourself (warmknock never uses LinkedIn)."""
    from warmknock.utils import domain_of, linkedin_people_search, normalize_url

    try:
        name = domain_of(normalize_url(domain)) if domain else ""
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(2)
    rows = _db().linkedin_texts(name, limit)
    if not rows:
        console.print(
            "No LinkedIn notes yet: they're written for companies whose site names a founder, "
            "on real runs (LINKEDIN_NOTE_MAX=0 turns them off)."
        )
        return
    for r in rows:
        company = r["company_name"] or r["domain"]
        console.print(
            f"\n[bold]{escape(company)}[/bold] ({r['domain']}): {escape(r['founder_name'] or '-')}  "
            f"[dim]{linkedin_people_search(r['founder_name'], company)}[/dim]"
        )
        console.print(
            Panel(
                escape(r["linkedin_note"]),
                title=f"Connection note ({len(r['linkedin_note'])} characters)",
                expand=False,
            )
        )
        if not domain:
            continue
        console.print(Panel(escape(r["linkedin_message"]), title="After they accept", expand=False))
    if not domain:
        console.print("\n[dim]Add a domain to see the after-accept message too: warmknock linkedin <domain>[/dim]")


EXPORT_COLUMNS = (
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


@app.command(rich_help_panel=_PANEL_TRACKING)
def export(
    csv: Path = typer.Option(..., "--csv", help="Where to write the CSV (it holds email addresses: keep it out of git).")
) -> None:
    """Write every drafted company and where it stands to a CSV, for a spreadsheet."""
    rows = _db().drafted()
    try:
        csv.parent.mkdir(parents=True, exist_ok=True)
        with csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv_mod.writer(f)
            writer.writerow(EXPORT_COLUMNS)
            writer.writerows([r[c] for c in EXPORT_COLUMNS] for r in rows)
    except OSError as exc:
        console.print(f"[red]Could not write CSV to {escape(display_path(csv))}:[/red] {escape(str(exc))}")
        raise typer.Exit(1)
    console.print(f"Wrote {len(rows)} compan{'y' if len(rows) == 1 else 'ies'} to {escape(display_path(csv))}")


@app.command("sync-sheet", rich_help_panel=_PANEL_TRACKING)
def sync_sheet(
    sheet_id: Optional[str] = typer.Option(None, "--sheet-id", help="Google Sheet ID (defaults to GSHEET_TRACKER_ID in ~/.warmknock/.env)."),
    create: bool = typer.Option(False, "--create", help="Create a new private Google Sheet if no ID is configured."),
    reconcile_gmail: bool = typer.Option(False, "--reconcile-gmail", help="Reconcile outreach.db with live Gmail CLI first."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview tracker rows and KPI counts without mutating Google Sheets."),
) -> None:
    """Sync outreach.db into the 2-tab Master Google Sheet (Pipeline Tracker + Dashboard & KPIs)."""
    from warmknock.sheets_tracker import SheetsSyncError, reconcile_live_gmail, sync_google_sheet

    db_path = _load_settings_or_exit().db_path
    try:
        if reconcile_gmail and not dry_run:
            g_counts = reconcile_live_gmail(db_path)
            console.print(
                f"[cyan]GMAIL    [/cyan] Reconciled live mailbox -> "
                f"sent={g_counts['sent']}, scheduled={g_counts['scheduled']}, "
                f"drafted={g_counts['drafted']}, replied={g_counts['replied']}, "
                f"bounced={g_counts['bounced']}, linkedin={g_counts['linkedin_only']}"
            )
        res = sync_google_sheet(db_path, sheet_id, create_if_missing=create, dry_run=dry_run)
    except (SheetsSyncError, OSError, sqlite3.Error) as exc:
        console.print(f"[red]Google Sheets sync failed:[/red] {escape(str(exc))}")
        raise typer.Exit(1)

    sc = res.stage_counts
    mode = "[yellow]DRY RUN  [/yellow]" if dry_run else "[green]GSHEET   [/green]"
    console.print(f"{mode} {res.spreadsheet_url}")
    console.print(
        f"Synced [bold]{res.total}[/bold] startups -> "
        f"sent: [bold blue]{sc.get('sent', 0)}[/bold blue] · "
        f"scheduled: [bold cyan]{sc.get('scheduled', 0)}[/bold cyan] · "
        f"drafted: [bold yellow]{sc.get('drafted', 0)}[/bold yellow] · "
        f"replied: [bold green]{sc.get('replied', 0) + sc.get('interview', 0) + sc.get('offer', 0)}[/bold green] · "
        f"bounced: [bold red]{sc.get('bounced', 0)}[/bold red] · "
        f"linkedin_only: [bold magenta]{sc.get('linkedin_only', 0)}[/bold magenta]"
    )


@app.command("sync-streak", rich_help_panel=_PANEL_TRACKING)
def sync_streak(
    csv: Optional[Path] = typer.Option(None, "--csv", help="Export Streak-ready CRM boxes CSV here (keep out of git)."),
    json_payload: Optional[Path] = typer.Option(None, "--json-payload", help="Write Streak MCP structured JSON payload here."),
    pipeline_name: str = typer.Option(_DEFAULT_STREAK_PIPELINE, "--pipeline-name", help="Streak pipeline name."),
    api_sync: bool = typer.Option(True, "--api-sync/--no-api-sync", help="Sync directly to Streak REST API v1 when STREAK_API_KEY is set."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview Streak CRM sync without writing files or calling Streak API."),
) -> None:
    """Export Streak CRM pipeline CSV / MCP payloads and sync boxes via Streak REST API v1."""
    import httpx

    from warmknock.streak_sync import STREAK_MCP_URL, StreakSyncError, sync_to_streak

    db_path = _load_settings_or_exit().db_path
    default_csv = csv if csv is not None else (Path("streak_import_boxes.csv") if not dry_run else None)
    try:
        summary = sync_to_streak(
            db_path,
            csv_path=default_csv,
            json_payload_path=json_payload,
            pipeline_name=pipeline_name,
            api_sync=api_sync,
            dry_run=dry_run,
        )
    except (StreakSyncError, ValueError, httpx.HTTPError, OSError, sqlite3.Error) as exc:
        console.print(f"[red]Streak sync failed:[/red] {escape(str(exc))}")
        raise typer.Exit(1)

    if summary.csv_path:
        console.print(f"[green]STREAK CSV[/green] Wrote {summary.total_boxes} boxes -> {escape(display_path(summary.csv_path))}")
    if json_payload and not dry_run:
        console.print(f"[cyan]STREAK MCP[/cyan] Wrote MCP payload -> {escape(display_path(json_payload))}")
    if summary.pipeline_key:
        console.print(
            f"[green]STREAK API[/green] Pipeline {escape(summary.pipeline_name)} ({summary.pipeline_key}): "
            f"{summary.created} created, {summary.updated} updated"
        )
    else:
        env_shown = display_path(app_home() / ".env")
        console.print(
            f"[dim]Streak MCP ready at {STREAK_MCP_URL} "
            f"(set STREAK_API_KEY in {escape(env_shown)} for headless REST sync).[/dim]"
        )


@app.command("export-site", rich_help_panel=_PANEL_TRACKING)
def export_site(
    output_dir: Path = typer.Option(Path("docs/site"), "--output-dir", "-o", help="Destination directory for index.html and SIL OFL woff2 fonts."),
) -> None:
    """Export the standalone interactive showcase (`docs/site/index.html` + offline SIL OFL webfonts)."""
    from warmknock.studio import export_showcase_site

    try:
        index_path = export_showcase_site(output_dir)
    except Exception as exc:
        console.print(f"[red]Site export failed:[/red] {escape(str(exc))}")
        raise typer.Exit(1)
    console.print(
        f"[green]SITE     [/green] Exported standalone showcase -> {escape(display_path(index_path))} (offline SIL OFL fonts included)"
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
