"""Packaging, wheel/sdist audit, CI/release workflows, sponsor metadata, README links, CLI flags, and hygiene tests."""

from __future__ import annotations

import email
import importlib.util
import json
import re
import tarfile
import tomllib
import zipfile
from pathlib import Path

import hatchling.build
import yaml
from typer.testing import CliRunner

from warmknock import __version__, cli as cli_main

ROOT = Path(__file__).resolve().parent.parent  # repository root
_SHA_PIN_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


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
    project = data["project"]
    assert project["name"] == "warmknock"
    assert project["dynamic"] == ["version"]  # single source: warmknock/__init__.py
    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    assert project["requires-python"] == ">=3.11"

    classifiers = project["classifiers"]
    assert not any(c.startswith("License ::") for c in classifiers)
    for py_ver in ("3.11", "3.12", "3.13"):
        assert f"Programming Language :: Python :: {py_ver}" in classifiers

    urls = project["urls"]
    for key in ("Homepage", "Repository", "Issues", "Changelog", "Sponsor"):
        assert urls[key].startswith("https://github.com/")

    scripts = project["scripts"]
    assert scripts["warmknock"] == "warmknock.cli:main"
    assert scripts["warmknock-mcp"] == "warmknock.mcp_server:main"

    wheel = data["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["packages"] == ["warmknock"]  # never a top-level `src` or `main` in site-packages
    assert wheel["force-include"][".env.example"] == "warmknock/templates/env.example"

    sdist_include = set(data["tool"]["hatch"]["build"]["targets"]["sdist"]["include"])
    assert {"/warmknock", "/README.md", "/LICENSE", "/CHANGELOG.md", "/.env.example", "/pyproject.toml"} <= sdist_include


def test_wheel_and_sdist_contents_and_metadata(tmp_path: Path):
    wheel_name = hatchling.build.build_wheel(str(tmp_path))
    sdist_name = hatchling.build.build_sdist(str(tmp_path))
    wheel_path = tmp_path / wheel_name
    sdist_path = tmp_path / sdist_name

    assert 100_000 < wheel_path.stat().st_size < 5_000_000
    assert 100_000 < sdist_path.stat().st_size < 5_000_000

    dist_info = f"warmknock-{__version__}.dist-info"
    with zipfile.ZipFile(wheel_path) as zf:
        names = set(zf.namelist())
        top_levels = {n.split("/", 1)[0] for n in names}
        assert top_levels == {"warmknock", dist_info}

        for required in (
            "warmknock/__init__.py",
            "warmknock/cli.py",
            "warmknock/mcp_server.py",
            "warmknock/templates/env.example",
            "warmknock/themes/stripe_rfc.typ",
            "warmknock/themes/linear_minimal.typ",
            "warmknock/themes/academic_systems.typ",
            "warmknock/themes/arch_matrix.typ",
            "warmknock/static/site/index.html",
            "warmknock/static/site/_headers",
            f"{dist_info}/METADATA",
            f"{dist_info}/entry_points.txt",
            f"{dist_info}/licenses/LICENSE",
        ):
            assert required in names, f"Missing required file in wheel: {required}"

        for asset_dir in ("assets", "fonts", "logos", "mascot", "backdrops"):
            assert any(n.startswith(f"warmknock/static/site/{asset_dir}/") for n in names)

        for n in names:
            low = n.lower()
            assert "__pycache__" not in low and not low.endswith((".pyc", ".pyo", ".db", ".sqlite", ".sqlite3"))
            assert Path(n).name not in ("profile.json", "profile.json.bak", ".env", "credentials.json", "token.json")

        meta_raw = zf.read(f"{dist_info}/METADATA").decode("utf-8")
        msg = email.message_from_string(meta_raw)
        assert msg["Name"] == "warmknock"
        assert msg["Version"] == __version__
        assert msg["License-Expression"] == "MIT"
        assert msg["License-File"] == "LICENSE"
        assert msg["Requires-Python"] == ">=3.11"
        assert msg["Description-Content-Type"] == "text/markdown"
        req_dists = "\n".join(msg.get_all("Requires-Dist") or [])
        for dep in ("typst>=", "mcp>=", "pypdf>=", "typer>="):
            assert dep in req_dists

    sdist_prefix = f"warmknock-{__version__}/"
    with tarfile.open(sdist_path, "r:gz") as tf:
        sdist_rels = {
            m.name[len(sdist_prefix) :] if m.name.startswith(sdist_prefix) else m.name
            for m in tf.getmembers()
            if m.isfile()
        }
    for required_sdist in (
        "pyproject.toml",
        "README.md",
        "LICENSE",
        "CHANGELOG.md",
        ".env.example",
        "warmknock/__init__.py",
        "warmknock/themes/stripe_rfc.typ",
        "warmknock/static/site/index.html",
    ):
        assert required_sdist in sdist_rels
    for forbidden_prefix in ("tests/", "scripts/", "web/", "npm/", "src/"):
        assert not any(r.startswith(forbidden_prefix) for r in sdist_rels)
    for forbidden_file in ("main.py", "profile.json", "profile.json.bak", ".env", "credentials.json", "token.json"):
        assert forbidden_file not in sdist_rels


def test_npm_launcher_version_matches_the_python_package():
    """npx warmknock@X runs `warmknock==X` from PyPI, so the two versions must always be equal."""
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

    pkg_runs = "\n".join(str(s.get("run", "")) for s in ci["jobs"]["package"]["steps"])
    assert "uv build" in pkg_runs
    assert "twine check --strict" in pkg_runs

    funding_path = ROOT / ".github" / "FUNDING.yml"
    assert funding_path.is_file()
    funding = yaml.safe_load(funding_path.read_text(encoding="utf-8"))
    assert "Sreejesh06" in funding["github"]
    assert any("SPONSORING.md" in u for u in funding["custom"])


def test_release_and_dependabot_workflows_valid():
    workflows_dir = ROOT / ".github" / "workflows"
    for wf_file in ("ci.yml", "release.yml", "deploy-cloudflare.yml"):
        wf_data = yaml.safe_load((workflows_dir / wf_file).read_text(encoding="utf-8"))
        for job_name, job in wf_data["jobs"].items():
            for step in job.get("steps", []):
                if "uses" in step:
                    assert _SHA_PIN_RE.match(step["uses"]), (
                        f"Unpinned GitHub Action in {wf_file} ({job_name}): {step['uses']!r}"
                    )

    rel = yaml.safe_load((workflows_dir / "release.yml").read_text(encoding="utf-8"))
    assert rel["name"] == "release"
    on_block = rel.get("on") or rel.get(True)
    assert on_block["push"]["tags"] == ["v*"]
    assert rel["permissions"] == {"contents": "read"}

    build_job = rel["jobs"]["build"]
    assert "id-token" not in (build_job.get("permissions") or {})
    build_runs = "\n".join(str(s.get("run", "")) for s in build_job["steps"])
    assert "twine check --strict" in build_runs

    pypi_job = rel["jobs"]["pypi"]
    assert pypi_job["needs"] == "build"
    pypi_env = pypi_job["environment"]
    assert (pypi_env["name"] if isinstance(pypi_env, dict) else pypi_env) == "pypi"
    assert pypi_job["permissions"] == {"id-token": "write"}

    npm_job = rel["jobs"]["npm"]
    assert npm_job["needs"] == "pypi"
    npm_env = npm_job["environment"]
    assert (npm_env["name"] if isinstance(npm_env, dict) else npm_env) == "npm"
    assert npm_job["permissions"] == {"contents": "read", "id-token": "write"}

    setup_node_steps = [s for s in npm_job["steps"] if "actions/setup-node@" in str(s.get("uses", ""))]
    assert len(setup_node_steps) == 1
    assert setup_node_steps[0]["with"]["node-version"] == "24"
    assert "registry-url" not in setup_node_steps[0]["with"]

    npm_runs = "\n".join(str(s.get("run", "")) for s in npm_job["steps"])
    assert "npm install -g npm@latest" in npm_runs
    assert "E404" in npm_runs
    assert "npm publish --access public" in npm_runs
    assert "--provenance" not in npm_runs

    dependabot = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    assert dependabot["version"] == 2
    ecosystems = {u["package-ecosystem"] for u in dependabot["updates"]}
    assert {"pip", "github-actions"} <= ecosystems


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

    repo_blob_re = re.compile(
        r"^https://(?:github\.com/Sreejesh06/warmknock/(?:blob|tree)/main|raw\.githubusercontent\.com/Sreejesh06/warmknock/main)/([^?#]+)"
    )

    assert len(targets) >= 15
    for target in targets:
        if target.startswith(("http://", "https://", "mailto:")):
            m_repo = repo_blob_re.match(target)
            if m_repo:
                rel_repo = m_repo.group(1)
                assert (ROOT / rel_repo).exists(), f"Broken repo URL in README.md: {target!r}"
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

    # Catches secret prefixes, host paths, blocked tokens, and runtime source handle leaks
    sandbox = tmp_path / "sandbox_repo"
    (sandbox / "warmknock").mkdir(parents=True)
    bad_key = "ghp_" + ("A" * 28)
    bad_host_path = "/" + "Users" + "/alice/secret.txt"
    legacy_tok = "proof" + "reach"
    ref_tok = "ia" + "rt"
    handle_tok = "sreejesh" + "06"
    (sandbox / "warmknock" / "leak.py").write_text(
        f'TOKEN = "{bad_key}"\nPATH = "{bad_host_path}"\nLEGACY = "{legacy_tok}"\nREF = "{ref_tok}"\nOWNER = "{handle_tok}"\n',
        encoding="utf-8",
    )
    (sandbox / "outreach.db").write_bytes(b"sqlite")
    (sandbox / "profile.json.bak").write_text("{}", encoding="utf-8")

    found = mod.check_repository(sandbox)
    assert any("credential token" in item for item in found)
    assert any("host path" in item for item in found)
    assert any(legacy_tok in item for item in found)
    assert any(ref_tok in item for item in found)
    assert any("personal handle hardcoded in runtime source" in item for item in found)
    assert any("outreach.db" in item for item in found)
    assert any("profile.json.bak" in item for item in found)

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
