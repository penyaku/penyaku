"""Dependency licence audit as a test: every installed dependency must be permissively licensed.

The audit reads ``uv.lock`` (the reproducible resolution) and the installed
distributions' metadata. The one documented exception is ``certifi`` (MPL-2.0),
an unavoidable transitive dependency of PyHanko's certificate validator; see
ADR 0005 and THIRD_PARTY_LICENSES.md.
"""

from __future__ import annotations

import importlib.metadata as md
import re
import tomllib
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]

PERMISSIVE_IDENTIFIERS = {
    "MIT", "MIT-0", "MIT-CMU", "Apache-2.0", "Apache 2.0", "BSD-2-Clause", "BSD-3-Clause",
    "PSF-2.0", "Python Software Foundation License", "Apache Software License", "MIT License",
    "BSD License",
}
# Packages that are only installed on other platforms (markers in the lock); their
# licences were read from the PyPI metadata at audit time (ADR 0005).
PLATFORM_CONDITIONAL_LICENSES = {
    "tzdata": "Apache-2.0",
    "colorama": "BSD-3-Clause",
    "pywin32": "Python Software Foundation License",
    "httpx2-jsfetch": "BSD-3-Clause",
}
# Packages whose metadata names its licences in prose ("BSD-3-Clause, Apache-2.0, dependency licenses")
# instead of an SPDX expression. The expression is the one the licence texts shipped inside the wheel
# state (LICENSES/Apache-2.0.txt and LICENSES/BSD-3-Clause.txt, "Apache-2.0 OR BSD-3-Clause" in
# REUSE.toml); see ADR 0008. tests below assert that those texts are really installed.
AUDITED_LICENSE_EXPRESSIONS = {"pypdfium2": "Apache-2.0 OR BSD-3-Clause"}
DOCUMENTED_EXCEPTIONS = {
    "certifi": "MPL-2.0",
}
COPYLEFT = re.compile(r"\b(A?GPL|MPL|CDDL|EPL|EUPL|LGPL|SSPL|Commons Clause)\b", re.IGNORECASE)


def _lock_packages() -> dict[str, dict]:
    lock = tomllib.loads((PROJECT / "uv.lock").read_text(encoding="utf-8"))
    return {package["name"]: package for package in lock["package"]}


def _closure(packages: dict[str, dict], names) -> set[str]:
    seen: set[str] = set()
    pending = list(names)
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        pending.extend(dep["name"] for dep in packages[name].get("dependencies", []) if dep["name"] in packages)
    return seen


def _license_of(name: str) -> str:
    if name in AUDITED_LICENSE_EXPRESSIONS:
        return AUDITED_LICENSE_EXPRESSIONS[name]
    try:
        metadata = md.distribution(name.replace("-", "_").lower()).metadata
    except md.PackageNotFoundError:
        return PLATFORM_CONDITIONAL_LICENSES[name]
    expression = metadata.get("License-Expression")
    if expression:
        return expression
    classifiers = [c.split(" :: ")[-1] for c in metadata.get_all("Classifier") or [] if c.startswith("License")]
    return (metadata.get("License") or "").strip().split("\n")[0] or "; ".join(classifiers)


def _identifiers(expression: str) -> set[str]:
    return {part.strip() for part in re.split(r"\s+(?:OR|AND|WITH)\s+|;", expression) if part.strip()}


def test_runtime_and_dev_dependencies_are_permissively_licensed():
    packages = _lock_packages()
    root = packages["penyaku"]
    runtime = _closure(packages, [dep["name"] for dep in root["dependencies"]])
    dev = _closure(packages, [dep["name"] for deps in root["dev-dependencies"].values() for dep in deps]) - runtime
    assert "pyhanko" in runtime and "fonttools" in runtime and "pytest" in dev
    violations = []
    for name in sorted(runtime | dev):
        expression = _license_of(name)
        if name in DOCUMENTED_EXCEPTIONS:
            assert DOCUMENTED_EXCEPTIONS[name] == expression, (name, expression)
            continue
        unknown = _identifiers(expression) - PERMISSIVE_IDENTIFIERS
        if unknown or COPYLEFT.search(expression):
            violations.append((name, expression, sorted(unknown)))
    assert violations == [], violations


def test_the_only_copyleft_exception_is_documented():
    packages = _lock_packages()
    root = packages["penyaku"]
    runtime = _closure(packages, [dep["name"] for dep in root["dependencies"]])
    copyleft = [name for name in runtime if COPYLEFT.search(_license_of(name))]
    assert copyleft == ["certifi"]
    assert "certifi" in (PROJECT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")


def test_the_page_renderer_ships_the_licence_texts_it_was_audited_from():
    """pypdfium2 carries prose instead of an SPDX expression, and PDFium's own third-party notices travel in its wheel."""
    distribution = md.distribution("pypdfium2")
    assert "Apache-2.0" in distribution.metadata.get("License") and "BSD-3-Clause" in distribution.metadata.get("License")
    shipped = {str(path) for path in distribution.files}

    def text_of(suffix: str) -> str:
        matches = [path for path in shipped if path.endswith(suffix)]
        assert len(matches) == 1, suffix
        return distribution.locate_file(matches[0]).read_text(encoding="utf-8")

    assert "Apache License" in text_of("licenses/LICENSES/Apache-2.0.txt")
    assert "Redistribution and use in source and binary forms" in text_of("licenses/LICENSES/BSD-3-Clause.txt")
    pdfium = text_of("licenses/BUILD_LICENSES/pdfium.txt")
    assert "Copyright 2014 The PDFium Authors" in pdfium and "Redistribution and use in source and binary forms" in pdfium
