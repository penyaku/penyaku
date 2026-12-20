"""Atomic file output: the target is either the previous file or the complete new one."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from penyaku.domain.common.errors import OutputUnwritableError


def write_atomically(target: Path, write: Callable[[BinaryIO], None]) -> None:
    """Stream ``write`` into a sibling temporary file, then rename it over ``target``.

    Nothing is left behind when writing fails, and readers of ``target`` never
    observe a partially written file.
    """
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            dir=target.parent, prefix=f".{target.name}.", suffix=".part"
        )
    except OSError as error:
        raise OutputUnwritableError(
            f"cannot create output file {_describe(error)}: {target.parent}"
        ) from error

    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        # mkstemp creates the file readable by its owner only; a finished output
        # gets the permissions a normally created file would have.
        os.chmod(temporary_path, 0o666 & ~_umask())
        os.replace(temporary_path, target)
    except OSError as error:
        _discard(temporary_path)
        raise OutputUnwritableError(
            f"cannot write output {_describe(error)}: {target}"
        ) from error
    except BaseException:
        _discard(temporary_path)
        raise


def _umask() -> int:
    umask = os.umask(0)
    os.umask(umask)
    return umask


def _describe(error: OSError) -> str:
    reason = error.strerror or error.filename or str(error)
    return f"({reason})"


def _discard(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass
