"""TU_REQTRACK_0420_a — documents modificateurs : un rapport de test complète les cas de son plan.

Graphe (application des blocs, dernier bloc l'emporte, indice obsolète, identifiant inconnu,
surcouche réinitialisée), vérifications et V&V sur les blocs, validation du projet, aller-retour YAML.
"""
import pytest

from reqtrack.core.graph import OBSOLETE, RESOLVED, UNKNOWN, TraceGraph
from reqtrack.core.model import DocumentRef, Element
from reqtrack.core.project_io import load_project, save_project, validate_project
from reqtrack.core.vv import Verdict, VStatus

UP = """
[R] B_1_a : Besoin un
[R] B_2_a : Besoin deux
[R] B_3_a : Besoin trois
"""
PLAN = """
[T] T_1_a : Cas un
[S] B_1_a
[M] T
[T] T_2_a : Cas deux
[S] B_2_a
[M] T
[T] T_3_b : Cas trois, indice b
[S] B_3_a
[M] T
"""
# Rapport en mode modificateur : chaque bloc ne porte que le résultat ; sa référence « cas »
# (du type RES, prévu pour le mode lien) est ignorée, le rattachement se fait par l'identifiant.
RT1 = """
[X] T_1_a : OK
[Date] 2026-01-01
[X] T_2_a : OK
[Date] 2026-01-01
[X] T_3_a : KO
[Date] 2026-01-01
[X] T_9_a : OK
"""
RT2 = """
[X] T_2_a : KO
[Date] 2026-02-01
[M] A
"""


@pytest.fixture
def project(make_project, std_types):
    """Fabrique du mini-projet ; le type résultat capture aussi la méthode, pour masquer celle du plan."""
    std_types["RES"]["attributes"].append({"name": "methode", "pattern": r"^\[M\]\s*(?P<value>.+?)\s*$"})

    def _make(rt2=RT2, links_extra=(), checks=()):
        docs = {"UP": ("REQ", UP), "TST": ("TEST", PLAN), "RT1": ("RES", RT1, "TST")}
        if rt2 is not None:
            docs["RT2"] = ("RES", rt2, "TST")
        return make_project(docs, links=[("TST", "UP", "vérifie"), *links_extra], checks=checks, types=std_types)
    return _make


def run(analysed_project):
    from reqtrack.core.analysis import analyse
    return analyse(analysed_project, use_cache=False)


def test_TU_REQTRACK_0420_a_blocks_complete_the_plan(project):
    r = run(project())
    g = r.graph
    # les blocs ne sont pas des éléments du graphe
    assert g.is_modifier("RT1") and not g.is_modifier("TST")
    assert g.modifier_targets == {"RT1": "TST", "RT2": "TST"}
    assert g.elements("RT1") == [] and [e.id for e in g.document_elements("RT1")] == ["T_1_a", "T_2_a", "T_3_a", "T_9_a"]
    assert g.document_elements("TST") == g.elements("TST")
    assert [e.doc for e in g.modifier_elements()] == ["RT1"] * 4 + ["RT2"]
    assert all(e.doc != "RT1" for e in g.elements())
    assert not g.up_edges.get(("RT1", "T_1_a")) and not [i for i in r.issues if i.code == "unknown_reference"]
    # statuts de rattachement
    assert g.modification_status == {
        ("RT1", "T_1_a"): (RESOLVED, "T_1_a"), ("RT1", "T_2_a"): (RESOLVED, "T_2_a"),
        ("RT1", "T_3_a"): (OBSOLETE, "T_3_b"), ("RT1", "T_9_a"): (UNKNOWN, None),
        ("RT2", "T_2_a"): (RESOLVED, "T_2_a")}
    assert {(i.code, i.element, i.severity) for i in r.issues if i.code.startswith("modifier_")} == {
        ("modifier_obsolete", "T_3_a", "warning"), ("modifier_unknown", "T_9_a", "warning")}
    # surcouche : attributs du dernier bloc, masquant ceux du plan ; le texte propre du cas est conservé
    t1, t2, t3 = (g.element(("TST", i)) for i in ("T_1_a", "T_2_a", "T_3_b"))
    assert t1.attr("verdict") == "OK" and t1.values("methode") == ["T"]
    assert t2.attr("verdict") == "KO" and t2.attr("date") == "2026-02-01"
    assert t2.values("methode") == ["A"] and t2.attributes["methode"] == ["T"]     # masqué, pas modifié
    assert t2.all_attributes()["methode"] == ["A"] and t2.all_attributes()["verdict"] == ["KO"]
    assert t3.attr("verdict") == "KO" and t3.title == "Cas trois, indice b"
    assert [m.doc for m in g.modifications[t2.key]] == ["RT1", "RT2"]
    assert g.results(t2.key) == g.modifications[t2.key] and g.has_result_source("TST")
    assert t2.attr("absent", "défaut") == "défaut" and t2.values("absent") == []


def test_TU_REQTRACK_0420_a_overlay_reset_and_not_persisted(project):
    p = project()
    r = run(p)
    g = r.graph
    t2 = g.element(("TST", "T_2_a"))
    snapshot = dict(t2.overlay)
    g.apply_modifiers()                                     # réapplication : même résultat, pas de doublon
    assert t2.overlay == snapshot and len(g.modifications[t2.key]) == 2
    # un nouveau graphe sans RT2 repart des éléments capturés : la surcouche est recalculée
    p.documents = [d for d in p.documents if d.alias != "RT2"]
    g2 = TraceGraph(p, {a: els for a, els in r.elements_by_doc.items() if a != "RT2"})
    assert g2.element(("TST", "T_2_a")).attr("verdict") == "OK"
    # la surcouche n'entre ni dans l'égalité, ni dans la sérialisation (cache, instantanés)
    bare = Element(**{**t2.__dict__, "overlay": {}})
    assert bare == t2 and "overlay" not in t2.to_dict() and "verdict" not in str(t2.to_dict())


