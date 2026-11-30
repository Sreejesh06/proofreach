"""Tests for `warmknock/prose_lint.py`, `warmknock lint` CLI, `lint_draft` MCP tool, and ReDoS bounds."""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from warmknock import cli as cli_main
from warmknock import mcp_server
from warmknock.playbooks import validate_playbook_draft
from warmknock.prose_lint import CLIENT_LINT_RULES, detect_prose_issues, format_prose_report
from warmknock.research import RESEARCH_SYSTEM_PROMPT

ROOT = Path(__file__).resolve().parent.parent  # repository root


@pytest.mark.parametrize(
    ("sample", "expected_pattern"),
    [
        ("We leverage a cutting-edge RAG pipeline to empower developers.", "banned_words"),
        ("At the end of the day, in today's world, speed matters.", "empty_phrases"),
        ("Fundamentally, this queue design changes tail latency.", "empty_adverbs"),
        ("Here's the thing, retries without jitter amplify outages.", "throat_clearing"),
        ("Here's what nobody tells you: connection pools leak under cancellation.", "faux_insight"),
        ("What most people miss is how fast retry storms exhaust ephemeral ports.", "faux_insight"),
        ("What everyone gets wrong about seed hiring is portal volume.", "faux_insight"),
        ("This isn't a resume bot. It's an engineering outreach engine.", "binary_contrast"),
        ("It's not a mail-merge script. It's a local research engine.", "binary_contrast"),
        ("It\u2019s not a toy. It\u2019s a production indexer.", "binary_contrast"),
        ("Cold email isn't dead. It's noisy.", "binary_contrast"),
        ("Seed startups don't have a talent shortage, they have a signal shortage.", "binary_contrast"),
        ("Here\u2019s the thing, it\u2019s worth noting how retries behave.", "throat_clearing"),
        ("Not a mail-merger. Not a scraper. A local research tool.", "negative_listing"),
        ("Not a wrapper. An engine.", "negative_listing"),
        ("The best part: it compiles in 80ms offline.", "colon_reveal"),
        ("The release adds WAL compaction, highlighting the team's focus on scale.", "superficial_ing"),
        ("This release stands as a testament to years of systems work.", "importance_puffery"),
        ("That last part matters more than it sounds when debugging prod.", "interpretive_metadiscourse"),
        ("Industry reports suggest that seed teams hire from warm referrals.", "weasel_attribution"),
        ("The service serves as a centralized hub for webhook events.", "fake_strong_verbs"),
        ("What if I told you most cold emails get archived in 3 seconds?", "rhetorical_setup"),
        ("Ship the patch. That's it. That's the whole thing.", "dramatic_fragment"),
        ("In conclusion, fixing issue 42 will cut p99 latency in half.", "summary_ending"),
        ("Overall, the queue patch reduced memory pressure across workers.", "summary_ending"),
        ("## ⚡ Quickstart Guide\n\nRun pytest locally.", "emoji_heading"),
        ("The worker **polls** the queue and **writes** snapshots every 5 seconds.", "decorative_bold"),
        ("- **Latency:** The worker **polls** the queue and **writes** snapshots every 5s.", "decorative_bold"),
        ("Tested your SDK today — saw a retry race on Python 3.13.", "em_dash_overuse"),
    ],
)

def test_detect_prose_issues_catches_each_named_pattern(sample: str, expected_pattern: str):
    issues = detect_prose_issues(sample, context="short")
    patterns = {f.pattern for f in issues}
    assert expected_pattern in patterns, f"Expected {expected_pattern!r} in {patterns} for {sample!r}"
    report = format_prose_report(issues)
    assert expected_pattern in report
    assert "Fix:" in report


def test_detect_prose_issues_preserves_human_voice_code_and_urls():
    clean_human_email = (
        "Hi Maya,\n\n"
        "Tested Orbital's Python SDK on arm64 this morning and hit issue 142 when worker tasks cancel mid-batch. "
        "I think the asyncio shield drops the inner future before flushing the buffer, maybe only when max_inflight > 1.\n\n"
        "To be honest, I ran into the same bug building my Rust/Python queue at https://github.com/alex/cutting-edge-game-changer "
        "and cut p99 retry spikes from 420ms to 18ms. Wrote up a 1-page note on a fix - open to a 15-min call next week?\n\n"
        "Alex"
    )
    assert detect_prose_issues(clean_human_email, context="short") == []

    # Sentence-case after colon & bare startup domains must not false-positive
    assert detect_prose_issues("The result: Latency dropped from 40ms to 4ms.", context="short") == []
    assert detect_prose_issues("Studied harness.io and paradigm.xyz and elevate.dev/docs.", context="short") == []
    assert detect_prose_issues("Alex\ngithub.com/alex/cutting-edge-engine | seamless.io", context="short") == []

    # Fenced code blocks and inline `code` containing flagged words/emojis/bold are skipped
    doc_with_code = (
        "# Architecture Notes\n\n"
        "Use `delve` to debug Go binaries locally (`go install github.com/go-delve/delve/cmd/dlv@latest`).\n\n"
        "```markdown\n"
        "## ⚡ Thrilled by this game-changer — it's not X, it's Y!\n"
        "We **leverage** **robust** **synergy** in conclusion.\n"
        "```\n\n"
        "One em dash — used deliberately in a longer technical document — stays within the 1-2 limit.\n"
    )
    assert detect_prose_issues(doc_with_code, context="document") == []

    # 3+ em dashes in a document are flagged
    over_dashed_doc = "# Doc\n\nFirst — second — third — fourth.\n"
    assert any(f.pattern == "em_dash_overuse" for f in detect_prose_issues(over_dashed_doc, context="document"))


