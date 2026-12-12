"""Validation — inspection de l'environnement, du code et de la documentation (PTV §3.8, méthode I).

TV_REQTRACK_0350_a : chaque point de la procédure est une inspection automatisée du dépôt.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path


from reqtrack.compat import read_text, yaml_load

from vtools import ROOT, check_notice

PKG = ROOT / "reqtrack"
THIRD_PARTY = {"docx", "pdfplumber", "pypdf", "openpyxl", "yaml", "PIL", "ttkbootstrap"}
TEST_NAME = re.compile(r"^test_(T[UIVA])_REQTRACK_(\d{4}_[a-z])_\w+$")
PLAN_OF_LEVEL = {"TU": "PTU", "TI": "PTI", "TV": "PTV", "TA": "PTA"}
DIR_LEVEL = {"unit": "TU", "integration": "TI", "validation": "TV", "acceptance": "TA"}
SYSTEM_CALLS = re.compile(r"sys\.platform|os\.startfile|import platform|platform\.system|\bsubprocess\b|"
                          r"os\.name\b|xdg-open|APPDATA|winreg")


def _sources():
    return sorted(PKG.rglob("*.py"))


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def _environment():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.12"' in text
    deps = set(re.findall(r'^\s*"([A-Za-z][\w.-]*)', text.split("dependencies = [", 1)[1].split("]", 1)[0], re.M))
    assert deps == {"python-docx", "pdfplumber", "pypdf", "openpyxl", "PyYAML", "ttkbootstrap"}
    stdlib = set(sys.stdlib_module_names)
    for path in _sources():
        foreign = _imports(path) - stdlib - THIRD_PARTY - {"reqtrack", "__future__"}
        assert not foreign, f"{path.relative_to(ROOT)} : {sorted(foreign)}"
        assert sys.version_info >= (3, 12)


def _portability():
    for path in _sources():
        rel = path.relative_to(PKG)
        text = path.read_text(encoding="utf-8")
        if rel.name != "system.py":
            assert not SYSTEM_CALLS.search(text), f"traitement dépendant du système dans {rel}"
        if rel.parts[0] != "gui":
            assert "tkinter" not in _imports(path), f"tkinter importé hors de reqtrack/gui : {rel}"


def _yaml(tmp_path):
    for path in _sources():
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"yaml\.(unsafe_load|full_load)|FullLoader|UnsafeLoader|Loader=yaml\.Loader\b", text), path
        if path.name != "compat.py":
            assert not re.search(r"\byaml\.(load|dump|safe_load|safe_dump)\(", text), \
                f"{path.relative_to(ROOT)} : passer par compat.yaml_load / yaml_dump"
    compat = (PKG / "compat.py").read_text(encoding="utf-8")
    assert "CSafeLoader" in compat and "yaml.SafeLoader" in compat
    # chaque fichier YAML produit porte schema_version
    from reqtrack.core.analysis import analyse
    from reqtrack.core.impact import save_snapshot
    from reqtrack.core.project_io import (Preferences, export_doc_types, load_project, save_preferences,
                                          save_project)
    from reqtrack.reports import preset, save_spec
    from vtools import derived_project
    project_file = derived_project(tmp_path / "p")
    p = load_project(project_file)
    result = analyse(p, use_cache=True)
    produced = [save_project(p, tmp_path / "copie.rqtk.yaml"), save_snapshot(result, tmp_path / "snap.yaml"),
                save_spec(preset("anomalies"), tmp_path / "rapports.yaml"),
                export_doc_types(p.doc_types, tmp_path / "types.yaml"),
                save_preferences(Preferences(recent_projects=[str(project_file)]), tmp_path / "prefs"),
                *sorted((project_file.parent / ".reqtrack_cache").glob("*.yaml"))]
    assert len(produced) >= 7
    for path in produced:
        data = yaml_load(read_text(path))
        assert isinstance(data, dict) and data.get("schema_version") == 1, path


def _tests_and_coverage(unit_campaign):
    plans = {lvl: set(re.findall(rf"^\[Test\]\s+{lvl}_REQTRACK_(\d{{4}}_[a-z])", read_text(ROOT / "docs" / f"{plan}_REQTRACK.md"),
                                 re.M)) for lvl, plan in PLAN_OF_LEVEL.items()}
    found = {lvl: set() for lvl in PLAN_OF_LEVEL}
    for directory, level in DIR_LEVEL.items():
        files = sorted((ROOT / "tests" / directory).glob("test_*.py"))
        assert files, f"aucun essai dans tests/{directory}"
        for path in files:
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                    m = TEST_NAME.match(node.name)
                    assert m and m.group(1) == level, f"{path.name}::{node.name}"
                    assert m.group(2) in plans[level], f"{node.name} : cas absent du plan {PLAN_OF_LEVEL[level]}"
                    found[level].add(m.group(2))
    # chaque cas des plans est exécuté par au moins un essai automatisé
    for level in PLAN_OF_LEVEL:
        assert found[level] == plans[level], f"{level} sans essai : {sorted(plans[level] - found[level])}"
    # essais unitaires réussis et taux de couverture du cœur
    assert unit_campaign["returncode"] == 0, unit_campaign["output"]
    total = unit_campaign["core_percent"]
    assert total >= 95, f"couverture du cœur : {total:.1f} %"


def _labels():
    from reqtrack.i18n import MESSAGES
    assert len(MESSAGES) > 300
    # en français : des mots français dans la majorité des libellés, aucun mot anglais courant
    french = sum(1 for v in MESSAGES.values() if re.search(r"[éèàùçêâîôû«»]|\b(le|la|les|des|du|de|un|une)\b", v))
    assert french / len(MESSAGES) > 0.5
    english = re.compile(r"\b(the|and|of|is|are|not|file|error|cannot|invalid|missing|unknown|found|with|for|to)\b",
                         re.I)
    assert not [k for k, v in MESSAGES.items() if english.search(re.sub(r"\{[^}]*\}", "", v))]
    literal = re.compile(r"""\b(?:text|title|message|label)\s*=\s*["'][A-Za-zÀ-ÿ][^"']*\s[^"']*["']""")
    for path in _sources():
        if path.name in ("i18n.py", "templates.py"):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            assert not literal.search(line), f"libellé en dur : {path.relative_to(ROOT)}:{n}"
    for path in (PKG / "gui").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"messagebox\.\w+\(\s*['\"]", text), path


def _documentation():
    readme = read_text(ROOT / "README.md")
    for heading in ("## Installation", "## Démarrage rapide", "## Concepts", "## Guide des expressions régulières",
                    "## Interface graphique", "## Ligne de commande", "## Rapports", "## Boucle de tests JUnit",
                    "## Documents modificateurs", "## Matrice de conformité"):
        assert heading in readme, heading
    guide = readme.split("## Guide des expressions régulières", 1)[1].split("\n## ", 1)[0]
    for word in ("(?P<id>", "title", "refs", "item_pattern", "value", "MULTILINE", "(?="):
        assert word in guide, word
    assert "jamais" in readme and "lecture seule" in readme
    assert "docs/notice/NOTICE_REQTRACK.md" in readme
    check_notice()                     # notice illustrée : sections et captures citées


def test_TV_REQTRACK_0350_a_inspection(tmp_path, unit_campaign):
    _environment()                     # 1. version de Python et dépendances
    _portability()                     # 2. dépendances système et tkinter
    _yaml(tmp_path)                    # 3. YAML sûr et versionné
    _tests_and_coverage(unit_campaign)  # 4. essais, nommage, couverture du cœur
    _labels()                          # 5. libellés centralisés, en français
    _documentation()                   # 6. README et guide des règles
