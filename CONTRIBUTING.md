# Contributing to proofreach

Short, focused pull requests with offline unit tests are welcome.

## Ground rules

1. **Drafts only.** Nothing may send email automatically. `GmailDraftClient` only creates or updates drafts, and `test_gmail_client_never_sends` fails if a `send` call appears.
2. **A human stays in the loop.** No auto-send, no scheduled sending, and no bulk auto-dispatch.
3. **Plain text, zero-slop emails.** Cold emails remain plain text with strict anti-slop validation.
4. **No personal data or credentials in the repo.** Personal details belong in `profile.json` and secrets in `.env`; both are git-ignored. Always use `profile.example.json` in tests.
5. **Preserve deduplication.** Changes to `src/pipeline.py` or `src/db.py` must preserve per-domain and per-email deduplication so no founder is drafted twice.

## Setup

```bash
git clone https://github.com/Sreejesh06/proofreach.git
cd proofreach
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

Tests mock external network and LLM calls, so no API keys are required to run `pytest`.

## Reporting security issues

Please do not open a public issue for anything that could expose OAuth tokens, API keys, or send email. See [SECURITY.md](SECURITY.md).
