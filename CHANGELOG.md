# Changelog

All notable changes to `warmknock` are documented in this file.

## [0.5.0] - 2026-11-30

### Added
- **PyPI and npm distribution (`pyproject.toml`, `npm/`, `.github/workflows/release.yml`, `docs/RELEASING.md`):** `uvx warmknock`, `npx warmknock`, `uv tool install warmknock`, and `pipx install warmknock` run the CLI; `uvx --from warmknock warmknock-mcp` or `npx -y --package warmknock warmknock-mcp` start the MCP server. The npm package is a zero-dependency Node 18+ launcher with cross-platform Windows and POSIX runner probing and byte-clean `stdio` forwarding to `uvx` or `pipx` at the matching PyPI release. Tagged `v*` releases verify `twine check --strict` and publish to PyPI and npm via OIDC trusted publishing.
- **Setup diagnostics and CLI startup (`warmknock doctor`, `warmknock --version`):** Added `warmknock doctor` (and `warmknock doctor --json`) to check the active data folder, `profile.json`, LLM API key, local Typst compiler, SQLite writability, and optional Google OAuth files, alongside `warmknock --version`, deferred heavy imports for fast `--help` and `--version` startup, MCP `serverInfo.version` reporting, and automatic `.env` creation from the packaged template on `warmknock init`.

### Changed
- **User data folder and permissions (`warmknock/config.py`):** `profile.json`, `.env`, OAuth tokens, `outreach.db`, `research/`, and `fixes/` resolve to `$WARMKNOCK_HOME`, the current directory when `./profile.json` exists there, or `~/.warmknock/` (`%USERPROFILE%\.warmknock` on Windows) with `0700` directory and atomic `0600` file permissions on POSIX instead of writing next to installed code. `export-site --output-dir` and `export --csv` stay relative to the current directory.
- **Package layout (`warmknock/`):** Moved the Python package from `src/` to `warmknock/` with `warmknock/cli.py` as the CLI module (`python main.py` still works from a checkout), standardized builds on Hatchling with offline wheel and sdist audit tests, removed `requirements.txt`, and updated `README.md` links and images to absolute URLs for PyPI and npm rendering.

## [0.4.0] - 2026-11-29

### Added
- **Scroll-scrubbed showcase frontend (`web/`, `src/static/site/`, `docs/site/`):** Added a React 19, TypeScript, Vite, GSAP ScrollTrigger, and Lenis single-page showcase with bundled SIL OFL `Instrument Serif`, `Atkinson Hyperlegible Next`, and `Atkinson Hyperlegible Mono` `.woff2` fonts, horizontal 1-page Typst brief previews, diagonal architecture cards, and tiered `prefers-reduced-motion` fallbacks.
- **Cloudflare Workers Static Assets edge configuration (`wrangler.jsonc`, `web/public/_headers`, `.github/workflows/deploy-cloudflare.yml`, `docs/DEPLOYMENT.md`):** Added `$0/month` Workers Free static-asset hosting pointing at `docs/site/` with SPA fallback, strict `Content-Security-Policy` and detached immutable `Cache-Control` headers, offline `cf:dry-run` validation on pull requests, and conditional auto-deploy on `main`.

### Changed
- **WarmKnock package, CLI, MCP, and skill rename (`pyproject.toml`, `.agents/skills/warmknock/SKILL.md`, `src/mcp_server.py`):** Standardized package metadata (`warmknock`), CLI entrypoint (`warmknock = "main:app"`), MCP stdio server (`warmknock-mcp`), and agent skill (`npx skills add Sreejesh06/warmknock`).
- **Warm umber and terracotta Typst palettes (`src/themes/*.typ`, `assets/*.svg`):** Softened PDF body ink to `#231E1C` and `#1F2328` and paired slate-indigo (`#3B527E`), terracotta (`#C85A32`), and honey-amber (`#B86B23`) accents across `stripe_rfc`, `linear_minimal`, `academic_systems`, and `arch_matrix`.
- **Repository hygiene gate (`scripts/check_repo_hygiene.py`, `CODE_OF_CONDUCT.md`):** Added community conduct guidelines and expanded SHA-256 token checks for source isolation.

