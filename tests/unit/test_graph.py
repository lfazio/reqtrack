"""TU_REQTRACK_0210_a, 0220_a, 0230_a, 0390_a."""
from reqtrack.core.graph import TraceGraph
from reqtrack.core.model import Derivation, DocumentRef, Link, Project

UP = """
[R] A_1_a : Un
[R] A_2_b : Deux
[R] A_3_a : Trois
[R] A_1_a : Doublon
"""
DOWN = """
[R] B_1_a : ok
[S] A_1_a, A_9_a
[R] B_2_a : obsolète
[S] A_2_a
[R] B_3_a : rien
"""


# --------------------------------------------------------------------------- TU_0210
def test_TU_REQTRACK_0210_a_index_duplicates(analysed):
    g = analysed({"UP": ("REQ", UP)}).graph
    assert list(g.index["UP"]) == ["A_1_a", "A_2_b", "A_3_a"]
    assert g.index["UP"]["A_1_a"].title == "Un"           # premier rencontré
    assert g.duplicates == {"UP": ["A_1_a"]}


def test_TU_REQTRACK_0210_a_cycles():
    p = Project(documents=[DocumentRef(a, f"{a}.md", "T") for a in "ABCD"],
                links=[Link("A", "B"), Link("B", "C"), Link("C", "A"), Link("D", "A")])
    g = TraceGraph(p, {a: [] for a in "ABCD"})
    assert len(g.cycles) == 1
    assert set(g.cycles[0]) == {"A", "B", "C"} and g.cycles[0][0] == g.cycles[0][-1]
    assert TraceGraph(Project(links=[Link("A", "B"), Link("B", "C")]), {}).cycles == []


# --------------------------------------------------------------------------- TU_0220
def test_TU_REQTRACK_0220_a_resolution_statuses(analysed):
    r = analysed({"UP": ("REQ", UP), "DOWN": ("REQ", DOWN), "T": ("TEST", "[T] T_1_a : t\n[S] A_3_a\n")},
                 links=[("DOWN", "UP", "couvre")])
    b1 = r.graph.index["DOWN"]["B_1_a"]
    assert [(x.target, x.status, x.resolved_doc) for x in b1.references] == [
        ("A_1_a", "resolved", "UP"), ("A_9_a", "unknown", None)]
    b2 = r.graph.index["DOWN"]["B_2_a"].references[0]
    assert (b2.status, b2.current) == ("obsolete", "A_2_b")
    assert [e.up.id for e in r.graph.up_edges[("DOWN", "B_2_a")]] == ["A_2_b"]
    # pas de lien de nature « vérifie » depuis T : référence non résolue, aucune arête
    assert r.graph.index["T"]["T_1_a"].references[0].status == "unlinked"
    assert not r.graph.down_edges.get(("UP", "A_3_a"))


def test_TU_REQTRACK_0220_a_kind_filter_and_no_revision(analysed, std_types):
    del std_types["REQ"]["revision"]
    r = analysed({"UP": ("REQ", UP), "DOWN": ("REQ", DOWN), "T": ("TEST", "[T] T_1_a : t\n[S] A_1_a\n")},
                 links=[("DOWN", "UP", "couvre"), ("T", "DOWN", "vérifie")], types=std_types)
    assert r.graph.index["DOWN"]["B_2_a"].references[0].status == "unknown"
    # la référence de T vers A_1_a est cherchée dans DOWN (seul amont « vérifie ») : inconnue
    assert r.graph.index["T"]["T_1_a"].references[0].status == "unknown"


# --------------------------------------------------------------------------- TU_0230
def test_TU_REQTRACK_0230_a_coverage_and_derived(analysed):
    r = analysed({"UP": ("REQ", UP), "DOWN": ("REQ", DOWN), "EMPTY": ("REQ", "rien\n")},
                 links=[("DOWN", "UP", "couvre"), ("DOWN", "EMPTY", "couvre")])
    cov = r.coverage["DOWN>UP"]
    assert (cov.total, cov.covered, [e.id for e in cov.uncovered]) == (3, 2, ["A_3_a"])
    assert round(cov.ratio, 3) == 0.667 and cov.percent == 66.7
    empty = r.coverage["DOWN>EMPTY"]
    assert (empty.total, empty.ratio) == (0, 1.0)
    assert [e.id for e in r.graph.derived("DOWN")] == ["B_3_a"]
    assert r.graph.derived("UP") == []
    doc_cov = r.graph.doc_coverage("UP")
    assert (doc_cov.total, doc_cov.covered) == (3, 2)
    assert r.graph.doc_coverage("DOWN") is None


# --------------------------------------------------------------------------- TU_0390
DERIV = """
[R] C_1_a : tracé
[S] A_1_a
[R] C_2_a : obsolète seul
[S] A_2_a
[R] C_3_a : inconnue seule
[S] A_9_a
[R] C_4_a : justifiée
[S] Dérivée
[D] Besoin de diagnostic.
[R] C_5_a : vide
[S] Dérivée
[D]
[R] C_6_a : absente
[S] Dérivée
[R] C_7_a : non déclarée
[R] C_8_a : incohérente
[S] A_1_a
[S] Dérivée
"""


def test_TU_REQTRACK_0390_a_classification(analysed):
    r = analysed({"UP": ("REQ", UP), "C": ("REQ", DERIV)}, links=[("C", "UP", "couvre")])
    D = Derivation
    got = {e.id: e.derivation for e in r.graph.elements("C")}
    assert got == {"C_1_a": D.TRACED, "C_2_a": D.TRACED, "C_3_a": D.DERIVED_UNDECLARED,
                   "C_4_a": D.DERIVED_JUSTIFIED, "C_5_a": D.DERIVED_UNJUSTIFIED,
                   "C_6_a": D.DERIVED_UNJUSTIFIED, "C_7_a": D.DERIVED_UNDECLARED,
                   "C_8_a": D.INCONSISTENT}
    assert all(e.derivation is None for e in r.graph.elements("UP"))   # document sans amont
    assert r.graph.derivation_counts["C"] == {D.TRACED: 2, D.DERIVED_UNDECLARED: 2,
                                              D.DERIVED_JUSTIFIED: 1, D.DERIVED_UNJUSTIFIED: 2,
                                              D.INCONSISTENT: 1}
    assert "UP" not in r.graph.derivation_counts


def test_TU_REQTRACK_0390_a_without_derived_option(analysed, std_types):
    del std_types["REQ"]["derived"]
    r = analysed({"UP": ("REQ", UP), "C": ("REQ", DERIV)}, links=[("C", "UP", "couvre")], types=std_types)
    got = {e.id: e.derivation for e in r.graph.elements("C")}
    assert got["C_4_a"] == Derivation.DERIVED_UNDECLARED and got["C_8_a"] == Derivation.TRACED
