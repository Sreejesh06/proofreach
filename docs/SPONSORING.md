# Sponsoring `proofreach`

`proofreach` is an MIT-licensed, proof-of-work engineering outreach CLI, MCP server (`proofreach-mcp`), and Coding Agent Skill (`npx skills add Sreejesh06/proofreach`) built for software engineers, open-source contributors, student builders, and technical founders.

Instead of blasting 1,000 Easy-Apply portals or generic AI templates, `proofreach` inspects a target startup's **live public engineering surface** (open GitHub issues, `/docs`, `/changelog`, Launch HN threads, and release feeds), compiles a **local 80ms Typst architecture teardown PDF**, and stages a **human-reviewed, draft-only outreach workflow**.

Sponsoring `proofreach` puts your developer tool or API directly inside the daily terminal, MCP config, and `README.md` workflow of high-agency builders — **100% adblock-proof**, with genuine technical utility.

---

## Why DevTool & API Teams Sponsor `proofreach`

1. **100% High-Intent Builder Audience:** Every `proofreach` user writes code, runs CLI/MCP toolchains (`uv`, `pip`, Claude Code, Cursor, Codex, Windsurf), and actively configures API keys in `.env` files to automate research, scraping, search, inference, and CRM workflows.
2. **Native `--scraper` & `--search` Ecosystem Slots (Not Just Static Banners):** Unlike generic UI repositories where sponsor logos sit disconnected from the product, every stage of `proofreach`'s intelligence pipeline maps natively to a developer infrastructure category. Partners can claim first-class optional CLI & MCP flags (`--scraper <partner>`, `--search <partner>`) that drive immediate, qualified developer API signups.
3. **High-Trust, Anti-Spam Brand Safety:** `proofreach` enforces strict human-in-the-loop craftsmanship (`drafts.create` only — never auto-sends, `<=10/day` velocity cap, zero browser cookie scraping, and mandatory human observation gates). Your brand is associated with rigorous engineering craft, never bulk spam.

---

## Ecosystem Integration Map

Each pipeline stage in `proofreach` offers clean, optional plug-in interfaces (`src/providers.py`) designed for Developer Infrastructure partners:

| `proofreach` Pipeline Stage | CLI / MCP Integration Surface | Ideal DevTool Categories & Ecosystem Fit |
| :--- | :--- | :--- |
| **Deep Technical Subpage Extraction**<br>(`src/intelligence/scraper.py` + `src/providers.py`) | `proofreach run --scraper firecrawl`<br>`proofreach run --scraper jina`<br>`SCRAPER_PROVIDER=` in `.env.example` | **AI Web Scraping & Markdown Extraction**<br>*(e.g., Firecrawl, Jina AI)* — Renders JS-heavy `/docs`, `/changelog`, and SPA developer portals into clean LLM-ready Markdown when standard HTTP falls short. |
| **Real-Time Startup & Signal Discovery**<br>(`src/research.py` + `src/providers.py`) | `proofreach run --search tavily`<br>`proofreach run --search serpapi`<br>`SEARCH_PROVIDER=` in `.env.example` | **AI Search & Structured SERP APIs**<br>*(e.g., Tavily, SerpApi)* — Surfaces fresh engineering blog posts, seed funding announcements, founder interviews, and technical benchmarks with clean citations. |
| **Agent Auth, Unified APIs & CRM Sync**<br>(`src/mcp_server.py` + CRM connectors) | `proofreach sync-*` & MCP workflow bridges | **Agent Tool Routers & Unified B2B APIs**<br>*(e.g., Composio, Apideck)* — Connects `proofreach` outreach pipelines cleanly into Notion, Linear, HubSpot, Attio, Slack, and 200+ SaaS tools without DIY OAuth boilerplate. |
| **Fast Structured Synthesis & Evals**<br>(`src/config.py` + `evals/`) | `--llm-provider` & low-latency model presets | **Ultra-Fast Inference & AI Gateways**<br>*(e.g., Groq)* — Sub-second structured Pydantic signal extraction and anti-slop evaluation passes on open-weight and frontier models. |
| **Code Quality, PR Security & Agent Credits**<br>(Repository CI, PR reviews & contributor DX) | Official CI/PR integration + `README.md` Ecosystem Table | **AI Code Review & Autonomous Coding Tools**<br>*(e.g., CodeRabbit, Cubic.dev, Kilo Code)* — Automated PR reviews, security checks, and coding credits visible on every pull request and contributor fork. |

---

## Sponsorship Tiers

All tiers can be started or cancelled anytime with zero long-term lock-in.

