# Signing PDFs

Goal: master `penyaku sign` — the three ways to sign, the three passphrase sources, metadata, PAdES, stacking signatures, and the JSON output. Every command below was run against the repository's test fixtures on the current `feat/mcp-server` tree.

Setup (from [Getting started](getting-started.md)):

```console
$ mkdir -p /tmp/penyaku-tour && cd /tmp/penyaku-tour
$ cp <repo>/tests/fixtures/pdf/three-pages-a4.pdf contract.pdf
$ cp <repo>/tests/fixtures/images/signature-transparent.png sig.png
$ cp <repo>/tests/fixtures/certificates/test-signer-a.p12 signer-a.p12
$ cp <repo>/tests/fixtures/certificates/test-signer-a.crt.pem signer-a.crt.pem
$ cp <repo>/tests/fixtures/certificates/test-signer-a.key.pem signer-a.key.pem
$ cp <repo>/tests/fixtures/certificates/test-signer-a.enc.key.pem signer-a-enc.key.pem
$ printf 'test-only-passphrase\n' > pass.txt
```

The test certificates ship with the repo; the PKCS#12 and the encrypted key use the passphrase `test-only-passphrase` (one per line in `pass.txt`). They are **test-only**: never use them for real documents.

## The three ways to sign

At least one of the three must be given; `--image` may be combined with credentials:

1. **Image signature** — `--image PATH` plus the five placement options `--page --x --y --width --height` (all five or none): the picture is drawn on the page. No cryptographic signature.
2. **Invisible certificate signature** — `--invisible`: cryptographic, nothing drawn. Excludes `--image` and the placement options.
3. **Certificate credentials** — `--pkcs12 PATH` (one file with certificate + key), or `--cert PATH` together with `--key PATH` (PEM, leaf first). On its own this is a cryptographic signature with nothing drawn; with `--image` the picture is drawn **and** signed.

The full contract is in the help:

```console
$ penyaku sign --help
usage: penyaku sign [-h] [--json] [-o PATH] [--page N] [--x PT] [--y PT]
                    [--width PT] [--height PT] [--image PATH] [--max-ppi N]
                    [--invisible] [--pkcs12 PATH] [--cert PATH] [--key PATH]
                    [--password-file PATH] [--password-env VAR] [--name NAME]
                    [--location LOCATION] [--reason REASON]
                    [--contact-info INFO] [--pades]
                    INPUT

Write a signed copy of INPUT (never modified). Three ways, at least one
(--image may be combined with credentials):
  1. --image PATH with the five placement options (all five or none): the picture is drawn.
  2. --invisible: certificate signature with nothing drawn (excludes --image/placement).
  3. --pkcs12 PATH, or --cert PATH with --key PATH: certificate signature.

positional arguments:
  INPUT                 PDF document to sign

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PDF (default: <INPUT stem>.signed.pdf; not
                        INPUT)
  --name NAME           signer name in the signature dictionary
  --location LOCATION   signing location
  --reason REASON       signing reason
  --contact-info INFO   signer contact info
  --pades               use the PAdES subfilter (default: adbe.pkcs7.detached)

placement:
  the rectangle, required with --image

  --page N              1-based page number
  --x PT                left edge, points from the page's left
  --y PT                top edge, points from the page's top
  --width PT            rectangle width, points (> 0)
  --height PT           rectangle height, points (> 0)
  --image PATH          PNG (alpha supported) or JPEG drawn in the rectangle,
                        stretched to fill
  --max-ppi N           resampling cap in ppi (LANCZOS); 0 = never (default:
                        600)
  --invisible           certificate signature with nothing drawn (excludes
                        --image/placement)

credentials:
  certificate signature: one of two forms

  --pkcs12 PATH         PKCS#12/PFX file: certificate and private key
  --cert PATH           PEM certificate (leaf first, then chain)
  --key PATH            PEM private key (encrypted or not)

passphrase:
  the key's passphrase comes from one of these (exclusive)

  --password-file PATH  read the passphrase from a file ("-" = stdin)
  --password-env VAR    passphrase from environment variable VAR (unset or
                        empty: PASSPHRASE_MISSING)

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

resolution of --image: ppi = pixels / (points / 72) per axis (pHYs/JFIF ignored); above 600 ppi
  an axis is resampled to it ('resampled'; --max-ppi 0 keeps every pixel), below 72 ppi warns
  low-resolution, aspect off >= 2 percent warns stretched (docs/adr/0011).

json (--json) keys: input, output (absolute paths), signatureKind (image/certificate), visible
  (anything drawn?), page, pageCount, imageSizePx, imagePpi, imageWarnings (--image only).

output: atomic incremental update; INPUT never modified. Encrypted PDFs: ENCRYPTED_PDF_UNSUPPORTED.

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --invisible --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --cert me.crt --key me.key --password-env PENYAKU_PASSPHRASE
```

