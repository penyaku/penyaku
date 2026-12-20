"""The bundled signature styles and how ``auto`` picks one."""

from __future__ import annotations

from dataclasses import dataclass

from penyaku.domain.artwork.errors import UnknownArtworkStyleError
from penyaku.domain.artwork.model.artwork_text import ArtworkText, TextScript

AUTO_STYLE = "auto"


@dataclass(frozen=True)
class ArtworkStyle:
    """One way of drawing a signature: an identity, a description and the fonts behind it.

    ``cjk_font`` and ``latin_font`` are the bundled font families that draw
    Chinese and Latin-script characters respectively; ``fonts`` lists them
    both (for reports). The generator owns the perturbation parameters.
    """

    id: str
    name: str
    description: str
    category: str
    scripts: tuple[str, ...]
    cjk_font: str
    latin_font: str

    @property
    def fonts(self) -> tuple[str, ...]:
        return (self.cjk_font, self.latin_font) if self.cjk_font != self.latin_font else (self.cjk_font,)


ARTWORK_STYLES: tuple[ArtworkStyle, ...] = (
    ArtworkStyle(
        id="chinese-running",
        name="中文行书手写",
        description="Flowing Chinese running-script handwriting with linked strokes and a forward lean.",
        category="handwriting",
        scripts=("cjk", "latin"),
        cjk_font="Zhi Mang Xing",
        latin_font="Dancing Script",
    ),
    ArtworkStyle(
        id="chinese-freehand",
        name="中文随性手写",
        description="Loose, brushy Chinese freehand with a wandering baseline and uneven ink.",
        category="handwriting",
        scripts=("cjk", "latin"),
        cjk_font="Long Cang",
        latin_font="Caveat",
    ),
    ArtworkStyle(
        id="english-calligraphy",
        name="英文花体",
        description="Ornate Latin calligraphy with swashes and a continuous baseline stroke.",
        category="calligraphy",
        scripts=("latin", "cjk"),
        cjk_font="Zhi Mang Xing",
        latin_font="Great Vibes",
    ),
    ArtworkStyle(
        id="english-cursive",
        name="英文连笔手写",
        description="Joined-up Latin cursive with a strong slant and lively baseline.",
        category="handwriting",
        scripts=("latin", "cjk"),
        cjk_font="Long Cang",
        latin_font="Dancing Script",
    ),
    ArtworkStyle(
        id="business-clean",
        name="简约商务",
        description="Restrained, legible strokes with only a hint of hand movement; suits CJK and Latin.",
        category="business",
        scripts=("cjk", "latin"),
        cjk_font="ZCOOL XiaoWei",
        latin_font="ZCOOL XiaoWei",
    ),
    ArtworkStyle(
        id="casual-scrawl",
        name="随性潦草",
        description="Quick, uneven scrawl: strong per-character rotation, tight spacing and ink variation.",
        category="casual",
        scripts=("cjk", "latin"),
        cjk_font="Long Cang",
        latin_font="Caveat",
    ),
)

AUTO_STYLE_BY_SCRIPT = {
    TextScript.CJK: "chinese-running",
    TextScript.MIXED: "chinese-running",
    TextScript.LATIN: "english-calligraphy",
}


def style_ids() -> tuple[str, ...]:
    return tuple(style.id for style in ARTWORK_STYLES)


def resolve_artwork_style(requested: str, text: ArtworkText) -> ArtworkStyle:
    """The style for ``requested``: ``auto`` follows the text's script deterministically."""
    wanted = AUTO_STYLE_BY_SCRIPT[text.script] if requested == AUTO_STYLE else requested
    for style in ARTWORK_STYLES:
        if style.id == wanted:
            return style
    raise UnknownArtworkStyleError(requested, style_ids())
