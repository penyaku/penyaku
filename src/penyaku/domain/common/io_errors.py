"""Translate operating system errors on files into the domain's input/output errors."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from penyaku.domain.common.errors import InputNotFoundError, InputUnreadableError


@contextmanager
def translated_read_errors(path: Path, role: str) -> Iterator[None]:
    """Turn ``OSError`` raised while reading ``path`` into a clear domain error."""
    try:
        yield
    except FileNotFoundError as error:
        raise InputNotFoundError(f"{role} not found: {path}") from error
    except OSError as error:
        raise InputUnreadableError(
            f"{role} cannot be read ({error.strerror or error}): {path}"
        ) from error
