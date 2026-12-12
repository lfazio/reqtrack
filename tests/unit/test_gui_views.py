"""TU_REQTRACK_0370_a — vues d'analyse : éléments, couverture, matrice, cycle en V, anomalies,
impact (SDD_REQTRACK_FR_0470_a à SDD_REQTRACK_FR_0510_a)."""
import math

import pytest

pytest.importorskip("tkinter")

from reqtrack import system                                                     # noqa: E402
from reqtrack.core.analysis import analyse                                      # noqa: E402
from reqtrack.core.model import Derivation, DocumentRef, Link                   # noqa: E402
from reqtrack.gui.coverage_tab import coverage_rows, link_label                 # noqa: E402
from reqtrack.gui.elements_tab import element_detail                            # noqa: E402
from reqtrack.gui.impact_tab import resolve_key                                 # noqa: E402
from reqtrack.gui.matrix_tab import CELL, COL_HEADER, ROW_HEADER, matrix_model, visible_range  # noqa: E402
from reqtrack.gui.vcycle_tab import (BOX_H, BOX_W, DX, DY, GAP, MARGIN, border_point, box_stats,  # noqa: E402
                                     compute_levels, layout)
from reqtrack.gui.widgets import ScrolledTree                                      # noqa: E402
from reqtrack.i18n import tr                                                    # noqa: E402


def ids(elements):
    return [e.id for e in elements]


# --------------------------------------------------------------------------- fonctions pures
def test_TU_REQTRACK_0370_a_visible_range():
    assert visible_range(0, 100, 10, 50) == (0, 10)
    assert visible_range(15, 100, 10, 50) == (1, 12)          # cellules partiellement visibles incluses
    assert visible_range(480, 100, 10, 50) == (48, 50)        # borné par le nombre de cellules
    assert visible_range(900, 100, 10, 50) == (50, 50)
    assert visible_range(-20, 100, 10, 50) == (0, 8)
    for degenerate in ((0, 0, 10, 50), (0, 100, 0, 50), (0, 100, 10, 0)):
        assert visible_range(*degenerate) == (0, 0)


def test_TU_REQTRACK_0370_a_vcycle_levels_and_layout(make_project, mini_docs):
    docs, mini_links = mini_docs
    docs["SYS"] = ("REQ", "[R] S_1_a : Système\n")
    docs["NOTE"] = ("REQ", "[R] N_1_a : Hors cycle\n")
    links = [("UP", "SYS", "couvre")] + mini_links
    project = make_project(docs, links)
    # NOTE est une exigence sans lien : niveau 0, placée à gauche
    assert compute_levels(project) == {"SYS": 0, "UP": 1, "DOWN": 2, "NOTE": 0, "TST": 2, "RES": 2}
    boxes = layout(project)
    sys_, up, down, tst, res, note = (boxes[a] for a in ("SYS", "UP", "DOWN", "TST", "RES", "NOTE"))
    assert (up.x - sys_.x, up.y - sys_.y) == (DX, DY) and (down.x - up.x, down.y - up.y) == (DX, DY)
    assert note.y == sys_.y and note.x == sys_.x - (BOX_W + GAP) and note.side == "left"
    assert min(b.x for b in boxes.values()) == MARGIN
    assert (tst.side, tst.y) == ("right", down.y) and tst.x >= down.x + BOX_W + GAP
    assert (res.side, res.x, res.y) == ("result", tst.x + BOX_W + GAP, tst.y)
    rects = [(b.x, b.y, b.x + BOX_W, b.y + BOX_H) for b in boxes.values()]
    for i, a in enumerate(rects):                              # aucune boîte ne se chevauche
        for b in rects[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]

    # cycle de liens « couvre » : pas de récursion infinie ; document hors V en bas
    project.links.append(Link("SYS", "DOWN", "couvre"))
    project.documents.append(DocumentRef("ANNEXE", "annexe.md", "TEST"))
    levels = compute_levels(project)
    assert levels["SYS"] >= 0 and "ANNEXE" not in levels
    boxes = layout(project)
    assert boxes["ANNEXE"].side == "other" and boxes["ANNEXE"].y > max(b.y for a, b in boxes.items() if a != "ANNEXE")


