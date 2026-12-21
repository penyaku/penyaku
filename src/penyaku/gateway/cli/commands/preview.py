"""``penyaku preview``: command line arguments in, a composite picture or a confirmed placement out."""

from __future__ import annotations

import argparse
from pathlib import Path

from penyaku.composition import build_preview_signature_placement
from penyaku.config.settings import (
    DEFAULT_PREVIEW_HOST,
    DEFAULT_PREVIEW_PORT,
    CoreCliSettings,
    settings_from_environment,
)
from penyaku.domain.signing.application.param.preview_signature_placement_param import (
    ChoosePlacementParam,
    ChosenPlacement,
    PreviewParam,
    SignaturePreview,
)
from penyaku.domain.signing.model.image_resolution import MaxPpi
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureRequest
from penyaku.gateway.cli.parser import CliUsageError


def run_preview(args: argparse.Namespace) -> SignaturePreview | ChosenPlacement:
    """Translate the parsed arguments into a preview request and run the ``PreviewSignaturePlacement`` use case."""
    source = _absolute(args.input)
    image = _absolute(args.image)
    scale = RenderScale(args.scale)
    placement = _placement(args)
    if args.ui:
        return build_preview_signature_placement(_ui_settings(args)).choose_placement(
            ChoosePlacementParam(
                source=source,
                page=args.page,
                image=image,
                placement=placement,
                scale=scale,
                timeout=None if args.timeout is None else PreviewTimeout(args.timeout),
            )
        )
    _reject_ui_only_options(args)
    request = SignatureRequest(
        source=source,
        output=PreviewParam.default_output(source) if args.output is None else _absolute(args.output),
        image=image,
        placement=placement,
        max_ppi=MaxPpi(args.max_ppi),
    )
    return build_preview_signature_placement().preview(
        PreviewParam(request=request, scale=scale, grid=args.grid)
    )


def _placement(args: argparse.Namespace) -> SignaturePlacement | None:
    """The rectangle: all four options or none; none is only allowed in interactive mode (it is centred then)."""
    values = (args.x, args.y, args.width, args.height)
    if all(value is None for value in values):
        if not args.ui:
            raise CliUsageError("--x, --y, --width and --height are required unless --ui is given")
        return None
    if any(value is None for value in values):
        raise CliUsageError("--x, --y, --width and --height must be given together")
    return SignaturePlacement(page=args.page, x=args.x, y=args.y, width=args.width, height=args.height)


def _ui_settings(args: argparse.Namespace) -> CoreCliSettings:
    if args.output is not None:
        raise CliUsageError("--output cannot be combined with --ui")
    if args.grid:
        raise CliUsageError("--grid cannot be combined with --ui")
    if not 0 <= args.port <= 65535:
        raise CliUsageError("--port must be 0-65535")
    return settings_from_environment().with_preview_ui(args.host, args.port, open_browser=not args.no_open)


def _reject_ui_only_options(args: argparse.Namespace) -> None:
    if (
        args.host != DEFAULT_PREVIEW_HOST
        or args.port != DEFAULT_PREVIEW_PORT
        or args.timeout is not None
        or args.no_open
    ):
        raise CliUsageError("--host, --port, --timeout and --no-open need --ui")


def _absolute(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()
