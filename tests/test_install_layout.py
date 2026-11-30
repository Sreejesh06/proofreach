"""Where an installed warmknock keeps user data, and the --version flag."""

import stat
from pathlib import Path

import pytest
from typer.testing import CliRunner

from warmknock import __version__
from warmknock import cli
from warmknock.config import get_settings, resolve_home
from warmknock.profile import profile_path


@pytest.fixture
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake $HOME and an empty working folder, so nothing touches the real ~/.warmknock."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("WARMKNOCK_HOME", raising=False)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_home_defaults_to_dot_warmknock(isolated: Path):
    assert resolve_home() == (isolated / "home" / ".warmknock", "default")
    assert profile_path() == isolated / "home" / ".warmknock" / "profile.json"


def test_a_profile_in_the_current_folder_wins_over_the_default(isolated: Path):
    (isolated / "work" / "profile.json").write_text("{}")
    assert resolve_home()[0] == isolated / "work"


def test_warmknock_home_env_wins_over_everything(isolated: Path, monkeypatch: pytest.MonkeyPatch):
    (isolated / "work" / "profile.json").write_text("{}")
    monkeypatch.setenv("WARMKNOCK_HOME", str(isolated / "elsewhere"))
    assert resolve_home() == ((isolated / "elsewhere").resolve(), "$WARMKNOCK_HOME")


def test_relative_settings_paths_land_in_the_data_folder(isolated: Path):
    settings = get_settings()
    assert settings.db_path.parent == isolated / "home" / ".warmknock"


def test_env_file_is_seeded_once_and_private(isolated: Path):
    note = cli._ensure_env_file()
    env_path = isolated / "home" / ".warmknock" / ".env"
    assert "GEMINI_API_KEY" in note and env_path.is_file()
    assert stat.S_IMODE(env_path.stat().st_mode) == 0o600
    env_path.write_text("GEMINI_API_KEY=mine\n")
    assert cli._ensure_env_file() == "" and env_path.read_text() == "GEMINI_API_KEY=mine\n"


def test_version_flag():
    result = CliRunner().invoke(cli.app, ["--version"])
    assert result.exit_code == 0 and __version__ in result.output
