"""The npm launcher (npm/) mirrors the PyPI package: same name, same version, no code."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NPM = ROOT / "npm"

MANIFEST = json.loads((NPM / "package.json").read_text(encoding="utf-8"))


def _pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_npm_version_is_the_pypi_version():
    assert MANIFEST["version"] == _pyproject()["project"]["version"]


def test_the_npm_package_is_the_unscoped_launcher():
    assert MANIFEST["name"] == "penyaku"
    assert MANIFEST["license"] == "MIT"
    assert MANIFEST["bin"] == {"penyaku": "./bin.js"}
    assert (NPM / "bin.js").is_file()
    # the launcher ships nothing but itself: no runtime dependencies, a minimal file set
    assert MANIFEST.get("dependencies") is None
    assert sorted(MANIFEST["files"]) == ["README.md", "bin.js"]
    assert MANIFEST["engines"] == {"node": ">=18"}
    assert MANIFEST["repository"]["url"].endswith("github.com/penyaku/penyaku.git")
    assert MANIFEST["bugs"]["url"] == "https://github.com/penyaku/penyaku/issues"
    assert MANIFEST["homepage"] == "https://www.penyaku.com/"


def test_the_launcher_starts_penyaku_from_pypi_with_uvx():
    source = (NPM / "bin.js").read_text(encoding="utf-8")
    assert "uvx" in source and "penyaku==" in source
    # stdio must be inherited: the stdio MCP server cannot tolerate a polluted stream
    assert 'stdio: "inherit"' in source
    # a missing uv is reported on stderr, never installed silently
    assert "is required" in source and "https://www.penyaku.com/" in source
    for signal in ("SIGINT", "SIGTERM"):
        assert f'"{signal}"' in source