def test_TU_REQTRACK_0370_a_box_stats(mini_result):
    up = box_stats(mini_result, "UP")
    assert (up["elements"], up["coverage"], up["verified"], up["color"]) == (3, pytest.approx(66.7, 0.1), 0.0, "ko")
    down = box_stats(mini_result, "DOWN")
    assert down["verified"] == pytest.approx(33.3, 0.1) and (down["justified"], down["unjustified"]) == (1, 0)
    assert box_stats(mini_result, "TST")["verified"] == 50.0
    res = box_stats(mini_result, "RES")
    assert res["verdicts"] == {"PASSED": 1, "FAILED": 1, "NOT_RUN": 0, "NOT_APPLICABLE": 0}
    assert res["color"] == "ko"


def test_TU_REQTRACK_0370_a_border_point():
    from reqtrack.gui.vcycle_tab import Box
    box = Box("A", 0, 0, "left", 0)
    cx, cy = box.center
    assert border_point(box, cx + 1000, cy) == (BOX_W, cy)
    assert border_point(box, cx, cy - 1000) == (cx, 0)
    assert border_point(box, cx, cy) == (cx, cy)
    assert box.contains(1, 1) and not box.contains(BOX_W + 1, 1)


def test_TU_REQTRACK_0370_a_models(mini_result):
    m = matrix_model(mini_result, "DOWN>UP")
    assert ids(m.rows) == ["A_1_a", "A_2_a", "A_3_a"] and ids(m.cols) == ["B_1_a", "B_2_a", "B_3_a"]
    assert m.marks == {0: {0, 1}, 1: {1}} and m.has(0, 1) and not m.has(2, 0)
    rows = coverage_rows(mini_result, "DOWN>UP")
    assert [(up.id, ids(downs)) for up, downs in rows] == [("A_1_a", ["B_1_a", "B_2_a"]), ("A_2_a", ["B_2_a"]),
                                                           ("A_3_a", [])]
    assert [up.id for up, _ in coverage_rows(mini_result, "DOWN>UP", only_uncovered=True)] == ["A_3_a"]
    assert link_label(mini_result.coverage["DOWN>UP"]) == "DOWN>UP (couvre) — 66.7 % (2/3)"
    assert resolve_key(mini_result, "B_1_a") == ("DOWN", "B_1_a")
    assert resolve_key(mini_result, " RES:T_1_a ") == ("RES", "T_1_a")
    assert resolve_key(mini_result, "T_1_a") is None                   # ambigu (TST et RES)
    assert resolve_key(mini_result, "UP:ZZZ") is None

    text = element_detail(mini_result, mini_result.graph.element(("DOWN", "B_3_a")))
    assert text.splitlines()[0] == "DOWN:B_3_a — Trois"
    assert tr("gui.detail.justification", text="Raison de la dérivation") in text
    assert tr("gui.detail.vstatus", status="Non testée") in text
    text = element_detail(mini_result, mini_result.graph.element(("DOWN", "B_2_a")))
    assert "  A_2_a (couvre) — " in text and "→ UP:A_2_a [Échec]" in text
    assert "  TST:T_2_a (vérifie) — Test deux" in text


