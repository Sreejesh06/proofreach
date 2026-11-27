# proofreach

[![tests](https://github.com/Sreejesh06/proofreach/actions/workflows/tests.yml/badge.svg)](https://github.com/Sreejesh06/proofreach/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-0f172a.svg)](LICENSE)

**proofreach** is a proof-first startup engineering outreach and CRM engine built for landing high-signal engineering internships at early-stage startups.

Instead of spraying generic templates, `proofreach` sources hiring startups across ecosystems, harvests live technical signals from their engineering surface, generates a **styled Google Docs architecture & 4-week contribution proposal** with inline color highlighters (exported to PDF), drafts a **100% lowercase, zero-slop cold email** into **Gmail Drafts** with strict draft-only guardrails, and reconciles your entire outreach pipeline across **SQLite**, **Google Sheets**, and **Streak CRM MCP**.

**It never sends email automatically.** The Gmail client only ever calls `drafts().create` / `drafts().update`, enforced by automated tests (`test_gmail_client_never_sends`). Every draft waits in Gmail until a human reviews it and presses Send.

```text
sources (YC / Launch HN / Ask HN / Product Hunt / Job Alerts / CSV)
  -> site + tech subpage scraper (/docs, /changelog, /blog, /security)
  -> live signal harvester (GitHub repos & open issues + HN Algolia + Google News RSS + job boards)
  -> LLM structured research & bottleneck synthesis (Pydantic-validated)
  -> styled Google Docs proposal (Roboto typography + 468pt tables + inline color highlighters -> PDF)
  -> zero-slop lowercase email drafter -> Gmail Drafts (with proposal PDF + resume attached)
  -> SQLite + live mailbox reconciliation -> Google Sheets tracker (`sync-sheet`) + Streak CRM MCP (`sync-streak`)
```

---

## Core Capabilities

### 1. Multi-Source Startup Sourcing
- **YC Directory (`yc`)**: Pulls active, hiring startups below `YC_MAX_TEAM_SIZE` (default `25`), with optional `YC_REGIONS` filtering and `PREFER_REGIONS` priority ranking (e.g. `India,Remote`).
- **Launch HN & Ask HN (`launchhn`, `hn`)**: Extracts startup launch posts and engineering/AI/backend threads from *Ask HN: Who is hiring?*, filtering out third-party job boards.
- **Product Hunt (`producthunt`)**: Follows outbound product launches from the public feed.
- **Job-Alert Inbox Parser (`JOB_ALERTS=1`)**: Parses Naukri and LinkedIn job-alert emails for newly posted internships without scraping restricted portals.
- **Curated Queues (`add-target`)**: Queue specific domains or bulk CSV lists (`--csv companies.csv`) that run ahead of automated sources.

### 2. Live Technical Signal Harvesting
Before drafting a single word, `src/research.py` and `src/enrichment/` inspect real engineering artifacts beyond the marketing homepage:
- **Technical Subpages**: `/changelog`, `/docs`, `/blog`, `/pricing`, `/security`, and `/integrations`.
- **Public GitHub Surface**: Linked GitHub organizations/repositories plus live open issues and bug reports.
- **Community & Launch Context**: Hacker News Algolia threads/developer comments and Google News RSS launch/funding coverage.
- **Public ATS Boards**: Greenhouse, Lever, and Ashby job boards to surface fresh engineering, AI, or data internships (`MAX_ROLE_AGE_DAYS=60`).
- **Verified Founder Routing**: Prioritizes verified founder addresses and site-evidenced naming formats while blocking support/billing role inboxes (`support@`, `billing@`, `refunds@`) and unverified guesses.

### 3. Styled Google Docs Architecture Proposals (`src/gdocs_client.py`)
For each target startup, `proofreach` generates a founder-facing **Architecture Notes & Internship Proposal** document and publishes it to Google Docs:
- **Clean Editorial Typography**: Uniform `Roboto` hierarchy across title, subtitle, H2/H3 headings, body copy, and table cells (zero `Courier New` or markdown code-font bleed).
- **Flush `468pt` Tables & Callout Blocks**: Two-column executive overview and 4-week deliverable roadmap tables aligned to `0.75in` page margins (`126pt + 342pt`), plus soft-slate callout boxes with left accent borders.
- **Inline Color Highlighters**: Precision `updateTextStyle` background highlight spans (warm amber `#fef3c7` on architectural bottlenecks, soft mint `#dcfce7` on shipped proof metrics, soft sky `#dbeafe` on week-by-week deliverables) with explicit boundary resets.
- **Automatic PDF Export**: Exports `<slug>-engineering-notes-<author>.pdf` locally so drafts can attach both the tailored proposal PDF and your resume alongside a clickable Google Doc link.

### 4. Zero-Slop Lowercase Cold Email Drafter & Draft-Only Guardrails
- **100% Lowercase Conversational Flow**: Enforces natural lowercase engineering prose outside case-sensitive URL paths (`has_uppercase_outside_urls`).
- **Programmatic Anti-Slop Filter**: Rejects AI cliches (`thrilled`, `impressed by`, `cutting-edge`, `seamless`, `game-changer`, `hope this finds you`, em-dashes, markdown formatting) via `SLOP_PATTERNS` validation and automatic retry.
- **Proof-First Alignment**: Bridges a concrete bottleneck on the startup's stack directly to shipped systems, open-source contributions, or research from `profile.json`, ending with a clear internship ask and low-friction 15-minute call CTA.
- **Hard Draft-Only Invariant**: `GmailDraftClient` exclusively creates/updates drafts in Gmail. It has no send method, and CI tests verify `messages().send` or `drafts().send` never appear.

### 5. Mailbox Reconciliation, Follow-Ups & Founder Reply Briefs
- **Live Stage Tracking (`python main.py track`)**: Reconciles `outreach.db` against Gmail `Drafts`, `Sent`, `Inbox` replies (ignoring auto-responders/newsletters), and delivery bounce notices.
- **In-Thread Follow-Ups (`python main.py followups`)**: Drafts a single concise follow-up inside the original Gmail thread after `FOLLOW_UP_AFTER_DAYS` if a sent email hasn't received a reply.
- **Instant Reply Prep Briefs (`python main.py brief <domain>`)**: Generates a 1-page interview prep brief (stack signals, recent launches, closest project match, 5 sharp technical questions) when a founder replies, with optional Telegram, Discord, or GitHub Issue notifications.

### 6. Google Sheets Pipeline Sync & Streak CRM MCP
- **Google Sheets Master Tracker (`python main.py sync-sheet`)**: Syncs all tracked companies into a styled two-tab Google Sheet (`Pipeline Tracker` + KPI summary dashboard) featuring dark-navy frozen headers, stage/reply data-validation dropdowns, status-based conditional formatting, live `=HYPERLINK(...)` proposal links, and follow-up due date formulas.
- **Streak CRM Integration (`python main.py sync-streak`)**: Connects directly with Streak CRM via Streamable HTTP MCP (`https://api.streak.com/mcp`), syncs boxes/stages/contacts/proposal fields via Streak REST API v1 when `STREAK_API_KEY` is configured, and exports Streak-ready pipeline CSVs.

---

## Quickstart

### 1. Install

```bash
git clone https://github.com/Sreejesh06/proofreach.git
cd proofreach
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Profile & Environment

```bash
cp profile.example.json profile.json
cp .env.example .env
```

- Populate `profile.json` with your engineering background, shipped projects per domain (`DevTools`, `Fintech`, `AI Agents`, `B2B SaaS`, `Other`), links, and resume URL.
- Set `GEMINI_API_KEY` (default `GEMINI_MODEL=gemini-3.5-flash-lite`) or `ANTHROPIC_API_KEY` in `.env`.
- Place your Google Cloud Desktop OAuth client JSON at `credentials.json` (with `gmail.compose`, plus `gmail.readonly` if using mailbox tracking/job alerts).
- Optional CRM variables in `.env`:
  - `CREATE_RESEARCH_GDOC=1` to auto-publish styled Google Docs proposals per target.
  - `GSHEET_TRACKER_ID=<spreadsheet_id>` for `python main.py sync-sheet`.
  - `STREAK_API_KEY=<api_key>` for direct Streak REST sync via `python main.py sync-streak`.

`profile.json`, `.env`, `credentials.json`, `token.json`, `outreach.db`, and `research/` are all git-ignored so personal data and API keys never enter version control.

---

## CLI Usage

```bash
# Preview a single startup end-to-end without touching Gmail or SQLite
python main.py target https://example-startup.com --dry-run

# Source, research, and create Gmail drafts across ecosystems
python main.py run --limit 5
python main.py run --limit 5 --source yc          # all | yc | launchhn | hn | producthunt
python main.py run --limit 5 --digest digest.md

# Queue custom startup domains or a CSV target list
python main.py add-target site1.com site2.io
python main.py add-target --csv companies.csv

# Reconcile live Gmail Sent / Replies / Bounces and view pipeline status
python main.py track
python main.py status
python main.py mark example-startup.com interview
python main.py followups --dry-run
python main.py brief example-startup.com
python main.py linkedin

# Sync live outreach state to Google Sheets & Streak CRM
python main.py sync-sheet
python main.py sync-streak
```

### Streak CRM MCP Setup

To query and update your startup outreach pipeline conversationally from an MCP-compatible editor/agent, add Streak's official Streamable HTTP MCP endpoint to your `mcp_config.json`:

```json
{
  "mcpServers": {
    "streak": {
      "url": "https://api.streak.com/mcp"
    }
  }
}
```

---

## Architecture & Repository Layout

```text
main.py                      Typer CLI entrypoint (sourcing, research, tracking, sync-sheet, sync-streak)
profile.example.json         Candidate profile schema template
src/
  config.py                  Typed Pydantic settings (.env)
  profile.py                 Profile loader & domain/keyword matcher
  db.py                      SQLite schema, migrations, deduplication, stage history & run traces
  pipeline.py                End-to-end lead orchestration & regional ranker
  research.py                Live multi-signal harvester, bottleneck synthesizer & no-slop lowercase drafter
  gdocs_client.py            Styled Google Docs proposal publisher, color highlighter & PDF exporter
  sheets_tracker.py          Google Sheets 2-tab master tracker builder & live pipeline sync
  streak_sync.py             Streak CRM REST v1 client, MCP payload helpers & CSV exporter
  tracker.py                 Gmail Drafts / Sent / Reply / Bounce stage reconciliation
  followups.py               In-thread follow-up draft generator
  briefs.py                  Founder reply interview-prep brief generator
  digest.py                  Markdown run digest & LinkedIn connection notes
  notify.py                  Optional Telegram & Discord run summaries
  trace.py                   Per-company step latency & token usage telemetry
  sourcing/                  yc_directory.py, launch_hn.py, hacker_news.py, product_hunt.py, job_alerts.py
  intelligence/              scraper.py, extractor.py
  enrichment/                email_finder.py, job_boards.py, company_facts.py
  outreach/                  generator.py, gmail_client.py (strictly draft-only)
tests/                       Offline unit & guardrail test suite (all network/LLM calls mocked)
docs/ARCHITECTURE.md         Detailed pipeline dataflow & contributor guide
```

---

## Development & Testing

```bash
pytest -q
```

All tests run offline using `profile.example.json` and deterministic fixtures, mocking external HTTP, LLM, Gmail, Google Docs/Sheets, and Streak calls.

---

## Responsible Use

- Review every draft and research note before sending; verify founder names and recipient addresses.
- Keep outreach low-volume, specific, and genuinely relevant to teams whose engineering work matches your background.
- Respect CAN-SPAM, GDPR, and any recipient request not to be contacted.

---

## License & Attribution

Released under the [MIT License](LICENSE).

Originally built upon the MIT-licensed `seedreach` foundation by Poushali Bhattacharyya, and substantially extended by **Sreejesh S** (`proofreach`) with live GitHub/HN/RSS technical signal harvesting, styled Google Docs architecture & internship proposals with inline color highlighters, zero-slop lowercase narrative synthesis, live Google Sheets CRM synchronization, and Streak CRM MCP integration.
