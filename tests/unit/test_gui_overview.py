"""TU_REQTRACK_0470_a : onglets Tableau de bord et Graphe des documents (SDD_REQTRACK_FR_0610_a)."""
from types import SimpleNamespace

import pytest
from vtools import MINI_DOCS, MINI_LINKS

from reqtrack.core.analysis import analyse
from reqtrack.core.model import Derivation
from reqtrack.core.overview import dashboard_data, edge_points
from reqtrack.core.project_io import load_preferences, save_project
from reqtrack.i18n import tr

UP = """
    # 1 Fonctions
    [R] A_1_a : Alpha
    [J] T
    ## 1.1 Sécurité
    [R] A_2_a : Beta
    [J] I
    [R] A_3_a : Gamma
    [J] T
    """


@pytest.fixture
def overview_app(make_app, make_project, tmp_path):
    """Application sur un mini-projet à document modificateur, titres et révisions."""
    import dataclasses
    docs = dict(MINI_DOCS)
    docs["UP"] = ("REQ", UP)
    docs["RES"] = (*docs["RES"], "TST")
    project = make_project(docs, MINI_LINKS[:2], subdir="ov")
    path = tmp_path / "ov" / "ov.rqtk.yaml"
    save_project(project, path)
    app = make_app(path)
    result = analyse(app.project, use_cache=False)
    beta = result.graph.index["UP"]["A_2_a"]
    beta.revisions, beta.revision_authors = 2, ["Alice", "Bob"]
    stats = tuple(dataclasses.replace(s, revisions=2, revision_authors=("Alice", "Bob")) if s.alias == "UP" else s
                  for s in result.doc_stats)
    app.on_result(dataclasses.replace(result, doc_stats=stats))
    app.update()
    return app


def click(handler, x, y):
    handler(SimpleNamespace(x=x, y=y))


def text_of(canvas, tag):
    return canvas.itemcget(canvas.find_withtag(tag)[0], "text")


def test_TU_REQTRACK_0470_a_dashboard_before_analysis(make_app, mini_project_file):
    app = make_app(mini_project_file)
    app.select_tab("dashboard")
    tab = app.tab("dashboard")
    assert text_of(tab.canvas, "message") == tr("gui.dashboard.need_analysis") and tab.zones == []
    app.on_result(analyse(app.project, use_cache=False))
    app.update()
    assert not tab.canvas.find_withtag("message") and tab.zones


