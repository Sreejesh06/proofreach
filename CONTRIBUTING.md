# Contributing to warmknock

Bug fixes, Typst template improvements, and connector patches with offline unit tests are welcome.

## Project invariants

1. **Draft-only mail handling.** `warmknock` stages Gmail drafts or opens pre-filled Gmail compose links. No module may call `messages.send` or `drafts.send`, and no command may transmit email automatically.
2. **Localhost Studio isolation.** The local review Studio binds strictly to `127.0.0.1` and requires per-session CSRF headers on mutating endpoints.
3. **SSRF and untrusted-content safety.** Outbound HTTP fetches validate resolved IPs through `warmknock/net_safety.py`, and scraped HTML strips hidden prompt-injection nodes before model extraction.
4. **Deduplication and sender caps.** Changes to `warmknock/db.py` or `warmknock/pipeline.py` must keep per-domain and per-recipient deduplication, `do_not_contact` enforcement, and daily draft caps intact.
5. **No personal data or credentials in git.** Keep real resumes, `profile.json`, `.env`, `credentials.json`, `token.json`, and `*.db` files out of version control. Use `profile.example.json` and synthetic domains (`*.example`, `kestrel.io`, `orbitdb.dev`) in tests.

## Local setup

```bash
git clone https://github.com/Sreejesh06/warmknock.git
cd warmknock
python -m venv .venv
source .venv/bin/activate
pip install -e .
pytest -q
warmknock lint README.md

# When modifying the Studio UI under web/ (requires Node 22+):
cd web && npm ci && npm run build
```

Tests mock network and LLM calls, so API keys and Google OAuth credentials are not needed to run the test suite.

## Pull requests

- Keep commits focused and write concise lowercase commit subjects describing what changed and why.
- Include unit tests under `tests/` named after the module being tested.
- Run `pytest -q` and `python scripts/check_repo_hygiene.py` before opening a pull request.

## Security issues

Do not open public issues for credential exposure, SSRF bypasses, or draft-only invariant bugs. Follow [SECURITY.md](SECURITY.md) instead.
