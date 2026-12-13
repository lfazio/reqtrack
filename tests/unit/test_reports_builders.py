"""TU_REQTRACK_0310_a — constructeurs de section, filtres, tris et rapports types."""
import copy
import textwrap
from datetime import datetime

import pytest

from reqtrack.compat import read_text, yaml_dump, yaml_load
from reqtrack.core.impact import save_snapshot
from reqtrack.errors import ReportError
from reqtrack.reports import PRESETS, find_spec, preset, preset_names
from reqtrack.reports.builders import (SECTION_BUILDERS, build_report, natural_key, sort_records,
                                       spec_errors)
from reqtrack.reports.model import ReportSpec

DOCS = {
    "UP": ("REQ", """
        [R] A_1_a : Alpha
        Le système doit faire alpha.
        [J] T
        [R] A_2_a : Beta
        [J] I
        [R] A_3_a : Gamma
        [J] T
        """),
    "DOWN": ("REQ", """
        [R] B_1_a : Un
        [S] A_1_a
        [R] B_2_a : Deux
        [S] A_2_a, A_1_a
        [R] B_3_a : Trois
        [S] Dérivée
        [D] Raison de la dérivation
        """),
    "TST": ("TEST", """
        [T] T_1_a : Test un
        [S] B_1_a
        [M] T
        [T] T_2_a : Test deux
        [S] B_2_a
        [M] I
        """),
    "RES": ("RES", """
        [X] T_1_a : OK
        [Date] 2026-01-01
        [X] T_2_a : KO
        """),
}
LINKS = [("DOWN", "UP", "couvre"), ("TST", "DOWN", "vérifie"), ("RES", "TST", "résultat")]
NOW = datetime(2026, 12, 8, 10, 30)


@pytest.fixture
def result(analysed):
    return analysed(DOCS, LINKS)


def section(result, sec: dict, context=None):
    data = build_report(result, ReportSpec.from_dict({"name": "t", "sections": [sec]}), context, now=NOW)
    return data.sections[0]


def rows(table):
    return [list(r) for r in table.rows]


def test_TU_REQTRACK_0310_a_registry_and_header(result):
    assert set(SECTION_BUILDERS) == {"summary", "coverage", "matrix", "uncovered", "elements", "issues",
                                     "verification_matrix", "vv_summary", "failed_tests", "impact", "diff", "documents_graph", "derived",
                                     "document", "conformity"}
    assert SECTION_BUILDERS["elements"].accepts("attr:justification")
    assert not SECTION_BUILDERS["elements"].accepts("attr:") and not SECTION_BUILDERS["coverage"].accepts("id")
    data = build_report(result, preset("anomalies"), now=NOW)
    assert data.header == {"title": "Anomalies", "author": "", "date": "2026-12-08 10:30", "project": "Mini",
                           "version": "1", "logo": ""}
    spec = ReportSpec("x", title="Titre", author="Moi", sections=[])
    assert build_report(result, spec).header["title"] == "Titre"
    assert build_report(result, ReportSpec("inconnu")).header["title"] == "inconnu"


def test_TU_REQTRACK_0310_a_summary_coverage(result):
    s = section(result, {"kind": "summary"})
    assert s.paragraphs[0].startswith("Analyse du") and "10 éléments dans 4 documents, 3 liens" in s.paragraphs[0]
    assert [r[0] for r in rows(s.tables[0])] == ["UP", "DOWN", "TST", "RES"]
    assert s.tables[0].headers[:3] == ["Document", "Fichier", "Type"]
    c = section(result, {"kind": "coverage"})
    assert rows(c.tables[0]) == [["DOWN → UP", "couvre", "3", "2", "1", "66.7"],
                                 ["TST → DOWN", "vérifie", "3", "2", "1", "66.7"],
                                 ["RES → TST", "résultat", "2", "2", "0", "100.0"]]
    assert c.tables[0].row_status == ["warn", "warn", "ok"]
    c = section(result, {"kind": "coverage", "links": ["RES>TST"], "columns": ["upstream", "percent"]})
    assert rows(c.tables[0]) == [["TST", "100.0"]]
    assert len(section(result, {"kind": "coverage", "documents": ["UP", "DOWN"]}).tables[0].rows) == 2


