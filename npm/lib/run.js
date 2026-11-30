"use strict";
// Runs a warmknock Python command through uvx (or pipx), pinned to the same version as this npm package.
// Writes nothing to stdout itself: warmknock-mcp speaks JSON-RPC there.

const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");
const { version } = require("../package.json");

function getPathValue(env, platform) {
  if (!env) return "";
  if (platform !== "win32") return typeof env.PATH === "string" ? env.PATH : "";
  if (typeof env.PATH === "string") return env.PATH;
  if (typeof env.Path === "string") return env.Path;
  for (const key of Object.keys(env)) {
    if (key.toLowerCase() === "path" && typeof env[key] === "string") return env[key];
  }
  return "";
}

// Walks PATH without spawning anything. Skips empty or relative PATH segments (".", "node_modules/.bin")
// so an untrusted working directory cannot plant a fake uvx/pipx binary. On Windows, checks real .exe/.com
// binaries before .cmd/.bat shims in every directory.
function whichCandidates(name, { env = process.env, platform = process.platform, fsImpl = fs } = {}) {
  const windows = platform === "win32";
  const p = windows ? path.win32 : path.posix;
  const delimiter = windows ? ";" : ":";
  const exts = windows ? [".exe", ".com", ".cmd", ".bat"] : [""];
  const found = [];
  const seen = new Set();

  for (const rawDir of getPathValue(env, platform).split(delimiter)) {
    const dir = rawDir.trim().replace(/^"(.*)"$/, "$1");
    if (!dir || !p.isAbsolute(dir)) continue;
    for (const ext of exts) {
      const file = p.join(dir, name + ext);
      const key = windows ? file.toLowerCase() : file;
      if (seen.has(key)) continue;
      try {
        if (!fsImpl.statSync(file).isFile()) continue;
        if (!windows) fsImpl.accessSync(file, fs.constants.X_OK);
        seen.add(key);
        found.push(file);
      } catch {
        // missing or not executable
      }
    }
  }
  return found;
}

function which(name, opts) {
  return whichCandidates(name, opts)[0] || null;
}

