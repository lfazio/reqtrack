"""TI_REQTRACK_0030_a — extraction et capture par le registre, mêmes exigences en trois formats."""
import pytest

from reqtrack.core import library as libs
from reqtrack.core.capture import capture
from reqtrack.core.model import DocType
from reqtrack.core.project_io import load_project
from reqtrack.extractors import get_extractor

from _docs import DOCS_PROJECT

PAGE1 = [
    "# Exigences fonctionnelles",
    "[Exigence] SP_REQTRACK_FR_9001_a : Capture multi-formats",
    "L'outil doit capturer les exigences des documents.",
    "[Source] BU_REQTRACK_0001, BU_REQTRACK_0002",
    "[Justification] T, D",
    "[Exigence] SP_REQTRACK_FR_9002_a : Règle de capture générique",
    "L'outil doit appliquer des expressions régulières.",
    "[Source] BU_REQTRACK_0003",
    "[Justification] T",
]
PAGE2 = [
    "# Exigences dérivées",
    "[Exigence] SP_REQTRACK_NFR_9003_a : Journal d'exécution",
    "L'outil doit journaliser ses analyses.",
    "[Source] Dérivée",
    "[Dérivée] Diagnostic des anomalies en exploitation.",
    "[Justification] I",
]
EXPECTED = {
    "SP_REQTRACK_FR_9001_a": ("Capture multi-formats", ["BU_REQTRACK_0001", "BU_REQTRACK_0002"],
                              {"justification": ["T, D"]}, False),
    "SP_REQTRACK_FR_9002_a": ("Règle de capture générique", ["BU_REQTRACK_0003"],
                              {"justification": ["T"]}, False),
    "SP_REQTRACK_NFR_9003_a": ("Journal d'exécution", [],
                               {"justification": ["I"], "derivee": ["Diagnostic des anomalies en exploitation."]},
                               True),
}


@pytest.fixture
def srs_type():
    return libs.document_types(load_project(DOCS_PROJECT, plugins=False))["SRS"]


def _summary(elements):
    return {e.id: (e.title, [r.target for r in e.references], e.attributes, e.derived_marker,
                   " ".join(e.text.split())) for e in elements}


def _run(path, dt):
    return capture(get_extractor(path)(path, dict(dt.extractor_options)), "SRS", dt)


def test_TI_REQTRACK_0030_a_three_formats_same_capture(srs_type, write_md, make_docx, make_pdf):
    md = write_md("srs.md", "\n".join(PAGE1 + PAGE2) + "\n")
    docx = make_docx("srs.docx", [("p", line) for line in PAGE1 + PAGE2])
    pdf = make_pdf("srs.pdf", [PAGE1, PAGE2])
    results = {name: _run(path, srs_type) for name, path in (("md", md), ("docx", docx), ("pdf", pdf))}
    summaries = {name: _summary(els) for name, els in results.items()}
    assert summaries["md"] == summaries["docx"] == summaries["pdf"]
    for ident, (title, refs, attrs, marker) in EXPECTED.items():
        got = summaries["md"][ident]
        assert got[:4] == (title, refs, attrs, marker)
    # Localisations propres à chaque format
    assert [e.location.line for e in results["md"]] == [2, 6, 11]
    assert [e.location.paragraph for e in results["docx"]] == [2, 6, 11]
    assert [(e.location.page, e.location.line) for e in results["pdf"]] == [(1, 2), (1, 6), (2, 2)]


def test_TI_REQTRACK_0030_a_junit_through_registry(junit_file):
    dt = DocType.from_dict("JUNIT", {
        "role": "résultat",
        "element": {"start": r"^\[testcase\]\s+\S+::test_(?P<id>TU_X_\d{4}_[a-z])\w*\s*$"},
        "attributes": [{"name": "verdict", "pattern": r"^\[verdict\]\s*(?P<value>\S+)"},
                       {"name": "test_id", "pattern": r"^\[property\]\s*test_id\s*=\s*(?P<value>\S+)"}],
        "verdict_attribute": "verdict",
        "verdict_map": {"passed": "PASSED", "failed|error": "FAILED", "skipped": "NOT_APPLICABLE"},
    }, "doc_types.JUNIT")
    elements = capture(get_extractor(junit_file)(junit_file, {}), "JU", dt)
    assert [(e.id, e.attr("verdict")) for e in elements] == [
        ("TU_X_0001_a", "passed"), ("TU_X_0002_a", "failed"), ("TU_X_0003_a", "error"), ("TU_X_0004_a", "skipped")]
    assert elements[0].attr("test_id") == "TU_X_0009_a"
    assert all(e.location.line for e in elements)