# --------------------------------------------------------------------------- onglet Éléments
def test_TU_REQTRACK_0370_a_elements_tree_filters_and_detail(mini_app, pump):
    app = mini_app
    app.select_tab("elements")
    tab = app.tab("elements")
    tree = tab.view.tree
    assert [tree.item(i, "text") for i in tree.get_children("")] == ["UP (3)", "DOWN (3)", "TST (2)", "RES (2)"]
    assert tab.count_label.cget("text") == tr("gui.count", shown=10, total=10)
    assert tab.populated == set()                              # remplissage paresseux
    assert tab.rows("DOWN") == ["B_1_a", "B_2_a", "B_3_a"] and tab.populated == {"DOWN"}
    tags = {tree.item(i, "text"): tree.item(i, "tags") for i in tree.get_children(tab.doc_iid["DOWN"])}
    # B_3_a, dérivée, n'est vérifiée par aucun test : avertissement « non couvert », fond orange
    assert tags == {"B_1_a": ("verified",), "B_2_a": ("failed",), "B_3_a": ("derived", "issue_warning")}
    values = tree.item(tab.iid_of[("DOWN", "B_2_a")], "values")
    assert [str(v) for v in values] == ["Deux", "", "l. 3", "2", Derivation.TRACED.value, "Échec", "", ""]

    tab.set_filter("^B_[12]")
    assert [tree.item(i, "text") for i in tree.get_children("")] == ["DOWN (2)"]
    assert tab.rows("DOWN") == ["B_1_a", "B_2_a"] and tab.count_label.cget("text") == tr("gui.count", shown=2, total=10)
    tab.set_filter("(")                                        # expression invalide : signalée, liste conservée
    assert tab.filter_error.cget("text") and tab.filter_entry.cget("background") == "#ffcdd2"
    assert tab.rows("DOWN") == ["B_1_a", "B_2_a"]
    tab.set_filter("", Derivation.DERIVED_JUSTIFIED.value)
    assert tab.filter_entry.cget("background") == tab.default_bg
    assert [tree.item(i, "text") for i in tree.get_children("")] == ["DOWN (1)"] and tab.rows("DOWN") == ["B_3_a"]
    tab.set_filter("", "")

    tab.filter_var.set("gamma")                                # saisie : filtre différé de 300 ms
    assert tab.debouncer.pending and tab.count_label.cget("text") == tr("gui.count", shown=10, total=10)
    pump(app, lambda: not tab.debouncer.pending, timeout=5)
    assert tab.count_label.cget("text") == tr("gui.count", shown=1, total=10) and tab.rows("UP") == ["A_3_a"]

    # sélection d'un élément masqué par le filtre : filtre levé, détail affiché
    assert tab.select(("TST", "T_2_a")) is True
    assert tab.filter_var.get() == "" and tab.selected_key() == ("TST", "T_2_a")
    assert tab.detail_text().startswith("TST:T_2_a — Test deux")
    assert tab.select(("TST", "ABSENT")) is False
    assert tab.select_document("RES") is True and tree.selection() == (tab.doc_iid["RES"],)
    assert tab.select_document("ABSENT") is False


def test_TU_REQTRACK_0370_a_elements_context_actions(mini_app, monkeypatch):
    app = mini_app
    app.select_element(("UP", "A_1_a"))
    tab = app.tab("elements")
    assert app.current_tab() == "elements" and tab.selected_key() == ("UP", "A_1_a")
    opened = []
    monkeypatch.setattr(system, "open_file", opened.append)
    tab.open_selected_document()
    assert opened == [app.project.base_dir / "UP.md"]
    tab.impact_selected()
    assert app.current_tab() == "impact" and app.tab("impact").current == ("UP", "A_1_a")
    app.show_document("DOWN")
    assert app.current_tab() == "elements" and tab._selected_alias() == "DOWN"


def test_TU_REQTRACK_0370_a_scrollbars_without_python_callbacks(tk_root):
    view = ScrolledTree(tk_root, [("n", "N", 80)], height=4)
    view.pack()
    for i in range(60):
        view.tree.insert("", "end", values=(i,))
    tk_root.deiconify()
    tk_root.update()
    command = str(view.tree.cget("yscrollcommand"))
    bar = view.nametowidget(command.split()[0])
    assert command == f"{bar} set" and str(bar.cget("command")) == f"{view.tree} yview"   # commandes Tcl
    assert str(view.tree.cget("xscrollcommand")).endswith(" set")
    view.tree.yview_moveto(0.5)
    tk_root.update()
    assert bar.get()[0] > 0.3                                     # la barre suit sans rappel Python


