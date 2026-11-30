# Security Policy

`warmknock` handles local OAuth credentials, scraped third-party web pages, and a localhost HTTP interface, so security boundaries are treated as first-class invariants.

## Supported versions

Security fixes are shipped on the latest release on `main`.

## Reporting a vulnerability

Report suspected vulnerabilities privately rather than opening a public GitHub issue:

- Open a private report through [GitHub Security Advisories](https://github.com/Sreejesh06/warmknock/security/advisories/new).

Include reproduction steps, affected files or commands, and the concrete impact.

## In-scope security boundaries

- **Draft-only guarantee:** Any path in `warmknock/outreach/gmail_client.py`, `warmknock/studio.py`, or `warmknock/mcp_server.py` that sends an email instead of saving a draft or returning a compose URL.
- **Localhost Studio protections:** Host-header validation, Origin checks, CSP rules, or CSRF token verification on `127.0.0.1` endpoints in `warmknock/studio.py`.
- **Network and SSRF controls:** Loopback, link-local, or private-network bypasses in `warmknock/net_safety.py`, including DNS rebinding or redirect chains.
- **Credential and token hygiene:** Accidental logging, world-readable file permissions on `~/.warmknock/` (`$WARMKNOCK_HOME`), or git exposure of `.env`, `profile.json`, `token.json`, `credentials.json`, API keys, or `outreach.db`.
- **Untrusted web input:** Prompt injection or Typst template escaping bypasses via scraped HTML, GitHub issues, or job board payloads.
