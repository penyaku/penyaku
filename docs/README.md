# Penyaku documentation

Start here if you are new; everything below is written against the current `feat/mcp-server` tree (v0.3.0, unreleased).

## Tutorials (read in this order)

| Tutorial | What you will be able to do |
|---|---|
| [Getting started](tutorials/getting-started.md) | install from source, read `--help`, produce your first signed PDF in five minutes |
| [Signing PDFs](tutorials/signing.md) | every way to call `penyaku sign`: image, PKCS#12, cert + key, passphrases, PAdES, stacking, JSON |
| [Converting documents](tutorials/converting.md) | `penyaku convert` for Office formats, LibreOffice discovery, failure cases |
| [Generating artwork](tutorials/generating-artwork.md) | `penyaku generate`: styles, seeds, sizes, colours, fonts |
| [Previewing a placement](tutorials/previewing-placement.md) | `penyaku preview` composites, the interactive `--ui`, the headless agent recipe |
| [Running the MCP server](tutorials/mcp-server.md) | `penyaku mcp` in Claude Code / Claude Desktop, tools, the approval gate |
| [Scripting and CI](tutorials/scripting-and-ci.md) | exit codes, the `--json` envelope, automation recipes |
| [Troubleshooting and FAQ](tutorials/troubleshooting.md) | every common failure: symptom → cause → next command |

## Design and architecture

- [Architecture overview](architecture.md) — layering and bounded contexts.
- Decision records in [docs/adr/](adr/):
  - [ADR 0001 — language and stack](adr/0001-language-and-stack.md)
  - [ADR 0002 — PDF signing library](adr/0002-pdf-signing-library.md)
  - [ADR 0003 — LibreOffice conversion adapter](adr/0003-libreoffice-conversion-adapter.md)
  - [ADR 0004 — coordinate system](adr/0004-coordinate-system.md)
  - [ADR 0005 — dependency licences](adr/0005-dependency-licenses.md)
  - [ADR 0006 — signature artwork generation](adr/0006-signature-artwork-generation.md)
  - [ADR 0007 — bundled fonts and licences](adr/0007-fonts-and-licenses.md)
  - [ADR 0008 — PDF page rendering](adr/0008-pdf-page-rendering.md)
  - [ADR 0009 — pyhanko xref compat](adr/0009-pyhanko-xref-compat.md)
  - [ADR 0010 — MCP server with a human-approval gate](adr/0010-mcp-server.md)
  - [ADR 0011 — signature image resolution: effective ppi, resampling cap, warnings](adr/0011-image-resolution.md)

## Conventions used in the tutorials

- All commands are run from the repository root with `uv run penyaku …`; installation is covered in [Getting started](tutorials/getting-started.md).
- Terminal blocks marked `console` show real output captured at a terminal width of 80 columns. Where an output was shortened, the elision is marked in the block itself. Help (`--help`) blocks are byte-compared against the CLI by `tests/gateway/cli/test_tutorial_consistency.py`.
- Absolute paths in captured output differ on your machine; only the shape matters.
