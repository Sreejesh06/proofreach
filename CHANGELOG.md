# Changelog

All notable changes to `proofreach` are documented in this file.

## [0.2.0] - 2026-11-26

### Added
- **Verified profile onboarding (`src/onboarding.py`, `src/profile.py`, `proofreach init`):** Extracts visible resume text and hidden PDF `/Annots` `/URI` links via `pypdf` alongside public GitHub repositories, READMEs, and merged external PR counts into an allowlisted `0600` `profile.json`.
- **Sandboxed local Typst PDF renderer (`src/pdf_renderer.py`, `src/themes/*.typ`):** Compiles 1-page engineering notes in ~80ms across four layouts (`stripe_rfc`, `linear_minimal`, `academic_systems`, `arch_matrix`) inside an isolated temporary root with JSON-only `sys.inputs.payload`.
- **Gmail Web Compose URLs and send-window hints (`src/compose.py`, `src/outreach/gmail_client.py`):** Added RFC 3986 `%20`-encoded `mail.google.com/mail/?view=cm` compose links, recipient timezone send windows, `.edu`/`.ac.in` campus account advisories, `multipart/mixed` PDF attachments (`--attach-pdf`), and `MAX_DRAFTS_PER_DAY = 10`.
- **SSRF and hidden-DOM prompt-injection guards (`src/net_safety.py`, `src/intelligence/scraper.py`):** Added scheme, loopback, private-network, link-local (`169.254.169.254`), and per-redirect IP validation plus stripping of hidden HTML/CSS elements before extraction.

## [0.1.0] - 2026-11-22

### Added
- Initial release with public startup discovery (`YC`, `Launch HN`, `Ask HN`, `Product Hunt`, and forwarded job alerts), public technical signal collection, SQLite pipeline state and deduplication, draft-only Gmail staging, mailbox reply tracking, threaded follow-up drafts, Google Sheets sync, and Streak CRM sync.
