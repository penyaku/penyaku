"""Process-wide settings: defaults and environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from penyaku.config.soffice import soffice_override_from_environment

DEFAULT_CONVERSION_TIMEOUT_SECONDS = 120.0
DEFAULT_PREVIEW_HOST = "127.0.0.1"
DEFAULT_PREVIEW_PORT = 0
"""0: the operating system picks a free port for the preview page."""


@dataclass(frozen=True)
class CoreCliSettings:
    """What the adapters need to know at run time."""

    soffice_override: Path | None = None
    preview_host: str = DEFAULT_PREVIEW_HOST
    preview_port: int = DEFAULT_PREVIEW_PORT
    preview_open_browser: bool = True

    def with_soffice_override(self, override: Path | None) -> CoreCliSettings:
        """A copy that prefers ``override`` (from ``--soffice``) over the environment."""
        if override is None:
            return self
        return replace(self, soffice_override=override)

    def with_preview_ui(self, host: str, port: int, open_browser: bool) -> CoreCliSettings:
        """A copy that serves the preview page on ``host:port`` and opens a browser when asked."""
        return replace(self, preview_host=host, preview_port=port, preview_open_browser=open_browser)


def settings_from_environment(environ: Mapping[str, str] | None = None) -> CoreCliSettings:
    """Settings as configured by the environment (``PENYAKU_SOFFICE``)."""
    source = os.environ if environ is None else environ
    return CoreCliSettings(soffice_override=soffice_override_from_environment(source))
