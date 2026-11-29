# Changelog

All notable changes to `proofreach` are documented in this file.

## [0.2.0] - 2026-11-29

### Added
- **Universal `Profile` v2 (`src/profile.py`):** Dynamic `shipped_systems`, `proof_metrics`, `voice` (`"natural"` default or `"lowercase"`), `touch1_max_words` (`95`), and `email`, with bidirectional backward compatibility for v1 `profile.json` files.
- **60-Second Verified Onboarding (`src/onboarding.py`, `main.py init`):** `python main.py init --resume <pdf> --github <handle>` extracting visible text + hidden `/Annots` `/URI` hyperlinks via `pypdf` alongside live GitHub repositories, README excerpts, and merged external PR counts, guarded by URL & metric provenance allowlisting.
- **Sandboxed Local Typst PDF Engine (`src/pdf_renderer.py`, `src/themes/*.typ`):** ~80ms local PDF compilation across 4 anti-fingerprint themes (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) selected deterministically via `sha256(user:domain)` or `--theme`, isolated inside an empty `root=` sandbox with pure JSON `sys.inputs.payload` (`rendercv #598` hardened).
- **Zero-CASA Gmail Web Compose & Send-Window Advisor (`src/compose.py`):** 1-click `mail.google.com/mail/?view=cm&fs=1` URL generator with strict `%20` percent-encoding, recipient IANA timezone send-window calculator, and `.edu` / `.ac.in` university mail safety advisories.
- **MIME PDF Attachments & Velocity Guardrail (`src/outreach/gmail_client.py`):** Real `multipart/mixed` PDF attachment support (`--attach-pdf`), `MAX_DRAFTS_PER_DAY = 10` daily craftsmanship cap, and `0600` private permissions on OAuth token and profile files.
- **SSRF & Prompt-Injection Hardening (`src/net_safety.py`, `src/intelligence/scraper.py`):** Scheme, loopback, link-local (`169.254.169.254`), RFC1918/CGNAT/ULA, and per-hop `3xx` redirect SSRF blocking, plus stripping of HTML comments, `<template>`, `[hidden]`, `[aria-hidden="true"]`, and hidden CSS styles (`display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`).

### Fixed
- Removed all single-user hardcoded names, emails, and repository links from `src/gdocs_client.py`, `src/research.py`, and `src/sheets_tracker.py`.
- Fixed transient `ScrapeError` handling in `src/pipeline.py` (`seedreach #80`) so timeouts and `5xx`/`429` responses return retryable `"error"` instead of permanently skipping leads.
- Separated Gemini thinking budget (`thinking_budget=1024`) from `max_output_tokens=8192` and raised Anthropic `max_tokens=4096` in `src/intelligence/extractor.py`.

## [0.1.0] - 2026-11-28

### Added
- Initial baseline release with startup sourcing (`YC`, `Launch HN`, `HN`, `Product Hunt`, job alerts), live technical signal harvesting, styled Google Docs proposals, draft-only Gmail guardrails, Google Sheets tracker, and Streak CRM sync.
