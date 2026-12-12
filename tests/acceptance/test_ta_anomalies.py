"""Acceptation — revue des anomalies et mise au point des vérifications (méthode D).

TA_REQTRACK_0020_a. L'essai porte sur une copie de la documentation REQTRACK : les documents
d'origine ne sont jamais modifiés.
"""
from __future__ import annotations

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("docx")

from reqtrack.core.checks import issues_by_element                    # noqa: E402
from reqtrack.core.model import CheckSpec, Derivation                  # noqa: E402
from reqtrack.core.overview import dashboard_data                      # noqa: E402
from reqtrack.i18n import tr                                           # noqa: E402
from reqtrack.reports import build_report, preset                      # noqa: E402

from vtools import declared_documents, fingerprints, open_and_analyse, pump_until  # noqa: E402

DERIVED = ("SRS", "SP_REQTRACK_NFR_0150_a")
# trop stricte : toute exigence de la SRS devrait être vérifiée par un test et par lui seul
STRICT = {"kind": "attribute_values", "severity": "warning", "documents": ["SRS"], "name": "TEST_SEULEMENT",
          "params": {"attribute": "justification", "values": ["T"], "split": "[,;\\s]+"}}


def reanalyse(app) -> None:
    assert app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)
    assert app.result is not None


def test_TA_REQTRACK_0020_a_issue_review_and_check_tuning(make_app, docs_copy, screenshot):
    documents = declared_documents(docs_copy)
    before = fingerprints(documents)
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    # 1. l'exigence dérivée de la SRS dans chaque vue
    derived = app.result.graph.element(DERIVED)
    assert derived is not None and derived.derivation == Derivation.DERIVED_JUSTIFIED
    elements = app.tab("elements")
    app.select_tab("elements")
    assert elements.select(DERIVED)
    deriv_col = list(elements.view.tree.cget("columns")).index("derivation")
    assert elements.view.tree.item(elements.iid_of[DERIVED], "values")[deriv_col] == Derivation.DERIVED_JUSTIFIED.value
    assert "derived" in elements.view.tree.item(elements.iid_of[DERIVED], "tags")
    assert tr("gui.detail.derivation", derivation=Derivation.DERIVED_JUSTIFIED.value) in elements.detail_text()
    screenshot(app, "TA_0020_derivee_srs")
    app.select_tab("vcycle")
    canvas = app.tab("vcycle").canvas
    boxes = {t for i in canvas.find_withtag("derived") for t in canvas.gettags(i) if t.startswith("box:")}
    assert "box:SRS" in boxes
    justified = sum(1 for e in app.result.graph.elements() if e.derivation == Derivation.DERIVED_JUSTIFIED)
    assert dashboard_data(app.result).derived_justified == justified >= 2
    app.select_tab("coverage")
    nodes = app.tab("coverage").children_of("SRS>BU")
    assert nodes[-1] == (tr("gui.coverage.derived_node", count=1, doc="SRS"), ("derived",))
    report = build_report(app.result, preset("derivees"))
    cells = {str(c) for s in report.sections for t in s.tables for row in t.rows for c in row}
    assert DERIVED[1] in cells
    # 2. vérification trop stricte : exigences colorées, anomalies listées pour la sélection
    app.tab("checks").add_check(CheckSpec.from_dict(STRICT, "checks"))
    reanalyse(app)
    strict = [i for i in app.result.issues if i.check == "TEST_SEULEMENT"]
    assert strict
    app.select_tab("elements")
    keys = list(dict.fromkeys((i.doc, i.element) for i in strict))[:3]
    assert elements.select_keys(keys)
    index = issues_by_element(app.result.graph, app.result.issues)
    assert len(elements.issue_rows()) == sum(len(index[k]) for k in keys)
    assert all("issue_warning" in elements.view.tree.item(elements.iid_of[k], "tags") or
               "issue_error" in elements.view.tree.item(elements.iid_of[k], "tags") for k in keys)
    screenshot(app, "TA_0020_anomalies_selection")
    # 3. désactivée sans être supprimée ; enregistrée, rouverte
    index_check = len(app.project.checks) - 1
    app.tab("checks").set_enabled([index_check], False)
    reanalyse(app)
    assert not [i for i in app.result.issues if i.check == "TEST_SEULEMENT"]
    app.select_tab("checks")
    screenshot(app, "TA_0020_verification_desactivee")
    assert app.save_project() is True
    again = make_app()
    open_and_analyse(again, docs_copy, use_cache=False)
    kept = again.project.checks[index_check]
    assert (kept.name, kept.kind, kept.params, kept.enabled) == ("TEST_SEULEMENT", STRICT["kind"], STRICT["params"], False)
    assert not [i for i in again.result.issues if i.check == "TEST_SEULEMENT"]
    assert fingerprints(documents) == before