def test_TU_REQTRACK_0470_a_dashboard_values_and_zones(overview_app, pump):
    app = overview_app
    app.select_tab("dashboard")
    app.update()
    tab, c = app.tab("dashboard"), app.tab("dashboard").canvas
    # premier affichage : dessiné à la largeur du canevas, sans attendre le délai de regroupement
    assert c.winfo_width() > 1 and tab._width == c.winfo_width() and not tab.resize.pending
    d = dashboard_data(app.result)
    assert tab.data == d and d.revised[0].alias == "UP"
    values = {k: text_of(c, f"value:{k}") for k in ("documents", "elements", "coverage", "verified", "issues", "derived")}
    assert values == {"documents": "4", "elements": str(d.elements), "coverage": f"{d.coverage_percent:.0f} %",
                      "verified": f"{d.verified_percent:.0f} %", "issues": str(sum(d.issues.values())),
                      "derived": "1"}
    assert text_of(c, "bar_value:DOWN>UP") == "2/3 · 67 %"
    assert text_of(c, "bar_value:TST") == tr("gui.dashboard.completed", done=2, total=2)
    assert text_of(c, "vv_value:UP") == tr("gui.dashboard.verified", done=d.vv[0].counts[next(iter(d.vv[0].counts))],
                                           total=3)
    assert c.find_withtag("seg:UP:FAILED") and not c.find_withtag("seg:UP:VERIFIED")
    assert "Alice, Bob" in text_of(c, "rev:UP")
    zones = {(z.action, z.arg): z for z in tab.zones}
    assert set(zones) == {("project", ""), ("elements", ""), ("coverage", ""), ("vcycle", ""), ("issues", ""),
                          ("derived", ""), ("link", "DOWN>UP"), ("link", "TST>DOWN"), ("document", "UP"),
                          ("document", "DOWN"), ("document", "TST"), ("issues", "error"), ("issues", "warning"),
                          ("issues", "info")}

    def current_zones():
        return {(z.action, z.arg): z for z in tab.zones}

    def activate(key):
        app.select_tab("dashboard")
        app.update()
        # zones du dernier dessin : la fenêtre a pu changer de taille depuis le précédent
        z = current_zones()[key]
        tab._on_motion(SimpleNamespace(x=(z.x1 + z.x2) / 2, y=(z.y1 + z.y2) / 2))
        assert c.cget("cursor") == "hand2"
        click(tab._on_click, (z.x1 + z.x2) / 2, (z.y1 + z.y2) / 2)
        app.update()
        return app.current_tab()

    for key, expected in [(("project", ""), "project"), (("elements", ""), "elements"), (("coverage", ""), "coverage"),
                          (("vcycle", ""), "vcycle")]:
        assert activate(key) == expected
    assert activate(("link", "TST>DOWN")) == "coverage"
    coverage = app.tab("coverage")
    assert coverage.view.tree.selection() == (coverage.link_iid["TST>DOWN"],)
    elements = app.tab("elements")
    for alias in ("UP", "TST"):
        assert activate(("document", alias)) == "elements"
        assert elements.view.tree.selection() == (elements.doc_iid[alias],)
    issues = app.tab("issues")
    assert activate(("issues", "warning")) == "issues"
    assert {s: v.get() for s, v in issues.severity_vars.items()} == {"error": False, "warning": True, "info": False}
    # fenêtre redimensionnée (sous Windows, l'affichage d'un onglet peut la redimensionner) : après le
    # délai de regroupement, le tableau de bord est redessiné et ses zones suivent le nouveau dessin.
    # Élargie : rétrécie, elle pourrait rester sous la largeur minimale du dessin (760 px).
    app.select_tab("dashboard")
    app.update()
    before, width = current_zones()[("issues", "")], c.winfo_width()
    app.geometry(f"{app.winfo_width() + 300}x{app.winfo_height()}")
    pump(app, lambda: abs(tab._width - width) > 40, timeout=10)
    after = current_zones()[("issues", "")]
    assert (after.x1, after.x2) != (before.x1, before.x2)
    # le centre de l'ancienne tuile est hors de la nouvelle : une zone relue avant le dessin serait fausse
    assert not after.contains((before.x1 + before.x2) / 2, (before.y1 + before.y2) / 2)
    assert activate(("issues", "")) == "issues" and all(v.get() for v in issues.severity_vars.values())
    assert activate(("derived", "")) == "elements"
    assert elements.derivation_var.get() == Derivation.DERIVED_JUSTIFIED.value
    assert elements.rows("DOWN") == ["B_3_a"]
    # hors zone : rien ne change
    app.select_tab("dashboard")
    tab._on_motion(SimpleNamespace(x=-50, y=-50))
    click(tab._on_click, -50, -50)
    assert c.cget("cursor") == "" and app.current_tab() == "dashboard"
    # redimensionnement : nouveau dessin seulement au-delà de 40 px
    width = c.winfo_width()
    tab._width = width - 10
    tab._on_resize()
    assert tab._width == width - 10
    tab._width = width - 100
    tab._on_resize()
    assert tab._width == width and tab.zones
    # appel différé annulé à la destruction de l'onglet
    tab.resize.trigger()
    assert tab.resize.pending
    tab.resize._on_destroy(SimpleNamespace(widget=c))
    assert tab.resize.pending
    tab.resize._on_destroy(SimpleNamespace(widget=tab))
    assert not tab.resize.pending


def test_TU_REQTRACK_0470_a_graph_clicks(overview_app):
    app = overview_app
    app.select_tab("graph")
    app.update()
    tab, c = app.tab("graph"), app.tab("graph").canvas
    assert set(tab.layout.nodes) == {"UP", "DOWN", "TST", "RES"} and len(tab.layout.edges) == 3
    assert all(c.find_withtag(f"node:{a}") for a in tab.layout.nodes)
    assert [c.itemcget(c.find_withtag(f"edge:{i}")[0], "dash") != "" for i in range(3)] == [False, False, True]
    assert tab.layout.nodes["UP"].lines()[2] == "3 élém. · 67 %"

    def press_release(x, y):
        app.select_tab("graph")
        click(tab._on_press, x, y)
        click(tab._on_release, x, y)
        app.update()

    press_release(*tab.layout.nodes["UP"].center)                    # nœud → Éléments du document
    elements = app.tab("elements")
    assert app.current_tab() == "elements" and elements.view.tree.selection() == (elements.doc_iid["UP"],)
    press_release(*tab.layout.nodes["RES"].center)                   # modificateur → document modifié
    assert elements.view.tree.selection() == (elements.doc_iid["TST"],)
    for edge, expected in zip(tab.layout.edges, ("matrix", "matrix", "elements")):
        x1, y1, x2, y2 = edge_points(tab.layout, edge)
        press_release((x1 + x2) / 2, (y1 + y2) / 2 + 2)
        assert app.current_tab() == expected, edge
        if expected == "matrix":
            assert app.tab("matrix").link_var.get() == edge.link
    assert elements.view.tree.selection() == (elements.doc_iid["TST"],)
    press_release(5000, 5000)                                         # vide : aucune action
    assert app.current_tab() == "graph"


