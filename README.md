<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
  <img alt="proofreach: proof-of-work engineering notes for seed startups. Draft-only." src="assets/banner-light.svg" width="100%">
</picture>

<br>

[![CI](https://github.com/Sreejesh06/proofreach/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Release v1.1.0](https://img.shields.io/badge/release-v1.1.0-2563EB.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-09090B.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-059669.svg)](pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-Ready-2563EB.svg)](#b-mcp-server-claude-desktop-cursor-windsurf-antigravity)
[![Agent Skill](https://img.shields.io/badge/Agent_Skill-npx_skills_add-D97706.svg)](.agents/skills/proofreach/SKILL.md)
[![Sponsor proofreach](https://img.shields.io/badge/Sponsor-%E2%9D%A4_GitHub_Sponsors-2563EB.svg)](https://github.com/sponsors/Sreejesh06)

### Show up in a founder's inbox with a reproducible read on their codebase.

`proofreach` finds hiring seed startups, reads their open GitHub issues, `/docs`, `/changelog`, and Hacker News threads, compiles a local Typst engineering note PDF in ~80ms, and stages a 70-to-95-word plain-text draft in Gmail without ever sending an email on its own.

<br>

<img src="assets/demo-preview.gif" alt="proofreach demo: init from resume and GitHub, live signal scan, 80ms multi-theme Typst PDF, and draft-only studio review" width="900">

<p>
  <a href="#three-ways-to-start-in-60-seconds"><strong>Quickstart (60s)</strong></a> ·
  <a href="#four-playbooks-and-four-typst-themes"><strong>Playbooks &amp; Themes</strong></a> ·
  <a href="#safety-invariants"><strong>Safety Invariants</strong></a> ·
  <a href="docs/ARCHITECTURE.md"><strong>Architecture</strong></a> ·
  <a href="docs/LAUNCH_KIT.md"><strong>Launch Story</strong></a> ·
  <a href="docs/SPONSORING.md"><strong>Sponsor</strong></a>
</p>

</div>

---

## Three ways to start in 60 seconds

No Google Cloud OAuth project is required. Pick the setup that matches how you work.

### (A) Coding agent skill (Claude Code, Cursor, Codex, Windsurf, Antigravity)

Run discovery, unclaimed-issue scanning, Typst PDF compilation, and Peter Yang's `no-ai-slop` lint pass inside the coding agent you already pay for, with `$0` in extra LLM API keys:

```bash
npx skills add Sreejesh06/proofreach
```

Then prompt your agent:

> *"Use `proofreach` to initialize my profile from `cv.pdf` and GitHub `@yourhandle`, scan `https://linear.app` for open engineering gaps, and stage an internship draft."*

---

### (B) MCP server (Claude Desktop, Cursor, Windsurf, Antigravity)

Start the `proofreach` MCP server with `uvx` (`discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, `detect_ai_slop`, `draft_outreach_email`, `sync_crm`):

```bash
uvx --from proofreach proofreach-mcp
```

Or drop it into `mcp_config.json` / `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "proofreach": {
      "command": "uvx",
      "args": ["--from", "proofreach", "proofreach-mcp"]
    }
  }
}
```

---

### (C) Standalone CLI and localhost studio

Install globally with `uv` (or `pipx install proofreach`) and build your verified `profile.json` from your resume PDF and GitHub handle:

```bash
uv tool install proofreach && proofreach init --resume cv.pdf --github you
```

Scan a target startup, compile your note, and review the draft before it touches Gmail:

```bash
# 1. Scan a startup's public GitHub issues (0 open PRs), /docs 404s, and stale package pins
proofreach tiny-fix https://example-startup.com

# 2. Gather public signals, compile an 80ms Typst PDF, and draft a 70-95 word email
proofreach research https://example-startup.com --mode internship --note "reproduced retry race in python sdk #142"

# 3. Inspect draft, slop audit, and PDF side by side on 127.0.0.1:7842, then open Gmail Compose
proofreach studio
```

---

## Why proof-of-work beats auto-apply bots

When a 12-person seed startup posts a remote engineering role on LinkedIn or Ashby, auto-apply bots dump 1,500 keyword-rewritten resumes into the queue within 48 hours. Small teams rarely dig through that pile. Founders reply to the engineer who read `/docs`, reproduced open issue `#142` in their Python SDK, connected it to a similar system they already shipped, and sketched out what they would build in their first 30 days.

Doing that legwork by hand takes roughly three hours of tab-switching per startup. `proofreach` automates the public reconnaissance and PDF typesetting while keeping your own technical judgment and the final Send button in your hands.

| Dimension | ATS Auto-Appliers (`AIHawk`, `Simplify+`, `LazyApply`) | B2B Outbound Sequencers (`Clay`, `Apollo`, `Instantly`) | Generic GPT Mail-Mergers (`Backdoor AI`, Chrome tools) | `proofreach` (`v1.1.0`) |
| :--- | :--- | :--- | :--- | :--- |
| **Where it looks** | Crowded ATS portals (800-2,500 applicants per listing) | Purchased contact databases (often stale on new YC batches) | Static funded-startup directories | Newly launched `<25`-person teams on YC, Launch HN, Ask HN, Product Hunt, and forwarded job alerts |
| **Primary signals** | Keywords copied from the job description | Funding announcements (*"Congrats on your $4M seed!"*) | Homepage marketing copy | Open GitHub issues with `0` open PRs, `/docs`, `/changelog`, HN Algolia threads, and RSS |
| **Attached work** | Reworded resume and generic cover letter | None (75-word sales pitch) | Plain-text email | ~80ms sandboxed Typst engineering note PDF and `PATCH_BRIEF.md` |
| **Template fatigue** | Same LLM phrasing across thousands of forms | Spintax variations from burner domains | One shared prompt template | 4 distinct Typst layouts (`sha256` rotated), `no-ai-slop` lint gate, and a human `--note` anchor |
| **Account safety** | Browser automation risks LinkedIn bans and C&Ds | Tracking pixels hurt personal Gmail deliverability | Often auto-sends or asks for broad Gmail OAuth | Zero browser scraping, `drafts.create` or `view=cm` compose URLs only, `<=10/day` hard cap |
| **Cost** | `$15/wk` to `$99/mo` subscriptions | `$185` to `$495+/mo` SaaS | `$29/mo` or DIY Google Cloud OAuth verification | MIT open source (`$0` LLM cost via coding agent skill or MCP) |

---

## How proofreach works

<div align="center">
  <img src="assets/architecture.svg" alt="proofreach system architecture: Public Signals -> Tiny-Fix & Architecture Harvester -> 80ms Typst RFC PDF -> Draft-Only Gmail / Studio + CRM" width="100%">
</div>

1. **Profile verification (`proofreach init`):** Uses `pypdf` to read both visible text and hidden LaTeX `/Annots` `/URI` hyperlinks from `cv.pdf`, fetches your public repositories, READMEs, and merged external pull requests through the GitHub REST API, and writes an allowlist of verified URLs and metrics to `profile.json` (`chmod 0600`). Any URL or metric absent from your resume and GitHub history is stripped before drafting.
2. **Startup discovery and `tiny-fix` scan:** Pulls `<25`-person startups from YC (`yc-oss`), Launch HN, Ask HN (*Who is Hiring?*), Product Hunt, and job-alert emails forwarded from LinkedIn, Naukri, or Internshala. `proofreach tiny-fix` then checks the company's GitHub org for open issues with `0` open cross-referenced PRs, dead `/docs` links (`404`s, skipping anti-bot `403`s), and outdated package pins in install snippets against PyPI and npm.
3. **Filtered scraping and honest fallback:** Strips hidden DOM prompt-injection traps (`display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, `aria-hidden="true"`, `<template>`, HTML comments) and blocks private, loopback, and cloud-metadata IPs (`169.254.169.254`) on every HTTP hop including redirects. If a stealth startup has no public docs or repos, `proofreach` skips fake architecture guesswork and writes a plain 65-word builder intro instead.
4. **80ms sandboxed Typst PDF compilation:** Passes structured JSON through `typst.compile(..., sys_inputs={"payload": ...}, root=<isolated_tmp_dir>)` into one of four `.typ` templates offline. Untrusted issue titles containing `#`, `$`, or `#include` are parsed strictly as JSON bytes inside an empty temporary root directory, so they cannot execute Typst code or read host files. (`--gdoc` remains available as an opt-in Google Docs exporter.)
5. **Localhost review and CRM sync:** `proofreach studio` runs on `127.0.0.1:7842` (enforcing `Host`, `Origin`, and `X-CSRF-Token` headers) so you can check word count, `no-ai-slop` warnings, and the compiled PDF side by side. Press `o` to open Gmail Web Compose (`mail.google.com/mail/?view=cm`) with recipient-timezone send hints, and reconcile replies across SQLite, Google Sheets (`sync-sheet`), or Streak CRM (`sync-streak`).

---

## Four playbooks and four Typst themes

### Outreach playbooks (`--mode`)

| Playbook Flag | Built For | Signal Focus & Guardrails | Output |
| :--- | :--- | :--- | :--- |
| `--mode internship` *(default)* | CS students, new grads, and switching SWEs pitching `<25`-engineer startups | Open SDK/docs issues, Launch HN and YC stack signals, founder timezone window | 30-day engineering note PDF + `70-95` word founder email |
| `--mode freelance-audit` | Independent engineers pitching fixed-scope weekend sprints (`$500-$1,500`) | Missing MCP servers, SDK retry/async gaps, docs friction, concrete 48-hour deliverables | Scoped engineering audit PDF + fixed-deliverable founder note |
| `--mode oss-first-pr` | Contributors reaching out to CNCF, Linux Foundation, GSoC, and OSS maintainers | Hard-gated behind `--pr-url`. Scans `0`-PR issues first, blocks cold outreach without a real PR, and appends an AI-tool disclosure footer | Maintainer context note PDF linked to your submitted PR |
| `--mode hackathon-sponsor` | University hackathon organizers and student clubs (`GDG`, `ACM`, IIT/NIT fests) | Developer API surface, workshop ideas, and prize-track fit | Technical sponsorship and hacker-track brief PDF |

---

### Typst layouts (`--theme`)

If 500 candidates send YC founders the exact same yellow-highlighted Roboto Google Doc, every founder recognizes the template by Tuesday afternoon. `proofreach` compiles PDFs locally with Rust's self-contained `typst` wheel in ~80ms and picks a layout deterministically via `sha256(user:domain)` (or an explicit `--theme` flag):

| Theme ID | Layout Structure | Good Fit For |
| :--- | :--- | :--- |
| `stripe_rfc` | Technical RFC metadata table, left-bordered summary box, numbered section headers, and timeline pills | API, fintech, infrastructure, and developer tools (`internship`, `freelance-audit`) |
| `linear_minimal` | Swiss monochrome two-column left-rail engineering note with generous whitespace and hairline rules | Product-led SaaS, design engineering, and AI apps (`internship`) |
| `academic_systems` | Systems-paper typography (`Libertinus Serif` body with sans section headers) and booktabs schedule table | ML research, data systems, compilers, and upstream OSS (`oss-first-pr`) |
| `arch_matrix` | Two-column header cards paired with an `Open Gap -> First 30 Days -> Shipped Work` table | Fixed-scope sprints, SDK audits, and hackathon partnerships (`freelance-audit`, `hackathon-sponsor`) |

> **Why Touch #1 stays plain text by default:** First cold emails default to `70-95` words of plain text with no unsolicited multi-PDF attachments, matching a 15-second phone read and avoiding Google Workspace attachment spam filters. Pass `--attach-pdf` when attaching your Typst note and resume on warm intros or Touch #2 replies.

---

## CLI and studio reference

```bash
# Onboarding: read resume PDF (including hidden LaTeX /Annots links) + live GitHub repos/PRs
proofreach init --resume cv.pdf --github Sreejesh06

# Single-company tiny-fix scan, deep research, slop audit, and founder call prep
proofreach tiny-fix https://acme.dev
proofreach research https://acme.dev --mode internship --theme stripe_rfc --note "reproduced issue #88 locally"
proofreach check-slop draft.txt                   # flag named no-ai-slop patterns in a file or text
proofreach prep acme.dev                          # 15-minute call prep sheet with recent repo commits

# Batch discovery + drafting with optional scraping/search providers (falls back to zero-key HTTP)
proofreach run --limit 5 --source yc              # all | yc | launchhn | hn | producthunt
proofreach run --limit 5 --scraper firecrawl --search tavily

# Localhost review UI (bound to 127.0.0.1:7842; j/k navigate, t cycle theme, o open Gmail)
proofreach studio

# Pipeline status, reply tracking, follow-ups, and optional CRM sync
proofreach status
proofreach track
proofreach followups --dry-run
proofreach sync-sheet
proofreach sync-streak
```

| Flag | Values / Default | What It Controls |
| :--- | :--- | :--- |
| `--mode` | `internship` *(default)* · `freelance-audit` · `oss-first-pr` · `hackathon-sponsor` | Playbook prompts, word-count targets, and hard guardrails |
| `--theme` | `auto` *(SHA-256)* · `stripe_rfc` · `linear_minimal` · `academic_systems` · `arch_matrix` | Typst PDF layout template |
| `--note` | Free-text string | One-line observation from testing the product or repo |
| `--pr-url` | `https://github.com/<org>/<repo>/pull/<n>` | Required pull request URL before `--mode oss-first-pr` will run |
| `--scraper` | `http` *(default, 0 keys)* · `firecrawl` · `jina` | Optional JS-rendering `/docs` extractor (`FIRECRAWL_API_KEY` / `JINA_API_KEY`) |
| `--search` | `default` / `hn` *(HN + RSS, 0 keys)* · `tavily` · `serpapi` | Optional search adapter (`TAVILY_API_KEY` / `SERPAPI_API_KEY`) |
| `--attach-pdf` | `false` *(default)* | Attaches compiled Typst PDF and resume via `multipart/mixed` MIME in `GmailDraftClient` |
| `--lowercase` | `false` *(default: natural sentence case)* | Opt-in lowercase email style (preserves case inside URLs) |

---

## Safety invariants

`proofreach` was built by an upstream CNCF contributor to help engineers send thoughtful, evidence-backed notes without flooding founders or open-source maintainers:

1. **Draft-only by construction:** `GmailDraftClient` has zero `messages.send` or `drafts.send` calls, checked on every test run by `tests/test_core.py::test_gmail_client_never_sends`. By default, `proofreach` opens a pre-filled Gmail Web Compose URL (`mail.google.com/mail/?view=cm`) in your browser so you never need to grant Gmail OAuth scopes.
2. **10-draft daily cap and `.edu` / `.ac.in` warnings:** Enforces `MAX_DRAFTS_PER_DAY = 10`, checks MX records before drafting, skips role addresses (`support@`, `billing@`, `noreply@`), and warns when a university `.edu` or `.ac.in` Google Workspace address is in `profile.json` (recommending `<=5/day` so campus accounts never get suspended).
3. **Zero LinkedIn or browser-cookie scraping:** `proofreach` never launches Playwright or reads authenticated browser cookies. Every signal comes from public APIs (`yc-oss`, HN Algolia, GitHub REST, RSS, public `/docs`) or job-alert emails forwarded to your own mailbox.
4. **Human `--note` prompt and `no-ai-slop` lint:** Asks for a one-line observation from testing the target product, checks drafts against Peter Yang's `no-ai-slop` pattern rules (blocking banned hype words, binary contrasts, throat-clearing openers, colon reveals, and decorative em-dashes), and keeps Touch #1 within `70-95` words.
5. **SSRF and Typst sandbox isolation:** Outbound HTTP requests reject private, loopback, link-local, and cloud-metadata IPs on every redirect hop. Typst templates read untrusted strings strictly via `json(bytes(sys.inputs.at("payload")))` inside an empty `--root` temporary directory.

---

## Sponsors and ecosystem partners

`proofreach` is MIT-licensed, local-first, and free to run (including BYOK and zero-key coding agent / MCP modes). Sponsors fund ongoing maintenance, security testing, and optional `--scraper` and `--search` adapters in [`src/providers.py`](src/providers.py) while keeping zero-key HTTP, HN Algolia, and RSS defaults built in.

<table>
  <thead>
    <tr>
      <th align="left" width="24%">Partner / Slot</th>
      <th align="left" width="22%">CLI / MCP Surface</th>
      <th align="left" width="54%">Integration Scope</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>✦ Your DevTool Here</b><br/><sub><a href="docs/SPONSORING.md">Headline Sponsor ($500/mo)</a></sub></td>
      <td><code>--scraper &lt;partner&gt;</code><br/><sub>or Hero SVG Banner</sub></td>
      <td>Top placement beneath the README hero banner, optional CLI/MCP adapter in <code>src/providers.py</code>, and a commented signup link in <code>.env.example</code>. <b><a href="https://github.com/sponsors/Sreejesh06">Claim Headline Slot →</a></b></td>
    </tr>
    <tr>
      <td><b>✦ Scraping Partner Slot</b><br/><sub><a href="docs/SPONSORING.md">Ecosystem Partner ($250/mo)</a></sub></td>
      <td><code>--scraper firecrawl</code><br/><code>--scraper jina</code></td>
      <td>Convert client-rendered startup <code>/docs</code>, <code>/changelog</code>, and SPA portals into clean Markdown when plain HTTP misses dynamic pages. <b><a href="docs/SPONSORING.md">Sponsor This Adapter →</a></b></td>
    </tr>
    <tr>
      <td><b>✦ Search Partner Slot</b><br/><sub><a href="docs/SPONSORING.md">Ecosystem Partner ($250/mo)</a></sub></td>
      <td><code>--search tavily</code><br/><code>--search serpapi</code></td>
      <td>Fetch recent seed-round posts, engineering postmortems, and founder podcasts with source URLs during company research. <b><a href="docs/SPONSORING.md">Sponsor This Adapter →</a></b></td>
    </tr>
    <tr>
      <td><b>✦ Agent &amp; Code Quality Slot</b><br/><sub><a href="docs/SPONSORING.md">Ecosystem Partner ($250/mo)</a></sub></td>
      <td><code>proofreach-mcp</code><br/><sub>CRM / Inference / PR Review</sub></td>
      <td>Put your MCP tool router, low-latency model gateway, CRM connector, or PR reviewer in front of engineers running Claude Code and Cursor. <b><a href="docs/SPONSORING.md">Become a Partner →</a></b></td>
    </tr>
  </tbody>
</table>

See [`docs/SPONSORING.md`](docs/SPONSORING.md) for tier specs, [`.github/FUNDING.yml`](.github/FUNDING.yml), or USD/EUR/GBP invoicing details. Individual backers can also support the project on [GitHub Sponsors](https://github.com/sponsors/Sreejesh06).

---

## Development and tests

```bash
git clone https://github.com/Sreejesh06/proofreach.git
cd proofreach
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q
```

Tests run offline against deterministic fixtures (`profile.example.json`, `.env.example`), covering Typst compilation on adversarial Unicode and `#include` payloads, SSRF and hidden-DOM stripping, `MAX_DRAFTS_PER_DAY`, and `test_gmail_client_never_sends`. See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md).

---

## License and credits

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg">
  <img alt="proofreach mark" src="assets/logo-light.svg" height="28">
</picture>

Released under the [MIT License](LICENSE).

Built on Poushali Bhattacharyya's MIT-licensed [`seedreach`](https://github.com/Poushali-02/seedreach) foundation and expanded into `proofreach` by [Sreejesh S (`@Sreejesh06`)](https://github.com/Sreejesh06) with unclaimed-issue scanning (`tiny-fix`), ~80ms sandboxed Typst PDF compilation across four layouts, Gmail Web Compose and localhost `studio`, the `SKILL.md` agent skill and `FastMCP` server, four outreach playbooks, Peter Yang's [`no-ai-slop`](https://github.com/petergyang/no-ai-slop) editorial checks, Google Sheets tracking, and Streak CRM sync.
