"""Acceptation — lecture d'une spécification Word avec tableaux et images (méthode D).

TA_REQTRACK_0018_a.
"""
from __future__ import annotations

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("docx")
pytest.importorskip("PIL")

from vtools import declared_documents, fingerprints, open_and_analyse, pump_until, read_docx, read_html  # noqa: E402

DIAGRAM = "Schéma de la chaîne d'acquisition"
PLAN = ["1 Exigences fonctionnelles", "2 Exigences non fonctionnelles", "2.1 Performances", "2.2 Sécurité",
        "3 Glossaire"]


def test_TA_REQTRACK_0018_a_word_specification_reading(make_app, demo_copy, tmp_path, screenshot):
    documents = declared_documents(demo_copy)
    before = fingerprints(documents)
    app = make_app()
    app.geometry("1280x800")
    open_and_analyse(app, demo_copy)
    # 1. la spécification Word se lit dans son plan, titres et sous-titres compris
    app.select_tab("document")
    tab = app.tab("document")
    assert tab.show("SPEC")
    pump_until(app, lambda: not tab.rendering)
    items = tab.outline_items()
    assert [label for kind, label in items if kind == "heading"] == PLAN
    assert [label.split(" ")[0] for kind, label in items if kind == "element"] == \
        [e.id for e in app.result.graph.elements("SPEC")]
    page = tab.page_text()
    order = [page.index(h + "\n") for h in PLAN]
    assert order == sorted(order) and page.index("EXF-001") < order[1] < order[2] < page.index("ENF-001") < order[3]
    assert f"[image : {DIAGRAM}]" in page and "Acquittement d'une alarme\t1 s" in page
    assert "[[Normal]]" not in page
    assert tab.select(("SPEC", "EXF-001"))
    screenshot(app, "TA_0018_specification_document")
    # 2. le détail des exigences présente leur schéma et leur tableau
    elements = app.tab("elements")
    app.select_element(("SPEC", "EXF-001"))
    app.update()
    detail = elements.detail_text()
    assert elements.detail_renderer.images_shown == 1 and f"[image : {DIAGRAM}]" in detail
    screenshot(app, "TA_0018_detail_schema")
    app.select_element(("SPEC", "ENF-002"))
    app.update()
    detail = elements.detail_text()
    assert "Commande\tDélai maximal\nDémarrage d'une pompe\t2 s" in detail and "[[Normal]]" not in detail
    screenshot(app, "TA_0018_detail_tableau")
    # 3. présentation de la spécification en HTML et en DOCX, depuis l'onglet Rapports
    reports = app.tab("reports")
    for fmt in ("html", "docx"):
        assert reports.generate("presentation_documents", tmp_path / f"presentation.{fmt}", open_after=False)
        pump_until(app, lambda: not app.tasks)
    text = read_html(tmp_path / "presentation.html")["text"]
    assert text.count("data:image/png;base64,") == 1 and "Démarrage d&#x27;une pompe" in text
    assert all(f">{h}</h" in text for h in PLAN)
    word = read_docx(tmp_path / "presentation.docx")
    assert word["images"] == 1
    paragraphs = [p.text for p in word["doc"].paragraphs]
    assert all(h in paragraphs for h in PLAN)
    cells = {c.text for t in word["doc"].tables for row in t.rows for c in row.cells}
    assert "Démarrage d'une pompe" in cells
    # aucun document n'est modifié
    assert fingerprints(documents) == before
