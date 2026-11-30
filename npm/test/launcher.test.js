"use strict";
// Exercises the launchers against fake uvx/pipx executables and simulated Windows PATH layouts,
// so no Python runtime or network access is needed.

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");
const { version } = require("../package.json");
const launcher = require("../lib/run.js");

const bin = (name) => path.join(__dirname, "..", "bin", `${name}.js`);

function makeTempDir(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "warmknock-npm-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

// Writes a fake uvx/pipx binary that works on both POSIX and Windows (.cmd wrapper around node).
function fakeTool(dir, name, opts = {}) {
  const {
    exitCode = 0,
    versionExitCode = 0,
    stderrLine = "",
    stdoutJson = null,
  } = typeof opts === "number" ? { exitCode: opts } : opts;

  const implPath = path.join(dir, `_${name}_impl.js`);
  const script = [
    '"use strict";',
    "const args = process.argv.slice(2);",
    `if (args[0] === "--version") process.exit(${versionExitCode});`,
    stderrLine ? `process.stderr.write(${JSON.stringify(stderrLine)});` : "",
    stdoutJson !== null
      ? `process.stdout.write(${JSON.stringify(stdoutJson)});`
      : `console.log(${JSON.stringify(name)}); for (const a of args) console.log(a);`,
    `process.exit(${exitCode});`,
  ].join("\n");
  fs.writeFileSync(implPath, script);

  if (process.platform === "win32") {
    const cmdFile = path.join(dir, `${name}.cmd`);
    fs.writeFileSync(cmdFile, `@"${process.execPath}" "${implPath}" %*\r\n`);
    return cmdFile;
  }

  const shFile = path.join(dir, name);
  fs.writeFileSync(shFile, `#!/bin/sh\nexec "${process.execPath}" "${implPath}" "$@"\n`);
  fs.chmodSync(shFile, 0o755);
  return shFile;
}

function runLauncher(t, launcherName, tools, args, env = {}) {
  const dir = makeTempDir(t);
  for (const [name, spec] of tools) fakeTool(dir, name, spec);
  const pathDirs = [dir, path.dirname(process.execPath)];
  if (process.platform === "win32") {
    const sysRoot = process.env.SystemRoot || "C:\\Windows";
    pathDirs.push(path.join(sysRoot, "System32"));
  } else {
    pathDirs.push("/bin", "/usr/bin");
  }
  const childEnv = { PATH: pathDirs.join(path.delimiter), ...env };
  if (process.platform === "win32" && process.env.ComSpec) {
    childEnv.ComSpec = process.env.ComSpec;
  }
  return spawnSync(process.execPath, [bin(launcherName), ...args], {
    env: childEnv,
    encoding: "utf8",
  });
}

test("prefers uvx, pins the matching version, forwards every argument including spaces and symbols", (t) => {
  const r = runLauncher(
    t,
    "warmknock",
    [["uvx", 0], ["pipx", 0]],
    ["research", "https://kestrel.dev", "--note", "a b & c"],
  );
  assert.strictEqual(r.status, 0);
  assert.deepStrictEqual(r.stdout.trim().split(/\r?\n/), [
    "uvx",
    "--from",
    `warmknock==${version}`,
    "warmknock",
    "research",
    "https://kestrel.dev",
    "--note",
    "a b & c",
  ]);
});

test("warmknock-mcp keeps stdout byte-clean even when uvx downloads Python on stderr", (t) => {
  const rpcFrame = '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05"}}\n';
  const r = runLauncher(
    t,
    "warmknock-mcp",
    [
      [
        "uvx",
        {
          exitCode: 0,
          stderrLine: "Downloading cpython-3.13.2-macos-aarch64-none (download) (15.8MiB)\nInstalled 28 packages in 41ms\n",
          stdoutJson: rpcFrame,
        },
      ],
    ],
    [],
  );
  assert.strictEqual(r.status, 0);
  assert.strictEqual(r.stdout, rpcFrame);
  assert.match(r.stderr, /Downloading cpython-3\.13/);
});

test("falls back to pipx when uv is missing, and passes -q for warmknock-mcp", (t) => {
  const cli = runLauncher(t, "warmknock", [["pipx", 0]], ["status"]);
  assert.strictEqual(cli.status, 0);
  assert.deepStrictEqual(cli.stdout.trim().split(/\r?\n/), [
    "pipx",
    "run",
    "--spec",
    `warmknock==${version}`,
    "warmknock",
    "status",
  ]);

  const mcp = runLauncher(t, "warmknock-mcp", [["pipx", 0]], []);
  assert.strictEqual(mcp.status, 0);
  assert.deepStrictEqual(mcp.stdout.trim().split(/\r?\n/), [
    "pipx",
    "run",
    "-q",
    "--spec",
    `warmknock==${version}`,
    "warmknock-mcp",
  ]);
});

test("skips broken uvx shims (non-zero --version) and falls back to working runner", (t) => {
  const r = runLauncher(
    t,
    "warmknock",
    [
      ["uvx", { versionExitCode: 127, exitCode: 127 }],
      ["pipx", 0],
    ],
    ["status"],
  );
  assert.strictEqual(r.status, 0);
  assert.strictEqual(r.stdout.trim().split(/\r?\n/)[0], "pipx");
});

test("skips broken shim earlier in PATH when a working uvx exists later in PATH", (t) => {
  const brokenDir = makeTempDir(t);
  const workingDir = makeTempDir(t);
  fakeTool(brokenDir, "uvx", { versionExitCode: 127, exitCode: 127 });
  fakeTool(workingDir, "uvx", { exitCode: 0 });
  const PATH = [brokenDir, workingDir, path.dirname(process.execPath), "/bin", "/usr/bin"].join(path.delimiter);
  const r = spawnSync(process.execPath, [bin("warmknock"), "--version"], {
    env: { PATH },
    encoding: "utf8",
  });
  assert.strictEqual(r.status, 0);
  assert.strictEqual(r.stdout.trim().split(/\r?\n/)[0], "uvx");
});

test("forwards empty args (npx warmknock) and unknown-command exit codes untouched", (t) => {
  const noArgs = runLauncher(t, "warmknock", [["uvx", 2]], []);
  assert.strictEqual(noArgs.status, 2);
  assert.deepStrictEqual(noArgs.stdout.trim().split(/\r?\n/), [
    "uvx",
    "--from",
    `warmknock==${version}`,
    "warmknock",
  ]);

  const badCmd = runLauncher(
    t,
    "warmknock",
    [["uvx", { exitCode: 2, stderrLine: "No such command 'bogus'.\n", stdoutJson: "" }]],
    ["bogus"],
  );
  assert.strictEqual(badCmd.status, 2);
  assert.match(badCmd.stderr, /No such command 'bogus'/);
  assert.strictEqual(badCmd.stdout, "");
});

test("passes arbitrary Python exit codes through", (t) => {
  assert.strictEqual(runLauncher(t, "warmknock", [["uvx", 3]], ["status"]).status, 3);
});

test("WARMKNOCK_PY_SPEC trims whitespace and ignores whitespace-only overrides", (t) => {
  const custom = runLauncher(t, "warmknock", [["uvx", 0]], ["--version"], {
    WARMKNOCK_PY_SPEC: "  ./dist/warmknock.whl  ",
  });
  assert.match(custom.stdout, /--from\r?\n\.\/dist\/warmknock\.whl\r?\n/);

  const blank = runLauncher(t, "warmknock", [["uvx", 0]], ["--version"], {
    WARMKNOCK_PY_SPEC: "   ",
  });
  assert.match(blank.stdout, new RegExp(`--from\\r?\\nwarmknock==${version.replace(/\./g, "\\.")}\\r?\\n`));
});

test("explains how to install uv when no working runner exists", (t) => {
  const cli = runLauncher(t, "warmknock", [], ["--help"]);
  assert.strictEqual(cli.status, 1);
  assert.match(cli.stderr, /Install uv/);
  assert.match(cli.stderr, /uvx warmknock --help/);
  assert.strictEqual(cli.stdout, "");

  const mcp = runLauncher(t, "warmknock-mcp", [], []);
  assert.strictEqual(mcp.status, 1);
  assert.match(mcp.stderr, /uvx --from warmknock warmknock-mcp --help/);
  assert.strictEqual(mcp.stdout, "");
});

test("explains clearly on stderr when the matching PyPI version does not exist yet", (t) => {
  const uvMissing = runLauncher(
    t,
    "warmknock",
    [
      [
        "uvx",
        {
          exitCode: 1,
          stdoutJson: "",
          stderrLine:
            `Because there is no version of warmknock==${version} and you require warmknock==${version}, ` +
            "we can conclude that your requirements are unsatisfiable.\n",
        },
      ],
    ],
    ["--help"],
  );
  assert.strictEqual(uvMissing.status, 1);
  assert.strictEqual(uvMissing.stdout, "");
  assert.match(uvMissing.stderr, /was not found on PyPI yet/);
  assert.match(uvMissing.stderr, /WARMKNOCK_PY_SPEC=warmknock/);

  const pipxMissing = runLauncher(
    t,
    "warmknock-mcp",
    [
      [
        "pipx",
        {
          exitCode: 1,
          stdoutJson: "",
          stderrLine: `ERROR: No matching distribution found for warmknock==${version}\n`,
        },
      ],
    ],
    [],
  );
  assert.strictEqual(pipxMissing.status, 1);
  assert.strictEqual(pipxMissing.stdout, "");
  assert.match(pipxMissing.stderr, /was not found on PyPI yet/);

  const customSpecMissing = runLauncher(
    t,
    "warmknock",
    [
      [
        "uvx",
        {
          exitCode: 1,
          stdoutJson: "",
          stderrLine: "Because warmknock was not found in the package registry\n",
        },
      ],
    ],
    ["--help"],
    { WARMKNOCK_PY_SPEC: "warmknock==99.0.0" },
  );
  assert.strictEqual(customSpecMissing.status, 1);
  assert.doesNotMatch(customSpecMissing.stderr, /was not found on PyPI yet/);
});

test("forwards SIGTERM to child runner and exits cleanly", { skip: process.platform === "win32" }, async (t) => {
  const dir = makeTempDir(t);
  const marker = path.join(dir, "got-sigterm");
  const uvxFile = path.join(dir, "uvx");
  const script = [
    "#!/bin/sh",
    '[ "$1" = "--version" ] && exit 0',
    `exec "${process.execPath}" -e '`,
    `  const fs = require("node:fs");`,
    `  process.on("SIGTERM", () => { fs.writeFileSync(${JSON.stringify(marker)}, "term"); process.exit(0); });`,
    `  process.stdout.write("ready\\n");`,
    `  setInterval(() => {}, 1000);`,
    `'`,
  ].join("\n");
  fs.writeFileSync(uvxFile, script);
  fs.chmodSync(uvxFile, 0o755);

  const PATH = [dir, path.dirname(process.execPath), "/bin", "/usr/bin"].join(path.delimiter);
  const proc = spawn(process.execPath, [bin("warmknock-mcp")], {
    env: { PATH },
    stdio: ["pipe", "pipe", "pipe"],
  });

  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error("timed out waiting for fake uvx ready")), 5000);
    proc.stdout.on("data", (chunk) => {
      if (chunk.toString("utf8").includes("ready")) {
        clearTimeout(timeout);
        resolve();
      }
    });
    proc.on("error", reject);
  });

  proc.kill("SIGTERM");
  const code = await new Promise((resolve) => proc.on("exit", (c) => resolve(c)));
  assert.strictEqual(code, 0);
  assert.strictEqual(fs.readFileSync(marker, "utf8"), "term");
});

