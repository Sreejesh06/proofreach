"""Isolate WarmKnock test runs from local `.env` files and shell environment variables."""

from __future__ import annotations

import pytest

from warmknock.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _isolated_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure every test sees deterministic Settings defaults with zero external API keys."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.delenv("WARMKNOCK_HOME", raising=False)
    monkeypatch.setenv("COLUMNS", "200")
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    monkeypatch.setenv("APOLLO_API_KEY", "")
    get_settings.cache_clear()
