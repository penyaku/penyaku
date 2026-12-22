"""The READMEs document the real CLI: help texts, --version, --list-styles, exit codes and styles are compared with it."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from penyaku.domain.artwork.errors import InvalidArtworkOptionError
from penyaku.domain.artwork.model.artwork_style import ARTWORK_STYLES
from penyaku.domain.common.errors import CoreCliError
from penyaku.gateway.cli.error_mapper import map_failure
from penyaku.gateway.cli.parser import CliUsageError
from tests.conftest import CliResult

ROOT = Path(__file__).resolve().parents[3]
GITHUB_BASE = "https://github.com/penyaku/penyaku/blob/main/"
READMES = (ROOT / "README.md", ROOT / "README_ZH.md")
README_NAMES = {path.name for path in READMES}

# Command line shown in the READMEs -> its arguments. The READMEs reproduce the output of each, captured like a
# terminal 80 columns wide (argparse wraps its help to the terminal width).
DOCUMENTED = {
    "penyaku --version": ("--version",),
    "penyaku --help": ("--help",),
    "penyaku sign --help": ("sign", "--help"),
    "penyaku convert --help": ("convert", "--help"),
    "penyaku generate --help": ("generate", "--help"),
    "penyaku generate --list-styles": ("generate", "--list-styles"),
    "penyaku preview --help": ("preview", "--help"),
}
CAPTURE_ENVIRONMENT = {"COLUMNS": "80", "PYTHONUTF8": "1"}

LANGUAGE_SWITCH = {
    ROOT / "README.md": "English | [简体中文](https://github.com/penyaku/penyaku/blob/main/README_ZH.md)",
    ROOT / "README_ZH.md": "[English](https://github.com/penyaku/penyaku/blob/main/README.md) | 简体中文",
}
MAINTENANCE_NOTE = {
    ROOT / "README.md": "update `README.md` and `README_ZH.md` together",
    ROOT / "README_ZH.md": "同时修改 `README.md` 与 `README_ZH.md`",
}

_FENCE = re.compile(r"^```(\S*)\s*$")
_STABLE_CODE = re.compile(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
_OPTION = re.compile(r"(?<![\w-])--?[a-z][\w-]*")
_JSON_FIELD = re.compile(r"\b[a-z]+[A-Z][A-Za-z0-9]*\b")


def _partition(markdown: str) -> tuple[str, list[tuple[str, str]]]:
    """The text outside code fences, and every fenced block as (info string, content), in document order."""
    prose: list[str] = []
    blocks: list[tuple[str, str]] = []
    info: str | None = None
    lines: list[str] = []
    for line in markdown.splitlines():
        fence = _FENCE.match(line)
        if info is None:
            if fence:
                info, lines = fence.group(1), []
            else:
                prose.append(line)
        elif fence:
            blocks.append((info, "\n".join(lines)))
            info = None
        else:
            lines.append(line)
    return "\n".join(prose), blocks


def _console_outputs(markdown: str) -> dict[str, str]:
    """Command line -> printed output, for every console block that starts with a ``$ `` prompt."""
    outputs = {}
    for info, content in _partition(markdown)[1]:
        if info == "console" and content.startswith("$ "):
            command, _, output = content.partition("\n")
            outputs[command[2:]] = output
    return outputs


def _links(markdown: str) -> set[str]:
    return set(re.findall(r"\]\(([^)\s]+)\)", markdown))


def _vocabulary(prose: str) -> set[str]:
    """Options, stable error codes, environment variables and JSON fields named in inline code: never translated."""
    spans = " ".join(re.findall(r"`([^`\n]+)`", prose))
    return set(_OPTION.findall(spans)) | set(_STABLE_CODE.findall(spans)) | set(_JSON_FIELD.findall(spans))


def _error_instances() -> list[BaseException]:
    """One instance of every error the CLI can report, including the codes the artwork options choose when raised."""
    classes, pending = [], [CoreCliError]
    while pending:
        cls = pending.pop()
        classes.append(cls)
        pending.extend(cls.__subclasses__())
    # The code is a class attribute, so the instances are created without running __init__.
    instances: list[BaseException] = [cls.__new__(cls) for cls in classes if "code" in cls.__dict__]
    source = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "src" / "penyaku" / "domain").rglob("*.py"))
    instances += [InvalidArtworkOptionError(code, "message") for code in sorted(set(re.findall(r'InvalidArtworkOptionError\(\s*"([A-Z_]+)"', source)))]
    instances.append(CliUsageError("message"))
    return instances


def _exit_codes_of_the_cli() -> dict[int, tuple[str, set[str]]]:
    """Exit status -> (category, stable error codes): what the CLI reports for every error it can raise."""
    table = {0: ("—", set())}
    for error in _error_instances():
        failure = map_failure(error)
        category, codes = table.setdefault(int(failure.exit_status), (failure.category, set()))
        codes.add(failure.code)
    return table


def _exit_code_table(markdown: str) -> dict[int, tuple[str, set[str]]]:
    """Exit status -> (category, stable error codes) as the exit code table of the README lists them."""
    table = {}
    for line in markdown.splitlines():
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) == 4 and re.fullmatch(r"`\d+`", cells[0]):
            table[int(cells[0].strip("`"))] = (cells[2].strip("`"), set(_STABLE_CODE.findall(cells[3])))
    return table


def test_documented_command_output_is_what_the_cli_prints(run_cli: Callable[..., CliResult]) -> None:
    def capture(argv: tuple[str, ...]) -> str:
        result = run_cli(*argv, env=CAPTURE_ENVIRONMENT)
        assert result.exit_code == 0 and result.stderr == "", result
        return result.stdout

    with ThreadPoolExecutor(max_workers=len(DOCUMENTED)) as pool:
        printed = dict(zip(DOCUMENTED, pool.map(capture, DOCUMENTED.values()), strict=True))
    for readme in READMES:
        documented = _console_outputs(readme.read_text(encoding="utf-8"))
        for command, output in printed.items():
            assert command in documented, f"{readme.name} does not show the output of `{command}`"
            # A fenced block holds the output without its final newline.
            assert documented[command] + "\n" == output, f"{readme.name}: the documented output of `{command}` differs"


def test_exit_code_table_lists_every_stable_error_code_under_its_status() -> None:
    expected = _exit_codes_of_the_cli()
    for readme in READMES:
        assert _exit_code_table(readme.read_text(encoding="utf-8")) == expected, readme.name


def test_style_table_lists_the_bundled_styles_and_their_samples() -> None:
    for readme in READMES:
        markdown = readme.read_text(encoding="utf-8")
        for style in ARTWORK_STYLES:
            row = re.search(rf"^\| `{re.escape(style.id)}` \|(.*)$", markdown, re.MULTILINE)
            assert row, f"{readme.name}: no row for style {style.id}"
            for expected in (style.name, style.category, *style.fonts):
                assert expected in row.group(1), f"{readme.name}: the row of {style.id} does not mention {expected}"
            for language in ("zh", "en"):
                sample = f"docs/examples/signatures/{style.id}-{language}.png"
                # the READMEs link the sample with the absolute GitHub URL (the
                # relative form breaks on the PyPI page)
                linked = f"]({sample})" in row.group(1) or f"]({GITHUB_BASE}{sample})" in row.group(1)
                assert linked and (ROOT / sample).is_file(), f"{readme.name}: the row of {style.id} does not link the existing sample {sample}"


def test_chinese_readme_mirrors_the_english_one() -> None:
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    chinese = (ROOT / "README_ZH.md").read_text(encoding="utf-8")
    english_prose, english_blocks = _partition(english)
    chinese_prose, _ = _partition(chinese)
    # The example signer is "John Smith" in the English README and "张伟" in the
    # Chinese one (intentionally); the commands themselves must stay identical.
    english_for_comparison = english.replace("John Smith", "张伟").replace("John-Smith-", "张伟-")
    # The Chinese README keeps "Zhang San" for that example command by design.
    chinese_for_comparison = chinese.replace('"Zhang San"', '"张伟"')
    _, english_blocks = _partition(english_for_comparison)
    _, chinese_blocks = _partition(chinese_for_comparison)
    for english_block, chinese_block in zip(english_blocks, chinese_blocks):
        english_info, english_content = english_block
        chinese_info, chinese_content = chinese_block
        if english_info == chinese_info == "json" and _is_generate_envelope(english_content):
            # The JSON example shows real output for its text, and the default
            # style, metrics and fonts legitimately differ between the texts.
            assert _generate_shape(english_content) == _generate_shape(chinese_content), "the generate JSON envelope differs in structure"
        else:
            assert english_block == chinese_block, "the code blocks differ"


def _is_generate_envelope(block: str) -> bool:
    return block.startswith('{"ok": true, "command": "generate"')


def _generate_shape(block: str) -> tuple:
    document = json.loads(block)
    return (tuple(document.keys()), tuple(tuple(image.keys()) for image in document["images"]))
    assert re.findall(r"^(#+) ", english_prose, re.MULTILINE) == re.findall(r"^(#+) ", chinese_prose, re.MULTILINE), "the heading structure differs"
    assert _vocabulary(english_prose) == _vocabulary(chinese_prose), "an option, error code or JSON field is named in one README only"
    # the language switch points at the other README (by name or GitHub URL)
    mirror_links = README_NAMES | {f"{GITHUB_BASE}{name}" for name in README_NAMES}
    assert _links(english) - mirror_links == _links(chinese) - mirror_links, "the links differ"


@pytest.mark.parametrize("readme", READMES, ids=[path.name for path in READMES])
def test_relative_links_resolve(readme: Path) -> None:
    for target in _links(readme.read_text(encoding="utf-8")):
        assert "://" in target or (ROOT / target).exists(), f"{readme.name}: dead link {target}"


def test_links_that_break_on_the_pypi_page_are_absolute_github_urls() -> None:
    for readme in READMES:
        for target in _links(readme.read_text(encoding="utf-8")):
            if target.startswith(("docs/", "src/", "tests/", "README")) or target == "THIRD_PARTY_LICENSES.md":
                assert target.startswith(GITHUB_BASE), f"{readme.name}: {target} would break on the PyPI page"


def test_readmes_link_to_each_other_and_ask_for_joint_maintenance() -> None:
    for readme in READMES:
        text = readme.read_text(encoding="utf-8")
        assert LANGUAGE_SWITCH[readme] in text.splitlines()[:5], readme.name
        # the joint-maintenance note lives in the development section, not the first screen
        head = text.split("## Development and testing" if readme.name == "README.md" else "## 开发与测试")[1]
        assert any(MAINTENANCE_NOTE[readme] in line for line in head.splitlines()[:6]), readme.name
