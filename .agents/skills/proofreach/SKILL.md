---
name: proofreach
description: >-
  Run proof-first startup engineering outreach, public technical signal harvesting,
  unclaimed tiny-fix GitHub issue scanning, sandboxed local Typst architecture
  teardown PDFs, no-ai-slop editorial checks, founder call prep notes, and
  draft-only Gmail/CRM workflows. Use when the user asks to discover seed startups,
  inspect engineering signals, find a starter open-source issue or broken docs link,
  generate a technical teardown PDF, draft or audit a cold email, prep for a founder
  call, or sync outreach stages to SQLite, Google Sheets, or Streak CRM.
license: MIT
compatibility: Claude Code, Cursor, Codex, Antigravity, Windsurf, OpenCode
metadata:
  author: Sreejesh06
  version: "1.1.0"
---

# Proofreach Agent Skill (`npx skills add Sreejesh06/proofreach`)

Proofreach helps engineers, students, and open-source contributors pitch `<25`-person startup teams with verified engineering work: live public signal harvesting, ~80ms local Typst technical notes, unclaimed GitHub issue discovery, `no-ai-slop` prose auditing, and human-reviewed Gmail drafts.

## Zero-API-Key Agent Workflow

When running inside Claude Code, Cursor, Codex, Windsurf, or Antigravity, you (the host coding agent) run the reasoning pass so the user needs $0 in external LLM API keys. Call the `proofreach-mcp` tools (or CLI commands) in order:

1. **Verify Candidate Profile (`profile.json`):**
   - Check whether `profile.json` exists. If missing, run:
     ```bash
     proofreach init --resume <path/to/cv.pdf> --github <github_handle> --yes
     ```
2. **Harvest Target Startup Signals & Unclaimed Issues:**
   - MCP: `discover_startups(source="yc", regions="Remote", limit=5)` -> `inspect_company_signals(url="https://...")` -> `find_tiny_fixes(url_or_repo="https://...")`.
   - CLI: `proofreach tiny-fix https://target-startup.com`
3. **Ask for One Real Observation:**
   - Ask the user for one sentence on what caught their eye while testing the startup's product, `/docs`, or repo (`human_note`), or confirm the top unclaimed issue from `find_tiny_fixes`.
4. **Compile Sandboxed Local Typst PDF:**
   - Call `generate_teardown_pdf(...)` with a `CompanyResearch` dictionary (`company_stand`, `realtime_signals`, `stack_and_architecture`, `flaws_and_gaps`, `contribution_plan`, `call_questions`, `email_format_archetype`, `alignment_rationale`, `email_subject`, `email_body`) and one of the 4 Typst themes (`auto`, `stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`).
5. **Audit With `no-ai-slop` & Stage Draft:**
   - Read `.agents/skills/no-ai-slop/SKILL.md` for human editing rules (cut throat-clearing, binary contrasts, colon reveals, trailing `-ing` commentary, em-dashes, and hype words; pass the portability test on every sentence).
   - Call `detect_ai_slop(text=..., context="short")` or `draft_outreach_email(...)`. If `draft_outreach_email` returns `status: "rejected"`, inspect `slop_findings`, `violations`, and `fix_hint`, fix the flagged lines without flattening the user's real voice, and re-submit until `status == "staged"`.

## Safety & Craftsmanship Rules

1. **Draft-Only Mail & Local-Only Patch Briefs:** Never send emails automatically and never auto-open GitHub issues or pull requests. Only stage Gmail drafts (`users.drafts.create`), emit 1-click `https://mail.google.com/mail/?view=cm&fs=1` links, or write local `fixes/<slug>/PATCH_BRIEF.md` files.
2. **Strict Provenance Grounding:** Every project URL, metric, and issue number cited in a PDF or email must appear verbatim in `profile.json` or live harvested signals. Never invent benchmarks or links.
3. **Hard Gate on `--mode oss-first-pr`:** Never run `mode="oss-first-pr"` unless the user supplies a real GitHub PR URL (`--pr-url https://github.com/<org>/<repo>/pull/<N>`), and always keep the automatic AI-usage disclosure footer.
4. **Daily Cap & `.edu` Protection:** Respect `MAX_DRAFTS_PER_DAY = 10` (`<= 5/day` recommended on `.edu` or `.ac.in` university accounts, plain-text Touch #1 with the PDF offered on reply).

## CLI Quick Reference

- `proofreach init --resume cv.pdf --github <handle>`: Build verified `profile.json` from resume PDF + GitHub
- `proofreach tiny-fix <url-or-owner/repo>`: Scan unclaimed 0-PR issues, `/docs` 404s & stale pins -> `fixes/<slug>/PATCH_BRIEF.md`
- `proofreach research <url> --mode internship|freelance-audit|oss-first-pr|hackathon-sponsor --theme auto --note "..."`: Compile local Typst PDF + draft + 1-click Gmail Compose URL
- `proofreach check-slop <file-or-text>`: Audit a file or draft against `no-ai-slop` patterns
- `proofreach prep <domain>`: Generate a 15-minute founder call prep sheet
- `proofreach studio`: Launch localhost 3-pane review UI at `http://127.0.0.1:7842`
- `proofreach-mcp`: Start the 7-tool Model Context Protocol server over stdio