def test_TU_REQTRACK_0310_a_matrix(result):
    m = section(result, {"kind": "matrix", "links": ["DOWN>UP"]})
    assert m.landscape and m.tables[0].title == "DOWN → UP (couvre)"
    assert rows(m.tables[0]) == [["A_1_a", "Alpha", "B_1_a, B_2_a", "couvert"],
                                 ["A_2_a", "Beta", "B_2_a", "couvert"], ["A_3_a", "Gamma", "", "non couvert"]]
    assert m.tables[0].row_status == ["ok", "ok", "ko"]
    g = section(result, {"kind": "matrix", "links": ["DOWN>UP"], "options": {"layout": "grid", "landscape": "non"}})
    assert not g.landscape
    assert g.tables[0].headers == ["Amont", "B_1_a", "B_2_a"]
    assert rows(g.tables[0]) == [["A_1_a", "X", "X"], ["A_2_a", "", "X"], ["A_3_a", "", ""]]
    assert section(result, {"kind": "matrix", "links": ["DOWN>UP"], "filters": {"id_regex": "3"}}).tables[0].rows \
        == [["A_3_a", "Gamma", "", "non couvert"]]


def test_TU_REQTRACK_0310_a_uncovered_and_elements(result):
    u = section(result, {"kind": "uncovered"})
    assert [(r[0], r[2]) for r in rows(u.tables[0])] == [("DOWN → UP", "A_3_a"), ("TST → DOWN", "B_3_a")]
    assert set(u.tables[0].row_status) == {"ko"}
    e = section(result, {"kind": "elements", "documents": ["UP"],
                         "columns": ["id", "title", "attr:justification", "covered_by", "vstatus"], "sort": ["-id"]})
    assert e.tables[0].headers == ["Identifiant", "Titre", "justification", "Couvert par", "Statut V&V"]
    assert rows(e.tables[0]) == [["A_3_a", "Gamma", "T", "", "Non testée"],
                                 ["A_2_a", "Beta", "I", "B_2_a", "Échec"],
                                 ["A_1_a", "Alpha", "T", "B_1_a, B_2_a", "Échec"]]
    assert e.tables[0].row_status == ["ko", "ko", "ko"]

    def ids(filters, **extra):
        sec = {"kind": "elements", "columns": ["id"], "filters": filters, **extra}
        return [r[0] for r in rows(section(result, sec).tables[0])]
    assert ids({"id_regex": "^A_[12]"}) == ["A_1_a", "A_2_a"]
    assert ids({"title_regex": "^Gam"}) == ["A_3_a"]
    assert ids({"text_regex": "doit faire"}) == ["A_1_a"]
    assert ids({"attributes": {"justification": "^I$"}}) == ["A_2_a"]
    assert ids({"coverage": "uncovered"}, documents=["UP", "DOWN"]) == ["A_3_a", "B_3_a"]
    assert ids({"coverage": "covered"}, documents=["UP"]) == ["A_1_a", "A_2_a"]
    assert ids({"coverage": "uncovered"}, links=["DOWN>UP"], documents=["DOWN"]) == []
    assert ids({"vstatus": ["NOT_TESTED"]}) == ["A_3_a", "B_3_a"]
    assert ids({"vstatus": ["PASSED"]}) == ["T_1_a", "T_1_a"]  # cas et résultat
    assert ids({"derivation": ["DERIVED_JUSTIFIED"]}) == ["B_3_a"]
    full = section(result, {"kind": "elements", "documents": ["DOWN"], "columns": list(SECTION_BUILDERS["elements"].columns),
                            "options": {"row_status": "derivation"}})
    b3 = rows(full.tables[0])[2]
    assert b3[0] == "DOWN" and b3[-4:-2] == ["dérivé justifié", "Raison de la dérivation"] and b3[-2:] == ["", ""]
    assert full.tables[0].row_status == ["ok", "ok", "ok"]
    cov = section(result, {"kind": "elements", "documents": ["UP", "RES"], "options": {"row_status": "coverage"}})
    assert cov.tables[0].row_status == ["ok", "ok", "ko", None, None]
    assert section(result, {"kind": "elements", "options": {"row_status": "none"}}).tables[0].row_status == [None] * 10
    empty = section(result, {"kind": "elements", "filters": {"id_regex": "^Z"}})
    assert empty.paragraphs == ["Aucun élément."] and empty.tables[0].rows == []