def test_redos_linear_time_under_50ms_on_50kb_adversarial_inputs():
    adversarial_inputs = [
        "word " * 10_000 + "!",
        "not a x. " * 5_000,
        "**bold** " * 5_000,
        "a, " * 20_000,
        "a." * 25_000 + "z",
        "a." * 20_000 + "com",
        "this is not " + ("very " * 10_000) + "slow!",
        "```python\n" + ("delve leverage seamless\n" * 2_500),
    ]
    for payload in adversarial_inputs:
        assert len(payload) >= 40_000
        t0 = time.process_time()
        detect_prose_issues(payload)
        elapsed_ms = (time.process_time() - t0) * 1000.0
        assert elapsed_ms < 50.0, f"ReDoS budget exceeded: {elapsed_ms:.2f}ms on payload len={len(payload)}"

    assert len(CLIENT_LINT_RULES) >= 15
    for rule in CLIENT_LINT_RULES:
        compiled = re.compile(rule["regex"], re.I)
        t0 = time.perf_counter()
        compiled.search(("word " * 1_000)[:4096])
        assert (time.perf_counter() - t0) * 1000.0 < 15.0


def test_cli_lint_and_mcp_lint_draft_and_enametoolong_safety(tmp_path: Path):
    runner = CliRunner()
    strip_ansi = lambda s: re.sub(r"\x1b\[[0-9;]*m", "", s)

    # 1. Long inline text (>4096 chars > POSIX PATH_MAX) never raises ENAMETOOLONG
    long_clean_inline = ("Built a deterministic WAL index in Rust that cut p99 read tail from 42ms to 6ms. " * 70).strip()
    assert len(long_clean_inline) > 5_000
    res_long = runner.invoke(cli_main.app, ["lint", long_clean_inline])
    assert res_long.exit_code == 0
    assert "CLEAN" in strip_ansi(res_long.output)

    # 2. Flagged inline draft exits 1 and names exact patterns + JSON mode works
    flagged_inline = "Here's the thing: we leverage cutting-edge synergy — game-changer!"
    res_bad = runner.invoke(cli_main.app, ["lint", flagged_inline, "--json"])
    assert res_bad.exit_code == 1
    parsed = json.loads(res_bad.output)
    assert parsed["clean"] is False
    assert {"throat_clearing", "banned_words", "em_dash_overuse"} <= {f["pattern"] for f in parsed["issues"]}

    # 3. File scanning works cleanly
    draft_file = tmp_path / "draft.txt"
    draft_file.write_text("Tested issue 19 on macOS and reproduced the socket leak in 4 lines of Python.\n", encoding="utf-8")
    assert runner.invoke(cli_main.app, ["lint", str(draft_file)]).exit_code == 0

    # 4. MCP `lint_draft` registered & LFI-safe (`text="/etc/passwd"` treated strictly as literal string)
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert "lint_draft" in {t.name for t in tools}

    lfi_probe = mcp_server.lint_draft(text="/etc/passwd")
    assert lfi_probe["status"] == "ok"
    assert lfi_probe["clean"] is True
    assert "root:" not in lfi_probe["report"]

    mcp_bad = mcp_server.lint_draft(text="This isn't a toy. It's a paradigm shift.")
    assert mcp_bad["clean"] is False
    assert {"binary_contrast", "banned_words"} <= set(mcp_bad["patterns"])

    # 5. Playbook validator returns structured `lint_issues`
    lint = validate_playbook_draft(
        "Quick question",
        "Hi Ada,\n\nHere's the thing, this isn't a resume pitch, it's a note on an intern role and a 15-min call next week.\n\nAlex",
    )
    assert lint["valid"] is False
    assert any(f["pattern"] == "throat_clearing" for f in lint["lint_issues"])


def test_public_docs_and_prompts_pass_prose_lint():
    for rel in (
        "README.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "CODE_OF_CONDUCT.md",
        "docs/ARCHITECTURE.md",
        "docs/SPONSORING.md",
        ".agents/skills/warmknock/SKILL.md",
    ):
        content = (ROOT / rel).read_text(encoding="utf-8")
        issues = detect_prose_issues(content, context="document")
        assert issues == [], f"Unexpected prose lint warnings in {rel}: {issues}"

    assert detect_prose_issues(RESEARCH_SYSTEM_PROMPT, context="short") == []
