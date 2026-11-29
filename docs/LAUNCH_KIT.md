# proofreach v1.1.0 launch kit (`@Sreejesh06`)

Draft posts, timing windows, media pairings, and tough-question notes for sharing [`Sreejesh06/proofreach`](https://github.com/Sreejesh06/proofreach) on Show HN, Reddit (`r/SideProject`, `r/developersIndia`, `r/csMajors`), X, and LinkedIn.

---

## Posting schedule and asset map

| Channel | Best Window (IST / PST) | Media Asset | Angle |
| :--- | :--- | :--- | :--- |
| 1. Show HN | Tue or Wed, 10:00 PM IST (`8:30 AM PST`) | Direct repo URL (`README.md` loads `<picture>` banner and `assets/demo-preview.gif`) | Local 80ms Typst PDFs, `0`-PR GitHub issue scan, `drafts.create` invariant, zero browser scraping, MCP + skill |
| 2. `r/SideProject` | Thu, 7:30 PM IST (`6:00 AM PST`) | Native `proofreach-demo.mp4` (`1080p 60fps`), repo URL in first comment | Turning 3 hours of manual startup research into a 90-second local CLI + `127.0.0.1:7842` review studio |
| 3. `r/developersIndia` | Sat or Sun, 11:00 AM IST | Native `proofreach-demo.mp4` or 3-image gallery (studio, Typst PDF, CLI) | Off-campus startup outreach in India, Naukri/Internshala alert parser, `.ac.in` cap, `$0` API keys via Cursor/Claude Code |
| 4. `r/csMajors` | Tue, 9:30 PM IST (`8:00 AM PST`) | Plain text post with GitHub link at bottom | What happened across 58 seed startups vs 1,500-applicant ATS queues |
| 5. X thread | Same day as Show HN, 9:45 PM IST | `proofreach-demo.mp4` on post 1 + 4-theme comparison PNG on post 4 | 7-post technical walkthrough + install commands |
| 6. LinkedIn | Wed or Thu, 9:30 AM IST (or `7:30 PM IST` for US + India) | Native `proofreach-demo.mp4` (`1080p 60fps`) | 3rd-year CSE + CNCF contributor notes on testing cold proof-of-work across 58 startups |

---

## 1. Hacker News (`Show HN`)

### Title (76 chars, under HN's 80-char limit)
`Show HN: Proofreach - Local CLI and MCP for seed startup engineering notes`

### URL
`https://github.com/Sreejesh06/proofreach`

### First comment by author

Hi HN, I'm Sreejesh, a 3rd-year CSE undergrad in India (FOSSEE intern at IIT Bombay; most of my evenings go into upstream CNCF and Linux Foundation repos, around 643 commits so far).

While looking for startup internships this year, I ran into an ugly loop. Auto-apply bots (`AIHawk`, `LazyApply`, etc.) dump 1,200+ LLM-rewritten resumes onto every remote startup listing within two days. Most `<25`-person seed CTOs I talked to stopped reading their Ashby queues altogether and started hiring people who showed up in their inbox or GitHub issues first.

When I tested cold outreach across 58 seed startups by reading their `/docs`, reproducing an unclaimed SDK bug, and writing a 1-page note on how I'd fix it, founders actually wrote back. Doing that by hand took me about three hours of tab-switching per company.

I built `proofreach` (MIT, grown out of Poushali Bhattacharyya's `seedreach`) to automate the public reconnaissance and PDF typesetting while keeping my own notes and the Send button manual.

A few implementation details:

- `proofreach init` uses `pypdf` to pull both visible text and hidden LaTeX `/Annots` `/URI` hyperlinks out of `cv.pdf`, then cross-checks public repos and merged external PRs via GitHub REST. Any URL or number missing from those two sources gets stripped before drafting, so the model cannot invent projects or fake metrics.
- `tiny-fix` and `research` pull `<25`-person teams from YC, Launch HN, Ask HN *Who is Hiring*, Product Hunt, and forwarded job-alert emails. From there it checks `/docs`, `/changelog`, HN Algolia threads, and open GitHub issues that have `0` open cross-referenced PRs. No Playwright sessions or LinkedIn cookies touch the network.
- PDFs compile offline in ~80ms through Python's `typst` wheel. Untrusted strings from scraped issues go in strictly via `json(bytes(sys.inputs.at("payload")))` inside an empty `--root` temp directory, so an issue title containing `#include "/etc/passwd"` or `$100M` renders as literal text instead of executing Typst markup or reading host files.
- To avoid the "500 students sending the same yellow Roboto Google Doc" problem, `proofreach` hashes `(user, domain)` across 4 different Typst layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`), asks for a 1-line human `--note`, runs Peter Yang's `no-ai-slop` detector on the email text, caps output at 10 drafts a day, and never sends mail (`test_gmail_client_never_sends` locks Gmail to `drafts.create` or `view=cm` compose URLs).
- On `--mode oss-first-pr`, it refuses to generate maintainer emails unless you pass a real `--pr-url` and appends an AI-tool disclosure line. Reviewing cold AI GSoC proposals on CNCF repos is miserable, and I didn't want to ship a tool that makes that worse.

If you already pay for Claude Code, Cursor, or Codex, `npx skills add Sreejesh06/proofreach` runs the whole workflow with `$0` in extra API keys. It also runs as an MCP server (`uvx --from proofreach proofreach-mcp`) or standalone CLI (`uv tool install proofreach` + `proofreach studio` on `127.0.0.1:7842`).

Happy to dig into the Typst `sys.inputs` sandbox, the `no-ai-slop` rules, or the spots where homepage scraping still gets tripped up by heavy marketing copy.

### Notes for expected HN questions

**Q: Won't founders spot these notes right away once 30 people run it on the same YC batch?**

A: That worried me more than anything else while testing on real companies. Four things keep outputs from converging: (1) Touch #1 defaults to a 70-95 word plain-text email with zero PDF attachments unless you pass `--attach-pdf`, (2) `research` asks for a 1-line `--note` from trying the product yourself, (3) `tiny-fix` points people at specific unclaimed GitHub issues, `404` doc links, and outdated PyPI/npm pins rather than summarizing the landing page, and (4) PDFs rotate across four distinct Typst layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`). Also, when a stealth startup has zero public docs or repos, `proofreach` skips fake architecture guesswork and writes a plain 65-word intro instead.

**Q: Why local Typst instead of HTML-to-PDF, WeasyPrint, or Playwright?**

A: Playwright downloads ~250MB of Chromium, and WeasyPrint breaks on half of macOS and Windows setups until users debug `brew install pango` and Cairo shared libraries. The `typst` Python wheel bundles a ~10MB Rust binary that compiles a 2-page technical note in ~80ms completely offline. Passing a JSON payload through `sys.inputs` also sidesteps all the string-escaping bugs you normally hit generating LaTeX from untrusted web text.

---

## 2. Reddit (`r/SideProject`)

### Title
`After testing cold engineering notes on 58 seed startups, I open-sourced the local CLI + localhost studio I built to automate the research legwork (80ms Typst PDF, draft-only)`

### Body

Hey `r/SideProject`, sharing `proofreach` (`v1.1.0`, MIT), a local CLI and localhost review studio I built to reach `<25`-person engineering teams without touching ATS portals or auto-apply bots.

Whenever I clicked Easy Apply on a portal with 1,200 other applicants this year, I heard nothing back. When I spent an evening reading a seed startup's `/docs`, reproducing an open bug in their Python or Go SDK, and sending the founder an 85-word note with a 1-page fix plan, people actually replied. The annoying part was that pulling repo signals, formatting a clean PDF, and tracking follow-ups took me ~3 hours per company.

`proofreach` handles the mechanical parts locally and leaves the judgment calls to you:

- `proofreach init --resume cv.pdf --github yourhandle` reads visible text plus hidden `/Annots` hyperlinks out of LaTeX PDFs and checks your public GitHub repos and merged PRs, locking your real links and metrics into an allowlist.
- `proofreach tiny-fix <url>` scans a startup's GitHub org for open issues with `0` open PRs, dead `/docs` `404` links, and stale README package pins.
- `proofreach research <url> --note "..."` compiles an offline PDF in ~80ms using Typst across 4 layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) and checks the email draft against Peter Yang's `no-ai-slop` pattern rules.
- `proofreach studio` opens a local review UI on `127.0.0.1:7842` where you check the word count (`70-95` words), swap PDF themes with `t`, edit your personal note, and open Gmail Web Compose with `o`. It never sends mail automatically and caps daily drafts at 10.

