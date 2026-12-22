# Changelog

All notable changes to Penyaku are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are
published to [PyPI](https://pypi.org/project/penyaku/).

## [Unreleased]

## [0.4.1] - 2026-12-22

Documentation-only release.

### Changed

- Quick-start examples in the top-level help and both READMEs place a
  160×120 pt signature rectangle (`--width 160 --height 120`): the same 4:3
  aspect ratio as the artwork that `penyaku generate` produces by default
  (600×450 px at 270 ppi), so a first run of `penyaku preview` no longer
  prints a stretched-image warning.

### Added

- The getting-started tutorial explains the effective-resolution warning and
  shows three example placements at different rectangle sizes.

## [0.4.0] - 2026-12-22

### Added

- `penyaku sign --json` and `penyaku preview --json` now report the signature
  image's effective resolution: `imageSizePx`, `imagePpi` and
  `imageWarnings`. An effective ppi below 72 produces a warning; a mismatch
  of 2% or more between the image's aspect ratio and the placement
  rectangle's warns that the image will be stretched. Both commands emit the
  same warnings for the same inputs.

### Changed

- Signature images above 600 ppi are resampled with Lanczos before embedding
  (`--max-ppi` sets the cap; `--max-ppi 0` disables resampling). Values above
  600 are no longer clamped to 600. Palette-mode (P) images are converted to
  RGBA before resampling, so downscaled palette images keep correct colors.
- DPI metadata embedded in the image file is still ignored: placement size
  in points is what defines the embedded resolution.

### Fixed

- A decompression-bomb PDF or image (Pillow's `DecompressionBombError`) now
  fails with a clear CLI error instead of an internal traceback.

## [0.3.0] - 2026-12-21

### Added

- `penyaku mcp` runs the official Model Context Protocol server on stdio,
  exposing the four tools `sign`, `convert`, `generate` and `preview`.
  Signing a visible placement is gated behind human approval:
  `preview` mints a one-time confirmation token bound to the signer, the
  document/image SHA-256 and the exact placement; the token expires after
  900 seconds.
- Eight English tutorials under `docs/tutorials/` (getting started,
  signing, converting, generating artwork, previewing, the MCP server,
  scripting and CI, troubleshooting) plus a `docs/README.md` index, and a
  test that keeps the help blocks in sync with the CLI.

### Changed

- Every help screen is rewritten for agent-first clarity: a quick start with
  copy-and-run examples at the top, runnable examples per command, the JSON
  keys each command returns, and usage errors that point back to
  `penyaku --help`. The top-level help stays under 45 lines, sub-command
  help under 90.
- Better error feedback: `PASSPHRASE_MISSING` is reported as a signing
  failure when `--password-env` is unset or empty, a missing `--out-dir`
  hints at creating the directory first, credential errors are split from
  generic signing errors, and the preview server's host binding problems
  say which address failed.
- The exit-code table in the scripting-and-ci tutorial matches the CLI:
  the four `INVALID_*` codes exit 2, and `PREVIEW_CANCELLED` exits 130.
- README improvements: PyPI version badge, absolute links, "John Smith"
  examples, and matching `urls`/`classifiers` in `pyproject.toml`.

## [0.2.0] - 2026-12-21

First release published on PyPI.

### Added

- `penyaku preview` shows page `--page` of a PDF with the signature image in
  the placement rectangle: a composite PNG, or with `--ui` a local web page
  where you drag, resize and fine-tune the rectangle before signing. Adds
  the `pypdfium2` dependency for PDF rendering.
- A release pipeline with PyPI trusted publishing (wheel + sdist, no stored
  tokens).

### Fixed

- PDFs produced by Pillow (without a full cross-reference table) are accepted
  for signing again via a pyhanko xref compatibility shim
  ([ADR 0009](docs/adr/)).

### Changed

- The `--ui` page is easier to use: free resizing, a larger 24×24 drag
  handle, numeric editing in the toolbar, and keyboard nudging.
- Documentation is fully in English (`docs/architecture.md`,
  [ADRs 0001–0007](docs/adr/)), with the Chinese summary kept as
  `README_ZH.md`. The project is renamed Penyaku; the old Penkami name is
  deprecated.

## [0.1.0] - 2026-12-20

Not published to PyPI; this version exists only as a source tag.

### Added

- `penyaku sign` (PDF signing with an image, a certificate, or both, built on
  PyHanko), `penyaku convert` (Office documents to PDF via LibreOffice) and
  `penyaku generate` (signature artwork from a name).