def test_TU_REQTRACK_0310_a_issues(analysed):
    down = textwrap.dedent(DOCS["DOWN"][1]) + "[R] B_4_a : Quatre\n[S] A_9_a\n"
    r = analysed({**DOCS, "DOWN": ("REQ", down)}, LINKS)
    s = section(r, {"kind": "issues"})
    assert s.tables[0].headers == ["Sévérité", "Code", "Document", "Élément", "Localisation", "Message"]
    codes = [(row[1], row[3]) for row in rows(s.tables[0])]
    assert ("unknown_reference", "B_4_a") in codes and s.tables[0].row_status[0] == "ko"
    only = section(r, {"kind": "issues", "options": {"severities": "warning"}})
    assert {row[0] for row in rows(only.tables[0])} == {"Avertissement"}
    assert set(only.tables[0].row_status) == {"warn"}
    assert [row[3] for row in rows(section(r, {"kind": "issues", "documents": ["UP"]}).tables[0])] == ["A_3_a"]
    assert [row[1] for row in rows(section(r, {"kind": "issues", "filters": {"id_regex": "B_4", "text_regex": "A_9"}}).tables[0])] \
        == ["unknown_reference"]
    info = section(r, {"kind": "issues", "options": {"severities": ["info"]}})
    assert info.tables[0].row_status == [None, None]  # B_3_a justifiée, B_4_a non déclarée


def test_TU_REQTRACK_0310_a_verification(result):
    v = section(result, {"kind": "verification_matrix",
                         "columns": ["id", "test", "test_attr:methode", "verdict", "result", "result_attr:date", "vstatus"]})
    assert rows(v.tables[0]) == [["B_1_a", "T_1_a", "T", "Réussi", "RES:T_1_a", "2026-01-01", "Vérifiée"],
                                 ["B_2_a", "T_2_a", "I", "Échoué", "RES:T_2_a", "", "Échec"],
                                 ["B_3_a", "", "", "", "", "", "Non testée"]]
    assert v.tables[0].row_status == ["ok", "ko", "ko"]
    s = section(result, {"kind": "vv_summary"})
    assert rows(s.tables[0]) == [["UP", "3", "0", "2", "0", "0", "1", "0.0"], ["DOWN", "3", "1", "1", "0", "0", "1", "33.3"]]
    assert rows(s.tables[1]) == [["TST", "2", "1", "1", "0", "0", "50.0"]]
    assert s.tables[0].row_status == ["ko", "ko"] and s.tables[1].row_status == ["ko"]
    assert "oui" in s.paragraphs[0]
    f = section(result, {"kind": "failed_tests"})
    assert rows(f.tables[0]) == [["TST", "T_2_a", "Test deux", "Échoué", "RES:T_2_a", ""]]
    p = section(result, {"kind": "failed_tests", "options": {"statuses": ["PASSED"]},
                         "columns": ["id", "result_attributes", "result_attr:date"]})
    assert rows(p.tables[0]) == [["T_1_a", "date : 2026-01-01", "2026-01-01"]] and p.tables[0].row_status == ["ok"]


