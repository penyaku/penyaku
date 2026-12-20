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
from penyaku.domain.signing.application.param.sign_pdf_param import SignedPdf
from penyaku.domain.signing.model.signature_request import SignatureKind
from penyaku.gateway.cli.error_mapper import USAGE, Failure
from penyaku.gateway.cli.parser import PROGRAM

SIGN = "sign"
CONVERT = "convert"
GENERATE = "generate"


class Presenter:
    def __init__(self, stdout: TextIO | None = None, stderr: TextIO | None = None) -> None:
        self._stdout = sys.stdout if stdout is None else stdout
        self._stderr = sys.stderr if stderr is None else stderr

    def present_signed_pdf(self, result: SignedPdf, json_mode: bool) -> None:
        self._success(
            SIGN,
            json_mode,
            payload={
                "input": str(result.source),
                "output": str(result.output),
                "signatureKind": result.kind.value,
                "visible": result.visible,
                "page": result.page,
                "pageCount": result.page_count,
            },
            status=self._signature_status(result),
        )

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
        if failure.category == USAGE and command is not None:
            self._stderr.write(f'(run "{PROGRAM} {command} --help" for usage)\n')

    def _success(self, command: str, json_mode: bool, payload: dict, status: str) -> None:
        if json_mode:
            self._emit({"ok": True, "command": command, **payload})
        else:
            self._stdout.write(f"{payload['output']}\n")
            self._stderr.write(f"{status}\n")

    def _emit(self, document: dict) -> None:
        self._stdout.write(json.dumps(document, ensure_ascii=False) + "\n")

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
