"""The text a signature picture is drawn from, and what makes it acceptable."""

from __future__ import annotations

import enum
import unicodedata
from dataclasses import dataclass

from penyaku.domain.artwork.errors import (
    EmptyTextError,
    TextTooLongError,
    UnsupportedCharacterError,
)

MAX_TEXT_LENGTH = 40
"""A signature longer than this stops being legible at the default width."""

# Unicode general categories a signature may contain: letters, digits,
# punctuation, the plain space, combining marks and a few plain symbols.
_ALLOWED_CATEGORY_PREFIXES = ("L", "N", "P", "M")
_ALLOWED_SYMBOL_CATEGORIES = ("Sm", "Sc")
_SPACE = " "


class TextScript(enum.Enum):
    """Which writing system(s) the text uses; decides the default style."""

    CJK = "cjk"
    LATIN = "latin"
    MIXED = "mixed"


def is_cjk(character: str) -> bool:
    code = ord(character)
    return (
        0x2E80 <= code <= 0x9FFF      # CJK radicals, kana, bopomofo, han
        or 0xF900 <= code <= 0xFAFF   # CJK compatibility ideographs
        or 0xFF00 <= code <= 0xFFEF   # full-width forms
        or 0x30000 <= code <= 0x323AF  # CJK extension
    )


@dataclass(frozen=True)
class ArtworkText:
    """Normalised, validated signature text.

    Normalisation: Unicode NFC, runs of whitespace collapsed to one space,
    surrounding whitespace removed. Control characters, line breaks, emoji and
    other symbols are refused outright; glyph coverage is checked later by
    the generator.
    """

    value: str

    @classmethod
    def from_user_input(cls, raw: str) -> ArtworkText:
        # Line breaks, tabs, non-breaking spaces and other invisible characters
        # are refused even though normalisation would turn them into spaces.
        for character in raw:
            if character != _SPACE and (character.isspace() or unicodedata.category(character).startswith("C")):
                raise UnsupportedCharacterError(
                    f"character {character!r} (U+{ord(character):04X}) is not allowed in a "
                    "signature text; use letters, digits, ordinary punctuation and single spaces"
                )
        value = _normalise(raw)
        if not value:
            raise EmptyTextError("signature text is empty; pass a name or short text")
        if len(value) > MAX_TEXT_LENGTH:
            raise TextTooLongError(len(value), MAX_TEXT_LENGTH)
        for character in value:
            _ensure_supported(character)
        return cls(value=value)

    def __str__(self) -> str:
        return self.value

    @property
    def characters(self) -> tuple[str, ...]:
        """The characters that need a glyph (spaces excluded)."""
        return tuple(character for character in self.value if character != _SPACE)

    @property
    def script(self) -> TextScript:
        cjk = any(is_cjk(character) for character in self.value)
        # Punctuation belongs to neither script; only letters and digits decide.
        other = any(
            character != _SPACE
            and not is_cjk(character)
            and unicodedata.category(character)[0] in ("L", "N")
            for character in self.value
        )
        if cjk and other:
            return TextScript.MIXED
        return TextScript.CJK if cjk else TextScript.LATIN

    @property
    def slug(self) -> str:
        """A filesystem-safe, predictable rendition used for the output file name."""
        cleaned = "".join(
            "-"
            if character in _FORBIDDEN_IN_FILE_NAMES or character.isspace()
            else character
            for character in self.value
        )
        while "--" in cleaned:
            cleaned = cleaned.replace("--", "-")
        return cleaned.strip("-")[:24] or "signature"


_FORBIDDEN_IN_FILE_NAMES = set('\\/:*?"<>|')


def _normalise(raw: str) -> str:
    collapsed = " ".join(unicodedata.normalize("NFC", raw).split())
    return collapsed.strip()


def _ensure_supported(character: str) -> None:
    category = unicodedata.category(character)
    supported = (
        character == _SPACE
        or (category[0] in _ALLOWED_CATEGORY_PREFIXES and category != "Me")
        or category in _ALLOWED_SYMBOL_CATEGORIES
    )
    if not supported:
        raise UnsupportedCharacterError(
            f"character {character!r} (U+{ord(character):04X}, category {category}) "
            "is not allowed in a signature text; use letters, digits, ordinary "
            "punctuation and single spaces"
        )
