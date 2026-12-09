"""TU_REQTRACK_0050_a."""
import pytest

from reqtrack import errors


@pytest.mark.parametrize("exc", [
    errors.ProjectError("msg", "doc_types.SRS.element"),
    errors.RuleError("msg", "SRS", "element.start", 4),
    errors.ExtractionError("msg", "a.pdf"),
    errors.MissingDependencyError("msg"),
    errors.ReportError("msg"),
    errors.ProtectedPathError("msg", "a.docx"),
    errors.AnalysisCancelled("msg"),
])
def test_TU_REQTRACK_0050_a_hierarchy(exc):
    assert isinstance(exc, errors.ReqtrackError)


def test_TU_REQTRACK_0050_a_attributes_in_message():
    e = errors.RuleError("groupe manquant", "SRS", "element.start", 7)
    assert (e.doc_type, e.rule, e.position) == ("SRS", "element.start", 7)
    assert "SRS.element.start" in str(e) and "position 7" in str(e)
    p = errors.ProjectError("valeur", "links[0].kind")
    assert p.key_path == "links[0].kind" and str(p).startswith("links[0].kind")
    assert errors.ExtractionError("absent", "x.md").path == "x.md"
    assert errors.ProtectedPathError("refus", "y.docx").path == "y.docx"