def test_TU_REQTRACK_0370_a_refresh_without_result(make_app):
    app = make_app()
    for key in ("elements", "coverage", "matrix", "vcycle", "issues", "impact"):
        app.select_tab(key)                                    # aucun résultat : vues vides, sans erreur
    assert app.tab("elements").count_label.cget("text") == tr("gui.need_analysis")
    assert app.tab("coverage").view.tree.get_children("") == ()
    assert app.tab("matrix").drawn_cells == 0 and app.tab("issues").rows() == []
    assert app.tab("impact").show(("UP", "A_1_a")) is False


# --------------------------------------------------------------------------- onglet Couverture
def test_TU_REQTRACK_0370_a_coverage_tree(mini_app):
    app = mini_app
    app.select_tab("coverage")
    tab = app.tab("coverage")
    tree = tab.view.tree
    assert [tree.item(i, "text") for i in tree.get_children("")] == [
        link_label(app.result.coverage[label]) for label in ("DOWN>UP", "TST>DOWN", "RES>TST")]
    children = tab.children_of("DOWN>UP")
    assert children == [("A_1_a", ("covered",)), ("A_2_a", ("covered",)), ("A_3_a", ("uncovered",)),
                        (tr("gui.coverage.derived_node", count=1, doc="DOWN"), ("derived",))]
    first = tree.get_children(tab.link_iid["DOWN>UP"])[0]
    assert [tree.item(i, "text") for i in tree.get_children(first)] == ["DOWN:B_1_a", "DOWN:B_2_a"]
    assert tab.children_of("TST>DOWN")[-1] == ("B_3_a", ("uncovered",))      # pas de nœud « Dérivés »
    tab.only_uncovered.set(True)
    tab.refresh(app.result)
    assert [c[0] for c in tab.children_of("DOWN>UP")][:1] == ["A_3_a"]


# --------------------------------------------------------------------------- onglet Matrice
def test_TU_REQTRACK_0370_a_matrix_virtualisation(make_app, make_project, tmp_path):
    n = 400
    up = "".join(f"[R] U_{i}_a : Amont {i}\n" for i in range(n))
    down = "".join(f"[R] D_{i}_a : Aval {i}\n[S] U_{i}_a, U_{(i + 1) % n}_a\n" for i in range(n))
    project = make_project({"UP": ("REQ", up), "DOWN": ("REQ", down)}, [("DOWN", "UP", "couvre")], subdir="grand")
    app = make_app()
    app.set_project(project)
    app.on_result(analyse(project, use_cache=False))
    app.select_tab("matrix")
    app.update()
    tab = app.tab("matrix")
    assert tab.link_var.get() == "DOWN>UP"
    assert tab.info.cget("text") == tr("gui.matrix.info", rows=n, cols=n, marks=2 * n)
    w, h = tab.canvas.winfo_width(), tab.canvas.winfo_height()
    assert w > ROW_HEADER and h > COL_HEADER
    max_rows, max_cols = math.ceil((h - COL_HEADER) / CELL) + 1, math.ceil((w - ROW_HEADER) / CELL) + 1
    r0, r1, c0, c1 = tab.drawn
    assert (r0, c0) == (0, 0) and 0 < r1 - r0 <= max_rows and 0 < c1 - c0 <= max_cols
    assert tab.drawn_cells == (r1 - r0) * (c1 - c0) < n * n // 100
    canvas = tab.canvas
    assert len(canvas.find_withtag("rowhead")) == r1 - r0 and len(canvas.find_withtag("colhead")) == c1 - c0
    visible_marks = sum(1 for r in range(r0, r1) for c in tab.model.marks.get(r, ()) if c0 <= c < c1)
    assert len(canvas.find_withtag("mark")) == visible_marks > 0

    tab.scroll_to(200, 150)                                    # défilement : nouvelle fenêtre dessinée
    r0, r1, c0, c1 = tab.drawn
    assert r0 in (199, 200) and c0 in (149, 150) and tab.drawn_cells <= max_rows * max_cols
    row_heads = {canvas.itemcget(i, "text") for i in canvas.find_withtag("rowhead")}
    assert f"U_{r0}_a" in row_heads and "U_0_a" not in row_heads
    assert tab.cell_at(ROW_HEADER - 1, COL_HEADER + 1) is None                # en-tête
    row, col = tab.cell_at(ROW_HEADER + 1, COL_HEADER + 1)
    assert (row, col) == (r0, c0)
    assert tab.tooltip(row, row).startswith(f"UP:U_{row}_a ← DOWN:D_{row}_a — {tr('gui.matrix.linked')}")
    assert tr("gui.matrix.not_linked") in tab.tooltip(0, 200)
    tab.show_tip(ROW_HEADER + 5, COL_HEADER + 5, "infobulle")
    assert tab.tip_text == "infobulle" and canvas.find_withtag("tip")
    tab.hide_tip()
    assert tab.tip_text == "" and not canvas.find_withtag("tip")


