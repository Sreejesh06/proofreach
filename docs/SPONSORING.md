# Sponsoring warmknock

`warmknock` is an MIT-licensed CLI, MCP server (`warmknock-mcp`), and coding agent skill (`npx skills add Sreejesh06/warmknock`) used by software engineers, open-source contributors, and CS students to research seed startups and draft technical outreach notes.

During a run, `warmknock` reads a startup's public GitHub issues, `/docs`, `/changelog`, and Hacker News threads, compiles a local Typst PDF in ~80ms, and stages a human-reviewed plain-text draft in Gmail.

Sponsoring `warmknock` places your developer tool or API directly in the terminal flags, `.env.example`, MCP workflow, and `README.md` of working engineers who configure scraping, search, inference, and CRM keys every week.

---

## Why developer tools sponsor warmknock

1. **Engineers already configuring `.env` and MCP servers:** Everyone running `warmknock` writes code locally with `uv` or `pip`, uses coding agents like Claude Code, Cursor, Codex, or Windsurf, and sets up API keys for web extraction, search, model inference, and pipeline tracking.
2. **Optional CLI and MCP flags wired into real runs:** Each stage of the `warmknock` research pipeline maps to a clean provider adapter in `warmknock/providers.py`. Ecosystem sponsors can back a real `--scraper <partner>` or `--search <partner>` flag rather than buying a passive logo box.
3. **Strict anti-spam guardrails:** `warmknock` never auto-sends mail (`drafts.create` and `view=cm` only, enforced in CI), caps output at 10 drafts per day, never scrapes LinkedIn or browser cookies, and requires a real pull request URL before `--mode oss-first-pr` will run. Your brand sits next to careful engineering tools, never bulk outbound spam.

---

## Where partner APIs fit in the pipeline

Every adapter in `warmknock/providers.py` is opt-in and falls back to built-in HTTP, GitHub REST, HN Algolia, and RSS harvesters when no API key is set:

| Pipeline Stage | CLI / MCP Surface | Matching DevTool Categories |
| :--- | :--- | :--- |
| **JS-rendered docs & changelog extraction**<br>(`warmknock/intelligence/scraper.py` + `warmknock/providers.py`) | `warmknock run --scraper firecrawl`<br>`warmknock run --scraper jina`<br>`SCRAPER_PROVIDER=` in `.env.example` | Web scraping and Markdown APIs (such as Firecrawl or Jina AI) that turn client-rendered `/docs`, `/changelog`, and SPA portals into clean Markdown when plain HTTP misses dynamic content. |
| **Live startup & postmortem search**<br>(`warmknock/research.py` + `warmknock/providers.py`) | `warmknock run --search tavily`<br>`warmknock run --search serpapi`<br>`SEARCH_PROVIDER=` in `.env.example` | Search and SERP APIs (such as Tavily or SerpApi) that pull recent seed announcements, engineering blog postmortems, and founder technical interviews with cited URLs. |
| **CRM & workspace sync**<br>(`warmknock/mcp_server.py` + sync commands) | `warmknock sync-*` and MCP bridges | Tool routers and unified APIs (such as Composio or Apideck) connecting `warmknock` status updates to Notion, Linear, Attio, HubSpot, or Slack without custom OAuth plumbing. |
| **Low-latency structured extraction**<br>(`warmknock/config.py` + `warmknock/intelligence/`) | `LLM_PROVIDER=` and model presets | Fast inference gateways (such as Groq or OpenRouter) running Pydantic schema extraction and research synthesis in under a second. |
| **CI & pull request review**<br>(`.github/workflows/` + `README.md`) | Repository PR checks + partner table | Automated code review and security tools (such as CodeRabbit or Cubic) running visibly on every pull request and contributor fork. |

---

## Sponsorship tiers

All monthly tiers run month-to-month and can be cancelled anytime.

| Tier | Monthly Rate | What Is Included |
| :--- | :---: | :--- |
| **Community Backer** | `$50 / mo` | Company or individual name, link (with your `utm_source=warmknock` tag), and a one-line description in `README.md`, plus a thank-you note in `CHANGELOG.md` release notes. |
| **Ecosystem Partner**<br>*(Max 4 slots)* | `$250 / mo` | Partner row in the main `README.md` table (logo/name, two-sentence technical summary, CLI flag badge, and UTM link), an optional `--scraper <partner>` or `--search <partner>` adapter in `warmknock/providers.py` with a commented free-tier signup link in `.env.example`, and a quickstart example in `docs/`. |
| **Headline Sponsor**<br>*(1 slot)* | `$500 / mo` | Dark-mode and light-mode `<picture>` SVG banner placement directly below the `README.md` hero section, #1 row in the `README.md` partner table, an optional CLI/MCP adapter in `warmknock/providers.py` + `.env.example`, a `"Supported by <Partner>"` line in `warmknock --help`, and a dedicated integration guide in `docs/`. |

### Cloud, inference, and OSS tool credits

We also work with official open-source programs that provide CI compute, inference credits for eval suites, or PR review tooling on `Sreejesh06/warmknock`. Active infrastructure partners are listed in the `README.md` partner table.

---

## How to start (2 minutes)

Pick whichever billing path is easier for your DevRel or finance team:

1. **GitHub Sponsors (card or consolidated GitHub org bill):** Pick a monthly or one-time tier at [github.com/sponsors/Sreejesh06](https://github.com/sponsors/Sreejesh06). GitHub handles receipts and org billing directly with no vendor onboarding forms.
2. **Direct invoice (USD, EUR, or GBP bank transfer):** For quarterly or semi-annual sponsorships (`$750+`), reach out through the contact links on [`@Sreejesh06`](https://github.com/Sreejesh06) and I will send a commercial PDF invoice payable via US ACH / Fedwire (USD), SEPA (EUR), or UK Faster Payments (GBP) through Skydo.

### What to send after sponsoring

Open an issue or email a short note with:

- Light-mode and dark-mode SVG logos (or high-DPI PNG) and your preferred display name.
- One or two plain-English sentences written for engineers (`<= 180` characters) plus your target URL and UTM parameters.
- On Ecosystem and Headline tiers, include the free-tier API key signup URL for `.env.example` and any docs link to reference alongside `--scraper` or `--search`.

Updates merge to `main` within 24 hours.

---

## Four permanent rules

1. **Core `warmknock` stays MIT and free:** The CLI, local Typst PDF compiler, `SKILL.md`, and `warmknock-mcp` remain MIT-licensed with no feature paywalls. Sponsorships pay for maintenance, templates, and test suites.
2. **Zero-key defaults keep working:** Every partner integration in `warmknock/providers.py` is opt-in. Running `warmknock` with zero partner keys always works using public HTTP, GitHub REST, HN Algolia, and RSS.
3. **Zero telemetry and direct API calls:** `warmknock` sends zero analytics, never uploads resumes or target lists, and never proxies user API keys. Partner adapters call the partner's documented HTTPS endpoint directly from the user's machine.
4. **No spam-tool sponsors:** We accept sponsorships from developer tools, APIs, cloud platforms, and engineering products, and turn down bulk cold-email blasters, cookie-stealing scrapers, and services that break platform Terms of Service.
