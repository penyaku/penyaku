"""Turn use case results and failures into stdout/stderr text.

Human mode: the absolute output path on stdout (one line, script friendly),
a short status line on stderr. JSON mode: exactly one JSON object on stdout
and the human error on stderr for failures.
"""

from __future__ import annotations

import json
import sys
from typing import TextIO

from penyaku.domain.artwork.application.param.generate_signature_artwork_param import (
    GeneratedSignatureArtwork,
)
from penyaku.domain.artwork.model.artwork_style import ArtworkStyle
from penyaku.domain.conversion.application.param.convert_to_pdf_param import (
    ConvertedPdf,
)
from penyaku.domain.signing.application.param.preview_signature_placement_param import (
    ChosenPlacement,
    SignaturePreview,
)
from penyaku.domain.signing.application.param.sign_pdf_param import SignedPdf
from penyaku.domain.signing.model.image_resolution import pixels_needed, suggested_placement
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureKind
from penyaku.gateway.cli.error_mapper import USAGE, Failure
from penyaku.gateway.cli.parser import PROGRAM

SIGN = "sign"
CONVERT = "convert"
GENERATE = "generate"
PREVIEW = "preview"


def sign_arguments(page: int, placement: SignaturePlacement) -> str:
    """The placement as ``penyaku sign`` arguments; numbers are printed exactly, without trailing zeros."""
    return " ".join(
        f"--{name} {_number(value)}"
        for name, value in (
            ("page", page),
            ("x", placement.x),
            ("y", placement.y),
            ("width", placement.width),
            ("height", placement.height),
        )
    )


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


