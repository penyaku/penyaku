"""Penyaku: PDF signing, placement preview, Office-to-PDF conversion and signature artwork generation."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("penyaku")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0.0.0+uninstalled"
