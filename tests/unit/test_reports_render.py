"""TU_REQTRACK_0320_a — rendus HTML, DOCX, XLSX et génération de rapport."""
import re
import zipfile

import pytest

from reqtrack import guard
from reqtrack.errors import ProtectedPathError, ReportError
from reqtrack.reports import RENDERERS, ReportSpec, SectionSpec, generate_report, output_path, register_renderer
from reqtrack.reports.builders import build_report
from reqtrack.reports.html_render import html_string, render_html
from reqtrack.reports.model import ReportData, Section, Table
from reqtrack.reports.xlsx_render import sheet_name

LONG = "Tableau : [titre] très long / avec * caractères ? interdits"


@pytest.fixture
def data(logo_png):
    special = Table(["Id", "Texte"], [["A<1>", 'x & "y" <script>alert(1)</script>'], ["A2", "=SOMME(A1)"],
                                      ["A3", "contrôle\x07ici"], ["A4", "ligne 1\nligne 2"]],
                    ["ok", "ko", "warn", None], title=LONG)
    twin = Table(["Id"], [["B1"]], ["ok"], title=LONG)
    return ReportData(
        {"title": "Rapport <d'essai>", "author": "Équipe", "date": "2026-12-08 10:30", "project": "P",
         "version": "1.0", "logo": str(logo_png)},
        [Section("Première & section", "elements", ["Paragraphe <b>brut</b>."], [special, twin]),
         Section("Matrice", "matrix", [], [Table(["Amont", "B_1"], [["A_1", "X"]], ["ok"])], landscape=True),
         Section("Fin", "issues", ["Aucun élément."], [])])


def test_TU_REQTRACK_0320_a_html(data, tmp_path):
    text = html_string(data)
    assert text.startswith("<!DOCTYPE html>") and '<meta charset="utf-8">' in text
    assert not re.search(r"https?://|<link|<script|src=\"(?!data:)", text)
    assert "<style>" in text and 'src="data:image/png;base64,' in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text and "x &amp; &quot;y&quot;" in text
    assert "Rapport &lt;d&#x27;essai&gt;" in text and "Paragraphe &lt;b&gt;brut&lt;/b&gt;." in text
    for i in (1, 2, 3):
        assert f'href="#s{i}"' in text and f'id="s{i}"' in text
    assert [m for m in re.findall(r'<tr class="(st-\w+)">', text)][:4] == ["st-ok", "st-ko", "st-warn", "st-none"]
    assert 'class="section-matrix landscape"' in text
    path = render_html(data, tmp_path / "r.html")
    assert path.read_text(encoding="utf-8") == text
    single = html_string(ReportData({"title": "T"}, [Section("Seule", "x")]))
    assert "Sommaire" not in single and "<img" not in single


def test_TU_REQTRACK_0320_a_docx(data, tmp_path):
    docx = pytest.importorskip("docx")
    from docx.enum.section import WD_ORIENT
    path = RENDERERS["docx"](data, tmp_path / "r.docx")
    doc = docx.Document(str(path))
    paragraphs = [(p.style.name, p.text) for p in doc.paragraphs if p.text]
    assert paragraphs[0] == ("Title", "Rapport <d'essai>")
    assert [t for s, t in paragraphs if s == "Heading 1"] == ["Première & section", "Matrice", "Fin"]
    assert [t for s, t in paragraphs if s == "Heading 2"] == [LONG, LONG]
    assert doc.inline_shapes and len(doc.inline_shapes) == 1        # logo
    meta, special = doc.tables[0], doc.tables[1]
    assert [c.text for c in meta.columns[0].cells] == ["Auteur", "Date de génération", "Projet", "Version"]
    assert special.style.name == "Table Grid" and special.rows[0].cells[0].paragraphs[0].runs[0].bold
    assert special.rows[2].cells[1].text == "=SOMME(A1)"
    xml = special._tbl.xml
    for fill in ("D9D9D9", "C6EFCE", "FFC7CE", "FFEB9C"):
        assert f'w:fill="{fill}"' in xml
    assert [s.orientation for s in doc.sections] == [WD_ORIENT.PORTRAIT, WD_ORIENT.LANDSCAPE, WD_ORIENT.PORTRAIT]
    assert doc.sections[1].page_width > doc.sections[1].page_height


