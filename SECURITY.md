# Security policy

`proofreach` interacts with local Gmail OAuth tokens and CRM credentials, so security reports are taken seriously.

## Reporting a vulnerability

Please report privately rather than opening a public issue:

- Use GitHub's **Report a vulnerability** button on the [Security tab](https://github.com/Sreejesh06/proofreach/security/advisories/new), or
- Email `sreejesh25122006@gmail.com` with `proofreach security` in the subject line.

Include steps to reproduce and potential impact.

## Scope

- Any code path that could cause `proofreach` to **send** an email instead of saving a draft.
- Any leak of `token.json`, `credentials.json`, `.env`, API keys, or `profile.json` in logs, artifacts, or committed files.
- Prompt injection via scraped pages that alters recipient routing or bypasses draft guardrails.
- Workflow issues in `examples/github-actions-runner.yml` that could expose secrets or state databases.
