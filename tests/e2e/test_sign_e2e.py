"""End-to-end signing (A1-A6): real CLI, real PyHanko, verified with poppler and openssl."""

from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from tests.conftest import (
    TEST_PASSPHRASE,
    image_list,
    pdf_pages,
    pdf_signatures,
    pdf_text,
    render_page,
)
from tests.support.pdf_sources import make_pillow_pdf, pillow_page_size
from tests.support.pixels import bbox_of, region_is_color

WHITE = (255, 255, 255)
GREEN = (0, 200, 0)
RED = (220, 0, 0)
BLUE = (0, 0, 220)
# Opaque centre of signature-transparent.png (200x100), pixel coordinates inclusive.
TRANSPARENT_OPAQUE = (40, 20, 160, 80)

pytestmark = pytest.mark.e2e


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def placement(page, x, y, width, height) -> list[str]:
    return ["--page", str(page), "--x", str(x), "--y", str(y), "--width", str(width), "--height", str(height)]


def _within(actual, expected, tolerance: int) -> bool:
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=False))


def _pillow_pdf(tmp_path: Path, mode: str) -> Path:
    return make_pillow_pdf(tmp_path / f"pillow-{mode}.pdf", mode)


def signature_dictionary(pdf: Path, index: int = 0) -> dict:
    from pypdf import PdfReader

    fields = PdfReader(pdf).get_fields()
    values = [field.get("/V") for field in fields.values()]
    return {key: str(value) for key, value in values[index].items() if key != "/Contents"}


# --- A1: image signatures ---------------------------------------------------------


