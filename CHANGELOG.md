# Changelog

All notable changes to `proofreach` are documented in this file.

## [1.2.0] - 2026-11-29

### Added
- **Bauhaus & Risograph Design System (`src/studio.py`, `docs/site/index.html`, `main.py export-site`):** Rebuilt all localhost Studio routes (`/`, `/overview`, `/triage`, `/pipeline`, `/slop-check`) and added `proofreach export-site` using warm newsprint (`#f0e9d8`) and charcoal (`#12110f`) surfaces, `3px`/`2px` architectural ink rules, `[ BRACKETED MONO ]` navigation, `32x32` `1.6px` round-cap SVG icons, procedural Bayer 4x4 pixel-dithered `<canvas>` signal rings, keyboard shortcuts (`?`), inline CSRF-protected stage updates (`/api/stage/update`), and live `<15ms` `no-ai-slop` inspection (`/api/check-slop`).
- **Offline SIL OFL Webfonts (`src/static/fonts/`, `docs/site/fonts/`, `pyproject.toml`):** Vendored variable `AtkinsonHyperlegibleNext.woff2` and `AtkinsonHyperlegibleMono.woff2` with their SIL Open Font License (`OFL.txt` / `LICENSE`), served locally under `font-src 'self'` CSP with zero external font requests.
- **5th Typst Engineering Note Theme (`src/themes/bauhaus_riso.typ`, `src/pdf_renderer.py`):** Added `--theme bauhaus_riso` (and the 5th Studio PDF tab) compiling 1-page engineering notes on warm `#f0e9d8` newsprint with spine-linked circular `01`-`05` section badges inside the isolated Typst sandbox.

## [1.1.0] - 2026-11-29

### Added
- **`no-ai-slop` Pattern Engine (`src/slop_guard.py`, `.agents/skills/no-ai-slop/`):** Bundled Peter Yang's MIT-licensed `no-ai-slop` skill (`SKILL.md`, `eval.md`, `LICENSE`) and added linear-time (`O(N)`, ReDoS-safe) detectors for 19 prose and formatting patterns (`banned_words`, `empty_phrases`, `empty_adverbs`, `throat_clearing`, `faux_insight`, `binary_contrast`, `negative_listing`, `colon_reveal`, `superficial_ing`, `importance_puffery`, `interpretive_metadiscourse`, `weasel_attribution`, `fake_strong_verbs`, `rhetorical_setup`, `dramatic_fragment`, `summary_ending`, `emoji_heading`, `decorative_bold`, and `em_dash_overuse`), ignoring fenced code blocks and URLs while preserving natural human phrasing (`"I think"`, `"maybe"`).
- **CLI & MCP Slop Auditing (`main.py check-slop`, `src/mcp_server.py`):** Added `proofreach check-slop <path_or_text>` (`--context auto|short|document`, `--json`) and the 7th MCP tool `detect_ai_slop`, plus structured `slop_findings` in `draft_outreach_email` and live named-pattern feedback in `proofreach studio`.
- **Humanized Research & Playbook Prompts (`src/research.py`, `src/playbooks.py`, `src/outreach/generator.py`):** Rewrote drafting prompts and call-prep sheets around concrete mechanisms, active verbs, and the portability test.

## [1.0.0] - 2026-11-29

### Added
- **Ecosystem Provider Adapters (`src/providers.py`, `src/config.py`, `.env.example`):** Optional pluggable `--scraper http|firecrawl|jina` and `--search default|hn|tavily|serpapi` adapters with pre-call SSRF validation, hidden DOM/comment prompt-injection stripping, `api_key=` / `Bearer` log redaction, and automatic zero-key fallback to built-in HTTP, HN Algolia, and RSS harvesters.
- **Installable Console Entrypoints (`pyproject.toml`):** Full PEP 621 / `setuptools` packaging exposing `proofreach` (`uv tool install proofreach`) and `proofreach-mcp` (`uvx --from proofreach proofreach-mcp`) with bundled `src/themes/*.typ` package data.
- **GitHub Actions CI Matrix (`.github/workflows/ci.yml`):** Automated verification across Python 3.11 and 3.13 covering editable installation, `proofreach --help`, `proofreach-mcp --help`, zero-identity-leak source checks, and the full offline `pytest` suite.
- **Open-Source Sustainability & Launch Kit (`.github/FUNDING.yml`, `docs/SPONSORING.md`, `docs/LAUNCH_KIT.md`, `README.md`):** Updated `v1.0.0` documentation with responsive dark/light `<picture>` SVG brand assets, architecture diagram, demo preview GIF, ecosystem sponsor tiers, and multi-channel launch kit.

## [0.3.0] - 2026-11-29

