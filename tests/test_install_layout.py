"""Tests for installed data-folder resolution, doctor diagnostics, first-run CLI UX, and MCP zero-config safety."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from warmknock import __version__, cli, mcp_server, onboarding
from warmknock.config import display_path, get_settings, resolve_home, write_private_text
from warmknock.db import Database
from warmknock.onboarding import OnboardingError, init_profile_from_resume_and_github
from warmknock.outreach.gmail_client import _write_private_token
from warmknock.pipeline import Pipeline
from warmknock.profile import load_profile, profile_path
from warmknock.studio import _resolve_repo_meta
from warmknock.tiny_fix import scan_tiny_fixes

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _plain(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _sample_profile_json() -> str:
    example = Path(__file__).resolve().parents[1] / "profile.example.json"
    return example.read_text(encoding="utf-8")


@pytest.fixture
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake $HOME and an empty working folder, so nothing touches the real ~/.warmknock."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("WARMKNOCK_HOME", raising=False)
    # Allow Settings(_env_file=...) in get_settings() to read <app_home>/.env inside isolated $HOME
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_home_defaults_to_dot_warmknock(isolated: Path) -> None:
    assert resolve_home() == (isolated / "home" / ".warmknock", "default")
    assert profile_path() == isolated / "home" / ".warmknock" / "profile.json"
    assert display_path(profile_path()).endswith(".warmknock/profile.json")
    assert display_path(profile_path()).startswith("~")


def test_a_profile_in_the_current_folder_wins_over_the_default(isolated: Path) -> None:
    (isolated / "work" / "profile.json").write_text("{}", encoding="utf-8")
    assert resolve_home() == (isolated / "work", "profile.json in the current folder")


def test_warmknock_home_env_wins_over_everything(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (isolated / "work" / "profile.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("WARMKNOCK_HOME", str(isolated / "elsewhere"))
    assert resolve_home() == ((isolated / "elsewhere").resolve(), "$WARMKNOCK_HOME")


def test_relative_settings_paths_land_in_the_data_folder(isolated: Path) -> None:
    settings = get_settings()
    assert settings.db_path.parent == isolated / "home" / ".warmknock"
    assert settings.research_dir == isolated / "home" / ".warmknock" / "research"


def test_env_file_and_private_files_are_created_0600_inside_0700_home(isolated: Path) -> None:
    note = cli._ensure_env_file()
    home_dir = isolated / "home" / ".warmknock"
    env_path = home_dir / ".env"
    assert "GEMINI_API_KEY" in note and "~/.warmknock/.env" in note
    assert env_path.is_file()
    first_line = env_path.read_text(encoding="utf-8").splitlines()[0]
    assert "Copy to .env" not in first_line
    if os.name != "nt":
        assert stat.S_IMODE(home_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(env_path.stat().st_mode) == 0o600

    env_path.write_text("GEMINI_API_KEY=mine\n", encoding="utf-8")
    assert cli._ensure_env_file() == "" and env_path.read_text(encoding="utf-8") == "GEMINI_API_KEY=mine\n"

    tok_path = home_dir / "token.json"
    _write_private_token(tok_path, '{"token": "secret"}')
    db = Database(home_dir / "outreach.db")
    assert db.stats()["total"] == 0
    if os.name != "nt":
        assert stat.S_IMODE(tok_path.stat().st_mode) == 0o600
        assert stat.S_IMODE((home_dir / "outreach.db").stat().st_mode) == 0o600


def test_version_no_args_and_help_ordering_and_lazy_imports(isolated: Path) -> None:
    runner = CliRunner()
    ver_res = runner.invoke(cli.app, ["--version"])
    assert ver_res.exit_code == 0 and __version__ in ver_res.output

    no_args = runner.invoke(cli.app, [])
    assert no_args.exit_code == 0
    plain = _plain(no_args.output)
    assert "First-time quickstart:" in plain
    assert "Setup & Diagnostics" in plain
    assert plain.index("init") < plain.index("doctor") < plain.index("research")
    assert "(#16)" not in plain

    # Subprocess check: importing warmknock.cli does not eagerly load heavy SDK/PDF/HTML deps
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys, warmknock.cli; "
                "heavy = {'typst', 'pypdf', 'bs4', 'googleapiclient', 'anthropic'}; "
                "loaded = sorted(heavy & set(sys.modules)); "
                "assert not loaded, f'eagerly loaded: {loaded}'"
            ),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_init_no_flags_bad_resume_github_only_and_rate_limit(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = CliRunner()

    # 1. No flags -> names ~/.warmknock/profile.json and shows examples
    r_none = runner.invoke(cli.app, ["init"])
    out_none = _plain(r_none.output)
    assert r_none.exit_code == 1
    assert ".warmknock/profile.json" in out_none
    assert "warmknock init --github" in out_none

    # 2. Bad resume path -> names bad path AND target ~/.warmknock/profile.json (including 77-char /tmp path length)
    for bad_pdf in (isolated / "missing_cv.pdf", Path("/tmp") / ("x" * 57) / "missing_cv.pdf"):
        r_bad = runner.invoke(cli.app, ["init", "--resume", str(bad_pdf)])
        out_bad = _plain(r_bad.output)
        assert r_bad.exit_code == 1
        assert "missing_cv.pdf" in out_bad
        assert ".warmknock/profile.json" in out_bad

    # 3. GitHub-only when /users/<handle> is rate-limited (403) -> clean OnboardingError, no bogus profile written
    rl_client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(403, json={"message": "rate limit"})))
    with pytest.raises(OnboardingError) as exc_info:
        init_profile_from_resume_and_github(github_user="octocat", http_client=rl_client)
    assert ".warmknock/profile.json" in str(exc_info.value)
    assert "GITHUB_TOKEN" in str(exc_info.value)
    assert not profile_path().exists()

    # 4. GitHub-only success + partial repo rate-limit -> writes ~/.warmknock/profile.json (0o600) + ~/.warmknock/.env
    def gh_ok_then_rl(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/users/octocat":
            return httpx.Response(
                200,
                json={
                    "login": "octocat",
                    "name": "Mona Octocat",
                    "bio": "Systems engineer building developer tools",
                    "html_url": "https://github.com/octocat",
                },
            )
        return httpx.Response(403, json={"message": "rate limit"})

    orig_fetch = onboarding.fetch_github_footprint
    monkeypatch.setattr(
        onboarding,
        "fetch_github_footprint",
        lambda handle, client=None, token=None: orig_fetch(
            handle, client=httpx.Client(transport=httpx.MockTransport(gh_ok_then_rl))
        ),
    )
    r_gh = runner.invoke(cli.app, ["init", "--github", "octocat"])
    out_gh = _plain(r_gh.output)
    assert r_gh.exit_code == 0, out_gh
    assert "WarmKnock Profile Verified (~/.warmknock/profile.json)" in out_gh
    assert "Antigravity" in out_gh and "AGY" not in out_gh
    assert "GITHUB_TOKEN" in out_gh
    assert profile_path().is_file()
    assert (isolated / "home" / ".warmknock" / ".env").is_file()
    if os.name != "nt":
        assert stat.S_IMODE(profile_path().stat().st_mode) == 0o600


def test_doctor_command_across_empty_configured_and_broken_states(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()

    # 1. Empty HOME -> exits 1 (missing profile + LLM key), leaves zero files in $HOME
    res_empty = runner.invoke(cli.app, ["doctor"])
    plain_empty = _plain(res_empty.output)
    assert res_empty.exit_code == 1
    assert "Data folder" in plain_empty and "~/.warmknock" in plain_empty and "default" in plain_empty
    assert "[FAIL] Profile" in plain_empty
    assert "[FAIL] LLM API key" in plain_empty
    assert "[OK]   Typst compiler" in plain_empty
    assert "[OK]   Database" in plain_empty
    assert "[OPT]  Google OAuth" in plain_empty
    assert list((isolated / "home").iterdir()) == []

    # 2. JSON mode with $WARMKNOCK_HOME override
    custom_home = isolated / "custom_wk"
    monkeypatch.setenv("WARMKNOCK_HOME", str(custom_home))
    get_settings.cache_clear()
    res_json_fail = runner.invoke(cli.app, ["doctor", "--json"])
    assert res_json_fail.exit_code == 1
    doc_fail = json.loads(res_json_fail.output)
    assert doc_fail["ok"] is False
    assert doc_fail["data_dir_reason"] == "$WARMKNOCK_HOME"

    # 3. Valid profile.json + GEMINI_API_KEY -> exits 0 (Google OAuth remains optional)
    write_private_text(custom_home / "profile.json", _sample_profile_json())
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    get_settings.cache_clear()
    res_ok = runner.invoke(cli.app, ["doctor"])
    plain_ok = _plain(res_ok.output)
    assert res_ok.exit_code == 0, plain_ok
    assert "All required checks passed." in plain_ok

    # 4. Corrupt profile.json -> exits 1
    write_private_text(custom_home / "profile.json", "{not valid json")
    res_bad_prof = runner.invoke(cli.app, ["doctor"])
    assert res_bad_prof.exit_code == 1
    assert "not valid JSON" in _plain(res_bad_prof.output)

    # 5. Unwritable database location (file blocking parent directory) -> exits 1
    write_private_text(custom_home / "profile.json", _sample_profile_json())
    blocker = isolated / "file_blocker"
    blocker.write_text("not a dir", encoding="utf-8")
    monkeypatch.setenv("DB_PATH", str(blocker / "sub" / "outreach.db"))
    get_settings.cache_clear()
    res_bad_db = runner.invoke(cli.app, ["doctor"])
    assert res_bad_db.exit_code == 1
    assert "[FAIL] Database" in _plain(res_bad_db.output)


def test_friendly_cli_errors_without_tracebacks_and_tiny_fix_data_dir(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()

    # 1. Missing profile on research / run / target -> friendly panel, no Traceback
    for args in (
        ["research", "https://kestrel.dev"],
        ["run", "--limit", "1", "--dry-run"],
        ["target", "https://kestrel.dev", "--dry-run"],
    ):
        res = runner.invoke(cli.app, args)
        plain = _plain(res.output)
        assert res.exit_code == 1
        assert "Traceback" not in plain
        assert ".warmknock/profile.json" in plain
        assert "warmknock init" in plain

    # 2. Profile present, LLM key missing -> names ~/.warmknock/.env (never bare cwd .env)
    write_private_text(profile_path(), _sample_profile_json())
    get_settings.cache_clear()
    res_no_key = runner.invoke(cli.app, ["research", "https://kestrel.dev"])
    plain_no_key = _plain(res_no_key.output)
    assert res_no_key.exit_code == 1
    assert "Traceback" not in plain_no_key
    assert "~/.warmknock/.env" in plain_no_key

    # 3. Pipeline --lowercase works cleanly on frozen Profile dataclass
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    get_settings.cache_clear()
    pipe = Pipeline(get_settings(), Database(get_settings().db_path), dry_run=True, lowercase=True)
    assert pipe.profile.effective_lowercase is True

    # 4. prep on uncontacted domain does not slice 'not recorded'[:10] -> 'not record'
    monkeypatch.setattr(
        "warmknock.playbooks.LiveIntelCollector.collect",
        lambda self, url, dom, name, page=None: type(
            "EmptyIntel",
            (),
            {"github_owner": "", "github_repos": (), "github_open_issues": (), "news_items": (), "hn_mentions": ()},
        )(),
    )
    res_prep = runner.invoke(cli.app, ["prep", "kestrel.dev"])
    plain_prep = _plain(res_prep.output)
    assert res_prep.exit_code == 0, plain_prep
    assert "not recorded" in plain_prep
    assert "not record`" not in plain_prep

    # 5. tiny-fix writes PATCH_BRIEF.md into ~/.warmknock/fixes by default, leaving cwd clean
    def mock_gh(req: httpx.Request) -> httpx.Response:
        if "/issues" in req.url.path and "/search/" not in req.url.path:
            return httpx.Response(
                200,
                json=[{"number": 7, "title": "Docs typo", "created_at": "2026-11-20T00:00:00Z", "labels": [], "comments": 0}],
            )
        if "/search/issues" in req.url.path:
            return httpx.Response(200, json={"total_count": 0})
        return httpx.Response(404)

    tf_report = scan_tiny_fixes(
        "octocat/hello-world",
        client=httpx.Client(transport=httpx.MockTransport(mock_gh)),
        write_brief=True,
    )
    assert tf_report.patch_brief_path is not None
    assert tf_report.patch_brief_path.is_relative_to((isolated / "home" / ".warmknock" / "fixes").resolve())
    assert not (isolated / "work" / "fixes").exists()

    # 6. track / sync-sheet without OAuth or gsheets fail cleanly without tracebacks
    res_track = runner.invoke(cli.app, ["track"])
    assert res_track.exit_code == 1 and "Traceback" not in _plain(res_track.output)
    assert ".warmknock/credentials.json" in _plain(res_track.output)

    # 7. studio fallback version matches __version__
    assert _resolve_repo_meta()[2] == f"v{__version__}"


def test_mcp_server_version_clean_stdout_and_empty_home_tools(isolated: Path) -> None:
    # 1. Direct tool invocations with empty HOME (no profile.json, no .env, no keys) return clean dicts
    crm_res = mcp_server.sync_crm(action="status")
    assert crm_res["status"] == "ok" and crm_res["totals"]["total"] == 0

    pdf_res = mcp_server.generate_teardown_pdf(
        domain="kestrel.dev",
        company_name="Kestrel",
        dossier={
            "target_role_track": "backend engineering intern",
            "company_stand": "Kestrel builds edge observability pipelines for distributed services.",
            "realtime_signals": ["Open issue kestrel/ingest#14 on failover backpressure."],
            "stack_and_architecture": ["Go", "ClickHouse", "gRPC"],
            "flaws_and_gaps": [
                "Retry storm under region failover on telemetry ingest.",
                "Batch flusher drops tail metrics when buffer fills.",
            ],
            "contribution_plan": [
                "Week 1-2: Add jittered token-bucket backpressure to ingest#14.",
                "Week 3-4: Ship bounded ring-buffer flush benchmarks.",
            ],
            "call_questions": [
                "How do you partition high-cardinality spans today?",
                "Which queue depth triggers backpressure in production?",
                "What is the highest-priority reliability goal this quarter?",
            ],
        },
    )
    assert pdf_res["status"] == "ok"
    assert Path(pdf_res["pdf_path"]).is_file()
    assert "profile_hint" in pdf_res and ".warmknock/profile.json" in pdf_res["profile_hint"]

    # 2. Subprocess stdio check: serverInfo.version == __version__ and stdout has strictly JSON-RPC lines
    env = os.environ.copy()
    env["HOME"] = str(isolated / "mcp_home")
    env["USERPROFILE"] = str(isolated / "mcp_home")
    (isolated / "mcp_home").mkdir()
    env.pop("WARMKNOCK_HOME", None)

    proc = subprocess.Popen(
        [sys.executable, "-m", "warmknock.mcp_server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert proc.stdin is not None and proc.stdout is not None
    try:
        init_req = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            }
        )
        proc.stdin.write(init_req + "\n")
        proc.stdin.flush()
        first_line = proc.stdout.readline().strip()
        init_frame = json.loads(first_line)
        assert init_frame["result"]["serverInfo"]["name"] == "warmknock"
        assert init_frame["result"]["serverInfo"]["version"] == __version__

        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.write(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "sync_crm", "arguments": {"action": "status"}},
                }
            )
            + "\n"
        )
        proc.stdin.flush()
        second_line = proc.stdout.readline().strip()
        call_frame = json.loads(second_line)
        assert call_frame["id"] == 2
        assert call_frame["result"]["isError"] is False
        proc.stdin.close()
        proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0
