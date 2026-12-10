"""Acceptation — documents Word révisés, structure, vue d'ensemble et graphe des documents (méthode D).

TA_REQTRACK_0015_a, TA_REQTRACK_0016_a.
"""
from __future__ import annotations

import copy
import re

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("docx")
pytest.importorskip("pdfplumber")

from reqtrack.core.overview import edge_points                       # noqa: E402
from reqtrack.i18n import tr                                          # noqa: E402
from reqtrack.reports import preset                                   # noqa: E402

from vtools import (declared_documents, fingerprints, mouse_click, open_and_analyse, pump_until,  # noqa: E402
                    read_html)

SECTIONS = {
    "SPEC": {"EXF-001": "1 Exigences fonctionnelles", "EXF-002": "1 Exigences fonctionnelles",
             "EXF-003": "1 Exigences fonctionnelles", "EXF-004": "1 Exigences fonctionnelles",
             "EXF-005": "1 Exigences fonctionnelles",
             "ENF-001": "2 Exigences non fonctionnelles › 2.1 Performances",
             "ENF-002": "2 Exigences non fonctionnelles › 2.1 Performances",
             "ENF-003": "2 Exigences non fonctionnelles › 2.2 Sécurité"},
    "CONC": {"CPT_010": "1 Acquisition et alarmes", "CPT_020": "1 Acquisition et alarmes",
             "CPT_030": "2 Données et commande", "CPT_040": "2 Données et commande",
             "CPT_050": "3 Sûreté de fonctionnement", "CPT_060": "3 Sûreté de fonctionnement"},
    "ESSAIS": {f"ESSAI-0{i}": "Plan d'essais de la supervision" for i in range(1, 7)},
}


def section_column(elements, alias: str) -> dict:
    """Colonne Section de l'onglet Éléments pour un document."""
    elements.populate(alias)
    tree = elements.view.tree
    return {tree.item(i, "text"): tree.item(i, "values")[-2] for i in tree.get_children(elements.doc_iid[alias])}


def reanalyse(app) -> None:
    assert app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)
    assert app.result is not None


# --------------------------------------------------------------------------- TA_0015
def test_TA_REQTRACK_0015_a_revised_word_documents_and_structure(make_app, demo_copy, tmp_path, screenshot):
    documents = declared_documents(demo_copy)
    before = fingerprints(documents)
    app = make_app()
    open_and_analyse(app, demo_copy, use_cache=False)                             # 1.
    # 2. anomalie de révision et détail d'une exigence touchée
    app.show_issues("info")
    rows = app.tab("issues").rows()
    revision = next(row for row in rows if row[1] == "doc_revisions")
    assert revision[2] == "SPEC" and "A. Martin, B. Leroy" in revision[4] and tr("revisions.final") in revision[4]
    screenshot(app, "TA_0015_anomalie_revision")
    elements = app.tab("elements")
    app.select_tab("elements")
    assert elements.select(("SPEC", "EXF-002"))
    detail = elements.detail_text()
    assert tr("gui.detail.revisions", count=1, authors="A. Martin") in detail
    assert tr("gui.detail.section", section="1 Exigences fonctionnelles") in detail
    assert "par l'opérateur" in detail                                            # texte inséré analysé
    screenshot(app, "TA_0015_exigence_revisee")
    # 3. colonne Section de chaque document
    for alias, expected in SECTIONS.items():
        assert section_column(elements, alias) == expected, alias
    assert elements.select(("SPEC", "ENF-003"))
    screenshot(app, "TA_0015_sections")
    # 4. version d'origine choisie dans le type de la spécification
    project_tab = app.tab("project")
    dt = copy.deepcopy(app.project.doc_types["SPECIFICATION_WORD"])
    dt.extractor_options["revisions"] = "original"
    project_tab.replace_type("SPECIFICATION_WORD", dt)
    assert app.modified
    reanalyse(app)
    app.select_tab("elements")
    assert elements.select(("SPEC", "EXF-002"))
    detail = elements.detail_text()
    assert "par l'opérateur" not in detail and tr("gui.detail.revisions", count=1, authors="A. Martin") in detail
    assert elements.select(("SPEC", "ENF-003"))
    assert "avec son auteur et sa date" in " ".join(elements.detail_text().split())
    message = next(i.message for i in app.result.issues if i.code == "doc_revisions")
    assert message.endswith(tr("revisions.original"))
    assert section_column(elements, "SPEC") == SECTIONS["SPEC"]
    # 5. rapport d'éléments avec sections et révisions
    spec = preset("liste_elements")
    spec.name, spec.title = "elements_structure", "Éléments, sections et révisions"
    spec.sections[0].columns = ["doc", "id", "title", "section", "revisions"]
    reports = app.tab("reports")
    reports.add_report(spec)
    out = tmp_path / "elements_structure.html"
    assert reports.generate("elements_structure", out, open_after=False) is not None
    pump_until(app, lambda: not app.tasks)
    assert app.dialogs.errors == []
    html = read_html(out)
    assert html["rows"] == [sum(len(s) for s in SECTIONS.values()) + 5]            # + 5 résultats JUnit
    for text in ("1 (A. Martin)", "2 (B. Leroy)", "2 Exigences non fonctionnelles › 2.2 Sécurité",
                 "3 Sûreté de fonctionnement", "Plan d&#x27;essais de la supervision"):
        assert text in html["text"], text
    assert fingerprints(documents) == before                                      # documents inchangés


