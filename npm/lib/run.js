"use strict";
// Runs a warmknock Python command through uvx (or pipx), pinned to the same version as this npm package.
// Writes nothing to stdout itself: warmknock-mcp speaks JSON-RPC there.

const { spawn, spawnSync } = require("node:child_process");
const { version } = require("../package.json");

function available(cmd) {
  return !spawnSync(cmd, ["--version"], { stdio: "ignore" }).error;
}

module.exports = function run(command) {
  const args = process.argv.slice(2);
  // WARMKNOCK_PY_SPEC runs a local wheel or another version, e.g. "./dist/warmknock-0.5.0-py3-none-any.whl"
  const spec = process.env.WARMKNOCK_PY_SPEC || `warmknock==${version}`;
  const runners = [
    { cmd: "uvx", argv: ["--from", spec, command, ...args] },
    { cmd: "pipx", argv: ["run", "--spec", spec, command, ...args] },
  ];
  const runner = runners.find((r) => available(r.cmd));
  if (!runner) {
    process.stderr.write(
      [
        "warmknock is a Python tool, and npx runs it through uv (or pipx). Neither was found on your PATH.",
        "",
        "Install uv once, then run the same command again:",
        "  macOS / Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh",
        "  Homebrew:       brew install uv",
        '  Windows:        powershell -c "irm https://astral.sh/uv/install.ps1 | iex"',
        "",
        `Or skip npm: uvx --from warmknock ${command} --help`,
        "",
      ].join("\n"),
    );
    process.exit(1);
  }

  const child = spawn(runner.cmd, runner.argv, { stdio: "inherit" });
  for (const signal of ["SIGINT", "SIGTERM"]) {
    process.on(signal, () => child.kill(signal));
  }
  child.on("error", (err) => {
    process.stderr.write(`warmknock: could not start ${runner.cmd}: ${err.message}\n`);
    process.exit(1);
  });
  child.on("exit", (code, signal) => {
    if (signal) {
      process.removeAllListeners(signal);
      process.kill(process.pid, signal);
    } else {
      process.exit(code ?? 1);
    }
  });
};
