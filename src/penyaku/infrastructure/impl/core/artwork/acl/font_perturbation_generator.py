"""Font-and-perturbation adapter of the artwork generator port.

Owns everything font related so the renderer stays a pure function: it loads
the user's fonts, builds the fallback chain of the chosen style, resolves
every character to the first font that can draw it (refusing characters no
font knows) and renders one picture per candidate seed.
"""

from __future__ import annotations

from dataclasses import dataclass

from penyaku.domain.artwork.errors import MissingGlyphError
from penyaku.domain.artwork.model.artwork_style import (
    ArtworkStyle,  # noqa: F401 (re-exported for readers of the chain)
)
from penyaku.domain.artwork.model.artwork_text import is_cjk
from penyaku.domain.artwork.model.generated_artwork import (
    ArtworkImage,
    GeneratedArtwork,
)
from penyaku.domain.artwork.model.signature_artwork_request import (
    SignatureArtworkRequest,
)
from penyaku.infrastructure.impl.core.artwork.acl.font_library import (
    BUNDLED_FONTS,
    LoadedFont,
    bundled_fonts_by_family,
    load_bundled_font,
    load_font,
)
from penyaku.infrastructure.impl.core.artwork.acl.perturbation_renderer import (
    PROFILES,
    Glyph,
    PerturbationProfile,
    encode_png,
    render_signature,
)

SPACE = " "
CJK = "cjk"
LATIN = "latin"


def script_of(character: str) -> str:
    return CJK if is_cjk(character) else LATIN


class FontChain:
    """The fonts a character may be drawn with, in the order they are tried.

    Order: the user's fonts, the style's font for the character's script, the
    style's other font, then every remaining bundled font. The *primary* font
    of a character is the first of these, and anything else is a fallback
    that gets reported.
    """

    def __init__(self, request: SignatureArtworkRequest) -> None:
        self.user_fonts = tuple(load_font(path) for path in request.font_paths)
        bundled = bundled_fonts_by_family()
        style = request.style
        self.style_fonts = {
            CJK: load_bundled_font(bundled[style.cjk_font]),
            LATIN: load_bundled_font(bundled[style.latin_font]),
        }
        self.others = tuple(
            load_bundled_font(font)
            for font in BUNDLED_FONTS
            if font.family not in style.fonts
        )

    def for_character(self, character: str) -> tuple[LoadedFont, ...]:
        script = script_of(character)
        primary = self.style_fonts[script]
        secondary = self.style_fonts[LATIN if script == CJK else CJK]
        ordered: list[LoadedFont] = []
        for font in (*self.user_fonts, primary, secondary, *self.others):
            if font not in ordered:
                ordered.append(font)
        return tuple(ordered)

    def primary_for(self, character: str) -> LoadedFont:
        if self.user_fonts:
            return self.user_fonts[0]
        return self.style_fonts[script_of(character)]

    @property
    def families(self) -> tuple[str, ...]:
        return tuple(font.family for font in (*self.user_fonts, *self.style_fonts.values(), *self.others))


@dataclass(frozen=True)
class _Resolved:
    glyphs: tuple[Glyph, ...]
    missing_glyphs: tuple[str, ...]
    fallback_fonts: tuple[str, ...]
    used_fonts: tuple[str, ...]


class FontPerturbationArtworkGenerator:
    """``SignatureArtworkGeneratorClient`` drawing with bundled OFL fonts and seeded perturbation."""

    def generate(self, request: SignatureArtworkRequest) -> GeneratedArtwork:
        chain = FontChain(request)
        resolved = resolve_glyphs(request.text.value, chain)
        profile = PROFILES[request.style.id]
        images = tuple(
            _render(request, resolved, profile, seed) for seed in request.candidate_seeds
        )
        return GeneratedArtwork(images=images)


def resolve_glyphs(text: str, chain: FontChain) -> _Resolved:
    """Assign each character to the first font that can draw it; refuse characters none can."""
    glyphs: list[Glyph] = []
    missing: list[str] = []
    fallbacks: list[str] = []
    used: list[str] = []
    undrawable: list[str] = []
    for character in text:
        if character == SPACE:
            glyphs.append(Glyph(character, None))
            continue
        font = next((candidate for candidate in chain.for_character(character) if candidate.can_draw(character)), None)
        if font is None:
            undrawable.append(character)
            continue
        if font.family not in used:
            used.append(font.family)
        if font is not chain.primary_for(character):
            if character not in missing:
                missing.append(character)
            if font.family not in fallbacks:
                fallbacks.append(font.family)
        glyphs.append(Glyph(character, font))
    if undrawable:
        raise MissingGlyphError(tuple(dict.fromkeys(undrawable)), chain.families)
    return _Resolved(tuple(glyphs), tuple(missing), tuple(fallbacks), tuple(used))


def _render(
    request: SignatureArtworkRequest,
    resolved: _Resolved,
    profile: PerturbationProfile,
    seed: int,
) -> ArtworkImage:
    picture = render_signature(
        resolved.glyphs, profile, seed, request.palette, request.size, request.padding
    )
    return ArtworkImage(
        png=encode_png(picture),
        width=picture.width,
        height=picture.height,
        seed=seed,
        missing_glyphs=resolved.missing_glyphs,
        fallback_fonts=resolved.fallback_fonts,
        used_fonts=resolved.used_fonts,
    )
