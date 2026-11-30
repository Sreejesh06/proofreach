---
name: warmknock
description: >-
  Run warm, proof-first startup engineering outreach, public technical signal harvesting,
  unclaimed GitHub issue scanning, sandboxed local Typst architecture brief PDFs,
  19-rule prose lint checks, founder call prep briefs, and draft-only Gmail/CRM
  workflows. Use when the user asks to discover seed startups, inspect engineering
  signals, find an unclaimed starter issue or broken docs link, generate a technical
  brief PDF, draft or lint a cold email, prep for a founder call, or sync outreach
  stages to SQLite, Google Sheets, or Streak CRM.
license: MIT
compatibility: Claude Code, Cursor, Codex, Antigravity, Windsurf, OpenCode
metadata:
  author: Sreejesh06
  version: "0.5.0"
---

# WarmKnock Agent Skill (`npx skills add Sreejesh06/warmknock`)

WarmKnock helps engineers, students, and open-source contributors contact under-25-person startup teams with verified engineering work: live public signal collection, ~80ms local Typst technical briefs, unclaimed GitHub issue discovery, 19-rule prose linting, and human-reviewed Gmail drafts.

## Install & MCP Server Setup

Run the CLI directly with `uvx warmknock <cmd>` (or `npx warmknock <cmd>`), or install it once with `uv tool install warmknock` or `pipx install warmknock`.

User files (`profile.json`, `.env`, `outreach.db`, `research/`, and `fixes/`) live in `~/.warmknock/` (`%USERPROFILE%\.warmknock` on Windows), in `$WARMKNOCK_HOME` when set, or in the current directory when `./profile.json` already exists there.

Configure the 7-tool `warmknock-mcp` stdio server in Claude Desktop (`claude_desktop_config.json`), Cursor (`.cursor/mcp.json`), or Antigravity (`mcp_config.json`) via `uvx`:

```json
{
  "mcpServers": {
    "warmknock": {
      "command": "uvx",
      "args": ["--from", "warmknock", "warmknock-mcp"]
    }
  }
}
```

Or via `npx` (requires Node.js 18+ plus `uv` or `pipx`):

```json
{
  "mcpServers": {
    "warmknock": {
      "command": "npx",
      "args": ["-y", "--package", "warmknock", "warmknock-mcp"]
    }
  }
}
```

In VS Code (`.vscode/mcp.json`), place the same server entry under `"servers"` with `"type": "stdio"`.

## Zero-API-Key Agent Workflow

When running inside Claude Code, Cursor, Codex, Windsurf, or Antigravity, you (the host coding agent) run the reasoning pass so the user needs `$0` in external LLM API keys. Call the `warmknock-mcp` tools (or CLI commands via `uvx warmknock`) in order:

1. **Verify Candidate Profile (`profile.json`):**
   - Check whether `profile.json` exists in `$WARMKNOCK_HOME`, `./profile.json`, or `~/.warmknock/profile.json`. If missing, run:
     ```bash
     uvx warmknock init --resume <path/to/cv.pdf> --github <github_handle> --yes
     ```
2. **Collect Target Startup Signals & Unclaimed Issues:**
   - MCP: `discover_startups(source="yc", regions="Remote", limit=5)` -> `inspect_company_signals(url="https://...")` -> `find_tiny_fixes(url_or_repo="https://...")`.
   - CLI: `uvx warmknock tiny-fix https://kestrel.dev`
3. **Ask for One Concrete Observation:**
   - Ask the user for one sentence on what caught their eye while testing the startup's product, `/docs`, or repo (`human_note`), or confirm the top unclaimed issue from `find_tiny_fixes`.
4. **Compile Sandboxed Local Typst PDF:**
   - Call `generate_teardown_pdf(...)` with a `CompanyResearch` dictionary (`company_stand`, `realtime_signals`, `stack_and_architecture`, `flaws_and_gaps`, `contribution_plan`, `call_questions`, `email_format_archetype`, `alignment_rationale`, `email_subject`, `email_body`) and one of the 4 Typst themes (`auto`, `stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`).
5. **Lint Prose & Stage Draft:**
   - Write direct, concrete sentences tied to real mechanisms, issue numbers, or shipped systems (avoid throat-clearing openers, binary contrasts, dramatic colon reveals, trailing `-ing` commentary, em-dashes, and hype words).
   - Call `lint_draft(text=..., context="short")` or `draft_outreach_email(...)`. If `draft_outreach_email` returns `status: "rejected"`, inspect `lint_issues`, `violations`, and `fix_hint`, tighten the flagged lines while keeping the user's natural voice, and re-submit until `status == "staged"`.

## Safety Rules

1. **Draft-Only Mail & Local Patch Briefs:** Never send emails automatically and never auto-open GitHub issues or pull requests. Only stage Gmail drafts (`users.drafts.create`), emit `https://mail.google.com/mail/?view=cm&fs=1` links, or write local `~/.warmknock/fixes/<slug>/PATCH_BRIEF.md` files (inside the active data folder).
2. **Strict Provenance Grounding:** Every project URL, metric, and issue number cited in a PDF or email must appear verbatim in `profile.json` or live collected signals. Never invent benchmarks or links.
3. **Hard Gate on `--mode oss-first-pr`:** Never run `mode="oss-first-pr"` unless the user supplies an existing GitHub PR URL (`--pr-url https://github.com/<org>/<repo>/pull/<N>`), and keep the automatic tool-usage disclosure footer.
4. **Daily Cap & `.edu` Protection:** Respect `MAX_DRAFTS_PER_DAY = 10` (`<= 5/day` recommended on `.edu` or `.ac.in` campus accounts, plain-text Touch #1 with the PDF offered on reply).

## CLI Quick Reference

- `uvx warmknock init --resume cv.pdf --github <handle>`: Build verified `~/.warmknock/profile.json` from resume PDF + GitHub
- `uvx warmknock doctor` (`--json`): Check data folder, `profile.json`, LLM key, Typst compiler, SQLite database, and optional Google OAuth
- `uvx warmknock tiny-fix <url-or-owner/repo>`: Scan unclaimed 0-PR issues, `/docs` 404s & stale pins -> `~/.warmknock/fixes/<slug>/PATCH_BRIEF.md`
- `uvx warmknock research <url> --mode internship|freelance-audit|oss-first-pr|hackathon-sponsor --theme auto --note "..."`: Compile local Typst PDF + draft + Gmail Compose URL
- `uvx warmknock lint <file-or-text>`: Check outreach drafts or markdown docs for filler phrases, weak verbs, and clutter
- `uvx warmknock prep <domain>`: Generate a 15-minute founder call prep brief
- `uvx warmknock studio`: Launch localhost review UI at `http://127.0.0.1:7842`
- `uvx --from warmknock warmknock-mcp`: Start the 7-tool Model Context Protocol server over stdio