def test_transparent_png_image_signature_keeps_the_document_and_lands_in_the_rectangle(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    source = pdf_fixtures / "three-pages-a4.pdf"
    before = sha256(source)
    output = tmp_path / "image-signature.pdf"
    result = run_cli("sign", source, "--image", image_fixtures / "signature-transparent.png", *placement(2, 100, 100, 200, 100), "-o", output)
    assert result.exit_code == 0, result.stderr
    assert result.stdout == f"{output}\n"

    assert pdf_pages(output) == 3
    assert pdf_text(output, 1, 3) == pdf_text(source, 1, 3)
    assert sha256(source) == before
    assert output.read_bytes().startswith(source.read_bytes())
    assert "smask" in image_list(output)

    page = render_page(output, 2)
    assert page.size == (595, 842)
    # The opaque centre (image pixels 40..160 x 20..80 inclusive) lands exactly 1:1 on the
    # page rectangle; only the boundary pixels are anti-aliased.
    assert bbox_of(page, GREEN) == (141, 121, 260, 180)
    assert page.getpixel((139, 150)) == WHITE and page.getpixel((140, 150)) != WHITE
    assert page.getpixel((262, 150)) == WHITE and page.getpixel((261, 150)) != WHITE
    assert page.getpixel((200, 119)) == WHITE and page.getpixel((200, 120)) != WHITE
    assert page.getpixel((200, 182)) == WHITE and page.getpixel((200, 181)) != WHITE
    # Transparent margins show the page underneath, never black.
    assert region_is_color(page, (105, 103, 135, 117), WHITE)
    assert region_is_color(page, (265, 103, 295, 117), WHITE)
    assert region_is_color(page, (142, 122, 260, 180), GREEN)
    # Outside the rectangle nothing changed.
    assert region_is_color(page, (50, 300, 99, 349), WHITE)
    assert region_is_color(page, (350, 100, 399, 199), WHITE)


def test_jpeg_image_signature(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    output = tmp_path / "jpeg.pdf"
    result = run_cli(
        "sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image_fixtures / "signature-red.jpg",
        *placement(1, 300, 400, 120, 60), "-o", output, "--json",
    )
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert document == {
        "ok": True, "command": "sign", "input": str(pdf_fixtures / "three-pages-a4.pdf"), "output": str(output),
        "signatureKind": "image", "visible": True, "page": 1, "pageCount": 3,
        "imageSizePx": [200, 100], "imagePpi": [120.0, 120.0], "imageWarnings": [],
    }
    page = render_page(output, 1)
    assert bbox_of(page, RED) == (300, 400, 419, 459)
    assert region_is_color(page, (310, 410, 410, 450), RED, tolerance=12)


def test_default_output_name_is_stem_signed_pdf(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    source = tmp_path / "contract.pdf"
    source.write_bytes((pdf_fixtures / "three-pages-a4.pdf").read_bytes())
    result = run_cli("sign", source, "--image", image_fixtures / "signature-red.jpg", *placement(1, 10, 10, 20, 20))
    assert result.exit_code == 0, result.stderr
    assert (tmp_path / "contract.signed.pdf").is_file()
    assert result.stdout == f"{tmp_path / 'contract.signed.pdf'}\n"


# --- PDFs generated live with Pillow (the scan/picture-to-PDF path, ADR 0009) ----


@pytest.mark.parametrize("mode", ["rgb", "1-bit", "alpha-source"])
def test_pillow_generated_pdfs_take_an_image_signature_and_render_identically(run_cli, image_fixtures, tmp_path, mode):
    source = _pillow_pdf(tmp_path, mode)
    output = tmp_path / "signed.pdf"
    result = run_cli("sign", source, "--image", image_fixtures / "signature-transparent.png", *placement(1, 100, 700, 150, 60), "-o", output)
    assert result.exit_code == 0, result.stderr
    assert result.stdout == f"{output}\n"

    # Incremental update: the original bytes (with the 65536 free-list head) come first, unchanged.
    assert output.read_bytes().startswith(source.read_bytes())
    assert b"0000000000 65536 f" in output.read_bytes()
    assert pdf_pages(output) == 1

    page_width, page_height = pillow_page_size(mode)
    before, after = render_page(source, 1), render_page(output, 1)
    assert before.size == after.size == (round(page_width), round(page_height))  # 72 dpi: one pixel per point
    box = (100, 700, 250, 760)
    patched = after.copy()
    patched.paste(before.crop(box), box)
    from PIL import ImageChops

    assert ImageChops.difference(before, patched).getbbox() is None  # outside the rectangle the page is unchanged
    assert ImageChops.difference(before.crop(box), after.crop(box)).getbbox() is not None  # the stamp is there
    scale_x, scale_y = 150 / 200, 60 / 100
    left, top, right, bottom = TRANSPARENT_OPAQUE
    expected = (
        round(100 + left * scale_x), round(700 + top * scale_y),
        round(100 + (right + 1) * scale_x) - 1, round(700 + (bottom + 1) * scale_y) - 1,
    )
    assert _within(bbox_of(after, GREEN), expected, 1)


def test_pillow_generated_pdf_takes_a_visible_certificate_signature_that_poppler_validates(run_cli, certificate_fixtures, image_fixtures, passphrase_file, tmp_path):
    source = _pillow_pdf(tmp_path, "rgb")
    output = tmp_path / "cert-signed.pdf"
    result = run_cli(
        "sign", source, "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", passphrase_file,
        "--image", image_fixtures / "signature-top-bottom.png", *placement(1, 100, 700, 150, 60), "-o", output,
    )
    assert result.exit_code == 0, result.stderr
    report = pdf_signatures(output)
    assert "Signature Field Name: Signature1" in report
    assert "Signature Validation: Signature is Valid." in report
    page = render_page(output, 1)
    assert _within(bbox_of(page, BLUE), (100, 700, 249, 729), 1)    # top half of the picture
    assert _within(bbox_of(page, GREEN), (100, 730, 249, 759), 1)   # bottom half
    assert _openssl_verifies_signature(output, certificate_fixtures / "test-root-ca.crt.pem", tmp_path)


def test_a_pillow_pdf_with_a_real_cross_reference_defect_is_still_invalid_pdf(run_cli, image_fixtures, tmp_path):
    """The compat shim tolerates the 65536 head only; a broken entry elsewhere still fails (ADR 0009)."""
    source = _pillow_pdf(tmp_path, "rgb")
    data = source.read_bytes()
    table = data.index(b"xref\n")
    counts = data[table:].split(b"\n", 2)[1]  # e.g. b"0 7"
    entry = data.index(b"\n", data.index(b"\n", table + len(b"xref\n")) + 1) + 1  # start of the second entry (object 1)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(data[:entry + 11] + b"99999" + data[entry + 16:])  # its generation field
    assert broken.read_bytes()[entry:entry + 20].split()[1] == b"99999"
    assert counts

    result = run_cli("--json", "sign", broken, "--image", image_fixtures / "signature-transparent.png", *placement(1, 100, 700, 150, 60), "-o", tmp_path / "out.pdf")
    assert result.exit_code == 5, result
    assert json.loads(result.stdout)["error"]["code"] == "INVALID_PDF"
    assert "Illegal generation 99999" in json.loads(result.stdout)["error"]["message"]


# --- A2/A3: certificate signatures ---------------------------------------------


def test_pkcs12_invisible_signature_with_metadata_is_valid_for_poppler(run_cli, pdf_fixtures, certificate_fixtures, passphrase_file, tmp_path):
    source = pdf_fixtures / "three-pages-a4.pdf"
    output = tmp_path / "signed-p12.pdf"
    result = run_cli(
        "sign", source, "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", passphrase_file,
        "--name", "Signer A", "--location", "Tokyo", "--reason", "Approval", "--contact-info", "a@example.com", "-o", output,
    )
    assert result.exit_code == 0, result.stderr
    assert TEST_PASSPHRASE not in result.stdout + result.stderr

    report = pdf_signatures(output)
    assert "Signature #1:" in report
    assert "Signature Field Name: Signature1" in report
    assert "Signer Certificate Common Name: Core CLI TEST ONLY Signer A" in report
    assert "Signature Type: adbe.pkcs7.detached" in report
    assert "Signature Validation: Signature is Valid." in report
    assert "Certificate Validation: Certificate issuer isn't Trusted." in report  # self-signed TEST ONLY root

    dictionary = signature_dictionary(output)
    assert dictionary["/Name"] == "Signer A"
    assert dictionary["/Location"] == "Tokyo"
    assert dictionary["/Reason"] == "Approval"
    assert dictionary["/ContactInfo"] == "a@example.com"
    assert pdf_pages(output) == 3 and pdf_text(output) == pdf_text(source)

    # Independent cross-check: poppler dumps the CMS, openssl verifies it over the signed byte ranges.
    assert _openssl_verifies_signature(output, certificate_fixtures / "test-root-ca.crt.pem", tmp_path)


def _openssl_verifies_signature(pdf: Path, ca_certificate: Path, tmp_path: Path) -> bool:
    if not Path("/usr/bin/openssl").exists():
        pytest.skip("openssl not installed")
    from pypdf import PdfReader
    from pypdf.generic import IndirectObject

    reader = PdfReader(pdf)
    signature_value = reader.get_fields()["Signature1"]["/V"]
    signature = signature_value.get_object() if isinstance(signature_value, IndirectObject) else signature_value
    byte_range = [int(value) for value in signature["/ByteRange"]]
    data = pdf.read_bytes()
    signed_content = tmp_path / "signed-ranges.bin"
    signed_content.write_bytes(data[byte_range[0] : byte_range[0] + byte_range[1]] + data[byte_range[2] : byte_range[2] + byte_range[3]])
    cms = tmp_path / "signature.der"
    cms.write_bytes(bytes(signature["/Contents"]))
    completed = subprocess.run(
        ["openssl", "cms", "-verify", "-binary", "-inform", "DER", "-in", str(cms), "-content", str(signed_content), "-CAfile", str(ca_certificate), "-purpose", "any", "-out", os.devnull],
        capture_output=True,
    )
    stderr = completed.stderr.decode("utf-8", errors="replace")
    assert completed.returncode == 0, stderr
    assert "Verification successful" in stderr
    return True


def test_pem_with_encrypted_key_visible_signature_draws_the_image_and_validates(run_cli, pdf_fixtures, certificate_fixtures, image_fixtures, passphrase_file, tmp_path):
    output = tmp_path / "visible-pem.pdf"
    result = run_cli(
        "sign", pdf_fixtures / "three-pages-a4.pdf",
        "--cert", certificate_fixtures / "test-signer-b.crt.pem", "--key", certificate_fixtures / "test-signer-b.enc.key.pem",
        "--password-file", passphrase_file, "--image", image_fixtures / "signature-top-bottom.png", *placement(3, 50, 50, 200, 100), "-o", output,
    )
    assert result.exit_code == 0, result.stderr
    report = pdf_signatures(output)
    assert "Signer Certificate Common Name: Core CLI TEST ONLY Signer B" in report
    assert "Signature Validation: Signature is Valid." in report
    page = render_page(output, 3)
    assert bbox_of(page, BLUE) == (50, 50, 249, 99)      # top half of the picture, the right way up
    assert _within(bbox_of(page, GREEN), (50, 100, 249, 149), 1)   # bottom half (seam row may blend)


def test_unencrypted_pem_key_needs_no_passphrase_and_invisible_flag_is_accepted(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    output = tmp_path / "invisible.pdf"
    result = run_cli(
        "sign", pdf_fixtures / "three-pages-a4.pdf", "--cert", certificate_fixtures / "test-signer-a.crt.pem",
        "--key", certificate_fixtures / "test-signer-a.key.pem", "--invisible", "-o", output, "--json",
    )
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["visible"] is False
    assert "Signature Validation: Signature is Valid." in pdf_signatures(output)


def test_pades_profile_uses_the_etsi_subfilter(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    output = tmp_path / "pades.pdf"
    result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--cert", certificate_fixtures / "test-signer-a.crt.pem", "--key", certificate_fixtures / "test-signer-a.key.pem", "--pades", "-o", output)
    assert result.exit_code == 0, result.stderr
    assert "Signature Type: ETSI.CAdES.detached" in pdf_signatures(output)


# --- A4: rotated and cropped pages ---------------------------------------------


@pytest.mark.parametrize(
    ("fixture", "page", "cropbox", "size"),
    [("rotated-270-inherited.pdf", 1, False, (842, 595)), ("rotated-270-inherited.pdf", 2, False, (842, 595)), ("rotated-90-cropbox.pdf", 1, True, (500, 400))],
)
def test_signature_lands_at_the_visual_rectangle_on_rotated_and_cropped_pages(run_cli, pdf_fixtures, image_fixtures, tmp_path, fixture, page, cropbox, size):
    output = tmp_path / "rotated.pdf"
    x, y = (100, 50) if not cropbox else (150, 60)
    result = run_cli("sign", pdf_fixtures / fixture, "--image", image_fixtures / "signature-top-bottom.png", *placement(page, x, y, 200, 100), "-o", output)
    assert result.exit_code == 0, result.stderr
    rendered = render_page(output, page, cropbox=cropbox)
    assert rendered.size == size
    assert _within(bbox_of(rendered, BLUE), (x, y, x + 199, y + 49), 1)
    assert _within(bbox_of(rendered, GREEN), (x, y + 50, x + 199, y + 99), 1)
    # Upright: the upper half is blue and the lower half green at the centre column.
    centre = (x + 100, y + 25), (x + 100, y + 75)
    assert rendered.getpixel(centre[0]) == BLUE and rendered.getpixel(centre[1]) == GREEN


def test_cropbox_offset_page_without_render_flag(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    output = tmp_path / "crop.pdf"
    result = run_cli("sign", pdf_fixtures / "cropbox-offset.pdf", "--image", image_fixtures / "signature-transparent.png", *placement(1, 50, 60, 120, 80), "-o", output)
    assert result.exit_code == 0, result.stderr
    rendered = render_page(output, 1, cropbox=True)
    assert rendered.size == (400, 500)
    left, top, right, bottom = TRANSPARENT_OPAQUE
    scale_x, scale_y = 120 / 200, 80 / 100
    expected = (round(50 + left * scale_x), round(60 + top * scale_y), round(50 + (right + 1) * scale_x) - 1, round(60 + (bottom + 1) * scale_y) - 1)
    actual = bbox_of(rendered, GREEN)
    # Anti-aliasing may eat the outermost row/column of a scaled edge.
    assert all(abs(a - e) <= 1 for a, e in zip(actual, expected, strict=False)), (actual, expected)
    assert rendered.getpixel((round(50 + 100 * scale_x), round(60 + 50 * scale_y))) == GREEN


# --- A5: incremental updates and repeated signing ---------------------------------


def test_signing_twice_keeps_both_signatures_valid_and_the_original_bytes_as_prefix(run_cli, pdf_fixtures, certificate_fixtures, passphrase_file, tmp_path):
    original = pdf_fixtures / "three-pages-a4.pdf"
    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"
    assert run_cli("sign", original, "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", passphrase_file, "-o", first).exit_code == 0
    result = run_cli(
        "sign", first, "--cert", certificate_fixtures / "test-signer-b.crt.pem", "--key", certificate_fixtures / "test-signer-b.enc.key.pem",
        "--password-file", passphrase_file, "-o", second, "--invisible",
    )
    assert result.exit_code == 0, result.stderr
    report = pdf_signatures(second)
    assert report.count("Signature #") == 2
    assert "Signature Field Name: Signature1" in report and "Signature Field Name: Signature2" in report
    assert report.count("Signature Validation: Signature is Valid.") == 2
    assert "Signer Certificate Common Name: Core CLI TEST ONLY Signer A" in report
    assert "Signer Certificate Common Name: Core CLI TEST ONLY Signer B" in report
    assert second.read_bytes().startswith(first.read_bytes())
    assert first.read_bytes().startswith(original.read_bytes())


def test_image_stamp_after_a_certificate_signature_keeps_it_valid(run_cli, pdf_fixtures, certificate_fixtures, image_fixtures, passphrase_file, tmp_path):
    signed = tmp_path / "signed.pdf"
    stamped = tmp_path / "stamped.pdf"
    assert run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", passphrase_file, "-o", signed).exit_code == 0
    assert run_cli("sign", signed, "--image", image_fixtures / "signature-red.jpg", *placement(1, 10, 10, 50, 25), "-o", stamped).exit_code == 0
    assert "Signature Validation: Signature is Valid." in pdf_signatures(stamped)
    assert stamped.read_bytes().startswith(signed.read_bytes())


# --- A6: passphrases ---------------------------------------------------------------


def test_password_env_source_and_json_never_leak_the_passphrase(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    output = tmp_path / "env.pdf"
    result = run_cli(
        "sign", pdf_fixtures / "three-pages-a4.pdf", "--pkcs12", certificate_fixtures / "test-signer-a.p12",
        "--password-env", "PENYAKU_TEST_PW", "-o", output, "--json", env={"PENYAKU_TEST_PW": TEST_PASSPHRASE},
    )
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["signatureKind"] == "certificate"
    assert TEST_PASSPHRASE not in result.stdout + result.stderr


@pytest.mark.parametrize("environment", [{}, {"PENYAKU_TEST_PW": ""}], ids=["unset", "empty"])
def test_password_env_unset_or_empty_is_a_signing_failure_without_leak(run_cli, pdf_fixtures, certificate_fixtures, tmp_path, environment):
    output = tmp_path / "env-missing.pdf"
    arguments = [
        "sign", pdf_fixtures / "three-pages-a4.pdf", "--pkcs12", certificate_fixtures / "test-signer-a.p12",
        "--password-env", "PENYAKU_TEST_PW", "-o", output,
    ]
    result = run_cli(*arguments, "--json", env=environment | {"PENYAKU_UNRELATED_SECRET": TEST_PASSPHRASE})
    assert result.exit_code == 5
    document = json.loads(result.stdout)
    assert document["error"]["code"] == "PASSPHRASE_MISSING"
    assert document["error"]["category"] == "signing"
    # the .p12 is encrypted, so the empty source ends as a missing passphrase; the
    # human (non-TTY) message names both alternative sources, not the variable.
    assert "not an interactive terminal" in document["error"]["message"]
    assert TEST_PASSPHRASE not in result.stdout + result.stderr
    assert not output.exists()
    human = run_cli(*arguments, env=environment)
    assert human.exit_code == 5 and human.stdout == ""
    assert "passphrase" in human.stderr and TEST_PASSPHRASE not in human.stderr


@pytest.mark.parametrize("environment", [{}, {"PENYAKU_TEST_PW": ""}], ids=["unset", "empty"])
def test_password_env_unset_or_empty_is_ignored_for_an_unencrypted_key(run_cli, pdf_fixtures, certificate_fixtures, tmp_path, environment):
    output = tmp_path / "env-ignored.pdf"
    arguments = [
        "sign", pdf_fixtures / "three-pages-a4.pdf", "--cert", certificate_fixtures / "test-signer-a.crt.pem",
        "--key", certificate_fixtures / "test-signer-a.key.pem",
        "--password-env", "PENYAKU_TEST_PW", "-o", output, "--json",
    ]
    result = run_cli(*arguments, env=environment)
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["signatureKind"] == "certificate"
    assert output.exists()

def test_password_file_from_stdin_dash(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    output = tmp_path / "stdin.pdf"
    result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", "-", "-o", output, stdin=TEST_PASSPHRASE + "\n")
    assert result.exit_code == 0, result.stderr
    assert TEST_PASSPHRASE not in result.stdout + result.stderr


def test_wrong_passphrase_fails_cleanly(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    wrong = tmp_path / "wrong.txt"
    wrong.write_text("definitely-not-the-passphrase\n")
    output = tmp_path / "wrong.pdf"
    result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", wrong, "-o", output, "--json")
    assert result.exit_code == 5
    document = json.loads(result.stdout)
    assert document["error"]["code"] == "CREDENTIALS_ERROR" and document["error"]["category"] == "signing"
    assert "definitely-not-the-passphrase" not in result.stdout + result.stderr
    assert not output.exists() and list(tmp_path.glob("*.part")) == []


def test_locked_key_without_any_passphrase_source_is_a_clean_error_on_non_tty(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    result = run_cli(
        "sign", pdf_fixtures / "three-pages-a4.pdf", "--cert", certificate_fixtures / "test-signer-b.crt.pem",
        "--key", certificate_fixtures / "test-signer-b.enc.key.pem", "-o", tmp_path / "out.pdf",
    )
    assert result.exit_code == 5
    assert "passphrase" in result.stderr.lower()
    json_result = run_cli(
        "--json", "sign", pdf_fixtures / "three-pages-a4.pdf", "--cert", certificate_fixtures / "test-signer-b.crt.pem",
        "--key", certificate_fixtures / "test-signer-b.enc.key.pem", "-o", tmp_path / "out.pdf",
    )
    assert json_result.exit_code == 5
    assert json.loads(json_result.stdout)["error"]["code"] == "PASSPHRASE_MISSING"
    assert "--password-file" in json_result.stderr or "password file" in json_result.stderr


def test_no_plaintext_password_option_exists(run_cli):
    result = run_cli("sign", "x.pdf", "--pkcs12", "k.p12", "--password", "hunter2")
    assert result.exit_code == 2
    assert "--password" in result.stderr and "hunter2" not in result.stderr


# --- refusals and exit codes -----------------------------------------------------------


def test_encrypted_pdf_is_refused(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    result = run_cli("--json", "sign", pdf_fixtures / "encrypted.pdf", "--cert", certificate_fixtures / "test-signer-a.crt.pem", "--key", certificate_fixtures / "test-signer-a.key.pem", "-o", tmp_path / "out.pdf")
    assert result.exit_code == 5
    assert json.loads(result.stdout)["error"]["code"] == "ENCRYPTED_PDF_UNSUPPORTED"
    assert not (tmp_path / "out.pdf").exists()


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("not-a-pdf.pdf", "INVALID_PDF"),
    ],
)
def test_invalid_pdf(run_cli, pdf_fixtures, certificate_fixtures, tmp_path, name, code):
    result = run_cli("--json", "sign", pdf_fixtures / name, "--cert", certificate_fixtures / "test-signer-a.crt.pem", "--key", certificate_fixtures / "test-signer-a.key.pem", "-o", tmp_path / "out.pdf")
    assert result.exit_code == 5 and json.loads(result.stdout)["error"]["code"] == code


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        (["--image", "broken", "--page", "1", "--x", "0", "--y", "0", "--width", "10", "--height", "10"], "INVALID_IMAGE"),
        (["--image", "missing.png", "--page", "1", "--x", "0", "--y", "0", "--width", "10", "--height", "10"], "INPUT_NOT_FOUND"),
        (["--image", "red", "--page", "4", "--x", "0", "--y", "0", "--width", "10", "--height", "10"], "PAGE_OUT_OF_RANGE"),
        (["--image", "red", "--page", "1", "--x", "500", "--y", "800", "--width", "200", "--height", "100"], "PLACEMENT_OUT_OF_BOUNDS"),
        (["--image", "red", "--page", "1", "--x", "-1", "--y", "0", "--width", "10", "--height", "10"], "INVALID_PLACEMENT"),
        (["--image", "red", "--page", "1", "--x", "0", "--y", "0", "--width", "0", "--height", "10"], "INVALID_PLACEMENT"),
        (["--image", "red", "--page", "0", "--x", "0", "--y", "0", "--width", "10", "--height", "10"], "INVALID_PLACEMENT"),
        (["--image", "red", "--page", "1", "--x", "0", "--y", "0", "--width", "nan", "--height", "10"], "INVALID_PLACEMENT"),
    ],
)
def test_invalid_images_pages_and_placements(run_cli, pdf_fixtures, image_fixtures, tmp_path, arguments, code):
    resolved = [str(image_fixtures / "broken.png") if a == "broken" else str(image_fixtures / "signature-red.jpg") if a == "red" else a for a in arguments]
    result = run_cli("--json", "sign", pdf_fixtures / "three-pages-a4.pdf", *resolved, "-o", tmp_path / "out.pdf")
    assert result.exit_code in (2, 3, 5), result
    assert json.loads(result.stdout)["error"]["code"] == code
    assert not (tmp_path / "out.pdf").exists()


def test_exit_codes_for_usage_mistakes(run_cli, pdf_fixtures, image_fixtures, certificate_fixtures, passphrase_file, tmp_path):
    pdf = pdf_fixtures / "three-pages-a4.pdf"
    image = image_fixtures / "signature-red.jpg"
    p12 = certificate_fixtures / "test-signer-a.p12"
    cert, key = certificate_fixtures / "test-signer-a.crt.pem", certificate_fixtures / "test-signer-a.key.pem"
    cases = [
        ("OUTPUT_EQUALS_INPUT", ["sign", pdf, "--pkcs12", p12, "--password-file", passphrase_file, "-o", pdf]),
        ("USAGE_ERROR", ["sign", pdf, image]),
        ("USAGE_ERROR", ["sign", pdf, "--image", image, "--page", "1"]),
        ("USAGE_ERROR", ["sign", pdf, "--pkcs12", p12, "--password-file", passphrase_file, "--invisible", "--image", image, *placement(1, 0, 0, 10, 10)]),
        ("USAGE_ERROR", ["sign", pdf, "--pkcs12", p12, "--password-file", passphrase_file, "--password-env", "X"]),
        ("INVALID_SIGNATURE_REQUEST", ["sign", pdf, "--pkcs12", p12, "--cert", cert, "--key", key]),
        ("INVALID_SIGNATURE_REQUEST", ["sign", pdf, "--cert", cert]),
        ("USAGE_ERROR", ["sign", pdf, "--image", image, *placement(1, 0, 0, 10, 10), "--pkcs12", p12, "--invisible"]),
    ]
    for expected_code, argv in cases:
        result = run_cli("--json", *argv)
        assert result.exit_code == 2, (argv, result.stderr)
        assert json.loads(result.stdout)["error"]["code"] == expected_code, argv


def test_mismatched_key_and_missing_credentials_files(run_cli, pdf_fixtures, certificate_fixtures, tmp_path):
    pdf = pdf_fixtures / "three-pages-a4.pdf"
    result = run_cli("--json", "sign", pdf, "--cert", certificate_fixtures / "test-signer-a.crt.pem", "--key", certificate_fixtures / "test-signer-b.key.pem", "-o", tmp_path / "o.pdf")
    assert result.exit_code == 5 and json.loads(result.stdout)["error"]["code"] == "CREDENTIALS_ERROR"
    result = run_cli("--json", "sign", pdf, "--pkcs12", certificate_fixtures / "missing.p12", "-o", tmp_path / "o.pdf")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_NOT_FOUND"
    result = run_cli("--json", "sign", pdf, "--cert", certificate_fixtures / "not-a-certificate.pem", "--key", certificate_fixtures / "test-signer-a.key.pem", "-o", tmp_path / "o.pdf")
    assert result.exit_code == 5 and json.loads(result.stdout)["error"]["code"] == "CREDENTIALS_ERROR"
    result = run_cli("--json", "sign", pdf, "--pkcs12", certificate_fixtures / "test-signer-a.p12", "--password-file", tmp_path / "missing.txt", "-o", tmp_path / "o.pdf")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_NOT_FOUND"


def test_directory_and_unwritable_output(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    result = run_cli("--json", "sign", tmp_path, "--pkcs12", "k.p12", "-o", tmp_path / "o.pdf")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_UNREADABLE"
    result = run_cli("--json", "sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image_fixtures / "signature-red.jpg", "--page", "1", "--x", "0", "--y", "0", "--width", "10", "--height", "10", "-o", "/nonexistent-dir/out.pdf")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "OUTPUT_UNWRITABLE"


def test_failed_signing_leaves_no_partial_output_and_input_untouched(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    source = tmp_path / "input.pdf"
    source.write_bytes((pdf_fixtures / "three-pages-a4.pdf").read_bytes())
    before = sha256(source)
    result = run_cli("sign", source, "--image", image_fixtures / "broken.png", "--page", "1", "--x", "0", "--y", "0", "--width", "10", "--height", "10")
    assert result.exit_code == 5
    assert sorted(path.name for path in tmp_path.iterdir()) == ["input.pdf"]
    assert sha256(source) == before


# --- effective image resolution (ADR 0011) ---------------------------------------


def test_low_resolution_image_warns_but_still_signs(run_cli, pdf_fixtures, tmp_path):
    image = tmp_path / "tiny.png"
    Image.new("RGB", (20, 7), (0, 200, 0)).save(image)
    output = tmp_path / "out.pdf"
    result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image,
                     *placement(1, 100, 100, 200, 100), "-o", output, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert document["imageSizePx"] == [20, 7]
    # 20 px over 200 pt = 7.2 ppi, 7 px over 100 pt = 5.04 ppi
    assert document["imagePpi"] == [7.2, 5.0]
    assert set(document["imageWarnings"]) == {"low-resolution", "stretched"}
    assert "warning: image is low-resolution" in result.stderr
    assert "72 ppi needs at least 200x100 px" in result.stderr
    assert "warning: image is stretched" in result.stderr
    assert output.is_file()


def test_oversampled_image_is_resampled_to_the_cap(run_cli, pdf_fixtures, tmp_path):
    image = tmp_path / "huge.png"
    Image.new("RGB", (6000, 2000), (0, 200, 0)).save(image)
    output = tmp_path / "out.pdf"
    result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image,
                     *placement(1, 100, 100, 200, 100), "-o", output, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    # one factor scales the larger axis (2160 ppi) to 600: (1667, 556); the other keeps the aspect
    assert document["imageSizePx"] == [1667, 556]
    assert document["imagePpi"] == [600.1, 400.3]
    assert document["imageWarnings"] == ["resampled", "stretched"]
    assert "warning: image was resampled to 1667x556 px" in result.stderr
    # the PDF embeds the resampled pixels, not the 6000x2000 ones
    entries = [line for line in image_list(output).splitlines() if " image " in line]
    assert any("1667" in line and "556" in line for line in entries), entries
    assert not any("6000" in line and "2000" in line for line in entries), entries


def test_max_ppi_0_keeps_every_pixel(run_cli, pdf_fixtures, tmp_path):
    image = tmp_path / "huge.png"
    Image.new("RGB", (6000, 2000), (0, 200, 0)).save(image)
    output = tmp_path / "out.pdf"
    result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image,
                     *placement(1, 100, 100, 200, 100), "--max-ppi", "0", "-o", output, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert document["imageSizePx"] == [6000, 2000]
    assert document["imagePpi"] == [2160.0, 1440.0]
    # 30:1 image into a 2:1 rectangle: stretched, but never resampled
    assert document["imageWarnings"] == ["stretched"]
    assert "resampled" not in result.stderr


def test_stretched_warning_boundary(run_cli, pdf_fixtures, tmp_path):
    # 1.9% aspect difference: no warning; 2.1%: warning.
    # 101 px = 0.99% off: inside the 2% tolerance; 103 px = 2.97% off: outside
    for height, expected in ((101, []), (103, ["stretched"])):
        image = tmp_path / f"dev-{height}.png"
        Image.new("RGB", (200, height), (0, 200, 0)).save(image)
        result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image,
                         *placement(1, 100, 100, 200, 100), "-o", tmp_path / f"out-{height}.pdf", "--json")
        assert result.exit_code == 0, result.stderr
        assert json.loads(result.stdout)["imageWarnings"] == expected
        assert ("warning: image is stretched" in result.stderr) == bool(expected)


def test_resolution_metadata_is_ignored(run_cli, pdf_fixtures, tmp_path):
    plain, with_phys = tmp_path / "plain.png", tmp_path / "phys.png"
    Image.new("RGB", (200, 100), (0, 200, 0)).save(plain)
    picture = Image.open(plain)
    picture.save(with_phys, pnginfo=_pHYs(300))  # claims 300 dpi
    outputs = []
    for source in (plain, with_phys):
        output = tmp_path / f"{source.stem}.signed.pdf"
        result = run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", source,
                         *placement(1, 100, 100, 200, 100), "-o", output, "--json")
        assert result.exit_code == 0, result.stderr
        document = json.loads(result.stdout)
        assert document["imageSizePx"] == [200, 100]
        assert document["imagePpi"] == [72.0, 72.0]
        assert document["imageWarnings"] == []
        outputs.append(render_page(output, 1).tobytes())
    # the pixels on the page are identical: the metadata never reached the embedding
    assert outputs[0] == outputs[1]


def _pHYs(dpi: int):
    from PIL.PngImagePlugin import PngInfo

    info = PngInfo()
    metres = round(dpi / 0.0254)
    info.add("pHYs", struct.pack(">IIB", metres, metres, 1))
    return info


def test_invalid_max_ppi_is_a_usage_error(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    result = run_cli("--json", "sign", pdf_fixtures / "three-pages-a4.pdf", "--image",
                     image_fixtures / "signature-red.jpg", *placement(1, 10, 10, 20, 20),
                     "--max-ppi", "-5", "-o", tmp_path / "o.pdf")
    assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "INVALID_SCALE"
