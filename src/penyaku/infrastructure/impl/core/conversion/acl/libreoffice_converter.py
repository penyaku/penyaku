"""LibreOffice adapter of the conversion port."""

from __future__ import annotations

import io
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from penyaku.config.soffice import find_soffice
from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.conversion.errors import (
    ConversionEngineNotFoundError,
    ConversionFailedError,
    ConversionTimedOutError,
)
from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)
from penyaku.infrastructure.impl.core.common.atomic_output import write_atomically

# Keep stderr excerpts short: they only serve to explain a non-zero exit.
_ENGINE_OUTPUT_TAIL = 500


class LibreOfficeDocumentConversionClient:
    """``DocumentConversionClient`` that drives a headless LibreOffice.

    Each conversion runs in its own temporary workspace with its own user
    profile, so concurrent conversions never share a profile or collide on
    file names, and nothing is written next to the user's document.
    """

    def __init__(self, soffice_override: Path | None = None) -> None:
        self._soffice_override = soffice_override

    def convert_to_pdf(self, request: ConversionRequest, timeout: ConversionTimeout) -> int:
        soffice = self._resolve_soffice()
        with tempfile.TemporaryDirectory(prefix="penyaku-convert-") as workspace_name:
            workspace = Path(workspace_name)
            source = self._stage_source(request.source.path, workspace)
            produced = self._run_soffice(soffice, workspace, source, timeout)
            pdf_bytes = produced.read_bytes()
            page_count = _count_pages(pdf_bytes, request.source.path)
        write_atomically(request.output, lambda stream: stream.write(pdf_bytes))
        return page_count

    def _resolve_soffice(self) -> Path:
        override = self._soffice_override
        soffice = find_soffice(override)
        if soffice is None:
            if override is not None:
                raise ConversionEngineNotFoundError(
                    f"LibreOffice executable not found or not executable: {override}"
                )
            raise ConversionEngineNotFoundError(
                "LibreOffice (soffice) was not found on PATH or in its usual "
                "installation locations; install it or point --soffice / "
                "PENYAKU_SOFFICE at the soffice executable"
            )
        return soffice

    @staticmethod
    def _stage_source(source: Path, workspace: Path) -> Path:
        """Copy the document into the workspace, keeping its name and extension."""
        staged = workspace / source.name
        with translated_read_errors(source, "input document"):
            shutil.copyfile(source, staged)
        return staged

    @staticmethod
    def _run_soffice(soffice: Path, workspace: Path, source: Path, timeout: ConversionTimeout) -> Path:
        command = [
            str(soffice),
            "--headless",
            "--norestore",
            f"-env:UserInstallation={(workspace / 'profile').as_uri()}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(workspace),
            str(source),
        ]
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            _, stderr = process.communicate(timeout=timeout.seconds)
        except subprocess.TimeoutExpired:
            _kill_process_group(process)
            raise ConversionTimedOutError(
                f"LibreOffice did not convert {source.name} within {timeout.seconds:g} s"
            ) from None
        if process.returncode != 0:
            raise ConversionFailedError(
                f"LibreOffice exited with status {process.returncode} while converting "
                f"{source.name}: {_tail(stderr)}"
            )
        produced = workspace / f"{source.stem}.pdf"
        if not produced.is_file() or produced.stat().st_size == 0:
            raise ConversionFailedError(
                f"LibreOffice produced no PDF for {source.name} (expected {produced.name})"
            )
        return produced


def _count_pages(pdf_bytes: bytes, source: Path) -> int:
    """The PDF must start with ``%PDF-`` and be parseable; otherwise the conversion failed."""
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ConversionFailedError(
            f"LibreOffice output for {source.name} is not a PDF document"
        )
    try:
        return len(PdfReader(io.BytesIO(pdf_bytes)).pages)
    except (PdfReadError, ValueError, TypeError) as error:
        raise ConversionFailedError(
            f"LibreOffice output for {source.name} is not a readable PDF ({error})"
        ) from None


def _kill_process_group(process: subprocess.Popen) -> None:
    """Kill soffice and everything it spawned (it runs in its own session)."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def _tail(output: bytes | None) -> str:
    text = (output or b"").decode("utf-8", errors="replace").strip()
    if len(text) > _ENGINE_OUTPUT_TAIL:
        text = "..." + text[-_ENGINE_OUTPUT_TAIL:]
    return text
