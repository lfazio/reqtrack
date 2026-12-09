"""TU_REQTRACK_0240_a, TU_REQTRACK_0250_a."""
from collections import Counter

from reqtrack.core import checks
from reqtrack.core.checks import CHECKS, CheckContext, Issue, register_check, run_checks

UP = """
[R] A_1_a : Un
[J] T, D
[R] A_2_b : Deux
[J] I
[R] A_3_a : Trois
[R] A_1_a : Doublon
"""
DOWN = """
[R] B_1_a : ok
[S] A_1_a, A_9_a
[R] B_2_a : obsolète
[S] A_2_a
[R] B_3_a : non déclarée
"""
TESTS = """
[T] T_1_a : sans résultat
[S] A_1_a
[M] T
[T] T_2_a : avec résultat
[S] A_2_b
[M] T
"""
RESULTS = "[X] T_2_a : OK\n"


def codes(result, severity=None):
    return Counter(i.code for i in result.issues if severity is None or i.severity == severity)


# --------------------------------------------------------------------------- TU_0240
def test_TU_REQTRACK_0240_a_builtin_issues(analysed):
    r = analysed({"UP": ("REQ", UP), "DOWN": ("REQ", DOWN), "T": ("TEST", TESTS), "X": ("RES", RESULTS),
                  "CY1": ("REQ", ""), "CY2": ("REQ", "")},
                 links=[("DOWN", "UP", "couvre"), ("T", "UP", "vérifie"), ("X", "T", "résultat"),
                        ("CY1", "CY2", "couvre"), ("CY2", "CY1", "couvre")])
    c = codes(r)
    assert c["duplicate_id"] == 2                       # les deux occurrences sont signalées
    assert c["unknown_reference"] == 1 and c["obsolete_reference"] == 1
    assert c["uncovered"] == 1 + 1                      # A_3_a par DOWN, A_3_a par T
    assert c["document_cycle"] == 1
    assert c["test_without_result"] == 1
    assert c["derived"] == 1                            # B_3_a : non déclarée, aucune vérification déclarée
    sev = {i.code: i.severity for i in r.issues}
    assert sev == {**sev, "duplicate_id": "error", "unknown_reference": "error",
                   "obsolete_reference": "warning", "uncovered": "warning", "document_cycle": "error",
                   "test_without_result": "warning", "derived": "info"}
    order = [checks.SEVERITY_ORDER[i.severity] for i in r.issues]
    assert order == sorted(order)
    unknown = next(i for i in r.issues if i.code == "unknown_reference")
    assert (unknown.doc, unknown.element, unknown.location.line) == ("DOWN", "B_1_a", 1)
    assert "A_9_a" in unknown.message


def test_TU_REQTRACK_0240_a_registered_check_runs(analysed):
    def fake(ctx, spec):
        yield Issue(spec.severity, "fake", "UP", "A_1_a", f"param={spec.params['p']}")
    register_check("fake_check", fake, [checks.ParamSpec("p")])
    try:
        r = analysed({"UP": ("REQ", UP)}, checks=[{"kind": "fake_check", "severity": "info", "params": {"p": 3}}])
        assert any(i.code == "fake" and i.message == "param=3" for i in r.issues)
    finally:
        del CHECKS["fake_check"]


# --------------------------------------------------------------------------- TU_0250
DECL = """
[R] B_1_a : conforme
[S] A_1_a
[J] T
[R] B_2_a : justification invalide
[S] A_2_b
[J] T, X
[R] B_3_a : dérivée justifiée
[S] Dérivée
[D] raison
[R] b_4 : identifiant invalide
[S] Dérivée
[R] B_5_a : incohérente
[S] A_1_a
[S] Dérivée
[J] D
"""


def check(kind, severity="error", documents=("B",), **params):
    return {"kind": kind, "severity": severity, "documents": list(documents), "params": params, "name": kind}


