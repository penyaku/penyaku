"""Architecture rules enforced on the source tree (imports), not on conventions."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "src" / "penyaku"
assert (SOURCE / "domain").is_dir(), SOURCE
DOMAIN = SOURCE / "domain"
DOMAIN_PACKAGE = "penyaku.domain"
STDLIB_ROOTS = set(sys.stdlib_module_names)
CONTEXTS = ("signing", "conversion", "artwork")
THIRD_PARTY_ROOTS = {"pyhanko", "pyhanko_certvalidator", "pypdf", "pypdfium2", "PIL", "fontTools", "cryptography"}


def _python_files_under(directory: Path) -> list[Path]:
    files = sorted(directory.rglob("*.py"))
    assert files, f"no python files under {directory}"
    return files


def _imported_modules(module: Path) -> set[str]:
    """Full dotted names of every module the file imports (``import a.b`` gives ``a.b``)."""
    tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
    return modules


def _is_stdlib(module: str) -> bool:
    return module.split(".")[0] in STDLIB_ROOTS


def _is_inside(package: str, module: str) -> bool:
    return module == package or module.startswith(package + ".")


def _outside(modules: set[str], allowed) -> set[str]:
    return {module for module in modules if not allowed(module)}


def test_domain_imports_only_the_standard_library_and_itself():
    for module in _python_files_under(DOMAIN):
        offenders = _outside(_imported_modules(module), lambda name: _is_stdlib(name) or _is_inside(DOMAIN_PACKAGE, name))
        assert offenders == set(), module


@pytest.mark.parametrize("context", CONTEXTS)
def test_bounded_contexts_do_not_share_models(context):
    others = tuple(f"{DOMAIN_PACKAGE}.{name}" for name in CONTEXTS if name != context)
    for module in _python_files_under(DOMAIN / context):
        imported = _imported_modules(module)
        assert not [name for name in imported if any(_is_inside(other, name) for other in others)], module


def test_shared_kernel_holds_only_technical_errors_and_helpers():
    common = DOMAIN / "common"
    assert {path.name for path in common.glob("*.py")} == {
        "__init__.py", "errors.py", "paths.py", "io_errors.py",
    }
    kernel = f"{DOMAIN_PACKAGE}.common"
    for module in _python_files_under(common):
        allowed = lambda name: _is_stdlib(name) or _is_inside(kernel, name)  # noqa: E731
        assert _outside(_imported_modules(module), allowed) == set(), module


@pytest.mark.parametrize("context", CONTEXTS)
def test_application_services_know_no_technology(context):
    package = f"{DOMAIN_PACKAGE}.{context}"
    for module in _python_files_under(DOMAIN / context / "application"):
        offenders = _outside(_imported_modules(module), lambda name: _is_stdlib(name) or _is_inside(package, name) or name == DOMAIN_PACKAGE)
        assert offenders == set(), module


def test_infrastructure_never_imports_the_gateway():
    for module in _python_files_under(SOURCE / "infrastructure"):
        assert not [name for name in _imported_modules(module) if _is_inside("penyaku.gateway", name)], module


def test_only_the_composition_root_wires_infrastructure():
    infrastructure = SOURCE / "infrastructure"
    for module in _python_files_under(SOURCE):
        if module.name == "composition.py" or infrastructure in module.parents:
            continue
        assert not [name for name in _imported_modules(module) if _is_inside("penyaku.infrastructure", name)], module


def test_composition_root_wires_every_use_case():
    text = (SOURCE / "composition.py").read_text(encoding="utf-8")
    for use_case in ("SignPdf", "ConvertToPdf", "GenerateSignatureArtwork", "PreviewSignaturePlacement"):
        assert use_case in text


def test_gateway_cli_touches_technology_only_through_the_domain_and_composition_root():
    for module in _python_files_under(SOURCE / "gateway"):
        imported = _imported_modules(module)
        assert _outside(imported, lambda name: _is_stdlib(name) or _is_inside("penyaku", name)) == set(), module
        assert not [name for name in imported if name.split(".")[0] in THIRD_PARTY_ROOTS], module
