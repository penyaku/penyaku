"""Presenter: stdout carries results (one JSON object in --json mode), stderr carries status and errors."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from penyaku.domain.artwork.application.param.generate_signature_artwork_param import (
    GeneratedSignatureArtwork,
    SavedArtwork,
)
from penyaku.domain.artwork.model.artwork_style import ARTWORK_STYLES
from penyaku.domain.artwork.model.generated_artwork import ArtworkImage
from penyaku.domain.conversion.application.param.convert_to_pdf_param import (
    ConvertedPdf,
)
from penyaku.domain.signing.application.param.preview_signature_placement_param import (
    ChosenPlacement,
    SignaturePreview,
)
from penyaku.domain.signing.application.param.sign_pdf_param import SignedPdf
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureKind
from penyaku.gateway.cli.error_mapper import Failure, map_failure
from penyaku.gateway.cli.parser import CliUsageError
from penyaku.gateway.cli.presenter import Presenter, sign_arguments


def test_human_sign_output_is_just_the_path_on_stdout(capsys):
    presenter = Presenter()
    presenter.present_signed_pdf(
        SignedPdf(source=Path("/in.pdf"), output=Path("/out.pdf"), kind=SignatureKind.CERTIFICATE, visible=False, page=None, page_count=3),
        json_mode=False,
    )
    captured = capsys.readouterr()
    assert captured.out == "/out.pdf\n"
    assert "invisible" in captured.err and "/out.pdf" in captured.err


def test_json_sign_output_is_a_single_object_with_the_documented_schema(capsys):
    Presenter().present_signed_pdf(
        SignedPdf(source=Path("/in.pdf"), output=Path("/out.pdf"), kind=SignatureKind.CERTIFICATE, visible=True, page=2, page_count=3),
        json_mode=True,
    )
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "ok": True,
        "command": "sign",
        "input": "/in.pdf",
        "output": "/out.pdf",
        "signatureKind": "certificate",
        "visible": True,
        "page": 2,
        "pageCount": 3,
    }


def test_json_convert_output(capsys):
    Presenter().present_converted_pdf(ConvertedPdf(source=Path("/in.docx"), output=Path("/in.pdf"), page_count=1), json_mode=True)
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"ok": True, "command": "convert", "input": "/in.docx", "output": "/in.pdf", "pages": 1}
    assert captured.err == ""


def test_human_convert_output(capsys):
    Presenter().present_converted_pdf(ConvertedPdf(source=Path("/in.docx"), output=Path("/in.pdf"), page_count=2), json_mode=False)
    captured = capsys.readouterr()
    assert captured.out == "/in.pdf\n"
    assert "2 pages" in captured.err


def test_json_generate_output_lists_every_candidate(capsys):
    image = ArtworkImage(png=b"x", width=600, height=100, seed=7, missing_glyphs=("龘",), fallback_fonts=("Fallback",), used_fonts=("Primary", "Fallback"))
    result = GeneratedSignatureArtwork(
        text="张伟",
        style=ARTWORK_STYLES[0],
        seed=3,
        images=(SavedArtwork(path=Path("/out/a.png"), image=image),),
    )
    Presenter().present_generated_artwork(result, json_mode=True)
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "ok": True,
        "command": "generate",
        "text": "张伟",
        "style": ARTWORK_STYLES[0].id,
        "seed": 3,
        "count": 1,
        "images": [
            {
                "path": "/out/a.png",
                "style": ARTWORK_STYLES[0].id,
                "seed": 7,
                "width": 600,
                "height": 100,
                "missingGlyphs": ["龘"],
                "fallbackFonts": ["Fallback"],
                "usedFonts": ["Primary", "Fallback"],
            }
        ],
    }
    assert "龘" in captured.err and "warning" in captured.err


def test_human_generate_output_is_one_path_per_line(capsys):
    image = ArtworkImage(png=b"x", width=600, height=100, seed=7)
    result = GeneratedSignatureArtwork(
        text="张伟", style=ARTWORK_STYLES[0], seed=3,
        images=(SavedArtwork(path=Path("/out/a.png"), image=image), SavedArtwork(path=Path("/out/b.png"), image=image)),
    )
    Presenter().present_generated_artwork(result, json_mode=False)
    captured = capsys.readouterr()
    assert captured.out == "/out/a.png\n/out/b.png\n"
    assert "base seed 3" in captured.err


def test_list_styles_json_and_human(capsys):
    Presenter().present_artwork_styles(ARTWORK_STYLES, json_mode=True)
    document = json.loads(capsys.readouterr().out)
    assert document["ok"] is True and document["command"] == "generate"
    assert [style["id"] for style in document["styles"]] == [style.id for style in ARTWORK_STYLES]
    assert set(document["styles"][0]) == {"id", "name", "description", "category", "scripts", "fonts"}
    Presenter().present_artwork_styles(ARTWORK_STYLES, json_mode=False)
    captured = capsys.readouterr()
    for style in ARTWORK_STYLES:
        assert style.id in captured.out and style.name in captured.out
        assert style.description in captured.out


@pytest.mark.parametrize("json_mode", [True, False])
def test_failure_json_on_stdout_and_human_error_on_stderr(capsys, json_mode):
    failure = map_failure(CliUsageError("--x must be a number"))
    Presenter().present_failure("sign", failure, "--x must be a number", json_mode)
    captured = capsys.readouterr()
    assert captured.err.startswith("penyaku sign: error: --x must be a number\n")
    assert 'run "penyaku sign --help"' in captured.err
    if json_mode:
        assert json.loads(captured.out) == {
            "ok": False,
            "command": "sign",
            "error": {"code": "USAGE_ERROR", "category": "usage", "message": "--x must be a number"},
        }
    else:
        assert captured.out == ""


def test_non_usage_failures_do_not_print_a_usage_hint(capsys):
    class _Error(Exception):
        code = "INPUT_NOT_FOUND"

    Presenter().present_failure("convert", Failure("INPUT_NOT_FOUND", "input", 3), "missing", True)
    captured = capsys.readouterr()
    assert captured.err == "penyaku convert: error: missing\n"


def test_top_level_failures_have_no_command(capsys):
    Presenter().present_failure(None, map_failure(CliUsageError("the following arguments are required: COMMAND")), "the following arguments are required: COMMAND", True)
    captured = capsys.readouterr()
    assert json.loads(captured.out)["command"] is None
    assert captured.err.startswith("penyaku: error:")


def test_human_preview_output_is_the_png_path_and_the_rectangle_on_stderr(capsys):
    Presenter().present_signature_preview(
        SignaturePreview(
            source=Path("/in.pdf"), output=Path("/preview.png"), page=2, page_count=3,
            placement=SignaturePlacement(2, 100, 50.5, 200, 100), page_width=595.0, page_height=842.0,
            image_width=1190, image_height=1684, scale=RenderScale(2), grid=True,
            image_resolution=None,
        ),
        json_mode=False,
    )
    captured = capsys.readouterr()
    assert captured.out == "/preview.png\n"
    assert captured.err == (
        "preview of the image signature on page 2 of 3, (x=100, y=50.5, width=200, height=100 pt) -> /preview.png\n"
    )


def test_json_preview_output_has_the_documented_schema(capsys):
    Presenter().present_signature_preview(
        SignaturePreview(
            source=Path("/in.pdf"), output=Path("/preview.png"), page=2, page_count=3,
            placement=SignaturePlacement(2, 100, 50.5, 200, 100), page_width=595.0, page_height=842.0,
            image_width=1190, image_height=1684, scale=RenderScale(2), grid=False,
            image_resolution=None,
        ),
        json_mode=True,
    )
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "ok": True,
        "command": "preview",
        "input": "/in.pdf",
        "page": 2,
        "pageCount": 3,
        "output": "/preview.png",
        "imageWidth": 1190,
        "imageHeight": 1684,
        "pageWidth": 595.0,
        "pageHeight": 842.0,
        "x": 100.0,
        "y": 50.5,
        "width": 200.0,
        "height": 100.0,
        "scale": 2.0,
        "grid": False,
    }


def test_json_chosen_placement_output(capsys):
    Presenter().present_chosen_placement(
        ChosenPlacement(source=Path("/in.pdf"), page=3, page_count=3, placement=SignaturePlacement(3, 120.5, 240, 150, 60)),
        json_mode=True,
    )
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "ok": True, "command": "preview", "input": "/in.pdf", "page": 3, "pageCount": 3,
        "x": 120.5, "y": 240.0, "width": 150.0, "height": 60.0,
    }


def test_human_chosen_placement_is_a_line_of_sign_arguments(capsys):
    Presenter().present_chosen_placement(
        ChosenPlacement(source=Path("/in.pdf"), page=3, page_count=3, placement=SignaturePlacement(3, 120.5, 240, 150, 60)),
        json_mode=False,
    )
    captured = capsys.readouterr()
    assert captured.out == "--page 3 --x 120.5 --y 240 --width 150 --height 60\n"
    assert "confirmed on page 3 of 3: (x=120.5, y=240, width=150, height=60 pt)\n" in captured.err


def test_present_preview_dispatches_by_result_type(capsys):
    chosen = ChosenPlacement(source=Path("/in.pdf"), page=3, page_count=3, placement=SignaturePlacement(3, 120.5, 240, 150, 60))
    Presenter().present_preview(chosen, json_mode=True)
    assert json.loads(capsys.readouterr().out)["x"] == 120.5
    preview = SignaturePreview(
        source=Path("/in.pdf"), output=Path("/preview.png"), page=2, page_count=3,
        placement=SignaturePlacement(2, 100, 50.5, 200, 100), page_width=595.0, page_height=842.0,
        image_width=1190, image_height=1684, scale=RenderScale(2), grid=False,
        image_resolution=None,
    )
    Presenter().present_preview(preview, json_mode=False)
    assert capsys.readouterr().out == "/preview.png\n"


def test_sign_arguments_print_numbers_exactly_without_trailing_zeros():
    assert sign_arguments(3, SignaturePlacement(3, 120.5, 240, 150, 60)) == "--page 3 --x 120.5 --y 240 --width 150 --height 60"
    assert sign_arguments(1, SignaturePlacement(1, 123.4567, 0.1, 2, 3)) == "--page 1 --x 123.4567 --y 0.1 --width 2 --height 3"