class Presenter:
    def __init__(self, stdout: TextIO | None = None, stderr: TextIO | None = None) -> None:
        self._stdout = sys.stdout if stdout is None else stdout
        self._stderr = sys.stderr if stderr is None else stderr

    def present_signed_pdf(self, result: SignedPdf, json_mode: bool) -> None:
        payload: dict = {
            "input": str(result.source),
            "output": str(result.output),
            "signatureKind": result.kind.value,
            "visible": result.visible,
            "page": result.page,
            "pageCount": result.page_count,
        }
        if result.image_resolution is not None:
            payload.update(self._image_payload(result.image_resolution, result.image_warnings))
        self._success(SIGN, json_mode, payload=payload, status=self._signature_status(result))
        if result.image_warnings:
            self._write_image_warnings(result.image_warnings, result.image_resolution, result.image_rectangle_pt)

    def present_converted_pdf(self, result: ConvertedPdf, json_mode: bool) -> None:
        self._success(
            CONVERT,
            json_mode,
            payload={
                "input": str(result.source),
                "output": str(result.output),
                "pages": result.page_count,
            },
            status=f"converted {result.source} -> {result.output} ({self._pages(result.page_count)})",
        )

    def present_preview(self, result: SignaturePreview | ChosenPlacement, json_mode: bool) -> None:
        """A composite picture (the default mode) or the placement confirmed on the interactive page."""
        if isinstance(result, ChosenPlacement):
            self.present_chosen_placement(result, json_mode)
        else:
            self.present_signature_preview(result, json_mode)

    def present_signature_preview(self, result: SignaturePreview, json_mode: bool) -> None:
        placement = result.placement
        payload: dict = {
            "input": str(result.source),
            "page": result.page,
            "pageCount": result.page_count,
            "output": str(result.output),
            "imageWidth": result.image_width,
            "imageHeight": result.image_height,
            "pageWidth": result.page_width,
            "pageHeight": result.page_height,
            "x": placement.x,
            "y": placement.y,
            "width": placement.width,
            "height": placement.height,
            "scale": result.scale.value,
            "grid": result.grid,
        }
        if result.image_resolution is not None:
            payload.update(self._image_payload(result.image_resolution, result.image_warnings))
        self._success(
            PREVIEW,
            json_mode,
            payload=payload,
            status=(
                f"preview of the image signature on page {result.page} of {result.page_count}, "
                f"{placement.describe()} -> {result.output}"
            ),
        )
        if result.image_warnings:
            self._write_image_warnings(result.image_warnings, result.image_resolution, result.image_rectangle_pt)

    def present_chosen_placement(self, result: ChosenPlacement, json_mode: bool) -> None:
        placement = result.placement
        if json_mode:
            self._emit(
                {
                    "ok": True,
                    "command": PREVIEW,
                    "input": str(result.source),
                    "page": result.page,
                    "pageCount": result.page_count,
                    "x": placement.x,
                    "y": placement.y,
                    "width": placement.width,
                    "height": placement.height,
                }
            )
        else:
            # The line is ready to be pasted after the image: penyaku sign INPUT --image PATH <line>
            self._stdout.write(sign_arguments(result.page, placement) + "\n")
            self._stderr.write(
                f"confirmed on page {result.page} of {result.page_count}: {placement.describe()}\n"
            )

    def present_artwork_styles(self, styles: tuple[ArtworkStyle, ...], json_mode: bool) -> None:
        if json_mode:
            self._emit(
                {
                    "ok": True,
                    "command": GENERATE,
                    "styles": [
                        {
                            "id": style.id,
                            "name": style.name,
                            "description": style.description,
                            "category": style.category,
                            "scripts": list(style.scripts),
                            "fonts": list(style.fonts),
                        }
                        for style in styles
                    ],
                }
            )
            return
        for style in styles:
            self._stdout.write(
                f"{style.id:<18} {style.name}  [{style.category}; {'+'.join(style.scripts)}]  "
                f"fonts: {', '.join(style.fonts)}\n"
            )
            self._stdout.write(f"{'':<18} {style.description}\n")

    def present_generated_artwork(self, result: GeneratedSignatureArtwork, json_mode: bool) -> None:
        if json_mode:
            self._emit(
                {
                    "ok": True,
                    "command": GENERATE,
                    "text": result.text,
                    "style": result.style.id,
                    "seed": result.seed,
                    "count": len(result.images),
                    "images": [
                        {
                            "path": str(artwork.path),
                            "style": result.style.id,
                            "seed": artwork.image.seed,
                            "width": artwork.image.width,
                            "height": artwork.image.height,
                            "missingGlyphs": list(artwork.image.missing_glyphs),
                            "fallbackFonts": list(artwork.image.fallback_fonts),
                            "usedFonts": list(artwork.image.used_fonts),
                        }
                        for artwork in result.images
                    ],
                }
            )
        else:
            for artwork in result.images:
                self._stdout.write(f"{artwork.path}\n")
        for artwork in result.images:
            if artwork.image.missing_glyphs:
                self._stderr.write(
                    f"warning: {', '.join(repr(c) for c in artwork.image.missing_glyphs)} "
                    f"drawn with fallback fonts ({', '.join(artwork.image.fallback_fonts)})\n"
                )
        if not json_mode:
            summary = f"generated {len(result.images)} signature picture(s) for {result.text!r} " \
                f"in style {result.style.id} (base seed {result.seed}) -> {result.images[0].path.parent}"
            self._stderr.write(f"{summary}\n")

    def present_failure(
        self, command: str | None, failure: Failure, message: str, json_mode: bool
    ) -> None:
        if json_mode:
            self._emit(
                {
                    "ok": False,
                    "command": command,
                    "error": {
                        "code": failure.code,
                        "category": failure.category,
                        "message": message,
                    },
                }
            )
        prefix = PROGRAM if command is None else f"{PROGRAM} {command}"
        self._stderr.write(f"{prefix}: error: {message}\n")
        if failure.category == USAGE:
            target = f"{PROGRAM} {command} --help" if command else f"{PROGRAM} --help"
            self._stderr.write(f'(run "{target}" for usage)\n')

    def _success(self, command: str, json_mode: bool, payload: dict, status: str) -> None:
        if json_mode:
            self._emit({"ok": True, "command": command, **payload})
        else:
            self._stdout.write(f"{payload['output']}\n")
            self._stderr.write(f"{status}\n")

    def _emit(self, document: dict) -> None:
        self._stdout.write(json.dumps(document, ensure_ascii=False) + "\n")

    def _write_image_warnings(self, warnings: tuple[str, ...], resolution, rectangle_pt) -> None:
        """One stderr line per image warning, with the numbers needed to fix it."""
        if resolution is None or rectangle_pt is None:
            return
        width_px, height_px = resolution.size_px
        x_ppi, y_ppi = resolution.ppi
        rectangle_text = f"{rectangle_pt[0]:g}x{rectangle_pt[1]:g} pt"
        for code in warnings:
            if code == "low-resolution":
                self._stderr.write(
                    f"warning: image is low-resolution ({width_px}x{height_px} px over {rectangle_text} = "
                    f"{x_ppi:.0f}x{y_ppi:.0f} ppi; 72 ppi needs at least "
                    f"{pixels_needed(72, rectangle_pt[0])}x{pixels_needed(72, rectangle_pt[1])} px, "
                    f"144 ppi {pixels_needed(144, rectangle_pt[0])}x{pixels_needed(144, rectangle_pt[1])} px)\n"
                )
            elif code == "stretched":
                width, height = suggested_placement((width_px, height_px), rectangle_pt)
                self._stderr.write(
                    f"warning: image is stretched ({width_px}x{height_px} px, aspect {width_px / height_px:.2f}, "
                    f"into a {rectangle_text} rectangle, aspect {rectangle_pt[0] / rectangle_pt[1]:.2f}); "
                    f"keep the image's aspect with --width {width:g} --height {height:g}\n"
                )
            else:  # resampled
                self._stderr.write(
                    f"warning: image was resampled to {width_px}x{height_px} px (imagePpi in the JSON)\n"
                )

    @staticmethod
    def _image_payload(resolution, warnings: tuple[str, ...]) -> dict:
        """The three resolution keys shared by sign and preview."""
        return {
            "imageSizePx": list(resolution.size_px),
            "imagePpi": [round(axis, 1) for axis in resolution.ppi],
            "imageWarnings": list(warnings),
        }

    @staticmethod
    def _signature_status(result: SignedPdf) -> str:
        if not result.visible:
            description = f"certificate signature (invisible), {Presenter._pages(result.page_count)}"
        elif result.kind is SignatureKind.IMAGE:
            description = (
                f"image signature on page {result.page} of {result.page_count}, "
                f"{Presenter._pages(result.page_count)}"
            )
        else:
            description = (
                f"visible certificate signature on page {result.page} of {result.page_count}"
            )
        return f"{description} -> {result.output}"

    @staticmethod
    def _pages(count: int) -> str:
        return f"{count} page" if count == 1 else f"{count} pages"
