"""The tutorials must document the real CLI: every ``penyaku <command> --help`` block shown
in ``docs/tutorials/`` (or the docs index) is compared byte for byte with the CLI output,
relative links must resolve, and the docs index must list every tutorial.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

ROOT = Path(__file__).resolve().parents[3]
TUTORIALS = sorted((ROOT / "docs" / "tutorials").glob("*.md"))
INDEX = ROOT / "docs" / "README.md"
CAPTURE_ENVIRONMENT = {"COLUMNS": "80", "PYTHONUTF8": "1"}

_FENCE = re.compile(r"^```(\S*)\s*$")
_HELP_COMMAND = re.compile(r"^penyaku(?: [a-z]+)? --help$")
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_HEADING = re.compile(r"^# (.+)$", re.MULTILINE)


def _blocks(text: str) -> list[tuple[str, str]]:
    """Every fenced block as (info string, content), in document order."""
    blocks, info, lines = [], None, []
    for line in text.splitlines():
        fence = _FENCE.match(line)
        if info is None:
            if fence:
                info, lines = fence.group(1), []
        elif fence:
            blocks.append((info, "\n".join(lines)))
            info = None
        else:
            lines.append(line)
    return blocks


def _console_commands(path: Path) -> list[str]:
    """The commands shown with a ``$`` prompt in console blocks (no output)."""
    commands = []
    for info, content in _blocks(path.read_text(encoding="utf-8")):
        if info == "console" and content.startswith("$ "):
            commands.append(content.splitlines()[0][2:])
    return commands


def test_tutorial_help_blocks_are_what_the_cli_prints(run_cli: Callable[..., CliResult]) -> None:
    checked: list[str] = []
    for path in (*TUTORIALS, INDEX):
        for command in _console_commands(path):
            if not _HELP_COMMAND.match(command):
                continue
            args = command.split()[1:]  # drop "penyaku"
            result = run_cli(*args, env=CAPTURE_ENVIRONMENT)
            assert result.exit_code == 0 and result.stderr == "", (path, command, result)
            documented = next(
                content.splitlines()[1:]
                for info, content in _blocks(path.read_text(encoding="utf-8"))
                if info == "console" and content.splitlines()[0][2:] == command
            )
            assert "\n".join(documented) + "\n" == result.stdout, (
                f"{path.name}: the documented output of `{command}` differs from the CLI"
            )
            checked.append(command)
    for command in ("penyaku sign --help", "penyaku convert --help", "penyaku generate --help",
                    "penyaku preview --help", "penyaku mcp --help", "penyaku --help"):
        assert command in checked, f"no tutorial shows `{command}`"


@pytest.mark.parametrize("path", (*TUTORIALS, INDEX), ids=[p.name for p in (*TUTORIALS, INDEX)])
def test_relative_links_resolve(path: Path) -> None:
    for target in _LINK.findall(path.read_text(encoding="utf-8")):
        if "://" in target or target.startswith("#"):
            assert target.startswith("https://"), f"{path.name}: unexpected URL {target}"
            continue
        assert (path.parent / target.split("#")[0]).exists(), f"{path.name}: dead link {target}"


def test_the_index_lists_the_architecture_every_adr_and_every_tutorial() -> None:
    text = INDEX.read_text(encoding="utf-8")
    for relative in (
        "architecture.md",
        *(f"adr/{path.name}" for path in sorted((ROOT / "docs" / "adr").glob("*.md"))),
        *(f"tutorials/{path.name}" for path in TUTORIALS),
    ):
        assert f"]({relative})" in text or f"]({relative}#" in text, f"docs/README.md does not link {relative}"


@pytest.mark.parametrize("path", TUTORIALS, ids=[p.name for p in TUTORIALS])
def test_the_file_name_matches_the_title(path: Path) -> None:
    title = _HEADING.search(path.read_text(encoding="utf-8"))
    assert title, f"{path.name} has no level-1 heading"
    words = {word.lower() for word in re.split(r"[\W_]+", path.stem) if word}
    title_words = {word.lower() for word in re.split(r"[\W_]+", title.group(1)) if word}
    assert words <= title_words, f"{path.name}: the title {title.group(1)!r} does not match the file name"
