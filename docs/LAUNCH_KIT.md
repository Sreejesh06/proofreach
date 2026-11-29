# `proofreach` v1.0.0 — Authentic Builder Launch Kit (`@Sreejesh06`)

This document contains ready-to-post launch copy, timing windows, asset pairings, and technical FAQ responses for launching **[`Sreejesh06/proofreach`](https://github.com/Sreejesh06/proofreach)** across **Show HN**, **Reddit (`r/SideProject`, `r/developersIndia`, `r/csMajors`)**, **X (Twitter)**, and **LinkedIn**.

---

## Launch Checklist & Optimal Timing Windows

| Channel | Best Posting Window (IST / PST) | Primary Visual Asset | Core Angle |
| :--- | :--- | :--- | :--- |
| **1. Show HN** | **Tue or Wed, 10:00 PM IST** (`8:30 AM PST`) | Direct link to `https://github.com/Sreejesh06/proofreach` (README `<picture>` + `assets/demo-preview.gif` loads instantly) | Anti-AIHawk engineering craft: local 80ms Typst RFCs, unclaimed-issue radar, `drafts.create` invariant, zero scraping, MCP/Skill |
| **2. `r/SideProject`** | **Thu, 7:30 PM IST** (`6:00 AM PST`) | Upload `proofreach-demo.mp4` (`1080p 60fps`) natively; repo link in top comment | 3.5 hours of manual startup research -> 90-second local CLI + `127.0.0.1:7842` triage studio |
| **3. `r/developersIndia`** | **Sat or Sun, 11:00 AM IST** | Upload `proofreach-demo.mp4` or 3-slide carousel (Studio + Typst RFC + CLI) | Escaping off-campus ATS ghost listings, Internshala alert parser, `.ac.in` safety cap, $0 API keys via Cursor/Claude Code |
| **4. `r/csMajors`** | **Tue, 9:30 PM IST** (`8:00 AM PST`) | Text post (high organic reach on `r/csMajors`) with GitHub link at bottom | Why `<25`-person seed startups ignore 1,500 Easy-Apply resumes and reply to 1-page engineering teardowns |
| **5. X (Twitter) Thread** | **Same day as Show HN, 9:45 PM IST** | Native `proofreach-demo.mp4` on Tweet #1 + theme comparison image on Tweet #4 | 7-post visual engineering breakdown + 3 one-line install commands |
| **6. LinkedIn** | **Wed or Thu, 9:30 AM IST** (or `7:30 PM IST` for US+India overlap) | Native `proofreach-demo.mp4` (`1080p 60fps`) | Maintainer + IITB intern perspective on why AI cover letters fail and how human-reviewed proof-of-work works |

---

## 1. Hacker News (`Show HN`)

### Title (78 chars — under HN's 80-char limit)
`Show HN: Proofreach – Open-source CLI/MCP for startup engineering teardowns`

*(Alternative title if emphasizing Typst + anti-auto-apply:*  
`Show HN: Proofreach – Pitch seed startups with Typst RFCs, not Easy-Apply bots`)*

### URL
`https://github.com/Sreejesh06/proofreach`

### Text / First Author Comment (Post immediately after submitting)

Hi HN — I'm Sreejesh, a CS undergrad in India (FOSSEE intern at IIT Bombay, mostly contributing upstream to CNCF/Linux Foundation repos).

Over the last year I watched two things break at the same time in early-stage hiring:
1. Candidates started running Easy-Apply bots (`AIHawk`, `LazyApply`, etc.) to submit 1,000 LLM-tailored resumes a week.
2. Seed-stage CTOs (<25 engineers) responded by turning off Easy Apply or hiring interns/engineers directly from GitHub and cold emails before ever posting on Ashby or Greenhouse.

Cold proof-of-work still gets 15–30% founder reply rates, because showing up with a concrete read on an open SDK issue or `/docs` bottleneck proves you actually looked at the product. Doing that research manually takes ~3 hours of tab-switching per startup.

I built `proofreach` (MIT, evolved from Poushali Bhattacharyya's `seedreach`) to automate the legwork without turning into a spam cannon.

What it actually does locally:
- **Profile grounding (`proofreach init`):** Extracts text + hidden LaTeX `/Annots` `/URI` links from your `cv.pdf` via `pypdf` and cross-checks your public GitHub repos and merged external PRs so the LLM can only cite links/metrics you actually shipped.
- **Public-only signal harvesting (`tiny-fix` + `research`):** Queries YC, Launch HN, Ask HN *Who is Hiring*, Product Hunt, and forwarded job-alert emails, then inspects public `/docs`, `/changelog`, HN Algolia threads, and open GitHub issues with `0` open cross-referenced PRs. Zero browser cookies or LinkedIn scraping.
- **80ms sandboxed Typst PDFs:** Compiles a 1-to-2 page technical RFC or contribution memo locally via `typst` (`json(bytes(sys.inputs.at("payload")))` inside an isolated `--root` temp dir, so untrusted issue strings like `#` or `$` never trigger markup injection or local file reads).
- **Anti-fingerprint & anti-spam guardrails:** If 500 students send the same Roboto Google Doc to YC founders, everyone loses. `proofreach` ships 4 distinct Typst layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`), asks for a 1-line human observation (`--note`), caps Touch #1 at 70–95 words, enforces `MAX_DRAFTS_PER_DAY = 10`, and **never sends email** (`test_gmail_client_never_sends` locks Gmail to `drafts.create` or zero-OAuth `view=cm` compose URLs).
- **Maintainer protection on `--mode oss-first-pr`:** As someone who reviews/writes CNCF patches, cold AI GSoC proposals drive maintainers crazy. `oss-first-pr` refuses to generate maintainer outreach unless you pass a real `--pr-url` and appends an explicit AI-tool disclosure footer.

You can run it with zero extra LLM API keys inside Claude Code / Cursor / Codex via `npx skills add Sreejesh06/proofreach`, as a `FastMCP` server (`uvx --from proofreach proofreach-mcp`), or standalone (`uv tool install proofreach` + `proofreach studio` on `127.0.0.1:7842`).

Happy to answer questions on the Typst `sys.inputs` sandboxing, the anti-slop filter, or where the bottleneck synthesis still gets things wrong.

### Pre-Drafted Replies to Expected Tough HN Questions

- **Q: *"Won't founders recognize these teardowns after 20 people use your tool on the same YC batch?"***  
  **A:** That was my #1 worry while building `v1.0.0` (we called it the "500-student fingerprint problem"). Four architectural choices mitigate it: (1) Touch #1 defaults to a plain 70–95 word email with zero unsolicited PDF attachments unless opted in, (2) we prompt for a 1-line human `--note` from actually trying the product/repo, (3) `tiny-fix` routes candidates toward different unclaimed GitHub issues/`404`s rather than generic homepage summaries, and (4) when generating a PDF, `proofreach` hashes `(user, domain)` across 4 structurally different Typst layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`). If a stealth startup has zero public docs/repos, it skips fake "architecture critiques" altogether and writes a humble 65-word intro.
- **Q: *"Why local Typst instead of HTML-to-PDF / WeasyPrint / Playwright?"***  
  **A:** Playwright pulls ~250MB of Chromium and WeasyPrint routinely breaks on macOS/Windows without `brew install pango` / Cairo system libs. Python's `typst` wheel is a ~10MB self-contained Rust binary that compiles a 2-page technical RFC in ~75–85ms offline with deterministic pagination. Passing data strictly via `sys_inputs={"payload": json.dumps(...)}` also avoids every LaTeX/Typst string-escaping bug.

---

## 2. Reddit — `r/SideProject`

### Title
`I got tired of seeing 1,500 bot applications per job post, so I built an open-source CLI + localhost studio that drafts real engineering teardowns for seed startups (80ms local Typst PDF, never auto-sends)`

### Body

Hey `r/SideProject` — sharing **proofreach (`v1.0.0`)**, an MIT-licensed developer tool I've been building and dogfooding to reach early-stage engineering teams (`<25` people) without touching ATS portals or spammy auto-appliers.

**The problem I wanted to solve:**
Whenever I pitched a seed startup by actually reading their `/docs`, finding an unclaimed bug in their GitHub SDK, and writing up a 1-page note on how I'd fix it, founders replied. Whenever I clicked "Apply" on a portal with 1,200 other applicants, silence.
But doing deep technical reconnaissance + formatting a clean PDF + tracking replies took ~3.5 hours per company.

**What `proofreach` automates (and what it deliberately keeps manual):**
- **1-command profile init:** `proofreach init --resume cv.pdf --github yourhandle` pulls both visible text and hidden `/Annots` links from LaTeX PDFs + verifies your real GitHub repos and merged PRs so it never hallucinates projects.
- **Unclaimed-wedge scanner (`proofreach tiny-fix`):** Scans a target startup's public GitHub org for open issues with `0` open PRs, broken `/docs` 404s, and stale README package versions.
- **80ms offline PDF engine:** Uses **Typst** locally across 4 distinct design systems (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) — zero Google Docs OAuth or headless Chrome needed.
- **Localhost Triage Studio (`proofreach studio`):** Runs strictly on `127.0.0.1:7842` so you can check the live word count (`70–95w` mobile skim target), green zero-slop check, cycle PDF themes with `t`, edit your 1-line personal observation, and open Gmail Web Compose in one click (`o`).
- **Hard safety rails:** Never auto-sends (`drafts.create` / `view=cm` only), caps daily drafts at `10/day`, and uses zero LinkedIn browser scraping.

**3 ways to try it (works with $0 extra API keys if you already use Cursor / Claude Code / Codex):**
```bash
# Option A: Coding Agent Skill ($0 extra API keys)
npx skills add Sreejesh06/proofreach

# Option B: MCP Server
uvx --from proofreach proofreach-mcp

# Option C: Standalone CLI
uv tool install proofreach && proofreach init --resume cv.pdf --github you
```

Repo (MIT): https://github.com/Sreejesh06/proofreach

Would genuinely appreciate critique on two things:
1. Does the `127.0.0.1:7842` triage UI feel fast enough with `j`/`k`/`t`/`o` keyboard shortcuts, or do you prefer pure TUI?
2. Which of the 4 Typst layouts (`stripe_rfc` vs `linear_minimal`) would you actually read on your phone if you were a founder?

---

## 3. Reddit — `r/developersIndia`

### Title
`Built an open-source alternative to Easy-Apply bots for off-campus startup internships & dev bounties — parses YC/HN/Internshala alerts, compiles local Typst teardowns, protects .ac.in emails (MIT)`

### Body

Hi `r/developersIndia` — I'm a B.E. CSE '28 student here in India (currently doing research internship work with FOSSEE, IIT Bombay and contributing upstream to CNCF projects).

Anyone applying off-campus right now knows how broken regular portals are: a single remote intern role on LinkedIn or Wellfound hits 1,500+ applications in 24 hours because half the internet is running Easy-Apply bots, and half the listings are ghost jobs anyway.

The only thing that consistently got me real conversations with startup CTOs and maintainers was **proof-of-work outreach** — finding a `<25`-person team on YC / Launch HN / GitHub, spotting a real issue in their docs or public repo, and sending a short 85-word note + a crisp 1-page architecture/contribution plan.

I originally forked `seedreach` for my own pipeline and spent the last few sprints re-architecting it into **`proofreach` (`v1.0.0`)** so any student or indie dev in India can run it cleanly without hitting Google Cloud OAuth walls or burning money on SaaS subscriptions.

**What's built specifically for our workflow:**
1. **`$0` API-Key Mode via Coding Agents:** If you already use Cursor, Claude Code, Windsurf, Codex, or Antigravity, run `npx skills add Sreejesh06/proofreach` or `uvx --from proofreach proofreach-mcp` — zero paid enrichment subscriptions (`Clay`/`Apollo` cost ₹15k+/mo) and zero extra LLM keys needed (or use Gemini Flash-Lite's free tier via CLI).
2. **India + Global Sourcing (`#82` fixed):** Pulls `<25`-person hiring startups from YC (with `PREFER_REGIONS=India,Remote` support), Launch HN, Ask HN, Product Hunt, plus a built-in **Naukri, LinkedIn & Internshala job-alert email parser** (reads alerts forwarded to your inbox — **zero browser scraping**, so your LinkedIn account never gets banned like `AIHawk` users did).
3. **College `.ac.in` / `.edu` Workspace Protection:** A lot of students don't realize Google Workspace for Education auto-suspends college `.ac.in` accounts if you send sudden cold email bursts or bounce off guessed addresses. `proofreach` blocks `info@`/unverified bounces via MX checks, enforces a hard `MAX_DRAFTS_PER_DAY = 10`, warns when `.ac.in` is detected, and **never sends automatically** (stages drafts or opens 1-click Gmail Web Compose).
4. **4 Built-In Playbooks (`--mode`):**
   - `internship` — Seed startup SWE/AI internships
   - `freelance-audit` — Pitching fixed-scope weekend engineering bounties (e.g., building an MCP server or SDK fix for newly funded startups)
   - `oss-first-pr` — Finds unclaimed GitHub issues (`0` open PRs) and requires a real `--pr-url` before drafting maintainer notes (no cold AI GSoC spam!)
   - `hackathon-sponsor` — For college GDG / coding club / fest teams pitching DevTool sponsors

**GitHub (100% MIT Open Source):** https://github.com/Sreejesh06/proofreach

Everything runs locally on macOS/Linux/Windows (`uv tool install proofreach`, ~80ms offline PDF generation via Rust's `typst` wheel — no LaTeX or Google Cloud `credentials.json` required). Let me know if any Indian job-alert format or LaTeX resume template trips up `proofreach init` and I'll patch it today.

---

## 4. Reddit — `r/csMajors`

### Title
`Why 800 Easy-Apply submissions get 0 interviews at seed startups — and the open-source proof-of-work tool I built instead`

### Body

If you're applying to Fortune 500 or FAANG summer internships, fast ATS autofill (`Simplify` etc.) still makes sense — big companies actually pay recruiters to read Workday/Greenhouse queues.

For **seed and Series A startups (`<25` engineers)**, the math flipped completely over the last 18 months:
- Open-source Easy-Apply bots (`AIHawk` hit 32k stars before LinkedIn issued a C&D) mean a 6-person YC startup gets **1,000+ AI-tailored resumes in 48 hours**.
- Because anyone can click "Tailor Resume to JD" in 3 seconds, keyword-matched resumes carry **zero signal** to a startup CTO.
- Most 5-to-15 person startups don't even post intern roles publicly anymore. They hire the student who shows up in the founder's inbox having actually read `/docs`, reproduced open GitHub issue `#142`, and written a concrete 1-page fix/plan.

The catch is doing that manually takes 3+ hours per company. So I open-sourced the engine I built for myself: **`proofreach`** (MIT).

**How it works without becoming another spam bot:**
- **Starts from your real code (`proofreach init --resume cv.pdf --github you`):** Extracts text + hidden hyperlinks from LaTeX resumes and pulls your real GitHub repos & merged external PRs. It strictly allowlists your real metrics/URLs so it never invents fake experience.
- **Finds real engineering wedges (`proofreach tiny-fix`):** Scans hiring seed startups (YC, Launch HN, Ask HN *Who is Hiring*, Product Hunt) for unclaimed open GitHub issues (`0` open PRs), `/docs` 404s, and SDK drift.
- **Compiles an 80ms local Typst RFC PDF:** Uses 4 distinct layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) so everyone's memo doesn't look like the same template, while keeping Touch #1 to a **70–95 word plain email** that a CTO can skim on their phone in 15 seconds.
- **Safe for `.edu` & LinkedIn:** Zero LinkedIn scraping (browserless public APIs only), `<=10/day` hard cap so you never trip university Google Workspace spam locks, and **test-enforced draft-only mode** — a human always reviews in `proofreach studio` (`127.0.0.1:7842`) and clicks Send in Gmail.

If you already have Claude Code, Cursor, or Codex from the student pack/pro tier, you can run it with **$0 extra API keys** in 60 seconds:
```bash
npx skills add Sreejesh06/proofreach
```
Or standalone via `uv tool install proofreach`.

Repo & full architecture docs: https://github.com/Sreejesh06/proofreach

Happy to share what worked (and what flopped) for me on Touch #1 word counts and founder follow-up timing if anyone is grinding startup outreach right now.

---

## 5. X (Twitter) Launch Thread (7 Posts)

### Post 1 (Attach native `1080p 60fps` `proofreach-demo.mp4`!)
Stop blasting 1,000 Easy-Apply portals. Show up in a founder's inbox with a real engineering teardown.

Today I'm open-sourcing **proofreach v1.0.0** (MIT) — a local CLI, MCP server & coding-agent skill that turns live GitHub issues + `/docs` signals into 80ms Typst RFC proposals and draft-only founder emails.

Zero browser scraping. Zero auto-send. 👇

### Post 2 (The Problem)
2/ Seed startups (<25 engineers) drown in 1,500 bot-tailored resumes within 48h of posting a role.

Meanwhile B2B sales tools (Clay + Instantly) cost $300/mo to send "Congrats on your seed round!" fluff.

Founders ignore both. They reply to builders who read the docs, spotted a real bug, and mapped out the fix.

### Post 3 (The Engine + `tiny-fix`)
3/ Before writing a word, `proofreach` grounds itself in primary evidence:

• `proofreach init --resume cv.pdf --github you` (extracts hidden LaTeX `/Annots` links + verified GitHub PRs)
• `proofreach tiny-fix` scans YC / Launch HN / Ask HN startups for unclaimed GitHub issues (`0` open PRs), `/docs` 404s & SDK drift.

### Post 4 (4 Typst Themes — Attach 4-up theme preview image)
4/ What happens if 500 devs send YC founders the exact same Google Doc template? Instant spam fatigue.

So `proofreach` compiles offline in ~80ms via **Typst** across 4 distinct design systems (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) + requires a 1-line human observation (`--note`).

### Post 5 (Playbooks + CNCF Guardrail)
5/ Ships with 4 purpose-built playbooks (`--mode`):

• `internship` — unposted seed SWE/AI roles
• `freelance-audit` — weekend $500–$1.5k SDK/MCP sprints
• `hackathon-sponsor` — campus club DevRel pitches
• `oss-first-pr` — hard-gated behind a real `--pr-url` + AI disclosure footer (as a 643-commit CNCF contributor: zero cold AI GSoC spam).

### Post 6 (Localhost Studio + Safety Invariants)
6/ Review everything side-by-side in `proofreach studio` (`127.0.0.1:7842`):

• `70–95w` mobile-skim check + programmatic `SLOP_PATTERNS` blocker
• `j`/`k` navigate, `t` swap Typst theme, `o` open 1-click Gmail Web Compose (`view=cm` — zero GCP OAuth needed)
• CI-locked `drafts.create` invariant + `<=10/day` `.edu`/`.ac.in` cap.

### Post 7 (3 Ways to Start in 60s + Link)
7/ Run it in 60 seconds with **$0 extra API keys** inside Claude Code, Cursor, Codex, Windsurf, or Antigravity:

`npx skills add Sreejesh06/proofreach`

Or via MCP / CLI:
`uvx --from proofreach proofreach-mcp`
`uv tool install proofreach`

100% MIT open source — star & try it here:
https://github.com/Sreejesh06/proofreach

---

## 6. LinkedIn Builder Post

### Post Copy (Attach native `1080p 60fps` `proofreach-demo.mp4`!)

Seed-stage startups (<25 engineers) don't have a talent shortage — they have a signal shortage.

When a single remote engineering listing receives 1,200+ bot-submitted applications in 48 hours, keyword-matched resumes stop meaning anything. Across both startup teams and open-source projects (where I've spent the past year contributing 643+ commits across CNCF & Linux Foundation repos alongside research work with FOSSEE at IIT Bombay), the people who actually get replies do something completely different:

They read the `/docs` and `/changelog`, find an unclaimed open GitHub issue, connect it to a system they've actually shipped, and send a concise, honest engineering note.

Doing that research manually takes ~3 hours per company. So I built and open-sourced **proofreach v1.0.0** (MIT) — a proof-of-work outreach engine for engineers, CS students, and indie builders.

How we engineered it to raise signal instead of adding noise:
• **Primary-source research (`tiny-fix` + `research`):** Harvests public YC, Launch HN, Ask HN, and Product Hunt launches, then inspects live `/docs`, changelogs, and open GitHub issues with `0` open PRs (zero LinkedIn browser scraping or account-ban risk).
• **Zero-hallucination profile grounding (`proofreach init`):** Parses your resume PDF (including hidden LaTeX `/Annots` links) and live GitHub repos/PRs into a strict provenance allowlist.
• **80ms offline Typst RFCs:** Compiles bespoke technical memos locally across 4 distinct design systems (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) so outreach never collapses into a single recognizable template.
• **Strict human-in-the-loop guardrails:** Enforces a 1-line human observation gate, caps drafts at `<=10/day` (protecting student `.edu`/`.ac.in` accounts), hard-gates `--mode oss-first-pr` behind a real `--pr-url`, and **never auto-sends** — staging cleanly via `proofreach studio` (`127.0.0.1:7842`) into 1-click Gmail Web Compose.

You can run it today with **$0 extra LLM API keys** inside Claude Code, Cursor, Codex, or Antigravity:
`npx skills add Sreejesh06/proofreach`

Or standalone via `uv tool install proofreach` / `uvx --from proofreach proofreach-mcp`.

Full source code, architecture docs, and 4 built-in playbooks (`internship`, `freelance-audit`, `oss-first-pr`, `hackathon-sponsor`) on GitHub:
https://github.com/Sreejesh06/proofreach

*(Originally evolved from Poushali Bhattacharyya's MIT-licensed `seedreach` foundation — thank you for the clean starting point.)*
