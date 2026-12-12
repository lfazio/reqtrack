"""TU_REQTRACK_0580_a — anomalies dans l'onglet Éléments (SDD_REQTRACK_FR_0470_a, SDD_REQTRACK_FR_0250_a)."""
from __future__ import annotations

import time
from collections import Counter

import pytest
from vtools import MINI_DOCS

from reqtrack.core.analysis import analyse
from reqtrack.core.checks import Issue, issues_by_element, severity_counts, worst_severity
from reqtrack.core.model import DocumentRef
from reqtrack.core.project_io import save_project

MAX_EVENT_S = 0.200

# mini-projet V : le rapport RES complète le plan TST ; B_4_a cite une source inconnue ; ABS est absent
DOCS = dict(MINI_DOCS)
DOCS["DOWN"] = ("REQ", MINI_DOCS["DOWN"][1].rstrip(" ") + "        [R] B_4_a : Quatre\n        [S] A_9_a\n")
DOCS["RES"] = ("RES", MINI_DOCS["RES"][1], "TST")
LINKS = [("DOWN", "UP", "couvre"), ("TST", "DOWN", "vérifie")]
# verdict KO de T_2_a refusé : l'avertissement porte sur le bloc RES:T_2_a, rangé sous TST:T_2_a
CHECKS = [{"name": "VERDICT_OK", "kind": "attribute_values", "severity": "warning", "documents": ["RES"],
           "params": {"attribute": "verdict", "values": ["OK"]}}]


@pytest.fixture
def project(make_project):
    p = make_project(DOCS, LINKS, checks=CHECKS)
    p.documents.append(DocumentRef("ABS", "absent.md", "REQ"))
    return p


def test_TU_REQTRACK_0580_a_issue_index(project):
    result = analyse(project, use_cache=False)
    index = issues_by_element(result.graph, result.issues)
    assert sum(len(v) for v in index.values()) == len(result.issues)      # chaque anomalie rangée une fois
    assert not any(doc == "RES" for doc, _ in index)                      # blocs du modificateur : sous le cas
    block = [i for i in index[("TST", "T_2_a")] if i.code == "attribute_values"]
    assert len(block) == 1 and block[0].doc == "RES"
    assert any(i.code == "unknown_reference" for i in index[("DOWN", "B_4_a")])
    assert [i.code for i in index[("ABS", "")]] == ["document_error"]
    assert worst_severity(index[("DOWN", "B_4_a")]) == "error" and worst_severity([]) == ""
    sample = [Issue("info", "a", "D", "x", ""), Issue("warning", "b", "D", "x", ""), Issue("info", "c", "D", "x", "")]
    assert worst_severity(sample) == "warning"
    assert severity_counts(sample) == {"warning": 1, "info": 2}


def _app(make_app, project, tmp_path):
    path = tmp_path / "proj" / "p.rqtk.yaml"
    save_project(project, path)
    app = make_app(path)
    app.on_result(analyse(app.project, use_cache=False))
    app.select_tab("elements")
    app.update()
    return app


def _timed(app, func, *args):
    start = time.perf_counter()
    out = func(*args)
    app.update()
    assert time.perf_counter() - start < MAX_EVENT_S, func.__name__
    return out


def test_TU_REQTRACK_0580_a_column_and_colours(make_app, project, tmp_path):
    app = _app(make_app, project, tmp_path)
    tab, tree = app.tab("elements"), app.tab("elements").view.tree
    index = issues_by_element(app.result.graph, app.result.issues)
    for alias in ("UP", "DOWN", "TST"):
        tab.rows(alias)
        for e in app.result.graph.elements(alias):
            iid = tab.iid_of[e.key]
            tags, issues = tree.item(iid, "tags"), index.get(e.key, [])
            assert tree.set(iid, "issues") == tab.counts_label(issues)
            worst = worst_severity(issues)
            assert ("issue_error" in tags) == (worst == "error") and ("issue_warning" in tags) == (worst == "warning")
    assert tree.set(tab.iid_of[("DOWN", "B_4_a")], "issues").startswith("1 E")
    assert "failed" in tree.item(tab.iid_of[("TST", "T_2_a")], "tags")             # couleur V&V conservée
    assert "issue_warning" in tree.item(tab.iid_of[("TST", "T_2_a")], "tags")
    for alias, worst in (("DOWN", "issue_error"), ("ABS", "issue_error"), ("TST", "issue_warning")):
        assert worst in tree.item(tab.doc_iid[alias], "tags"), alias
    assert str(tree.tag_configure("issue_error", "background")) and str(tree.tag_configure("issue_warning", "background"))
    assert "RES" not in tab.doc_iid


def test_TU_REQTRACK_0580_a_issue_panel(make_app, project, tmp_path):
    app = _app(make_app, project, tmp_path)
    tab = app.tab("elements")
    index = issues_by_element(app.result.graph, app.result.issues)
    _timed(app, tab.select, ("DOWN", "B_4_a"))
    assert [r[1] for r in tab.issue_rows()] == [i.code for i in index[("DOWN", "B_4_a")]]
    keys = [("DOWN", "B_4_a"), ("TST", "T_2_a")]
    _timed(app, tab.select_keys, keys)
    assert Counter(r[1] for r in tab.issue_rows()) == Counter(i.code for k in keys for i in index[k])
    assert tab.selected_keys() == keys
    _timed(app, tab.select_document, "ABS")
    assert [r[1] for r in tab.issue_rows()] == ["document_error"]
    _timed(app, tab.select_document, "DOWN")
    expected = [i for (doc, _), issues in index.items() if doc == "DOWN" for i in issues]
    assert len(tab.issue_rows()) == len(expected)
    # double clic : l'élément de l'anomalie est sélectionné
    _timed(app, tab.select_keys, [("TST", "T_2_a")])
    row = next(iid for iid, issue in tab.issue_of.items() if issue.code == "attribute_values")
    _timed(app, tab.activate_issue, row)
    assert tab.selected_key() == ("TST", "T_2_a")


def test_TU_REQTRACK_0580_a_filter(make_app, project, tmp_path):
    app = _app(make_app, project, tmp_path)
    tab = app.tab("elements")
    index = issues_by_element(app.result.graph, app.result.issues)
    _timed(app, lambda: tab.set_filter(issues_only=True))
    for alias in ("UP", "DOWN", "TST"):
        assert tab.rows(alias) == [e.id for e in app.result.graph.elements(alias) if index.get(e.key)], alias
    assert "ABS" in tab.doc_iid                                       # anomalie de niveau document
    tab.set_filter(issues_only=False)
    assert tab.rows("DOWN") == [e.id for e in app.result.graph.elements("DOWN")]
