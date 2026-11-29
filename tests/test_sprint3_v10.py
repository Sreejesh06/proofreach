"""Sprint 3 (v1.0.0) packaging, CI workflow, sponsor files, README link-integrity, and CLI flag tests."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml
from typer.testing import CliRunner

import main as cli_main
from src.config import ROOT


def _github_heading_slug(heading_text: str) -> str:
    """Approximate GitHub Markdown's heading anchor slugification."""
    clean = re.sub(r"`([^`]*)`", r"\1", heading_text)
    clean = re.sub(r"\*+([^*]*)\*+", r"\1", clean)
    slug = clean.strip().lower()
    # Keep ASCII letters/digits/spaces/hyphens; drop punctuation/emojis (note: leading emoji + space -> leading '-')
    out: list[str] = []
    for ch in slug:
        if ch.isalnum() and ch.isascii():
            out.append(ch)
        elif ch == " ":
            out.append("-")
        elif ch == "-":
            out.append("-")
    return "".join(out)


def test_pyproject_v100_entrypoints_and_setuptools_packaging():
    pyproject = ROOT / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))

    assert data["build-system"]["build-backend"] == "setuptools.build_meta"
    assert data["project"]["name"] == "proofreach"
    assert data["project"]["version"] == "1.2.0"

    scripts = data["project"]["scripts"]
    assert scripts["proofreach"] == "main:main"
    assert scripts["proofreach-mcp"] == "src.mcp_server:main"

    assert data["tool"]["setuptools"]["py-modules"] == ["main"]
    assert "src*" in data["tool"]["setuptools"]["packages"]["find"]["include"]
    assert "themes/*.typ" in data["tool"]["setuptools"]["package-data"]["src"]


def test_ci_workflow_and_funding_yaml_valid():
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.is_file()
    ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    assert ci["name"] == "ci"
    on_block = ci.get("on") or ci.get(True)
    assert "push" in on_block and "pull_request" in on_block
    assert ci["permissions"]["contents"] == "read"
    matrix = ci["jobs"]["verify"]["strategy"]["matrix"]["python-version"]
    assert "3.11" in matrix and "3.13" in matrix

    funding_path = ROOT / ".github" / "FUNDING.yml"
    assert funding_path.is_file()
    funding = yaml.safe_load(funding_path.read_text(encoding="utf-8"))
    assert "Sreejesh06" in funding["github"]
    assert any("SPONSORING.md" in u for u in funding["custom"])


def test_readme_sponsoring_and_launch_kit_links_exist_on_disk():
    readme_path = ROOT / "README.md"
    sponsor_path = ROOT / "docs" / "SPONSORING.md"
    launch_path = ROOT / "docs" / "LAUNCH_KIT.md"
    changelog_path = ROOT / "CHANGELOG.md"

    assert readme_path.is_file()
    assert sponsor_path.is_file()
    assert launch_path.is_file()
    assert "## [1.0.0]" in changelog_path.read_text(encoding="utf-8")

    readme = readme_path.read_text(encoding="utf-8")
    headings = {
        _github_heading_slug(m.group(1))
        for m in re.finditer(r"^#{1,6}\s+(.+)$", readme, flags=re.M)
    }

    # Collect all Markdown links `[...](target)` and HTML `src="..."`, `srcset="..."`, `href="..."`
    targets: list[str] = []
    targets.extend(m.group(1).strip() for m in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)\)", readme))
    targets.extend(m.group(1).strip() for m in re.finditer(r'\b(?:src|srcset|href)="([^"]+)"', readme))

    assert len(targets) >= 15
    for target in targets:
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if target.startswith("#"):
            anchor = target[1:]
            assert anchor in headings, f"Broken README anchor #{anchor} (known: {sorted(headings)})"
            continue
        rel_file = target.split("#", 1)[0]
        resolved = (ROOT / rel_file).resolve()
        assert resolved.exists(), f"Broken relative path in README.md: {target!r} -> {resolved}"


def test_cli_scraper_and_search_flags_validate_cleanly():
    runner = CliRunner()
    strip_ansi = lambda s: re.sub(r"\x1b\[[0-9;]*m", "", s)
    for subcmd in ("run", "target", "research"):
        h = runner.invoke(cli_main.app, [subcmd, "--help"])
        plain = strip_ansi(h.output)
        assert h.exit_code == 0
        assert "--scraper" in plain
        assert "--search" in plain

    bad_scraper = runner.invoke(cli_main.app, ["research", "https://acme.dev", "--scraper", "invalid_scraper"])
    assert bad_scraper.exit_code == 2
    assert "Unknown scraper provider" in strip_ansi(bad_scraper.output)

    bad_search = runner.invoke(cli_main.app, ["research", "https://acme.dev", "--search", "invalid_search"])
    assert bad_search.exit_code == 2
    assert "Unknown search provider" in strip_ansi(bad_search.output)