def test_TU_REQTRACK_0320_a_xlsx(data, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    path = RENDERERS["xlsx"](data, tmp_path / "r.xlsx")
    wb = openpyxl.load_workbook(path)
    names = wb.sheetnames
    assert names[0] == "Synthèse" and len(names) == 4 and len({n.casefold() for n in names}) == 4
    assert all(len(n) <= 31 and not re.search(r"[\[\]:*?/\\]", n) for n in names)
    ws = wb[names[1]]
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:B5"
    assert [c.value for c in ws[1]] == ["Id", "Texte"] and ws["A1"].font.bold
    assert ws["B3"].value == "=SOMME(A1)" and ws["B3"].data_type == "s"
    assert ws["B4"].value == "contrôleici"
    assert [ws[f"A{r}"].fill.start_color.rgb[-6:] for r in (2, 3, 4)] == ["C6EFCE", "FFC7CE", "FFEB9C"]
    assert ws["A5"].fill.fill_type is None
    with zipfile.ZipFile(path) as z:
        sheets = [n for n in z.namelist() if n.startswith("xl/worksheets/sheet")]
        assert not any("<f>" in z.read(n).decode("utf-8") for n in sheets)
        assert any(n.startswith("xl/media/") for n in z.namelist())   # logo (Pillow disponible)
    summary = wb["Synthèse"]
    values = [c.value for c in summary["A"] if c.value]
    assert values[:2] == ["Rapport <d'essai>", "Auteur"] and "Première & section" in values
    links = [c.hyperlink.location for c in summary["B"] if c.hyperlink]
    assert links == [f"'{n}'!A1" for n in names[1:]]


def test_TU_REQTRACK_0320_a_sheet_names():
    used: set[str] = set()
    assert sheet_name("a/b:c", used) == "a_b_c"
    assert sheet_name("A/B:C", used) == "A_B_C (2)"
    assert sheet_name("", used) == "Feuille"
    long = sheet_name("x" * 40, used)
    assert long == "x" * 31 and sheet_name("x" * 40, used) == "x" * 27 + " (2)"


def test_TU_REQTRACK_0320_a_generate(analysed, tmp_path):
    result = analysed({"UP": ("REQ", "[R] A_1_a : a\n"), "DOWN": ("REQ", "[R] B_1_a : b\n[S] A_1_a\n")},
                      [("DOWN", "UP", "couvre")])
    spec = ReportSpec("r", sections=[SectionSpec("coverage")])
    assert generate_report(result, spec, tmp_path / "x.docx").read_bytes()[:2] == b"PK"
    assert output_path(result, spec, tmp_path / "x.xlsx")[1] == "xlsx"
    produced = generate_report(result, spec, tmp_path / "sans_extension")
    assert produced.name == "sans_extension.html" and produced.read_text(encoding="utf-8").startswith("<!DOCTYPE")
    forced = ReportSpec("r", format="xlsx", output="build/out", sections=spec.sections)
    target, fmt = output_path(result, forced)
    assert fmt == "xlsx" and target == result.project.base_dir / "build" / "out.xlsx"
    assert generate_report(result, forced).is_file()
    with pytest.raises(ReportError, match="aucun fichier de sortie"):
        generate_report(result, spec)
    with pytest.raises(ReportError, match="« pdf »"):
        generate_report(result, ReportSpec("r", format="pdf"), tmp_path / "r.pdf")
    # rendu enregistré par une extension
    seen = []
    register_renderer("txt", lambda d, p: seen.append(d) or p, (".txt",))
    try:
        assert generate_report(result, spec, tmp_path / "r.txt") == tmp_path / "r.txt"
        assert seen[0].sections == build_report(result, spec).sections
        assert seen[0].sections[0].tables[0].rows == [["DOWN → UP", "couvre", "1", "1", "0", "100.0"]]
    finally:
        RENDERERS.pop("txt")
        from reqtrack.reports import EXTENSIONS
        EXTENSIONS.pop(".txt")
    # jamais d'écriture sur un document déclaré
    doc = result.project.resolve_path(result.project.documents[0])
    before = doc.read_bytes()
    guard.clear()
    with pytest.raises(ProtectedPathError):
        generate_report(result, ReportSpec("r", format="html", sections=spec.sections), doc)
    assert doc.read_bytes() == before
