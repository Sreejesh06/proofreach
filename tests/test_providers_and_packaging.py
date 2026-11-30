"""Packaging, CI workflow, sponsor metadata, README link-integrity, CLI flags, and repo hygiene gate tests."""

from __future__ import annotations

import importlib.util
import re
import json
import tomllib
from pathlib import Path

import yaml
from typer.testing import CliRunner

from warmknock import cli as cli_main

ROOT = Path(__file__).resolve().parent.parent  # repository root


def _github_heading_slug(heading_text: str) -> str:
    """Approximate GitHub Markdown's heading anchor slugification."""
    clean = re.sub(r"`([^`]*)`", r"\1", heading_text)
    clean = re.sub(r"\*+([^*]*)\*+", r"\1", clean)
    slug = clean.strip().lower()
    out: list[str] = []
    for ch in slug:
        if ch.isalnum() and ch.isascii():
            out.append(ch)
        elif ch in (" ", "-"):
            out.append("-")
    return "".join(out)


def test_pyproject_entrypoints_and_setuptools_packaging():
    pyproject = ROOT / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))

    assert data["build-system"]["build-backend"] == "hatchling.build"
    assert data["project"]["name"] == "warmknock"
    assert data["project"]["dynamic"] == ["version"]  # single source: warmknock/__init__.py

    scripts = data["project"]["scripts"]
    assert scripts["warmknock"] == "warmknock.cli:main"
    assert scripts["warmknock-mcp"] == "warmknock.mcp_server:main"

    wheel = data["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["packages"] == ["warmknock"]  # never a top-level `src` or `main` in site-packages
    assert wheel["force-include"][".env.example"] == "warmknock/templates/env.example"


def test_npm_launcher_version_matches_the_python_package():
    """npx warmknock@X runs `warmknock==X` from PyPI, so the two versions must always be equal."""
    from warmknock import __version__

    package_json = ROOT / "npm" / "package.json"
    assert json.loads(package_json.read_text(encoding="utf-8"))["version"] == __version__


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


def test_readme_sponsoring_and_changelog_links_exist_on_disk():
    readme_path = ROOT / "README.md"
    sponsor_path = ROOT / "docs" / "SPONSORING.md"
    changelog_path = ROOT / "CHANGELOG.md"

    assert readme_path.is_file()
    assert sponsor_path.is_file()
    assert "## [0.4.0]" in changelog_path.read_text(encoding="utf-8")

    readme = readme_path.read_text(encoding="utf-8")
    headings = {
        _github_heading_slug(m.group(1))
        for m in re.finditer(r"^#{1,6}\s+(.+)$", readme, flags=re.M)
    }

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

    bad_scraper = runner.invoke(cli_main.app, ["research", "https://kestrel.dev", "--scraper", "invalid_scraper"])
    assert bad_scraper.exit_code == 2
    assert "Unknown scraper provider" in strip_ansi(bad_scraper.output)

    bad_search = runner.invoke(cli_main.app, ["research", "https://kestrel.dev", "--search", "invalid_search"])
    assert bad_search.exit_code == 2
    assert "Unknown search provider" in strip_ansi(bad_search.output)


def test_repo_hygiene_script_passes_current_tree_and_catches_leaks(tmp_path: Path):
    script_path = ROOT / "scripts" / "check_repo_hygiene.py"
    assert script_path.is_file()

    spec = importlib.util.spec_from_file_location("check_repo_hygiene", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # Current repository tree passes with zero issues
    assert mod.check_repository(ROOT) == []

    # Catches secret prefixes and host paths on synthetic sandbox directory
    sandbox = tmp_path / "sandbox_repo"
    (sandbox / "src").mkdir(parents=True)
    bad_key = "ghp_" + ("A" * 28)
    bad_host_path = "/" + "Users" + "/alice/secret.txt"
    legacy_tok = "proof" + "reach"
    ref_tok = "ia" + "rt"
    (sandbox / "src" / "leak.py").write_text(
        f'TOKEN = "{bad_key}"\nPATH = "{bad_host_path}"\nLEGACY = "{legacy_tok}"\nREF = "{ref_tok}"\n',
        encoding="utf-8",
    )
    (sandbox / "outreach.db").write_bytes(b"sqlite")

    found = mod.check_repository(sandbox)
    assert any("credential token" in item for item in found)
    assert any("host path" in item for item in found)
    assert any(legacy_tok in item for item in found)
    assert any(ref_tok in item for item in found)
    assert any("outreach.db" in item for item in found)

    # Installs pre-push hook cleanly
    (sandbox / ".git" / "hooks").mkdir(parents=True)
    hook = mod.install_pre_push_hook(sandbox)
    assert hook.is_file()
    assert "check_repo_hygiene.py" in hook.read_text(encoding="utf-8")

    # Verify --check-commits skips synthetic merge commits and dependabot[bot] uppercase subjects
    import subprocess as sp

    git_box = tmp_path / "git_box"
    git_box.mkdir()
    sp.run(["git", "-C", str(git_box), "init", "-b", "main"], check=True, capture_output=True)
    (git_box / "README.md").write_text("hello\n", encoding="utf-8")
    sp.run(["git", "-C", str(git_box), "add", "README.md"], check=True, capture_output=True)
    sp.run(
        ["git", "-C", str(git_box), "-c", "user.name=dev", "-c", "user.email=dev@example.com", "commit", "-m", "initial lowercase commit"],
        check=True,
        capture_output=True,
    )
    sp.run(["git", "-C", str(git_box), "checkout", "-b", "deps"], check=True, capture_output=True)
    (git_box / "README.md").write_text("hello v2\n", encoding="utf-8")
    sp.run(["git", "-C", str(git_box), "add", "README.md"], check=True, capture_output=True)
    sp.run(
        [
            "git",
            "-C",
            str(git_box),
            "-c",
            "user.name=dependabot[bot]",
            "-c",
            "user.email=bot@users.noreply.github.com",
            "commit",
            "-m",
            "Update dependency range in requirements.txt",
        ],
        check=True,
        capture_output=True,
    )
    sp.run(["git", "-C", str(git_box), "checkout", "main"], check=True, capture_output=True)
    sp.run(
        [
            "git",
            "-C",
            str(git_box),
            "-c",
            "user.name=GitHub",
            "-c",
            "user.email=noreply@github.com",
            "merge",
            "--no-ff",
            "deps",
            "-m",
            "Merge deps into main",
        ],
        check=True,
        capture_output=True,
    )
    assert mod.check_repository(git_box, check_commits=True) == []
