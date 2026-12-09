"""TU_REQTRACK_0330_a — conversion JUnit XML → rapport de test Markdown."""
from datetime import date

import pytest

from reqtrack.core.capture import capture_text
from reqtrack.core.junit import DEFAULT_TEMPLATE, collect_results, junit_to_markdown, render_markdown
from reqtrack.core.model import DocType
from reqtrack.errors import ProtectedPathError, ReportError

XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="unit">
    <testcase classname="tests.unit.test_a" name="test_TU_X_0010_a_ok" time="0.1"/>
    <testcase classname="tests.unit.test_a" name="test_TU_X_0010_a_second" time="0.1">
      <failure message="assert 1 == 2">trace</failure>
    </testcase>
    <testcase classname="tests.unit.test_a" name="test_TU_X_0010_a_skip" time="0">
      <skipped message="plus tard"/>
    </testcase>
    <testcase classname="tests.unit.test_b" name="test_TU_X_0002_a_ok" time="0.1"/>
    <testcase classname="tests.unit.test_b" name="test_TU_X_0002_a_skip" time="0"><skipped/></testcase>
    <testcase classname="tests.unit.test_b" name="test_TU_X_0003_a_err" time="0.1">
      <error message="boom">trace</error>
    </testcase>
    <testcase classname="tests.unit.test_c" name="test_sans_identifiant" time="0.1">
      <properties><property name="test_id" value="TU_X_0001_a"/></properties>
    </testcase>
  </testsuite>
