# Releasing warmknock

Maintainer runbook for publishing `warmknock` to PyPI and npm without storing long-lived `PYPI_API_TOKEN` or `NPM_TOKEN` secrets in GitHub.

`warmknock` ships two coordinated artifacts at the exact same SemVer string (`X.Y.Z`):

1. **PyPI (`warmknock`):** Python wheel and sdist built by Hatchling from `pyproject.toml`, reading `__version__` from `warmknock/__init__.py`.
2. **npm (`warmknock`):** Zero-dependency Node.js launcher in `npm/` whose `npm/package.json` version matches `warmknock/__init__.py` and delegates `npx warmknock` / `npx -y --package warmknock warmknock-mcp` to `uvx --from warmknock==X.Y.Z` (or `pipx`).

[`.github/workflows/release.yml`](../.github/workflows/release.yml) verifies that the git tag (`vX.Y.Z`), `warmknock/__init__.py`, and `npm/package.json` all match before building or publishing.

---

## First-time release (`v0.5.0`)

PyPI supports OIDC Pending Trusted Publishers before the first upload, whereas npm requires a package to exist before a Trusted Publisher can be configured. Follow these steps in order for `v0.5.0`.

### 1. Register the PyPI Pending Trusted Publisher

Open [https://pypi.org/manage/account/publishing/](https://pypi.org/manage/account/publishing/) and fill out **Add a new pending publisher** with these exact values:

| Field | Value |
| :--- | :--- |
| **PyPI Project Name** | `warmknock` |
| **Owner** | `Sreejesh06` |
| **Repository name** | `warmknock` |
| **Workflow name** | `release.yml` |
| **Environment name** | `pypi` |

Click **Add**. Do not create or store any PyPI API token in GitHub Secrets.

### 2. Verify GitHub Actions Environments

In `https://github.com/Sreejesh06/warmknock/settings/environments`, confirm that `pypi` and `npm` either do not have branch-blocking protection rules or explicitly allow `v*` tags (GitHub creates both environments automatically on the first workflow run when unrestricted).

### 3. Run local pre-flight checks and merge `release/pypi-npm`

From the repository root on `release/pypi-npm`:

```bash
export UV_CACHE_DIR=$HOME/.cache/uv
python -m pytest -q
(cd npm && npm test)
python scripts/check_repo_hygiene.py --check-commits
python main.py lint README.md
python main.py lint CHANGELOG.md
```

Confirm `origin` points to `Sreejesh06/warmknock`, verify `git status` shows no untracked personal files (`profile.json`, `.env`, `*.db`, `profile.json.bak`), push the branch, open the pull request into `main`, wait for CI to pass, and merge:

```bash
git remote set-url origin https://github.com/Sreejesh06/warmknock.git
git status
git push -u origin release/pypi-npm
gh pr create --repo Sreejesh06/warmknock --base main --head release/pypi-npm \
  --title "package warmknock 0.5.0 for pypi and npm" \
  --body "Publishable Python wheel/sdist, user data in ~/.warmknock, and zero-dependency npm launcher for v0.5.0."
gh pr checks --repo Sreejesh06/warmknock --watch
gh pr merge --repo Sreejesh06/warmknock --squash
git fetch origin main
```

Using `git fetch origin main` (without `git switch main` or `--delete-branch`) avoids local checkout conflicts when `main` is checked out in another git worktree.

### 4. Tag `v0.5.0` on `origin/main` and push ONLY that single tag

> [!CAUTION]
> **Never run `git push --tags`.** Older local clones may contain stale unpushed tags (such as `v1.0.0`, `v1.1.0`, `v1.2.0`) that do not match `warmknock/__init__.py` and would trigger broken release builds or pollute GitHub Releases. Always push one explicit tag by name.

Optionally delete any stale local-only tags (or any premature `v0.5.0` tag pushed before `main` merged and before PyPI published), then tag `origin/main` directly and push `v0.5.0`:

```bash
# Inspect local vs remote tags; remove stale local-only v1.x tags if present
git tag -l
git ls-remote --tags origin
git tag -d v1.0.0 v1.1.0 v1.2.0 2>/dev/null || true

# Only if v0.5.0 was tagged prematurely before PR merge (and never published to PyPI):
# git push origin :refs/tags/v0.5.0 && git tag -d v0.5.0

# Fetch merged main, tag origin/main directly, and push ONLY v0.5.0
git fetch origin main
git tag v0.5.0 origin/main && git push origin v0.5.0
```

### 5. Watch the `release.yml` workflow publish to PyPI

```bash
gh run list --repo Sreejesh06/warmknock --workflow=release.yml --limit 3
gh run watch --repo Sreejesh06/warmknock
```

On this first `v0.5.0` run:

1. `build` checks `v0.5.0 == 0.5.0 == 0.5.0`, runs `pytest -q`, and builds the wheel and sdist via `uv build`.
2. `pypi` publishes `warmknock 0.5.0` to [pypi.org/project/warmknock/](https://pypi.org/project/warmknock/) through OIDC trusted publishing.
3. `npm` detects that `warmknock` is not on npm yet, logs a notice to publish `0.5.0` once by hand, and exits `0`.

Wait until `pypi` is green before publishing the npm launcher, because `npx warmknock@0.5.0` resolves `warmknock==0.5.0` from PyPI.

### 6. Publish `warmknock@0.5.0` to npm once by hand

Sign in to npm locally (with 2FA / web auth) and publish from `npm/`:

```bash
npm login
cd npm
npm test
npm publish --access public
cd ..
```

`prepack` copies `../LICENSE` into the tarball and `postpack` removes `npm/LICENSE` automatically after publishing.

### 7. Attach the npm Trusted Publisher

Now that `warmknock` exists on npm, open [https://www.npmjs.com/package/warmknock/access](https://www.npmjs.com/package/warmknock/access) (`Settings -> Trusted Publisher -> GitHub Actions`) and enter:

| Field | Value |
| :--- | :--- |
| **Organization or user** | `Sreejesh06` |
| **Repository** | `warmknock` |
| **Workflow filename** | `release.yml` |
| **Environment name** | `npm` |

Save the configuration. Every release after `0.5.0` will publish to npm automatically from GitHub Actions with OIDC provenance attestations.

### 8. Verify both registries in a clean user directory

Test in an isolated temporary directory and temporary `HOME` while reusing your local `uv` wheel cache:

```bash
TMP_HOME="$(mktemp -d)"
TMP_CWD="$(mktemp -d)"
(
  cd "$TMP_CWD"
  HOME="$TMP_HOME" UV_CACHE_DIR="$HOME/.cache/uv" uvx --refresh warmknock --version
  HOME="$TMP_HOME" UV_CACHE_DIR="$HOME/.cache/uv" uvx --from warmknock warmknock-mcp --help
  HOME="$TMP_HOME" UV_CACHE_DIR="$HOME/.cache/uv" npx -y warmknock@0.5.0 --version
  HOME="$TMP_HOME" UV_CACHE_DIR="$HOME/.cache/uv" npx -y --package warmknock@0.5.0 warmknock-mcp --help
)
rm -rf "$TMP_HOME" "$TMP_CWD"
```

Optionally create the GitHub Release page from the `0.5.0` changelog entry:

```bash
gh release create v0.5.0 --repo Sreejesh06/warmknock --title "v0.5.0" --notes-file <(awk '/^## \[0\.5\.0\]/{flag=1; next} /^## \[/{flag=0} flag' CHANGELOG.md)
```

---

## Checklist for every later release (`v0.5.1`, `v0.6.0`, ...)

Once PyPI and npm Trusted Publishers are active, no local `twine` or `npm publish` commands are needed.

1. **Bump versions together** so Python, npm, skill metadata, and README stay synchronized:
   - `warmknock/__init__.py`: `__version__ = "X.Y.Z"`
   - `npm/package.json`: `"version": "X.Y.Z"`
   - `.agents/skills/warmknock/SKILL.md`: `version: "X.Y.Z"`
   - `README.md`: update the static release badge (`release-vX.Y.Z`) and any pinned examples if desired.
2. **Add the changelog section:** Write `## [X.Y.Z] - YYYY-MM-DD` at the top of `CHANGELOG.md`.
3. **Run every local check** before committing (keep the commit message all lowercase):
   ```bash
   export UV_CACHE_DIR=$HOME/.cache/uv
   python -m pytest -q
   (cd npm && npm test)
   python scripts/check_repo_hygiene.py --check-commits
   python main.py lint CHANGELOG.md
   python main.py lint README.md
   ```
4. **Land on `main` via PR** and fetch `origin/main` (safe even if `main` is checked out in another worktree):
   ```bash
   git fetch origin main
   ```
5. **Tag `origin/main` and push that single tag** (never `git push --tags`):
   ```bash
   git tag vX.Y.Z origin/main && git push origin vX.Y.Z
   gh run watch --repo Sreejesh06/warmknock
   ```
6. **Smoke-test the live release** and publish GitHub Release notes:
   ```bash
   UV_CACHE_DIR="$HOME/.cache/uv" uvx --refresh warmknock --version
   UV_CACHE_DIR="$HOME/.cache/uv" npx -y warmknock@latest --version
   gh release create vX.Y.Z --repo Sreejesh06/warmknock --title "vX.Y.Z" --notes-file <(awk '/^## \[X\.Y\.Z\]/{flag=1; next} /^## \[/{flag=0} flag' CHANGELOG.md)
   ```
