"""TU_REQTRACK_0650_a — vues filtrées : périmètre, résultat projeté, projet, ligne de commande, rapports, IHM."""
import copy

import pytest

from reqtrack import cli
from reqtrack.core.analysis import analyse
from reqtrack.core.impact import load_snapshot
from reqtrack.core.model import ViewCondition, ViewSpec
from reqtrack.core.project_io import load_project, save_project, validate_project
from reqtrack.core.views import apply_view, find_view, project_view, view_scope
from reqtrack.core.vv import VStatus
from reqtrack.errors import ProjectError
from reqtrack.i18n import tr
from reqtrack.reports.builders import build_report
from reqtrack.reports.model import ReportSpec

# Besoin → SRS (impact SW ou HW) → SDS (un élément mixte, deux dérivés) ; plan de validation et résultats.
DOCS = {
    "BU": ("REQ", """
        [R] B_1_a : Besoin logiciel
        [J] T
        [R] B_2_a : Besoin matériel
        [J] T
        [R] B_3_a : Besoin mixte
        [J] A
        """),
    "SRS": ("REQI", """
        [R] S_1_a : Logiciel un
        [S] B_1_a
        [I] SW
        [J] T
        [R] S_2_a : Matériel
        [S] B_2_a
        [I] HW
        [R] S_3_a : Logiciel deux
        [S] B_3_a
        [I] SW
        [J] I
        [R] S_4_a : Matériel deux
        [S] B_3_a
        [I] HW
        [R] S_5_a : Sans impact
        [S] B_1_a
        """),
    "SDS": ("REQI", """
        [R] A_1_a : Composant logiciel
        [S] S_1_a
        [R] A_2_a : Composant matériel
        [S] S_2_a
        [R] A_3_a : Composant mixte
        [S] S_3_a, S_4_a
        [R] A_4_a : Dérivé logiciel
        [S] Dérivée
        [D] Diagnostic
        [I] SW
        [R] A_5_a : Dérivé sans impact
        [S] Dérivée
        [D] Trace
        """),
    "PTV": ("TEST", """
        [T] T_1_a : essai un
        [S] S_1_a
        [T] T_2_a : essai deux
        [S] S_2_a
        [T] T_3_a : essai trois
        [S] S_3_a
        """),
    "RES": ("RES", """
        [X] T_1_a : OK
        [X] T_2_a : KO
        [X] T_3_a : OK
        """),
}
LINKS = [("SRS", "BU", "couvre"), ("SDS", "SRS", "couvre"), ("PTV", "SRS", "vérifie"), ("RES", "PTV", "résultat")]
SW = ViewSpec("SW", [ViewCondition("SRS", "impact", "^SW$")], "Exigences logicielles")
HW = ViewSpec("HW", [ViewCondition("SRS", "impact", "^HW$")])


@pytest.fixture
def views_project(make_project, std_types):
    types = copy.deepcopy(std_types)
    types["REQI"] = copy.deepcopy(std_types["REQ"])
    types["REQI"]["attributes"].append({"name": "impact", "pattern": r"^\[I\]\s*(?P<value>\S+)\s*$"})
    project = make_project(DOCS, LINKS, types=types)
    project.views = [copy.deepcopy(SW), copy.deepcopy(HW)]
    return project


@pytest.fixture
def full(views_project):
    return analyse(views_project, use_cache=False)


def ids(keys):
    return sorted(f"{d}:{i}" for d, i in keys)