def test_TU_REQTRACK_0370_a_matrix_double_click(mini_app):
    app = mini_app
    app.select_tab("matrix")
    app.update()
    tab = app.tab("matrix")
    assert tab.model.marks == {0: {0, 1}, 1: {1}}

    class Event:
        def __init__(self, row, col):
            self.x, self.y = ROW_HEADER + col * CELL + 2, COL_HEADER + row * CELL + 2
    tab._on_double(Event(0, 1))                                # cellule liée : élément aval
    assert app.tab("elements").selected_key() == ("DOWN", "B_2_a")
    app.select_tab("matrix")
    tab._on_double(Event(2, 0))                                # cellule vide : élément amont
    assert app.tab("elements").selected_key() == ("UP", "A_3_a")
    tab.show_link("TST>DOWN")
    assert [e.id for e in tab.model.cols] == ["T_1_a", "T_2_a"]


# --------------------------------------------------------------------------- onglet Cycle en V
def test_TU_REQTRACK_0370_a_vcycle_canvas(mini_app):
    app = mini_app
    app.select_tab("vcycle")
    tab = app.tab("vcycle")
    canvas = tab.canvas
    assert set(tab.boxes) == {"UP", "DOWN", "TST", "RES"}
    assert len(canvas.find_withtag("link")) == 3
    texts = [canvas.itemcget(i, "text") for i in canvas.find_withtag("box:RES") if canvas.type(i) == "text"]
    assert texts == ["RES (2)", tr("gui.vcycle.verdicts", ok=1, ko=1, ne=0, na=0)]
    derived = canvas.find_withtag("derived")
    assert len(derived) == 1 and "box:DOWN" in canvas.gettags(derived[0])
    rect = next(i for i in canvas.find_withtag("box:UP") if canvas.type(i) == "rectangle")
    assert canvas.itemcget(rect, "fill") == "#ffcdd2"
    box = tab.boxes["DOWN"]
    assert tab.box_at(box.x + 5, box.y + 5) == "DOWN" and tab.box_at(-50, -50) is None
    tab.click("DOWN")
    assert app.current_tab() == "elements" and app.tab("elements")._selected_alias() == "DOWN"


