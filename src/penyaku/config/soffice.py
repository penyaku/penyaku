"""Where the LibreOffice executable comes from: parameter > ``PENYAKU_SOFFICE`` > autodetection."""

from __future__ import annotations

import shutil
from collections.abc import Mapping
from pathlib import Path

SOFFICE_ENVIRONMENT_VARIABLE = "PENYAKU_SOFFICE"

# Names searched on PATH, then the usual installation locations on macOS and Windows.
SOFFICE_COMMAND_NAMES = ("soffice", "libreoffice")
SOFFICE_KNOWN_LOCATIONS = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
)


def soffice_override_from_environment(environ: Mapping[str, str]) -> Path | None:
    """The ``PENYAKU_SOFFICE`` value as a path, or ``None`` when unset or empty."""
    value = environ.get(SOFFICE_ENVIRONMENT_VARIABLE, "").strip()
    return Path(value) if value else None


def find_soffice(override: Path | None) -> Path | None:
    """Locate a runnable soffice, or return ``None`` when there is none.

    An explicit override may be a path or a bare command name; it is used
    as-is and is never replaced by autodetection when it does not work.
    """
    if override is not None:
        return _which(override)
    for candidate in (*SOFFICE_COMMAND_NAMES, *SOFFICE_KNOWN_LOCATIONS):
        found = _which(Path(candidate))
        if found is not None:
            return found
    return None


def _which(candidate: Path) -> Path | None:
    found = shutil.which(str(candidate))
    return None if found is None else Path(found)
