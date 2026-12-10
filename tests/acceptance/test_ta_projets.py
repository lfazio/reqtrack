"""Acceptation — projets de l'utilisateur : formats mêlés, volumétrie, extension (méthodes D et T).

TA_REQTRACK_0002_a, TA_REQTRACK_0009_a, TA_REQTRACK_0010_a.
"""
from __future__ import annotations

import shutil
import time

import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core.model import DocType

from vtools import (ROOT, analyse_file, cli, fingerprints, open_and_analyse, pump_until, read_xlsx, write,
                    yaml_project)

MAX_EVENT_S = 0.2


# --------------------------------------------------------------------------- TA_0002
def _flow(mapping: dict) -> str:
    return "{" + ", ".join(f"{k}: {v}" for k, v in mapping.items()) + "}" if mapping else ""


def _fill_editor(editor, name: str, spec: dict) -> None:
    """Saisie d'un type dans l'éditeur, champ par champ, comme le ferait l'utilisateur."""
    editor.name.set(name)
    editor.role.set(spec["role"])
    editor.extractor.set(spec.get("extractor", ""))
    editor.options.set(_flow(spec.get("extractor_options", {})))
    editor.regex["start"].set(spec["element"]["start"])
    editor.regex["end"].set(spec["element"].get("end", ""))
    for pattern in spec.get("ignore_lines", []):
        editor.ignore_lines.pattern.set(pattern)
        assert editor.ignore_lines.add() is True
    for ref in spec.get("references", []):
        editor.references.name.set(ref["name"])
        editor.references.pattern.set(ref["pattern"], ["MULTILINE"])
        editor.references.item_pattern.set(ref.get("item_pattern", ""))
        editor.references.kind.set(ref["kind"])
        assert editor.references.add() is True
    for attr in spec.get("attributes", []):
        editor.attributes.name.set(attr["name"])
        editor.attributes.pattern.set(attr["pattern"], ["MULTILINE"])
        assert editor.attributes.add() is True
    editor.verdict_attribute.set(spec.get("verdict_attribute", ""))
    editor.verdict_map.set(_flow(spec.get("verdict_map", {})))


def test_TA_REQTRACK_0002_a_mixed_formats_project(make_app, demo_copy, tmp_path, screenshot):
    d = demo_copy.parent
    reference = analyse_file(demo_copy)                     # même conventions, projet livré en exemple
    conventions = yaml_load(read_text(demo_copy))
    app = make_app()
    app.new_project()                                       # 1. nouveau projet
    tab = app.tab("project")
    tab.project.base_dir = d
    regex = app.tab("regex")
    for doc in conventions["documents"]:                    # 2. un type par convention
        alias, path, name = doc["alias"], d / doc["path"], doc["type"]
        spec = conventions["doc_types"][name]
        expected = [e.id for e in reference.graph.elements(alias)]
        editor = tab.type_editor(modal=False)
        _fill_editor(editor, name, spec)
        assert editor.errors() == []
        assert editor.try_document(path) is True                # essai du type sur le document
        pump_until(editor, lambda: editor.trial_worker.finished)
        assert [e.id for e in editor.trial_elements] == expected, alias
        if alias == "SPEC":
            screenshot(editor, "TA_0002_essai_du_type")
        assert editor.ok() is True and isinstance(editor.result, DocType)
        tab.add_type(editor.result)
        tab.add_document(path, alias=alias, doc_type=name)
        # testeur regex : document extrait comme le type ; l'expression de début trouve chaque élément
        app.select_tab("regex")
        regex.as_type.set(name)
        app.dialogs.open_files.append(str(path))
        regex.on_load()
        pump_until(app, lambda: not app.tasks)
        regex.set_pattern(spec["element"]["start"], ["MULTILINE"])
        regex.update_matches()
        assert regex.tagged("g_id") == expected, alias
        if alias == "SPEC":
            screenshot(app, "TA_0002_testeur_regex")
    for link in conventions["links"]:                       # 3. liens puis analyse
        tab.add_link(link["downstream"], link["upstream"], link["kind"])
    assert app.save_project_as(d / "mon_projet.rqtk.yaml")
    open_and_analyse(app, d / "mon_projet.rqtk.yaml", use_cache=False)
    r = app.result
    for alias in ("SPEC", "CONC", "ESSAIS", "RESULTATS"):
        assert [e.id for e in r.graph.elements(alias)] == [e.id for e in reference.graph.elements(alias)], alias
    # exigences des tableaux DOCX et des paragraphes stylés ; ni en-têtes ni pieds de page PDF
    spec_ids = [e.id for e in r.graph.elements("SPEC")]
    assert any(i.startswith("EXF-") for i in spec_ids) and any(i.startswith("ENF-") for i in spec_ids)
    assert any(e.location.style for e in r.graph.elements("SPEC"))
    for e in r.graph.elements("CONC"):
        assert "Supervision des stations de pompage —" not in e.text and "Page " not in e.text, e.id
    assert not [i for i in r.issues if i.code == "unknown_reference"]
    assert {k: c.percent for k, c in r.coverage.items()} == {k: c.percent for k, c in reference.coverage.items()}
    screenshot(app, "TA_0002_projet_analyse")