# --------------------------------------------------------------------------- onglet Anomalies
def test_TU_REQTRACK_0370_a_issues_filters_sort_and_navigation(mini_app):
    app = mini_app
    app.select_tab("issues")
    tab = app.tab("issues")
    assert [r[:4] for r in tab.rows()] == [("warning", "uncovered", "UP", "A_3_a"),
                                           ("warning", "uncovered", "DOWN", "B_3_a"),
                                           ("info", "derived", "DOWN", "B_3_a")]
    assert tab.count.cget("text") == tr("gui.count", shown=3, total=3)
    tab.set_filters(severities=["info"])
    assert [r[1] for r in tab.rows()] == ["derived"]
    tab.set_filters(severities=["warning", "info", "error"], doc="DOWN")
    assert {r[2] for r in tab.rows()} == {"DOWN"} and len(tab.rows()) == 2
    tab.set_filters(doc="")
    tab.view.sort_by("element", descending=True)
    assert [r[3] for r in tab.rows()] == ["B_3_a", "B_3_a", "A_3_a"]
    tab.view.sort_by("element", toggle=True)                   # second clic : ordre inversé
    assert [r[3] for r in tab.rows()][0] == "A_3_a"
    assert tab.view.tree.heading("element", "text").endswith("▲")
    tab.fill()                                                 # le tri est conservé au remplissage
    assert [r[3] for r in tab.rows()][0] == "A_3_a"
    iid = next(i for i, issue in tab.issue_of.items() if issue.element == "A_3_a")
    tab.activate(iid)
    assert app.current_tab() == "elements" and app.tab("elements").selected_key() == ("UP", "A_3_a")


def test_TU_REQTRACK_0370_a_issue_without_element(make_app, make_project, mini_docs):
    project = make_project(*mini_docs)
    project.documents.append(DocumentRef("ABSENT", "absent.md", "REQ"))
    app = make_app()
    app.set_project(project)
    app.on_result(analyse(project, use_cache=False))
    app.select_tab("issues")
    tab = app.tab("issues")
    iid = next(i for i, issue in tab.issue_of.items() if issue.doc == "ABSENT")
    assert tab.issue_of[iid].severity == "error" and tab.issue_of[iid].element == ""
    tab.activate(iid)
    assert app.current_tab() == "elements"
    project_tab = app.tab("project")
    project_tab.refresh(app.result)
    assert project_tab.documents.tree.item("ABSENT", "tags") == ("error",)


# --------------------------------------------------------------------------- onglet Impact
def test_TU_REQTRACK_0370_a_impact_and_snapshot_comparison(mini_app, tmp_path):
    app = mini_app
    app.select_tab("impact")
    tab = app.tab("impact")
    assert tab.show(("UP", "A_1_a")) is True
    assert tab.items("up") == []
    down = tab.items("down")
    assert down[:4] == ["DOWN:B_1_a", "TST:T_1_a", "RES:T_1_a", "DOWN:B_2_a"]
    assert tab.trees["down"].tree.heading("#0", "text") == f"{tr('report.col.id')} ({len(down)})"
    tab.depth_var.set("1")
    tab.show()                                                 # élément saisi, profondeur 1
    assert tab.items("down") == ["DOWN:B_1_a", "DOWN:B_2_a"]
    tab.depth_var.set("x")
    assert tab.depth() is None
    tab.element_var.set("T_2_a")
    assert tab.show() is False and tab.message.cget("text")    # ambigu
    tab.element_var.set("RES:T_2_a")
    tab.show()
    assert tab.items("up") == ["TST:T_2_a", "DOWN:B_2_a", "UP:A_2_a", "UP:A_1_a"]
    first = tab.trees["up"].tree.get_children("")[0]
    assert [str(v) for v in tab.trees["up"].tree.item(first, "values")] == ["Test deux", "résultat", "Échoué"]
    tab.element_var.set("b_")
    assert tab.complete() == ["DOWN:B_1_a", "DOWN:B_2_a", "DOWN:B_3_a"]

    tab.refresh(app.result)                                    # nouvelle analyse : élément conservé
    assert tab.current == ("RES", "T_2_a") and tab.items("up")[0] == "TST:T_2_a"

    snapshot = app.take_snapshot(tmp_path / "avant.yaml")
    down_doc = app.project.base_dir / "DOWN.md"                # copie de travail du mini-projet
    down_doc.write_text(down_doc.read_text(encoding="utf-8").replace("Deux", "Deux modifiée")
                        + "[R] B_4_a : Quatre\n[S] A_3_a\n", encoding="utf-8")
    app.on_result(analyse(app.project, use_cache=False))
    assert tab.compare(snapshot) is True
    assert tab.diff_rows("added") == [("DOWN:B_4_a",)]
    assert tab.diff_rows("modified") == [("DOWN:B_2_a", "title, text_hash")]
    assert ("TST:T_2_a",) in tab.diff_rows("impacted") and tab.diff_rows("removed") == []

    bad = tmp_path / "invalide.yaml"
    bad.write_text("elements: [\n", encoding="utf-8")
    assert tab.compare(bad) is False and str(bad) in tab.message.cget("text")
    assert tab.compare(tmp_path / "absent.yaml") is False
    app.dialogs.open_files = [str(snapshot)]
    tab._choose_snapshot()
    assert tab.snapshot_var.get() == str(snapshot)


