"""The module boundary rule (docs/architecture.md): each module imports only from `bears.core` and
itself, so any one can be turned off. E.g. Discovery's In Library marks read the core Library
tables and keep working with `BEARS_MODULE_LIBRARY_ENABLED=false`."""

import ast
from pathlib import Path

import pytest

MODULES = Path(__file__).resolve().parents[1] / "modules"


def _imported(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


@pytest.mark.parametrize(
    "module", sorted(p.name for p in MODULES.iterdir() if p.is_dir() and not p.name.startswith("_"))
)
def test_a_module_imports_no_other_module(module):
    foreign = {
        f"{path.relative_to(MODULES)}: {name}"
        for path in (MODULES / module).rglob("*.py")
        for name in _imported(path)
        if name.startswith("bears.modules.") and name.split(".")[2] != module
    }
    assert foreign == set()
