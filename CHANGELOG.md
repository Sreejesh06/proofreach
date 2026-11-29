# Changelog

All notable changes to `proofreach` are documented in this file.

## [0.3.0] - 2026-11-29

### Added
- **Agent skill and 7-tool MCP server (`.agents/skills/proofreach/SKILL.md`, `src/mcp_server.py`):** Added `npx skills add Sreejesh06/proofreach` and `proofreach-mcp` over stdio (`discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, `lint_draft`, `draft_outreach_email`, and `sync_crm`) for zero-key workflows in Claude Code, Cursor, Codex, Windsurf, and Antigravity.
- **Unclaimed issue and docs scanner (`src/tiny_fix.py`, `proofreach tiny-fix`):** Scans target GitHub repositories for open issues with `0` cross-referenced open PRs, broken `/docs` `404` links, and outdated PyPI/npm package pins, writing local `fixes/<slug>/PATCH_BRIEF.md` summaries.
- **Built-in 19-rule prose linter (`src/prose_lint.py`, `proofreach lint`, `lint_draft`):** Linear-time (`O(N)`, ReDoS-safe) detector flagging filler vocabulary, empty phrases, throat-clearing openers, binary contrasts, colon reveals, trailing `-ing` clauses, puffery, weak verbs, and formatting clutter while skipping fenced code blocks and URLs.
- **Outreach modes and founder call prep (`src/playbooks.py`, `proofreach prep`):** Added `--mode internship | freelance-audit | oss-first-pr | hackathon-sponsor` (requiring `--pr-url` and automatic tool disclosure on `oss-first-pr`) plus 15-minute call prep briefs.
- **Localhost review Studio and static site export (`src/studio.py`, `proofreach studio`, `proofreach export-site`):** Loopback-only (`127.0.0.1:7842`) review UI and `docs/site/index.html` exporter styled in a low-glare Warm-Stone Light palette with bundled offline SIL OFL `Atkinson Hyperlegible Next` and `Atkinson Hyperlegible Mono` `.woff2` fonts (`font-src 'self'`), DNS-rebinding `Host` checks, and `Origin` + CSRF protection.
- **Optional scraping/search adapters and CI packaging (`src/providers.py`, `pyproject.toml`, `.github/workflows/ci.yml`):** Added opt-in `--scraper http|firecrawl|jina` and `--search default|hn|tavily|serpapi` adapters with zero-key HTTP/HN/RSS fallbacks, console entrypoints (`proofreach`, `proofreach-mcp`), repository hygiene checks, and Python 3.11/3.13 CI.

## [0.2.0] - 2026-11-26

### Added
- **Verified profile onboarding (`src/onboarding.py`, `src/profile.py`, `proofreach init`):** Extracts visible resume text and hidden PDF `/Annots` `/URI` links via `pypdf` alongside public GitHub repositories, READMEs, and merged external PR counts into an allowlisted `0600` `profile.json`.
- **Sandboxed local Typst PDF renderer (`src/pdf_renderer.py`, `src/themes/*.typ`):** Compiles 1-page engineering notes in ~80ms across four layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) inside an isolated temporary root with JSON-only `sys.inputs.payload`.
- **Gmail Web Compose URLs and send-window hints (`src/compose.py`, `src/outreach/gmail_client.py`):** Added RFC 3986 `%20`-encoded `mail.google.com/mail/?view=cm` compose links, recipient timezone send windows, `.edu`/`.ac.in` campus account advisories, `multipart/mixed` PDF attachments (`--attach-pdf`), and `MAX_DRAFTS_PER_DAY = 10`.
- **SSRF and hidden-DOM prompt-injection guards (`src/net_safety.py`, `src/intelligence/scraper.py`):** Added scheme, loopback, private-network, link-local (`169.254.169.254`), and per-redirect IP validation plus stripping of hidden HTML/CSS elements before extraction.

## [0.1.0] - 2026-11-22

### Added
- Initial release with public startup discovery (`YC`, `Launch HN`, `Ask HN`, `Product Hunt`, and forwarded job alerts), public technical signal collection, SQLite pipeline state and deduplication, draft-only Gmail staging, mailbox reply tracking, threaded follow-up drafts, Google Sheets sync, and Streak CRM sync.
