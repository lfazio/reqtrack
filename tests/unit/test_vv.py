"""TU_REQTRACK_0260_a, TU_REQTRACK_0270_a."""
import pytest

from reqtrack.core.vv import VStatus, Verdict, aggregate, parse_date

SRS = """
[R] S_1_a : vérifiée
[R] S_2_a : échec
[R] S_3_a : non exécutée
[R] S_4_a : non testée
[R] S_5_a : non applicable
[R] S_6_a : couverte par conception en échec
"""
SDS = """
[R] D_1_a : conception
[S] S_6_a
"""
PT = """
[T] T_1_a : a
[S] S_1_a
[T] T_2_a : b
[S] S_2_a, S_1_a
[T] T_3_a : c
[S] S_3_a
[T] T_5_a : d
[S] S_5_a
[T] T_6_a : e
[S] D_1_a
[T] T_7_a : sans résultat
[S] S_1_a
"""
RT1 = """
[X] T_1_a : OK
[Date] 2026-01-01
[X] T_2_a : ok
[Date] 2026-01-01
[X] T_3_a : NE
[X] T_5_a : NA
[X] T_6_a : KO
[Date] 2026-01-01
"""
RT2 = """
[X] T_2_a : KO
[Date] 2026-02-01
[X] T_6_a : OK
[Date] 2025-12-01
[X] T_7_a : bizarre
"""


def run(analysed, propagate=True, rt2=RT2):
    docs = {"SRS": ("REQ", SRS), "SDS": ("REQ", SDS), "PT": ("TEST", PT), "RT1": ("RES", RT1)}
    links = [("SDS", "SRS", "couvre"), ("PT", "SRS", "vérifie"), ("PT", "SDS", "vérifie"),
             ("RT1", "PT", "résultat")]
    if rt2 is not None:
        docs["RT2"] = ("RES", rt2)
        links.append(("RT2", "PT", "résultat"))
    return analysed(docs, links=links, settings={"propagate_status": propagate})


# --------------------------------------------------------------------------- TU_0260
def test_TU_REQTRACK_0260_a_verdict_mapping_and_selection(analysed):
    r = run(analysed)
    rv = {k[1] + "@" + k[0]: v for k, v in r.vv.result_verdict.items()}
    assert rv["T_2_a@RT1"] == Verdict.PASSED                 # insensible à la casse
    assert rv["T_7_a@RT2"] == Verdict.NOT_RUN                # valeur non reconnue
    ts = {k[1]: v for k, v in r.vv.test_status.items()}
    assert ts["T_2_a"] == Verdict.FAILED                     # résultat le plus récent (RT2)
    assert ts["T_6_a"] == Verdict.FAILED                     # RT1 (2026-01-01) plus récent que RT2
    assert ts["T_1_a"] == Verdict.PASSED and ts["T_5_a"] == Verdict.NOT_APPLICABLE
    assert r.vv.selected_result[("PT", "T_2_a")].doc == "RT2"


def test_TU_REQTRACK_0260_a_last_result_without_dates_and_missing_results(analysed):
    r = run(analysed, rt2="[X] T_3_a : OK\n")
    assert r.vv.test_status[("PT", "T_3_a")] == Verdict.PASSED   # sans date : dernier dans l'ordre
    assert [t.id for t in r.vv.tests_without_result] == ["T_7_a"]
    assert r.vv.test_status[("PT", "T_7_a")] == Verdict.NOT_RUN


def test_TU_REQTRACK_0260_a_parse_date():
    assert parse_date("2026-03-04").day == 4
    assert parse_date("2026-03-04T10:20:00Z").hour == 10
    assert parse_date("2026-03-04 commentaire") is not None
    assert parse_date("hier") is None and parse_date("") is None


# --------------------------------------------------------------------------- TU_0270
def test_TU_REQTRACK_0270_a_status_without_propagation(analysed):
    st = {k[1]: v for k, v in run(analysed, propagate=False).vv.req_status.items()}
    assert st["S_1_a"] == VStatus.FAILED            # T_2_a échoue (et T_7_a non exécuté)
    assert st["S_2_a"] == VStatus.FAILED
    assert st["S_3_a"] == VStatus.NOT_RUN
    assert st["S_4_a"] == VStatus.NOT_TESTED
    assert st["S_5_a"] == VStatus.NOT_APPLICABLE
    assert st["S_6_a"] == VStatus.NOT_TESTED        # pas de test direct
    assert st["D_1_a"] == VStatus.FAILED


def test_TU_REQTRACK_0270_a_status_with_propagation(analysed):
    st = {k[1]: v for k, v in run(analysed, propagate=True).vv.req_status.items()}
    assert st["S_6_a"] == VStatus.FAILED            # échec de la conception remonté


@pytest.mark.parametrize("statuses, expected", [
    ([], VStatus.NOT_TESTED),
    ([VStatus.VERIFIED, VStatus.NOT_APPLICABLE], VStatus.VERIFIED),
    ([VStatus.NOT_APPLICABLE], VStatus.NOT_APPLICABLE),
    ([VStatus.VERIFIED, VStatus.NOT_RUN], VStatus.NOT_RUN),
    ([VStatus.NOT_RUN, VStatus.FAILED, VStatus.VERIFIED], VStatus.FAILED),
    ([VStatus.NOT_TESTED, VStatus.VERIFIED], VStatus.VERIFIED),
])
def test_TU_REQTRACK_0270_a_aggregate_priority(statuses, expected):
    assert aggregate(statuses) == expected


def test_TU_REQTRACK_0270_a_cycle_terminates(analysed):
    r = analysed({"A": ("REQ", "[R] A_1_a : a\n[S] B_1_a\n"), "B": ("REQ", "[R] B_1_a : b\n[S] A_1_a\n")},
                 links=[("A", "B", "couvre"), ("B", "A", "couvre")], settings={"propagate_status": True})
    assert set(r.vv.req_status.values()) == {VStatus.NOT_TESTED}
