#!/usr/bin/env node
/**
 * penyaku npm launcher.
 *
 * This package ships no Penyaku code: it starts the real Penyaku from PyPI
 * with `uvx`, so that `npx -y penyaku@<version> <args>` behaves exactly like
 * `uvx --from penyaku@=<version> penyaku <args>` — the same CLI, the same
 * JSON on stdout, the same exit codes. stdin, stdout and stderr are passed
 * through untouched (the stdio MCP server must not be polluted); SIGINT and
 * SIGTERM are forwarded. Nothing is installed silently: uvx manages its own
 * cached environments from PyPI.
 */

import { spawn } from "node:child_process";
import process from "node:process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { readFileSync, realpathSync } from "node:fs";

const MISSING_UV = [
  "penyaku: the 'uv' tool is required to run Penyaku from PyPI, but it is not on PATH.",
  "Install it first, e.g. `curl -LsSf https://astral.sh/uv/install.sh | sh`",
  "(or see https://docs.astral.sh/uv/getting-started/installation/).",
  "Learn more at https://www.penyaku.com/",
].join("\n");

/** The command line the launcher would run. Exported for the tests. */
export function buildUvxArguments(penyakuVersion, args) {
  return ["--from", `penyaku==${penyakuVersion}`, "penyaku", ...args];
}

function launcherVersion() {
  const manifest = JSON.parse(
    readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "package.json"), "utf8"),
  );
  return manifest.version;
}

export function main(argv, env = process.env) {
  const version = launcherVersion();
  const uvx = env.UVX_PATH ?? "uvx"; // UVX_PATH exists for the tests only.
  const child = spawn(uvx, buildUvxArguments(version, argv), {
    stdio: "inherit",
    env,
  });
  child.on("error", (error) => {
    if (error.code === "ENOENT") {
      process.stderr.write(`${MISSING_UV}\n`);
      process.exit(127);
    }
    process.stderr.write(`penyaku: could not start uvx (${error.message})\n`);
    process.exit(1);
  });
  for (const signal of ["SIGINT", "SIGTERM"]) {
    process.on(signal, () => child.kill(signal));
  }
  child.on("exit", (code, signal) => {
    if (signal) {
      process.kill(process.pid, signal);
    } else {
      process.exit(code ?? 1);
    }
  });
}

// npx runs the bin through a symlink in node_modules/.bin, so compare real paths.
if (
  process.argv[1] &&
  realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  main(process.argv.slice(2));
}
