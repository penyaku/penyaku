# ADR 0001: Language and stack (Python 3.12 + uv + PyHanko/pypdf/Pillow)

- Status: adopted (2026-12-20)
- Decision maker: [NUC]PSN-Developer (the coordinator chose the stack and verified it with a spike; this ADR records the outcome that was implemented)

## Background

Penyaku is the local command-line core of an e-signature product: it signs PDFs, converts Office documents to PDF and generates signature pictures. It is called by the GUI as a subprocess and has to be offline, reproducible, permissively licensed and easy to distribute on Linux/macOS/Windows.

## Decision

- **Python 3.12**, with `uv` managing dependencies and the virtual environment (`pyproject.toml` + `uv.lock` + `.python-version`), hatchling as the build backend, and the console script `penyaku = "penyaku.gateway.cli.main:main"`.
  - This differs slightly from the task brief, which says `penyaku.cli.main:main`: the entry module lives in `gateway/cli/main.py` to match the clean architecture layering (the CLI is a gateway). The command name, package name, project name and version are unchanged.
- Direct runtime dependencies: `pyhanko 0.38.x` (signing), `pypdf 6.x` (reading), `pillow 12.x` (images), `fonttools 4.x` (font cmap). The command line is parsed with the standard library's `argparse`.
- Development dependencies: `pytest`, `cryptography` (fixture certificates), `openpyxl`/`python-docx`/`python-pptx` (only to generate the fixtures; the generated files are committed).
- Reproducibility: `uv.lock` is committed; `make verify` = `uv sync --locked` + `uv run pytest` + `uv build`.

## Alternatives compared

| Option | Signing capability | Distribution | Licence | Verdict |
|---|---|---|---|---|
| **Python + PyHanko** | native PKCS#7 detached / PAdES, incremental update, visible appearance, multiple signatures; MIT | a single wheel, ~16 MB (mostly fonts), no system dependencies (convert needs LibreOffice on the machine) | permissive along the whole chain (the `certifi` exception, see ADR 0005) | **adopted** |
| Node.js (@signpdf / pdf-lib) | the CMS has to be assembled by hand (node-forge); PAdES, multiple signatures and the appearance are hand-made; fragmented ecosystem | needs the Node runtime | mostly MIT | too many signing details, high risk |
| Go (unidoc/unipdf) | commercial licence | the simplest binary distribution | **AGPL / commercial** | excluded (licence) |
| Java (iText / PDFBox) | mature | needs a JVM | iText AGPL/commercial; PDFBox Apache-2.0 but needs a JVM | runtime too heavy; inconvenient for the GUI to distribute as a subprocess |
| Python + PyMuPDF / pikepdf | partial signing/reading possible | large wheels | PyMuPDF **AGPL**, pikepdf **MPL** | excluded (licence) |

## Consequences

- The GUI only has to call the `penyaku` executable; the Python runtime is distributed with the wheel's virtual environment.
- `convert` depends on the LibreOffice on the user's machine; that is an external dependency unrelated to the choice of language, isolated behind a port (ADR 0003).
- The transitive dependency `certifi` of `pyhanko` is MPL-2.0, the only place where this stack conflicts with the "zero copyleft" goal; see ADR 0005. The owner has confirmed accepting this one exception (2026-12-20).