# --------------------------------------------------------------------------- TA_0009
def test_TA_REQTRACK_0009_a_volume(make_app, large_project, tmp_path, screenshot, record_testsuite_property):
    work = tmp_path / "volumineux"
    shutil.copytree(large_project.parent, work, ignore=shutil.ignore_patterns(".reqtrack_cache"))
    project = work / large_project.name
    app = make_app()
    t0 = time.perf_counter()                                # 1. première analyse (cache vide)
    open_and_analyse(app, project, use_cache=True, timeout=60)
    first = time.perf_counter() - t0
    total = sum(len(app.result.graph.elements(a)) for a in app.result.graph.doc_order)
    assert total == 5000 and first < 30.0, first
    t0 = time.perf_counter()                                # 2. relance sans modification
    open_and_analyse(app, project, use_cache=True, timeout=30)
    second = time.perf_counter() - t0
    assert second < 3.0, second
    # 3. navigation dans la matrice et l'explorateur pendant une analyse sans cache
    matrix, elements = app.tab("matrix"), app.tab("elements")
    app.select_tab("matrix")
    label = next(iter(app.result.coverage))
    matrix.show_link(label)
    app.update()
    app.no_cache.set(True)
    assert app.run_analysis()
    worst, i = 0.0, 0
    deadline = time.monotonic() + 60
    while app.analysing:
        assert time.monotonic() < deadline
        if i % 2:
            app.select_tab("matrix")
            matrix._yview("moveto", (i % 20) / 20)
            matrix._xview("moveto", (i % 7) / 7)
        else:
            app.select_tab("elements")
            elements.view.tree.yview_moveto((i % 10) / 10)
        t0 = time.perf_counter()
        app.update()
        worst = max(worst, time.perf_counter() - t0)
        i += 1
        time.sleep(0.01)
    pump_until(app, lambda: not app.tasks)
    record_testsuite_property("TA_0009_pire_evenement_ms", round(worst * 1000, 1))      # relevé par poste (JUnit)
    record_testsuite_property("TA_0009_premiere_analyse_s", round(first, 2))
    record_testsuite_property("TA_0009_relance_s", round(second, 2))
    assert worst < MAX_EVENT_S, f"{worst * 1000:.0f} ms"
    assert i > 20 and app.result.duration < 30.0
    screenshot(app, "TA_0009_volumineux")


# --------------------------------------------------------------------------- TA_0010
EXTENSION = '''"""Extension de l'utilisateur : extracteur CSV et vérification de préfixe de titre."""
import csv

from reqtrack.core.checks import ParamSpec, issue_for, register_check
from reqtrack.core.model import Location, TextBuilder
from reqtrack.extractors.base import register_extractor


def extract_csv(path, options):
    builder = TextBuilder()
    with open(path, newline="", encoding="utf-8") as fh:          # lecture seule
        for number, row in enumerate(csv.reader(fh, delimiter=options.get("delimiter", ";")), start=1):
            builder.add(" | ".join(cell.strip() for cell in row), Location(line=number))
    return builder.build()


def check_title_prefix(ctx, spec):
    prefix = spec.params["prefix"]
    for e in ctx.scope(spec):
        if not e.title.startswith(prefix):
            yield issue_for(e, spec.severity, "title_prefix", "titre sans le préfixe " + prefix, spec.name)


register_extractor("csv", [".csv"], extract_csv)
register_check("title_prefix", check_title_prefix, [ParamSpec("prefix")], "Préfixe imposé du titre.")
'''

CSV = """id;titre;source
X-1;Le système mesure la pression;B_1
X-2;Le système alerte l'opérateur;B_1
X-3;Archivage des mesures;B_2
"""


def test_TA_REQTRACK_0010_a_external_extension(tmp_path):
    d = tmp_path / "extension"
    package = sorted((ROOT / "reqtrack").rglob("*.py"))
    before = fingerprints(package)
    data = {
        "plugins": ["extension_utilisateur"],                                       # 1.
        "doc_types": {
            "BESOIN": {"role": "exigence", "element": {"start": r"^\[B\]\s+(?P<id>B_\d)\s*:\s*(?P<title>.+)$"}},
            "EXIGENCE_CSV": {"role": "exigence", "extractor": "csv", "extractor_options": {"delimiter": ";"},
                             "element": {"start": r"^(?P<id>X-\d+) \| (?P<title>[^|]+?) \|"},
                             "references": [{"name": "source", "pattern": r"\| (?P<refs>B_\d(?:, B_\d)*)$",
                                             "kind": "couvre"}]},
        },
        "documents": [{"alias": "BES", "path": "besoins.md", "type": "BESOIN"},
                      {"alias": "CSV", "path": "exigences.csv", "type": "EXIGENCE_CSV"}],        # 2.
        "links": [{"downstream": "CSV", "upstream": "BES", "kind": "couvre"}],
        "checks": [{"name": "Préfixe « Le système »", "kind": "title_prefix", "severity": "warning",
                    "documents": ["CSV"], "params": {"prefix": "Le système"}}],
    }
    project = yaml_project(d, data, besoins__md="[B] B_1 : Surveiller\n[B] B_2 : Conserver\n", exigences__csv=CSV)
    write(d / "extension_utilisateur.py", EXTENSION)
    code, out, err = cli("analyse", project, "--fail-on", "error")
    assert code == 0, err
    assert "title_prefix" in out and "X-3" in out and "X-1" not in out.split("title_prefix", 1)[1].split("\n")[0]
    code, _, err = cli("report", project, "--preset", "liste_elements", "--format", "xlsx", "-o", d / "elements.xlsx")
    assert code == 0, err
    wb = read_xlsx(d / "elements.xlsx")["wb"]
    cells = {str(c.value) for ws in wb.worksheets[1:] for row in ws.iter_rows() for c in row}
    assert {"X-1", "X-2", "X-3", "Le système mesure la pression"} <= cells
    code, out, _ = cli("analyse", project, "--fail-on", "warning")
    assert code == 1
    assert fingerprints(package) == before                  # REQTRACK n'a pas été modifié