test("Windows PATH lookup prefers .exe over .cmd, handles Path casing, and skips relative dirs", () => {
  const files = new Set([
    "C:\\Program Files\\uv\\uvx.exe",
    "C:\\Program Files\\uv\\uvx.cmd",
    "C:\\Users\\dev\\AppData\\Roaming\\npm\\pipx.cmd",
    "relative\\bin\\uvx.exe",
  ]);
  const fakeFs = {
    statSync(p) {
      if (!files.has(p)) throw new Error("ENOENT");
      return { isFile: () => true };
    },
    accessSync() {},
  };
  const env = {
    Path: '.;relative\\bin;"C:\\Program Files\\uv";C:\\Users\\dev\\AppData\\Roaming\\npm',
  };

  const uvxCandidates = launcher.whichCandidates("uvx", { platform: "win32", env, fsImpl: fakeFs });
  assert.deepStrictEqual(uvxCandidates, [
    "C:\\Program Files\\uv\\uvx.exe",
    "C:\\Program Files\\uv\\uvx.cmd",
  ]);

  const exeSpawn = launcher.buildSpawnCall(uvxCandidates[0], ["--from", "warmknock==0.5.0", "warmknock"], {
    platform: "win32",
    env: { ComSpec: "C:\\Windows\\System32\\cmd.exe" },
  });
  assert.strictEqual(exeSpawn.command, "C:\\Program Files\\uv\\uvx.exe");
  assert.strictEqual(exeSpawn.options.shell, undefined);
  assert.strictEqual(exeSpawn.options.windowsVerbatimArguments, undefined);

  const pipxCandidates = launcher.whichCandidates("pipx", { platform: "win32", env, fsImpl: fakeFs });
  assert.deepStrictEqual(pipxCandidates, ["C:\\Users\\dev\\AppData\\Roaming\\npm\\pipx.cmd"]);

  const cmdSpawn = launcher.buildSpawnCall(
    pipxCandidates[0],
    ["run", "--spec", "warmknock==0.5.0", "warmknock", "--note", 'fix "race" & %PATH% !BANG!'],
    { platform: "win32", env: { ComSpec: "C:\\Windows\\System32\\cmd.exe" } },
  );
  assert.strictEqual(cmdSpawn.command, "C:\\Windows\\System32\\cmd.exe");
  assert.strictEqual(cmdSpawn.options.windowsVerbatimArguments, true);
  assert.strictEqual(cmdSpawn.options.shell, undefined);
  assert.deepStrictEqual(cmdSpawn.args.slice(0, 3), ["/d", "/s", "/c"]);
  assert.match(cmdSpawn.args[3], /\^&/);
  assert.match(cmdSpawn.args[3], /\^%PATH\^%/);
  assert.match(cmdSpawn.args[3], /\^!BANG\^!/);

  assert.throws(() => launcher.quoteCmdArg("bad\ninjection"), /newline/);
  assert.throws(() => launcher.quoteCmdArg("bad\rinjection"), /newline/);
  assert.throws(() => launcher.quoteCmdArg("bad\0nul"), /NUL/);
});
