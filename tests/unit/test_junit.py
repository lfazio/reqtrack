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
        "TU_X_0010_a": "KO", "TU_X_0002_a": "NE", "TU_X_0003_a": "KO", "TU_X_0001_a": "OK"}
    r = results["TU_X_0010_a"]
    assert r.cases == ["tests.unit.test_a::test_TU_X_0010_a_ok", "tests.unit.test_a::test_TU_X_0010_a_second",
                       "tests.unit.test_a::test_TU_X_0010_a_skip"]
    assert r.comment.endswith("(assert 1 == 2; plus tard)")
    assert collect_results(xml, r"test_(?P<id>TU_X_\d{4})_a").keys() == {"TU_X_0010", "TU_X_0002", "TU_X_0003"}
    with pytest.raises(ReportError, match="identifiant"):
        collect_results(xml, "(")


def test_TU_REQTRACK_0330_a_markdown(xml, tmp_path):
    out = junit_to_markdown(xml, tmp_path / "RTU.md", ID, title="RTU", version="1.2", date="2026-12-08")
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# RTU\n") and "| 4 | 1 | 2 | 1 | 0 |" in text
    ids = [line.split()[1] for line in text.splitlines() if line.startswith("[Résultat]")]
    assert ids == ["TU_X_0001_a", "TU_X_0002_a", "TU_X_0003_a", "TU_X_0010_a"]
    assert ("[Résultat] TU_X_0003_a : KO\n\n[Version] 1.2\n\n[Date] 2026-12-08\n\n"
            "[Commentaire] tests.unit.test_b::test_TU_X_0003_a_err (boom)\n") in text
    # le rapport produit est capturable comme un rapport de test
    dt = DocType.from_dict("RT", {
        "role": "résultat",
        "element": {"start": r"^\[Résultat\]\s+(?P<id>\S+)\s*:\s*(?P<title>\S+)", "end": r"^(?=#{1,6}\s)"},
        "attributes": [{"name": "verdict", "pattern": r"^\[Résultat\]\s+\S+\s*:\s*(?P<value>\S+)"},
                       {"name": "version", "pattern": r"^\[Version\]\s*(?P<value>.+?)\s*$"}],
    }, "doc_types.RT")
    elements = capture_text(text, dt, "RTU")
    assert [(e.id, e.attr("verdict"), e.attr("version")) for e in elements] == [
        ("TU_X_0001_a", "OK", "1.2"), ("TU_X_0002_a", "NE", "1.2"), ("TU_X_0003_a", "KO", "1.2"),
        ("TU_X_0010_a", "KO", "1.2")]


def test_TU_REQTRACK_0330_a_templates_and_overwrite(xml, tmp_path):
    results = collect_results(xml, ID)
    custom = render_markdown(results, "- {id} = {verdict} [{cases}]\n", date="2026-01-01")
    assert "- TU_X_0001_a = OK [tests.unit.test_c::test_sans_identifiant]" in custom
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