def test_TU_REQTRACK_0420_a_vv_through_modifiers(project):
    r = run(project())
    g, vv = r.graph, r.vv
    key = lambda i: ("TST", i)
    # T_2_a : deux blocs, le plus récent (RT2, KO) est retenu
    assert vv.selected_result[key("T_2_a")].doc == "RT2"
    assert vv.test_status == {key("T_1_a"): Verdict.PASSED, key("T_2_a"): Verdict.FAILED,
                              key("T_3_b"): Verdict.FAILED}
    assert vv.result_verdict[("RT1", "T_9_a")] == Verdict.PASSED        # bloc évalué même non rattaché
    assert {e.id: vv.req_status[e.key] for e in g.elements("UP")} == {
        "B_1_a": VStatus.VERIFIED, "B_2_a": VStatus.FAILED, "B_3_a": VStatus.FAILED}
    assert not vv.tests_without_result


def test_TU_REQTRACK_0420_a_case_without_block(make_project):
    plan = PLAN + "[T] T_4_a : Cas sans résultat\n[S] B_1_a\n"
    r = run(make_project({"UP": ("REQ", UP), "TST": ("TEST", plan), "RT1": ("RES", RT1, "TST")},
                         links=[("TST", "UP", "vérifie")]))
    assert [e.id for e in r.vv.tests_without_result] == ["T_4_a"]
    assert [(i.code, i.element) for i in r.issues if i.code == "test_without_result"] == [("test_without_result", "T_4_a")]
    assert r.vv.req_status[("UP", "B_1_a")] == VStatus.NOT_RUN
    # sans source de résultat (ni lien, ni modificateur), aucun avertissement « sans résultat »
    r = run(make_project({"UP": ("REQ", UP), "TST": ("TEST", PLAN)}, links=[("TST", "UP", "vérifie")], subdir="p2"))
    assert not r.graph.has_result_source("TST") and not [i for i in r.issues if i.code == "test_without_result"]


def test_TU_REQTRACK_0420_a_checks_apply_to_blocks(project):
    checks = [{"name": "verdicts", "kind": "attribute_values", "severity": "error", "documents": ["RT1", "RT2"],
               "params": {"attribute": "verdict", "values": ["OK", "KO"]}},
              {"name": "date", "kind": "attribute_required", "severity": "warning", "documents": ["RT1"],
               "params": {"attribute": "date"}}]
    rt2 = RT2.replace(": KO", ": bizarre")
    r = run(project(rt2=rt2, checks=checks))
    found = {(i.code, i.doc, i.element, i.severity) for i in r.issues if i.code in ("attribute_values", "attribute_required")}
    assert found == {("attribute_values", "RT2", "T_2_a", "error"), ("attribute_required", "RT1", "T_9_a", "warning")}
    assert r.vv.test_status[("TST", "T_2_a")] == Verdict.NOT_RUN       # verdict non reconnu


@pytest.mark.parametrize("change, key_path, word", [
    (lambda p: setattr(p.document("RT1"), "modifies", "RT1"), "documents[2].modifies", "lui-même"),
    (lambda p: setattr(p.document("RT1"), "modifies", "XX"), "documents[2].modifies", "inconnu"),
    (lambda p: setattr(p.document("RT2"), "modifies", "RT1"), "documents[3].modifies", "chaîne"),
    (None, "links[1].downstream", "relié"),
])
def test_TU_REQTRACK_0420_a_project_validation(project, change, key_path, word):
    extra = [("RT1", "TST", "résultat")] if change is None else []
    p = project(links_extra=extra)
    if change:
        change(p)
    issues = [i for i in validate_project(p) if "modif" in i.message or "relié" in i.message]
    assert [i.key_path for i in issues] == [key_path] and word in issues[0].message


def test_TU_REQTRACK_0420_a_yaml_round_trip(project, tmp_path):
    p = project()
    assert not validate_project(p)
    path = save_project(p, tmp_path / "proj" / "m.rqtk.yaml")
    text = path.read_text(encoding="utf-8")
    assert text.count("modifies: TST") == 2
    again = load_project(path)
    assert [(d.alias, d.modifies) for d in again.documents] == [("UP", ""), ("TST", ""), ("RT1", "TST"), ("RT2", "TST")]
    assert DocumentRef.from_dict(DocumentRef("A", "a.md", "T").to_dict(), "d") == DocumentRef("A", "a.md", "T")
    assert "modifies" not in DocumentRef("A", "a.md", "T").to_dict()


def test_TU_REQTRACK_0420_a_snapshot_records_blocks(project, tmp_path):
    from reqtrack.core import impact
    r = run(project())
    snap = impact.make_snapshot(r)
    assert set(snap["elements"]["RT1"]) == {"T_1_a", "T_2_a", "T_3_a", "T_9_a"}
    assert snap["elements"]["TST"]["T_2_a"]["attributes"] == {"methode": ["T"]}      # sans surcouche
    # un verdict modifié dans un rapport apparaît comme bloc modifié, sans impact aval
    changed = run(project(rt2=RT2.replace(": KO", ": OK")))
    d = impact.diff_snapshot(changed, snap)
    assert d.modified == [(("RT2", "T_2_a"), ["title", "text_hash", "attributes"])]   # titre = verdict ici
    assert d.impacted == [] and not d.added and not d.removed
