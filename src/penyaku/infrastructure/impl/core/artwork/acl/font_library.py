"""Font handling shared by the artwork adapters: bundled font files and loaded fonts.

Coverage is read with fontTools' cmap tables (Pillow cannot tell a missing
glyph from a ``.notdef`` box); rendering uses Pillow.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageFont
from PIL.ImageFont import FreeTypeFont

from penyaku.domain.artwork.errors import InvalidFontError
from penyaku.domain.common.io_errors import translated_read_errors


@dataclass(frozen=True)
class BundledFont:
    """A font shipped inside the package (all SIL OFL 1.1, see THIRD_PARTY_LICENSES.md)."""

    family: str
    directory: str
    file_name: str


# Order matters: it is the order in which fonts are tried as fallbacks.
BUNDLED_FONTS: tuple[BundledFont, ...] = (
    BundledFont("Zhi Mang Xing", "zhimangxing", "ZhiMangXing-Regular.ttf"),
    BundledFont("Long Cang", "longcang", "LongCang-Regular.ttf"),
    BundledFont("Great Vibes", "greatvibes", "GreatVibes-Regular.ttf"),
    BundledFont("Dancing Script", "dancingscript", "DancingScript[wght].ttf"),
    BundledFont("Caveat", "caveat", "Caveat[wght].ttf"),
    BundledFont("ZCOOL XiaoWei", "zcoolxiaowei", "ZCOOLXiaoWei-Regular.ttf"),
)

_ASSETS_PACKAGE = "penyaku.assets"


def bundled_font_path(font: BundledFont) -> Path:
    from importlib.resources import files

    return Path(str(files(_ASSETS_PACKAGE) / "fonts" / font.directory / font.file_name))


def bundled_fonts_by_family() -> dict[str, BundledFont]:
    return {font.family: font for font in BUNDLED_FONTS}


class LoadedFont:
    """A font file that is readable, with its cmap and a Pillow factory."""

    def __init__(self, family: str, path: Path, cmap: frozenset[int]) -> None:
        self.family = family
        self.path = path
        self._cmap = cmap
        self._sizes: dict[int, FreeTypeFont] = {}

    def can_draw(self, character: str) -> bool:
        return ord(character) in self._cmap

    def at_size(self, size: float) -> FreeTypeFont:
        rounded = max(1, round(size))
        font = self._sizes.get(rounded)
        if font is None:
            font = self._sizes[rounded] = ImageFont.truetype(str(self.path), rounded)
        return font


def load_font(path: Path) -> LoadedFont:
    """Open a font file and read its coverage; anything unusable becomes an ``InvalidFontError``."""
    with translated_read_errors(path, "font"):
        with path.open("rb") as stream:
            stream.read(4)
        try:
            with TTFont(path, fontNumber=0, lazy=True) as table:
                family = table["name"].getDebugName(1) or path.stem
                cmap = frozenset(table.getBestCmap() or {})
        except Exception as error:
            raise InvalidFontError(f"font file cannot be read as TrueType/OpenType: {path} ({error})") from None
        try:
            ImageFont.truetype(str(path), 24)
        except Exception as error:
            raise InvalidFontError(f"font file cannot be loaded by the renderer: {path} ({error})") from None
    if not cmap:
        raise InvalidFontError(f"font file has no characters: {path}")
    return LoadedFont(family=family, path=path, cmap=cmap)


def load_bundled_font(font: BundledFont) -> LoadedFont:
    return load_font(bundled_font_path(font))
