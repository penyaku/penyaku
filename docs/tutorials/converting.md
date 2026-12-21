# Converting documents

Goal: turn Office documents into PDFs with `penyaku convert`, understand how LibreOffice is found, and know the failure modes. All commands were run against the repository's test fixtures on the current `feat/mcp-server` tree.

Setup (from [Getting started](getting-started.md)):

```console
$ mkdir -p /tmp/penyaku-tour && cd /tmp/penyaku-tour
$ for ext in docx xlsx pptx doc xls ppt; do cp <repo>/tests/fixtures/office/hello.$ext .; done
```

## What is supported

`.docx`, `.xlsx`, `.pptx`, and the legacy `.doc`, `.xls`, `.ppt` — case-insensitive. Anything else is rejected before LibreOffice is even started:

```console
$ penyaku convert --help
usage: penyaku convert [-h] [--json] [-o PATH] [--soffice PATH]
                       [--timeout SECONDS]
                       INPUT

Write INPUT converted to PDF (INPUT itself is never modified). Supported: .docx .xlsx .pptx .doc .xls .ppt (case-insensitive).

positional arguments:
  INPUT                 Office document: .docx .xlsx .pptx .doc .xls .ppt

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PDF (default: <INPUT stem>.pdf next to INPUT)
  --soffice PATH        LibreOffice executable (default: $PENYAKU_SOFFICE,
                        then soffice/libreoffice on PATH and the usual
                        installation locations)
  --timeout SECONDS     seconds to tolerate LibreOffice before killing it (>
                        0; default: 120.0)

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

json (--json) keys: input, output (absolute paths), pages (page count of the PDF).

exit codes:
  0  success
  2  usage error (bad option combination, unsupported format, page or placement out of range,
     output equals the input or the signature image, invalid scale or timeout)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (encrypted or corrupt PDF, invalid image, credentials or
     passphrase problem, page rendering, preview server or timeout)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku convert report.docx
  penyaku convert report.docx -o report-copy.pdf
  penyaku convert report.docx --timeout 300 --json
```

Current version does not support: `.odt`/`.ods`/`.odp`, `.rtf`, `.csv`, HTML, images-as-documents, batch conversion of several inputs in one call, and password-protected Office files.

## Basic conversion

```console
$ uv run penyaku convert hello.docx
/tmp/penyaku-tour/hello.pdf
converted /tmp/penyaku-tour/hello.docx -> /tmp/penyaku-tour/hello.pdf (1 page)
```

The output defaults to `<INPUT stem>.pdf` next to the input; `-o/--output` moves it (the parent directory must exist):

```console
$ uv run penyaku convert hello.xlsx -o out-xlsx.pdf
/tmp/penyaku-tour/out-xlsx.pdf
converted /tmp/penyaku-tour/hello.xlsx -> /tmp/penyaku-tour/out-xlsx.pdf (1 page)
```

The legacy formats go through the same path:

```console
$ uv run penyaku convert hello.doc -o out-doc.pdf
/tmp/penyaku-tour/out-doc.pdf
converted /tmp/penyaku-tour/hello.doc -> /tmp/penyaku-tour/out-doc.pdf (1 page)

$ uv run penyaku convert hello.xls -o out-xls.pdf
/tmp/penyaku-tour/out-xls.pdf
converted /tmp/penyaku-tour/hello.xls -> /tmp/penyaku-tour/out-xls.pdf (1 page)

$ uv run penyaku convert hello.ppt -o out-ppt.pdf
/tmp/penyaku-tour/out-ppt.pdf
converted /tmp/penyaku-tour/hello.ppt -> /tmp/penyaku-tour/out-ppt.pdf (1 page)
```

With `--json` the stdout line becomes one object with the keys `input`, `output`, `pages`:

```console
$ uv run penyaku convert hello.pptx --timeout 300 --json -o out-pptx.pdf
{"ok": true, "command": "convert", "input": "/tmp/penyaku-tour/hello.pptx", "output": "/tmp/penyaku-tour/out-pptx.pdf", "pages": 1}
```