def test_TU_REQTRACK_0310_a_impact(result):
    s = section(result, {"kind": "impact"}, {"element": "UP:A_1_a"})
    assert [(r[1], r[2], r[3], r[4]) for r in rows(s.tables[0])] == [
        ("1", "couvre", "DOWN", "B_1_a"), ("2", "vérifie", "TST", "T_1_a"), ("3", "résultat", "RES", "T_1_a"),
        ("1", "couvre", "DOWN", "B_2_a"), ("2", "vérifie", "TST", "T_2_a"), ("3", "résultat", "RES", "T_2_a")]
    assert "UP:A_1_a — Alpha" in s.paragraphs[0] and s.tables[0].row_status[0] == "ok"
    up = section(result, {"kind": "impact", "options": {"element": "RES:T_1_a", "direction": "up", "max_depth": "2"}})
    assert [(r[0], r[4]) for r in rows(up.tables[0])] == [("amont", "T_1_a"), ("amont", "B_1_a")]
    both = section(result, {"kind": "impact", "options": {"element": "B_3_a", "direction": "both"}})
    assert both.tables[0].rows == [] and both.paragraphs[-1] == "Aucun élément."
    with pytest.raises(ReportError, match="T_1_a"):
        section(result, {"kind": "impact", "options": {"element": "T_1_a"}})  # ambigu : TST et RES
    with pytest.raises(ReportError, match="element"):
        section(result, {"kind": "impact"})
    with pytest.raises(ReportError, match="max_depth"):
        section(result, {"kind": "impact", "options": {"element": "A_1_a", "max_depth": "x"}})


def test_TU_REQTRACK_0310_a_diff(result, tmp_path):
    path = save_snapshot(result, tmp_path / "v1.yaml")
    data = yaml_load(read_text(path))
    del data["elements"]["DOWN"]["B_3_a"]
    data["elements"]["UP"]["A_2_a"]["title"] = "Ancien titre"
    data["elements"]["UP"]["A_9_a"] = {"title": "Disparue", "text_hash": "", "attributes": {}, "references": []}
    path.write_text(yaml_dump(data), encoding="utf-8")
    s = section(result, {"kind": "diff"}, {"snapshot": str(path)})
    assert [(r[0], r[2], r[4]) for r in rows(s.tables[0])] == [
        ("ajouté", "B_3_a", ""), ("supprimé", "A_9_a", ""), ("modifié", "A_2_a", "title"),
        ("impacté", "B_2_a", ""), ("impacté", "T_2_a", ""), ("impacté", "T_2_a", "")]
    assert rows(s.tables[0])[1][3] == "Disparue"
    assert s.tables[0].row_status[:3] == ["ok", "ko", "warn"]
    assert "1 ajouté(s), 1 supprimé(s), 1 modifié(s), 3 impacté(s)" in s.paragraphs[0]
    with pytest.raises(ReportError, match="illisible"):
        section(result, {"kind": "diff", "options": {"snapshot": str(tmp_path / "absent.yaml")}})


def test_TU_REQTRACK_0310_a_derived(result):
    s = section(result, {"kind": "derived"})
    assert s.tables[0].title == "Décomptes de dérivation"
    assert rows(s.tables[0]) == [["DOWN", "2", "1", "0", "0", "0", "3"]]
    explicit = section(result, {"kind": "derived", "documents": ["TST", "UP"], "options": {"counts_only": True}})
    assert rows(explicit.tables[0]) == [["TST", "2", "0", "0", "0", "0", "2"]]  # UP : sans amont
    assert rows(s.tables[1]) == [["DOWN", "B_3_a", "Trois", "dérivé justifié", "Raison de la dérivation", "l. 5"]]
    assert s.tables[1].row_status == ["ok"]
    assert len(section(result, {"kind": "derived", "options": {"counts_only": True}}).tables) == 1
    none = section(result, {"kind": "derived", "filters": {"derivation": ["INCONSISTENT"]}})
    assert none.tables[1].rows == [] and none.paragraphs == ["Aucun élément."]


