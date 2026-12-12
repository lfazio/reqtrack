"""TI_REQTRACK_0010_a — inspection de l'architecture (méthode I), automatisée par analyse statique
du code : graphe des imports entre sous-paquets, bibliothèques tierces, chemins, appels système,
libellés, encodage, arborescence des tests et de la documentation."""
from __future__ import annotations

import ast
import re
from collections import defaultdict
from pathlib import Path

from _docs import DOCS, ROOT

PKG = ROOT / "reqtrack"
SUBPACKAGES = ("core", "extractors", "reports", "gui")
BASE = {"__init__", "__main__", "cli", "compat", "errors", "guard", "i18n", "log", "system"}
THIRD_PARTY = ("docx", "openpyxl", "pdfplumber", "pypdf", "yaml", "PIL", "ttkbootstrap")
# dépendances autorisées entre couches (SDS AL_REQTRACK_NFR_0010_a) ; les modules de base
# (garde, libellés, erreurs, compatibilité, système, journal) sont utilisables partout.
ALLOWED = {
    "core": {"core", "extractors"},
    "extractors": {"extractors", "core.model"},
    "reports": {"reports", "core"},
    "gui": {"gui", "core", "extractors", "reports"},
    "cli": {"core", "reports", "gui"},
}
BASE_ALLOWED = {"compat", "errors", "guard", "i18n", "log", "system", "__init__"}


def _modules():
    for path in sorted(PKG.rglob("*.py")):
        yield path, path.relative_to(PKG), ast.parse(path.read_text(encoding="utf-8"))


def _layer(rel: Path) -> str:
    return rel.parts[0] if len(rel.parts) > 1 else rel.stem


def _targets(rel: Path, node) -> list[list[str]]:
    """Modules de ``reqtrack`` importés par un nœud ``import``, en chemins de composants."""
    if isinstance(node, ast.Import):
        return [a.name.split(".")[1:] for a in node.names if a.name.startswith("reqtrack.")]
    if not isinstance(node, ast.ImportFrom):
        return []
    if node.level == 0:
        return [node.module.split(".")[1:]] if node.module and node.module.startswith("reqtrack.") else []
    package = list(rel.parts[:-1])
    base = package[:len(package) - (node.level - 1)]
    if node.module:
        return [base + node.module.split(".")]
    return [base + [a.name] for a in node.names]


def _resolve(parts: list[str]) -> str:
    """Couche importée : sous-paquet (``core``, ``core.model`` pour le modèle), module de base."""
    if not parts:
        return "__init__"
    if parts[0] in SUBPACKAGES:
        return "core.model" if parts[:2] == ["core", "model"] else parts[0]
    return parts[0] if (PKG / f"{parts[0]}.py").is_file() else "__init__"


def _function_level(tree) -> set[int]:
    """Identifiants des nœuds situés dans une fonction (imports paresseux)."""
    inside = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inside.update(id(n) for n in ast.walk(node) if n is not node)
    return inside


# --------------------------------------------------------------------------- 1. graphe des imports
def _import_graph():
    graph, lazy = defaultdict(set), defaultdict(set)
    for _path, rel, tree in _modules():
        me, inside = _layer(rel), _function_level(tree)
        for node in ast.walk(tree):
            for target in _targets(rel, node):
                other = _resolve(target)
                if other.split(".")[0] != me:
                    (lazy if id(node) in inside else graph)[me].add(other)
    return graph, lazy


def _check_dependencies():
    graph, lazy = _import_graph()
    for layer, used in graph.items():
        others = {u for u in used if u not in BASE_ALLOWED}
        if layer != "extractors":                                    # le modèle fait partie du cœur
            others = {"core" if u == "core.model" else u for u in others}
        if layer in BASE - {"cli", "__main__"}:
            assert not others, f"module de base {layer} → {others}"
        elif layer in ALLOWED:
            assert others <= ALLOWED[layer], f"{layer} → {others - ALLOWED[layer]}"
    assert "gui" not in graph["cli"] and "gui" in lazy["cli"]      # l'IHM n'est chargée que par « reqtrack gui »
    for layer in ("core", "extractors", "reports"):
        assert not {"gui", "cli"} & (graph[layer] | lazy[layer]), layer
    assert "reports" not in graph["core"] | lazy["core"]            # le cœur ignore les rapports


