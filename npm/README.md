# warmknock (npm launcher)

Runs the [warmknock](https://github.com/Sreejesh06/warmknock) Python CLI and MCP server with `npx`. No
dependencies: it hands your arguments to [uv](https://docs.astral.sh/uv/) (`uvx`), or to `pipx` when uv isn't
installed, pinned to the matching Python release.

```bash
npx warmknock init --resume cv.pdf --github you   # writes ~/.warmknock/profile.json
npx warmknock research https://kestrel.dev --note "reproduced the retry race in sdk #142"
npx warmknock studio
```

MCP server for Claude, Cursor, Windsurf or Antigravity:

```json
{
  "mcpServers": {
    "warmknock": { "command": "npx", "args": ["-y", "--package", "warmknock", "warmknock-mcp"] }
  }
}
```

warmknock only ever stages drafts; nothing is sent for you.

Requires Node 18+ and uv or pipx. Without either, the launcher prints how to install uv.
Prefer Python tooling? `uvx warmknock`, `uv tool install warmknock` or `pipx install warmknock` run the same CLI.
