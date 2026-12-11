"""Acceptation — types et vérifications partagés entre projets (méthode D).

TA_REQTRACK_0017_a : une équipe réutilise les types et les vérifications d'un projet dans un
autre, par une bibliothèque, entièrement depuis l'interface. Copies uniquement : les documents
d'origine ne sont jamais modifiés.
"""
from __future__ import annotations

import pytest

pytest.importorskip("tkinter")

from reqtrack.core import library as libs                                    # noqa: E402
from reqtrack.core.analysis import analyse                                   # noqa: E402
from reqtrack.core.project_io import load_project                            # noqa: E402

from vtools import declared_documents, fingerprints, open_and_analyse        # noqa: E402


def outcome(result) -> dict:
    """Éléments et anomalies d'un résultat, indépendamment du nom des vérifications."""
    g = result.graph
    return {"elements": {a: [e.id for e in g.elements(a)] for a in g.doc_order},
            "issues": sorted((i.severity, i.code, i.doc, i.element) for i in result.issues),
            "coverage": {label: c.covered for label, c in result.coverage.items()}}


def test_TA_REQTRACK_0017_a_shared_types_and_checks(make_app, docs_copy, demo_copy, tmp_path, screenshot,
                                                    expected_docs):
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    documents = declared_documents(docs_copy) + declared_documents(demo_copy)
    before = fingerprints(documents)
    app = make_app()

    # 1. la documentation REQTRACK n'a aucun type propre : bibliothèque standard et paramètres
    open_and_analyse(app, docs_copy, use_cache=False)
    assert app.project.doc_types == {}
    origins = {str(row[1]) for row in app.tab("project").types.rows()}
    assert origins == {"Standard"}
    params = {row[0]: row[6] for row in app.tab("project").documents.rows()}
    assert params["SRS"].startswith("identifiant=SP_REQTRACK_")
    g = app.result.graph
    assert {a: len(g.elements(a)) for a in g.doc_order if not g.is_modifier(a)} == expected_docs["elements"]
    assert not [i for i in app.result.issues if i.severity == "error"]
    screenshot(app, "TA_0017_documentation_standard")

    # 2. types et vérifications de la démonstration exportés vers une bibliothèque
    open_and_analyse(app, demo_copy, use_cache=False)
    demo = outcome(app.result)
    demo_project = app.project
    library = app.export_types(tmp_path / "commun" / "supervision.yaml", checks=True, name="Supervision")
    exported = libs.load_library(library)
    assert set(exported.doc_types) == set(demo_project.doc_types) and len(exported.checks) == 2

    # 3. un nouveau projet déclare la bibliothèque, reprend les documents et applique ses vérifications
    app.new_project()
    project = app.project
    project.base_dir = tmp_path / "nouveau"
    project.base_dir.mkdir()
    tab = app.tab("project")
    dialog = tab.libraries_dialog(modal=False)
    dialog.add_library(library)
    screenshot(dialog, "TA_0017_bibliotheque_declaree")
    assert dialog.ok() is True
    tab.set_libraries(dialog.result)
    assert project.doc_types == {}
    for doc in demo_project.documents:
        tab.add_document(demo_project.resolve_path(doc), doc.alias, doc.type)
    for link in demo_project.links:
        tab.add_link(link.downstream, link.upstream, link.kind)
    checks = app.tab("checks")
    for name, spec in zip(exported.checks, demo_project.checks):
        checks.add_from_library(name, spec.documents)
    assert all(c.use and not c.params for c in project.checks)
    assert app.save_project_as(project.base_dir / "nouveau.rqtk.yaml")
    open_and_analyse(app, project.base_dir / "nouveau.rqtk.yaml", use_cache=False)
    assert outcome(app.result) == demo                    # mêmes éléments et anomalies, sans type redéfini
    app.select_tab("checks")
    screenshot(app, "TA_0017_nouveau_projet")

    # 4. un type adapté dans le nouveau projet : seul ce projet change
    tab = app.tab("project")
    adapted = tab.copy_type_to_project("ESSAIS_MD")
    adapted.element.start.pattern = adapted.element.start.pattern.replace(r"ESSAI-\d{2}", r"ESSAI-0[123]")
    assert app.save_project()
    open_and_analyse(app, project.base_dir / "nouveau.rqtk.yaml", use_cache=False)
    assert [e.id for e in app.result.graph.elements("ESSAIS")] == ["ESSAI-01", "ESSAI-02", "ESSAI-03"]
    assert outcome(analyse(load_project(demo_copy), use_cache=False)) == demo      # démonstration intacte
    assert libs.load_library(library).doc_types == exported.doc_types               # bibliothèque intacte
    assert fingerprints(documents) == before                                        # documents intacts
