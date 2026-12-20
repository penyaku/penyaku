"""ArtworkText: normalisation, validation rules and slugs."""

from __future__ import annotations

import pytest

from penyaku.domain.artwork.errors import (
    EmptyTextError,
    TextTooLongError,
    UnsupportedCharacterError,
)
from penyaku.domain.artwork.model.artwork_text import (
    MAX_TEXT_LENGTH,
    ArtworkText,
    TextScript,
)


@pytest.mark.parametrize(
    "raw",
    ["张伟", "Zhang San", "张伟 Zhang Wei 2024", "2024", "O'Neil", "Jean-Pierre", "王小明", "アオキ", "José", "1,000"],
)
def test_letters_digits_and_ordinary_punctuation_are_accepted(raw):
    assert str(ArtworkText.from_user_input(raw)) == raw


def test_text_is_normalised():
    text = ArtworkText.from_user_input("  Zhang   San ")
    assert text.value == "Zhang San"
    assert ArtworkText.from_user_input("e\u0301").value == "é"


@pytest.mark.parametrize("raw", ["", "   "])
def test_empty_or_blank_text_is_refused(raw):
    with pytest.raises(EmptyTextError) as excinfo:
        ArtworkText.from_user_input(raw)
    assert excinfo.value.code == "EMPTY_TEXT"


def test_too_long_text_is_refused():
    with pytest.raises(TextTooLongError) as excinfo:
        ArtworkText.from_user_input("a" * (MAX_TEXT_LENGTH + 1))
    assert excinfo.value.code == "TEXT_TOO_LONG"
    assert str(ArtworkText.from_user_input("a" * MAX_TEXT_LENGTH)) == "a" * MAX_TEXT_LENGTH


@pytest.mark.parametrize(
    "raw",
    [
        "张伟\nZhang",
        "a\tb",
        "a\rb",
        "hi 😀",
        "❤️",
        "☀",
        "x\u200by",
        "\u0000",
        "\ud800",
        "\u00a0",
    ],
)
def test_control_characters_emoji_and_symbols_are_refused(raw):
    with pytest.raises(UnsupportedCharacterError) as excinfo:
        ArtworkText.from_user_input(raw)
    assert excinfo.value.code == "UNSUPPORTED_CHARACTER"


@pytest.mark.parametrize(
    ("raw", "script"),
    [("张伟", TextScript.CJK), ("Zhang San", TextScript.LATIN), ("2024", TextScript.LATIN), ("张伟 Zhang", TextScript.MIXED), ("张伟！?", TextScript.CJK)],
)
def test_script_detection(raw, script):
    assert ArtworkText.from_user_input(raw).script is script


def test_characters_skip_spaces():
    assert ArtworkText.from_user_input("Zhang  San").characters == tuple("ZhangSan")


@pytest.mark.parametrize(
    ("raw", "slug"),
    [
        ("Zhang San", "Zhang-San"),
        ("张伟", "张伟"),
        ('a/b\\c:d*e?f"g<h>i|j', "a-b-c-d-e-f-g-h-i-j"),
        ("a" * 40, "a" * 24),
        ("--", "signature"),
    ],
)
def test_slug_is_filesystem_safe_and_predictable(raw, slug):
    assert ArtworkText.from_user_input(raw).slug == slug
