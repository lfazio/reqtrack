"""TU_REQTRACK_0620_a — modèle de document Word des rapports (SDD_REQTRACK_FR_0840_a, FR_0070_a, FR_0400_a,
FR_0420_a)."""
from __future__ import annotations

import hashlib
import io
import re
import zipfile

import pytest

docx = pytest.importorskip("docx")
pytest.importorskip("openpyxl")

from docx.enum.section import WD_SECTION  # noqa: E402
from docx.enum.style import WD_STYLE_TYPE  # noqa: E402
from docx.enum.text import WD_BREAK  # noqa: E402
from docx.oxml import parse_xml  # noqa: E402
from docx.oxml.ns import nsdecls, qn  # noqa: E402

from vtools import MINI_DOCS, MINI_LINKS, png_bytes  # noqa: E402

from reqtrack import cli  # noqa: E402
from reqtrack.core.project_io import save_project, validate_project  # noqa: E402
from reqtrack.errors import ProtectedPathError, ReportError  # noqa: E402
from reqtrack.i18n import tr  # noqa: E402
from reqtrack.reports import generate_report, preset  # noqa: E402
from reqtrack.reports.builders import report_title  # noqa: E402
from reqtrack.reports.doc_template import (TEMPLATE_MAINS, create_template, effective_template,  # noqa: E402
                                           load_template, open_document, style_for)
from reqtrack.reports.model import PageLayout, ReportSpec  # noqa: E402

VALUES = {"report.title": "Fiches", "report.author": "Équipe", "report.name": "fiches", "project.name": "Mini",
          "project.version": "1", "project.description": "", "date": "2026-12-08", "documents": "UP, DOWN"}
TEXTBOX = ('<w:r {}><w:pict><v:shape style="width:120pt;height:30pt"><v:textbox><w:txbxContent><w:p><w:r>'
           '<w:t>Date : {{date}}</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>')