## How LibreOffice is found

`convert` shells out to a local LibreOffice (`soffice`); nothing is uploaded. The lookup order:

1. `--soffice PATH` on the command line,
2. the `PENYAKU_SOFFICE` environment variable,
3. autodetection: `soffice`/`libreoffice` on `PATH`, plus the usual installation locations (`/Applications/LibreOffice.app/Contents/MacOS/soffice` on macOS, `C:\Program Files\LibreOffice\program\soffice.exe` on Windows).

Point it at a specific binary:

```console
$ uv run penyaku convert hello.docx --soffice /usr/bin/soffice -o via-flag.pdf
/tmp/penyaku-tour/via-flag.pdf
converted /tmp/penyaku-tour/hello.docx -> /tmp/penyaku-tour/via-flag.pdf (1 page)

$ PENYAKU_SOFFICE=/usr/bin/soffice uv run penyaku convert hello.docx -o via-env.pdf
/tmp/penyaku-tour/via-env.pdf
converted /tmp/penyaku-tour/hello.docx -> /tmp/penyaku-tour/via-env.pdf (1 page)
```

A wrong path fails with `CONVERSION_ENGINE_NOT_FOUND`, exit 4:

```console
$ uv run penyaku convert hello.docx --soffice /nonexistent/soffice
penyaku convert: error: LibreOffice executable not found or not executable: /nonexistent/soffice
```

Each conversion runs `soffice --headless --norestore --convert-to pdf` in its own temporary directory with its own user profile, so concurrent conversions do not interfere and nothing is left behind in your LibreOffice settings.

## Timeouts

`--timeout SECONDS` (default 120, must be > 0) tolerates LibreOffice before its whole process group is killed:

```console
$ uv run penyaku convert hello.docx --timeout 300 -o patient.pdf
/tmp/penyaku-tour/patient.pdf
converted /tmp/penyaku-tour/hello.docx -> /tmp/penyaku-tour/patient.pdf (1 page)
```

An expired timeout is `CONVERSION_TIMEOUT`, exit 4 (real run, `--timeout 0.3` on the legacy `.ppt` sample):

```console
$ uv run penyaku convert legacy.ppt --timeout 0.3 --json
{"ok": false, "command": "convert", "error": {"code": "CONVERSION_TIMEOUT", "category": "conversion", "message": "LibreOffice did not convert legacy.ppt within 0.3 s"}}
```

`--timeout 0` is rejected (`INVALID_TIMEOUT`, exit 2).

## Failure modes at a glance

| Symptom (stderr) | Exit | Cause | Next step |
|---|---|---|---|
| `unsupported input format '.txt' (supported: .docx, …)` | 2 | the extension is not an Office format | convert or export to a supported format first |
| `input document not found: …` | 3 | the path does not exist | check the path; the lookup is case-sensitive on case-sensitive filesystems |
| `cannot create output file (No such file or directory): …` | 3 | the `-o` parent directory is missing | `mkdir -p` it first |
| `LibreOffice executable not found or not executable: …` | 4 | `--soffice`/`PENYAKU_SOFFICE` wrong, or LibreOffice not installed | install LibreOffice or fix the path |
| `LibreOffice did not convert … within N s` | 4 | the document took too long | raise `--timeout` |
| `conversion failed: …` (with the tail of LibreOffice's stderr) | 4 | LibreOffice choked on the file | open the document in LibreOffice once; save as a newer format |

The first row, real output:

```console
$ printf 'just text\n' > notes.txt
$ uv run penyaku convert notes.txt
penyaku convert: error: unsupported input format '.txt' (supported: .docx, .xlsx, .pptx, .doc, .xls, .ppt): /tmp/penyaku-tour/notes.txt
(run "penyaku convert --help" for usage)
```

The full exit-code table and JSON envelope: [Scripting and CI](scripting-and-ci.md).

## Next steps

- Sign the produced PDF: [Signing PDFs](signing.md).
- Check where a signature would land on the converted PDF: [Previewing a placement](previewing-placement.md).
