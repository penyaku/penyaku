"""CHANGELOG.md and pyproject.toml tell the same version story: the newest release section matches the package version."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SECTION = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}$", re.MULTILINE)


def _pyproject_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


def test_the_newest_changelog_section_is_the_package_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = SECTION.findall(changelog)
    assert sections, "CHANGELOG.md has no '## [X.Y.Z] - YYYY-MM-DD' section"
    # newest section first, '## [Unreleased]' above them never matches
    assert sections[0] == _pyproject_version()