Three ways to run it (costs `$0` in extra API keys if you already use Claude Code, Cursor, or Codex):

```bash
# Coding agent skill ($0 extra API keys)
npx skills add Sreejesh06/proofreach

# MCP server
uvx --from proofreach proofreach-mcp

# Standalone CLI
uv tool install proofreach && proofreach init --resume cv.pdf --github you
```

Repo (MIT): https://github.com/Sreejesh06/proofreach

Two things I'd love feedback on if you try it:
1. Does the `127.0.0.1:7842` keyboard loop (`j`/`k`/`t`/`o`) feel quick enough, or would you rather stay inside a terminal TUI?
2. Between `stripe_rfc` and `linear_minimal`, which PDF layout reads cleaner on a phone screen?

---

## 3. Reddit (`r/developersIndia`)

### Title
`I tested proof-of-work cold emails across 58 startups instead of spamming off-campus portals, and open-sourced the CLI I built for it (parses YC/HN/Internshala alerts, protects .ac.in accounts)`

### Body

Hi `r/developersIndia`, I'm a 3rd-year B.E. CSE student (`'28` batch, currently interning with FOSSEE at IIT Bombay and contributing upstream to CNCF repos).

If you've applied off-campus on LinkedIn or Wellfound lately, you already know how bleak the numbers are. A single remote intern post crosses 1,500 applicants overnight because thousands of people run auto-apply scripts, and half the listings never hire anyone.

What actually got me founder calls across 58 seed startups was picking `<25`-person teams from YC, Launch HN, or GitHub, finding a real gap in their `/docs` or open SDK issues, and sending a short 85-word email backed by a 1-page engineering plan. I originally forked `seedreach` for my own tracker and ended up rewriting most of it into `proofreach` (`v1.1.0`, MIT) so other students and indie devs here can run it without paying ₹15k/month for outbound SaaS tools or fighting Google Cloud OAuth verification screens.

A few parts built specifically for setups in India:

1. `$0` API-key workflow if you use Cursor, Claude Code, Codex, Windsurf, or Antigravity (`npx skills add Sreejesh06/proofreach` or `uvx --from proofreach proofreach-mcp`). Standalone CLI mode also runs fine on Gemini Flash-Lite's free tier.
2. Pulls `<25`-person startups from YC (supports `PREFER_REGIONS=India,Remote`), Launch HN, Ask HN, and Product Hunt, and includes parsers for Naukri, LinkedIn, and Internshala job-alert emails forwarded to your inbox. It never scrapes LinkedIn in a headless browser, so your account won't get banned like `AIHawk` users experienced.
3. Protects college `.ac.in` and `.edu` Google Workspace accounts. Campus admins suspend student accounts fast when mail-merge scripts bounce off guessed emails. `proofreach` checks MX records, blocks role addresses like `support@`, caps output at 10 drafts/day, prints a `<=5/day` warning on `.ac.in` addresses, and only stages drafts or `view=cm` Gmail compose tabs.
4. Ships four `--mode` playbooks: `internship` for startup SWE/AI roles, `freelance-audit` for fixed-scope weekend sprints (like shipping an MCP server or SDK fix), `oss-first-pr` (scans `0`-PR issues and requires a real `--pr-url` so nobody blasts GSoC maintainers with empty AI proposals), and `hackathon-sponsor` for college GDG / ACM / techfest teams pitching DevTool sponsors.

GitHub (MIT): https://github.com/Sreejesh06/proofreach

Runs offline-friendly on macOS, Linux, and Windows via `uv tool install proofreach` (uses Rust's `typst` Python wheel for ~80ms PDFs, no TeX Live install needed). If an Indian job-alert email format or a two-column Overleaf LaTeX resume trips up `proofreach init`, drop the layout pattern here and I'll push a fix today.

---

## 4. Reddit (`r/csMajors`)

### Title
`What happened when I sent codebase notes to 58 seed startups instead of joining 1,500-person Easy-Apply queues (and the MIT CLI I built to speed up the research)`

### Body

For big-tech summer internships, fast autofill extensions (`Simplify`, etc.) still make total sense because large companies pay recruiting teams to filter Workday and Greenhouse queues.

At `<25`-person seed and Series A startups, that funnel broke over the last year. Open-source Easy-Apply bots (`AIHawk` hit 32k GitHub stars before LinkedIn sent a cease-and-desist) flood a 6-person YC team with 1,200+ AI-tailored resumes in 48 hours. When anyone can click "rewrite resume to match JD" in three seconds, keyword overlap tells a founder nothing. A lot of 8-person teams I spoke with stopped posting intern listings publicly and just hired students who showed up in their GitHub repo or inbox having already read `/docs` and reproduced an open bug.

Doing that research across 58 startups worked way better for me than portals, though spending three hours per company switching between GitHub issues, changelogs, HN threads, and PDF formatting burned whole weekends. I ended up packaging my workflow into an open-source tool called `proofreach` (MIT).

What happens during a run:

- `proofreach init --resume cv.pdf --github you` extracts visible text and hidden hyperlinks from LaTeX resumes via `pypdf` and pulls your real GitHub repos and merged external PRs. If a link or metric isn't in your actual history, it gets stripped before drafting.
- `proofreach tiny-fix <url>` checks a startup's public GitHub org for open issues with `0` open PRs, dead `/docs` `404` links, and outdated README package pins.
- `proofreach research <url>` compiles a 1-page PDF note in ~80ms offline with Typst across 4 layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`), runs a `no-ai-slop` check on the email, and keeps Touch #1 between 70 and 95 words so a founder can read it on their phone in 15 seconds.
- Zero LinkedIn browser scraping, `<=10` drafts/day cap so you don't lock your `.edu` Google Workspace account, and no auto-send code anywhere in the repo. You review everything on `127.0.0.1:7842` (`proofreach studio`) and click Send yourself in Gmail.