def test_TU_REQTRACK_0310_a_spec_errors(result):
    spec = ReportSpec.from_dict({"name": "x", "format": "pdf", "sections": [
        {"kind": "inconnu"},
        {"kind": "elements", "columns": ["id", "bidon"], "sort": ["-nope"], "documents": ["ZZ"], "links": ["A>B"],
         "filters": {"id_regex": "(", "attributes": {"j": "["}, "coverage": "partiel", "vstatus": ["OK"],
                     "derivation": ["DERIVEE"]},
         "options": {"row_status": "couleur"}},
        {"kind": "matrix", "options": {"landscape": "peut-être", "inutile": 1}},
    ]})
    errors = spec_errors(spec, result.project)
    text = "\n".join(errors)
    for fragment in ("format « pdf »", "section 1 : type « inconnu »", "colonne « bidon »", "tri « -nope »",
                     "document « ZZ »", "lien « A>B »", "(id_regex)", "(attributes.j)", "« partiel »",
                     "« OK »", "« DERIVEE »", "option « row_status »", "section 3 (matrix) : option « landscape »"):
        assert fragment in text, fragment
    assert len(errors) == 13
    with pytest.raises(ReportError, match="inconnu"):
        build_report(result, spec)
    assert spec_errors(preset("liste_elements"), result.project) == []


def test_TU_REQTRACK_0310_a_presets(result, tmp_path):
    assert preset_names() == list(PRESETS) and len(PRESETS) == 15
    assert [n for n, s in PRESETS.items() if s.designed] == ["fiches_exigences", "dossier_verification"]
    snap = save_snapshot(result, tmp_path / "s.yaml")
    params = {"impact": {"element": "UP:A_1_a"}, "comparaison": {"snapshot": str(snap)}}
    for name in preset_names():
        data = build_report(result, preset(name, **params.get(name, {})), now=NOW)
        if PRESETS[name].designed:          # rapport conçu : des blocs, pas de sections
            assert data.blocks and not data.sections, name
            continue
        assert data.sections and all(s.title for s in data.sections), name
    synth = build_report(result, preset("synthese_couverture"))
    assert [s.kind for s in synth.sections] == ["summary", "coverage", "documents_graph", "derived"]
    assert len(synth.sections[3].tables) == 1  # décomptes seulement
    original = copy.deepcopy(PRESETS["impact"])
    p = preset("impact", element="UP:A_1_a")
    p.sections[0].options["direction"] = "up"
    assert PRESETS["impact"] == original
    with pytest.raises(ReportError, match="element"):
        build_report(result, preset("impact"))
    with pytest.raises(ReportError, match="snapshot"):
        build_report(result, preset("comparaison"))
    with pytest.raises(ReportError, match="paramètre « element »"):
        preset("anomalies", element="x")
    with pytest.raises(ReportError, match="rapports types"):
        preset("absent")


def test_TU_REQTRACK_0310_a_find_spec_and_logo(result, tmp_path):
    result.project.reports.append({"name": "anomalies", "title": "Mes anomalies", "sections": [{"kind": "issues"}]})
    assert find_spec(result.project, "anomalies").title == "Mes anomalies"
    assert find_spec(result.project, "derivees") == PRESETS["derivees"]
    with pytest.raises(ReportError, match="anomalies, synthese_couverture"):
        find_spec(result.project, "absent")
    (result.project.base_dir / "logo.png").write_bytes(b"\x89PNG")
    spec = ReportSpec("l", logo="logo.png")
    assert build_report(result, spec).header["logo"] == str(result.project.base_dir / "logo.png")
    with pytest.raises(ReportError, match="logo"):
        build_report(result, ReportSpec("l", logo="absent.png"))


def test_TU_REQTRACK_0310_a_sorting():
    assert sorted(["A_10", "A_9", "a_1"], key=natural_key) == ["a_1", "A_9", "A_10"]
    recs = [{"d": "Y", "i": "2"}, {"d": "X", "i": "10"}, {"d": "X", "i": "9"}]
    assert sort_records(recs, ["d", "-i"]) == [{"d": "X", "i": "10"}, {"d": "X", "i": "9"}, {"d": "Y", "i": "2"}]


def test_TU_REQTRACK_0310_a_snapshot_relative_to_project(result):
    save_snapshot(result, result.project.base_dir / "v1.yaml")
    s = section(result, {"kind": "diff", "options": {"snapshot": "v1.yaml"}})
    assert s.tables[0].rows == [] and "0 ajouté(s)" in s.paragraphs[0]