def test_TU_REQTRACK_0650_a_scope(full):
    assert ids(view_scope(full, SW)) == [
        "BU:B_1_a", "BU:B_3_a", "PTV:T_1_a", "PTV:T_3_a", "RES:T_1_a", "RES:T_3_a",
        "SDS:A_1_a", "SDS:A_3_a", "SDS:A_4_a", "SRS:S_1_a", "SRS:S_3_a"]
    # élément mixte A_3 gardé dans les deux vues ; ancêtres seulement (B_1 sans S_5)
    assert ids(view_scope(full, HW)) == [
        "BU:B_2_a", "BU:B_3_a", "PTV:T_2_a", "RES:T_2_a", "SDS:A_2_a", "SDS:A_3_a", "SRS:S_2_a", "SRS:S_4_a"]
    # éléments sans l'attribut retenus sur demande
    missing = ViewSpec("SW+", SW.conditions, include_missing=True)
    assert "SRS:S_5_a" in ids(view_scope(full, missing)) and "SRS:S_2_a" not in ids(view_scope(full, missing))
    # ET dans un document ; intersection des périmètres de plusieurs documents
    both = ViewSpec("SW-T", [ViewCondition("SRS", "impact", "^SW$"), ViewCondition("SRS", "justification", "^T$")])
    assert [k for k in ids(view_scope(full, both)) if k.startswith("SRS")] == ["SRS:S_1_a"]
    cross = ViewSpec("X", [ViewCondition("SRS", "impact", "^SW$"), ViewCondition("BU", "justification", "^T$")])
    assert ids(view_scope(full, cross)) == ["BU:B_1_a", "PTV:T_1_a", "RES:T_1_a", "SDS:A_1_a", "SRS:S_1_a"]


def test_TU_REQTRACK_0650_a_projected_result(full):
    before = [(r.target, r.status) for r in full.graph.index["SDS"]["A_3_a"].references]
    v = project_view(full, SW)
    assert v.view is SW and v.base is full and v.project.documents is full.project.documents
    assert [l.label for l in v.project.links] == [l.label for l in full.project.links]
    assert [e.id for e in v.graph.elements("SRS")] == ["S_1_a", "S_3_a"]
    assert {label: (c.covered, c.total) for label, c in v.coverage.items()} == {
        "SRS>BU": (2, 2), "SDS>SRS": (2, 2), "PTV>SRS": (2, 2), "RES>PTV": (2, 2)}
    # référence vers l'exigence matérielle écartée : ni référence inconnue, ni arête
    assert [r.target for r in v.graph.index["SDS"]["A_3_a"].references] == ["S_3_a"]
    assert not [i for i in v.issues if i.code in ("unknown_reference", "uncovered")]
    assert [(i.element, i.code) for i in v.issues if i.code == "derived"] == [("A_4_a", "derived")]
    assert v.vv.req_status[("BU", "B_1_a")] == VStatus.VERIFIED
    # cadre : liens dont l'aval est le document filtré ou en aval ; les ancêtres ne sont qu'un contexte
    sds = project_view(full, ViewSpec("A", [ViewCondition("SDS", "impact", "^SW$")]))
    assert [l.label for l in sds.project.links] == ["SDS>SRS"] and list(sds.coverage) == ["SDS>SRS"]
    assert ids(e.key for a in sds.graph.doc_order for e in sds.graph.elements(a)) == ["SDS:A_4_a"]
    h = apply_view(v, "HW")                            # depuis une vue : projection du résultat complet
    assert h.view.name == "HW" and h.base is full
    assert h.vv.req_status[("BU", "B_2_a")] == VStatus.FAILED and ("BU", "B_1_a") not in h.vv.req_status
    # résultat complet intact
    assert [(r.target, r.status) for r in full.graph.index["SDS"]["A_3_a"].references] == before
    assert any(i.code == "uncovered" and i.element == "S_5_a" for i in full.issues)
    assert apply_view(h, "") is full and apply_view(full) is full


def test_TU_REQTRACK_0650_a_project_and_validation(views_project, tmp_path):
    path = save_project(views_project, tmp_path / "vues.rqtk.yaml")
    loaded = load_project(path)
    assert [v.to_dict() for v in loaded.views] == [SW.to_dict(), HW.to_dict()]
    assert "views" in path.read_text(encoding="utf-8")
    assert find_view(loaded, "SW").description == "Exigences logicielles"
    with pytest.raises(ProjectError, match="SW, HW"):
        find_view(loaded, "XX")
    assert not [i for i in validate_project(loaded) if i.key_path.startswith("views")]
    loaded.views += [ViewSpec("SW"), ViewSpec("", [ViewCondition("RES", "verdict", "(")]),
                     ViewSpec("Z", [ViewCondition("NOPE", "", "x"), ViewCondition("SRS", "inconnu", "x")])]
    found = {(i.key_path, i.message) for i in validate_project(loaded) if i.key_path.startswith("views")}
    assert all(i.severity == "warning" for i in validate_project(loaded) if i.key_path.startswith("views"))
    assert ("views[2].name", tr("val.view_dup", name="SW")) in found
    assert ("views[2].conditions", tr("val.view_no_condition")) in found
    assert ("views[3].name", tr("val.view_name_empty")) in found
    assert any(k == "views[3].conditions[0].pattern" for k, _ in found)
    assert ("views[4].conditions[0].document", tr("val.link_doc_unknown", alias="NOPE")) in found
    assert ("views[4].conditions[0].attribute", tr("project.required")) in found
    assert ("views[4].conditions[1].attribute", tr("val.view_attribute", attribute="inconnu", type="REQI")) in found
    # une vue invalide n'empêche pas l'analyse, seulement son application
    result = analyse(loaded, use_cache=False)
    with pytest.raises(ProjectError, match="inapplicable"):
        apply_view(result, "Z")
    with pytest.raises(ProjectError, match="inapplicable"):
        project_view(result, loaded.views[2])          # vue sans condition
    undeclared = ViewSpec("U", [ViewCondition("SRS", "inconnu", "x")])
    with pytest.raises(ProjectError, match=tr("val.view_attribute", attribute="inconnu", type="REQI")):
        view_scope(result, undeclared)


