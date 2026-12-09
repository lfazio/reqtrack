"""TU_REQTRACK_0060_a — inspection automatisée de l'organisation du code et des tests."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "reqtrack"
TEST_NAME = re.compile(r"^test_T(?P<level>[UIVA])_REQTRACK_\d{4}_[a-z]_\w+$")
LEVEL_OF_DIR = {"unit": "U", "integration": "I", "validation": "V", "acceptance": "A"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_TU_REQTRACK_0060_a_no_tkinter_outside_gui():
    for path in PKG.rglob("*.py"):
        if "gui" in path.relative_to(PKG).parts:
            continue
        assert "tkinter" not in _imports(path), path


def test_TU_REQTRACK_0060_a_platform_checks_only_in_system():
    for path in PKG.rglob("*.py"):
        if path.name == "system.py":
            continue
        assert "sys.platform" not in path.read_text(encoding="utf-8"), path


def test_TU_REQTRACK_0060_a_packaging():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.10"' in text
    assert 'reqtrack = "reqtrack.cli:main"' in text
    for sub in ("core", "extractors"):
        assert (PKG / sub / "__init__.py").is_file()


def test_TU_REQTRACK_0060_a_test_naming_convention():
    """Chaque fonction de test porte l'identifiant d'un cas du niveau de son répertoire
    (TU : unit, TI : integration, TV : validation, TA : acceptance)."""
    found = set()
    for path in (ROOT / "tests").rglob("test_*.py"):
        level = LEVEL_OF_DIR[path.relative_to(ROOT / "tests").parts[0]]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                m = TEST_NAME.match(node.name)
                assert m and m.group("level") == level, f"{path.name}::{node.name}"
                found.add(level)
    assert found == set(LEVEL_OF_DIR.values())
