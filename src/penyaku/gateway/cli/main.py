"""Entry point: parse, run the command, present the outcome, return the exit status."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from typing import Any

from penyaku.gateway.cli.commands.convert import run_convert
from penyaku.gateway.cli.commands.generate import run_generate
from penyaku.gateway.cli.commands.preview import run_preview
from penyaku.gateway.cli.commands.sign import run_sign
from penyaku.gateway.cli.error_mapper import ExitStatus, failure_message, map_failure
from penyaku.gateway.cli.parser import COMMANDS, CliUsageError, build_parser
from penyaku.gateway.cli.presenter import Presenter

INTERRUPTED = int(ExitStatus.INTERRUPTED)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    presenter = Presenter()
    try:
        args = build_parser().parse_args(arguments)
    except CliUsageError as error:
        command = next((name for name in COMMANDS if name in arguments), None)
        return _report(presenter, command, error, json_mode="--json" in arguments)

    command: str = args.command
    json_mode = bool(getattr(args, "json", False))
    try:
        _COMMANDS[command](args, presenter, json_mode)
    except KeyboardInterrupt:
        return INTERRUPTED
    except Exception as error:  # noqa: BLE001 - the CLI boundary reports every failure, it never crashes
        return _report(presenter, command, error, json_mode)
    return 0


def _sign(args: Any, presenter: Presenter, json_mode: bool) -> None:
    presenter.present_signed_pdf(run_sign(args), json_mode)


def _convert(args: Any, presenter: Presenter, json_mode: bool) -> None:
    presenter.present_converted_pdf(run_convert(args), json_mode)


def _generate(args: Any, presenter: Presenter, json_mode: bool) -> None:
    outcome = run_generate(args)
    if isinstance(outcome, tuple):
        presenter.present_artwork_styles(outcome, json_mode)
    else:
        presenter.present_generated_artwork(outcome, json_mode)


def _preview(args: Any, presenter: Presenter, json_mode: bool) -> None:
    presenter.present_preview(run_preview(args), json_mode)


def _mcp(args: Any, presenter: Presenter, json_mode: bool) -> None:
    # Imported lazily: importing the MCP gateway pulls in the composition root's
    # adapter module only now, so the other commands never pay for the SDK.
    from penyaku.gateway.mcp import run_mcp_server

    run_mcp_server()


_COMMANDS: dict[str, Callable[..., None]] = {
    "sign": _sign,
    "convert": _convert,
    "generate": _generate,
    "preview": _preview,
    "mcp": _mcp,
}


def _report(presenter: Presenter, command: str | None, error: BaseException, json_mode: bool) -> int:
    failure = map_failure(error)
    presenter.present_failure(command, failure, failure_message(error), json_mode)
    return int(failure.exit_status)
