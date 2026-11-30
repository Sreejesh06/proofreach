"""Environment and .env configuration for warmknock."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

HOME_ENV = "WARMKNOCK_HOME"


def resolve_home() -> tuple[Path, str]:
    """The folder holding profile.json, .env, tokens, the database and generated files, and why it was picked.

    An installed copy may live in a throwaway uvx/pipx environment, so user data never sits next to the code.
    """
    explicit = os.environ.get(HOME_ENV, "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve(), f"${HOME_ENV}"
    cwd = Path.cwd()
    if (cwd / "profile.json").is_file():
        return cwd, "profile.json in the current folder"
    return Path.home() / ".warmknock", "default"


def app_home() -> Path:
    return resolve_home()[0]


def display_path(path: Path | str) -> str:
    """Format `path` with `~` when inside the user's home directory."""
    p = Path(path)
    sep = "\\" if os.name == "nt" else "/"
    for candidate_p, candidate_home in ((p, Path.home()),):
        try:
            if candidate_p == candidate_home:
                return "~"
            rel = candidate_p.relative_to(candidate_home)
            return f"~{sep}{rel}"
        except ValueError:
            pass
    try:
        home_resolved = Path.home().resolve()
        p_resolved = p.resolve()
        if p_resolved == home_resolved:
            return "~"
        rel = p_resolved.relative_to(home_resolved)
        return f"~{sep}{rel}"
    except (OSError, ValueError):
        return str(p)


def ensure_private_app_dir(directory: Path | None = None) -> Path:
    """Ensure `directory` (default: `app_home()`) exists; restrict non-cwd app homes to `0o700`."""
    home_dir, reason = resolve_home()
    target = Path(directory) if directory is not None else home_dir
    is_dedicated_home = target == home_dir and reason != "profile.json in the current folder"
    target.mkdir(parents=True, mode=0o700 if is_dedicated_home else 0o777, exist_ok=True)
    if is_dedicated_home:
        try:
            os.chmod(target, 0o700)
        except OSError:
            pass
    return target


def write_private_bytes(path: Path, data: bytes) -> None:
    """Atomically create/truncate `path` with `0o600` mode (no default-umask window) and write `data`."""
    target = Path(path)
    if target.parent == app_home():
        ensure_private_app_dir(target.parent)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass


def write_private_text(path: Path, content: str) -> None:
    """Create/truncate `path` with `0o600` permissions and write UTF-8 `content`."""
    write_private_bytes(path, content.encode("utf-8"))

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class Settings(BaseSettings):
    """Typed runtime settings resolved from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=None,  # get_settings() reads <data folder>/.env; Settings() alone reads only the environment
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Model provider and API credentials
    llm_provider: Literal["gemini", "anthropic"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    llm_price_input_per_m: float = 0.0
    llm_price_output_per_m: float = 0.0

    # Optional enrichment and company-sizing limits
    apollo_api_key: str = ""
    max_employees: int = 100

    # Local filesystem and Google Workspace paths
    google_credentials_file: Path = Path("credentials.json")
    google_token_file: Path = Path("token.json")
    db_path: Path = Path("outreach.db")
    research_dir: Path = Path("research")
    create_research_gdoc: bool = False
    gdocs_bin: str = ""

    # HTTP, sourcing windows, and regional ranking
    http_timeout: float = 15.0
    user_agent: str = DEFAULT_USER_AGENT
    hn_lookback_days: int = 62
    launchhn_lookback_days: int = 120
    yc_max_team_size: int = 25
    yc_regions: str = ""
    prefer_regions: str = ""
    log_level: str = "INFO"
    headless: bool = False

    # Recipient hygiene, role filtering, and sender-reputation caps
    allow_guessed_emails: bool = False
    generic_inbox: Literal["always", "no_founder", "never"] = "no_founder"
    check_job_boards: bool = True
    skip_non_software: bool = True
    max_role_age_days: int = 60
    max_drafts_per_day: int = 10
    linkedin_note_max: int = 200

    # Mailbox stage reconciliation, follow-ups, and job-alert parsing
    job_alerts: bool = False
    job_alert_days: int = 3
    job_alert_internships_only: bool = True
    track_mailbox: bool = True
    follow_up_after_days: int = 7
    follow_ups_per_run: int = 5

    # Optional webhook notifications (company names and counts only)
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""

    # Optional scraper and signal-search adapters
    scraper_provider: Literal["http", "firecrawl", "jina"] = "http"
    search_provider: Literal["default", "hn", "tavily", "serpapi"] = "default"
    firecrawl_api_key: str = ""
    jina_api_key: str = ""
    tavily_api_key: str = ""
    serpapi_api_key: str = ""

    @field_validator("google_credentials_file", "google_token_file", "db_path", "research_dir")
    @classmethod
    def _resolve_relative_path(cls, value: Path) -> Path:
        value = value.expanduser()
        return value if value.is_absolute() else app_home() / value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(_env_file=app_home() / ".env")
