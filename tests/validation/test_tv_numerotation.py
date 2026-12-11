"""Validation — numérotation des titres modifiable (méthodes T et D, captures d'écran).

TV_REQTRACK_0510_a.
"""
from __future__ import annotations

import pytest

pytest.importorskip("docx")

from vtools import fingerprints, open_and_analyse, pump_until, read_html, yaml_project  # noqa: E402

from reqtrack.core.analysis import analyse                                  # noqa: E402
from reqtrack.core.model import DocType                                     # noqa: E402
from reqtrack.core.project_io import load_project, save_project            # noqa: E402
from reqtrack.reports import generate_report, preset                        # noqa: E402

NUMBERING = r"^(?:Annexe\s+)?(?P<number>[A-Z](?:\.\d+)*|[IVX]+(?:-\d+)*)\.?\s+(?P<title>\S.*)$"
WORD_TYPE = {"extractor": "docx", "element": {"start": r"^(?P<id>AN-\d{2})\s*:\s*(?P<title>.+)$",
                                              "stop_at_heading": True}}
PROC_TYPE = {"element": {"start": r"^(?P<id>PR-\d{2})\s*:\s*(?P<title>.+)$", "stop_at_heading": True},
             "structure": {"heading": r"^(?P<title>[IVX]+(?:-\d+)*\s+\S.*)$"}}
PROCEDURES = """II Essais
PR-01 : Préparation du banc
II-1 Préparation
PR-02 : Mise sous tension
II-2 Exécution
PR-03 : Relevé des mesures
"""


def make_project(directory, make_docx):
    word = make_docx("annexes.docx", [
        ("p", "A Généralités", "Heading 1"), ("p", "AN-01 : Portée générale"),
        ("p", "A.1 Portée", "Heading 2"), ("p", "AN-02 : Portée détaillée"),
        ("p", "Annexe B Glossaire", "Heading 1"), ("p", "AN-03 : Terme")])
    (directory / "annexes.docx").write_bytes(word.read_bytes())
    return yaml_project(directory, {
        "doc_types": {"ANNEXES_WORD": WORD_TYPE, "PROCEDURES": PROC_TYPE},
        "documents": [{"alias": "ANX", "path": "annexes.docx", "type": "ANNEXES_WORD"},
                      {"alias": "PROC", "path": "procedures.md", "type": "PROCEDURES"}]},
        procedures__md=PROCEDURES)


def plan(result, alias):
    return [(h.level, h.number, h.title) for h in result.doc_headings[alias]]


def test_TV_REQTRACK_0510_a_heading_numbering(tmp_path, make_docx, make_app, screenshot):
    d = tmp_path / "numerotation"
    d.mkdir()
    path = make_project(d, make_docx)
    documents = [d / "annexes.docx", d / "procedures.md"]
    before = fingerprints(documents)
    # 1. numérotation par défaut : seuls les numéros décimaux sont reconnus
    r = analyse(load_project(path), use_cache=False)
    assert plan(r, "ANX") == [(1, "", "A Généralités"), (2, "", "A.1 Portée"), (1, "", "Annexe B Glossaire")]
    assert plan(r, "PROC") == [(1, "", "II Essais"), (1, "", "II-1 Préparation"), (1, "", "II-2 Exécution")]
    assert r.graph.element(("PROC", "PR-02")).section == "II-1 Préparation"
    # 2. numérotation et séparateurs déclarés dans le fichier projet
    p = load_project(path)
    for name in ("ANNEXES_WORD", "PROCEDURES"):
        data = p.doc_types[name].to_dict()
        data["structure"] = {**data.get("structure", {}), "numbering": NUMBERING, "level_separators": ".-"}
        p.doc_types[name] = DocType.from_dict(name, data, f"doc_types.{name}")
    save_project(p, path)
    p = load_project(path)
    r = analyse(p, use_cache=True)
    assert plan(r, "ANX") == [(1, "A", "Généralités"), (2, "A.1", "Portée"), (1, "B", "Glossaire")]
    assert plan(r, "PROC") == [(1, "II", "Essais"), (2, "II-1", "Préparation"), (2, "II-2", "Exécution")]
    sections = {e.id: e.section for a in ("ANX", "PROC") for e in r.graph.elements(a)}
    assert sections == {"AN-01": "A Généralités", "AN-02": "A Généralités › A.1 Portée", "AN-03": "B Glossaire",
                        "PR-01": "II Essais", "PR-02": "II Essais › II-1 Préparation",
                        "PR-03": "II Essais › II-2 Exécution"}
    html = read_html(generate_report(r, preset("presentation_documents"), tmp_path / "presentation.html"))["text"]
    assert '<h4 class="flow-h1">B Glossaire</h4>' in html and '<h5 class="flow-h2">II-2 Exécution</h5>' in html
    # 3. dans l'IHM : page Structure de l'éditeur, essai, puis onglet Document
    app = make_app()
    app.geometry("1280x800")
    open_and_analyse(app, path, use_cache=False)
    tab = app.tab("project")
    editor = tab.type_editor("PROCEDURES", modal=False)
    editor.geometry("1100x720")
    editor.pages.select(3)
    editor.level_separators.set(".")                     # séparateur « - » retiré : un seul niveau
    editor.update()
    screenshot(editor, "TV_0510_page_structure")
    assert editor.try_document(d / "procedures.md") is True
    pump_until(editor, lambda: editor.trial_worker.finished)
    assert [h.level for h in editor.trial_headings] == [1, 1, 1]
    editor.level_separators.set("-")                     # rétabli : II-1 et II-2 sous II
    assert editor.try_document(d / "procedures.md") is True
    pump_until(editor, lambda: editor.trial_worker.finished)
    assert [(h.level, h.number) for h in editor.trial_headings] == [(1, "II"), (2, "II-1"), (2, "II-2")]
    tree = editor.trial_outline.tree
    (root,) = tree.get_children("")
    assert [tree.item(i, "text") for i in tree.get_children(root)] == ["II-1 Préparation", "II-2 Exécution"]
    screenshot(editor, "TV_0510_essai_plan")
    assert editor.ok() is True
    tab.replace_type("PROCEDURES", editor.result)
    assert app.project.doc_types["PROCEDURES"].structure.level_separators == "-"
    app.no_cache.set(True)
    assert app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)
    app.select_tab("document")
    document = app.tab("document")
    assert document.show("PROC")
    pump_until(app, lambda: not document.rendering)
    assert document.outline_items() == [
        ("heading", "II Essais"), ("element", "PR-01 : Préparation du banc"),
        ("heading", "II-1 Préparation"), ("element", "PR-02 : Mise sous tension"),
        ("heading", "II-2 Exécution"), ("element", "PR-03 : Relevé des mesures")]
    tree = document.outline_view.tree
    (root,) = tree.get_children("")
    assert [tree.item(i, "text") for i in tree.get_children(root)] == [
        "PR-01 : Préparation du banc", "II-1 Préparation", "II-2 Exécution"]
    screenshot(app, "TV_0510_document")
    assert fingerprints(documents) == before