// Safely quotes one argument for cmd.exe /d /s /c when a Windows runner only exists as a .cmd/.bat shim
// (Node >=18.20.2 / 22+ rejects direct spawn of .cmd/.bat with EINVAL for CVE-2024-27980). Rejects CR/LF/NUL
// outright because cmd.exe cannot escape newlines safely.
function quoteCmdArg(arg) {
  const str = String(arg);
  if (/[\0\r\n]/.test(str)) {
    throw new Error(
      "cannot pass newline or NUL byte through a Windows .cmd/.bat shim; install uv (uvx.exe) instead",
    );
  }
  const crtQuoted = '"' + str.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, "$1$1") + '"';
  return crtQuoted.replace(/[()%!^"<>&|]/g, "^$&");
}

function buildSpawnCall(file, argv, { env = process.env, platform = process.platform } = {}) {
  if (platform === "win32" && /\.(cmd|bat)$/i.test(file)) {
    const comspec = (env && (env.ComSpec || env.COMSPEC)) || "cmd.exe";
    const commandLine = [quoteCmdArg(file), ...argv.map(quoteCmdArg)].join(" ");
    return {
      command: comspec,
      args: ["/d", "/s", "/c", `"${commandLine}"`],
      options: { windowsVerbatimArguments: true },
    };
  }
  return {
    command: file,
    args: [...argv],
    options: {},
  };
}

function runners(command, args, spec) {
  const pipxArgs =
    command === "warmknock-mcp"
      ? ["run", "-q", "--spec", spec, command, ...args]
      : ["run", "--spec", spec, command, ...args];
  return [
    { name: "uvx", argv: ["--from", spec, command, ...args] },
    { name: "pipx", argv: pipxArgs },
  ];
}

function resolveRunner(
  command,
  args,
  spec,
  { env = process.env, platform = process.platform, fsImpl = fs, spawnSyncImpl = spawnSync } = {},
) {
  for (const candidate of runners(command, args, spec)) {
    for (const file of whichCandidates(candidate.name, { env, platform, fsImpl })) {
      let probe;
      try {
        probe = buildSpawnCall(file, ["--version"], { env, platform });
      } catch {
        continue;
      }
      const res = spawnSyncImpl(probe.command, probe.args, {
        ...probe.options,
        env,
        stdio: "ignore",
        timeout: 10000,
      });
      if (!res.error && res.status === 0) {
        return { ...candidate, file };
      }
    }
  }
  return null;
}

function missingRunnerHelp(command) {
  const direct =
    command === "warmknock"
      ? "uvx warmknock --help"
      : `uvx --from warmknock ${command} --help`;
  return [
    "warmknock is a Python tool, and npx runs it through uv (or pipx). Neither was found on your PATH.",
    "",
    "Install uv once, open a new terminal, then run the same command again:",
    "  macOS / Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh",
    "  Homebrew:       brew install uv",
    '  Windows:        powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
    "  Windows:        winget install --id=astral-sh.uv -e",
    "",
    "uv downloads a standalone Python runtime automatically if you don't have Python 3.11+ installed.",
    `Or skip npm: ${direct}`,
    "",
  ].join("\n");
}

function isMissingPypiVersion(stderrText) {
  if (!stderrText) return false;
  return (
    /warmknock was not found in the package registry/i.test(stderrText) ||
    /there is no version of warmknock==/i.test(stderrText) ||
    /No matching distribution found for warmknock==/i.test(stderrText) ||
    /Could not find a version that satisfies the requirement warmknock==/i.test(stderrText)
  );
}

function missingPypiVersionHelp(command, pkgVersion = version) {
  const sample =
    command === "warmknock"
      ? "npx warmknock --help"
      : "npx --package warmknock warmknock-mcp";
  return [
    "",
    `warmknock: Python package warmknock==${pkgVersion} was not found on PyPI yet.`,
    "This npm launcher pins the matching PyPI version so CLI and MCP behavior match.",
    "If this version was just released, wait a minute for PyPI to finish indexing and retry,",
    `or run the latest published Python version with: WARMKNOCK_PY_SPEC=warmknock ${sample}`,
    "",
  ].join("\n");
}

function run(command) {
  const args = process.argv.slice(2);
  // WARMKNOCK_PY_SPEC runs a local wheel or another version, e.g. "./dist/warmknock-0.5.0-py3-none-any.whl"
  const customSpec = (process.env.WARMKNOCK_PY_SPEC || "").trim();
  const spec = customSpec || `warmknock==${version}`;

  const runner = resolveRunner(command, args, spec);
  if (!runner) {
    process.stderr.write(missingRunnerHelp(command));
    process.exit(1);
  }

  let call;
  try {
    call = buildSpawnCall(runner.file, runner.argv);
  } catch (err) {
    process.stderr.write(`warmknock: ${err.message}\n`);
    process.exit(1);
  }

  // stdin and stdout are inherited directly from the parent OS descriptors so interactive prompts,
  // terminal colors, and warmknock-mcp JSON-RPC frames pass through untouched. stderr streams straight
  // through while keeping a small tail to explain missing PyPI versions clearly.
  const child = spawn(call.command, call.args, {
    ...call.options,
    stdio: ["inherit", "inherit", "pipe"],
  });

  let stderrTail = "";
  const onStderr = (chunk) => {
    process.stderr.write(chunk);
    if (!customSpec) {
      stderrTail = (stderrTail + chunk.toString("utf8")).slice(-4096);
    }
  };
  if (child.stderr) {
    child.stderr.on("data", onStderr);
  }

  const signals = process.platform === "win32" ? ["SIGINT", "SIGTERM"] : ["SIGINT", "SIGTERM", "SIGHUP"];
  const forward = (signal) => () => {
    // Interactive Ctrl-C already reaches the whole console/foreground process group.
    if (signal === "SIGINT" && process.stdin.isTTY) return;
    if (child.exitCode === null && child.signalCode === null) {
      try {
        child.kill(signal);
      } catch {
        // child already exited
      }
    }
  };
  for (const signal of signals) {
    process.on(signal, forward(signal));
  }

  let settled = false;
  const finish = (code, signal) => {
    if (settled) return;
    settled = true;
    if (code !== 0 && !customSpec && isMissingPypiVersion(stderrTail)) {
      process.stderr.write(missingPypiVersionHelp(command, version));
    }
    if (signal) {
      if (process.platform === "win32") {
        process.exit(signal === "SIGINT" ? 130 : 1);
      }
      for (const s of signals) process.removeAllListeners(s);
      const fallback = 128 + (os.constants.signals[signal] || 1);
      setTimeout(() => process.exit(fallback), 100).unref();
      process.kill(process.pid, signal);
      return;
    }
    process.exit(code ?? 1);
  };

  child.on("error", (err) => {
    if (settled) return;
    settled = true;
    process.stderr.write(`warmknock: could not start ${runner.file}: ${err.message}\n`);
    process.exit(1);
  });

  child.on("exit", (code, signal) => {
    if (!child.stderr || child.stderr.readableEnded || code === 0) {
      finish(code, signal);
      return;
    }
    const timer = setTimeout(() => {
      child.stderr.destroy();
      finish(code, signal);
    }, 50);
    timer.unref();
    child.stderr.once("end", () => {
      clearTimeout(timer);
      finish(code, signal);
    });
  });
}

module.exports = run;
module.exports.whichCandidates = whichCandidates;
module.exports.which = which;
module.exports.quoteCmdArg = quoteCmdArg;
module.exports.buildSpawnCall = buildSpawnCall;
module.exports.resolveRunner = resolveRunner;
module.exports.isMissingPypiVersion = isMissingPypiVersion;
module.exports.missingRunnerHelp = missingRunnerHelp;
module.exports.missingPypiVersionHelp = missingPypiVersionHelp;
