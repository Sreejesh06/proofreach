# How warmknock works

A contributor guide to what happens during single-company research and batch runs, where each module lives, and how to add a new lead source or provider adapter.

## Single-company research, tiny-fix, and studio flow

```
warmknock init --resume cv.pdf --github you
        │
        ▼
  pypdf (/Annots URIs) + GitHub REST ──▶ ~/.warmknock/profile.json (0600, allowlisted URLs & metrics)

warmknock tiny-fix https://acme.dev
        │
        ▼
  safe_get (/docs) + GitHub Issues (0 open PRs) + PyPI/npm pins ──▶ ~/.warmknock/fixes/<slug>/PATCH_BRIEF.md

warmknock research https://acme.dev --mode internship --note "..."
        │
        ▼
  scraper + LiveIntelCollector ──▶ CompanyResearch + prose lint ──▶ typst.compile (~80ms PDF)
                                                                            │
                                                                            ▼
                                                  SQLite + Studio (127.0.0.1:7842) / Gmail Compose
```

1. **Profile verification (`warmknock/onboarding.py`, `warmknock/profile.py`):** `warmknock init` extracts visible text and hidden PDF link annotations (`/Annots` -> `/A` -> `/URI`, where LaTeX `\href` targets live) via `pypdf`. It then queries GitHub REST for public non-fork repositories, README excerpts, and merged external PR counts (`/search/issues`), filters every extracted URL and numeric metric through `verify_profile_provenance`, and writes `profile.json` (`0600` permissions on POSIX) inside the active data folder (`$WARMKNOCK_HOME`, `./` if `./profile.json` exists, or `~/.warmknock/`).
2. **Unclaimed-issue and docs scan (`warmknock/tiny_fix.py`):** `warmknock tiny-fix` fetches the company homepage and `/docs` through `safe_get`, discovers linked GitHub orgs or repos, and checks open issues whose cross-referenced open PR count on `/search/issues` is `0`, broken `/docs` links returning HTTP `404` (ignoring anti-bot `403` responses), and outdated `pip install pkg==x.y.z` or npm version pins in READMEs compared against live PyPI/npm metadata.
3. **Filtered live-signal collection (`warmknock/intelligence/scraper.py`, `warmknock/research.py`, `warmknock/providers.py`, `warmknock/net_safety.py`):** Every outbound HTTP request passes `assert_safe_http_url` on the initial URL and every `301`/`302` redirect hop, blocking loopback (`127.0.0.0/8`, `::1`), RFC1918 private ranges, CGNAT, and cloud metadata IPs (`169.254.169.254`). HTML parsing removes hidden prompt-injection elements (`display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, `aria-hidden="true"`, `hidden`, `<template>`, and HTML comments) before text reaches an LLM. Optional `--scraper` (`firecrawl`, `jina`) and `--search` (`tavily`, `serpapi`) adapters in `warmknock/providers.py` follow the same pre-call SSRF check, redact `api_key=` and `Bearer` tokens from logs, and fall back to zero-key HTTP, HN Algolia, and RSS when unconfigured.
4. **Playbook gates and prose lint validation (`warmknock/playbooks.py`, `warmknock/prose_lint.py`, `warmknock/research.py`):** `--mode` selects between `internship`, `freelance-audit`, `oss-first-pr`, and `hackathon-sponsor`. `oss-first-pr` calls `validate_oss_pr_url` up front and refuses to run without an `https://github.com/<owner>/<repo>/pull/<n>` URL, appending an AI-tool disclosure line to the output. When a stealth startup has almost no public docs or repo surface, `research` skips fake bottleneck claims and produces a short 65-word builder intro.
5. **Sandboxed Typst PDF rendering (`warmknock/pdf_renderer.py`, `warmknock/themes/*.typ`):** `render_teardown_pdf` copies the chosen `.typ` template (`stripe_rfc`, `linear_minimal`, `academic_systems`, or `arch_matrix`, chosen deterministically by `sha256(user:domain)` when `theme="auto"`) into an empty `tempfile.TemporaryDirectory` passed as `root=` to `typst.compile`. Dynamic fields enter strictly as `sys_inputs={"payload": json.dumps(...)}` and are decoded inside Typst via `json(bytes(sys.inputs.at("payload")))` with `safe-link` protocol checks (`http://` and `https://` only). Compilation takes ~75-85ms offline with zero host-filesystem read paths.
6. **Localhost studio, Gmail compose, and MCP (`web/`, `warmknock/studio.py`, `warmknock/compose.py`, `warmknock/mcp_server.py`):** `web/` holds the modular React 19, TypeScript, Vite, GSAP, and Lenis Studio and showcase frontend, pre-compiled into `warmknock/static/site/` (packaged inside the Python wheel so `warmknock studio` runs without Node installed) and `docs/site/`. `warmknock studio` binds only to `127.0.0.1` (refusing `0.0.0.0`), checks `Host` against DNS rebinding, requires same-origin `Origin` plus a per-session `X-CSRF-Token` on all `POST` endpoints, enforces `Path.resolve().relative_to(SITE_DIR.resolve())` on static assets, sets a strict nonce `Content-Security-Policy`, and escapes `</script>` sequences inside `window.__WARMKNOCK_BOOT__`. `warmknock/compose.py` builds RFC 3986 `%20`-encoded `mail.google.com/mail/?view=cm` URLs alongside recipient-timezone send windows and `.edu`/`.ac.in` Workspace warnings. `warmknock/mcp_server.py` exposes the same pipeline over stdio via `FastMCP` without leaking bytes to `stdout`.

---

## Batch discovery run (`warmknock run`)

```
warmknock run --limit 5
        │
        ▼
 queued targets (add-target) ──┐
                               ├─▶ lead ─▶ scrape site ─▶ LLM extracts profile ─▶ find founder email ─▶ write draft ─▶ Gmail draft
 sources take turns ───────────┘          (scraper)         (extractor)            (email_finder)       (generator)   (gmail_client)
 yc · launchhn · hn · producthunt                                                                                           │
                                                                                                                            ▼
                                                                                                             SQLite: drafted / skipped
```

1. **Lead ordering (`warmknock/pipeline.py`):** `Pipeline.run` drains companies queued with `add-target` first, then pulls leads round-robin across active sources (`interleave`). When `PREFER_REGIONS` is set, `ranked_interleave` picks the highest-ranked waiting lead across sources (for example, India first, then Remote). Companies already recorded in SQLite or seen earlier in the same run are skipped before any HTTP call.
2. **Per-company processing (`Pipeline.process`):**
   1. Enforces `max_drafts_per_day` (default `10`), normalises the URL to a domain, and checks SQLite so a previously `drafted` or `skipped` domain is never contacted twice.
   2. With an Apollo key configured, checks headcount first (`warmknock/enrichment/company_facts.py`) and skips companies above `MAX_EMPLOYEES` before scraping or calling an LLM.
   3. Fetches the homepage plus up to two About or Team subpages (`warmknock/intelligence/scraper.py`). Transient timeouts raise `ScrapeError(permanent=False)` and return `error` so queued targets stay retryable instead of being permanently marked `skipped`.
   4. Extracts a validated `CompanyProfile` via Pydantic (`warmknock/intelligence/extractor.py`), retrying once on malformed JSON. News articles, job-board URLs, non-software businesses (`clearly_not_software`, unless `SKIP_NON_SOFTWARE=0`), and growth/large companies (unless `--include-large`) are skipped. Founder names absent from the scraped text are dropped; for YC companies with uncredited homepages, `yc_founders` supplies the listed founders (CEO first).
   5. Checks linked Greenhouse, Lever, or Ashby boards (`warmknock/enrichment/job_boards.py`) for engineering, AI, or data internships posted within `MAX_ROLE_AGE_DAYS` (60 days).
   6. Resolves the best contact address (`warmknock/enrichment/email_finder.py`) with MX verification: Apollo-verified email, founder `mailto:` on site, site-pattern match, named team address, or generic inbox (`hello@`, `info@`, controlled by `GENERIC_INBOX`). Role inboxes (`support@`, `billing@`, `noreply@`, `refunds@`) are always rejected, and unverified `{first}@domain` guesses stop at `"needs contact"` unless `ALLOW_GUESSED_EMAILS=1`.
   7. Generates the email draft (and optional research PDF/Google Doc when deep company research is enabled), stages it via `GmailDraftClient.create_draft` (`drafts.create` only; `messages.send` and `drafts.send` do not exist in the codebase), and records the row in SQLite (`warmknock/db.py`).
3. **Stopping condition:** The batch stops at `--limit` drafts or `limit * 6` attempts so runaway skips cannot exhaust LLM quota.
4. **Forwarded job alerts (`JOB_ALERTS=1`, `warmknock/sourcing/job_alerts.py`):** Parses recent LinkedIn, Naukri, and Internshala job-alert emails via read-only Gmail access (stripping tracking query parameters like `uid`), deduplicating roles in the `alert_jobs` table.
5. **Mailbox tracker, reply briefs, and follow-ups (`warmknock/tracker.py`, `warmknock/briefs.py`, `warmknock/followups.py`):** `track` reconciles Drafts, Sent, replies, and bounces without overwriting manual stages (`interview`, `offer`, `closed`) set via `mark`. New founder replies trigger `deliver_replies` in `warmknock/briefs.py` to generate a five-question `CompanyBrief` (never reading private email body text). Companies sitting in `sent` for `FOLLOW_UP_AFTER_DAYS` receive at most one threaded follow-up draft (`In-Reply-To` / `References`).
6. **CRM sync (`warmknock/sheets_tracker.py`, `warmknock/streak_sync.py`):** `sync-sheet` updates a two-tab Google Sheet (`Dashboard` KPI formulas + `Applications` table), and `sync-streak` emits idempotent Streak CRM payloads (`sync_crm` in MCP).

### What SQLite records

| Outcome | When | Saved in SQLite? |
| :--- | :--- | :--- |
| `drafted` | Draft staged in Gmail or local research pipeline | Yes, never contacted again |
| `skipped` | Permanent `404`/unreachable domain, >`MAX_EMPLOYEES`, or no valid email | Yes, skipped on future runs unless `--force` |
| `duplicate` | Domain already in `companies` | No change |
| `error` | Transient network timeout, daily cap hit, or LLM/API outage | Logged in `events`, company stays retryable on the next run |

`--dry-run` prints drafts and leaves SQLite untouched. Schema changes live in `MIGRATIONS` in `warmknock/db.py`, tracked via `PRAGMA user_version` so existing `outreach.db` files upgrade in place on startup.

---

## Where things live

| Path | Responsibility |
| :--- | :--- |
| `warmknock/cli.py` | Typer CLI (`init`, `doctor`, `tiny-fix`, `research`, `lint`, `prep`, `studio`, `export-site`, `run`, `target`, `add-target`, `status`, `track`, `brief`, `mark`, `export`, `followups`, `linkedin`, `sync-sheet`, `sync-streak`); `main.py` is a repo-checkout wrapper |
| `warmknock/config.py` | `resolve_home()` (`$WARMKNOCK_HOME`, cwd with `profile.json`, or `~/.warmknock`) and Pydantic `BaseSettings` loaded from `<data folder>/.env` |
| `warmknock/onboarding.py` | `warmknock init`: `pypdf` `/Annots` link extraction, GitHub repo/PR verification, provenance allowlist |
| `warmknock/profile.py` | v1 and v2 `profile.json` loader, voice settings, shipped systems, proof metrics |
| `warmknock/tiny_fix.py` | Scans target GitHub repos for `0`-PR open issues, `/docs` `404`s, and outdated PyPI/npm pins |
| `warmknock/prose_lint.py` | Linear-time 19-rule prose and formatting linter (`lint` CLI and `lint_draft` MCP tool) |
| `warmknock/research.py` | `LiveIntelCollector`, `CompanyResearch` synthesis, URL-case-preserving lowercase formatter, prose validation |
| `warmknock/playbooks.py` | Playbook modes (`internship`, `freelance-audit`, `oss-first-pr`, `hackathon-sponsor`), `--pr-url` gate, `prep` battlecards |
| `warmknock/pdf_renderer.py`, `warmknock/themes/*.typ` | Sandboxed ~80ms Typst PDF/SVG compiler and four `.typ` templates |
| `warmknock/gdocs_client.py` | Local research Markdown writer, Typst publisher hook, and optional Google Docs styler |
| `warmknock/studio.py`, `warmknock/compose.py` | `127.0.0.1` review server (CSRF/Host/CSP hardened), `view=cm` Gmail URLs, timezone send hints |
| `web/`, `warmknock/static/site/`, `docs/site/` | React + TypeScript + Vite + GSAP + Lenis Studio source, packaged static bundle, and static showcase export |
| `warmknock/mcp_server.py` | `FastMCP` stdio server (`warmknock-mcp`) |
| `npm/` | Zero-dependency Node 18+ `npx` launcher delegating `warmknock` and `warmknock-mcp` to `uvx` (or `pipx`) at the matching PyPI version |
| `warmknock/providers.py`, `warmknock/net_safety.py` | Optional `--scraper` / `--search` adapters and SSRF + redirect IP guards |
| `warmknock/pipeline.py`, `warmknock/db.py`, `warmknock/trace.py` | Batch orchestration, SQLite state + migrations, per-company trace metrics |
| `warmknock/sourcing/` | Lead providers (`yc_directory.py`, `launch_hn.py`, `hacker_news.py`, `product_hunt.py`, `job_alerts.py`) |
| `warmknock/intelligence/` | `scraper.py` (hidden-DOM stripping HTML parser) and `extractor.py` (`CompanyProfile` extraction) |
| `warmknock/enrichment/` | `email_finder.py` (MX + role-inbox filter), `job_boards.py` (Greenhouse/Lever/Ashby), `company_facts.py` |
| `warmknock/outreach/` | `generator.py` and `gmail_client.py` (`drafts.create` + `.pdf`-only MIME attachments; never sends) |
| `warmknock/sheets_tracker.py`, `warmknock/streak_sync.py` | Two-tab Google Sheets sync and Streak CRM sync |
| `tests/` | Offline `pytest` suite covering unit, security, SSRF, Typst injection, Studio CSRF/XSS, and MCP workflows |

---

## Adding a lead source

Every lead source in `warmknock/sourcing/` yields `Lead` objects pointing to a company's own domain, and the rest of the pipeline handles scraping, enrichment, and drafting. `warmknock/sourcing/launch_hn.py` and `warmknock/sourcing/yc_directory.py` are clean reference implementations.

1. Create `warmknock/sourcing/<name>.py` subclassing `BaseSourcingProvider`:

```python
class ExampleProvider(BaseSourcingProvider):
    name = "example"

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.http_timeout)

    def iter_leads(self) -> Iterator[Lead]:
        try:
            resp = self.client.get(API)
            resp.raise_for_status()
            items = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Example source unavailable: %s", exc)
            return  # log and return so other sources keep running
        for item in items:
            if item.get("website"):
                yield Lead(
                    url=item["website"],
                    source=self.name,
                    name_hint=item.get("name"),
                    context=item.get("tagline"),
                )
```

Keep four invariants in mind:
- Yield lazily, highest-signal leads first.
- Never raise on network or JSON errors; log a warning and return so remaining sources continue.
- Yield company websites only, filtering out job boards, GitHub, social networks, and news hosts (`_is_company_host` in `warmknock/sourcing/hacker_news.py`).
- Stick to public APIs and feeds; never scrape sites whose terms forbid automated access (LinkedIn, Wellfound, X).

2. Register the provider in `build_providers` (`warmknock/pipeline.py`) and add its name to `--source` in `warmknock/cli.py`.
3. Add any new configuration fields to `warmknock/config.py` and `.env.example`.
4. Test offline with `httpx.MockTransport` in `tests/`, then smoke-test locally with `warmknock run --limit 2 --dry-run --source <name>`.