# --------------------------------------------------------------------------- documents modificateurs
@pytest.fixture
def modifier_app(make_app, make_project, mini_docs, tmp_path):
    """Mini-projet V dont le rapport RES est un document modificateur du plan TST (aucun lien résultat)."""
    from reqtrack.core.project_io import save_project
    docs, links = mini_docs
    docs["RES"] = (*docs["RES"], "TST")
    project = make_project(docs, [l for l in links if l[0] != "RES"], subdir="modif")
    path = save_project(project, tmp_path / "modif" / "modif.rqtk.yaml")
    app = make_app(path)
    app.on_result(analyse(app.project, use_cache=False))
    app.update()
    return app


def test_TU_REQTRACK_0370_a_modifier_views(modifier_app):
    app = modifier_app
    result, project = app.result, app.project
    # cycle en V : le modificateur est placé comme un rapport, à côté du document modifié
    assert compute_levels(project)["RES"] == compute_levels(project)["TST"]
    boxes = layout(project)
    assert (boxes["RES"].side, boxes["RES"].y) == ("result", boxes["TST"].y) and boxes["RES"].x > boxes["TST"].x
    stats = box_stats(result, "RES")
    assert (stats["elements"], stats["modifies"], stats["coverage"]) == (2, "TST", None)
    assert stats["verdicts"] == {"PASSED": 1, "FAILED": 1, "NOT_RUN": 0, "NOT_APPLICABLE": 0}
    assert box_stats(result, "TST")["verified"] == 50.0 and box_stats(result, "TST")["modifies"] is None
    # détail d'un cas : attributs de la surcouche signalés, blocs qui le complètent
    t1 = result.graph.element(("TST", "T_1_a"))
    detail = element_detail(result, t1)
    assert f"  verdict : OK  ({tr('gui.detail.from_modifier')})" in detail
    assert "  methode : T\n" in detail + "\n" and "methode : T  (" not in detail
    assert tr("gui.detail.modified_by") + "\n  RES:T_1_a (l. 1)" in detail
    assert tr("gui.detail.modified_by") not in element_detail(result, result.graph.element(("UP", "A_1_a")))
    # onglet Éléments : pas de nœud pour le modificateur, sa sélection mène au document modifié
    app.select_tab("elements")
    elements = app.tab("elements")
    assert elements.rows("RES") == [] and elements.rows("TST") == ["T_1_a", "T_2_a"]
    assert elements.select_document("RES") is True and elements._selected_alias() == "TST"
    # canevas : boîte titrée « RES → TST », flèche pointillée vers le plan, aucun lien résultat
    app.select_tab("vcycle")
    canvas = app.tab("vcycle").canvas
    texts = [canvas.itemcget(i, "text") for i in canvas.find_withtag("box:RES") if canvas.type(i) == "text"]
    assert texts[0] == tr("gui.vcycle.modifier", alias="RES", target="TST", count=2)
    arrows = canvas.find_withtag("modifier")
    assert len(arrows) == 1 and canvas.itemcget(arrows[0], "dash") and len(canvas.find_withtag("link")) == 2
    # onglet Projet : colonne « Modifie » et décompte des blocs
    rows = {r[0]: r for r in app.tab("project").documents.rows()}
    assert rows["RES"][3] == "2" and rows["RES"][5] == "TST" and rows["TST"][5] == ""
