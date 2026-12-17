"""TI_REQTRACK_0220_a — vues filtrées de bout en bout sur une copie de la documentation REQTRACK :
analyse, projection, ligne de commande, rapport et interface."""
from __future__ import annotations

import pytest
from _docs import sha256_tree
from vtools import analyse_file, cli

from reqtrack.core.model import ViewCondition, ViewSpec
from reqtrack.core.project_io import load_project, save_project
from reqtrack.core.views import apply_view

DEMO = ViewSpec("D", [ViewCondition("SRS", "justification", "^D$")], "Exigences démontrées")
TESTED = ViewSpec("T-NFR", [ViewCondition("SRS", "justification", "^T$"), ViewCondition("SDD", "justification", "")])


@pytest.fixture
def views_copy(docs_copy):
    project = load_project(docs_copy)
    project.views = [DEMO, TESTED]
    save_project(project, docs_copy)
    return docs_copy


def keys(result, alias):
    return {e.key for e in result.graph.elements(alias)}


def test_TI_REQTRACK_0220_a_views_on_documentation(views_copy, tmp_path):
    docs = views_copy.parent
    before = {**sha256_tree(docs), **sha256_tree(docs, "*.docx")}
    full = analyse_file(views_copy)
    refs_before = [(e.key, [(r.target, r.status) for r in e.references]) for e in full.graph.elements("SDS")]
    view = apply_view(full, "D")                                               # 1. projection
    demo = {e.key for e in full.graph.elements("SRS") if e.values("justification") == ["D"]}
    assert demo and keys(view, "SRS") == demo
    # aval complet des exigences retenues : tout élément qui les cite est gardé, rien d'autre
    for alias, upstream in (("SDS", "SRS"), ("PTV", "SRS")):
        citing = {e.key for e in full.graph.elements(alias)
                  if any((r.resolved_doc, r.target) in keys(view, upstream) for r in e.references)}
        assert keys(view, alias) == citing, alias
    assert keys(view, "BU") == {(r.resolved_doc, r.target) for e in view.graph.elements("SRS") for r in e.references}
    assert all(c.percent == 100.0 for c in view.coverage.values())
    assert not [i for i in view.issues if i.code in ("uncovered", "unknown_reference", "conformity_unknown")]
    # statuts des exigences retenues : tout leur aval est dans la vue, ils sont ceux du projet complet
    assert {k: view.vv.req_status[k] for k in demo} == {k: full.vv.req_status[k] for k in demo}
    # rapports de test (documents modificateurs) : les blocs des cas retenus seulement
    rtv = {e.key[1] for e in view.elements_by_doc["RTV"]}
    assert rtv == {k[1] for k in keys(view, "PTV")}
    # 2. conditions sur deux documents : intersection, le résultat complet reste intact
    both = apply_view(view, "T-NFR")
    assert both.base is full and keys(both, "SRS") <= {e.key for e in full.graph.elements("SRS")
                                                       if e.values("justification") == ["T"]}
    assert full.view is None and refs_before == [(e.key, [(r.target, r.status) for r in e.references])
                                                 for e in full.graph.elements("SDS")]
    # 3. ligne de commande et rapport
    code, out, err = cli("analyse", views_copy, "--view", "D", "--fail-on", "error", "--no-cache", cwd=tmp_path)
    assert code == 0, err
    assert f"Vue : D (SRS.justification ~ ^D$) — Exigences démontrées" in out
    assert f"{len(demo)}/{len(demo)}" in out
    html = tmp_path / "couverture_D.html"
    code, _out, err = cli("report", views_copy, "--preset", "synthese_couverture", "--view", "D", "-o", html,
                          cwd=tmp_path)
    assert code == 0, err
    assert "<dt>Vue</dt><dd>D — Exigences démontrées</dd>" in html.read_text(encoding="utf-8")
    assert {**sha256_tree(docs), **sha256_tree(docs, "*.docx")} == before


@pytest.mark.usefixtures("gui_required")
def test_TI_REQTRACK_0220_a_views_in_gui(make_app, views_copy):
    import time
    app = make_app(views_copy)
    full = analyse_file(views_copy)
    app.on_result(full)
    for name in ("D", "T-NFR", ""):                      # changement de vue sans nouvelle analyse
        t0 = time.perf_counter()
        assert app.set_view(name)
        app.update()
        assert time.perf_counter() - t0 < 5.0
        assert app.full_result is full and (app.result is full if not name else app.result.view.name == name)
    app.select_tab("project")
    app.update()
    tab = app.tab("project")
    counts = [tab.views.tree.item(i, "values")[2] for i in tab.views.tree.get_children()]
    assert counts[0] == str(sum(len(apply_view(full, "D").graph.elements(a)) for a in full.graph.doc_order))
