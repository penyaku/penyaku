"""How long the interactive preview waits for a decision."""

from __future__ import annotations

import math
from dataclasses import dataclass

from penyaku.domain.signing.errors import InvalidPreviewTimeoutError


@dataclass(frozen=True)
class PreviewTimeout:
    """Seconds the interactive preview waits for the position to be confirmed or cancelled."""

    seconds: float

    def __post_init__(self) -> None:
        if not isinstance(self.seconds, (int, float)) or isinstance(self.seconds, bool) \
                or not math.isfinite(self.seconds) or self.seconds <= 0:
            raise InvalidPreviewTimeoutError(
                f"timeout must be a positive number of seconds, got {self.seconds!r}"
            )
