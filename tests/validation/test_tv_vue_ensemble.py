"""Validation — tableau de bord et graphe des documents dans l'interface (méthode D, affichage virtuel).

TV_REQTRACK_0430_a, TV_REQTRACK_0440_a. Les clics et glissements sont des événements souris
envoyés aux canevas ; les captures d'écran sont les preuves de la démonstration.
"""
from __future__ import annotations

import pytest

pytest.importorskip("tkinter")

from reqtrack.core.overview import NODE_FILLS, dashboard_data          # noqa: E402
from reqtrack.core.project_io import load_preferences                  # noqa: E402
from reqtrack.i18n import tr                                            # noqa: E402

from vtools import (declared_documents, fingerprints, mouse_click, mouse_drag, open_and_analyse,  # noqa: E402
                    pump_until)


def zone(tab, action: str, arg: str = ""):
    return next(z for z in tab.zones if (z.action, z.arg) == (action, arg))


def click_zone(app, tab, action: str, arg: str = "") -> str:
    app.select_tab("dashboard")
    app.update()
    z = zone(tab, action, arg)
    mouse_click(tab.canvas, (z.x1 + z.x2) / 2, (z.y1 + z.y2) / 2)
    app.update()
    return app.current_tab()


def text(canvas, tag: str) -> str:
    return canvas.itemcget(canvas.find_withtag(tag)[0], "text")


# --------------------------------------------------------------------------- TV_0430
def test_TV_REQTRACK_0430_a_dashboard(make_app, demo_copy, screenshot):
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    documents = declared_documents(demo_copy)
    before = fingerprints(documents)
    app = make_app()
    assert app.open_project(demo_copy) is True                                    # 1. avant l'analyse
    app.select_tab("dashboard")
    app.update()
    tab = app.tab("dashboard")
    assert text(tab.canvas, "message") == tr("gui.dashboard.need_analysis")
    screenshot(app, "TV_0430_avant_analyse")
    assert app.run_analysis() is True                                              # 2.
    pump_until(app, lambda: not app.analysing)
    app.select_tab("dashboard")
    app.update()
    r, d, c = app.result, tab.data, tab.canvas
    assert d == dashboard_data(r)
    assert (d.documents, d.elements) == (4, 25)
    assert text(c, "value:documents") == "4" and text(c, "value:elements") == "25"
    assert text(c, "value:coverage") == f"{d.coverage_percent:.0f} %"
    assert text(c, "value:verified") == f"{d.verified_percent:.0f} %"
    for link in d.links:                                                          # taux par lien
        assert text(c, f"bar_value:{link.label}") == f"{link.covered}/{link.total} · {link.percent:.0f} %"
        assert (link.covered, link.total) == (r.coverage[link.label].covered, r.coverage[link.label].total)
    for doc in d.vv:                                                              # statuts V&V par document
        statuses = [r.vv.req_status[e.key] for e in r.graph.elements(doc.alias)]
        assert doc.counts == {s: statuses.count(s) for s in doc.counts}
        for status, n in doc.counts.items():
            assert bool(c.find_withtag(f"seg:{doc.alias}:{status.name}")) == bool(n)
    for sev in ("error", "warning", "info"):                                      # anomalies par sévérité
        assert text(c, f"sev:{sev}") == tr(f"gui.dashboard.severity.{sev}", n=r.count(sev))
    assert text(c, "value:derived") == str(d.derived_justified + d.derived_unjustified)
    assert "SPEC" in text(c, "rev:SPEC") and "A. Martin, B. Leroy" in text(c, "rev:SPEC")
    screenshot(app, "TV_0430_tableau_de_bord")
    # 3. chaque clic ouvre la vue détaillée correspondante
    link = d.links[0].label
    assert click_zone(app, tab, "link", link) == "coverage"
    coverage = app.tab("coverage")
    assert coverage.view.tree.selection() == (coverage.link_iid[link],)
    elements = app.tab("elements")
    assert click_zone(app, tab, "document", d.vv[0].alias) == "elements"
    assert elements.view.tree.selection() == (elements.doc_iid[d.vv[0].alias],)
    assert click_zone(app, tab, "issues", "info") == "issues"
    issues = app.tab("issues")
    assert {s: v.get() for s, v in issues.severity_vars.items()} == {"error": False, "warning": False, "info": True}
    rows = issues.rows()
    assert [row[:3] for row in rows] == [("info", i.code, i.doc) for i in r.issues if i.severity == "info"]
    assert ("info", "doc_revisions", "SPEC") in [row[:3] for row in rows]
    screenshot(app, "TV_0430_anomalies_information")
    assert click_zone(app, tab, "document", "SPEC") == "elements"
    assert elements.view.tree.selection() == (elements.doc_iid["SPEC"],)
    assert fingerprints(documents) == before


