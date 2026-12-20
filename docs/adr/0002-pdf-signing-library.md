# ADR 0002: PDF signing library (PyHanko) and signing policy

- Status: adopted (2026-12-20)

## Decision

- **PyHanko 0.38.x** (MIT) is the only PDF signing implementation: `IncrementalPdfFileWriter` + `PdfSigner`.
- The default subfilter is **`adbe.pkcs7.detached`** (`SigSeedSubFilter.ADOBE_PKCS7_DETACHED`, set explicitly); `--pades` switches to `ETSI.CAdES.detached` (PAdES B-B level, no TSA, no DSS/VRI). Both are verified as `Signature is Valid` by poppler's `pdfsig`.
- **Incremental saving**: every output = the original bytes of the input + one incremental update (`IncrementalPdfFileWriter.write` copies the original data first and then writes the new objects); the existing signatures stay valid and the input file is not modified.
- The output is written atomically: temporary file + `os.replace`, nothing half-written is left behind on failure; the output must not be the input.
- **The visible appearance is implemented ourselves**: PyHanko's stamp style does not handle the page `/Rotate` and would turn the appearance by 90° along with the page. `infrastructure/.../signature_appearance.py` uses a small class `SignatureImageStampStyle` that satisfies PyHanko's `BaseStampStyle` protocol (`create_stamp`); its `SignatureImageStamp.as_form_xobject()` gives the form a `/Matrix` that maps the "picture upright" form space to the visual rectangle (the formula is in `docs/architecture.md` §8). poppler handles the `/Matrix` of an annotation appearance correctly, and the `pdftoppm` pixel check passes.
- **Image signing** (no digital signature): the same appearance form is attached to a `/Subtype /Stamp` annotation with `writer.register_annotation`; the page `/Contents` is not touched, the same mechanism as the appearance of a visible certificate signature.
- **Credentials are not loaded with PyHanko's `SimpleSigner.load/load_pkcs12`**: they swallow exceptions, return `None` and log, which makes "no passphrase given" indistinguishable from "wrong passphrase". `CertificateLoader` validates first with `cryptography` (an encrypted PEM private key without a passphrase → `TypeError`; a wrong passphrase → `ValueError`; both PKCS#12 failures are `ValueError`, told apart by the message "cannot be deserialised" versus "wrong password"), checks that the private key matches the certificate's public key, and then hands the verified material to PyHanko's public interfaces (`SimpleSigner.load_pkcs12_data`, the data loaders of `pyhanko.keys` + `SimpleCertificateStore`).
- The signature field name is taken automatically as `Signature<N>` (scanning the existing `/AcroForm /Fields`), so the same file can be signed repeatedly.
- Encrypted PDFs: pypdf detects `is_encrypted` → `ENCRYPTED_PDF_UNSUPPORTED`; the signing flow is never entered.

## Explicitly excluded

| Library | Licence | Reason for exclusion |
|---|---|---|
| PyMuPDF | AGPL-3.0 | copyleft |
| iText (Java/.NET) | AGPL / commercial | copyleft or commercial |
| pikepdf (qpdf) | MPL-2.0 | copyleft (explicitly excluded by the task brief) |
| endesive | MIT | the alternative; the coordinator had already spiked PyHanko, whose functional coverage is more complete (appearance, multiple signatures, PAdES, field management) |

## Consequences

- Independent verification: poppler `pdfsig` shows both signatures as `Signature is Valid` (the self-signed test root CA shows `Certificate issuer isn't Trusted`, as expected); `openssl cms -verify` succeeds on the content assembled from the ByteRange.
- PyHanko's internal module layout changes between versions (0.38 split the signers into a subpackage); the adapter confines the version-specific imports to three places: `pdf_signer.py`, `certificate_loader.py` and `signature_appearance.py`.