def test_TU_REQTRACK_0650_a_cli(views_project, tmp_path, capsys):
    path = save_project(views_project, tmp_path / "vues.rqtk.yaml")
    assert cli.main(["analyse", str(path), "--no-cache", "--view", "SW", "--fail-on", "warning"]) == 0
    out = capsys.readouterr().out
    assert tr("cli.view_line", name="SW", conditions="SRS.impact ~ ^SW$") + " — Exigences logicielles" in out
    assert ["PTV>SRS", "vérifie", "2/2", "100.0", "%"] in [line.split() for line in out.splitlines()]
    # projet complet : exigences non couvertes signalées, seuil atteint
    assert cli.main(["analyse", str(path), "--no-cache", "--fail-on", "warning"]) == 1
    assert "Vue :" not in capsys.readouterr().out
    assert cli.main(["analyse", str(path), "--no-cache", "--view", "XX"]) != 0
    assert "« XX »" in capsys.readouterr().err
    html = tmp_path / "sw.html"
    assert cli.main(["report", str(path), "--preset", "synthese_couverture", "--view", "HW", "-o", str(html)]) == 0
    text = html.read_text(encoding="utf-8")
    assert f"<dt>{tr('report.header.view')}</dt><dd>HW</dd>" in text and "SDS → SRS" in text


def test_TU_REQTRACK_0650_a_report_spec(full, tmp_path):
    spec = ReportSpec.from_dict({"name": "v", "view": "SW", "sections": [
        {"kind": "elements", "documents": ["SRS"], "columns": ["id", "vstatus"]}]})
    assert spec.to_dict()["view"] == "SW"
    data = build_report(full, spec)
    assert data.header["view"] == "SW — Exigences logicielles"
    assert [row[0] for row in data.sections[0].tables[0].rows] == ["S_1_a", "S_3_a"]
    # sans vue : tout le projet, aucune ligne « Vue » dans l'en-tête
    spec.view = ""
    data = build_report(full, spec)
    assert "view" not in data.header and len(data.sections[0].tables[0].rows) == 5
    # rapport produit depuis une vue : celle de la spécification l'emporte, sinon la vue courante
    sw = project_view(full, SW)
    assert len(build_report(sw, spec).sections[0].tables[0].rows) == 2
    spec.view = "HW"
    assert [row[0] for row in build_report(sw, spec).sections[0].tables[0].rows] == ["S_2_a", "S_4_a"]
    spec.view = "XX"
    with pytest.raises(Exception, match="« XX »"):
        build_report(full, spec)


