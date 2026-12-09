"""TU_REQTRACK_0280_a, TU_REQTRACK_0290_a."""
import pytest

from reqtrack.core import impact

BU = "[R] B_1 : besoin\n[R] B_2 : autre\n"
SRS = "[R] S_1_a : s1\n[S] B_1\n[R] S_2_a : s2\n[S] B_1, B_2\n"
SDS = "[R] A_1_a : a1\n[S] S_1_a, S_2_a\n[R] A_2_a : a2\n[S] S_2_a\n"
PT = "[T] T_1_a : t\n[S] A_1_a\n"


def project(analysed, srs=SRS, sds=SDS):
    return analysed({"BU": ("REQ", BU), "SRS": ("REQ", srs), "SDS": ("REQ", sds), "PT": ("TEST", PT)},
                    links=[("SRS", "BU", "couvre"), ("SDS", "SRS", "couvre"), ("PT", "SDS", "vérifie")])


# --------------------------------------------------------------------------- TU_0280
def test_TU_REQTRACK_0280_a_downstream_upstream(analysed):
    r = project(analysed)
    root, flat = impact.downstream(r.graph, ("BU", "B_1"))
    assert [e.id for e in flat] == ["S_1_a", "S_2_a", "A_1_a", "A_2_a", "T_1_a"]   # sans doublon
    assert [c.element.id for c in root.children] == ["S_1_a", "S_2_a"]
    assert root.children[0].children[0].element.id == "A_1_a" and root.children[0].children[0].depth == 2
    _, flat1 = impact.downstream(r.graph, ("BU", "B_1"), max_depth=1)
    assert [e.id for e in flat1] == ["S_1_a", "S_2_a"]
    up_root, up_flat = impact.upstream(r.graph, ("PT", "T_1_a"))
    assert [e.id for e in up_flat] == ["A_1_a", "S_1_a", "S_2_a", "B_1", "B_2"]
    assert up_root.children[0].kind == "vérifie"
    with pytest.raises(KeyError):
        impact.downstream(r.graph, ("BU", "absent"))


# --------------------------------------------------------------------------- TU_0290
def test_TU_REQTRACK_0290_a_snapshot_round_trip(analysed, tmp_path):
    r = project(analysed)
    path = impact.save_snapshot(r, tmp_path / "snap.yaml")
    snap = impact.load_snapshot(path)
    assert snap["schema_version"] == 1 and snap["project"]["name"] == "Mini"
    assert snap["elements"]["SRS"]["S_2_a"]["references"] == ["B_1", "B_2"]
    assert impact.diff_snapshot(r, snap).empty


def test_TU_REQTRACK_0290_a_diff(analysed):
    before = impact.make_snapshot(project(analysed))
    srs = "[R] S_1_a : s1 modifiée\n[S] B_1\n[R] S_3_a : nouvelle\n[S] B_2\n"
    after = project(analysed, srs=srs)
    d = impact.diff_snapshot(after, before)
    assert d.added == [("SRS", "S_3_a")]
    assert d.removed == [("SRS", "S_2_a")]
    assert d.modified == [(("SRS", "S_1_a"), ["title", "text_hash"])]   # le titre fait partie du texte
    # aval de S_1_a (A_1_a, T_1_a) et éléments référençant S_2_a supprimée (A_1_a, A_2_a)
    assert set(d.impacted) == {("SDS", "A_1_a"), ("PT", "T_1_a"), ("SDS", "A_2_a")}


def test_TU_REQTRACK_0290_a_whitespace_only_not_modified(analysed):
    before = impact.make_snapshot(project(analysed))
    sds = "[R] A_1_a : a1\n\n\n[S] S_1_a,   S_2_a\n[R] A_2_a : a2\n[S] S_2_a\n"
    assert impact.diff_snapshot(project(analysed, sds=sds), before).empty


def test_TU_REQTRACK_0290_a_revision_change_is_a_modification(analysed):
    before = impact.make_snapshot(project(analysed))
    srs = SRS.replace("S_1_a : s1", "S_1_b : s1")                   # indice a → b, même base
    after = project(analysed, srs=srs)
    d = impact.diff_snapshot(after, before)
    assert d.added == [] and d.removed == []
    assert d.modified == [(("SRS", "S_1_b"), ["revision", "text_hash"])]
    assert set(d.impacted) == {("SDS", "A_1_a"), ("PT", "T_1_a")}     # aval par la référence obsolète
    # deux nouvelles révisions pour une seule ancienne : la première est rapprochée, l'autre est ajoutée
    srs2 = SRS.replace("S_1_a : s1", "S_1_b : s1") + "[R] S_1_c : autre révision\n[S] B_1\n"
    d2 = impact.diff_snapshot(project(analysed, srs=srs2), before)
    assert [k for k, _ in d2.modified] == [("SRS", "S_1_b")] and d2.added == [("SRS", "S_1_c")]
