# Deploying the static showcase

`warmknock` ships a static product showcase in [`docs/site/`](../docs/site) exported from [`web/`](../web) via `warmknock export-site`. Root [`wrangler.jsonc`](../wrangler.jsonc) serves that directory on the Cloudflare Workers Free plan using Workers Static Assets for `$0.00/month`.

Local research, SQLite pipeline state, ~80ms Typst PDF compilation, and Gmail draft staging always stay on your own machine (`warmknock studio` binds strictly to `127.0.0.1:7842`). Only the public open-source landing page and static Typst brief previews are uploaded to the edge.

---

## Why this setup costs `$0.00/month`

1. **Direct static edge serving (`0` Worker invocations):** `wrangler.jsonc` declares `assets.directory = "./docs/site"` with no `main` Worker script entrypoint and `run_worker_first` unset (`false`). Cloudflare answers every request (`GET /`, `/assets/*`, `/fonts/*`, `/logos/*`, `/mascot/*`, `/backdrops/*`, and client-side SPA routes) directly from its static asset edge without invoking a Worker isolate or consuming the 100,000/day dynamic Worker request quota.
2. **Unlimited static asset requests and `$0` egress:** Static asset requests, bandwidth, and asset storage on Workers Free carry `$0` monthly cost. `docs/site/` contains ~43 files (~750 KB total), well inside the 20,000-file and 25 MiB-per-file Workers Free limits.
3. **Zero paid bindings:** `wrangler.jsonc` configures zero R2 buckets, Containers, Durable Objects, Queues, KV namespaces, D1 databases, Hyperdrive configs, or Vectorize indexes.

---

## Security and caching headers (`_headers`)

[`web/public/_headers`](../web/public/_headers) is copied into `warmknock/static/site/_headers` during `npm --prefix web run sync-site` and exported to `docs/site/_headers` by `warmknock export-site`:

- **Strict `Content-Security-Policy`:** `default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`. All fonts (`Instrument Serif`, `Atkinson Hyperlegible Next`, `Atkinson Hyperlegible Mono`) and brand/mascot assets are self-hosted with zero third-party requests.
- **Clickjacking and MIME hardening:** Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and an explicit `Permissions-Policy` disabling camera, microphone, geolocation, payment, and USB APIs.
- **Detached immutable caching:** Uses `! Cache-Control` before `Cache-Control: public, max-age=31536000, immutable` on `/assets/*` and `/fonts/*.woff2` so Cloudflare replaces `max-age=0, must-revalidate` instead of comma-joining duplicate `Cache-Control` headers.

---

## 1. Preview locally on `workerd`

Rebuild the Vite bundle, stamp `docs/site/`, and boot the local `workerd` runtime on `http://127.0.0.1:8788`:

```bash
npm --prefix web ci
npm --prefix web run build
npm --prefix web run sync-site
warmknock export-site
npm --prefix web run cf:dev
```

Verify packaging and asset limits offline without logging in:

```bash
npm --prefix web run cf:dry-run
```

---

## 2. One-command interactive deploy (`https://warmknock.pages.dev`)

Sign in once with Wrangler OAuth and publish `docs/site/` directly to `https://warmknock.pages.dev` (single subdomain under Cloudflare's global `*.pages.dev` certificate):

```bash
npm --prefix web exec -- wrangler login
npm --prefix web run cf:deploy
```

---

## 3. Automated GitHub Actions deployment

[`.github/workflows/deploy-cloudflare.yml`](../.github/workflows/deploy-cloudflare.yml) validates the static asset bundle on pull requests via `npm --prefix web run cf:dry-run` (requiring zero secrets, so fork pull requests stay green) and deploys automatically on `push` to `main` once two repository secrets are configured:

1. **Create a scoped API token:** In the Cloudflare dashboard, open `Manage Account -> Account API Tokens -> Create Token` and select the `Edit Cloudflare Workers` template scoped to your account.
2. **Copy your Account ID:** Read the Account ID from the Workers overview sidebar.
3. **Add GitHub Actions secrets:** In your GitHub repository, open `Settings -> Secrets and variables -> Actions -> New repository secret` and add:
   - `CLOUDFLARE_API_TOKEN`
   - `CLOUDFLARE_ACCOUNT_ID`

When either secret is unset, the deploy step logs a skip notice and exits `0` without failing CI.

---

## 4. Custom domain

To serve the showcase on your own domain instead of `*.workers.dev`, open **Workers & Pages -> warmknock -> Settings -> Domains & Routes -> Add -> Custom Domain** in the Cloudflare dashboard and enter a hostname on an active Cloudflare zone (for example, `warmknock.example.com`). Cloudflare provisions the DNS record and TLS certificate automatically at no extra charge.
