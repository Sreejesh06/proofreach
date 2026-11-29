<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
  <img alt="proofreach — Proof-of-work engineering teardowns for seed startups. Draft-only. Zero AI slop." src="assets/banner-light.svg" width="100%">
</picture>

<br>

[![CI](https://github.com/Sreejesh06/proofreach/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Release v1.0.0](https://img.shields.io/badge/release-v1.0.0-2563EB.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-09090B.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-059669.svg)](pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-Ready-2563EB.svg)](#b-mcp-server-claude-desktop--cursor--windsurf--antigravity)
[![Agent Skill](https://img.shields.io/badge/Agent_Skill-npx_skills_add-D97706.svg)](.agents/skills/proofreach/SKILL.md)
[![Sponsor proofreach](https://img.shields.io/badge/Sponsor-%E2%9D%A4_GitHub_Sponsors-2563EB.svg)](https://github.com/sponsors/Sreejesh06)

### **Stop blasting 1,000 Easy-Apply portals. Show up in a founder's inbox with a real engineering teardown.**

`proofreach` discovers hiring seed startups, harvests live GitHub issues, `/docs`, `/changelog`, and HN threads, compiles a bespoke **Typst engineering proposal PDF** in ~80ms, and stages a grounded 85-word draft in Gmail — **never auto-sending a single email**.

<br>

<img src="assets/demo-preview.gif" alt="proofreach demo: init from resume + GitHub, live signal scan, 80ms multi-theme Typst RFC PDF, and draft-only studio review" width="900">

<p>
  <a href="#-3-ways-to-start-in-60-seconds"><strong>Quickstart (60s)</strong></a> ·
  <a href="#-4-built-in-playbooks--4-anti-fingerprint-typst-themes"><strong>Playbooks & Themes</strong></a> ·
  <a href="#-safety--craftsmanship-guarantees"><strong>Safety Invariants</strong></a> ·
  <a href="docs/ARCHITECTURE.md"><strong>Architecture</strong></a> ·
  <a href="docs/LAUNCH_KIT.md"><strong>Launch Story</strong></a> ·
  <a href="docs/SPONSORING.md"><strong>Sponsor</strong></a>
</p>

</div>

---

## ⚡ 3 Ways to Start in 60 Seconds

No Google Cloud OAuth setup required. Choose the workflow that matches how you build:

### (A) Zero-API-Key Coding Agent Skill (`Claude Code` · `Cursor` · `Codex` · `Windsurf` · `Antigravity`)

Run the entire research, unclaimed-issue scan, Typst PDF compilation, and anti-slop drafting loop directly inside the coding agent you already use — **$0 extra LLM API keys**:

```bash
npx skills add Sreejesh06/proofreach
```

Then ask your agent:
> *"Use `proofreach` to initialize my profile from `cv.pdf` and GitHub `@yourhandle`, find unclaimed engineering wedges on `https://linear.app`, and stage an internship teardown."*

---

### (B) MCP Server (`Claude Desktop` · `Cursor` · `Windsurf` · `Antigravity`)

Launch the `proofreach` MCP server in one command via `uvx` (`discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, `draft_outreach_email`, `sync_crm`):

```bash
uvx --from proofreach proofreach-mcp
```

Or add to your `mcp_config.json` / `.cursor/mcp.json`:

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

### (C) Standalone CLI + Localhost Review Studio

Install globally with `uv` (or `pipx install proofreach`) and build your verified profile from your resume PDF and GitHub handle in one step:

```bash
uv tool install proofreach && proofreach init --resume cv.pdf --github you
```

Run your first end-to-end proof-of-work teardown and inspect it in the localhost triage studio:

```bash
# 1. Scan a startup's open GitHub issues, /docs 404s, and SDK pins for an immediate wedge
proofreach tiny-fix https://example-startup.com

# 2. Synthesize research, compile an 80ms Typst RFC PDF, and draft a grounded 85-word note
proofreach research https://example-startup.com --mode internship --note "saw retry race in python sdk #142"

# 3. Review draft, word count, anti-slop score & PDF side-by-side on 127.0.0.1:7842 -> 1-click Gmail Compose
proofreach studio
```

---

## 🧭 Why Proof-First Beats Auto-Apply Spam

Early-stage engineering teams (`<25` people) rarely hire interns or founding engineers out of a 1,500-applicant Easy-Apply queue. They reply to builders who have already read the docs, spotted a real bottleneck, and mapped out how to ship the fix.

| Dimension | ATS Auto-Appliers (`AIHawk`, `Simplify+`, `LazyApply`) | B2B SDR Sequencers (`Clay` + `Apollo` + `Instantly`) | Generic GPT Emailers (`Backdoor AI`, Mail-Mergers) | **`proofreach` (`v1.0.0`)** |
| :--- | :--- | :--- | :--- | :--- |
| **Target Surface** | Crowded front-door ATS forms (800–2,500 applicants/role) | Purchased B2B contact lists (stale on 6-week-old YC teams) | Funded startup directories | **Unposted & newly launched seed teams** (YC, Launch HN, Ask HN, PH, Alerts) |
| **Signal Layer** | Mirrors keywords from posted job descriptions | Firmographics (*"Congrats on your $4M seed round!"*) | Homepage marketing copy | **Live `GitHub Issues` (`0` open PRs), `/docs`, `/changelog`, HN threads & RSS** |
| **Proof Artifact** | Reworded resume + generic AI cover letter | None (75-word sales pitch) | Plain-text email only | **80ms sandboxed Typst RFC / Architecture Proposal PDF + `PATCH_BRIEF.md`** |
| **Anti-Fingerprint** | Identical LLM phrasing across thousands of forms | Spintax templates from burner domains | Uniform prompt templates | **4 distinct Typst design systems + natural/lowercase voice + human `--note` gate** |
| **Inbox & ToS Safety** | Browser scraping risks **LinkedIn bans & C&Ds** | Tracking pixels hurt personal Gmail placement | Often auto-sends or requires full Gmail OAuth | **Zero browser scraping · `drafts.create` / `view=cm` only · `<=10/day` cap** |
| **Typical Cost** | `$15/wk – $99/mo` recurring subscriptions | `$185 – $495+/mo` enterprise SaaS | `$29/mo` or DIY GCP OAuth wall | **100% MIT Open Source (`$0` LLM cost via Agent Skill / MCP)** |

---

## 🏗️ How `proofreach` Works

<div align="center">
  <img src="assets/architecture.svg" alt="proofreach system architecture: Public Signals -> Tiny-Fix & Architecture Harvester -> 80ms Typst RFC PDF -> Draft-Only Gmail / Studio + CRM" width="100%">
</div>

1. **Profile Grounding (`proofreach init`):** Extracts visible text *and* hidden LaTeX `/Annots` `/URI` hyperlinks from your `cv.pdf` via `pypdf`, cross-checks public repositories, READMEs, and merged external PRs via GitHub REST, and locks an allowlist of verified URLs and metrics into `profile.json` (zero hallucinated links).
2. **Multi-Source Discovery & Tiny-Fix Radar:** Pulls `<25`-person hiring startups from **YC**, **Launch HN**, **Ask HN: Who is Hiring?**, **Product Hunt**, and forwarded **LinkedIn / Naukri / Internshala** job-alert emails — then scans public repos for unclaimed issues (`0` open cross-referenced PRs), broken `/docs` links, and stale package pins.
3. **Evidence-Gated Synthesis:** Strips hidden DOM prompt-injection traps (`display:none`, `aria-hidden`, HTML comments), maps a verified startup bottleneck to your shipped systems, or gracefully downgrades to a humble 65-word builder intro when a stealth team has zero public engineering surface.
4. **80ms Local Typst Compilation:** Passes structured JSON via `typst.compile(..., sys_inputs={"payload": ...}, root=<isolated_tmp_dir>)` into 4 publication-grade `.typ` templates — zero Google Docs OAuth required (`--gdoc` remains available as an opt-in connector).
5. **Human Triage & CRM Reconciliation:** Preview in `proofreach studio` (`127.0.0.1:7842`), open 1-click Gmail Web Compose (`view=cm`) with recipient-timezone send hints (or stage via optional local `GmailDraftClient`), and reconcile replies across **SQLite**, **Google Sheets (`sync-sheet`)**, and **Streak CRM MCP (`sync-streak`)**.

---

## 🎯 4 Built-In Playbooks & 4 Anti-Fingerprint Typst Themes

### 4 Purpose-Built Outreach Playbooks (`--mode`)

| Playbook Flag | Built For | Signal Focus & Guardrails | Artifact Output |
| :--- | :--- | :--- | :--- |
| `--mode internship` *(default)* | CS undergrads, new grads & switching SWEs pitching `<25`-eng startups | Open SDK/docs issues, recent Launch HN / YC engineering stack, founder timezone window | **30-Day Engineering Contribution & Architecture Note** + `70–95w` founder email |
| `--mode freelance-audit` | Indie engineers pitching fixed-scope weekend sprints (`$500–$1,500`) | Missing MCP servers, SDK async/retry gaps, docs/DX friction, clear 48-hour deliverables | **Scoped Technical Audit & Fixed-Deliverable Brief** + ROI-anchored founder pitch |
| `--mode oss-first-pr` | Contributors approaching CNCF, LF, GSoC & active OSS maintainers | **Hard-gated behind `--pr-url`!** Scans `0`-PR issues first; refuses cold AI proposals without a real PR and appends an honest **AI-Tool Disclosure** footer | **Maintainer Context Note & Post-PR RFC Companion** |
| `--mode hackathon-sponsor` | University hackathon organizers & student coding clubs (`GDG`, `ACM`, IIT/NIT fests) | DevTool API surface, developer adoption hooks, workshop/track alignment | **Technical Ecosystem Partnership & Hacker Track Deck** |

---

### 4 Anti-Fingerprint Typst Design Systems (`--theme`)

If 500 engineers send founders the exact same yellow-highlighted Google Doc, every recipient instantly smells a template bot. `proofreach` compiles locally via **Typst** in ~80ms and deterministically assigns a theme via `sha256(github_user + target_domain)` (or explicit `--theme` override):

| Theme ID | Visual Language | Best Matched With |
| :--- | :--- | :--- |
| `stripe_rfc` | Crisp technical RFC header grid, left-bordered cobalt executive callout, horizontal hairline rules, and milestone pills | API, FinTech, Infra & Developer Tools (`internship`, `freelance-audit`) |
| `linear_minimal` | Ultra-clean Swiss monochrome single-column engineering memo with generous whitespace and subtle `#F4F4F5` dividers | Product-led SaaS, Design Engineering & AI Apps (`internship`) |
| `academic_systems` | Classic systems-paper typography (`Libertinus Serif` body + clean sans headers) with rigorous evidence citations | ML Research, Data Infrastructure, Compilers & OSS (`oss-first-pr`) |
| `arch_matrix` | Structured 2-column executive metadata header + high-density **Bottleneck -> Shipped Proof** mapping matrix | Weekend Bounties, Security/SDK Audits & Club Partnerships (`freelance-audit`, `hackathon-sponsor`) |

> **Spam-Filter Smart Delivery:** Cold Touch #1 defaults to **`70–95 words` plain text** (optimal 15-second mobile CTO skim) with zero unsolicited multi-PDF attachments that trigger Workspace spam filters. Pass `--attach-pdf` when attaching your Typst PDF + resume on warm intros or Touch #2 replies.

---

## 🖥️ CLI & Studio Reference

```bash
# Onboarding: parse resume PDF (including hidden LaTeX /Annots links) + live GitHub profile
proofreach init --resume cv.pdf --github Sreejesh06

# Single-company deep research, tiny-fix radar, and founder call prep
proofreach tiny-fix https://acme.dev
proofreach research https://acme.dev --mode internship --theme stripe_rfc --note "reproduced issue #88 locally"
proofreach prep acme.dev                          # 15-min founder reply battlecard

# Batch discovery + drafting with optional ecosystem providers (falls back to zero-key HTTP)
proofreach run --limit 5 --source yc              # all | yc | launchhn | hn | producthunt
proofreach run --limit 5 --scraper firecrawl --search tavily

# Localhost review UI (bound strictly to 127.0.0.1:7842; j/k navigate, t cycle theme, o open Gmail)
proofreach studio

# Pipeline tracking, follow-ups & optional CRM sync
proofreach status
proofreach track
proofreach followups --dry-run
proofreach sync-sheet
proofreach sync-streak
```

| Key Flag | Values / Default | Purpose |
| :--- | :--- | :--- |
| `--mode` | `internship` *(default)* · `freelance-audit` · `oss-first-pr` · `hackathon-sponsor` | Selects the playbook rubric, email structure, and hard guardrails |
| `--theme` | `auto` *(SHA-256)* · `stripe_rfc` · `linear_minimal` · `academic_systems` · `arch_matrix` | Overrides the Typst document design system |
| `--note` | Free-text string | 1-line human observation anchor woven into the teardown & Touch #1 |
| `--pr-url` | `https://github.com/<org>/<repo>/pull/<n>` | Required proof gate before `--mode oss-first-pr` generates maintainer outreach |
| `--scraper` | `http` *(default, 0 keys)* · `firecrawl` · `jina` | Pluggable subpage/docs extractor (`FIRECRAWL_API_KEY` / `JINA_API_KEY`) |
| `--search` | `default` / `hn` *(HN + RSS, 0 keys)* · `tavily` · `serpapi` | Pluggable live signal search adapter (`TAVILY_API_KEY` / `SERPAPI_API_KEY`) |
| `--attach-pdf` | `false` *(default)* | Attaches compiled Typst PDF + resume via `multipart/mixed` MIME in `GmailDraftClient` |
| `--lowercase` | `false` *(default: natural sentence case)* | Opt-in 100% lowercase conversational engineer voice preset |

---

## 🛡️ Safety & Craftsmanship Guarantees

`proofreach` is built by an upstream open-source contributor to help genuine builders get noticed — **never** to flood maintainers or founders with autonomous slop:

1. **`drafts.create` Only — Never Auto-Sends:** `GmailDraftClient` contains zero `messages.send` or `drafts.send` calls, enforced on every commit by `tests/test_core.py::test_gmail_client_never_sends`. Out of the box, `proofreach` uses zero-OAuth **1-click Gmail Web Compose (`mail.google.com/mail/?view=cm`)** so you never have to hand restricted Gmail tokens to a third-party server.
2. **`<=10/day` Velocity Cap & `.edu` / `.ac.in` Protection:** Enforces `MAX_DRAFTS_PER_DAY = 10`, validates MX records, blocks role inboxes (`support@`, `billing@`, `noreply@`), and displays an explicit `<=5/day` safety warning when a university `.edu` or `.ac.in` Google Workspace address is detected so students never risk campus email suspension.
3. **Zero LinkedIn Browser Scraping:** Browserless by design. `proofreach` never touches Playwright cookies, Selenium sessions, or authenticated social DOMs — eliminating the account-ban and cease-and-desist failure modes that killed Easy-Apply scrapers. All signals come from clean public APIs (`yc-oss`, HN Algolia, GitHub REST, RSS, public `/docs`) or job-alert emails forwarded to your own inbox.
4. **Human Observation Gate & Programmatic Anti-Slop:** Prompts for a 1-line human `--note`, rejects 40+ LLM cliches (`thrilled`, `seamless`, `cutting-edge`, `game-changer`, `hope this finds you`, em-dashes) via `SLOP_PATTERNS`, and caps Touch #1 at `70–95 words`.
5. **Hardened Local & Sandboxed Execution:** Scraped HTML strips hidden prompt-injection nodes (`display:none`, `visibility:hidden`, `aria-hidden="true"`, comments) and blocks private/loopback/cloud-metadata SSRF IPs. Typst templates decode untrusted strings strictly via `json(bytes(sys.inputs.at("payload")))` inside an isolated `--root` temporary directory — preventing both markup crashes and local file-read traversal.

---

## 🤝 Sponsors & Ecosystem Partners

`proofreach` stays **100% MIT open-source, local-first, and free forever** (including BYOK and zero-key Agent Skill / MCP modes) thanks to developer tools and community backers. Ecosystem Partners power optional first-class `--scraper` and `--search` adapters in [`src/providers.py`](src/providers.py) while keeping zero-key HTTP/HN/RSS defaults built in.

<table>
  <thead>
    <tr>
      <th align="left" width="24%">Partner / Slot</th>
      <th align="left" width="22%">CLI / MCP Surface</th>
      <th align="left" width="54%">What It Unlocks for Builders</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>✦ Your DevTool Here</b><br/><sub><a href="docs/SPONSORING.md">Headline Sponsor ($500/mo)</a></sub></td>
      <td><code>--scraper &lt;partner&gt;</code><br/><sub>or Hero SVG Banner</sub></td>
      <td>Exclusive #1 placement + dark/light README banner + native CLI/MCP adapter &amp; <code>.env.example</code> onboarding slot. <b><a href="https://github.com/sponsors/Sreejesh06">Claim Headline Slot →</a></b></td>
    </tr>
    <tr>
      <td><b>✦ Scraping Partner Slot</b><br/><sub><a href="docs/SPONSORING.md">Ecosystem Partner ($250/mo)</a></sub></td>
      <td><code>--scraper firecrawl</code><br/><code>--scraper jina</code></td>
      <td>Turn JS-rendered startup <code>/docs</code>, <code>/changelog</code>, and SPA portals into clean LLM-ready Markdown for deeper architecture teardowns. <b><a href="docs/SPONSORING.md">Sponsor This Adapter →</a></b></td>
    </tr>
    <tr>
      <td><b>✦ Search Partner Slot</b><br/><sub><a href="docs/SPONSORING.md">Ecosystem Partner ($250/mo)</a></sub></td>
      <td><code>--search tavily</code><br/><code>--search serpapi</code></td>
      <td>Surface real-time seed funding rounds, engineering blog postmortems, and founder technical interviews with cited snippets. <b><a href="docs/SPONSORING.md">Sponsor This Adapter →</a></b></td>
    </tr>
    <tr>
      <td><b>✦ Agent &amp; Code Quality Slot</b><br/><sub><a href="docs/SPONSORING.md">Ecosystem Partner ($250/mo)</a></sub></td>
      <td><code>proofreach-mcp</code><br/><sub>CRM / Inference / PR Review</sub></td>
      <td>Reach engineers wiring MCP servers, fast LLM inference, unified CRM sync, and automated PR reviews inside Claude Code &amp; Cursor. <b><a href="docs/SPONSORING.md">Become a Partner →</a></b></td>
    </tr>
  </tbody>
</table>

Read the **[Ecosystem Sponsorship Guide (`docs/SPONSORING.md`)](docs/SPONSORING.md)** for tier details, [GitHub Sponsors (`.github/FUNDING.yml`)](.github/FUNDING.yml), or direct USD/EUR/GBP invoicing. Supporting as an individual? **[Back `proofreach` on GitHub Sponsors →](https://github.com/sponsors/Sreejesh06)**

---

## 🧪 Development & Verification

```bash
git clone https://github.com/Sreejesh06/proofreach.git
cd proofreach
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q
```

All tests run 100% offline against deterministic fixtures (`profile.example.json`, `.env.example`), verifying Typst theme compilation across Unicode/edge-case payloads, SSRF & prompt-injection stripping, `MAX_DRAFTS_PER_DAY`, and the `test_gmail_client_never_sends` invariant. See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md).

---

## 📄 License & Attribution

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg">
  <img alt="proofreach mark" src="assets/logo-light.svg" height="28">
</picture>

Released under the [MIT License](LICENSE).

Originally evolved from the MIT-licensed [`seedreach`](https://github.com/Poushali-02/seedreach) foundation by Poushali Bhattacharyya, and re-architected into **`proofreach` (`v1.0.0`)** by **[Sreejesh S (`@Sreejesh06`)](https://github.com/Sreejesh06)** with live GitHub/HN/RSS & unclaimed-issue harvesting (`tiny-fix`), 80ms multi-theme sandboxed Typst PDF compilation, zero-CASA Gmail Web Compose & localhost triage `studio`, Agent Skill (`SKILL.md`) + `FastMCP` server, 4 outreach playbooks, Google Sheets 2-tab tracker, and Streak CRM MCP integration.
