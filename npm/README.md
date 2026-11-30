# warmknock

`warmknock` reads a startup's open GitHub issues, `/docs`, `/changelog`, and Hacker News threads, compiles a 1-page Typst engineering brief PDF locally in ~80ms, checks prose against a 19-rule linter, and stages a 70-to-95-word plain-text draft in Gmail. It only ever stages drafts; nothing is sent automatically.

This npm package is a zero-dependency launcher for the [`warmknock` Python CLI and MCP server](https://github.com/Sreejesh06/warmknock). It forwards every command and argument to [`uvx`](https://docs.astral.sh/uv/) (or [`pipx`](https://pipx.pypa.io/) when `uv` is not installed), pinned to the matching Python release on [PyPI](https://pypi.org/project/warmknock/).

## Requirements

- **Node.js 18+**
- **[`uv`](https://docs.astral.sh/uv/)** (recommended) or **[`pipx`](https://pipx.pypa.io/)** on your `PATH`

If you do not have Python 3.11+ installed, `uv` downloads a standalone Python runtime automatically on first run. Install `uv` once:

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# macOS / Linux (Homebrew)
brew install uv
```

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Windows (winget)
winget install --id=astral-sh.uv -e
```

Prefer Python tooling directly? Skip npm and run `uvx warmknock`, `uv tool install warmknock`, or `pipx install warmknock` for the same CLI.

## Quick start

```bash
# 1. Create ~/.warmknock/profile.json and ~/.warmknock/.env from your resume and GitHub handle
npx warmknock init --resume cv.pdf --github yourhandle

# 2. Scan unclaimed 0-PR GitHub issues, /docs 404s, and outdated README pins
npx warmknock tiny-fix https://kestrel.dev

# 3. Collect public signals, compile a 1-page Typst PDF brief, and stage a draft
npx warmknock research https://kestrel.dev --mode internship --note "reproduced retry race in python sdk #142"

# 4. Review drafts, lint warnings, and PDFs locally at http://127.0.0.1:7842
npx warmknock studio

# 5. Lint any plain-text draft or markdown file offline
npx warmknock lint draft.txt
```

## MCP server (`warmknock-mcp`)

`warmknock-mcp` runs over `stdio` and exposes 7 tools: `discover_startups`, `inspect_company_signals`, `find_tiny_fixes`, `generate_teardown_pdf`, `lint_draft`, `draft_outreach_email`, and `sync_crm`. The launcher writes nothing to `stdout` so JSON-RPC frames stay clean.

### Claude Desktop, Cursor, and Antigravity

Add this block to:

- **Claude Desktop:** `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows)
- **Cursor:** `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global)
- **Antigravity:** `~/.gemini/antigravity/mcp_config.json`

```json
{
  "mcpServers": {
    "warmknock": {
      "command": "npx",
      "args": ["-y", "--package", "warmknock", "warmknock-mcp"]
    }
  }
}
```

### VS Code

Add this block to `.vscode/mcp.json`:

```json
{
  "servers": {
    "warmknock": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "--package", "warmknock", "warmknock-mcp"]
    }
  }
}
```

## Where data lives

User files never live inside the npm cache or installed Python environment. By default `warmknock` stores state in:

- **macOS / Linux:** `~/.warmknock/`
- **Windows:** `%USERPROFILE%\.warmknock\`

That folder holds `profile.json`, `.env` (`GEMINI_API_KEY` or `ANTHROPIC_API_KEY`), `outreach.db`, generated PDF briefs, and `fixes/` patch briefs.

- **Custom path:** set `WARMKNOCK_HOME=/path/to/folder` (macOS/Linux) or `$env:WARMKNOCK_HOME="C:\path\to\folder"` (PowerShell).
- **Source checkouts:** if the current working directory already contains `profile.json`, `warmknock` uses the current directory.
- **Cleanup:** clearing the `npx` or `uv` cache leaves `~/.warmknock/` untouched so you never lose drafts or tracking history; delete `~/.warmknock/` yourself if you want to remove all local state.

## Version pinning to PyPI

`warmknock@X.Y.Z` on npm runs `warmknock==X.Y.Z` from [PyPI](https://pypi.org/project/warmknock/) (`uvx --from warmknock==X.Y.Z ...`, or `pipx run --spec warmknock==X.Y.Z ...`). Every npm version matches the Python package version of the same number.

To test a local wheel or override the Python package specifier, set `WARMKNOCK_PY_SPEC`:

```bash
WARMKNOCK_PY_SPEC=./dist/warmknock-0.5.0-py3-none-any.whl npx warmknock --version
WARMKNOCK_PY_SPEC=warmknock npx warmknock --help
```

## Troubleshooting

- **"Neither was found on your PATH" in terminal:** install `uv` using the command for your OS above, then open a new terminal window so `~/.local/bin` (or `%USERPROFILE%\.local\bin` on Windows) is on `PATH`.
- **Claude Desktop on macOS cannot find `uvx` or `npx`:** macOS GUI apps do not always inherit shell additions from `~/.zshrc`. Install `uv` with Homebrew (`brew install uv`, which puts `uvx` in `/opt/homebrew/bin`), or add an `"env"` block with `"PATH"` inside `claude_desktop_config.json` that includes `~/.local/bin` and `/opt/homebrew/bin`.
- **First run takes a few seconds:** on cold start `uvx` downloads Python (if needed) and caches wheels. Download progress goes to `stderr` only; later runs start from cache.
- **"Python package warmknock==X.Y.Z was not found on PyPI yet":** if a release was tagged seconds ago, wait a minute for PyPI's index to finish updating and run the command again, or pass `WARMKNOCK_PY_SPEC=warmknock` to use the latest published wheel.
- **Missing LLM API key on `research` or `run`:** add `GEMINI_API_KEY=...` or `ANTHROPIC_API_KEY=...` to `~/.warmknock/.env` (created by `npx warmknock init`), or install the coding-agent skill (`npx skills add Sreejesh06/warmknock`) to draft inside your editor with zero separate API keys.

## Links

- [Source repository & documentation](https://github.com/Sreejesh06/warmknock#readme)
- [Architecture overview](https://github.com/Sreejesh06/warmknock/blob/main/docs/ARCHITECTURE.md)
- [Changelog](https://github.com/Sreejesh06/warmknock/blob/main/CHANGELOG.md)
- [Issue tracker](https://github.com/Sreejesh06/warmknock/issues)
- [PyPI package](https://pypi.org/project/warmknock/)
- [MIT License](https://github.com/Sreejesh06/warmknock/blob/main/LICENSE)
