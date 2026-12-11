"""Acceptation — matrice de conformité établie avec le client (méthode D).

TA_REQTRACK_0019_a.
"""
from __future__ import annotations

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("openpyxl")

from vtools import (campaign_warnings, declared_documents, fingerprints, open_and_analyse,  # noqa: E402
                    pump_until, read_xlsx)

from reqtrack.core.conformity import load_agreements  # noqa: E402
from reqtrack.i18n import tr  # noqa: E402

NEED = ("BU", "BU_REQTRACK_0014")
COMMENT = "Exécutable Windows livré séparément, hors du périmètre de la recette"


def test_TA_REQTRACK_0019_a_conformity_matrix_for_customer(make_app, docs_copy, tmp_path, screenshot):
    documents = declared_documents(docs_copy)
    before = fingerprints(documents)
    accords = docs_copy.parent / "reqtrack_docs.conformite.yaml"
    listing = {p.name for p in docs_copy.parent.iterdir()}
    app = make_app()
    app.geometry("1280x800")
    open_and_analyse(app, docs_copy)
    # 1. matrice du besoin : niveau attendu lu dans le document, niveau convenu, justification
    assert app.show_conformity("BU")
    tab = app.tab("conformity")
    report = app.result.conformity["BU"]
    assert len(tab.rows()) == len(report.rows) == len(app.result.graph.elements("BU"))
    for row in report.rows:
        assert row.expected == row.element.attr("conformite") == "C" and row.agreed == "C", row.element.id
        assert row.justification.covered_by and row.justification.tests, row.element.id
    assert all(r[7].startswith("Couverte par SRS") and "vérifiée par" in r[7] for r in tab.rows())
    screenshot(app, "TA_0019_matrice")
    # 2. niveau PC convenu avec le client, commenté : écart signalé, synthèse à jour
    tab.select(NEED)
    tab.agreed_var.set("PC")
    tab.comment.insert("1.0", COMMENT)
    assert tab.on_apply() == 1 and app.modified
    row = next(r for r in tab.rows() if r[0] == NEED[1])
    assert row[2:5] == ("C", "PC", tr("gui.yes")) and row[6] == COMMENT
    assert "écart de conformité" in tab.issues_label.cget("text")
    assert [(i.element, i.code) for i in app.result.issues
            if i.code.startswith("conformity_") and i.code != "conformity_unverified"] == [(NEED[1], "conformity_gap")]
    assert NEED[1] not in campaign_warnings(app.result)      # les autres : besoins C non encore vérifiés
    assert "C 29 · PC 1" in tab.summary_text() and "1 écart(s)" in tab.summary_text()
    screenshot(app, "TA_0019_ecart")
    # 3. enregistrement, réouverture : l'accord est conservé
    assert app._save_to(docs_copy) is True
    assert load_agreements(accords).get(NEED).comment == COMMENT
    open_and_analyse(app, docs_copy)
    assert app.project.agreements.get(NEED).level == "PC"
    app.show_conformity("BU")
    assert next(r for r in tab.rows() if r[0] == NEED[1])[3] == "PC"
    # 4. matrice XLSX pour le client, depuis l'onglet Rapports
    out = tmp_path / "client" / "matrice_conformite.xlsx"
    assert app.tab("reports").generate("matrice_conformite", out, open_after=False) is not None
    pump_until(app, lambda: not app.tasks)
    book = read_xlsx(out)
    assert book["rows"] == [5, 30]
    summary, matrix = book["wb"].worksheets[1], book["wb"].worksheets[2]
    assert [c.value for c in summary[1]] == ["Document", "Niveau", "Attendu", "Convenu"]
    lines = {r[0].value: [c.value for c in r] for r in matrix.iter_rows(min_row=2)}
    assert lines[NEED[1]][2:5] == ["C", "PC", "oui"] and COMMENT in lines[NEED[1]]
    assert matrix.auto_filter.ref and matrix.freeze_panes == "A2"
    # seuls le projet et son fichier des accords sont écrits ; aucun document n'est modifié
    assert fingerprints(documents) == before
    assert {p.name for p in docs_copy.parent.iterdir()} - listing <= {".reqtrack_cache"}
