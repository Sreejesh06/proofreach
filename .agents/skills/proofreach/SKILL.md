---
name: proofreach
description: >-
  Run proof-first startup engineering outreach, public technical signal harvesting,
  unclaimed tiny-fix GitHub issue scanning, sandboxed local Typst architecture
  teardown PDFs, founder call battlecards, and draft-only Gmail/CRM workflows.
  Use when the user asks to discover seed startups, inspect engineering signals,
  find a starter open-source issue or broken docs link, generate a technical
  teardown PDF, draft a zero-slop cold email, prep for a founder call, or sync
  outreach stages to SQLite, Google Sheets, or Streak CRM.
license: MIT
compatibility: Claude Code, Cursor, Codex, Antigravity, Windsurf, OpenCode
metadata:
  author: Sreejesh06
  version: "0.3.0"
---

# Proofreach Agent Skill (`npx skills add Sreejesh06/proofreach`)

Proofreach helps engineers, students, and open-source contributors replace mass ATS auto-apply spam with **verified engineering proof-of-work**: live technical signal harvesting, local ~80ms Typst teardown PDFs, deterministic tiny-fix discovery, and human-reviewed draft-only Gmail handoffs.

## Zero-API-Key Agent Mode (How to Run Inside Coding Agents)

When running inside Claude Code, Cursor, Codex, Windsurf, or Antigravity, **you (the host coding agent) act as the reasoning engine** — the user needs **$0 LLM API keys**! Call the `proofreach-mcp` tools (or deterministic CLI commands) in sequence:

1. **Ensure Verified Candidate Profile (`profile.json`):**
   - Check if `profile.json` exists. If not, run:
     ```bash
     python main.py init --resume <path/to/cv.pdf> --github <github_handle> --yes
     ```
2. **Discover or Inspect Target Startup Signals:**
   - MCP: `discover_startups(source="yc", regions="Remote", limit=5)` -> `inspect_company_signals(url="https://...")` -> `find_tiny_fixes(url_or_repo="https://...")`.
   - CLI: `python main.py tiny-fix https://target-startup.com`
3. **Human Observation Gate (IKEA Anchor):**
   - Ask the user for a 1-line personal observation from trying the startup's product, docs, or repo (`human_note`), or surface the top verified `tiny_fix` candidate for confirmation.
4. **Synthesize Grounded Dossier & Compile Sandboxed Typst PDF:**
   - Call `generate_teardown_pdf(...)` passing a `CompanyResearch`-compatible dictionary (`company_stand`, `realtime_signals`, `stack_and_architecture`, `flaws_and_gaps`, `contribution_plan`, `call_questions`, `email_format_archetype`, `alignment_rationale`, `email_subject`, `email_body`) and one of the 4 anti-fingerprint themes (`auto`, `stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`).
5. **Self-Correcting Anti-Slop Email Staging:**
   - Call `draft_outreach_email(...)`. If it returns `status: "rejected"`, read `violations` and `fix_hint`, revise the draft immediately (trimming to `70–95 words`, removing any AI slop or markdown, adding a low-friction 15-min call or permissionless PDF offer), and re-submit until `status == "staged"`.

## Non-Negotiable Safety & Craftsmanship Rules

1. **Sacred Draft-Only Invariant:** Never send emails automatically and never auto-open GitHub issues or pull requests. Only stage Gmail drafts (`users.drafts.create`), emit 1-click `https://mail.google.com/mail/?view=cm&fs=1` links, or write local `PATCH_BRIEF.md` files.
2. **Strict Provenance Grounding:** Every project URL, metric, and issue number cited in a PDF or email must appear verbatim in `profile.json` or live harvested signals. Never invent benchmarks or links.
3. **Hard Gate on `--mode oss-first-pr`:** Open-source maintainers ban cold AI proposals from zero-commit strangers. Never run `mode="oss-first-pr"` unless the user supplies a real merged/open GitHub PR URL (`--pr-url https://github.com/<org>/<repo>/pull/<N>`), and always preserve the automatic AI-usage disclosure footer.
4. **Daily Craftsmanship Cap & `.edu` Protection:** Respect `MAX_DRAFTS_PER_DAY = 10` (`<= 5/day` recommended on `.edu` / `.ac.in` university accounts, plain-text Touch #1 with PDF offered on reply).

## CLI Quick Reference

- `python main.py init --resume cv.pdf --github <handle>` — Verified 60-second profile setup
- `python main.py tiny-fix <url-or-owner/repo>` — Scan unclaimed 0-PR issues, `/docs` 404s & stale pins -> `fixes/<slug>/PATCH_BRIEF.md`
- `python main.py research <url> --mode internship|freelance-audit|oss-first-pr|hackathon-sponsor --theme auto --note "..."` — Compile local Typst PDF + draft + 1-click Gmail Compose URL
- `python main.py prep <domain>` — 15-minute founder reply call-prep battlecard
- `python main.py studio` — Launch localhost 3-pane triage UI at `http://127.0.0.1:7842`
- `proofreach-mcp` — Start the 6-tool Model Context Protocol server over stdio
