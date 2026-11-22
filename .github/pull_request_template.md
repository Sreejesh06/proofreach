## Summary

<!-- Describe what changed in the software and why (e.g. "Closes #12"). -->

## Verification

<!-- List unit tests added/updated and commands verified locally. -->

- [ ] `pytest -q` passes offline
- [ ] `python scripts/check_repo_hygiene.py` exits `0`
- [ ] `proofreach lint README.md` passes when documentation is touched
- [ ] Verified end-to-end with `proofreach research <url>` or `proofreach run --limit 1 --dry-run`
- [ ] Preserves the draft-only invariant (`messages.send` and `drafts.send` remain absent)
- [ ] Zero personal credentials, tokens, or unredacted recipient addresses in code or fixtures
