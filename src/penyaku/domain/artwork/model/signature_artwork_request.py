"""The signature artwork request: what to draw, how, and with which fonts."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from penyaku.domain.artwork.errors import InvalidArtworkOptionError
from penyaku.domain.artwork.model.artwork_palette import ArtworkColor, ArtworkPalette
from penyaku.domain.artwork.model.artwork_seed import (
    MAX_SEED,
    derive_candidate_seed,
    valid_seed,
)
from penyaku.domain.artwork.model.artwork_size import DEFAULT_WIDTH, ArtworkSize
from penyaku.domain.artwork.model.artwork_style import ArtworkStyle
from penyaku.domain.artwork.model.artwork_text import ArtworkText

MAX_COUNT = 20
DEFAULT_INK = ArtworkColor(0x11, 0x11, 0x11)


@dataclass(frozen=True)
class SignatureArtworkRequest:
    """Everything a generation run needs, guarding the rules that make it well formed.

    ``seed`` is the base seed; candidate ``i`` of ``count`` is drawn with
    ``candidate_seed(i)``, derived deterministically so a run can be repeated.
    ``font_paths`` are user-supplied fonts tried before the style's own fonts.
    """

    text: ArtworkText
    style: ArtworkStyle
    seed: int
    count: int = 1
    palette: ArtworkPalette = ArtworkPalette(ink=DEFAULT_INK)
    size: ArtworkSize = ArtworkSize(width=DEFAULT_WIDTH, height=None)
    padding: int | None = None
    font_paths: tuple[Path, ...] = field(default=())

    def __post_init__(self) -> None:
        if not valid_seed(self.seed):
            raise InvalidArtworkOptionError(
                "INVALID_SEED",
                f"seed must be a whole number between 0 and {MAX_SEED}, got {self.seed!r}",
            )
        if (
            isinstance(self.count, bool)
            or not isinstance(self.count, int)
            or not 1 <= self.count <= MAX_COUNT
        ):
            raise InvalidArtworkOptionError(
                "INVALID_COUNT",
                f"count must be a whole number between 1 and {MAX_COUNT}, got {self.count!r}",
            )

    def candidate_seed(self, index: int) -> int:
        return derive_candidate_seed(self.seed, index)

    @property
    def candidate_seeds(self) -> tuple[int, ...]:
        return tuple(self.candidate_seed(index) for index in range(self.count))

    def file_name(self, seed: int) -> str:
        """Predictable output file name: ``<slug>-<style>-<seed>.png``."""
        return f"{self.text.slug}-{self.style.id}-{seed}.png"