@pytest.mark.usefixtures("gui_required")
def test_TU_REQTRACK_0650_a_gui(make_app, views_project, tmp_path):
    path = save_project(views_project, tmp_path / "vues.rqtk.yaml")
    app = make_app(path)
    assert list(app.view_combo.cget("values")) == [tr("gui.view.all"), "SW", "HW"]
    assert app.set_view("SW") and app.result is None          # avant analyse : vue mémorisée
    app.on_result(analyse(app.project, use_cache=False))
    full = app.full_result
    assert app.result.view.name == "SW" and app.result.base is full
    assert app.summary_var.get().startswith(tr("gui.summary_view", name="SW") + "11 éléments")
    app.select_tab("dashboard")
    app.update()
    assert app.tab("dashboard").data.view == "SW"
    app.select_tab("coverage")
    app.update()
    assert app.tab("coverage").result is app.result
    # changer de vue rafraîchit les onglets sans relancer l'analyse
    app.view_var.set("HW")
    app.view_combo.event_generate("<<ComboboxSelected>>")
    app.update()
    assert app.full_result is full and app.result.view.name == "HW"
    assert app.status_var.get() == tr("gui.status.view", name="HW", elements=8)
    assert not app.set_view("XX") and app.dialogs.errors[-1].startswith(tr("view.unknown", name="XX", names="SW, HW")[:12])
    app.select_tab("dashboard")
    assert app.set_view("") and app.result is full and app.tab("dashboard").data.view == ""
    # éditeur de l'onglet Projet : nombre d'éléments du périmètre, ajout, contrôle, modification, suppression
    app.select_tab("project")
    app.update()
    tab = app.tab("project")
    assert [tab.views.tree.item(i, "values")[2] for i in tab.views.tree.get_children()] == ["11", "8"]
    dialog = tab.view_dialog(modal=False)
    for key, value in {"name": "SW", "document1": "SRS", "attribute1": "impact", "pattern1": "^SW$"}.items():
        dialog.set(key, value)
    assert not dialog.ok() and tr("val.view_dup", name="SW") in dialog.error_label.cget("text")
    dialog.set("name", "SW-T")
    dialog.set("pattern1", "(")
    assert not dialog.ok()
    dialog.set("pattern1", "^SW$")
    dialog.set("document2", "SRS")
    dialog.set("attribute2", "justification")
    dialog.set("pattern2", "^T$")
    assert dialog.ok()
    view = tab.add_view(tab.view_from_values(dialog.result))
    assert view.conditions[1].label() == "SRS.justification ~ ^T$" and app.modified
    assert list(app.view_combo.cget("values"))[-1] == "SW-T"
    assert app.set_view("SW-T") and [e.id for e in app.result.graph.elements("SRS")] == ["S_1_a"]
    edit = tab.view_dialog(view, modal=False)
    edit.set("pattern2", "^I$")
    assert edit.ok()
    tab.update_view("SW-T", tab.view_from_values(edit.result))
    assert [e.id for e in app.result.graph.elements("SRS")] == ["S_3_a"]   # vue active recalculée
    tab.remove_view("SW-T")
    assert app.view_name == "" and app.result is app.full_result
    assert list(app.view_combo.cget("values")) == [tr("gui.view.all"), "SW", "HW"]
    # un document renommé : les conditions des vues suivent
    tab.update_document("SRS", "SPEC")
    assert [c.document for v in app.project.views for c in v.conditions] == ["SPEC", "SPEC"]
    tab.update_document("SPEC", "SRS")
    # instantané du projet complet, comparaison limitée à la vue
    assert app.set_view("SW")
    snap = app.take_snapshot(tmp_path / "instantane.yaml")
    assert sum(len(ids) for ids in load_snapshot(snap)["elements"].values()) == 19
    srs = tmp_path / "proj" / "SRS.md"
    srs.write_text(srs.read_text(encoding="utf-8").replace("Logiciel un", "Logiciel 1").replace(
        "Matériel deux", "Matériel 2"), encoding="utf-8")
    app.on_result(analyse(app.project, use_cache=False))
    impact = app.tab("impact")
    app.compare_snapshot(snap)                         # onglet Impact affiché, comparaison lancée
    assert [v[0] for v in impact.diff_rows("modified")] == ["SRS:S_1_a"]
    app.set_view("")
    app.update()
    assert impact.compare(snap) and [v[0] for v in impact.diff_rows("modified")] == ["SRS:S_1_a", "SRS:S_4_a"]
    # vue enregistrée avec le projet
    app.set_view("HW")
    assert app.save_project() and [v.name for v in load_project(path).views] == ["SW", "HW"]
    # changement de conformité sous une vue : résultats complet et filtré mis à jour ensemble
    before = app.full_result
    app.update_conformity(dict(app.result.conformity), [])
    assert app.full_result is not before and app.result.base is app.full_result and app.result.view.name == "HW"