# --------------------------------------------------------------------------- 2. imports et conventions
def _check_conventions():
    for path, rel, tree in _modules():
        inside = _function_level(tree)
        text = path.read_text(encoding="utf-8")
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module else []
            for name in names:
                top = name.split(".")[0]
                if top == "tkinter":
                    assert rel.parts[0] == "gui", f"tkinter importé hors de gui : {rel}"
                if top in THIRD_PARTY and rel.name != "compat.py":
                    # bibliothèque tierce : import paresseux, après contrôle par compat.require
                    assert id(node) in inside, f"import de {name} au niveau module : {rel}"
                    assert "require(" in text, f"{rel} importe {name} sans compat.require"
            if isinstance(node, ast.Call):
                _check_call(rel, node)
        assert "os.path.join" not in text and "os.listdir" not in text, f"chemins hors pathlib : {rel}"
        if rel.name != "system.py":
            assert not re.search(r"sys\.platform|os\.startfile|\bsubprocess\.", text), f"appel système : {rel}"
        if rel.name != "i18n.py":
            # messages d'erreur : jamais de chaîne littérale, toujours un libellé de reqtrack.i18n
            for node in ast.walk(tree):
                if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
                    first = node.exc.args[0]
                    parts = [first] if isinstance(first, ast.Constant) else \
                        first.values if isinstance(first, ast.JoinedStr) else []
                    literal = "".join(p.value for p in parts if isinstance(p, ast.Constant) and isinstance(p.value, str))
                    assert " " not in literal.strip(), f"message littéral : {rel}:{node.lineno}"


def _check_call(rel: Path, node: ast.Call) -> None:
    """Ouvertures de fichiers texte : encodage explicite (la lecture par compat.read_text gère
    UTF-8, la marque d'ordre d'octets et le repli cp1252)."""
    f = node.func
    name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
    keywords = {k.arg for k in node.keywords}
    if name == "open" and isinstance(f, ast.Name):
        mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else \
            next((k.value.value for k in node.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r")
        passthrough = None in keywords                                   # open(path, mode, **kwargs) de la garde
        assert "b" in str(mode) or "encoding" in keywords or passthrough, f"open sans encodage : {rel}:{node.lineno}"
    elif name in ("read_text", "write_text") and isinstance(f, ast.Attribute):
        owner = f.value.id if isinstance(f.value, ast.Name) else ""
        assert owner == "compat" or "encoding" in keywords, f"{name} sans encodage : {rel}:{node.lineno}"
    elif name == "open_output":
        mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "w"
        assert "b" in mode or "encoding" in keywords, f"open_output sans encodage : {rel}:{node.lineno}"


# --------------------------------------------------------------------------- 3. arborescence
def _check_tree():
    for directory in ("unit", "integration", "validation", "acceptance"):
        assert list((ROOT / "tests" / directory).glob("test_*.py")), directory
    for prefix in ("BU", "SRS", "SDS", "SDD", "PTA", "PTV", "PTI", "PTU", "RTA", "RTV", "RTI", "RTU"):
        for ext in (".md", ".docx"):
            assert (DOCS / f"{prefix}_REQTRACK{ext}").is_file(), prefix + ext
    assert (DOCS / "reqtrack_docs.rqtk.yaml").is_file() and (ROOT / "README.md").is_file()
    assert (ROOT / "pyproject.toml").is_file() and (ROOT / "examples" / "demo" / "demo.rqtk.yaml").is_file()


def test_TI_REQTRACK_0010_a_architecture():
    _check_dependencies()      # 1. graphe des imports entre sous-paquets
    _check_conventions()       # 2. tierces, pathlib, appels système, libellés, encodage
    _check_tree()              # 3. arborescence des tests et de la documentation