### Added
- **Coding-Agent Skill & MCP Server (`.agents/skills/proofreach/SKILL.md`, `src/mcp_server.py`):** `npx skills add Sreejesh06/proofreach` Agent Skill + `proofreach-mcp` stdio server (`mcp 1.x` & `2.x` compatible) exposing `discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, self-correcting `draft_outreach_email`, and `sync_crm` for zero-API-key workflows inside Claude Code, Cursor, Codex, and Antigravity.
- **"Ship a Tiny Fix First" Scanner (`src/tiny_fix.py`, `main.py tiny-fix`):** Deterministic SSRF-safe scanner finding unclaimed open GitHub issues (`0` open cross-referenced PRs), broken `/docs` & `README` `404`/`410` links, and stale PyPI/npm package pins -> local `fixes/<slug>/PATCH_BRIEF.md`.
- **4 Persona Playbooks & 15-Min Call Battlecard (`src/playbooks.py`, `main.py prep`):** `--mode internship | freelance-audit | oss-first-pr | hackathon-sponsor` (hard-gating `oss-first-pr` behind `--pr-url https://github.com/<org>/<repo>/pull/<N>` + automatic AI-usage disclosure footer) and `python main.py prep <domain>` founder call prep sheets.
- **Internshala Job-Alert Parser (`src/sourcing/job_alerts.py`, `#82`):** Parses Internshala internship/job alert emails with tracking query stripping and `Work From Home -> Remote` normalization.
- **Localhost 3-Zone Triage Studio (`src/studio.py`, `main.py studio`):** Zero-build web UI bound strictly to `127.0.0.1:7842` with DNS-rebinding `Host` guard, `Origin` + `hmac.compare_digest` CSRF protection, strict CSP nonces, dark/light `@design-systems` styling, live word-count & anti-slop meters, 4-theme embedded PDF switcher, focus-safe keyboard shortcuts (`j`/`k`/`t`/`o`/`e`/`Esc`), and 1-click `[Open in Gmail Compose ↗]`.

## [0.2.0] - 2026-11-29

### Added
- **Universal `Profile` v2 (`src/profile.py`):** Dynamic `shipped_systems`, `proof_metrics`, `voice` (`"natural"` default or `"lowercase"`), `touch1_max_words` (`95`), and `email`, with bidirectional backward compatibility for v1 `profile.json` files.
- **60-Second Verified Onboarding (`src/onboarding.py`, `main.py init`):** `python main.py init --resume <pdf> --github <handle>` extracting visible text + hidden `/Annots` `/URI` hyperlinks via `pypdf` alongside live GitHub repositories, README excerpts, and merged external PR counts, guarded by URL & metric provenance allowlisting.
- **Sandboxed Local Typst PDF Engine (`src/pdf_renderer.py`, `src/themes/*.typ`):** ~80ms local PDF compilation across 4 anti-fingerprint themes (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) selected deterministically via `sha256(user:domain)` or `--theme`, isolated inside an empty `root=` sandbox with pure JSON `sys.inputs.payload` (`rendercv #598` hardened).
- **Zero-CASA Gmail Web Compose & Send-Window Advisor (`src/compose.py`):** 1-click `mail.google.com/mail/?view=cm&fs=1` URL generator with strict `%20` percent-encoding, recipient IANA timezone send-window calculator, and `.edu` / `.ac.in` university mail safety advisories.
- **MIME PDF Attachments & Velocity Guardrail (`src/outreach/gmail_client.py`):** Real `multipart/mixed` PDF attachment support (`--attach-pdf`), `MAX_DRAFTS_PER_DAY = 10` daily craftsmanship cap, and `0600` private permissions on OAuth token and profile files.
- **SSRF & Prompt-Injection Hardening (`src/net_safety.py`, `src/intelligence/scraper.py`):** Scheme, loopback, link-local (`169.254.169.254`), RFC1918/CGNAT/ULA, and per-hop `3xx` redirect SSRF blocking, plus stripping of HTML comments, `<template>`, `[hidden]`, `[aria-hidden="true"]`, and hidden CSS styles.

### Fixed
- Removed all single-user hardcoded names, emails, and repository links from `src/gdocs_client.py`, `src/research.py`, and `src/sheets_tracker.py`.
- Fixed transient `ScrapeError` handling in `src/pipeline.py` (`seedreach #80`) so timeouts and `5xx`/`429` responses return retryable `"error"` instead of permanently skipping leads.

## [0.1.0] - 2026-11-28

### Added
- Initial baseline release with startup sourcing (`YC`, `Launch HN`, `HN`, `Product Hunt`, job alerts), live technical signal harvesting, styled Google Docs proposals, draft-only Gmail guardrails, Google Sheets tracker, and Streak CRM sync.
