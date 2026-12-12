"""TI_REQTRACK_0100_a — IHM pilotée sur une copie de la documentation REQTRACK.

Ouverture du projet, analyse en arrière-plan avec traitement des événements, contenu de chaque
onglet, propagation d'une sélection, modification du projet par les éditeurs, génération d'un
rapport depuis l'onglet Rapports ; aucun traitement d'événement ne dépasse 200 ms et les
documents ne sont jamais modifiés."""
import time

import pytest

pytest.importorskip("tkinter")

from reqtrack.i18n import tr                       # noqa: E402

from _docs import DOCS, sha256_tree                # noqa: E402
from vtools import campaign_warnings                 # noqa: E402

MAX_EVENT_S = 0.200


def test_TI_REQTRACK_0100_a_gui_driven_on_reqtrack_docs(make_app, docs_copy, expected_docs, tmp_path, pump):
    originals, copies = sha256_tree(DOCS), sha256_tree(docs_copy.parent)
    app = make_app()
    assert app.open_project(docs_copy) is True
    app.update()

    # 1. analyse en arrière-plan : l'IHM reste réactive
    assert app.run_analysis() is True
    worst = pump(app, lambda: not app.analysing, timeout=120)
    assert app.result is not None and not app.result.doc_errors
    assert worst < MAX_EVENT_S, f"traitement d'événement de {worst * 1000:.0f} ms"
    total = sum(expected_docs["elements"].values())
    unverified = campaign_warnings(app.result)       # besoins convenus « C » mais pas encore vérifiés
    assert app.summary_var.get() == tr("gui.summary", elements=total, error=0, warning=len(unverified),
                                                 info=len(expected_docs["issues"]["info"]))

    # 2. contenu de chaque onglet (rafraîchis à l'affichage, chacun en moins de 200 ms)
    durations = {}
    for key in app.tabs:
        t0 = time.perf_counter()
        app.select_tab(key)
        app.update()
        durations[key] = time.perf_counter() - t0
    assert max(durations.values()) < MAX_EVENT_S, durations

    project = app.tab("project")
    rows = {r[0]: r for r in project.documents.rows()}
    modifiers = expected_docs["modifiers"]
    blocks = {alias: m["blocks"] for alias, m in modifiers.items()}
    assert {alias: int(r[3]) for alias, r in rows.items()} == {**expected_docs["elements"], **blocks}
    assert {alias: r[5] for alias, r in rows.items() if r[5]} == {a: m["target"] for a, m in modifiers.items()}
    assert len(project.links.rows()) == len(app.project.links)

    elements = app.tab("elements")
    for alias, count in expected_docs["elements"].items():
        assert len(elements.rows(alias)) == count
    assert not any(elements.rows(alias) for alias in modifiers)     # blocs affichés avec leur cas
    coverage = app.tab("coverage")
    assert len(coverage.view.tree.get_children("")) == len(app.project.links)
    assert all(c.percent == expected_docs["coverage_percent"] for c in app.result.coverage.values())
    matrix = app.tab("matrix")
    assert matrix.link_var.get() == next(iter(app.result.coverage))
    assert 0 < matrix.drawn_cells <= len(matrix.model.rows) * len(matrix.model.cols)
    vcycle = app.tab("vcycle")
    assert set(vcycle.boxes) == set(expected_docs["elements"]) | set(modifiers)
    assert vcycle.boxes["BU"].level == 0 and vcycle.boxes["SDD"].level == 3
    assert vcycle.boxes["PTU"].y == vcycle.boxes["SDD"].y and vcycle.boxes["RTU"].side == "result"
    issues = app.tab("issues")
    assert [r[:4] for r in issues.rows() if r[1] != "conformity_unverified"] == \
        [("info", i["code"], i["doc"], i["element"]) for i in expected_docs["issues"]["info"]]
    assert {r[3] for r in issues.rows() if r[1] == "conformity_unverified"} == unverified

    # 3. propagation d'une sélection : Anomalies → Éléments → Impact (première information)
    info = expected_docs["issues"]["info"][0]
    app.select_tab("issues")
    issues.set_filters(severities=["info"])
    issues.activate(issues.view.tree.get_children("")[0])
    assert app.current_tab() == "elements"
    assert elements.selected_key() == (info["doc"], info["element"])
    assert elements.detail_text().startswith(f"{info['doc']}:{info['element']} — ")
    elements.impact_selected()
    impact = app.tab("impact")
    assert app.current_tab() == "impact" and impact.current == (info["doc"], info["element"])
    assert impact.items("down")                         # exigence dérivée : vérifiée par un test

    # 4. les éditeurs modifient le projet (et lui seul)
    assert not app.modified
    app.select_tab("checks")
    checks = app.tab("checks")
    checks.kind.set("attribute_required")
    checks.build_params()
    checks.form.set_value("attribute", "justification")
    checks.set_documents(["SRS"])
    checks.name.set("justification SRS")
    checks.add_check()
    assert app.modified and app.title().startswith("*")
    saved = tmp_path / "projet_modifie.rqtk.yaml"
    assert app.save_project_as(saved) and "justification SRS" in saved.read_text(encoding="utf-8")

    # 5. rapport généré depuis l'onglet Rapports
    app.select_tab("reports")
    output = tmp_path / "synthese_couverture.html"
    app.tab("reports").generate("synthese_couverture", output, open_after=False)
    pump(app, lambda: not app.tasks, timeout=60)
    assert output.is_file() and "SRS" in output.read_text(encoding="utf-8")
    assert app.dialogs.errors == []

    # les documents (originaux et copie analysée) sont inchangés
    assert sha256_tree(DOCS) == originals and sha256_tree(docs_copy.parent) == copies
