---
name: proofreach
description: >-
  Run proof-first startup engineering outreach, public technical signal harvesting,
  unclaimed GitHub issue scanning, sandboxed local Typst architecture note PDFs,
  19-rule prose lint checks, founder call prep briefs, and draft-only Gmail/CRM
  workflows. Use when the user asks to discover seed startups, inspect engineering
  signals, find an unclaimed starter issue or broken docs link, generate a technical
  note PDF, draft or lint a cold email, prep for a founder call, or sync outreach
  stages to SQLite, Google Sheets, or Streak CRM.
license: MIT
compatibility: Claude Code, Cursor, Codex, Antigravity, Windsurf, OpenCode
metadata:
  author: Sreejesh06
  version: "0.3.0"
---

# Proofreach Agent Skill (`npx skills add Sreejesh06/proofreach`)

Proofreach helps engineers, students, and open-source contributors contact under-25-person startup teams with verified engineering work: live public signal collection, ~80ms local Typst technical notes, unclaimed GitHub issue discovery, 19-rule prose linting, and human-reviewed Gmail drafts.

## Zero-API-Key Agent Workflow

When running inside Claude Code, Cursor, Codex, Windsurf, or Antigravity, you (the host coding agent) run the reasoning pass so the user needs `$0` in external LLM API keys. Call the `proofreach-mcp` tools (or CLI commands) in order:

1. **Verify Candidate Profile (`profile.json`):**
   - Check whether `profile.json` exists. If missing, run:
     ```bash
     proofreach init --resume <path/to/cv.pdf> --github <github_handle> --yes
     ```
2. **Collect Target Startup Signals & Unclaimed Issues:**
   - MCP: `discover_startups(source="yc", regions="Remote", limit=5)` -> `inspect_company_signals(url="https://...")` -> `find_tiny_fixes(url_or_repo="https://...")`.
   - CLI: `proofreach tiny-fix https://kestrel.dev`
3. **Ask for One Concrete Observation:**
   - Ask the user for one sentence on what caught their eye while testing the startup's product, `/docs`, or repo (`human_note`), or confirm the top unclaimed issue from `find_tiny_fixes`.
4. **Compile Sandboxed Local Typst PDF:**
   - Call `generate_teardown_pdf(...)` with a `CompanyResearch` dictionary (`company_stand`, `realtime_signals`, `stack_and_architecture`, `flaws_and_gaps`, `contribution_plan`, `call_questions`, `email_format_archetype`, `alignment_rationale`, `email_subject`, `email_body`) and one of the 4 Typst themes (`auto`, `stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`).
5. **Lint Prose & Stage Draft:**
   - Write direct, concrete sentences tied to real mechanisms, issue numbers, or shipped systems (avoid throat-clearing openers, binary contrasts, dramatic colon reveals, trailing `-ing` commentary, em-dashes, and hype words).
   - Call `lint_draft(text=..., context="short")` or `draft_outreach_email(...)`. If `draft_outreach_email` returns `status: "rejected"`, inspect `lint_issues`, `violations`, and `fix_hint`, tighten the flagged lines while keeping the user's natural voice, and re-submit until `status == "staged"`.

## Safety Rules

1. **Draft-Only Mail & Local Patch Briefs:** Never send emails automatically and never auto-open GitHub issues or pull requests. Only stage Gmail drafts (`users.drafts.create`), emit `https://mail.google.com/mail/?view=cm&fs=1` links, or write local `fixes/<slug>/PATCH_BRIEF.md` files.
2. **Strict Provenance Grounding:** Every project URL, metric, and issue number cited in a PDF or email must appear verbatim in `profile.json` or live collected signals. Never invent benchmarks or links.
3. **Hard Gate on `--mode oss-first-pr`:** Never run `mode="oss-first-pr"` unless the user supplies an existing GitHub PR URL (`--pr-url https://github.com/<org>/<repo>/pull/<N>`), and keep the automatic tool-usage disclosure footer.
4. **Daily Cap & `.edu` Protection:** Respect `MAX_DRAFTS_PER_DAY = 10` (`<= 5/day` recommended on `.edu` or `.ac.in` campus accounts, plain-text Touch #1 with the PDF offered on reply).

## CLI Quick Reference

- `proofreach init --resume cv.pdf --github <handle>`: Build verified `profile.json` from resume PDF + GitHub
- `proofreach tiny-fix <url-or-owner/repo>`: Scan unclaimed 0-PR issues, `/docs` 404s & stale pins -> `fixes/<slug>/PATCH_BRIEF.md`
- `proofreach research <url> --mode internship|freelance-audit|oss-first-pr|hackathon-sponsor --theme auto --note "..."`: Compile local Typst PDF + draft + Gmail Compose URL
- `proofreach lint <file-or-text>`: Check outreach drafts or markdown docs for filler phrases, weak verbs, and clutter
- `proofreach prep <domain>`: Generate a 15-minute founder call prep brief
- `proofreach studio`: Launch localhost review UI at `http://127.0.0.1:7842`
- `proofreach-mcp`: Start the 7-tool Model Context Protocol server over stdio