## [0.3.0] - 2026-11-29

### Added
- **Agent skill and 7-tool MCP server (`.agents/skills/warmknock/SKILL.md`, `src/mcp_server.py`):** Added coding-agent skill metadata and MCP tools over stdio (`discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, `lint_draft`, `draft_outreach_email`, and `sync_crm`) for zero-key workflows in Claude Code, Cursor, Codex, Windsurf, and Antigravity.
- **Unclaimed issue and docs scanner (`src/tiny_fix.py`, `warmknock tiny-fix`):** Scans target GitHub repositories for open issues with `0` cross-referenced open PRs, broken `/docs` `404` links, and outdated PyPI/npm package pins, writing local `fixes/<slug>/PATCH_BRIEF.md` summaries.
- **Built-in 19-rule prose linter (`src/prose_lint.py`, `warmknock lint`, `lint_draft`):** Linear-time (`O(N)`, ReDoS-safe) detector flagging filler vocabulary, empty phrases, throat-clearing openers, binary contrasts, colon reveals, trailing `-ing` clauses, puffery, weak verbs, and formatting clutter while skipping fenced code blocks and URLs.
- **Outreach modes and founder call prep (`src/playbooks.py`, `warmknock prep`):** Added `--mode internship | freelance-audit | oss-first-pr | hackathon-sponsor` (requiring `--pr-url` and automatic tool disclosure on `oss-first-pr`) plus 15-minute call prep briefs.
- **Localhost review Studio and static site export (`src/studio.py`, `warmknock studio`, `warmknock export-site`):** Loopback-only (`127.0.0.1:7842`) review UI and `docs/site/index.html` exporter with bundled offline SIL OFL `Atkinson Hyperlegible Next` and `Atkinson Hyperlegible Mono` `.woff2` fonts (`font-src 'self'`), DNS-rebinding `Host` checks, and `Origin` + CSRF protection.
- **Optional scraping/search adapters and CI packaging (`src/providers.py`, `pyproject.toml`, `.github/workflows/ci.yml`):** Added opt-in `--scraper http|firecrawl|jina` and `--search default|hn|tavily|serpapi` adapters with zero-key HTTP/HN/RSS fallbacks, console entrypoints (`warmknock`, `warmknock-mcp`), repository hygiene checks, and Python 3.11/3.13 CI.

## [0.2.0] - 2026-11-26

### Added
- **Verified profile onboarding (`src/onboarding.py`, `src/profile.py`, `warmknock init`):** Extracts visible resume text and hidden PDF `/Annots` `/URI` links via `pypdf` alongside public GitHub repositories, READMEs, and merged external PR counts into an allowlisted `0600` `profile.json`.
- **Sandboxed local Typst PDF renderer (`src/pdf_renderer.py`, `src/themes/*.typ`):** Compiles 1-page engineering briefs in ~80ms across four layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) inside an isolated temporary root with JSON-only `sys.inputs.payload`.
- **Gmail Web Compose URLs and send-window hints (`src/compose.py`, `src/outreach/gmail_client.py`):** Added RFC 3986 `%20`-encoded `mail.google.com/mail/?view=cm` compose links, recipient timezone send windows, `.edu`/`.ac.in` campus account advisories, `multipart/mixed` PDF attachments (`--attach-pdf`), and `MAX_DRAFTS_PER_DAY = 10`.
- **SSRF and hidden-DOM prompt-injection guards (`src/net_safety.py`, `src/intelligence/scraper.py`):** Added scheme, loopback, private-network, link-local (`169.254.169.254`), and per-redirect IP validation plus stripping of hidden HTML/CSS elements before extraction.

## [0.1.0] - 2026-11-22

### Added
- Initial release with public startup discovery (`YC`, `Launch HN`, `Ask HN`, `Product Hunt`, and forwarded job alerts), public technical signal collection, SQLite pipeline state and deduplication, draft-only Gmail staging, mailbox reply tracking, threaded follow-up drafts, Google Sheets sync, and Streak CRM sync.