## Way 1: image signature

The placement options follow the [coordinate system](../adr/0004-coordinate-system.md): pages count from 1, the origin is the **top-left of the page as displayed**, units are points (1 pt = 1/72 inch), and `--x/--y` is the rectangle's top-left corner. The image is stretched to fill the rectangle — the aspect ratio is **not** kept.

```console
$ uv run penyaku sign contract.pdf --image sig.png --page 2 --x 60 --y 60 --width 180 --height 60 \
    --name "A. Programmer" --location "Berlin" --reason "Contract signing" --contact-info "a@example.com" \
    -o signed-image.pdf
/tmp/penyaku-tour/signed-image.pdf
image signature on page 2 of 3, 3 pages -> /tmp/penyaku-tour/signed-image.pdf
```

Notes:

- Without `-o/--output` the default name is `<INPUT stem>.signed.pdf` next to the input:

```console
$ cp contract.pdf default-demo.pdf
$ uv run penyaku sign default-demo.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50
/tmp/penyaku-tour/default-demo.signed.pdf
image signature on page 1 of 3, 3 pages -> /tmp/penyaku-tour/default-demo.signed.pdf
```

- The output must not be the input (`OUTPUT_CONFLICTS_WITH_INPUT`, exit 2).
- Encrypted PDFs are rejected (`ENCRYPTED_PDF_UNSUPPORTED`, exit 5); decrypt first — current version does not support signing encrypted PDFs.
- Resolution: what lands in the PDF is your pixels against the rectangle (`ppi = pixels / (points / 72)` per axis; pHYs/JFIF metadata is ignored). Above 600 ppi an axis is resampled down (LANCZOS; `--max-ppi 0` keeps every pixel), below 72 ppi warns low-resolution, an aspect difference of 2 percent or more warns stretched — all exit 0. See [ADR 0011](../adr/0011-image-resolution.md) and the JSON's `imageSizePx`/`imagePpi`/`imageWarnings`.

## Way 2: PKCS#12 alone, or invisible

A `.p12` on its own signs cryptographically with nothing drawn (the status line says "invisible"):

```console
$ uv run penyaku sign contract.pdf --pkcs12 signer-a.p12 --password-file pass.txt -o signed-p12.pdf
/tmp/penyaku-tour/signed-p12.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-p12.pdf
```

`--invisible` says the same thing explicitly and refuses any drawing options:

```console
$ uv run penyaku sign contract.pdf --invisible --pkcs12 signer-a.p12 --password-file pass.txt -o signed-invisible.pdf
/tmp/penyaku-tour/signed-invisible.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-invisible.pdf
```

```console
$ uv run penyaku sign contract.pdf --invisible --image sig.png --page 1 --x 1 --y 1 --width 10 --height 10
penyaku sign: error: --invisible cannot be combined with --image or with the placement options
(run "penyaku sign --help" for usage)
```

## Way 3: certificate + key (PEM)

Leaf certificate first in `--cert`; the key may be encrypted or not:

```console
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a.key.pem -o signed-cert.pdf
/tmp/penyaku-tour/signed-cert.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-cert.pdf
```

## Image + certificate together

`--image` and credentials combine: the picture is drawn where the rectangle says and the certificate signs over it. The status line switches to "visible certificate signature":

```console
$ uv run penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 \
    --pkcs12 signer-a.p12 --password-file pass.txt -o signed-image-cert.pdf
/tmp/penyaku-tour/signed-image-cert.pdf
visible certificate signature on page 1 of 3 -> /tmp/penyaku-tour/signed-image-cert.pdf
```

## The three passphrase sources

The passphrase never appears on the command line. The two options are mutually exclusive; give exactly one, or neither:

1. **`--password-file PATH`** — read it from a file; one trailing newline is removed; `-` reads stdin:

```console
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem --password-file pass.txt -o signed-cert-enc.pdf
/tmp/penyaku-tour/signed-cert-enc.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-cert-enc.pdf

$ printf 'test-only-passphrase\n' | uv run penyaku sign contract.pdf --cert signer-a.crt.pem \
    --key signer-a-enc.key.pem --password-file - -o signed-stdin.pdf
/tmp/penyaku-tour/signed-stdin.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-stdin.pdf
```

