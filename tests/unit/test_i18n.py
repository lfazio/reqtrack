"""TU_REQTRACK_0030_a."""
from reqtrack.i18n import MESSAGES, tr


def test_TU_REQTRACK_0030_a_known_key_formatted():
    assert tr("val.alias_dup", alias="SRS") == "alias « SRS » déclaré plusieurs fois"


def test_TU_REQTRACK_0030_a_unknown_key_and_missing_param():
    assert tr("cle.inconnue") == "<cle.inconnue>"
    assert tr("val.alias_dup") == MESSAGES["val.alias_dup"]


def test_TU_REQTRACK_0030_a_every_literal_key_exists():
    """Chaque clé littérale passée à ``tr`` dans le code (cœur, CLI, IHM) existe dans MESSAGES."""
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "reqtrack"
    missing, seen = [], 0
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                seen += 1
                if node.args[0].value not in MESSAGES:
                    missing.append(f"{path.relative_to(root)}:{node.lineno} {node.args[0].value}")
    assert seen > 300 and missing == []