# --------------------------------------------------------------------------- TV_0440
def test_TV_REQTRACK_0440_a_documents_graph(make_app, docs_copy, expected_docs, screenshot):
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)                             # 1.
    app.select_tab("graph")
    app.update()
    tab, c, r = app.tab("graph"), app.tab("graph").canvas, app.result
    layout = tab.layout
    # 2. un nœud par document : alias, type, éléments, couleur selon la couverture
    assert set(layout.nodes) == {d.alias for d in r.project.documents}
    assert sorted(text_ for text_ in (c.itemcget(i, "text") for i in c.find_withtag("alias"))) == sorted(layout.nodes)
    for alias, node in layout.nodes.items():
        rect = c.find_withtag(f"node:{alias}")[0]
        assert c.itemcget(rect, "fill") == NODE_FILLS[node.state]
        assert node.doc_type == r.project.document(alias).type
        assert node.elements == len(r.graph.document_elements(alias))
    assert all(layout.nodes[a].state == "ok" for a in expected_docs["elements"] if layout.nodes[a].coverage is not None)
    #    une flèche par lien (nature et taux), une flèche pointillée par modificateur
    labels = sorted(c.itemcget(i, "text") for i in c.find_withtag("edge_label"))
    expected_labels = sorted([f"{cov.link.kind} · {cov.percent:.0f} %" for cov in r.coverage.values()]
                             + [e.label for e in layout.edges if e.dashed])
    assert labels == expected_labels
    dashed = [e for e in layout.edges if e.dashed]
    assert {(e.downstream, e.upstream) for e in dashed} == {(a, m["target"]) for a, m in expected_docs["modifiers"].items()}
    screenshot(app, "TV_0440_graphe")
    # 3. clic sur un nœud, puis sur une arête
    mouse_click(c, *layout.nodes["SRS"].center)
    elements = app.tab("elements")
    assert app.current_tab() == "elements" and elements.view.tree.selection() == (elements.doc_iid["SRS"],)
    app.select_tab("graph")
    app.update()
    edge = next(e for e in layout.edges if e.link == "SDS>SRS")
    from reqtrack.core.overview import edge_points
    x1, y1, x2, y2 = edge_points(layout, edge)
    mouse_click(c, x1 + (x2 - x1) * 0.3, y1 + (y2 - y1) * 0.3)
    assert app.current_tab() == "matrix" and app.tab("matrix").link_var.get() == "SDS>SRS"
    # 4. déplacement d'un nœud, réouverture du projet, disposition automatique
    app.select_tab("graph")
    app.update()
    bu = tab.layout.nodes["BU"]
    start = (bu.x, bu.y)
    mouse_drag(c, *bu.center, 90, 40)
    assert app.current_tab() == "graph"
    moved = (tab.layout.nodes["BU"].x, tab.layout.nodes["BU"].y)
    assert moved == (start[0] + 90, start[1] + 40)
    key = tab.project_key()
    assert load_preferences(app.prefs_dir).graph_positions[key]["BU"] == list(moved)
    screenshot(app, "TV_0440_noeud_deplace")
    reopened = make_app()                                                          # nouvelle session
    open_and_analyse(reopened, docs_copy, use_cache=True)
    reopened.select_tab("graph")
    reopened.update()
    graph = reopened.tab("graph")
    assert (graph.layout.nodes["BU"].x, graph.layout.nodes["BU"].y) == moved
    graph.auto_layout()
    assert (graph.layout.nodes["BU"].x, graph.layout.nodes["BU"].y) == start
    assert key not in load_preferences(reopened.prefs_dir).graph_positions
    screenshot(reopened, "TV_0440_disposition_automatique")