def test_TU_REQTRACK_0250_a_declarative_checks(analysed):
    r = analysed({"UP": ("REQ", UP), "B": ("REQ", DECL)}, links=[("B", "UP", "couvre")], checks=[
        check("id_pattern", pattern=r"B_\d+_[a-z]"),
        check("attribute_required", "warning", attribute="justification"),
        check("attribute_pattern", attribute="justification", pattern=r"[IADT](?:\s*,\s*[IADT])*"),
        check("attribute_values", "info", attribute="justification", values=["I", "A", "D", "T"], split=r"[,\s]+"),
        check("reference_required", allow_derived=True),
        check("derived_justified", "warning"),
        check("derived_consistency", "warning"),
        check("attribute_consistency", attribute="justification", upstream_attribute="justification",
              mode="subset"),
    ])
    found = {(i.code, i.element, i.severity) for i in r.issues if i.check}
    assert found == {
        ("id_pattern", "b_4", "error"),
        ("attribute_required", "B_3_a", "warning"), ("attribute_required", "b_4", "warning"),
        ("attribute_pattern", "B_2_a", "error"),
        ("attribute_values", "B_2_a", "info"),
        ("reference_required", "b_4", "error"),             # dérivée non justifiée : pas d'exemption
        ("derived_unjustified", "b_4", "warning"),
        ("derived_inconsistent", "B_5_a", "warning"),
        ("attribute_consistency", "B_2_a", "error"),        # T, X ⊄ I
    }


def test_TU_REQTRACK_0250_a_modes_and_failures(analysed):
    r = analysed({"UP": ("REQ", UP), "B": ("REQ", DECL)}, links=[("B", "UP", "couvre")], checks=[
        check("attribute_consistency", attribute="justification", upstream_attribute="justification",
              mode="intersect"),
        check("reference_required", allow_derived=False),
        check("attribute_pattern", attribute="justification", pattern="("),
    ])
    found = Counter((i.code, i.element) for i in r.issues if i.check)
    assert found[("attribute_consistency", "B_2_a")] == 1      # {T, X} ∩ {I} = ∅
    assert found[("attribute_consistency", "B_5_a")] == 0      # {D} ∩ {T, D} ≠ ∅
    assert found[("reference_required", "B_3_a")] == 1        # pas d'exemption
    failure = [i for i in r.issues if i.code == "check_failure"]
    assert len(failure) == 1 and "attribute_pattern" in failure[0].message


def test_TU_REQTRACK_0250_a_derived_check_scope_silences_builtin(analysed):
    r = analysed({"UP": ("REQ", UP), "B": ("REQ", "[R] B_9_a : seule\n")}, links=[("B", "UP", "couvre")],
                 checks=[check("derived_justified", "error")])
    assert [(i.code, i.severity) for i in r.issues if i.element == "B_9_a"] == [("derived_undeclared", "error")]


def test_TU_REQTRACK_0250_a_conditional_attribute_required(analysed):
    r = analysed({"UP": ("REQ", UP), "B": ("REQ", DECL)}, links=[("B", "UP", "couvre")], checks=[
        dict(check("attribute_required", attribute="derivee", when_attribute="justification", when_pattern="T.*"),
             name="si T"),
        dict(check("attribute_required", attribute="derivee", when_attribute="justification"), name="si présent"),
        dict(check("attribute_required", attribute="derivee", when_attribute="justification", when_pattern="("),
             name="invalide"),
    ])
    by_check = {}
    for i in r.issues:
        if i.check:
            by_check.setdefault(i.check, []).append(i)
    # B_3_a et b_4 n'ont pas de justification : non contrôlés ; B_5_a (D) ne correspond pas à T.*
    assert [i.element for i in by_check["si T"]] == ["B_1_a", "B_2_a"]
    assert [i.element for i in by_check["si présent"]] == ["B_1_a", "B_2_a", "B_5_a"]
    assert "« justification » correspond à « T.* »" in by_check["si T"][0].message
    assert [i.code for i in by_check["invalide"]] == ["check_failure"]
