"""TU_REQTRACK_0130_a à TU_REQTRACK_0160_a."""
import pytest

from reqtrack import extractors


def lines(src):
    return src.text.split("\n")[:-1]


# --------------------------------------------------------------------------- TU_0130
@pytest.fixture
def sample_docx(make_docx):
    return make_docx("spec.docx", [
        ("p", "Spécification", "Title"),
        ("p", "REQ-1 : Première", "Heading 2"),
        ("p", "Texte de REQ-1"),
        ("merged", [["Fusion", "Fusion"], ["c1", "c2"]]),
        ("p", ""),
        ("nested", "Externe", [["Interne 1", "Interne 2"]]),
        ("p", "Fin"),
    ], header="ACME — En-tête", footer="Pied 1")


def test_TU_REQTRACK_0130_a_docx_order_merged_nested(sample_docx):
    src = extractors.extract(sample_docx)
    assert lines(src) == ["Spécification", "REQ-1 : Première", "Texte de REQ-1",
                          "Fusion", "c1", "c2", "", "Externe", "Interne 1", "Interne 2",
                          "",  # paragraphe final obligatoire d'une cellule après un tableau imbriqué
                          "Fin"]
    loc = src.locate(src.text.index("REQ-1 : Première"))
    assert (loc.paragraph, loc.style) == (2, "Heading 2")
    assert src.locate(src.text.index("Fin")).paragraph == 12


def test_TU_REQTRACK_0130_a_docx_style_prefix_and_headers(sample_docx):
    src = extractors.extract(sample_docx, {"style_prefix": True, "headers_footers": True})
    ls = lines(src)
    assert ls[0] == "[[En-tête]] ACME — En-tête" and ls[-1] == "[[Pied de page]] Pied 1"
    assert "[[Heading 2]] REQ-1 : Première" in ls
    assert "[[Normal]] Texte de REQ-1" in ls
    assert all("ACME" not in l for l in lines(extractors.extract(sample_docx)))


def test_TU_REQTRACK_0130_a_docx_read_only(sample_docx):
    before = (sample_docx.read_bytes(), sample_docx.stat().st_mtime_ns)
    extractors.extract(sample_docx, {"headers_footers": True})
    assert (sample_docx.read_bytes(), sample_docx.stat().st_mtime_ns) == before


# --------------------------------------------------------------------------- TU_0140
@pytest.mark.parametrize("engine", ["pdfplumber", "pypdf", "auto"])
def test_TU_REQTRACK_0140_a_pdf_engines(make_pdf, engine):
    pdf = make_pdf("doc.pdf", [["REQ-1 : Un", "suite"], ["REQ-2 : Deux"]])
    src = extractors.extract(pdf, {"engine": engine})
    assert [l.strip() for l in lines(src)] == ["REQ-1 : Un", "suite", "REQ-2 : Deux"]
    loc = src.locate(src.text.index("REQ-2"))
    assert (loc.page, loc.line) == (2, 1)
    assert src.locate(src.text.index("suite")).line == 2


def test_TU_REQTRACK_0140_a_pdf_empty_page_warning(make_pdf):
    pdf = make_pdf("vide.pdf", [["Texte"], []])
    src = extractors.extract(pdf)
    assert src.warnings == ["page 2 sans texte extractible"]
    assert src.locate(len(src.text) - 1).page == 2


# --------------------------------------------------------------------------- TU_0150
def test_TU_REQTRACK_0150_a_text_lines(write_md):
    path = write_md("doc.md", "# Titre\n\n[R] R1 : Un\nfin\n")
    src = extractors.extract(path)
    assert src.text == "# Titre\n\n[R] R1 : Un\nfin\n"
    assert src.locate(src.text.index("[R]")).line == 3
    assert src.locate(0).line == 1


# --------------------------------------------------------------------------- TU_0160
def test_TU_REQTRACK_0160_a_junit_normalized(junit_file):
    src = extractors.extract(junit_file)
    ls = lines(src)
    assert ls[:6] == ["[testsuite] pytest", "[testcase] tests.unit.test_a::test_TU_X_0001_a_ok",
                      "[verdict] passed", "[time] 0.010", "[property] test_id = TU_X_0009_a", ""]
    assert "[verdict] failed" in ls and "[message] assert 1 == 2" in ls
    assert "[verdict] error" in ls and "[message] boom" in ls
    assert "[verdict] skipped" in ls and "[message] non applicable" in ls
    assert src.locate(src.text.index("test_TU_X_0003_a_err")).line == 3


def test_TU_REQTRACK_0160_a_junit_single_testsuite_root(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text('<testsuite name="s"><testcase classname="c" name="n"/></testsuite>', encoding="utf-8")
    assert lines(extractors.extract(path))[:3] == ["[testsuite] s", "[testcase] c::n", "[verdict] passed"]
