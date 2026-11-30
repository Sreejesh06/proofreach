# Contributing to warmknock

Bug fixes, Typst template improvements, and connector patches with offline unit tests are welcome.

## Project invariants

1. **Draft-only mail handling.** `warmknock` stages Gmail drafts or opens pre-filled Gmail compose links. No module may call `messages.send` or `drafts.send`, and no command may transmit email automatically.
2. **Localhost Studio isolation.** The local review Studio binds strictly to `127.0.0.1` and requires per-session CSRF headers on mutating endpoints.
3. **SSRF and untrusted-content safety.** Outbound HTTP fetches validate resolved IPs through `warmknock/net_safety.py`, and scraped HTML strips hidden prompt-injection nodes before model extraction.
4. **Deduplication and sender caps.** Changes to `warmknock/db.py` or `warmknock/pipeline.py` must keep per-domain and per-recipient deduplication, `do_not_contact` enforcement, and daily draft caps intact.
5. **No personal data or credentials in git.** Keep real resumes, `profile.json`, `.env`, `credentials.json`, `token.json`, and `*.db` files out of version control. Use `profile.example.json` and synthetic domains (`*.example`, `kestrel.io`, `orbitdb.dev`) in tests.

## Local setup

Clone the repository and install `warmknock` in editable mode with the `dev` dependency group (`pytest`, `pyyaml`, and `hatchling`).

With [uv](https://docs.astral.sh/uv/) (recommended):

```bash
git clone https://github.com/Sreejesh06/warmknock.git
cd warmknock
uv venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
uv pip install -e . --group dev
```

Or with standard `venv` and `pip >= 25.1`:

```bash
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install --group dev -e .
```

Run the test suites, prose linter, and repository hygiene checks:

```bash
python -m pytest -q
(cd npm && npm test)
python scripts/check_repo_hygiene.py --check-commits
warmknock lint README.md

# Optional: rebuild the Studio UI under web/ (requires Node 22+):
cd web && npm ci && npm run build
```

Tests mock network and LLM calls and clear `WARMKNOCK_HOME`, so API keys and Google OAuth credentials are not needed to run the test suite. At runtime, user data resolves to `$WARMKNOCK_HOME`, or the current directory if `./profile.json` exists there, or `~/.warmknock/` (`%USERPROFILE%\.warmknock` on Windows).

## Pull requests

- Keep commits focused and write concise lowercase commit subjects describing what changed and why (`scripts/check_repo_hygiene.py --check-commits` rejects uppercase letters in commit messages).
- Include unit tests under `tests/` named after the module being tested.
- Run `python -m pytest -q`, `python scripts/check_repo_hygiene.py --check-commits`, and `warmknock lint <file>` on modified Markdown files before opening a pull request.

## Security issues

Do not open public issues for credential exposure, SSRF bypasses, or draft-only invariant bugs. Follow [SECURITY.md](SECURITY.md) instead.