| Tier | Monthly Rate | Placement & Ecosystem Deliverables |
| :--- | :---: | :--- |
| **Community Backer** | **`$50 / mo`** | • Company or individual name, clickable link (with UTM attribution), and 1-line blurb in the `README.md` **Community Backers** list.<br>• Thank-you mention in monthly GitHub Release notes (`CHANGELOG.md`). |
| **Ecosystem Partner**<br>*(Most Popular — Max 4 Slots)* | **`$250 / mo`** | • Featured **Partner Row** (brand name/logo, 2-sentence technical value prop, CLI flag badge, and UTM link) in the main `README.md` **Sponsors & Ecosystem Partners** table.<br>• **First-class optional CLI & MCP Adapter** (`--scraper <partner>` or `--search <partner>` in `src/providers.py`, or workflow integration guide) + commented free-tier API signup link in `.env.example`.<br>• Dedicated quickstart snippet in `docs/` + feature callout in release notes. |
| **Headline Sponsor**<br>*(1 Exclusive Slot)* | **`$500 / mo`** | • **Top-of-README Featured Placement** (dark-mode & light-mode `<picture>` SVG callout directly beneath the hero section + #1 row in the Sponsors table).<br>• **First-class CLI & MCP Ecosystem Adapter** (`src/providers.py` + `.env.example`) + tasteful `"Supported by <Partner>"` line in `proofreach --help` footer.<br>• Co-authored technical integration showcase in `docs/` and milestone release announcements. |

### Infrastructure, Cloud & OSS Credits Partnerships
We also partner with official **Open-Source Programs** providing cloud hosting, AI inference credits, or automated PR review tooling for `proofreach`'s CI and public benchmarks. Approved in-kind infrastructure partners are recognized in our **Sponsors & Ecosystem Partners** table alongside corporate backers.

---

## How to Sponsor (2-Minute Setup)

We support two friction-free billing rails depending on what is easiest for your DevRel or Finance team:

1. **GitHub Sponsors (Instant Card or Consolidated GitHub Org Invoice — Recommended):**
   - Select a monthly or one-time tier directly at **[github.com/sponsors/Sreejesh06](https://github.com/sponsors/Sreejesh06)**.
   - Billed automatically through GitHub with zero vendor-onboarding paperwork.
2. **Direct B2B Invoice (USD / EUR / GBP Bank Transfer):**
   - Need a formal vendor invoice for quarterly or semi-annual sponsorship (`$750+`)? Email or open a sponsorship inquiry via GitHub profile links (`@Sreejesh06`) and we will issue a standard commercial PDF invoice payable via local **US ACH / Fedwire (USD)**, **SEPA (EUR)**, or **UK Faster Payments (GBP)** through **Skydo**.

### Onboarding Checklist After Sponsoring
Once you sponsor via GitHub Sponsors (or confirm an invoice), send a quick note or open a PR/issue with:
- **Brand Assets:** Light-mode and dark-mode SVG logo (or crisp PNG) + preferred brand display name.
- **Technical Blurb:** 1–2 concise sentences written for software engineers (`<= 180 characters`) + target URL with your preferred `utm_source=proofreach` parameters.
- **Adapter Spec (Ecosystem & Headline Tiers):** Free-tier signup URL for `.env.example` and any developer docs link you want surfaced when users pass `--scraper` or `--search`.

Placements go live on `main` within **24 hours**.

---

## Our Open-Source & Ethical Pledge

To protect both our community of builders and our sponsors' brand trust, `proofreach` enforces four permanent rules:

1. **100% MIT Free Forever (BYOK & Agent Skill):** Core `proofreach` (CLI, local Typst PDF engine, `SKILL.md`, and `proofreach-mcp`) will remain **100% free and MIT open-source forever**. Sponsorships fund ongoing maintenance, new Typst templates, eval suites, and security testing — never artificial paywalls on local users.
2. **Graceful Zero-Key Defaults:** Every partner integration in `src/providers.py` is strictly opt-in. Users without partner API keys always get `proofreach`'s built-in zero-key public HTTP, GitHub REST, HN Algolia, and RSS harvesters out of the box.
3. **Zero Telemetry & Local-First Privacy:** `proofreach` never phones home, never tracks user resumes or outreach targets, and never routes user API keys through intermediate proxy servers. Partner adapters connect directly from the user's machine to the partner's official HTTPS endpoint.
4. **No Spam or ToS-Violating Sponsors:** We only partner with legitimate developer tools, APIs, cloud platforms, and engineering products. We decline sponsorships from bulk cold-email blast tools, credential-stuffing scrapers, or services that violate platform Terms of Service.
