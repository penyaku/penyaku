/** Launcher behaviour: argument building, missing uv, exit-code passthrough. */

import assert from "node:assert/strict";
import fs from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { buildUvxArguments } from "../bin.js";

const BIN = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "bin.js");
// Stands in for uvx during the passthrough tests: execs the real penyaku from
// the repository checkout, so no PyPI download happens in the test suite.
const LOCAL_PENYAKU = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "..", "..", "scripts", "fake-uvx-penyaku.sh",
);

test("the arguments are passed through after --from penyaku==<version> penyaku", () => {
  assert.deepEqual(buildUvxArguments("0.2.0", ["sign", "a.pdf", "--json"]), [
    "--from",
    "penyaku==0.2.0",
    "penyaku",
    "sign",
    "a.pdf",
    "--json",
  ]);
  assert.deepEqual(buildUvxArguments("0.2.0", []), ["--from", "penyaku==0.2.0", "penyaku"]);
  // the stdio MCP verb is forwarded unchanged
  assert.deepEqual(buildUvxArguments("1.0.0", ["mcp"]), ["--from", "penyaku==1.0.0", "penyaku", "mcp"]);
});

test("without uv on PATH the launcher prints the install hint and exits non-zero", () => {
  const result = spawnSync(process.execPath, [BIN, "--version"], {
    env: { PATH: "/nonexistent", UVX_PATH: "penyaku-no-such-uvx-binary" },
    encoding: "utf8",
  });
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /uv.*is required/);
  assert.match(result.stderr, /penyaku\.com/);
  assert.equal(result.stdout, "");
});

test("stdout, stderr and the exit code of the real CLI are passed through", { skip: !fs.existsSync(LOCAL_PENYAKU) }, () => {
  const result = spawnSync(process.execPath, [BIN, "sign", "no-such-file.pdf", "--json"], {
    env: { ...process.env, UVX_PATH: LOCAL_PENYAKU },
    encoding: "utf8",
  });
  assert.equal(result.status, 2); // INVALID_SIGNATURE_REQUEST, not the launcher's own code
  const document = JSON.parse(result.stdout);
  assert.equal(document.ok, false);
  assert.equal(document.command, "sign");
  assert.equal(document.error.code, "INVALID_SIGNATURE_REQUEST");
  // stderr is exactly the CLI's own diagnostics — no launcher noise around it
  assert.match(result.stderr, /^penyaku sign: error:/);
  assert.equal(result.stderr.split("\n").length, 3); // message + hint line + empty
});

