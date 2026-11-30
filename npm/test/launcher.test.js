"use strict";
// Exercises the launchers against fake uvx/pipx executables, so no Python or network is needed.

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { version } = require("../package.json");

const bin = (name) => path.join(__dirname, "..", "bin", `${name}.js`);
const posixOnly = { skip: process.platform === "win32" };

function fakeTool(dir, name, exitCode) {
  // Prints its own name and each argument on a line, then exits with exitCode
  const file = path.join(dir, name);
  fs.writeFileSync(file, `#!/bin/sh\n[ "$1" = "--version" ] && exit 0\necho ${name}\nfor a in "$@"; do echo "$a"; done\nexit ${exitCode}\n`);
  fs.chmodSync(file, 0o755);
}

function run(launcher, tools, args, env = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "warmknock-npm-"));
  for (const [name, code] of tools) fakeTool(dir, name, code);
  const PATH = [dir, path.dirname(process.execPath), "/bin", "/usr/bin"].join(path.delimiter);
  return spawnSync(process.execPath, [bin(launcher), ...args], { env: { PATH, ...env }, encoding: "utf8" });
}

test("prefers uvx, pins the matching version, forwards every argument", posixOnly, () => {
  const r = run("warmknock", [["uvx", 0], ["pipx", 0]], ["research", "https://kestrel.dev", "--note", "a b"]);
  assert.strictEqual(r.status, 0);
  assert.deepStrictEqual(r.stdout.trim().split("\n"),
    ["uvx", "--from", `warmknock==${version}`, "warmknock", "research", "https://kestrel.dev", "--note", "a b"]);
});

test("warmknock-mcp runs the MCP entry point and prints nothing of its own", posixOnly, () => {
  const r = run("warmknock-mcp", [["uvx", 0]], []);
  assert.deepStrictEqual(r.stdout.trim().split("\n"), ["uvx", "--from", `warmknock==${version}`, "warmknock-mcp"]);
  assert.strictEqual(r.stderr, "");
});

test("falls back to pipx when uv is missing", posixOnly, () => {
  const r = run("warmknock", [["pipx", 0]], ["status"]);
  assert.deepStrictEqual(r.stdout.trim().split("\n"),
    ["pipx", "run", "--spec", `warmknock==${version}`, "warmknock", "status"]);
});

test("passes the Python exit code through", posixOnly, () => {
  assert.strictEqual(run("warmknock", [["uvx", 3]], ["status"]).status, 3);
});

test("WARMKNOCK_PY_SPEC overrides the package spec", posixOnly, () => {
  const r = run("warmknock", [["uvx", 0]], ["--version"], { WARMKNOCK_PY_SPEC: "./dist/warmknock.whl" });
  assert.match(r.stdout, /--from\n\.\/dist\/warmknock\.whl\n/);
});

test("explains how to install uv when no runner exists", posixOnly, () => {
  const r = run("warmknock", [], ["--help"]);
  assert.strictEqual(r.status, 1);
  assert.match(r.stderr, /Install uv/);
  assert.strictEqual(r.stdout, "");
});
