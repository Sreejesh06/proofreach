# warmknock User Guide

A practical manual for running `warmknock` from the terminal or inside a coding agent, with real commands, expected console outputs, file locations, and exit codes.

## Contents

1. [Mental model: what runs locally and what keys you need](#1-mental-model-what-runs-locally-and-what-keys-you-need)
2. [Choosing a launcher (`uvx`, `npx`, `uv tool`, `pipx`)](#2-choosing-a-launcher-uvx-npx-uv-tool-pipx)
3. [Walkthrough A: Students and engineers (`--mode internship`)](#3-walkthrough-a-students-and-engineers---mode-internship)
4. [Walkthrough B: Zero-API-key workflow in Claude Code, Cursor, and Antigravity (`warmknock-mcp`)](#4-walkthrough-b-zero-api-key-workflow-in-claude-code-cursor-and-antigravity-warmknock-mcp)
5. [Walkthrough C: Independent consultants and founder call prep (`--mode freelance-audit` and `prep`)](#5-walkthrough-c-independent-consultants-and-founder-call-prep---mode-freelance-audit-and-prep)
6. [Walkthrough D: Open-source contributors and hackathon organizers (`oss-first-pr` and `hackathon-sponsor`)](#6-walkthrough-d-open-source-contributors-and-hackathon-organizers-oss-first-pr-and-hackathon-sponsor)
7. [Inside the 1-page Typst PDF (`--theme`)](#7-inside-the-1-page-typst-pdf---theme)
8. [Prose linter (`warmknock lint`)](#8-prose-linter-warmknock-lint)
9. [Batch runs, pipeline tracking, and CRM sync](#9-batch-runs-pipeline-tracking-and-crm-sync)
10. [Where files live, environment variables, and exit codes](#10-where-files-live-environment-variables-and-exit-codes)
11. [Fixing common errors](#11-fixing-common-errors)

---

## 1. Mental model: what runs locally and what keys you need

`warmknock` prepares technical outreach for startup teams under 25 people. Every file it creates stays on your machine until you review a draft and press Send yourself in Gmail.

- **Never sends email automatically:** The codebase has zero `messages.send` or `drafts.send` calls. Commands either print a 1-click Gmail Web Compose link (`https://mail.google.com/mail/?view=cm&fs=1...`) or save a draft into your Gmail Drafts folder.
- **Never opens GitHub PRs or issues:** `warmknock tiny-fix` writes a local markdown checklist (`PATCH_BRIEF.md`) so you can reproduce the bug, test your patch by hand, and decide whether to open a pull request.
- **No Node.js or headless browser needed at runtime:** `warmknock` compiles 1-page PDFs offline in ~80ms using the embedded `typst` binary wheel and serves the localhost review UI (`warmknock studio`) from pre-built static assets inside the Python wheel.

### Which credentials do you need?

| What you want to run | LLM API Key (`GEMINI_API_KEY` or `ANTHROPIC_API_KEY`) | Google Cloud OAuth (`credentials.json`) |
| :--- | :--- | :--- |
| `init`, `tiny-fix`, `lint`, `studio`, `status`, `mark`, `export`, `export-site` | Not needed | Not needed |
| `warmknock-mcp` inside Claude Code, Cursor, Codex, Windsurf, or Antigravity | Not needed (your coding agent writes the synthesis) | Not needed (returns 1-click Gmail Web Compose URLs) |
| `research <url>`, `target <url> --compose-only`, `run --compose-only`, `prep <domain>` | Needed in `~/.warmknock/.env` (free Gemini key works) | Not needed (prints 1-click Gmail Web Compose URLs) |
| `target <url>` (without `--compose-only`), `run`, `track`, `followups`, `sync-sheet` | Needed for drafting commands | Needed in `~/.warmknock/credentials.json` |

### `research` vs `target`: which command should you run?

New users often wonder why both `warmknock research <url>` and `warmknock target <url>` take a startup URL:

- **`warmknock research <url>`** is the fastest single-company command when you have **no Google Cloud OAuth** configured. It scrapes public pages and GitHub repos, compiles your 1-page Typst PDF, saves local Markdown, records the research dossier in `~/.warmknock/outreach.db` so `warmknock studio` can open it, and prints a 1-click Gmail Web Compose link.
- **`warmknock target <url>`** runs the full batch pipeline for one company, including founder email resolution, MX checks, and Gmail API draft creation. Pass `--compose-only` (`warmknock target <url> --compose-only`) if you want `target` to mark the company `drafted` in SQLite and emit a Gmail Web Compose link without `credentials.json`.

---

## 2. Choosing a launcher (`uvx`, `npx`, `uv tool`, `pipx`)

All four launchers run the exact same `warmknock` CLI and `warmknock-mcp` stdio server.

1. **`uvx` (recommended if you want zero global install):**
   Install [uv](https://docs.astral.sh/uv/) once. You do not need Python pre-installed because `uv` fetches a standalone Python 3.11+ runtime automatically on first run:
   ```console
   $ curl -LsSf https://astral.sh/uv/install.sh | sh
   $ uvx warmknock --version
   warmknock 0.5.0
   ```
2. **`uv tool` (recommended if you run `warmknock` daily):**
   Installs `warmknock` and `warmknock-mcp` onto your `PATH` so commands start immediately without typing `uvx`:
   ```console
   $ uv tool install warmknock
   $ warmknock --version
   warmknock 0.5.0
   ```
3. **`npx` (for Node.js 18+ setups alongside `uv` or `pipx`):**
   `npx warmknock` is a lightweight Node wrapper that delegates execution to `uvx` (or `pipx`) pinned to the matching PyPI release:
   ```console
   $ npx warmknock --version
   warmknock 0.5.0
   ```
4. **`pipx` (if you already manage Python 3.11+ CLI tools with `pipx`):**
   ```console
   $ pipx install warmknock
   $ warmknock --version
   warmknock 0.5.0
   ```

The examples below use `uvx warmknock ...`, and you can substitute `warmknock ...` or `npx warmknock ...` anywhere.

---

## 3. Walkthrough A: Students and engineers (`--mode internship`)

Suppose you have a resume (`cv.pdf`), a GitHub username (`aaravsharma`), and want to reach out to an early-stage engineering team without setting up Google Cloud OAuth.

### Step 1: Build your verified profile (`init`)

`init` reads visible text and hidden LaTeX `\href` link annotations (`/Annots`) from `cv.pdf`, checks your public GitHub repositories and merged external pull requests, and writes `~/.warmknock/profile.json` (`0600` file permissions on macOS/Linux). Any URL or metric not backed by your resume or GitHub history is excluded so later drafts cannot invent fake projects.

```console
$ uvx warmknock init --resume cv.pdf --github aaravsharma
╭─ WarmKnock Profile Verified (~/.warmknock/profile.json) ─────────────────────────╮
│ Candidate      Aarav Sharma <aarav@iitb.ac.in>                                   │
│ Profile File   ~/.warmknock/profile.json                                         │
│ Voice & Cap    Natural sentence case · <=95w Touch #1 · 10 drafts/day cap        │
│                                                                                  │
│ Verified Proof Anchors (Provenance-Checked)                                      │
│   ✓ 3 merged external PRs · 4 systems verified                                   │
│   ✓ 3 proof metrics grounded · 0 unverified URL(s) excluded                      │
│                                                                                  │
│ Top Shipped Systems                                                              │
│   1. raft-kv [DevTools]: Distributed Raft key-value store in Rust and Go         │
│   2. mcp-trace [AI Agents, DevTools]: OpenTelemetry inspector for MCP servers    │
│                                                                                  │
│ Ready Capabilities                                                               │
│   ● Local Typst RFC PDF Engine   Ready (~80ms, 4 anti-fingerprint themes)        │
│   ● 1-Click Gmail Web Compose    Ready (Zero OAuth / Zero CASA required)         │
│   ● Agent Skill & MCP Server     Ready (Zero API key inside Claude Code / Cursor / Antigravity) │
╰──────────────────────────────────────────────────────────────────────────────────╯
Created ~/.warmknock/.env: add GEMINI_API_KEY or ANTHROPIC_API_KEY there for LLM-backed commands.
Next step -> warmknock doctor   (or: warmknock research https://kestrel.dev --theme stripe_rfc)
```

> **Campus `.edu` and `.ac.in` addresses:** If `cv.pdf` lists a university address, `init` prints an `Academic Address Safety Nudge` panel. University Google Workspace servers throttle outbound cold mail aggressively. Keep campus outreach at or below 5 plain-text emails per day, or send from a personal Gmail account while listing your `.edu` or `.ac.in` address in your signature.

### Step 2: Add an API key and run `doctor`

If you only use `warmknock-mcp` inside a coding agent, skip the API key. For standalone CLI drafting (`research`, `target`, `run`), add a free Gemini key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (or an Anthropic key) to `~/.warmknock/.env`, then verify everything with `doctor`:

```console
$ echo 'GEMINI_API_KEY=your_key_here' >> ~/.warmknock/.env
$ uvx warmknock doctor
WarmKnock Doctor (v0.5.0)
  [OK]   Data folder     ~/.warmknock (default; override with $WARMKNOCK_HOME or a local profile.json)
  [OK]   Profile         ~/.warmknock/profile.json - Aarav Sharma <aarav@iitb.ac.in> (4 systems, voice=natural)
  [OK]   LLM API key     GEMINI_API_KEY present (provider=gemini, model=gemini-3.5-flash-lite)
  [OK]   Typst compiler  typst 0.14.2 ready (4 built-in themes)
  [OK]   Database        ~/.warmknock/outreach.db (writable; created on first run)
  [OPT]  Google OAuth    not configured (~/.warmknock/credentials.json) - optional; 1-Click Gmail Web Compose works without OAuth

All required checks passed.
```

### Step 3: Find an unclaimed starter issue or broken docs link (`tiny-fix`)

Before writing to a founder, scan their public site and GitHub org for open issues with `0` competing pull requests, HTTP `404` links in `/docs`, and outdated PyPI or npm version pins in READMEs:

```console
$ uvx warmknock tiny-fix https://kestrel.dev
TINY-FIX  kestrel.dev  (github=kestrel-hq, found=2)
  1. [unclaimed_issue] Retry race on 429 responses in Python SDK (#142)  https://github.com/kestrel-hq/kestrel/issues/142
  2. [broken_doc_link] /docs/quickstart/webhooks -> HTTP 404  https://kestrel.dev/docs/quickstart/webhooks
Brief     ~/.warmknock/fixes/kestrel.dev/PATCH_BRIEF.md (local only; never auto-opens PRs)
```

Open `~/.warmknock/fixes/kestrel.dev/PATCH_BRIEF.md`, reproduce one of the findings locally, and pass what you observed into `--note` in the next step.

### Step 4: Compile your 1-page Typst brief and draft (`research`)

```console
$ uvx warmknock research https://kestrel.dev \
    --mode internship \
    --theme stripe_rfc \
    --note "reproduced the 429 retry race in kestrel-python #142 locally"
RESEARCH  Kestrel (kestrel.dev)  archetype=changelog_hook
TO        alex@kestrel.dev
PDF       ~/.warmknock/research/pdfs/kestrel-architecture-aarav.pdf  (theme=stripe_rfc, compiled in 78ms)
Markdown  ~/.warmknock/research/kestrel.dev.md
TIMING    Best send window: Tue 8:45 AM PDT (San Francisco) / Tue 9:15 PM IST
GMAIL ↗   https://mail.google.com/mail/?view=cm&fs=1&to=alex%40kestrel.dev&su=kestrel-python+retry+race+%28%23142%29&body=...
╭─ Subject: kestrel-python retry race (#142) ──────────────────────────────────────╮
│ Hi Alex,                                                                         │
│                                                                                  │
│ Reproduced the 429 retry race in kestrel-python (issue 142) when Retry-After is  │
│ absent. Shared worker leases pile up on the same backoff tick.                   │
│                                                                                  │
│ Built raft-kv and mcp-trace in Rust and Python, handling jittered lease retries  │
│ across 3 merged upstream PRs. Put together a 1-page note mapping a bounded       │
│ token-bucket fix for Kestrel.                                                    │
│                                                                                  │
│ Happy to send the 1-page PDF if useful, or hop on a 15-min call next week.       │
│                                                                                  │
│ Aarav                                                                            │
╰──────────────────────────────────────────────────────────────────────────────────╯
```

> **Why Touch #1 skips PDF attachments by default:** Unsolicited attachments from first-time senders hurt inbox placement on Google Workspace. Offer the 1-page PDF in plain text on Touch #1, then attach `~/.warmknock/research/pdfs/kestrel-architecture-aarav.pdf` when they reply (or pass `--attach-pdf` on warm introductions).

### Step 5: Inspect the PDF and edit copy in `studio`

```console
$ uvx warmknock studio
● WarmKnock Studio running at http://127.0.0.1:7842 (Draft-Only · press Ctrl+C to stop)
```

Open `http://127.0.0.1:7842` in your browser to preview the compiled PDF side-by-side with your email draft, check live 19-rule prose lint highlights as you edit, and click **Open in Gmail** when you are ready to send.

---

## 4. Walkthrough B: Zero-API-key workflow in Claude Code, Cursor, and Antigravity (`warmknock-mcp`)

When you connect `warmknock-mcp` to Claude Code, Claude Desktop, Cursor, Codex, Windsurf, VS Code, or Antigravity, **your coding agent performs the reasoning step** while `warmknock-mcp` handles public scraping, GitHub issue checks, sandboxed Typst PDF rendering, prose linting, and SQLite tracking. You spend `$0` on separate LLM API keys and need zero Google OAuth files.

### 1. Install the skill and MCP server

Add the agent skill to your workspace or global skills folder:

```console
$ npx skills add Sreejesh06/warmknock
```

Then register `warmknock-mcp` in your editor config:

- **Claude Desktop:** `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows)
- **Cursor:** `.cursor/mcp.json` or `~/.cursor/mcp.json`
- **Antigravity:** `~/.gemini/antigravity/mcp_config.json`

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

For **VS Code** (`.vscode/mcp.json`), place the entry under `"servers"` with `"type": "stdio"`:

```json
{
  "servers": {
    "warmknock": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "warmknock", "warmknock-mcp"]
    }
  }
}
```

### 2. All 7 `warmknock-mcp` tools

| Tool | Key Arguments | What It Returns |
| :--- | :--- | :--- |
| `discover_startups` | `source="yc"` (`yc`, `launchhn`, `hn`, `producthunt`, `all`), `regions=""`, `max_team_size=25`, `limit=5` | Uncontacted `<25`-person leads deduplicated against `outreach.db` |
| `inspect_company_signals` | `url`, `scraper=""` (`http`, `firecrawl`, `jina`), `search=""` (`default`, `hn`, `tavily`, `serpapi`) | SSRF-guarded page excerpts, linked GitHub repos/issues, HN mentions, open roles, verified contact email, send window, and `profile.json` anchors |
| `find_tiny_fixes` | `url_or_repo`, `write_patch_brief=False` | Ranked `0`-PR GitHub issues, `/docs` `404` links, stale package pins, and optional `PATCH_BRIEF.md` path |
| `generate_teardown_pdf` | `domain`, `company_name`, `dossier` (`CompanyResearch` dict), `theme="auto"`, `mode="internship"`, `founder_name=""`, `company_url=""`, `pr_url=""`, `human_note=""` | Compiles `<research_dir>/pdfs/<domain>-teardown.pdf` in ~80ms, writes `<domain>.md`, and stores the dossier in SQLite |
| `lint_draft` | `text` (raw string), `context="auto"` (`auto`, `short`, `document`) | Structured 19-rule lint findings (`clean`, `issue_count`, `issues`, `report`) |
| `draft_outreach_email` | `domain`, `to_email`, `subject`, `body`, `company_name=""`, `founder_name=""`, `mode="internship"`, `pr_url=""`, `human_note=""`, `pdf_path=""` | Returns `status: "staged"` + `gmail_compose_url` when clean, or `status: "rejected"` + `lint_issues` and `fix_hint` so the agent tightens the copy |
| `sync_crm` | `action="status"` (`status`, `mark_stage`, `due_followups`, `export_csv`), `domain=""`, `stage=""`, `csv_path=""` | Reads or updates SQLite stages, lists due follow-ups, or writes formula-safe CSV exports inside `$WARMKNOCK_HOME` |

### 3. Example prompt to give your coding agent

```text
Use warmknock to find 3 remote developer-tools startups from YC under 20 people,
check kestrel.dev for unclaimed 0-PR GitHub issues, ask me for a 1-line observation
before drafting, compile a stripe_rfc PDF brief, and stage a lint-clean email link.
```

---

## 5. Walkthrough C: Independent consultants and founder call prep (`--mode freelance-audit` and `prep`)

Independent engineers pitching fixed-scope weekend audits or 1-to-2-week pilots can pair `--mode freelance-audit` with `warmknock prep`.

### Scoped audit brief + compose link (`freelance-audit`)

`--mode freelance-audit` defaults to the `arch_matrix` Typst template (mapping each open repo gap to a scoped deliverable and your matching shipped repo), enforces a `30`-to-`115` word plain-text limit, and checks that your ask names a concrete engagement (`scope`, `pilot`, `audit`, `weekend`, `prototype`, `deliver`, or `milestone`):

```console
$ uvx warmknock target https://kestrel.dev \
    --mode freelance-audit \
    --compose-only \
    --note "reproduced webhook DLQ retry storm (#142) when downstream omits Retry-After"
DRAFTED   kestrel.dev -> alex@kestrel.dev  mailto: high
PDF       kestrel.dev -> ~/.warmknock/research/pdfs/kestrel-architecture-kiran.pdf (arch_matrix)
RESEARCH  kestrel.dev -> ~/.warmknock/research/kestrel.dev.md
TIMING    Best send window: Tue 8:45 AM PDT (San Francisco) / Tue 9:15 PM IST
Gmail ↗   https://mail.google.com/mail/?view=cm&fs=1&to=alex%40kestrel.dev&su=kestrel+webhook+dlq+backoff+%28%23142%29&body=...
```

### 15-minute founder call battlecard (`prep`)

When a founder replies to book a call, `warmknock prep <domain>` pulls your original pitch and `human_note` from `outreach.db`, fetches new GitHub commits pushed since your email went out, and builds a 1-page call sheet:

```console
$ uvx warmknock prep kestrel.dev \
    --reply "Free Thursday 10am PT, curious how you would scope the retry pilot." \
    -o ~/.warmknock/research/kestrel-prep.md
```

The generated Markdown battlecard covers five sections:
1. **What You Pitched:** Your exact subject line, `human_note`, cited bottleneck, and promised deliverable so you do not walk into the call cold.
2. **What Changed Since You Wrote:** Commits pushed to the startup's GitHub repos after `sent_at`, active open issues, and recent HN or press mentions.
3. **Know Your Own Code Cold:** Which of your `profile.json` repositories matched their stack and which trade-offs to review beforehand.
4. **Questions Worth Asking:** Three architecture and rollout questions tailored to their stack.
5. **Closing on a 48-Hour Trial PR:** A concrete closing prompt offering a scoped 48-hour patch or prototype instead of a generic take-home test.

---

## 6. Walkthrough D: Open-source contributors and hackathon organizers (`oss-first-pr` and `hackathon-sponsor`)

### Upstream OSS maintainer notes (`--mode oss-first-pr`)

Open-source maintainers deal with high issue volume and drive-by noise. To keep upstream outreach respectful, `--mode oss-first-pr` enforces two rules in code before scraping or calling an LLM:

1. **Hard `--pr-url` gate:** You must supply an existing HTTPS GitHub pull request URL (`https://github.com/<org>/<repo>/pull/<N>`) that you wrote and tested locally. Passing a missing URL or an `/issues/` URL exits immediately with code `2`:
   ```console
   $ uvx warmknock research https://kestrel.dev --mode oss-first-pr
   Mode 'oss-first-pr' requires a real GitHub pull request URL via `--pr-url https://github.com/<org>/<repo>/pull/<N>`. Run `warmknock tiny-fix <url>` first to find an unclaimed starter issue and open a human-tested PR.
   ```
2. **Automatic tool-usage disclosure:** Valid runs default to the `academic_systems` Typst layout (`Open-Source First-PR Technical Note`) and append an honest disclosure footer to both the PDF and email draft:
   ```console
   $ uvx warmknock research https://kestrel.dev \
       --mode oss-first-pr \
       --pr-url https://github.com/kestrel-hq/kestrel/pull/148 \
       --note "added jittered Retry-After fallback and 4 unit tests in tests/test_retry.py"
   RESEARCH  Kestrel (kestrel.dev)  archetype=oss_pr_context
   PDF       ~/.warmknock/research/pdfs/kestrel-architecture-aarav.pdf  (theme=academic_systems, compiled in 81ms)
   Markdown  ~/.warmknock/research/kestrel.dev.md
   GMAIL ↗   https://mail.google.com/mail/?view=cm&fs=1&...
   ╭─ Subject: Context on PR #148 (429 retry jitter) ─────────────────────────────────╮
   │ Hi Alex,                                                                         │
   │ ...                                                                              │
   │ Note: Used WarmKnock to organize repo signals while preparing PR 148; patch and  │
   │ tests verified locally by hand.                                                  │
   ╰──────────────────────────────────────────────────────────────────────────────────╯
   ```

### University hackathon sponsorships (`--mode hackathon-sponsor`)

Student organizers pitching DevRel or engineering teams for API credits, workshop slots, or prize tracks can run `--mode hackathon-sponsor` (defaults to `arch_matrix`, `30`-to-`115` words, no `--pr-url` needed):

```console
$ uvx warmknock research https://kestrel.dev \
    --mode hackathon-sponsor \
    --note "420 student builders registered for February systems track; testing Kestrel webhook SDK for starter kit"
```

---

## 7. Inside the 1-page Typst PDF (`--theme`)

Every brief compiles offline to a single US Letter (`8.5in x 11in`) page in ~75-85ms inside an empty temporary sandbox directory (`root=<empty_tmp_dir>`), passing dynamic strings exclusively as JSON data (`sys.inputs.payload`) so untrusted web text can never read local files or execute Typst markup.

Each PDF includes your allowlisted `profile.json` header links, a 2-3 sentence technical summary, live public signals (`/docs`, changelog, GitHub issues, HN), detected stack, 2-3 specific edge cases, a phased First 30 Days plan, matched repositories from your Shipped Work, and 3 engineering call questions.

| Theme (`--theme`) | Visual Structure | Default Mode / Good Fit |
| :--- | :--- | :--- |
| `stripe_rfc` | Sans-serif engineering RFC memo with 4-column bordered metadata header, cobalt left-bordered summary box, `ISSUE 1..N` cards, and terracotta timeline pills | APIs, infrastructure, fintech, developer tools |
| `linear_minimal` | Two-column Swiss left-rail layout (`92pt` numbered terracotta index rail + generous right prose column) framed by hairline rules | Product SaaS, AI apps, design and full-stack engineering |
| `academic_systems` | Justified `Libertinus Serif` systems-paper layout with centered abstract box, `[1]..[N]` signal citations, `§1`-`§6` headers, and a booktabs table | Default for `--mode oss-first-pr`; compilers, databases, ML systems |
| `arch_matrix` | Dark masthead banner with metric pills, side-by-side Company/Author cards, and a 4-column matrix mapping `Open Gap -> First 30 Days -> Shipped Work` | Default for `--mode freelance-audit` and `--mode hackathon-sponsor` |

When `--theme auto` is active on `--mode internship`, `warmknock` picks deterministically via `sha256("<your_email_or_name>:<domain>")[0] % 4` so two candidates emailing the same founder do not attach identical layouts.

---

## 8. Prose linter (`warmknock lint`)

`warmknock lint` scans outreach drafts or Markdown documentation in `O(N)` linear time across 19 named patterns (banned hype words, empty filler phrases, inflated adverbs, throat-clearing openers, faux-insight setups, `not X, it's Y` binary contrasts, `Not X. Not Y.` negative lists, dramatic lowercase colon reveals, trailing `-ing` commentary, importance puffery, interpretive asides, weasel attribution, weak verb padding, rhetorical setups, stacked dramatic fragments, summary endings, heading emojis, mid-sentence bolding clusters, and em-dash overuse).

It ignores fenced code blocks, inline backticks, and URLs, and never rewrites your prose or assigns an arbitrary score.

```console
# Clean short email (exits 0)
$ uvx warmknock lint "Hi Alex, I reproduced issue #142 in kestrel-python and have a 20-line fix with tests ready."
CLEAN (<inline>): 0 lint warnings.

# Draft containing filler patterns (prints exact line + pattern + fix, exits 1)
$ uvx warmknock lint "I hope this email finds you well. This is not just a bug fix, it's a seamless game-changer."
Flagged 2 lint warning(s):
L1 [banned_words] "I hope this email finds you well. This is not just a bug fix, it's a seamless game-changer." -> Fix: Cut the filler word or cliche and state a concrete fact, mechanism, or number.
L1 [binary_contrast] "I hope this email finds you well. This is not just a bug fix, it's a seamless game-changer." -> Fix: State what it IS directly instead of framing a 'not X, it's Y' contrast.
```

Pass a file path and `--context document` (or `--json` for CI scripts) to lint Markdown docs:

```console
$ uvx warmknock lint docs/USER_GUIDE.md --context document
CLEAN (docs/USER_GUIDE.md): 0 lint warnings.
```

---

## 9. Batch runs, pipeline tracking, and CRM sync

### Queuing and running small batches (`add-target` and `run`)

`warmknock` enforces a default ceiling of `10` drafts per day (`MAX_DRAFTS_PER_DAY=10`) and deduplicates every domain in SQLite so you never draft the same startup twice:

```console
# Queue specific domains first (or import a CSV with --csv leads.csv)
$ uvx warmknock add-target https://kestrel.dev https://orbitdb.dev
queued  kestrel.dev
queued  orbitdb.dev

# Process queued targets + public sources (yc | launchhn | hn | producthunt | all) without Gmail OAuth
$ uvx warmknock run --limit 5 --source yc --compose-only
```

### Tracking stages, CSV export, Google Sheets, and Streak

```console
# View totals, stages, recent drafts, and recent runs
$ uvx warmknock status --events 5
Companies tracked: 12   Drafts created: 8   Skipped: 3   Queued: 1
Tracker: drafted: 3   sent: 4   interview: 1

# Update a company's stage manually (draft gone | sent | bounced | replied | interview | offer | closed)
$ uvx warmknock mark kestrel.dev interview
kestrel.dev: interview

# Copy-paste LinkedIn connection note (<200 chars; warmknock never touches LinkedIn itself)
$ uvx warmknock linkedin kestrel.dev

# Export all tracked companies to CSV
$ uvx warmknock export --csv ./pipeline.csv
Wrote 8 companies to ./pipeline.csv

# Optional (with Google OAuth): reconcile sent/replied/bounced mail, draft 1 in-thread follow-up, or sync Sheets
$ uvx warmknock track --auth-read
$ uvx warmknock followups --after-days 7 --dry-run
$ uvx warmknock sync-sheet --dry-run
$ uvx warmknock sync-streak --dry-run
```

---

## 10. Where files live, environment variables, and exit codes

### Data folder resolution order

On every command, `warmknock` picks its active data directory in this exact order:

1. **`$WARMKNOCK_HOME`** if set in your environment (`export WARMKNOCK_HOME=~/work/client-a`).
2. **Current directory (`./`)** if `./profile.json` already exists as a file there (handy for isolated per-project folders or source checkouts).
3. **`~/.warmknock/`** (`%USERPROFILE%\.warmknock\` on Windows), created with `0700` directory permissions.

Run `uvx warmknock doctor` at any time to see which folder is active. Inside that folder:
- `profile.json` (`0600`): Allowlisted resume + GitHub profile.
- `.env` (`0600`): Optional API keys and pipeline overrides.
- `outreach.db`: Local SQLite database tracking domains, stages, dossiers, and run logs.
- `research/<domain>.md` and `research/pdfs/*.pdf`: Markdown research notes and compiled 1-page Typst briefs.
- `fixes/<slug>/PATCH_BRIEF.md`: Local unclaimed-issue and broken-docs briefs from `tiny-fix`.
- `credentials.json` and `token.json` (`0600`): Optional Google Cloud Desktop OAuth files.

### Key `.env` and shell environment variables

Shell environment variables override values in `<data_folder>/.env`:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `WARMKNOCK_HOME` | `~/.warmknock` | Override active data directory (set in shell or MCP `env`) |
| `LLM_PROVIDER` | `gemini` | Standalone CLI LLM backend (`gemini` or `anthropic`) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | `""` / `gemini-3.5-flash-lite` | Gemini key and model for CLI drafting |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | `""` / `claude-haiku-5-5` | Anthropic key and model when `LLM_PROVIDER=anthropic` |
| `GITHUB_TOKEN` (or `GH_TOKEN`) | `""` | Raises GitHub REST rate limits from 60 to 5,000 req/hr in `init` and `tiny-fix` |
| `MAX_DRAFTS_PER_DAY` | `10` | Hard daily cap across CLI and MCP drafting |
| `YC_MAX_TEAM_SIZE` / `MAX_EMPLOYEES` | `25` / `100` | Team-size filters for YC leads and company enrichment |
| `PREFER_REGIONS` | `""` | Comma-separated priority regions (for example `India,Remote`) |
| `SCRAPER_PROVIDER` / `SEARCH_PROVIDER` | `http` / `default` | Default scraper (`http`, `firecrawl`, `jina`) and search (`default`, `hn`, `tavily`, `serpapi`) |
| `FIRECRAWL_API_KEY` / `JINA_API_KEY` | `""` | Optional keys when using `--scraper firecrawl` or `--scraper jina` |
| `TAVILY_API_KEY` / `SERPAPI_API_KEY` | `""` | Optional keys when using `--search tavily` or `--search serpapi` |
| `FOLLOW_UP_AFTER_DAYS` | `7` | Days without a reply before `warmknock followups` drafts one follow-up |
| `GSHEET_TRACKER_ID` / `STREAK_API_KEY` | `""` | Optional IDs/keys for `sync-sheet` and `sync-streak` |
| `HEADLESS` | `0` | Set `1` on SSH/CI hosts so missing OAuth tokens fail immediately instead of opening a browser |

### CLI exit codes and machine-readable JSON

| Exit Code | Meaning | Examples |
| :--- | :--- | :--- |
| `0` | Success / clean | `doctor` passed all required checks; `lint` found `0` warnings; `research` or `tiny-fix` succeeded |
| `1` | Runtime or check failure | `doctor` missing `profile.json` or LLM key; `lint` flagged `>=1` issue; network/SQLite error; unknown domain in `mark` |
| `2` | Usage or gate error | `--mode oss-first-pr` without valid `--pr-url`; invalid `--mode`, `--theme`, or stage name; missing CLI arguments |

Commands with structured JSON output for scripts and CI:
- `uvx warmknock doctor --json`
- `uvx warmknock lint <file_or_text> --json`
- `uvx warmknock sync-streak --json-payload ./streak.json`
- For structured JSON across discovery, scraping, tiny-fix, and CRM stages, call `warmknock-mcp` over stdio or export flat rows via `uvx warmknock export --csv ./out.csv`.

---

## 11. Fixing common errors

1. **`Gmail OAuth Not Configured (credentials.json not found)` when running `target` or `run`:**
   Add `--compose-only` so `warmknock` emits 1-click Gmail Web Compose links instead of calling the Gmail API:
   ```console
   $ uvx warmknock target https://kestrel.dev --compose-only
   ```
2. **`[FAIL] LLM API key` in `warmknock doctor` right after `init`:**
   `init` creates `~/.warmknock/.env` with an empty key placeholder. Add `GEMINI_API_KEY` (or run via `warmknock-mcp` where no key is needed):
   ```console
   $ echo 'GEMINI_API_KEY=your_key_here' >> ~/.warmknock/.env && uvx warmknock doctor
   ```
3. **GitHub `403 rate limit exceeded` during `init` or `tiny-fix` on shared campus or office Wi-Fi:**
   Pass a GitHub token from the `gh` CLI to raise your quota from 60 to 5,000 requests/hour:
   ```console
   $ GITHUB_TOKEN="$(gh auth token)" uvx warmknock tiny-fix https://kestrel.dev
   ```
4. **`spawn uvx ENOENT` in Claude Desktop on macOS:**
   macOS GUI apps do not read `~/.zshrc` `PATH` additions. Run `which uvx` in Terminal (usually `$HOME/.local/bin/uvx` or `/opt/homebrew/bin/uvx`) and put that full executable path in `"command"` inside `claude_desktop_config.json`.
5. **`warmknock: command not found` right after `uv tool install warmknock`:**
   Add `~/.local/bin` to your shell `PATH` and open a new terminal tab:
   ```console
   $ uv tool update-shell
   ```
