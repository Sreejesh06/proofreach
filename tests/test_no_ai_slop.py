"""Sprint 4 (v1.1.0) tests for `src/slop_guard.py`, `check-slop` CLI, `detect_ai_slop` MCP tool, and ReDoS safety."""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

import main as cli_main
from src import mcp_server
from src.config import ROOT
from src.playbooks import validate_playbook_draft
from src.research import RESEARCH_SYSTEM_PROMPT
from src.slop_guard import CLIENT_SLOP_RULES, detect_slop, format_slop_report


def test_no_ai_slop_skill_bundle_and_peter_yang_mit_license():
    skill_dir = ROOT / ".agents" / "skills" / "no-ai-slop"
    skill_md = skill_dir / "SKILL.md"
    eval_md = skill_dir / "eval.md"
    lic = skill_dir / "LICENSE"

    assert skill_md.is_file()
    assert eval_md.is_file()
    assert lic.is_file()

    lic_text = lic.read_text(encoding="utf-8")
    assert "MIT License" in lic_text
    assert "Copyright (c) 2026 Peter Yang" in lic_text

    parts = skill_md.read_text(encoding="utf-8").split("---", 2)
    meta = yaml.safe_load(parts[1])
    assert meta["name"] == "no-ai-slop"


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
def test_detect_slop_catches_each_named_pattern(sample: str, expected_pattern: str):
    findings = detect_slop(sample, context="short")
    patterns = {f.pattern for f in findings}
    assert expected_pattern in patterns, f"Expected {expected_pattern!r} in {patterns} for {sample!r}"
    report = format_slop_report(findings)
    assert expected_pattern in report
    assert "Fix:" in report


def test_detect_slop_high_precision_preserves_human_voice_code_and_urls():
    clean_human_email = (
        "Hi Maya,\n\n"
        "Tested Orbital's Python SDK on arm64 this morning and hit issue 142 when worker tasks cancel mid-batch. "
        "I think the asyncio shield drops the inner future before flushing the buffer, maybe only when max_inflight > 1.\n\n"
        "To be honest, I ran into the same bug building my Rust/Python queue at https://github.com/alex/cutting-edge-game-changer "
        "and cut p99 retry spikes from 420ms to 18ms. Wrote up a 1-page note on a fix - open to a 15-min call next week?\n\n"
        "Alex"
    )
    assert detect_slop(clean_human_email, context="short") == []

    # Sentence-case after colon & bare startup domains (`harness.io`, `paradigm.xyz`, `elevate.dev/docs`) must NOT false-positive!
    assert detect_slop("The result: Latency dropped from 40ms to 4ms.", context="short") == []
    assert detect_slop("Studied harness.io and paradigm.xyz and elevate.dev/docs.", context="short") == []
    assert detect_slop("Alex\ngithub.com/alex/cutting-edge-engine | seamless.io", context="short") == []

    # Fenced code blocks and inline `code` containing slop words/emojis/bold are ignored
    doc_with_code = (
        "# Architecture Notes\n\n"
        "Use `delve` to debug Go binaries locally (`go install github.com/go-delve/delve/cmd/dlv@latest`).\n\n"
        "```markdown\n"
        "## ⚡ Thrilled by this game-changer — it's not X, it's Y!\n"
        "We **leverage** **robust** **synergy** in conclusion.\n"
        "```\n\n"
        "One em dash — used deliberately in a longer technical document — stays within the 1-2 limit.\n"
    )
    assert detect_slop(doc_with_code, context="document") == []

    # 3+ em dashes in a document ARE flagged
    over_dashed_doc = "# Doc\n\nFirst — second — third — fourth.\n"
    assert any(f.pattern == "em_dash_overuse" for f in detect_slop(over_dashed_doc, context="document"))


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
        detect_slop(payload)
        elapsed_ms = (time.process_time() - t0) * 1000.0
        assert elapsed_ms < 50.0, f"ReDoS budget exceeded: {elapsed_ms:.2f}ms on payload len={len(payload)}"

    # Client JS regexes exported to Studio also compile cleanly in Python/ECMA-compatible syntax
    assert len(CLIENT_SLOP_RULES) >= 15
    for rule in CLIENT_SLOP_RULES:
        compiled = re.compile(rule["regex"], re.I)
        t0 = time.perf_counter()
        compiled.search(("word " * 1_000)[:4096])
        assert (time.perf_counter() - t0) * 1000.0 < 15.0


def test_cli_check_slop_and_mcp_detect_ai_slop_and_enametoolong_safety(tmp_path: Path):
    runner = CliRunner()
    strip_ansi = lambda s: re.sub(r"\x1b\[[0-9;]*m", "", s)

    # 1. Long inline text (>4096 chars > POSIX PATH_MAX) must NEVER raise OSError [Errno 63] ENAMETOOLONG!
    long_clean_inline = ("Built a deterministic WAL index in Rust that cut p99 read tail from 42ms to 6ms. " * 70).strip()
    assert len(long_clean_inline) > 5_000
    res_long = runner.invoke(cli_main.app, ["check-slop", long_clean_inline])
    assert res_long.exit_code == 0
    assert "CLEAN" in strip_ansi(res_long.output)

    # 2. Slop inline draft exits 1 and names exact pattern + JSON mode works
    slop_inline = "Here's the thing: we leverage cutting-edge synergy — game-changer!"
    res_slop = runner.invoke(cli_main.app, ["check-slop", slop_inline, "--json"])
    assert res_slop.exit_code == 1
    parsed = json.loads(res_slop.output)
    assert parsed["clean"] is False
    assert {"throat_clearing", "banned_words", "em_dash_overuse"} <= {f["pattern"] for f in parsed["findings"]}

    # 3. File scanning works cleanly
    draft_file = tmp_path / "draft.txt"
    draft_file.write_text("Tested issue 19 on macOS and reproduced the socket leak in 4 lines of Python.\n", encoding="utf-8")
    assert runner.invoke(cli_main.app, ["check-slop", str(draft_file)]).exit_code == 0

    # 4. MCP `detect_ai_slop` registered & LFI-safe (`text="/etc/passwd"` treated strictly as literal string, never file read!)
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert "detect_ai_slop" in {t.name for t in tools}

    lfi_probe = mcp_server.detect_ai_slop(text="/etc/passwd")
    assert lfi_probe["status"] == "ok"
    assert lfi_probe["clean"] is True
    assert "root:" not in lfi_probe["report"]

    mcp_slop = mcp_server.detect_ai_slop(text="This isn't a toy. It's a paradigm shift.")
    assert mcp_slop["clean"] is False
    assert {"binary_contrast", "banned_words"} <= set(mcp_slop["patterns"])

    # 5. Playbook validator returns structured `slop_findings`
    lint = validate_playbook_draft(
        "Quick question",
        "Hi Ada,\n\nHere's the thing, this isn't a resume pitch, it's a note on an intern role and a 15-min call next week.\n\nAlex",
    )
    assert lint["valid"] is False
    assert any(f["pattern"] == "throat_clearing" for f in lint["slop_findings"])


def test_touched_sprint4_markdown_and_prompts_are_zero_slop():
    for rel in (".agents/skills/proofreach/SKILL.md", "CHANGELOG.md"):
        content = (ROOT / rel).read_text(encoding="utf-8")
        findings = detect_slop(content, context="document")
        assert findings == [], f"Unexpected slop in {rel}: {findings}"

    assert detect_slop(RESEARCH_SYSTEM_PROMPT, context="short") == []
