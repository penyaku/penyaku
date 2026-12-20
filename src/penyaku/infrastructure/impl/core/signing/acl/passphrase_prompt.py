"""Ask the signer for a passphrase on the terminal."""

from __future__ import annotations

import getpass
import sys

from penyaku.domain.signing.errors import PassphraseRequiredError
from penyaku.domain.signing.model.credentials import SecretPassphrase

_PROMPT = "Passphrase for the private key: "


class TerminalPassphrasePromptClient:
    """``PassphrasePromptClient`` that reads the passphrase from the controlling terminal.

    The prompt goes to stderr; nothing is ever echoed.
    """

    def ask_passphrase(self) -> SecretPassphrase:
        if not sys.stdin.isatty():
            raise PassphraseRequiredError(
                "the private key needs a passphrase but stdin is not an interactive "
                "terminal; provide the passphrase through a password file or an "
                "environment variable instead"
            )
        try:
            value = getpass.getpass(_PROMPT, stream=sys.stderr)
        except (EOFError, KeyboardInterrupt):
            raise PassphraseRequiredError("no passphrase was entered") from None
        return SecretPassphrase(value)
