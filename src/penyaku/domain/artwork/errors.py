"""Errors of the artwork (signature picture) bounded context; ``code`` is the stable CLI error code."""

from __future__ import annotations

from penyaku.domain.common.errors import CoreCliError


class ArtworkError(CoreCliError):
    """Base class of artwork failures (all of them are correctable by the caller)."""


class EmptyTextError(ArtworkError):
    """The text to draw is empty or only whitespace."""

    code = "EMPTY_TEXT"


class TextTooLongError(ArtworkError):
    """The text has more characters than a signature can legibly hold."""

    code = "TEXT_TOO_LONG"

    def __init__(self, length: int, maximum: int) -> None:
        super().__init__(f"signature text has {length} characters, at most {maximum} are allowed")
        self.length = length
        self.maximum = maximum


class UnsupportedCharacterError(ArtworkError):
    """The text contains a character that is not a letter, digit or ordinary punctuation."""

    code = "UNSUPPORTED_CHARACTER"


class MissingGlyphError(ArtworkError):
    """No available font can draw one or more characters of the text."""

    code = "MISSING_GLYPH"

    def __init__(self, characters: tuple[str, ...], fonts: tuple[str, ...]) -> None:
        listing = ", ".join(repr(character) for character in characters)
        super().__init__(
            f"no font can draw {listing} (tried: {', '.join(fonts)}); "
            "remove the character or supply a font that has it with --font"
        )
        self.characters = characters


class UnknownArtworkStyleError(ArtworkError):
    """The requested style id is not one of the bundled styles."""

    code = "UNKNOWN_STYLE"

    def __init__(self, requested: str, known: tuple[str, ...]) -> None:
        super().__init__(
            f"unknown style {requested!r}; choose one of: {', '.join(known)} (or auto)"
        )
        self.requested = requested


class InvalidArtworkOptionError(ArtworkError):
    """A numeric option (count, seed, size, padding, colour) is out of range or malformed.

    Unlike the other errors the ``code`` is chosen by the raiser so scripts can
    tell the options apart (``INVALID_COUNT``, ``INVALID_SEED``, ...).
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class InvalidFontError(ArtworkError):
    """A font file exists but is not a loadable TrueType/OpenType font."""

    code = "INVALID_FONT"