def test_TU_REQTRACK_0470_a_graph_drag_and_preferences(overview_app):
    app = overview_app
    app.select_tab("graph")
    app.update()
    tab, c = app.tab("graph"), app.tab("graph").canvas
    key = tab.project_key()
    assert key == str(app.project_path.resolve()) and tab.positions() == {}
    node = tab.layout.nodes["DOWN"]
    x0, y0 = node.x, node.y
    cx, cy = node.center
    click(tab._on_press, cx, cy)
    click(tab._on_drag, cx + 2, cy + 1)                              # sous le seuil : pas de déplacement
    assert (node.x, node.y) == (x0, y0)
    click(tab._on_drag, cx + 60, cy + 40)
    click(tab._on_drag, cx + 80, cy + 50)
    click(tab._on_release, cx + 80, cy + 50)
    app.update()
    assert (node.x, node.y) == (x0 + 80, y0 + 50) and app.current_tab() == "graph"
    assert c.coords(c.find_withtag("node:DOWN")[0])[:2] == [x0 + 80, y0 + 50]
    for i, edge in enumerate(tab.layout.edges):                       # flèches recalculées
        if "DOWN" in (edge.downstream, edge.upstream):
            line = next(item for item in c.find_withtag(f"edge:{i}") if c.type(item) == "line")
            assert c.coords(line) == pytest.approx(edge_points(tab.layout, edge), abs=0.01)
    stored = {"DOWN": [round(x0 + 80, 1), round(y0 + 50, 1)]}
    assert tab.positions() == stored
    assert load_preferences(app.prefs_dir).graph_positions == {key: stored}
    tab.draw()                                                        # position conservée au nouveau dessin
    assert (tab.layout.nodes["DOWN"].x, tab.layout.nodes["DOWN"].y) == (x0 + 80, y0 + 50)
    tab.move_node("DOWN", -10000, -10000)                             # jamais hors du canevas
    assert (tab.layout.nodes["DOWN"].x, tab.layout.nodes["DOWN"].y) == (0, 0)
    tab.auto_layout()                                                 # disposition calculée, position oubliée
    assert (tab.layout.nodes["DOWN"].x, tab.layout.nodes["DOWN"].y) == (x0, y0)
    assert tab.positions() == {} and load_preferences(app.prefs_dir).graph_positions == {}
    tab.auto_layout()                                                 # sans position : rien à enregistrer
    # sans résultat d'analyse : graphe du projet seul
    tab.refresh(None)
    tab.project_edited()
    assert set(tab.layout.nodes) == {"UP", "DOWN", "TST", "RES"}
    assert all(n.elements is None for n in tab.layout.nodes.values())


def test_TU_REQTRACK_0470_a_elements_section_and_revisions(overview_app):
    app = overview_app
    app.select_tab("elements")
    elements = app.tab("elements")
    elements.populate("UP")
    tree = elements.view.tree
    values = {tree.item(i, "text"): tree.item(i, "values")[-2:] for i in tree.get_children(elements.doc_iid["UP"])}
    assert values == {"A_1_a": ("1 Fonctions", ""), "A_2_a": ("1 Fonctions › 1.1 Sécurité", "2"),
                      "A_3_a": ("1 Fonctions › 1.1 Sécurité", "")}
    assert elements.select(("UP", "A_2_a"))
    detail = elements.detail_text()
    assert tr("gui.detail.section", section="1 Fonctions › 1.1 Sécurité") in detail
    assert tr("gui.detail.revisions", count=2, authors="Alice, Bob") in detail
    assert elements.select(("UP", "A_1_a"))
    assert tr("gui.detail.revisions", count=2, authors="Alice, Bob") not in elements.detail_text()
    elements.set_filter(text="Sécurité")                              # le filtre porte aussi sur la section
    assert elements.rows("UP") == ["A_2_a", "A_3_a"] and elements.rows("DOWN") == []
