# ADR 0010: MCP server with a human-approval gate

- Status: adopted (2026-12-21); owner approved the gate design as-is on 2026-12-21 (one-time confirmToken as the preview result's confirmation.confirmToken output field, consumed through sign's confirm_token input, TTL 900 s, at most 128 pending, in-process, mismatch does not burn the token, the first sign that validates consumes it; invisible certificate signatures stay ungated in v1)
- Guarded by: `tests/gateway/mcp/` (gate, payloads, handlers), `tests/e2e/test_mcp_e2e.py` (SDK client over stdio, raw JSON-RPC smoke), `tests/test_dependency_licenses.py` (the `mcp` SDK's licence audit), `tests/gateway/cli/test_readme_consistency.py` (both READMEs document the server)

## Background

ROADMAP M1 (v0.3.0): expose Penyaku to agent hosts. The competitive research (事项 202) found MCP to be the industry-standard agent surface, but every competing MCP signing product is bound to a cloud subscription; a local, offline MCP server with a human-approval step for signing is the open position. The task: a `penyaku mcp` subcommand serving the official MCP Python SDK over stdio, tools mirroring the CLI verbs, structured JSON results, and a first human-approval gate for signing (the ROADMAP's existing decision point: Dev proposes, PM reviews, owner decides).

## Decision

### Surface: four tools, one to one with the CLI verbs

`penyaku mcp` serves `sign`, `convert`, `generate` and `preview` — the names and the arguments mirror the CLI (`input`, `output`, `page`, `x`, `y`, `width`, `height`, `image`, `pkcs12`, `password_file`, …). Results are the same JSON documents the CLI prints with `--json` (same field names), plus a `tool` field instead of `command`; failures add a `hint` to `code`/`category`/`message` and are returned as `isError` results — never a traceback. `preview` additionally returns the composite picture as an image content block, so the human sees it in the host UI, not just as a path.

Why not new, MCP-shaped tool names: the CLI is the contract this product documents and tests; a one-to-one mirror keeps one mental model, lets the MCP layer reuse the CLI's argument translation (`run_*`, `prepare_sign`) unchanged, and keeps every CLI guarantee (coordinate contract, defaults, validation) true for tools for free.

### Architecture: the SDK stays at the edge

The `mcp` SDK is a third-party import, and the architecture rules forbid third-party imports in `gateway/`. The split therefore follows the existing seams:

- `gateway/mcp/` is pure Python: `gate.py` (tokens), `payloads.py` (JSON envelopes), `handlers.py` (arguments → CLI command runners → `ToolOutcome`), `server.py` (composition entry, `run()` duck-typed).
- `infrastructure/impl/mcp/adapter.py` owns the SDK: tool declarations (type hints are the input schemas), the JSON/image content blocks, the stdio transport. Handlers arrive injected, so infrastructure never imports the gateway.
- `composition.py` wires them (`build_mcp_server`); the SDK import is lazy, so the other CLI commands never pay for it.

### The human-approval gate, first version

Signing through MCP defaults to two steps: **nothing with a visible placement signs in a single call.**

1. `preview` renders the composite picture and mints a one-time confirmation token, bound to: the signer (`name`, default `""`), the SHA-256 of the document and of the signature picture **as previewed** (content, not path: moving a file is fine, changing it is not), and the placement. Default TTL 15 minutes (`PENYAKU_MCP_TOKEN_TTL_SECONDS`), at most 128 tokens pending (oldest evicted), in-process memory only.
2. The human looks at the composite (the host UI shows the returned image block) and approves.
3. `sign` repeats the exact arguments plus `confirm_token`. The gate re-hashes the actual files at sign time and compares the whole binding. Any difference: `CONFIRMATION_MISMATCH` — the token stays valid for what was actually approved (a wrong retry is not a spent approval). Unknown/expired/used token: `CONFIRMATION_TOKEN_INVALID`. No token: `CONFIRMATION_REQUIRED`. The first sign attempt that validates consumes the token, even if signing then fails.

Tokens are per signer: a `sign` call's `name` must equal the `preview` call's `name`, so two parallel jobs cannot spend each other's approvals.

**Scope of v1:** invisible certificate signatures (`invisible: true`, nothing drawn) are **not** gated. Rationale: the ROADMAP defines the gate as "preview 确认落点" (a human confirms a placement); an invisible signature has no placement to look at, and minting tokens for a purely metadata "preview" would create a step an agent completes by itself — security theatre. The M2 trust layer (timestamp, audit narrative) is the natural place to design an approval step for invisible signing.

### Why tokens are in-process memory

No disk, no database, no cross-process state in v0.3.0: a server restart invalidates outstanding tokens (the agent re-previews — cheap and safe), and there is no second place where approvals could leak. The gate protects exactly the lifetime of one MCP session, which is the lifetime of one agent's signing job.

## Alternatives

| Approach | Assessment |
|---|---|
| Streamable HTTP transport | stdio is what local hosts (Claude Desktop, Claude Code) launch; HTTP adds a port, an attack surface and nothing the use case needs → v2 if a remote use case appears |
| Low-level `mcp.server.Server` with hand-written schemas | more control, but the high-level `MCPServer` already derives schemas from type hints and runs the stdio loop; hand-written JSON Schema would drift from the CLI options → no |
| Tool named `sign_and_preview` that does both steps in one call | defeats the gate: the human never sees the composite before the signature exists → no |
| Minting the token on a `sign` call without a token (server returns it for the retry) | the agent completes both steps itself; no human in the loop → no |
| Gating invisible signatures with a metadata-only confirmation | nothing to look at; the agent can self-confirm → documented as out of scope for v1 (above) |

## Consequences

- New runtime dependency: `mcp` 2.4.0 (MIT) with its closure (pydantic, anyio, httpx2, starlette, uvicorn, opentelemetry-api, jsonschema, … — all MIT/Apache-2.0/BSD/PSF, registered in THIRD_PARTY_LICENSES.md; the licence audit test now also records the platform-conditional `pywin32` and `httpx2-jsfetch`).
- The CLI gains a `mcp` subcommand (`--help` documents tools, gate and exit codes); no existing command's behaviour or output changes — `sign`'s argument translation is shared through the extracted `prepare_sign`, `run_sign` behaves exactly as before.
- `make verify` covers the server: unit tests for the gate and payloads, in-process handler tests, an end-to-end test driving the real `penyaku mcp` process with the official SDK client (convert → generate → preview → sign), and a scripted raw JSON-RPC client that handshakes and calls a tool without the SDK.
- Both READMEs document the server (the consistency test enforces the English/Chinese mirror), and this ADR is the design record the M1 review can cite when the gate model goes to the owner.
