"""Generate the committed test fixtures under ``tests/fixtures``.

Run from the project root: ``uv run python scripts/make_fixtures.py``.

Everything produced here is a TEST ONLY artefact: the private keys and the
passphrase ``test-only-passphrase`` are public and must never be used to
protect anything real. Legacy Office formats (``.doc``/``.xls``/``.ppt``)
are produced by converting the modern ones with LibreOffice.
"""

import datetime
import shutil
import subprocess
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw
from pptx import Presentation
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    RectangleObject,
)

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"

# TEST ONLY passphrase, shared by every encrypted fixture below.
TEST_PASSPHRASE = b"test-only-passphrase"
TEST_PDF_PASSWORD = "test-only-pdf-password"

A4 = (595, 842)
DOC_ID_PURPOSE = x509.ObjectIdentifier("1.3.6.1.5.5.7.3.36")  # id-kp-documentSigning


# --- certificates -----------------------------------------------------------


def _key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _cert(subject, issuer_name, issuer_key, subject_key, *, ca, issuer_keyid=None):
    now = datetime.datetime.now(datetime.timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer_name)
        .public_key(subject_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(subject_key.public_key()),
            critical=False,
        )
    )
    if not ca:
        builder = builder.add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        ).add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION, DOC_ID_PURPOSE]),
            critical=False,
        )
    if issuer_keyid is not None:
        builder = builder.add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_keyid.public_key()),
            critical=False,
        )
    return builder.sign(issuer_key, hashes.SHA256())


def _pem_key(key, encrypted: bool) -> bytes:
    protection = (
        serialization.BestAvailableEncryption(TEST_PASSPHRASE) if encrypted else serialization.NoEncryption()
    )
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        protection,
    )


def make_certificates() -> None:
    out = FIXTURES / "certificates"
    out.mkdir(parents=True, exist_ok=True)
    root_key = _key()
    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Core CLI TEST ONLY Root CA")])
    root = _cert(root_name, root_name, root_key, root_key, ca=True)
    root_pem = root.public_bytes(serialization.Encoding.PEM)
    (out / "test-root-ca.crt.pem").write_bytes(root_pem)

    for label in ("a", "b"):
        key = _key()
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Core CLI TEST ONLY Signer {label.upper()}")])
        leaf = _cert(name, root_name, root_key, key, ca=False, issuer_keyid=root_key)
        stem = out / f"test-signer-{label}"
        stem.with_suffix(".crt.pem").write_bytes(
            leaf.public_bytes(serialization.Encoding.PEM) + root_pem
        )
        stem.with_suffix(".key.pem").write_bytes(_pem_key(key, encrypted=False))
        stem.with_suffix(".enc.key.pem").write_bytes(_pem_key(key, encrypted=True))
        stem.with_suffix(".p12").write_bytes(
            pkcs12.serialize_key_and_certificates(
                f"test-signer-{label}".encode(),
                key,
                leaf,
                [root],
                serialization.BestAvailableEncryption(TEST_PASSPHRASE),
            )
        )
    (out / "not-a-certificate.pem").write_bytes(b"TEST ONLY: this is not a certificate\n")


# --- images -----------------------------------------------------------------

IMAGE_SIZE = (200, 100)
GREEN = (0, 200, 0)
BLUE = (0, 0, 220)
# Opaque centre of the transparent PNG, in image pixels.
TRANSPARENT_OPAQUE_BOX = (40, 20, 160, 80)


