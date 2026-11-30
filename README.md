<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
  <img alt="warmknock: warm engineering outreach grounded in open issues and docs" src="assets/banner-light.svg" width="100%">
</picture>

<br>

[![CI](https://github.com/Sreejesh06/warmknock/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Release v0.4.0](https://img.shields.io/badge/release-v0.4.0-C85A32.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-231E1C.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-6E655F.svg)](pyproject.toml)
[![MCP Server](https://img.shields.io/badge/MCP-warmknock--mcp-C85A32.svg)](#b-mcp-server)
[![Agent Skill](https://img.shields.io/badge/skill-npx_skills_add-6E655F.svg)](.agents/skills/warmknock/SKILL.md)
[![Sponsor](https://img.shields.io/badge/sponsor-GitHub_Sponsors-C85A32.svg)](https://github.com/sponsors/Sreejesh06)

<p>
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#how-it-works"><strong>How it works</strong></a> ·
  <a href="#modes-and-typst-layouts"><strong>Modes &amp; Layouts</strong></a> ·
  <a href="#safety-defaults"><strong>Safety Defaults</strong></a> ·
  <a href="docs/ARCHITECTURE.md"><strong>Architecture</strong></a> ·
  <a href="docs/DEPLOYMENT.md"><strong>Deploy</strong></a> ·
  <a href="docs/SPONSORING.md"><strong>Sponsor</strong></a>
</p>

</div>

`warmknock` reads a seed startup's open GitHub issues, `/docs`, `/changelog`, and Hacker News threads, compiles a 1-page Typst engineering brief locally in ~80ms, checks the prose with a 19-rule linter, and stages a 70-to-95-word plain-text draft in Gmail without ever sending mail automatically.

---

## Quickstart

No Google Cloud OAuth setup is needed for default runs. Pick the workflow that matches your environment.

### (A) Coding agent skill

Run discovery, unclaimed-issue scanning, local Typst compilation, and prose lint checks inside Claude Code, Cursor, Codex, Windsurf, or Antigravity with `$0` in extra LLM API keys:

```bash
npx skills add Sreejesh06/warmknock
```

Prompt your coding agent:

> *"Use `warmknock` to initialize my profile from `cv.pdf` and GitHub `@yourhandle`, scan `https://linear.app` for open engineering issues, and stage an internship draft."*

### (B) MCP server

Start the 7-tool stdio server (`discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, `lint_draft`, `draft_outreach_email`, `sync_crm`) directly via `uvx`:

```bash
uvx --from warmknock warmknock-mcp
```

Or add it to `.cursor/mcp.json` / `mcp_config.json`:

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

With Node.js instead, use `"command": "npx", "args": ["-y", "--package", "warmknock", "warmknock-mcp"]`
(it still needs [uv](https://docs.astral.sh/uv/) or pipx installed, and pins the matching PyPI release).

### (C) Standalone CLI and localhost studio

Generate `profile.json` from your resume PDF and GitHub handle. Pick any launcher; they all run the same CLI:

| You have | Run | Notes |
| :--- | :--- | :--- |
| [uv](https://docs.astral.sh/uv/) | `uvx warmknock init --resume cv.pdf --github you` | nothing to install; latest release each time |
| Node.js | `npx warmknock init --resume cv.pdf --github you` | needs uv or pipx; pinned to the npm version |
| uv, used daily | `uv tool install warmknock && warmknock init --resume cv.pdf --github you` | upgrade with `uv tool upgrade warmknock` |
| pipx | `pipx install warmknock && warmknock init --resume cv.pdf --github you` | |

Your files live in `~/.warmknock/` (`profile.json`, `.env` with `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`, the
database, and generated PDFs), never inside the installed package. `init` creates `.env` there from the template on
first run. Set `WARMKNOCK_HOME=/some/folder` to use another folder; running inside a folder that contains a
`profile.json` uses that folder, so a source checkout keeps working as before.

Scan a target startup, compile a 1-page brief, and review the draft locally before opening Gmail:

```bash
# 1. Check open GitHub issues with 0 open PRs, /docs 404s, and outdated package pins
warmknock tiny-fix https://kestrel.dev

# 2. Collect public signals, compile an 80ms Typst PDF, and draft a 75-word email
warmknock research https://kestrel.dev --mode internship --note "reproduced retry race in python sdk #142"

# 3. Review draft, prose lint warnings, and PDF on 127.0.0.1:7842, then open Gmail Compose
warmknock studio
```

---

## How it works

<div align="center">
  <img src="assets/architecture.svg" alt="warmknock pipeline: 01 Profile allowlist -> 02 Live engineering scan -> 03 Sandboxed Typst brief -> 04 Lint and Gmail draft" width="100%">
</div>

1. **Profile allowlist (`warmknock init`):** Extracts visible text and hidden LaTeX `/Annots` `/URI` links from `cv.pdf` via `pypdf`, queries GitHub REST for your public repositories, READMEs, and merged external pull requests, and writes an allowlist of verified URLs and metrics to `profile.json` (`chmod 0600`). Claims or URLs absent from your resume and GitHub history are stripped.
2. **Unclaimed-issue and docs scan (`warmknock tiny-fix`):** Pulls `<25`-person teams from YC (`yc-oss`), Launch HN, Ask HN (*Who is Hiring?*), Product Hunt, and forwarded job-alert emails (LinkedIn, Naukri, Internshala). `tiny-fix` checks linked GitHub repos for open issues with `0` cross-referenced open PRs, broken `/docs` `404` links, and stale PyPI/npm install pins.
3. **SSRF-guarded scraping and stealth fallback:** Blocks private, loopback, link-local, and cloud-metadata IPs (`169.254.169.254`) on every HTTP hop and strips hidden HTML/CSS prompt-injection nodes (`display:none`, `visibility:hidden`, `opacity:0`, `aria-hidden="true"`, `<template>`, comments). When a stealth startup has almost no public docs or repos, `warmknock` skips guesswork and drafts a short 65-word builder intro.
4. **80ms sandboxed Typst PDF (`warmknock/pdf_renderer.py`):** Passes structured JSON via `typst.compile(..., sys_inputs={"payload": ...}, root=<empty_tmp_dir>)` into one of four `.typ` templates offline. Untrusted strings containing `#`, `$`, or `#include` are decoded strictly as JSON data with zero host filesystem read paths.
5. **Prose lint, Studio review, and CRM tracking:** Built-in `warmknock lint` checks drafts across 19 prose and formatting rules before staging. `warmknock studio` serves the pre-compiled React, TypeScript, GSAP, and Lenis interface from `warmknock/static/site/` (source in [`web/`](web)) on `127.0.0.1:7842` without needing Node at runtime, guarded by `Host`, `Origin`, CSRF, and nonce CSP headers to preview Typst PDFs, edit copy, open Gmail Web Compose (`mail.google.com/mail/?view=cm`), and sync stages to SQLite, Google Sheets (`sync-sheet`), or Streak (`sync-streak`).

---

## Modes and Typst layouts

### Outreach modes (`--mode`)

| Mode Flag | Audience | Signal Focus & Guardrails | Output |
| :--- | :--- | :--- | :--- |
| `--mode internship` *(default)* | CS students, new grads, and SWEs pitching `<25`-person teams | Open SDK/docs issues, Launch HN and YC stack signals, recipient timezone window | 30-day contribution brief PDF + `70-95` word founder email |
| `--mode freelance-audit` | Independent engineers pitching scoped weekend engagements | SDK retry/async bugs, missing MCP servers, docs friction, concrete 48-hour deliverables | Technical audit PDF + scoped deliverable note |
| `--mode oss-first-pr` | Contributors reaching out to CNCF, Linux Foundation, and OSS maintainers | Hard-gated behind `--pr-url`. Requires an existing submitted PR and appends a tool-usage disclosure line | Maintainer design context PDF linked to your PR |
| `--mode hackathon-sponsor` | University hackathon organizers and student engineering clubs | Developer API surface, workshop topics, and prize-track fit | Technical sponsorship and hacker-track brief PDF |

### Typst layouts (`--theme`)

`warmknock` compiles PDFs locally via the self-contained `typst` wheel in ~80ms and selects one of four layouts deterministically using `sha256(user:domain)` (or an explicit `--theme` flag):

| Theme ID | Layout Structure | Good Fit For |
| :--- | :--- | :--- |
| `stripe_rfc` | Technical RFC metadata table, left-bordered summary box, numbered headers, and timeline pills | API, fintech, infrastructure, and developer tools |
| `linear_minimal` | Warm umber two-column left-rail engineering brief with generous whitespace and hairline rules | Product SaaS, design engineering, and AI tools |
| `academic_systems` | Systems-paper typography (`Libertinus Serif` body with sans headers) and booktabs schedule table | ML research, data systems, compilers, and upstream OSS |
| `arch_matrix` | Two-column header cards paired with an `Open Gap -> First 30 Days -> Shipped Work` table | Scoped audits, SDK patches, and hackathon briefs |

> **Plain-text Touch #1 default:** Initial cold emails stay between `70` and `95` words of plain text with no unsolicited PDF attachments, keeping deliverability clean on Google Workspace. Pass `--attach-pdf` when attaching your Typst brief on warm intros or Touch #2 replies.

---

## CLI reference

```bash
# Build verified profile.json from resume PDF (including LaTeX /Annots links) + GitHub
warmknock init --resume cv.pdf --github Sreejesh06

# Scan unclaimed 0-PR issues, compile research PDF, lint prose, or prep for a founder call
warmknock tiny-fix https://kestrel.dev
warmknock research https://kestrel.dev --mode internship --theme stripe_rfc --note "reproduced issue #88 locally"
warmknock lint draft.txt                          # check a draft or markdown file for filler phrases & clutter
warmknock prep kestrel.dev                        # 15-minute call prep brief with recent repo commits

# Batch discovery + drafting with optional scraping/search adapters (zero-key HTTP default)
warmknock run --limit 5 --source yc               # all | yc | launchhn | hn | producthunt
warmknock run --limit 5 --scraper firecrawl --search tavily

# Localhost review UI (127.0.0.1:7842) and static landing page export
warmknock studio
warmknock export-site

# Pipeline status, mailbox stage tracking, follow-ups, and CRM sync
warmknock status
warmknock track
warmknock followups --dry-run
warmknock sync-sheet
warmknock sync-streak
```

| Flag | Values / Default | Purpose |
| :--- | :--- | :--- |
| `--mode` | `internship` *(default)* · `freelance-audit` · `oss-first-pr` · `hackathon-sponsor` | Outreach mode, word-count bounds, and gates |
| `--theme` | `auto` *(SHA-256)* · `stripe_rfc` · `linear_minimal` · `academic_systems` · `arch_matrix` | Typst PDF layout template |
| `--note` | Free-text string | One-line observation from testing the target product or repo |
| `--pr-url` | `https://github.com/<org>/<repo>/pull/<n>` | Required pull request URL before `--mode oss-first-pr` runs |
| `--scraper` | `http` *(default, 0 keys)* · `firecrawl` · `jina` | Optional JS-rendering `/docs` scraper (`FIRECRAWL_API_KEY` / `JINA_API_KEY`) |
| `--search` | `default` / `hn` *(HN + RSS, 0 keys)* · `tavily` · `serpapi` | Optional search adapter (`TAVILY_API_KEY` / `SERPAPI_API_KEY`) |
| `--attach-pdf` | `false` *(default)* | Attaches compiled Typst PDF via `multipart/mixed` MIME in `GmailDraftClient` |
| `--lowercase` | `false` *(default: sentence case)* | Opt-in lowercase email style (preserves case inside URLs) |

---

## Safety defaults

1. **Draft-only by code:** `GmailDraftClient` contains zero `messages.send` or `drafts.send` calls, verified in CI. Default runs open a pre-filled Gmail Web Compose URL (`mail.google.com/mail/?view=cm`) without requiring Gmail OAuth scopes.
2. **10-draft daily ceiling and `.edu` protection:** Enforces `MAX_DRAFTS_PER_DAY = 10`, verifies MX records before drafting, skips role addresses (`support@`, `billing@`, `noreply@`), and warns when a university `.edu` or `.ac.in` address is configured in `profile.json`.
3. **Zero browser-cookie scraping:** Never automates LinkedIn or reads browser cookies. All signals come from public feeds (`yc-oss`, HN Algolia, GitHub REST, RSS, public `/docs`) or job alerts forwarded to your own inbox.
4. **19-rule prose linter (`warmknock lint`):** Built-in linear-time linter catches filler phrases, puffery, weak verbs, binary contrasts, colon reveals, and formatting clutter before a draft is staged.
5. **SSRF and Typst sandbox isolation:** Rejects loopback, RFC1918, CGNAT, and cloud-metadata IPs on every redirect hop, and compiles Typst templates inside an empty temporary root directory.

---

## Static showcase hosting (`$0/month` Cloudflare Workers)

`warmknock export-site` outputs a self-contained static bundle in `docs/site/` (`index.html`, `_headers`, `/assets/*`, `/fonts/*`, `/logos/*`, `/mascot/*`, `/backdrops/*`). Root [`wrangler.jsonc`](wrangler.jsonc) deploys that directory to **Cloudflare Workers Static Assets** on the Workers Free plan with zero Worker script invocations, unlimited static asset requests, strict `Content-Security-Policy` and `! Cache-Control` immutable asset headers, and zero paid bindings:

```bash
# Local workerd runtime preview on http://127.0.0.1:8788
npm --prefix web ci && npm --prefix web run build && npm --prefix web run sync-site
warmknock export-site
npm --prefix web run cf:dev

# One-command live deploy to *.workers.dev (or automatic CI via CLOUDFLARE_API_TOKEN)
npm --prefix web exec -- wrangler login && npm --prefix web run cf:deploy
```

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) and [`.github/workflows/deploy-cloudflare.yml`](.github/workflows/deploy-cloudflare.yml) for GitHub Actions secrets and custom domain setup.

---

## Sponsors and ecosystem adapters

`warmknock` is MIT-licensed, local-first, and free to run. Sponsors support ongoing maintenance, test suites, and optional `--scraper` and `--search` provider adapters in [`warmknock/providers.py`](warmknock/providers.py) while keeping zero-key HTTP, HN Algolia, and RSS defaults built in. See [`docs/SPONSORING.md`](docs/SPONSORING.md), [`.github/FUNDING.yml`](.github/FUNDING.yml), or [GitHub Sponsors](https://github.com/sponsors/Sreejesh06).

---

## Development

```bash
git clone https://github.com/Sreejesh06/warmknock.git
cd warmknock
uv venv && source .venv/bin/activate
uv pip install -e . --group dev
pytest -q
(cd npm && npm test)                 # the npx launcher

# Optional: typecheck and rebuild the React + TypeScript + Vite Studio UI (Node 22+)
cd web && npm ci && npm run build
```

Tests run offline against deterministic fixtures (`profile.example.json`, `.env.example`), covering Typst sandbox isolation, SSRF and hidden-DOM stripping, prose lint ReDoS bounds, Studio CSRF/CSP headers, and draft-only Gmail invariants. See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), and [`SECURITY.md`](SECURITY.md).

---

## License

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg">
  <img alt="warmknock" src="assets/logo-light.svg" height="28">
</picture>

Released under the [MIT License](LICENSE). Copyright (c) 2026 [Sreejesh S (`@Sreejesh06`)](https://github.com/Sreejesh06).