</testsuites>
"""
ID = r"TU_X_\d{4}_[a-z]"


@pytest.fixture
def xml(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(XML, encoding="utf-8")
    return path


def test_TU_REQTRACK_0330_a_aggregation(xml):
    results = collect_results(xml, ID)
    assert {k: v.verdict for k, v in results.items()} == {
        "TU_X_0010_a": "FAIL", "TU_X_0002_a": "FAIL", "TU_X_0003_a": "FAIL", "TU_X_0001_a": "PASS"}
    r = results["TU_X_0010_a"]
    assert r.cases == ["tests.unit.test_a::test_TU_X_0010_a_ok", "tests.unit.test_a::test_TU_X_0010_a_second",
                       "tests.unit.test_a::test_TU_X_0010_a_skip"]
    assert r.justification == ("Échec : assert 1 == 2 (tests.unit.test_a::test_TU_X_0010_a_second); "
                               "Non exécuté : plus tard (tests.unit.test_a::test_TU_X_0010_a_skip)")
    # un cas ignoré sans message : FAIL justifié par la seule nature du cas
    assert results["TU_X_0002_a"].justification == "Non exécuté (tests.unit.test_b::test_TU_X_0002_a_skip)"
    assert results["TU_X_0003_a"].justification == "Erreur : boom (tests.unit.test_b::test_TU_X_0003_a_err)"
    assert results["TU_X_0001_a"].justification == ""
    assert collect_results(xml, r"test_(?P<id>TU_X_\d{4})_a").keys() == {"TU_X_0010", "TU_X_0002", "TU_X_0003"}
    with pytest.raises(ReportError, match="identifiant"):
        collect_results(xml, "(")


def test_TU_REQTRACK_0330_a_long_messages_on_one_line(tmp_path):
    path = tmp_path / "long.xml"
    path.write_text('<testsuite><testcase classname="c" name="test_TU_X_0005_a">'
                    f'<failure message="ligne 1&#10;ligne 2 {"x" * 400}"/></testcase></testsuite>', encoding="utf-8")
    justification = collect_results(path, ID)["TU_X_0005_a"].justification
    assert "\n" not in justification and justification.startswith("Échec : ligne 1 ligne 2 x")
    assert "…" in justification and len(justification) < 300


def test_TU_REQTRACK_0330_a_markdown(xml, tmp_path):
    out = junit_to_markdown(xml, tmp_path / "RTU.md", ID, title="RTU", version="1.2", date="2026-12-08",
                            titles={"TU_X_0001_a": "Premier cas", "TU_X_0003_a": "Troisième\n  cas"})
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# RTU\n") and "| 4 | 1 | 3 |" in text and "1.2" in text and "2026-12-08" in text
    ids = [line.split()[1] for line in text.splitlines() if line.startswith("[Test]")]
    assert ids == ["TU_X_0001_a", "TU_X_0002_a", "TU_X_0003_a", "TU_X_0010_a"]
    assert "[Test] TU_X_0001_a : Premier cas\n\n[Resultat] PASS\n\n[Test] TU_X_0002_a\n" in text
    assert ("[Test] TU_X_0003_a : Troisième cas\n\n[Resultat] FAIL\n\n"
            "[Justification] Erreur : boom (tests.unit.test_b::test_TU_X_0003_a_err)\n") in text
    assert text.count("[Justification]") == 3 and "[Résultat]" not in text
    # le rapport produit est capturable comme un rapport de test
    dt = DocType.from_dict("RT", {
        "role": "résultat",
        "element": {"start": r"^\[Test\]\s+(?P<id>\S+)(?:\s*:\s*(?P<title>.+?))?\s*$", "end": r"^(?=#{1,6}\s)"},
        "attributes": [{"name": "verdict", "pattern": r"^\[Resultat\]\s*(?P<value>\S+)\s*$"},
                       {"name": "justification", "pattern": r"^\[Justification\]\s*(?P<value>.+?)\s*$"}],
    }, "doc_types.RT")
    elements = capture_text(text, dt, "RTU")
    assert [(e.id, e.title, e.attr("verdict"), bool(e.attr("justification"))) for e in elements] == [
        ("TU_X_0001_a", "Premier cas", "PASS", False), ("TU_X_0002_a", "", "FAIL", True),
        ("TU_X_0003_a", "Troisième cas", "FAIL", True), ("TU_X_0010_a", "", "FAIL", True)]


def test_TU_REQTRACK_0330_a_titles_from_project(tmp_path):
    from reqtrack.core.junit import titles_from_project
    from reqtrack.core.model import DocumentRef, Project
    plan = DocType.from_dict("PT", {"role": "test", "element": {
        "start": r"^\[Test\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+?)\s*$"}}, "doc_types.PT")
    req = DocType.from_dict("REQ", {"element": {"start": r"^\[Test\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+?)\s*$"}},
                            "doc_types.REQ")
    (tmp_path / "plan.md").write_text("[Test] TU_X_0001_a : Premier cas\n\n[Test] TU_X_0002_a : Second\n",
                                      encoding="utf-8")
    (tmp_path / "req.md").write_text("[Test] TU_X_0003_a : Exigence, pas un cas\n", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    project = Project(name="p", base_dir=tmp_path, doc_types={"PT": plan, "REQ": req}, documents=[
        DocumentRef("PLAN", "plan.md", "PT"), DocumentRef("REQ", "req.md", "REQ"),
        DocumentRef("ABSENT", "absent.md", "PT")])
    assert titles_from_project(project) == {"TU_X_0001_a": "Premier cas", "TU_X_0002_a": "Second"}
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before     # aucune écriture, pas de cache


def test_TU_REQTRACK_0330_a_templates_and_overwrite(xml, tmp_path):
    results = collect_results(xml, ID)
    custom = render_markdown(results, "- {id} = {verdict} [{cases}] {justification}\n", date="2026-01-01")
    assert "- TU_X_0001_a = PASS [tests.unit.test_c::test_sans_identifiant] \n" in custom
    assert "- TU_X_0003_a = FAIL [tests.unit.test_b::test_TU_X_0003_a_err] Erreur : boom" in custom
    default = render_markdown(results)
    assert date.today().isoformat() in default and DEFAULT_TEMPLATE.splitlines()[0].split()[0] in default
    with pytest.raises(ReportError, match="gabarit"):
        render_markdown(results, "{inconnu}")
    out = tmp_path / "RT.md"
    out.write_text("existant", encoding="utf-8")
    with pytest.raises(ProtectedPathError):
        junit_to_markdown(xml, out, ID)
    assert out.read_text(encoding="utf-8") == "existant"
    junit_to_markdown(xml, out, ID, force=True)
    assert out.read_text(encoding="utf-8").startswith("# Rapport de tests")


def test_TU_REQTRACK_0330_a_outcome_label_not_repeated():
    from reqtrack.core.junit import CaseResult
    r = CaseResult("TU_X_0001_a")
    r.add("c::test_a", "skipped", "Non exécuté : poste absent")
    r.add("c::test_b", "skipped", "non exécuté")
    r.add("c::test_c", "failed", "Échec du calcul")                  # libellé suivi d'un mot : conservé
    assert r.justification == ("Non exécuté : poste absent (c::test_a); Non exécuté (c::test_b); "
                               "Échec : Échec du calcul (c::test_c)")
