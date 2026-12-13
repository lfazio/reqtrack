"""TU_REQTRACK_0600_a — rendus des rapports conçus en HTML, DOCX et XLSX (SDD_REQTRACK_FR_0810_a)."""
from __future__ import annotations

import re

import pytest

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

from vtools import MINI_DOCS, MINI_LINKS, png_bytes  # noqa: E402

from reqtrack.reports import build_report, generate_report  # noqa: E402
from reqtrack.reports.html_render import html_string  # noqa: E402
from reqtrack.reports.model import ReportSpec  # noqa: E402

from test_report_template import FULL_BODY, NOW, UP_WITH_HEADINGS  # noqa: E402

PAGE = {"size": "A3", "orientation": "landscape", "margins_mm": 15, "cover": True, "toc": True, "toc_depth": 2,
        "numbering": True, "font": "Calibri", "font_size": 10.5, "accent": "#00539B", "table_style": "bands",
        "header": "{report.title} — {project.name}", "footer": "Page {page}/{pages}"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@pytest.fixture
def result(analysed):
    docs = dict(MINI_DOCS)
    docs["UP"] = ("REQ", UP_WITH_HEADINGS)
    res = analysed(docs, MINI_LINKS)
    (res.project.base_dir / "logo.png").write_bytes(png_bytes(40, 20))
    return res


@pytest.fixture
def spec():
    return ReportSpec.from_dict({"name": "fiches", "title": "Fiches", "author": "Équipe", "body": FULL_BODY,
                                 "page": PAGE})


def _instr(element) -> str:
    """Instructions des champs d'un élément XML (simples et complexes)."""
    simple = [f.get(f"{W_NS}instr") for f in element.iter(f"{W_NS}fldSimple")]
    complex_ = [t.text for t in element.iter(f"{W_NS}instrText")]
    return " | ".join(s.strip() for s in simple + complex_ if s)


# --------------------------------------------------------------------------- HTML
def test_TU_REQTRACK_0600_a_html(result, spec, tmp_path):
    path = generate_report(result, spec, tmp_path / "r.html")
    html = path.read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html            # autonome
    assert '<body class="designed">' in html
    assert ":root { --accent:#00539B; --font:'Calibri'" in html.replace('"', "'") or "--accent:#00539B" in html
    assert re.search(r"@page \{ size: 420mm 297mm; margin: 15mm; \}", html)    # A3 paysage, marges
    assert '<div class="page-header">Fiches — Mini</div>' in html
    assert '<div class="page-footer">' in html
    assert "<h1>Fiches</h1>" in html and "<dt>Auteur</dt><dd>Équipe</dd>" in html       # page de garde
    toc = re.search(r'<nav class="toc" data-path="body\[0\]">(.*?)</nav>', html).group(1)
    assert re.findall(r'class="l(\d)"', toc) == ["1", "2", "2", "1", "2"]              # profondeur 2
    assert '<h3 id="h3" data-path="body[1].children[1].children[1].children[0]"><span class="num">1.1.1</span> ' \
           'A_3_a : Gamma</h3>' in html
    assert '<dl class="fields" data-path="body[1].children[1].children[1].children[1]"><dt>Statut</dt>' \
           '<dd class="st-ko">Non testée</dd></dl>' in html
    assert '<div class="alert" data-path="body[1].children[1].children[1].children[3].children[0]">À corriger</div>' \
        in html
    assert '<div class="note" data-path="body[1].children[1].children[1].children[3].else[0]">Correct</div>' in html
    assert '<tr class="st-ok"><td>B_1_a</td><td>Un</td></tr>' in html                  # lignes colorées
    assert '<colgroup><col style="width:30.0%"><col></colgroup>' in html               # largeur relative
    assert 'table class="tstyle-bands"' in html
    assert '<div class="page-break" data-path="body[1].children[2]"></div>' in html
    assert '<section class="layout landscape" data-path="body[2]">' in html
    assert 'style="grid-template-columns:40fr 50fr"' in html and "<blockquote" in html
    assert re.search(r'<figure class="image" data-path="body\[3\]"><img src="data:image/png;base64,[^"]+" '
                     r'alt="Logo" style="width:30mm"><figcaption>Logo</figcaption>', html)
    assert '<div class="embedded" data-path="body[4]">' in html and "<td>DOWN → UP</td>" in html
    paths = set(re.findall(r'data-path="([^"]+)"', html))
    assert {"body[0]", "body[1].children[0]", "body[1].children[1].children[1].children[2]", "body[4]"} <= paths


# --------------------------------------------------------------------------- DOCX
def test_TU_REQTRACK_0600_a_docx(result, spec, tmp_path):
    import docx
    doc = docx.Document(str(generate_report(result, spec, tmp_path / "r.docx")))
    sections = doc.sections
    first = sections[0]
    assert (round(first.page_width.mm), round(first.page_height.mm)) == (420, 297)       # A3 paysage
    assert round(first.left_margin.mm) == round(first.top_margin.mm) == 15
    assert first.different_first_page_header_footer                                     # page de garde sans en-tête
    assert [p.text for p in first.header.paragraphs if p.text] == ["Fiches — Mini"]
    footer = _instr(first.footer._element)
    assert "PAGE" in footer and "NUMPAGES" in footer
    assert "TOC" in _instr(doc.element.body) and "updateFields" in doc.settings.element.xml
    styles = [(p.style.name, p.text) for p in doc.paragraphs if p.text]
    assert styles[0] == ("Title", "Fiches")
    assert ("Heading 1", "1 UP — UP") in styles and ("Heading 3", "1.1.1 A_3_a : Gamma") in styles
    assert ("Encadré alerte", "À corriger") in styles and ("Encadré note", "Correct") in styles
    assert ("Caption", "Aval") in styles and ("Caption", "Logo") in styles
    assert ("Heading 2", "2.1 Couverture") in styles
    assert doc.styles["Heading 1"].font.color.rgb == docx.shared.RGBColor(0x00, 0x53, 0x9B)
    assert doc.styles["Normal"].font.name == "Calibri"
    # fiche : tableau à deux colonnes, libellé ombré ; tableau aval : en-tête répété, bandes
    fiche = next(t for t in doc.tables if t.cell(0, 0).text == "Statut")
    assert len(fiche.columns) == 2 and fiche.cell(0, 1).text == "Non testée"
    assert fiche.cell(0, 0)._tc.find(f".//{W_NS}shd") is not None
    aval = next(t for t in doc.tables if t.cell(0, 0).text == "Id" and len(t.rows) == 6)
    assert [c.text for c in aval.rows[1].cells] == ["B_1_a", "Un"]
    assert aval.rows[0]._tr.find(f".//{W_NS}tblHeader") is not None
    look = aval._tbl.tblPr.find(f"{W_NS}tblLook")
    assert look.get(f"{W_NS}noHBand") == "0"
    # colonnes : tableau sans bordure à deux cellules
    columns = next(t for t in doc.tables if t.cell(0, 0).text == "Gauche")
    assert [c.text for c in columns.rows[0].cells] == ["Gauche", "Droite"]
    # image du bloc image, section en paysage pour le bloc « section »
    assert len(doc.inline_shapes) == 1
    assert all(s.orientation == 1 for s in sections)                                     # WD_ORIENT.LANDSCAPE


def test_TU_REQTRACK_0600_a_docx_portrait_sections(result, tmp_path):
    """Un bloc « section » en paysage dans un rapport portrait ouvre une section Word puis revient au portrait."""
    import docx
    spec = ReportSpec.from_dict({"name": "s", "title": "S", "page": {"cover": False, "table_style": "plain"}, "body": [
        {"type": "paragraph", "text": "avant"},
        {"type": "section", "orientation": "landscape", "children": [
            {"type": "table", "rows": {"over": "elements", "of": "UP"}, "columns": [{"label": "Id", "value": "{e.id}"}],
             "row_status": False}]},
        {"type": "paragraph", "text": "après"}]})
    doc = docx.Document(str(generate_report(result, spec, tmp_path / "s.docx")))
    assert [s.orientation for s in doc.sections] == [0, 1, 0]
    assert [p.text for p in doc.paragraphs if p.text] == ["avant", "après"]
    table = doc.tables[0]
    borders = table._tbl.tblPr.find(f"{W_NS}tblBorders")
    assert borders.find(f"{W_NS}insideV").get(f"{W_NS}val") == "nil"               # style sobre
    assert not doc.sections[0].header.paragraphs[0].text


# --------------------------------------------------------------------------- XLSX
def test_TU_REQTRACK_0600_a_xlsx(result, spec, tmp_path):
    import openpyxl
    wb = openpyxl.load_workbook(generate_report(result, spec, tmp_path / "r.xlsx"))
    assert wb.sheetnames == ["Rapport", "Aval", "Couverture"]
    for ws in wb.worksheets:
        setup = ws.page_setup
        assert (setup.orientation, setup.paperSize, setup.fitToWidth, setup.fitToHeight) == ("landscape", 8, 1, 0)
        assert ws.sheet_properties.pageSetUpPr.fitToPage
        assert ws.oddHeader.left.text == "Fiches — Mini" and ws.oddFooter.right.text == "Page &P/&N"
    rows = [[c for c in row if c is not None] for row in wb["Rapport"].iter_rows(values_only=True)]
    rows = [r for r in rows if r]
    assert rows[0] == ["Fiches"]
    assert ["Sommaire"] in rows and ["1.1.1 A_3_a : Gamma"] in rows and ["Statut", "Non testée"] in rows
    assert ["À corriger"] in rows and ["Gauche"] in rows and ["Droite"] in rows and ["[image : Logo]"] in rows
    assert ["Aval", "→ feuille « Aval »"] in rows and ["Couverture", "→ feuille « Couverture »"] in rows
    aval = [list(r) for r in wb["Aval"].iter_rows(values_only=True)]
    # un tableau répété dans une boucle : une seule feuille, chaque ligne précédée de son contexte (titre englobant)
    assert aval[0] == ["Contexte", "Id", "Titre"] and len(aval) == 9
    assert aval[1] == ["1.2.1 A_2_a : Beta", "B_2_a", "Deux"] and aval[4] == ["1.2.2 A_1_a : Alpha", "B_1_a", "Un"]
    assert wb["Aval"].freeze_panes == "A2"
    toc_entry, heading = [c for row in wb["Rapport"].iter_rows() for c in row if c.value == "1 UP — UP"]
    assert toc_entry.hyperlink is not None                                             # sommaire à liens internes
    assert heading.font.bold and heading.font.color.rgb.endswith("00539B")


# --------------------------------------------------------------------------- rapports à sections inchangés
def test_TU_REQTRACK_0600_a_sectioned_unchanged(result, tmp_path):
    import docx
    import openpyxl
    spec = ReportSpec.from_dict({"name": "c", "title": "Couverture", "sections": [{"kind": "coverage"}]})
    data = build_report(result, spec, now=NOW)
    assert data.blocks is None and data.page is None and data.template is None
    html = generate_report(result, spec, tmp_path / "c.html").read_text(encoding="utf-8")
    assert html == html_string(build_report(result, spec)).replace(
        re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", html_string(build_report(result, spec))).group(0),
        re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", html).group(0))
    assert 'class="designed"' not in html and "page-header" not in html and "--accent" not in html
    doc = docx.Document(str(generate_report(result, spec, tmp_path / "c.docx")))
    assert len(doc.sections) == 1 and not any(p.text for p in doc.sections[0].header.paragraphs)
    assert "TOC" not in _instr(doc.element.body)
    wb = openpyxl.load_workbook(generate_report(result, spec, tmp_path / "c.xlsx"))
    assert "Rapport" not in wb.sheetnames and wb.sheetnames[0] == "Synthèse"
