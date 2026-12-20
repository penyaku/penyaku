"""Resolve the passphrase sources ``--password-file`` and ``--password-env``."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.errors import PassphraseRequiredError
from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.gateway.cli.parser import CliUsageError

STDIN = "-"


def resolve_passphrase(
    password_file: str | None,
    password_env: str | None,
    environ: Mapping[str, str] | None = None,
) -> SecretPassphrase | None:
    """The passphrase the user supplied through a file or an environment variable, if any.

    Both options are mutually exclusive. When neither is given the use case may
    still prompt on the terminal. An environment variable that is unset or empty
    is a missing passphrase (a signing failure), not a missing input file.
    """
    source = os.environ if environ is None else environ
    if password_file is not None and password_env is not None:
        raise CliUsageError("--password-file and --password-env are mutually exclusive")
    if password_file is not None:
        return SecretPassphrase(_read_password_file(password_file))
    if password_env is not None:
        value = source.get(password_env)
        if not value:
            raise PassphraseRequiredError(
                f"environment variable {password_env} is not set or empty (--password-env); "
                "set it or use --password-file"
            )
        return SecretPassphrase(value)
    return None


def _read_password_file(path_name: str) -> str:
    if path_name == STDIN:
        return _strip_trailing_newline(sys.stdin.read(), "<stdin>")
    path = Path(path_name)
    with translated_read_errors(path, "password file"):
        text = path.read_text(encoding="utf-8")
    return _strip_trailing_newline(text, str(path))


def _strip_trailing_newline(text: str, source: str) -> str:
    if text.endswith("\n"):
        text = text[:-1]
    if text.endswith("\r"):
        text = text[:-1]
    if not text.strip():
        raise CliUsageError(f"password source is empty: {source}")
    return text
