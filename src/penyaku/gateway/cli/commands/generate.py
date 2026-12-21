"""``penyaku generate``: command line arguments in, signature pictures out."""

from __future__ import annotations

import argparse
from pathlib import Path

from penyaku.composition import build_generate_signature_artwork
from penyaku.domain.artwork.application.generate_signature_artwork import (
    GenerateSignatureArtwork,
)
from penyaku.domain.artwork.application.param.generate_signature_artwork_param import (
    GeneratedSignatureArtwork,
    GenerateSignatureArtworkParam,
)
from penyaku.domain.artwork.model.artwork_palette import ArtworkPalette
from penyaku.domain.artwork.model.artwork_seed import random_seed
from penyaku.domain.artwork.model.artwork_size import (
    DEFAULT_WIDTH,
    ArtworkSize,
    parse_padding,
)
from penyaku.domain.artwork.model.artwork_style import (
    ArtworkStyle,
    resolve_artwork_style,
)
from penyaku.domain.artwork.model.artwork_text import ArtworkText
from penyaku.domain.artwork.model.signature_artwork_request import (
    SignatureArtworkRequest,
)
from penyaku.domain.common.errors import OutputUnwritableError
from penyaku.gateway.cli.parser import CliUsageError


def run_generate(
    args: argparse.Namespace,
) -> GeneratedSignatureArtwork | tuple[ArtworkStyle, ...]:
    """Translate the parsed arguments into an artwork request and run the ``GenerateSignatureArtwork`` use case."""
    if args.list_styles:
        return GenerateSignatureArtwork.list_styles()
    if args.text is None:
        raise CliUsageError("TEXT is required unless --list-styles is given")
    out_dir = _absolute(args.out_dir)
    if not out_dir.is_dir():
        raise OutputUnwritableError(
            f"output directory {out_dir} does not exist; create it first, e.g. mkdir -p {out_dir}"
        )

    text = ArtworkText.from_user_input(args.text)
    request = SignatureArtworkRequest(
        text=text,
        style=resolve_artwork_style(args.style, text),
        seed=random_seed() if args.seed is None else args.seed,
        count=args.count,
        palette=ArtworkPalette.from_options(args.ink, args.background),
        size=_size(args),
        padding=parse_padding(args.padding),
        font_paths=tuple(_absolute(path) for path in args.font or ()),
    )
    return build_generate_signature_artwork().generate(
        GenerateSignatureArtworkParam(request=request, output_directory=out_dir)
    )


def _size(args: argparse.Namespace) -> ArtworkSize:
    if args.width is None and args.height is None:
        return ArtworkSize(width=DEFAULT_WIDTH, height=None)
    return ArtworkSize(width=args.width, height=args.height)


def _absolute(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()
