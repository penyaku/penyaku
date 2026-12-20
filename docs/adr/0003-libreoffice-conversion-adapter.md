# ADR 0003: LibreOffice conversion adapter

- Status: adopted (2026-12-20)

## Decision

- The `conversion` bounded context defines only the port `DocumentConversionClient.convert_to_pdf(request, timeout) -> page_count`; the only implementation in v1 is `LibreOfficeDocumentConversionClient`, injected by `composition.py`; the use case tests use a spy double.
- Command line: `soffice --headless --norestore -env:UserInstallation=file://<tmp>/profile --convert-to pdf --outdir <tmp> <copy-of-input>`.
  - **Own temporary directory**: the input is first copied into a temporary directory (keeping its name and extension), the output is produced inside that temporary directory too and moved atomically to the target path after validation; no intermediate files are left in the user's directories, and concurrent runs cannot collide on equally named outputs.
  - **Own user profile**: `-env:UserInstallation=file://<tmp>/profile` (`Path.as_uri()` takes care of the URI encoding) avoids sharing a profile with a LibreOffice instance the user is running, which could hang or pop up a dialog.
  - **Timeout**: `subprocess.Popen(..., start_new_session=True)` makes soffice the leader of its own process group/session; on timeout `os.killpg(pid, SIGKILL)` kills the whole group (including child processes such as `oosplash`), and then `wait()` reaps it.
- Output validation: the file exists, is not empty, starts with `%PDF-`, is parseable by pypdf and yields a page count; if any of these fails, the error is reported as `CONVERSION_FAILED`.
- Where the executable comes from: `--soffice` > `PENYAKU_SOFFICE` > autodetection (`soffice`, `libreoffice` on PATH, macOS `/Applications/LibreOffice.app/Contents/MacOS/soffice`, Windows `C:\Program Files\LibreOffice\program\soffice.exe`). An explicitly given path that does not exist or is not executable is an error; there is no silent fallback to autodetection (otherwise the user would believe the requested version is in use). Nothing found → `CONVERSION_ENGINE_NOT_FOUND` (exit code 4).
- The supported formats are decided by the domain's `DocumentFormat` (`.docx .xlsx .pptx .doc .xls .ppt`, case-insensitive); the adapter does not care about the extension.

## Alternatives

- Calling the UNO API in-process: complex, needs LibreOffice's Python environment and binds us to its Python version → no.
- Other conversion engines (for example pure Python docx→pdf libraries): poor fidelity, and they do not cover the legacy formats → no.

## Known limitations

- The fidelity depends entirely on the LibreOffice version and fonts on the user's machine; the legacy formats `.doc/.xls/.ppt` in particular.
- v1 converts one file per run: no batch mode, no progress.
- LibreOffice takes about 1–2 s to start cold; concurrent conversions with their own profiles do not block each other (e2e verifies that two processes succeed at the same time).
