"""Shared kernel: technical error bases common to both bounded contexts.

Only purely technical failures live here (files that cannot be read, output
paths that collide with the input). Nothing in this package expresses signing
or conversion business rules; those belong to ``domain/signing`` and
``domain/conversion``.
"""

from __future__ import annotations


class CoreCliError(Exception):
    """Base class of every failure the CLI reports with a stable ``code``."""

    code = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InputNotFoundError(CoreCliError):
    """A file (or other input) the command refers to does not exist."""

    code = "INPUT_NOT_FOUND"


class InputUnreadableError(CoreCliError):
    """An input exists but cannot be read (directory, permissions, ...)."""

    code = "INPUT_UNREADABLE"


class OutputConflictsWithInputError(CoreCliError):
    """The requested output path is the input document itself."""

    code = "OUTPUT_EQUALS_INPUT"


class OutputUnwritableError(CoreCliError):
    """The output location named on the command line cannot be written."""

    code = "OUTPUT_UNWRITABLE"