# --------------------------------------------------------------------------- TA_0016
def test_TA_REQTRACK_0016_a_overview_and_documents_graph(make_app, docs_copy, tmp_path, expected_docs, screenshot):
    pytest.importorskip("openpyxl")
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)                             # 1.
    r = app.result
    # 2. tableau de bord, puis clic sur un lien
    app.select_tab("dashboard")
    app.update()
    board = app.tab("dashboard")
    c = board.canvas
    value = lambda key: c.itemcget(c.find_withtag(f"value:{key}")[0], "text")      # noqa: E731
    assert value("documents") == str(len(r.project.documents))
    assert value("elements") == str(sum(expected_docs["elements"].values()))
    assert value("coverage") == f"{expected_docs['coverage_percent']:.0f} %"
    assert value("issues") == str(len(r.issues))
    assert {z.arg for z in board.zones if z.action == "link"} == set(expected_docs["links"])
    screenshot(app, "TA_0016_tableau_de_bord")
    z = next(z for z in board.zones if (z.action, z.arg) == ("link", "PTU>SDD"))
    mouse_click(c, (z.x1 + z.x2) / 2, (z.y1 + z.y2) / 2)
    coverage = app.tab("coverage")
    assert app.current_tab() == "coverage" and coverage.view.tree.selection() == (coverage.link_iid["PTU>SDD"],)
    screenshot(app, "TA_0016_couverture_du_lien")
    # 3. graphe des documents, puis clic sur une flèche
    app.select_tab("graph")
    app.update()
    graph = app.tab("graph")
    layout = graph.layout
    assert set(layout.nodes) == {d.alias for d in r.project.documents}
    assert sorted(e.link for e in layout.edges if not e.dashed) == sorted(expected_docs["links"])
    assert sum(e.dashed for e in layout.edges) == len(expected_docs["modifiers"])
    screenshot(app, "TA_0016_graphe")
    edge = next(e for e in layout.edges if e.link == "SRS>BU")
    x1, y1, x2, y2 = edge_points(layout, edge)
    mouse_click(graph.canvas, x1 + (x2 - x1) * 0.3, y1 + (y2 - y1) * 0.3)
    matrix = app.tab("matrix")
    assert app.current_tab() == "matrix" and matrix.link_var.get() == "SRS>BU" and matrix.drawn_cells > 0
    screenshot(app, "TA_0016_matrice_du_lien")
    # 4. rapport de synthèse HTML comportant le graphe
    out = tmp_path / "synthese.html"
    assert app.tab("reports").generate("synthese_couverture", out, open_after=False) is not None
    pump_until(app, lambda: not app.tasks)
    text = read_html(out)["text"]
    figure = re.search(r'<figure class="graph">(<svg.*?</svg>)</figure>', text, re.S)
    assert figure and all(f">{d.alias}<" in figure.group(1) for d in r.project.documents)
    assert tr("report.section.documents_graph") in text