If you have Claude Code, Cursor, or Codex from student credits, you can run it with `$0` in extra API keys:

```bash
npx skills add Sreejesh06/proofreach
```

Or install standalone with `uv tool install proofreach`.

Repo: https://github.com/Sreejesh06/proofreach

Happy to share what bombed for me early on (like attaching two PDFs on cold email #1 or critiquing stealth startups that had almost nothing public) if anyone is running cold startup outreach this semester.

---

## 5. X launch thread (7 posts)

### Post 1 (attach native `1080p 60fps` `proofreach-demo.mp4`)
When a 10-person seed startup posts a role, bots dump 1,500 resumes into Ashby in 48 hours. Founders stop reading the queue and reply to people who actually read their codebase.

I just open-sourced `proofreach` v1.1.0 (MIT), a local CLI, MCP server, and agent skill for startup engineering notes.

### Post 2
2/ I tested this workflow across 58 seed startups as a 3rd-year CSE undergrad.

Reading `/docs`, reproducing open SDK issue `#142`, and writing a 1-page plan got real founder replies, while portals got silence. Doing the research by hand took 3 hours per startup, so I automated the legwork.

### Post 3
3/ Every run starts from verified facts:

- `proofreach init --resume cv.pdf --github you` pulls visible text + hidden LaTeX `/Annots` links via `pypdf` and checks your merged GitHub PRs.
- `proofreach tiny-fix` scans YC, Launch HN, and Ask HN teams for open GitHub issues with `0` open PRs, `/docs` 404s, and stale package pins.

### Post 4 (attach 4-up Typst theme preview PNG)
4/ If 500 students send YC founders the same yellow Roboto Google Doc, everyone gets tuned out.

`proofreach` compiles offline in ~80ms with Typst across 4 layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`), asks for your 1-line `--note`, and lints drafts with Peter Yang's `no-ai-slop` rules.

### Post 5
5/ Four `--mode` playbooks are built in:

- `internship`: `<25`-eng startup SWE/AI roles
- `freelance-audit`: Weekend `$500-$1.5k` SDK or MCP sprints
- `hackathon-sponsor`: Student club DevRel pitches
- `oss-first-pr`: Gated behind a real `--pr-url` + AI disclosure footer (after 643 CNCF commits, I refuse to ship a GSoC spam cannon)

### Post 6
6/ `proofreach studio` runs on `127.0.0.1:7842` (with `Host`, `Origin`, and CSRF checks):

- Check the `70-95` word count and `no-ai-slop` warnings beside the rendered PDF
- `j`/`k` navigate, `t` swap Typst layout, `o` open Gmail Web Compose (`view=cm`, no GCP OAuth needed)
- `drafts.create` invariant enforced in CI, capped at `<=10/day`

### Post 7
7/ Run it in 60 seconds with `$0` extra API keys inside Claude Code, Cursor, Codex, Windsurf, or Antigravity:

`npx skills add Sreejesh06/proofreach`

Or via MCP / CLI:
`uvx --from proofreach proofreach-mcp`
`uv tool install proofreach`

Code and docs (MIT):
https://github.com/Sreejesh06/proofreach

---

## 6. LinkedIn post

### Post copy (attach native `1080p 60fps` `proofreach-demo.mp4`)

Over the past few months I tested cold engineering outreach across 58 seed startups while finishing my 3rd year in CSE (interning with FOSSEE at IIT Bombay and contributing 643 commits across upstream CNCF and Linux Foundation repos).

What surprised me wasn't that job portals had low response rates. It was talking to founders at 8-to-15 person startups and hearing that when a remote listing hits 1,200 bot-submitted applications in two days, nobody on a small engineering team has time to open the queue.

The messages that started real conversations were much simpler. I read their `/docs` and `/changelog`, reproduced an unclaimed issue in their public SDK, linked a similar system I'd already shipped, and kept the first email under 90 words.

Doing that research manually took me close to three hours per company, so I packaged and open-sourced the tool I built for my own workflow: `proofreach` v1.1.0 (MIT).

What it does on your machine:

- `proofreach init` reads visible text and hidden LaTeX `/Annots` links from `cv.pdf` via `pypdf` and cross-checks your public GitHub repos and merged PRs so drafts only cite work you actually shipped.
- `proofreach tiny-fix` and `research` pull `<25`-person startups from YC, Launch HN, Ask HN, Product Hunt, and forwarded job-alert emails, then scan public `/docs` and GitHub repos for open issues with `0` open PRs (zero LinkedIn browser scraping).
- Compiles a 1-page engineering note PDF offline in ~80ms via Typst across four layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`), and checks every email draft against Peter Yang's `no-ai-slop` rules.
- Asks for your 1-line observation from trying the product, gates `--mode oss-first-pr` behind a real `--pr-url`, caps output at 10 drafts/day to protect student `.edu` and `.ac.in` accounts, and stages drafts via `proofreach studio` (`127.0.0.1:7842`) into Gmail Web Compose without ever auto-sending.

If you use Claude Code, Cursor, Codex, or Antigravity, you can run it with `$0` in extra API keys:
`npx skills add Sreejesh06/proofreach`

Or install standalone via `uv tool install proofreach` / `uvx --from proofreach proofreach-mcp`.

Repo and architecture notes:
https://github.com/Sreejesh06/proofreach

(Grown out of Poushali Bhattacharyya's MIT-licensed `seedreach` repo, with thanks for the clean starting point, and incorporating Peter Yang's `no-ai-slop` editorial checks.)
