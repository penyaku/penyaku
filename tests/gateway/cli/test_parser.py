"""Command line syntax: help texts, version, usage errors and the --json flag placement."""

from __future__ import annotations

import pytest

from penyaku.gateway.cli.parser import CliUsageError, parse_arguments

PLACEMENT = ["--page", "1", "--x", "0", "--y", "0", "--width", "1", "--height", "1"]


def test_version_prints_name_and_version(capsys):
    with pytest.raises(SystemExit) as excinfo:
        parse_arguments(["--version"])
    assert excinfo.value.code == 0
    assert capsys.readouterr().out == "penyaku 0.3.0\n"


def test_top_level_help_names_all_commands_and_exit_codes(capsys):
    with pytest.raises(SystemExit):
        parse_arguments(["--help"])
    out = capsys.readouterr().out
    for expected in ("penyaku", "sign", "convert", "generate", "preview", "exit codes", "0  success", "5  signing or preview failed", "130  interrupted", "1  unexpected internal error"):
        assert expected in out


def test_sign_help_explains_the_coordinate_system_passwords_and_exit_codes(capsys):
    with pytest.raises(SystemExit):
        parse_arguments(["sign", "--help"])
    out = capsys.readouterr().out
    for expected in (
        "1-based",
        "top-left",
        "CropBox",
        "/Rotate",
        "points",
        "stretched",
        "aspect ratio",
        "upright",
        "--password-file",
        "--password-env",
        "PASSPHRASE_MISSING",
        "ENCRYPTED_PDF_UNSUPPORTED", "resolution of --image",
        "--pades",
        "--invisible",
        "exit codes",
    ):
        assert expected in out


def test_sign_offers_no_plaintext_password_option(capsys):
    with pytest.raises(SystemExit):
        parse_arguments(["sign", "--help"])
    out = capsys.readouterr().out
    assert "--password-file" in out and "--password-env" in out
    assert "--password PATH" not in out and "--password TEXT" not in out
    with pytest.raises(CliUsageError):
        parse_arguments(["sign", "a.pdf", "--pkcs12", "k.p12", "--password", "secret"])


def test_convert_help_explains_soffice_timeout_and_formats(capsys):
    with pytest.raises(SystemExit):
        parse_arguments(["convert", "--help"])
    out = capsys.readouterr().out
    for expected in ("--soffice", "PENYAKU_SOFFICE", "--timeout", ".docx", ".ppt", "exit codes"):
        assert expected in out


def test_generate_help_lists_styles_limits_and_fallback_rules(capsys):
    with pytest.raises(SystemExit):
        parse_arguments(["generate", "--help"])
    out = capsys.readouterr().out
    for expected in (
        "--list-styles", "--style", "--count", "--seed", "--out-dir", "--width", "--height",
        "--ink", "--background", "--font", "--padding", "chinese-running", "casual-scrawl",
        "missingGlyphs", "MISSING_GLYPH", "UNSUPPORTED_CHARACTER", "byte-identical",
    ):
        assert expected in out


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["sign"],
        ["sign", "a.pdf", "--bogus"],
        ["sign", "a.pdf", "--x", "abc"],
        ["sign", "a.pdf", "--page", "1.5"],
        ["frobnicate"],
        ["convert"],
    ],
)
def test_usage_errors_raise_instead_of_exiting(argv):
    with pytest.raises(CliUsageError):
        parse_arguments(argv)


def test_json_is_accepted_before_or_after_the_command():
    before = parse_arguments(["--json", "sign", "a.pdf", "--image", "i.png", *PLACEMENT])
    after = parse_arguments(["sign", "a.pdf", "--json", "--image", "i.png", *PLACEMENT])
    assert before.json is True and after.json is True
    assert getattr(parse_arguments(["convert", "a.docx"]), "json", False) is False


def test_sign_defaults():
    args = parse_arguments(["sign", "a.pdf", "--image", "i.png", *PLACEMENT])
    assert (args.input, args.output, args.invisible, args.pades, args.seed if hasattr(args, "seed") else None) == (
        "a.pdf", None, False, False, None,
    )


def test_generate_defaults():
    args = parse_arguments(["generate", "张伟"])
    assert (args.style, args.count, args.seed, args.out_dir, args.width, args.height, args.padding, args.font, args.list_styles) == (
        "auto", 1, None, ".", None, None, None, None, False,
    )
    assert parse_arguments(["generate", "--list-styles"]).text is None


def test_repeated_font_options_form_a_chain():
    args = parse_arguments(["generate", "x", "--font", "a.ttf", "--font", "b.otf"])
    assert args.font == ["a.ttf", "b.otf"]


def test_preview_help_explains_both_modes_the_coordinate_system_and_the_security(capsys):
    with pytest.raises(SystemExit):
        parse_arguments(["preview", "--help"])
    out = capsys.readouterr().out
    for expected in (
        "--page", "--x", "--y", "--width", "--height", "--image", "--scale", "--grid", "--ui",
        "--host", "--port", "--timeout", "--no-open",
        "1-based", "top-left", "CropBox", "/Rotate", "stretched", "upright",
        "'penyaku sign --image'", "temporary copy of INPUT", "written atomically", "--max-ppi",
        "draggable and resizable", "exit code 130",
        "127.0.0.1", "token", "refuses (403)", "exit codes", "130  interrupted",
    ):
        assert expected in out


def test_preview_defaults():
    args = parse_arguments(["preview", "a.pdf", "--image", "i.png", "--page", "1", "--ui"])
    assert (args.input, args.image, args.page, args.output, args.scale, args.grid, args.ui) == (
        "a.pdf", "i.png", 1, None, 2.0, False, True,
    )
    assert (args.x, args.y, args.width, args.height, args.host, args.port, args.timeout, args.no_open) == (
        None, None, None, None, "127.0.0.1", 0, None, None,
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["preview"],
        ["preview", "a.pdf", "--image", "i.png"],
        ["preview", "a.pdf", "--page", "1"],
        ["preview", "a.pdf", "--image", "i.png", "--page", "1", "--scale", "abc"],
        ["preview", "a.pdf", "--image", "i.png", "--page", "1.5"],
    ],
)
def test_preview_usage_errors_raise_instead_of_exiting(argv):
    with pytest.raises(CliUsageError):
        parse_arguments(argv)
