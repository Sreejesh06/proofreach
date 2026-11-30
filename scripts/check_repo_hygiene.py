#!/usr/bin/env python3
"""Repository hygiene, secret, and source-isolation check for CI and git pre-push hooks.

Uses 16-character SHA-256 prefix digests for blocked internal/meta identifiers so the gate
never embeds disallowed tokens in plaintext inside the repository itself.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[1]

# 16-char SHA-256 digests of disallowed single tokens (@mentions, internal sprint/meta/legacy names).
_BLOCKED_TOKEN_DIGESTS: frozenset[str] = frozenset(
    {
        "040b2677edcbadb2", "0d5c60c86da81f9b", "131522f758e3295f", "15ee1bac6f4169e8",
        "1868680df72de4e7", "1bd0b09552ad390b", "2594ffdb18d8b48c", "26b6a38fc6a27bab",
        "293fc678c351ead8", "2bcfe5ff13f646fa", "2cc44ed3ee2c6e75", "32783cef30bc23d9",
        "329d42f26b41100b", "3509d9cc0060b61a", "3587e7f42b4668c3", "39a0447e15b1a85a",
        "3af4866f15cd49a1", "4797099122c856c4", "492e2d206c6bb05e", "4a65b12c8270e964",
        "4d796d0c34559055", "4ea08bfb7b9d1e1c", "4f6cd747218d32d8", "5069d79ee5f18c46",
        "56394a5a1e8aeb5d", "580bf7bc3e1ac756", "59184c5ebca31130", "5d3496fd0a289fac",
        "5eb422a060084c22", "6434d8feb445904c", "678f2abedc3a07a2", "6aabff6886bf6dd3",
        "75348dc2f26cf086", "777196432cd55d87", "77e90976fb8f2aa6", "7bf9eb082eb95e0d",
        "80cd52f0305e39c9", "86b46a4511ad3ba8", "8acbdfc9bb564fec", "90c30abc9a1156fe",
        "9ade37e1c4cd7dc1", "9ddd6194a8fd03fe", "a13d5025daeeebb9", "a747712305baf33f",
        "b0a98997f791f8d3", "ba69e05b4aea2095", "bbcaf9912c0f6bee", "c040028bedc7b881",
        "c1be78c874ab20bd", "c69904b7d3233040", "c9714c9c00fed9f9", "ca5d561213b3ad7c",
        "cd4b58ad4767962b", "d0db50c4294fa3ca", "dedc8010adeecc9b", "e03763dfe735388f",
        "e4cb3b7ff5a4b388", "e9a8fcbbe3162dca", "ed39bb85d6ff0f41", "f199d7c631e450aa",
        "f1ca7e58b9b0da4b", "f2a5a707b6285adc", "f3192b7056b4ae34", "f523236c7361a8d9",
        "f65d6077232030fd", "f660f0ac281a461f", "f8573718c2ca0ba3", "fba6317bc9f40d32",
    }
)

# 16-char SHA-256 digests of disallowed adjacent two-word phrases.
_BLOCKED_BIGRAM_DIGESTS: frozenset[str] = frozenset(
    {
        "08114ec6155088ae", "24068bda4872c564", "2c5ec561f8616efc", "32c5dad4905416c3",
        "3f5cb416c457c75f", "47fd39f2799a83d4", "543e0c06ced41bf2", "60589c7c12c5f05e",
        "6f97915cf8576020", "86d2437bfe2962dd", "94bf7818e76d8ac4", "af36b367124ae867",
        "b44826849801bcda", "b48e9005d5d3809d", "b9715c383155da21", "cb4cb6ae89e8efef",
        "e0c74c777548c45d", "fe979723a8e70bb1",
    }
)

# Author handle digest enforced to stay absent from runtime `warmknock/` and `main.py`.
_SOURCE_IDENTITY_DIGEST = "3ec708aa444c3da8"

_TOKEN_RE = re.compile(r"@?[a-z0-9][a-z0-9_-]*")
_WORD_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
_SECRET_RE = re.compile(
    r"(?:AI[z]aSy[A-Za-z0-9_-]{20,}|GOCS[P]X-[A-Za-z0-9_-]{16,}|21st_[s]k_[A-Za-z0-9_-]{12,}|"
    r"gh[p]_[A-Za-z0-9]{24,}|sk-an[t]-[A-Za-z0-9_-]{20,})"
)
_HOST_PATH_RE = re.compile(r"/User[s]/[A-Za-z0-9_.-]+/")
_DISALLOWED_FILE_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".mp4", ".mov", ".gif", ".pyc")
_BINARY_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".woff", ".woff2", ".pdf", ".ico")


def _digest16(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _candidate_tokens(text_lower: str) -> Iterable[str]:
    for match in _TOKEN_RE.finditer(text_lower):
        tok = match.group(0)
        yield tok
        stripped = tok.lstrip("@")
        if stripped != tok:
            yield stripped
        for sub in re.split(r"[-_]+", stripped):
            if len(sub) >= 4:
                yield sub
        m_prefix = re.match(r"^(test_[a-z]+\d)_", stripped)
        if m_prefix:
            yield m_prefix.group(1)


def scan_text_for_violations(text: str, *, label: str, check_source_identity: bool = False) -> list[str]:
    errors: list[str] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        sec = _SECRET_RE.search(raw_line)
        if sec:
            errors.append(f"{label}:{line_no}: leaked credential token prefix ({sec.group(0)[:8]}...)")

        if _HOST_PATH_RE.search(raw_line):
            errors.append(f"{label}:{line_no}: hardcoded local host path")

        low = raw_line.lower()
        for cand in _candidate_tokens(low):
            dig = _digest16(cand)
            if dig in _BLOCKED_TOKEN_DIGESTS:
                errors.append(f"{label}:{line_no}: disallowed internal/meta token '{cand}'")
                break
            if check_source_identity and dig == _SOURCE_IDENTITY_DIGEST or (
                check_source_identity and any(_digest16(cand[:n]) == _SOURCE_IDENTITY_DIGEST for n in range(6, len(cand) + 1))
            ):
                errors.append(f"{label}:{line_no}: personal handle hardcoded in runtime source '{cand}'")
                break

        words = _WORD_RE.findall(low)
        for idx in range(len(words) - 1):
            pair = f"{words[idx]} {words[idx + 1]}"
            if _digest16(pair) in _BLOCKED_BIGRAM_DIGESTS:
                errors.append(f"{label}:{line_no}: disallowed meta phrase '{pair}'")
                break
    return errors


def _iter_repo_files(root: Path) -> list[Path]:
    git_dir = root / ".git"
    if git_dir.exists():
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            rels = [p.decode("utf-8", errors="replace") for p in proc.stdout.split(b"\x00") if p]
            return [root / r for r in rels if (root / r).is_file()]

    out: list[Path] = []
    skip_dirs = {
        ".git",
        "__pycache__",
        ".pytest_cache",
        ".venv",
        "venv",
        ".mypy_cache",
        ".ruff_cache",
        "build",
        "dist",
        "node_modules",
    }
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.endswith(".egg-info")]
        base = Path(dirpath)
        for fname in filenames:
            if fname == ".DS_Store":
                continue
            out.append(base / fname)
    return sorted(out)


def check_repository(root: Path, *, check_commits: bool = False) -> list[str]:
    root = root.resolve()
    self_path = Path(__file__).resolve()
    violations: list[str] = []

    for fpath in _iter_repo_files(root):
        rel = fpath.relative_to(root).as_posix()
        rel_lower = rel.lower()

        if rel in (".env", "credentials.json", "token.json", "profile.json", "profile.json.bak", "npm/LICENSE"):
            violations.append(f"{rel}: private configuration/credential or transient pack file must not be tracked")
            continue
        if rel_lower.endswith(_DISALLOWED_FILE_SUFFIXES):
            violations.append(f"{rel}: binary/database/video artifact ({Path(rel).suffix}) must not be tracked")
            continue

        for cand in _candidate_tokens(rel_lower):
            if _digest16(cand) in _BLOCKED_TOKEN_DIGESTS:
                violations.append(f"{rel}: disallowed filename/path token '{cand}'")
                break

        if fpath.resolve() == self_path or rel_lower.endswith(_BINARY_SUFFIXES):
            continue

        try:
            content = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        is_runtime_source = rel == "main.py" or rel.startswith("warmknock/")
        violations.extend(
            scan_text_for_violations(content, label=rel, check_source_identity=is_runtime_source)
        )

    if check_commits and (root / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(root), "log", "--no-merges", "--format=%h%x09%an%x09%B%x1e"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            for entry in proc.stdout.split("\x1e"):
                entry = entry.strip()
                if not entry:
                    continue
                parts = entry.split("\t", 2)
                if len(parts) != 3:
                    continue
                sha, author, msg = parts
                author_clean = author.strip().lower()
                msg_clean = msg.strip()
                is_bot = author_clean == "dependabot[bot]" or author_clean.endswith("[bot]")
                if not is_bot and re.search(r"[A-Z]", msg_clean):
                    violations.append(f"commit {sha}: commit message contains uppercase characters")
                violations.extend(
                    scan_text_for_violations(msg_clean, label=f"commit {sha}", check_source_identity=False)
                )

    return violations


def install_pre_push_hook(root: Path) -> Path:
    git_dir = root / ".git"
    if not git_dir.is_dir():
        raise RuntimeError(f"No .git directory found at {git_dir}")
    hook_path = git_dir / "hooks" / "pre-push"
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    hook_script = (
        "#!/usr/bin/env sh\n"
        "set -eu\n"
        "python3 scripts/check_repo_hygiene.py --check-commits\n"
    )
    hook_path.write_text(hook_script, encoding="utf-8")
    hook_path.chmod(hook_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return hook_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify repository hygiene, source isolation, and commit discipline.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Repository root directory to scan.")
    parser.add_argument("--check-commits", action="store_true", help="Also audit git commit messages.")
    parser.add_argument("--install-hook", action="store_true", help="Install .git/hooks/pre-push guard.")
    args = parser.parse_args(argv)

    if args.install_hook:
        installed = install_pre_push_hook(args.root.resolve())
        print(f"Installed pre-push hygiene hook at {installed}")
        return 0

    issues = check_repository(args.root, check_commits=args.check_commits)
    if issues:
        for item in issues:
            print(f"HYGIENE FAIL: {item}", file=sys.stderr)
        return 1

    print("Repository hygiene check passed (0 issues).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