def save(doc, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


def company_template(path):
    """Modèle « société » : page de garde (champs découpés, tableau, zone de texte, logo), saut de page
    en milieu de paragraphe, en-têtes et pieds de première page, de pages paires et par défaut."""
    doc = docx.Document()
    p = doc.add_paragraph(style="Title")
    first = p.add_run("{report.")
    first.bold = True
    p.add_run("title")
    p.add_run("}")
    doc.add_paragraph("Projet {project.name} — version {project.version}")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Auteur"
    table.cell(0, 1).text = "{report.author}"
    box = doc.add_paragraph()
    box._p.append(parse_xml(TEXTBOX.format(nsdecls("w") + ' xmlns:v="urn:schemas-microsoft-com:vml"')))
    doc.add_paragraph().add_run().add_picture(io.BytesIO(png_bytes(40, 20)))
    last = doc.add_paragraph("Référence {inconnu}")
    last.add_run().add_break(WD_BREAK.PAGE)
    last.add_run("Texte après le saut")
    doc.add_paragraph("Mode d'emploi du modèle, jamais repris")
    section = doc.sections[0]
    section.different_first_page_header_footer = True
    doc.settings.odd_and_even_pages_header_footer = True
    section.first_page_header.paragraphs[0].text = "Garde {report.name}"
    section.even_page_header.paragraphs[0].text = "Pair {project.version}"
    section.header.paragraphs[0].text = "En-tête {report.title}"
    section.footer.paragraphs[0].text = "Pied {date}"
    h2 = doc.styles["Heading 2"].element.get_or_add_rPr()
    for old in h2.findall(qn("w:color")):
        h2.remove(old)
    h2.append(parse_xml(f'<w:color {nsdecls("w")} w:val="auto" w:themeColor="accent2"/>'))
    note = doc.styles.add_style("Encadré note", WD_STYLE_TYPE.PARAGRAPH)
    note.base_style = doc.styles["Normal"]
    return save(doc, path)


@pytest.fixture
def result(analysed):
    return analysed(MINI_DOCS, MINI_LINKS)


# --------------------------------------------------------------------------- 1. lecture
def test_TU_REQTRACK_0620_a_read_docx_dotx_and_errors(tmp_path):
    path = company_template(tmp_path / "societe.docx")
    tpl = load_template(path)
    assert tpl.path == path and tpl.cover_size == 6 and tpl.cover_break and not tpl.cover_section
    assert tpl.fields == ["report.title", "project.name", "project.version", "report.author", "date", "inconnu",
                          "report.name"]                    # page de garde, zone de texte, en-têtes et pieds
    assert tpl.has_header and tpl.has_footer and tpl.has_logo
    dotx = tmp_path / "societe.dotx"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(dotx, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item)
            if item.filename == "[Content_Types].xml":
                data = data.replace(b"wordprocessingml.document.main+xml", b"wordprocessingml.template.main+xml")
                assert TEMPLATE_MAINS[0].encode() in data
            zout.writestr(item, data)
    with pytest.raises(ValueError):
        docx.Document(str(dotx))                                          # python-docx seul refuse le .dotx
    again = load_template(dotx)
    assert (again.cover_size, again.fields, again.styles.keys()) == (tpl.cover_size, tpl.fields, tpl.styles.keys())
    with pytest.raises(ReportError, match="absent.docx"):
        load_template(tmp_path / "absent.docx")
    (tmp_path / "faux.docx").write_text("pas un document Word", encoding="utf-8")
    with pytest.raises(ReportError, match="faux.docx"):
        load_template(tmp_path / "faux.docx")


# --------------------------------------------------------------------------- 2. page de garde
def _cover_texts(path):
    tpl = load_template(path)
    doc = open_document(tpl, VALUES)
    texts = [p.text for p in doc.paragraphs]
    return tpl, doc, texts


def test_TU_REQTRACK_0620_a_cover_delimitation(tmp_path):
    # saut de page en milieu de paragraphe : le texte qui le précède est gardé, la suite non
    _tpl, doc, texts = _cover_texts(company_template(tmp_path / "a.docx"))
    assert texts[0] == "Fiches" and "Référence {inconnu}" in texts[-1]
    assert not any("après le saut" in t or "Mode d'emploi" in t for t in texts)
    assert doc.element.body.xml.count('w:type="page"') == 1              # le saut de la page de garde
    # paragraphe pageBreakBefore, direct puis par son style
    for by_style in (False, True):
        d = docx.Document()
        d.add_paragraph("Garde {report.title}")
        d.add_paragraph("Suite de la garde")
        if by_style:
            chapter = d.styles.add_style("Chapitre", WD_STYLE_TYPE.PARAGRAPH)
            chapter.paragraph_format.page_break_before = True
            d.add_paragraph("Chapitre 1", style="Chapitre")
        else:
            d.add_paragraph("Chapitre 1").paragraph_format.page_break_before = True
        d.add_paragraph("Corps")
        tpl, doc, texts = _cover_texts(save(d, tmp_path / f"pbb{by_style}.docx"))
        assert tpl.cover_size == 2 and not tpl.cover_break and texts == ["Garde Fiches", "Suite de la garde"], by_style
    # saut de section : gardé (page de garde sans en-tête, en paysage…), pas de saut de page ajouté
    d = docx.Document()
    d.add_paragraph("Garde")
    d.add_section(WD_SECTION.NEW_PAGE)
    d.add_paragraph("Corps")
    tpl, doc, texts = _cover_texts(save(d, tmp_path / "section.docx"))
    assert tpl.cover_section and tpl.cover_size == 2 and "Corps" not in texts
    assert 'w:type="page"' not in doc.element.body.xml and len(doc.sections) == 2
    # aucune rupture : tout le corps ; corps vide : pas de page de garde, styles seuls
    d = docx.Document()
    d.add_paragraph("Seule page {project.name}")
    tpl, doc, texts = _cover_texts(save(d, tmp_path / "unique.docx"))
    assert tpl.cover_size == 1 and texts[0] == "Seule page Mini"
    d = docx.Document()
    for p in list(d.element.body.iterchildren(qn("w:p"))):
        d.element.body.remove(p)
    tpl = load_template(save(d, tmp_path / "vide.docx"))
    assert tpl.cover_size == 0 and tpl.styles and tr("template.cover_none") in tpl.summary()
    assert [p.text for p in open_document(tpl, VALUES).paragraphs] == []


# --------------------------------------------------------------------------- 3. champs
def test_TU_REQTRACK_0620_a_fields(tmp_path):
    warnings: list[str] = []
    tpl = load_template(company_template(tmp_path / "societe.docx"))
    doc = open_document(tpl, VALUES, warnings)
    title = doc.paragraphs[0]
    assert title.text == "Fiches" and title.runs[0].bold and title.runs[0].text == "Fiches"   # premier run gardé
    assert [r.text for r in title.runs[1:]] == ["", ""]
    assert doc.paragraphs[1].text == "Projet Mini — version 1"
    assert doc.tables[0].cell(0, 1).text == "Équipe"
    assert "Date : 2026-12-08" in "".join(t.text for t in doc.element.body.iter(qn("w:t")))   # zone de texte
    section = doc.sections[0]
    assert section.first_page_header.paragraphs[0].text == "Garde fiches"
    assert section.even_page_header.paragraphs[0].text == "Pair 1"
    assert section.header.paragraphs[0].text == "En-tête Fiches"
    assert section.footer.paragraphs[0].text == "Pied 2026-12-08"
    assert "Référence {inconnu}" in doc.paragraphs[-1].text                 # champ inconnu laissé
    assert warnings == [tr("report.warning.template_field", field="{inconnu}", path="societe.docx")]


# --------------------------------------------------------------------------- 4. styles, polices, couleurs
def test_TU_REQTRACK_0620_a_styles_fonts_colors(tmp_path):
    path = company_template(tmp_path / "societe.docx")
    tpl = load_template(path)
    plain = docx.Document(str(path))
    theme_xml = plain.part.part_related_by(
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme").blob.decode("utf-8")
    accent2 = re.search(r'<a:accent2>\s*<a:srgbClr val="([0-9A-Fa-f]{6})"', theme_xml).group(1).upper()
    minor = re.search(r'<a:minorFont>\s*<a:latin typeface="([^"]+)"', theme_xml).group(1)
    assert tpl.heading_colors[2] == f"#{accent2}"                           # couleur de thème résolue
    assert tpl.fonts["body"] == minor                                       # police de thème résolue
    assert tpl.accent == tpl.heading_colors[1] and tpl.font_size > 0
    assert "Encadré note" in tpl.style_names("paragraph") and "Table Grid" in tpl.style_names("table")
    assert style_for(tpl, PageLayout(), "heading", 1) == "Heading 1"
    assert style_for(tpl, PageLayout(), "note") == "Encadré note"
    assert style_for(tpl, PageLayout(), "alert") is None                    # repli : présentation REQTRACK
    assert style_for(tpl, PageLayout(styles={"note": "Quote"}), "note") == "Quote"
    assert style_for(tpl, PageLayout(styles={"note": "Absent"}), "note") == "Encadré note"
    assert style_for(tpl, PageLayout(styles={"table": "Normal"}), "table") == "Table Grid"   # nature incompatible
    # styles localisés : « Titre 1 » reconnu quand « Heading 1 » est absent
    d = docx.Document()
    d.styles["Heading 1"].element.find(qn("w:name")).set(qn("w:val"), "Titre 1")
    tpl_fr = load_template(save(d, tmp_path / "fr.docx"))
    assert style_for(tpl_fr, PageLayout(), "heading", 1) == "Titre 1"
    summary = tpl.summary()
    assert tpl.accent in summary and str(len(tpl.styles)) in summary


# --------------------------------------------------------------------------- 5. rendus et résolution
def test_TU_REQTRACK_0620_a_renders_with_template(result, tmp_path):
    import openpyxl
    path = company_template(result.project.base_dir / "modeles" / "societe.docx")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    result.project.settings["report_template"] = "modeles/societe.docx"
    designed = ReportSpec.from_dict({"name": "fiches", "title": "Fiches", "author": "Équipe", "page": {
        "styles": {"alert": "Encadré note"}}, "body": [
        {"type": "loop", "over": "elements", "of": "DOWN", "children": [
            {"type": "heading", "text": "{e.id}"},
            {"type": "paragraph", "style": "alert", "text": "alerte"},
            {"type": "table", "rows": {"over": "downstream", "of": "e"}, "columns": [{"value": "{a.id}"}]}]}]})
    warnings: list[str] = []
    out = generate_report(result, designed, tmp_path / "f.docx", warnings=warnings)
    doc = docx.Document(str(out))
    texts = [p.text for p in doc.paragraphs]
    assert texts[0] == "Fiches" and texts[1] == "Projet Mini — version 1"   # la page de garde ouvre le DOCX
    assert not any("Mode d'emploi" in t for t in texts)
    styled = [(p.style.name, p.text) for p in doc.paragraphs if p.text]
    assert ("Heading 1", "B_1_a") in styled and ("Encadré note", "alerte") in styled
    assert doc.sections[0].header.paragraphs[0].text == "En-tête Fiches"   # en-têtes et pieds du modèle
    assert doc.sections[0].footer.paragraphs[0].text.startswith("Pied 20")
    fills = re.findall(r'w:fill="([0-9A-Fa-f]{6})"', doc.element.body.xml)
    assert fills, "fonds de statut gardés"
    assert warnings and "{inconnu}" in warnings[0]
    # rapport type rendu avec le modèle du projet, dans les trois formats
    cover = generate_report(result, preset("synthese_couverture"), tmp_path / "s.docx")
    assert docx.Document(str(cover)).paragraphs[0].text == report_title(preset("synthese_couverture"))
    html = generate_report(result, designed, tmp_path / "f.html").read_text(encoding="utf-8")
    assert '<div class="cover">' in html and re.search(r'<img[^>]+src="data:image/png;base64,', html)
    assert "Projet Mini — version 1" in html and "--th:" in html
    wb = openpyxl.load_workbook(generate_report(result, designed, tmp_path / "f.xlsx"))
    assert wb.sheetnames[0] == "Page de garde"
    cover_rows = [c for row in wb.worksheets[0].iter_rows(values_only=True) for c in row if c]
    assert "Fiches" in cover_rows and "Équipe" in cover_rows
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest          # modèle jamais modifié


def test_TU_REQTRACK_0620_a_effective_template(result, tmp_path, mini_project_file, capsys):
    project = result.project
    base = project.base_dir
    spec = ReportSpec.from_dict({"name": "r", "body": []})
    assert effective_template(project, spec) is None
    project.settings["report_template"] = "modeles/projet.docx"
    assert effective_template(project, spec) == base / "modeles" / "projet.docx"
    spec.page = PageLayout(template="propre.docx")
    assert effective_template(project, spec) == base / "propre.docx"                 # rapport > projet
    assert effective_template(project, spec, "/tmp/option.docx").name == "option.docx"   # option > rapport
    assert effective_template(project, spec, "none") is None
    spec.page = PageLayout(template="none")
    assert effective_template(project, spec) is None
    assert effective_template(project, spec, "project") is None
    # ligne de commande : --template et --no-template
    tpl = company_template(mini_project_file.parent / "modele.docx")
    out = tmp_path / "c.docx"
    code = cli.main(["report", str(mini_project_file), "--preset", "synthese_couverture", "-o", str(out),
                     "--template", str(tpl)])
    assert code == 0 and docx.Document(str(out)).paragraphs[0].text == report_title(preset("synthese_couverture"))
    assert "{inconnu}" in capsys.readouterr().err
    code = cli.main(["report", str(mini_project_file), "--preset", "synthese_couverture", "-o", str(out),
                     "--no-template"])
    assert code == 0 and docx.Document(str(out)).paragraphs[0].style.name == "Title"
    assert not any(p.text.startswith("Projet ") for p in docx.Document(str(out)).paragraphs)
    code = cli.main(["report", str(mini_project_file), "--preset", "anomalies", "-o", str(out), "--template", "x",
                     "--no-template"])                                    # options exclusives : code 2
    assert code == 2 and "--no-template" in capsys.readouterr().err


# --------------------------------------------------------------------------- 6. création, garde, validation
def test_TU_REQTRACK_0620_a_starter_guard_and_validation(result, tmp_path):
    project = result.project
    path = create_template(project.base_dir / "modeles" / "depart.docx", project)
    tpl = load_template(path)
    assert {"report.title", "project.name", "project.version", "report.author", "date", "documents"} <= set(tpl.fields)
    assert tpl.cover_size and tpl.has_header and tpl.has_footer and tpl.accent == "#1F3864"
    assert {"Encadré note", "Encadré alerte"} <= set(tpl.style_names("paragraph"))
    assert {"Tableau REQTRACK", "Fiche"} <= set(tpl.style_names("table"))
    starter = docx.Document(str(path))
    assert starter.sections[0].different_first_page_header_footer
    assert any("Mode d'emploi" in p.text or "modèle" in p.text.lower() for p in starter.paragraphs[tpl.cover_size:])
    with pytest.raises(ProtectedPathError):
        create_template(project.base_dir / "UP.md", project)              # jamais sur un document
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    project.settings["report_template"] = "modeles/depart.docx"
    with pytest.raises(ProtectedPathError):
        generate_report(result, preset("anomalies"), path)                # sortie égale au modèle
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    # modèle absent : avertissement de validation, erreur explicite à la génération
    project.settings["report_template"] = "modeles/absent.docx"
    issues = [i for i in validate_project(project) if i.key_path == "settings.report_template"]
    assert [(i.severity, i.message) for i in issues] == [("warning", tr("val.template_missing",
                                                                        path="modeles/absent.docx"))]
    with pytest.raises(ReportError, match="absent.docx"):
        generate_report(result, preset("anomalies"), tmp_path / "a.docx")
    (project.base_dir / "modeles" / "faux.docx").write_bytes(b"PK pas un zip")
    project.settings["report_template"] = "modeles/faux.docx"
    assert [i.severity for i in validate_project(project) if i.key_path == "settings.report_template"] == ["warning"]
    save_project(project, tmp_path / "p.rqtk.yaml")
    assert "report_template: modeles/faux.docx" in (tmp_path / "p.rqtk.yaml").read_text(encoding="utf-8")