2. **`--password-env VAR`** — read it from environment variable `VAR`. An unset or empty variable contributes nothing: an unencrypted key signs without a passphrase, an encrypted one fails with `PASSPHRASE_MISSING` (exit 5) — handy for unencrypted PEM keys that work with or without the variable:

```console
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a.key.pem --password-env TUT_PASS -o out.pdf
/tmp/penyaku-tour/out.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/out.pdf

$ TUT_PASS=test-only-passphrase uv run penyaku sign contract.pdf --cert signer-a.crt.pem \
    --key signer-a-enc.key.pem --password-env TUT_PASS -o signed-cert-env.pdf
/tmp/penyaku-tour/signed-cert-env.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-cert-env.pdf

$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem --password-env TUT_PASS -o out2.pdf
penyaku sign: error: the private key needs a passphrase but stdin is not an interactive terminal; provide the passphrase through a password file or an environment variable instead
```

3. **Terminal prompt** — give neither option and, if the key needs a passphrase and stdin is an interactive terminal, Penyaku prompts with `getpass` (the prompt goes to stderr, the input is not echoed). Without a terminal it fails instead of hanging:

```console
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem -o out.pdf
penyaku sign: error: the private key needs a passphrase but stdin is not an interactive terminal; provide the passphrase through a password file or an environment variable instead
```

A wrong passphrase fails cleanly (exit 5):

```console
$ printf 'wrong-password\n' > badpass.txt
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem --password-file badpass.txt -o out.pdf
penyaku sign: error: wrong passphrase for private key: /tmp/penyaku-tour/signer-a-enc.key.pem
```
(A file that holds no readable key at all says so instead: "private key file contains no readable PEM key: …".)

## PAdES

`--pades` switches the subfilter from `adbe.pkcs7.detached` to `ETSI.CAdES.detached`:

```console
$ uv run penyaku sign contract.pdf --pkcs12 signer-a.p12 --password-file pass.txt --pades -o signed-pades.pdf
/tmp/penyaku-tour/signed-pades.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/signed-pades.pdf
```

## Stacking several signatures

Sign the output again to add more signatures — each pass writes an incremental update, so earlier signatures survive:

```console
$ uv run penyaku sign signed-image.pdf --image sig.png --page 3 --x 400 --y 300 --width 150 --height 50 -o signed-twice.pdf
/tmp/penyaku-tour/signed-twice.pdf
image signature on page 3 of 3, 3 pages -> /tmp/penyaku-tour/signed-twice.pdf
```

## JSON output

`--json` prints exactly one object on stdout (keys: `input`, `output`, `signatureKind` — `image` or `certificate` —, `visible`, `page`, `pageCount`, and with an image `imageSizePx`/`imagePpi`/`imageWarnings` — [ADR 0011](../adr/0011-image-resolution.md)); on success the human status and any image warnings go to stderr:

```console
$ uv run penyaku sign contract.pdf --image sig.png --page 3 --x 100 --y 100 --width 120 --height 40 --json -o signed-json.pdf
{"ok": true, "command": "sign", "input": "/tmp/penyaku-tour/contract.pdf", "output": "/tmp/penyaku-tour/signed-json.pdf", "signatureKind": "image", "visible": true, "page": 3, "pageCount": 3, "imageSizePx": [200, 100], "imagePpi": [120.0, 180.0], "imageWarnings": ["stretched"]}
warning: image is stretched (200x100 px, aspect 2.00, into a 120x40 pt rectangle, aspect 3.00); keep the image's aspect with --width 120 --height 60
```

## Errors you will hit first

- Page 9 of a 3-page document (exit 2):

```console
$ uv run penyaku sign contract.pdf --image sig.png --page 9 --x 10 --y 10 --width 10 --height 10
penyaku sign: error: page 9 does not exist: the document has 3 page(s)
(run "penyaku sign --help" for usage)
```

More failure modes live in [Troubleshooting](troubleshooting.md); the machine-readable view is in [Scripting and CI](scripting-and-ci.md).

## Next steps

- Pick the rectangle interactively: [Previewing a placement](previewing-placement.md).
- Let an agent do all of this: [Running the MCP server](mcp-server.md).
- Current version does not support: signing encrypted PDFs; timestamp-authority (TSA) tokens; visible certificate signatures with a rendered certificate appearance other than `--image`; drawing the placement without an image.
