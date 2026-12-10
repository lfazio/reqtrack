"""TU_REQTRACK_0460_a : section graphe des documents, colonnes section et révisions (SDD_REQTRACK_FR_0620_a)."""
import re
import zipfile

import pytest
from vtools import MINI_DOCS, MINI_LINKS

from reqtrack.i18n import tr
from reqtrack.reports import ReportSpec, SectionSpec, generate_report
from reqtrack.reports.builders import build_report, header_label, spec_errors
from reqtrack.reports.model import Filters

UP = """
    # 1 Fonctions
    [R] A_1_a : Alpha
    [J] T
    ## 1.1 Sécurité
    [R] A_2_a : Beta
    [J] I
    # 2 Performances
    [R] A_3_a : Gamma
    [J] T
    """


@pytest.fixture
def result(analysed):
    docs = dict(MINI_DOCS)
    docs["UP"] = ("REQ", UP)
    docs["RES"] = (*docs["RES"], "TST")
    r = analysed(docs, MINI_LINKS[:2])
    beta = r.graph.index["UP"]["A_2_a"]
    beta.revisions, beta.revision_authors = 2, ["Alice", "Bob"]
    r.graph.index["UP"]["A_3_a"].revisions = 1                        # révision sans auteur
    return r


def test_TU_REQTRACK_0460_a_documents_graph_section(result):
    section = build_report(result, ReportSpec("g", sections=[SectionSpec("documents_graph")])).sections[0]
    assert section.title == tr("report.section.documents_graph") and section.paragraphs == [tr("report.para.graph")]
    links, modifiers = section.tables
    assert links.title == tr("report.table.graph_links")
    assert links.headers == [header_label(c) for c in ("downstream", "upstream", "kind", "covered", "total", "percent")]
    assert links.rows == [["DOWN", "UP", "couvre", "2", "3", "66.7"], ["TST", "DOWN", "vérifie", "2", "3", "66.7"]]
    assert links.row_status == ["warn", "warn"]
    assert modifiers.title == tr("report.table.graph_modifiers")
    assert modifiers.headers[1:3] == [tr("report.col.target"), tr("report.col.blocks")]
    assert modifiers.rows == [["RES", "TST", "2", "2", "2", "100.0"]] and modifiers.row_status == ["ok"]
    assert section.figure.startswith("<svg") and section.figure.count("<rect") == 4
    # sans modificateur : un seul tableau
    from reqtrack.core.analysis import analyse
    plain = analyse(result.project.__class__(documents=result.project.documents[:2], links=result.project.links[:1],
                                             doc_types=result.project.doc_types, base_dir=result.project.base_dir),
                    use_cache=False)
    tables = build_report(plain, ReportSpec("g", sections=[SectionSpec("documents_graph")])).sections[0].tables
    assert len(tables) == 1 and tables[0].row_status == ["warn"]


def test_TU_REQTRACK_0460_a_renders(result, tmp_path):
    spec = ReportSpec("g", title="Graphe", sections=[SectionSpec("documents_graph")])
    html = generate_report(result, spec, tmp_path / "g.html").read_text(encoding="utf-8")
    figure = re.search(r'<figure class="graph">(<svg.*?</svg>)</figure>', html, re.S)
    assert figure and "xmlns" not in figure.group(1) and "http" not in html
    assert html.count("<table") == 2 and "RES" in figure.group(1)
    docx_file = generate_report(result, spec, tmp_path / "g.docx")
    with zipfile.ZipFile(docx_file) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert "<svg" not in xml and xml.count("<w:tbl>") >= 2 and tr("report.table.graph_modifiers") in xml
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(generate_report(result, spec, tmp_path / "g.xlsx"))
    assert {tr("report.table.graph_links"), tr("report.table.graph_modifiers")} <= set(wb.sheetnames)
    rows = list(wb[tr("report.table.graph_modifiers")].iter_rows(values_only=True))
    assert rows[1] == ("RES", "TST", "2", "2", "2", "100.0")


def test_TU_REQTRACK_0460_a_section_and_revision_columns(result, tmp_path):
    columns = ["id", "section", "revisions"]
    spec = ReportSpec("e", sections=[SectionSpec("elements", documents=["UP"], columns=columns)])
    table = build_report(result, spec).sections[0].tables[0]
    assert table.headers == [header_label(c) for c in columns]
    assert table.headers[1:] == [tr("report.col.section"), tr("report.col.revisions")]
    assert table.rows == [["A_1_a", "1 Fonctions", ""], ["A_2_a", "1 Fonctions › 1.1 Sécurité", "2 (Alice, Bob)"],
                          ["A_3_a", "2 Performances", "1"]]
    # filtre sur la section
    spec.sections[0].filters = Filters(section_regex=r"^1 Fonctions\b")
    assert [r[0] for r in build_report(result, spec).sections[0].tables[0].rows] == ["A_1_a", "A_2_a"]
    spec.sections[0].filters = Filters(section_regex=r"Sécurité$")
    assert [r[0] for r in build_report(result, spec).sections[0].tables[0].rows] == ["A_2_a"]
    # tri par section, relu en XLSX
    spec.sections[0].filters = Filters()
    spec.sections[0].sort = ["-section"]
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(generate_report(result, spec, tmp_path / "e.xlsx"))
    sheet = wb.worksheets[-1]
    assert [r[1] for r in sheet.iter_rows(min_row=2, values_only=True)] == [
        "2 Performances", "1 Fonctions › 1.1 Sécurité", "1 Fonctions"]


def test_TU_REQTRACK_0460_a_spec_errors_and_yaml(result):
    spec = ReportSpec("e", sections=[SectionSpec("elements", columns=["section", "revisions"],
                                                 filters=Filters(section_regex="(("))])
    errors = spec_errors(spec, result.project)
    assert len(errors) == 1 and "section_regex" in errors[0]
    spec.sections[0].filters.section_regex = "Sécurité"
    assert spec_errors(spec, result.project) == []
    data = spec.to_dict()
    assert data["sections"][0]["filters"] == {"section_regex": "Sécurité"}
    assert ReportSpec.from_dict(data).sections[0].filters.section_regex == "Sécurité"
    assert spec_errors(ReportSpec("g", sections=[SectionSpec("documents_graph")]), result.project) == []