def make_images() -> None:
    out = FIXTURES / "images"
    out.mkdir(parents=True, exist_ok=True)

    transparent = Image.new("RGBA", IMAGE_SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(transparent).rectangle(
        TRANSPARENT_OPAQUE_BOX, fill=GREEN + (255,)
    )
    transparent.save(out / "signature-transparent.png")

    top_bottom = Image.new("RGB", IMAGE_SIZE, BLUE)
    ImageDraw.Draw(top_bottom).rectangle((0, 50, 199, 99), fill=GREEN)
    top_bottom.save(out / "signature-top-bottom.png")

    Image.new("RGB", IMAGE_SIZE, (220, 0, 0)).save(out / "signature-red.jpg", quality=90)
    (out / "broken.png").write_bytes(b"TEST ONLY: not a PNG image\n")


# --- PDFs -------------------------------------------------------------------


def _text_page(writer: PdfWriter, text: str) -> object:
    page = writer.add_blank_page(width=A4[0], height=A4[1])
    content = DecodedStreamObject()
    content.set_data(
        b"BT /F1 24 Tf 72 750 Td (" + text.encode("ascii") + b") Tj ET"
    )
    page.replace_contents(content)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Helvetica"),
                        }
                    )
                }
            )
        }
    )
    return page


def make_pdfs() -> None:
    out = FIXTURES / "pdf"
    out.mkdir(parents=True, exist_ok=True)

    writer = PdfWriter()
    for number in range(1, 4):
        _text_page(writer, f"Hello page {number}")
    writer.write(out / "three-pages-a4.pdf")

    # /Rotate and /MediaBox set on the /Pages node: both pages inherit them.
    writer = PdfWriter()
    for number in (1, 2):
        _text_page(writer, f"Rotated page {number}")
    pages_node = writer._root_object[NameObject("/Pages")]
    pages_node[NameObject("/Rotate")] = NumberObject(270)
    writer.write(out / "rotated-270-inherited.pdf")

    # CropBox with a non-zero origin (MediaBox stays [0 0 595 842]).
    writer = PdfWriter()
    _text_page(writer, "CropBox offset page")
    writer.pages[0][NameObject("/CropBox")] = RectangleObject([100, 200, 500, 700])
    writer.write(out / "cropbox-offset.pdf")

    # Rotation and CropBox offset combined, declared on the page itself.
    writer = PdfWriter()
    _text_page(writer, "Rotated crop page")
    writer.pages[0][NameObject("/CropBox")] = RectangleObject([100, 200, 500, 700])
    writer.pages[0][NameObject("/Rotate")] = NumberObject(90)
    writer.write(out / "rotated-90-cropbox.pdf")

    writer = PdfWriter()
    _text_page(writer, "Encrypted page")
    writer.encrypt(user_password=TEST_PDF_PASSWORD)
    writer.write(out / "encrypted.pdf")

    (out / "not-a-pdf.pdf").write_bytes(b"TEST ONLY: this is not a PDF file\n")


# --- Office documents -------------------------------------------------------


def make_office() -> None:
    out = FIXTURES / "office"
    out.mkdir(parents=True, exist_ok=True)

    document = Document()
    document.add_paragraph("Hello from docx")
    document.save(out / "hello.docx")

    workbook = Workbook()
    workbook.active["A1"] = "Hello from xlsx"
    workbook.save(out / "hello.xlsx")

    slides = Presentation()
    slides.slides.add_slide(slides.slide_layouts[5]).shapes.title.text = "Hello from pptx"
    slides.save(out / "hello.pptx")

    soffice = shutil.which("soffice")
    if soffice is None:
        raise SystemExit("soffice is required to build the legacy .doc/.xls/.ppt fixtures")
    with tempfile.TemporaryDirectory() as tmp:
        for source, target in (("docx", "doc"), ("xlsx", "xls"), ("pptx", "ppt")):
            subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--norestore",
                    f"-env:UserInstallation=file://{Path(tmp) / 'profile'}",
                    "--convert-to",
                    target,
                    "--outdir",
                    tmp,
                    str(out / f"hello.{source}"),
                ],
                check=True,
                capture_output=True,
            )
            shutil.copyfile(Path(tmp) / f"hello.{target}", out / f"hello.{target}")


if __name__ == "__main__":
    make_certificates()
    make_images()
    make_pdfs()
    make_office()
    print(f"fixtures written to {FIXTURES}")
