"""TU_REQTRACK_0510_a : blocs d'un élément, plan d'un document et rapports enrichis
(SDD_REQTRACK_FR_0710_a, SDD_REQTRACK_FR_0730_a)."""
from __future__ import annotations

import base64
import pickle
import re

import pytest

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

from vtools import (MIXED_CELL_ICON, MIXED_CELL_IMAGE, MIXED_DIAGRAM, MIXED_ICON,  # noqa: E402
                    docx_sequence, mixed_project, read_xlsx, rich_images)

from reqtrack.core.model import Element, ImageRef, RichTable, TableCell   # noqa: E402
from reqtrack.core.richtext import (ImageBlock, TableBlock, TextBlock, cell_blocks, document_outline,  # noqa: E402
                                    element_blocks, flat_text, image_label, is_inline, strip_style_images,
                                    unavailable_label)
from reqtrack.reports import build_report, generate_report, preset        # noqa: E402
from reqtrack.reports.model import FlowElement, FlowHeading, ReportSpec, RichText  # noqa: E402


def _el(result, ident):
    return result.graph.element(("SPEC", ident))


def kinds(blocks):
    return [type(b).__name__[:-5] for b in blocks]


# --------------------------------------------------------------------------- 1. blocs et texte à plat
def test_TU_REQTRACK_0510_a_element_blocks(rich_result):
    e1 = _el(rich_result, "EX_0001")
    blocks = element_blocks(e1)
    assert kinds(blocks) == ["Text", "Table", "Text"]
    assert blocks[0].text == "[Exigence] EX_0001 : Seuils d'alarme\nLes seuils sont :"
    assert blocks[2].text == "[Justification] T"
    table = blocks[1].table
    assert [[(c.text, c.rowspan) for c in row] for row in table.rows] == [
        [("Grandeur", 1), ("Bas", 1), ("Haut", 1)], [("T et P", 2), ("10", 1), ("90", 1)], [("1", 1), ("5", 1)]]
    # l'étendue du tableau n'apparaît pas aussi en texte
    assert "Grandeur" not in "".join(b.text for b in blocks if isinstance(b, TextBlock))
    e2 = _el(rich_result, "EX_0002")
    assert kinds(element_blocks(e2)) == ["Text", "Image", "Image", "Image", "Text"]
    assert [b.image.alt for b in element_blocks(e2) if isinstance(b, ImageBlock)] == \
        ["schéma PNG", "photo JPEG", "schéma EMF"]
    # tableau dont chaque ligne est une exigence : en-tête et sa ligne seulement
    (only,) = element_blocks(_el(rich_result, "EX_0004"))
    assert isinstance(only, TableBlock) and only.table.header_rows == 1 and len(only.table.rows) == 2
    # élément sans contenu riche : son texte, un seul bloc
    simple = _el(rich_result, "EX_0005")
    assert not simple.rich and element_blocks(simple) == [TextBlock(simple.text)]
    assert element_blocks(Element("D", "X", "", "", None, 0, 0)) == []


def test_TU_REQTRACK_0510_a_flat_text(rich_result):
    e2 = _el(rich_result, "EX_0002")
    assert flat_text(e2) == ("[Exigence] EX_0002 : Schéma de principe\nVoir les schémas :\n"
                             "[image : schéma PNG]\n[image : photo JPEG]\n[image : schéma EMF]\n[Justification] D")
    e4 = _el(rich_result, "EX_0004")
    assert flat_text(e4).startswith(e4.text) and flat_text(e4).endswith("\n[image : icône]")
    simple = _el(rich_result, "EX_0005")
    assert flat_text(simple) == simple.text
    emf = ImageRef(0, "a" * 64, "image/x-emf", name="image3.emf")
    assert image_label(emf) == "[image : image3.emf]"
    assert unavailable_label(emf) == "[image non affichable : image3.emf (EMF)]"
    # image placée au milieu d'une ligne : son libellé reste dans la ligne
    mid = Element("D", "X", "", "avant après", None, 0, 11, images=[ImageRef(6, "b" * 64, alt="i")])
    assert flat_text(mid) == "avant [image : i]après"
    cell = RichTable(0, 5, ((TableCell("a", images=(ImageRef(0, "c" * 64, alt="c"),)),),), ((0, 5),))
    assert Element("D", "Y", "", "a", None, 0, 1, tables=[cell]).image_refs()[0].alt == "c"


def shape(blocks):
    """Blocs lisibles : texte en morceaux (image en ligne par son texte de remplacement), tableau
    en cellules (chacune par ses blocs), image seule par son texte de remplacement."""
    out = []
    for b in blocks:
        if isinstance(b, TextBlock):
            out.append(("text", [r if isinstance(r, str) else ("img", r.alt) for r in b.runs()]))
        elif isinstance(b, ImageBlock):
            out.append(("image", b.image.alt))
        else:
            out.append(("table", [[shape(cell_blocks(c)) for c in row] for row in b.table.rows]))
    return out


MIXED_SHAPE = [
    ("text", ["[Exigence] EX-001 : Pilotage des pompes\nLe système pilote les pompes selon les modes suivants :"]),
    ("table", [[[("text", ["Mode"])], [("text", ["Comportement"])]],
               [[("text", ["Auto"])], [("text", ["Régulation sur consigne"])]],
               [[("text", ["Manuel"])], [("text", ["Commande opérateur"])]]]),
    ("text", ["Le passage d'un mode à l'autre suit le diagramme :"]),
    ("image", MIXED_DIAGRAM),
    ("text", ["Le voyant ", ("img", MIXED_ICON), " signale un défaut de la pompe.\nSeuils de déclenchement par pompe :"]),
    ("table", [[[("text", ["Pompe"])], [("text", ["Seuil"])], [("text", ["Repère"])]],
               [[("text", ["P1"])], [("text", ["Seuil haut"]), ("image", MIXED_CELL_IMAGE), ("text", ["4 bar"])],
                [("text", ["Repère ", ("img", MIXED_CELL_ICON), " sur le synoptique"])]]]),
    ("text", ["En cas de perte de communication, la pompe passe en repli."]),
]


@pytest.fixture
def mixed_result(tmp_path):
    pytest.importorskip("PIL")
    from reqtrack.core.analysis import analyse
    from reqtrack.core.project_io import load_project
    return analyse(load_project(mixed_project(tmp_path / "mixte")), use_cache=False)


def test_TU_REQTRACK_0510_a_interleaved_blocks(mixed_result, tmp_path):
    e = _el(mixed_result, "EX-001")
    assert shape(element_blocks(e)) == MIXED_SHAPE
    assert not _el(mixed_result, "EX-002").rich
    # texte à plat : image seule sur sa ligne, image en ligne dans sa phrase
    flat = flat_text(e)
    assert (f"suit le diagramme :\n[image : {MIXED_DIAGRAM}]\nLe voyant [image : {MIXED_ICON}] "
            "signale un défaut de la pompe.\n") in flat
    assert flat.endswith(f"[image : {MIXED_CELL_IMAGE}]\n[image : {MIXED_CELL_ICON}]")
    # image seule ou en ligne, préfixe de style ignoré
    assert is_inline("a\nb x\n", 3) and not is_inline("a\n\nb", 2) and not is_inline("[[Normal]] \nb", 11)
    # préfixes de style retirés : positions des images recalées
    assert strip_style_images("[[N]] ab\n[[N]] cd", [ImageRef(16, "a" * 64)]) == \
        ("ab\ncd", (ImageRef(4, "a" * 64),))
    assert strip_style_images("ab", [ImageRef(1, "a" * 64)]) == ("ab", (ImageRef(1, "a" * 64),))
    from reqtrack import extractors
    from reqtrack.core.capture import capture
    from reqtrack.core.model import DocType
    dt = DocType.from_dict("STYLE", {"role": "requirement", "extractor": "docx",
                                     "extractor_options": {"style_prefix": True},
                                     "element": {"start": r"^\[\[Normal\]\] \[Exigence\]\s+(?P<id>EX-\d{3})\s*:\s*(?P<title>.+)$"}},
                           "doc_types.STYLE")
    path = mixed_result.project.base_dir / "mixte.docx"
    styled = capture(extractors.extract(path, dt.extractor_options, dt.extractor), "SPEC", dt)[0]
    assert "[[Normal]] Le voyant " in styled.text
    assert shape(element_blocks(styled)) != MIXED_SHAPE
    assert shape(element_blocks(styled, plain_style=True)) == MIXED_SHAPE


def test_TU_REQTRACK_0510_a_interleaved_reports(mixed_result, tmp_path):
    for fmt in ("html", "docx", "xlsx"):
        generate_report(mixed_result, preset("presentation_documents"), tmp_path / f"p.{fmt}")
    html = (tmp_path / "p.html").read_text(encoding="utf-8")
    # ordre du document ; pictogramme dans sa phrase, image de cellule entre les textes de la cellule
    marks = ["selon les modes suivants", "<table class=\"rich\">", "Régulation sur consigne", "suit le diagramme",
             f'alt="{MIXED_DIAGRAM}"', "Le voyant", f'alt="{MIXED_ICON}"', "signale un défaut", "Seuil haut",
             f'alt="{MIXED_CELL_IMAGE}"', "4 bar", "Repère ", f'alt="{MIXED_CELL_ICON}"', "sur le synoptique",
             "perte de communication"]
    positions = [html.index(m) for m in marks]
    assert positions == sorted(positions)
    assert re.search(r'<div class="rich-text">Le voyant <img class="inline"[^>]*alt="voyant rouge"[^>]*>'
                     r' signale un défaut', html)
    assert re.search(r'<td>Repère <img class="inline"[^>]*> sur le synoptique</td>', html)
    assert re.search(r'<td>Seuil haut<img class="rich"[^>]*alt="courbe de seuil"[^>]*>4 bar</td>', html)
    # DOCX : paragraphes, tableaux et images dans l'ordre ; pictogramme dans le paragraphe de sa phrase
    seq = [item for item in docx_sequence(tmp_path / "p.docx")]
    start = next(i for i, item in enumerate(seq) if item[0] == "p" and "selon les modes" in item[1])
    body = seq[start:start + 7]
    assert [item[0] for item in body] == ["p", "table", "p", "p", "p", "table", "p"], body
    assert body[2][1] == "Le passage d'un mode à l'autre suit le diagramme :"
    assert body[3] == ("p", "", 1)                                   # schéma seul dans son paragraphe
    assert body[4] == ("p", "Le voyant  signale un défaut de la pompe.\nSeuils de déclenchement par pompe :", 1)
    assert body[6] == ("p", "En cas de perte de communication, la pompe passe en repli.", 0)
    cells = body[5][1][1]
    assert cells[1] == [("Seuil haut", 0), ("", 1), ("4 bar", 0)]
    assert cells[2] == [("Repère  sur le synoptique", 1)]
    # XLSX : texte à plat
    wb = read_xlsx(tmp_path / "p.xlsx")["wb"]
    values = [str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value]
    assert any(f"Le voyant [image : {MIXED_ICON}] signale" in v for v in values)


# --------------------------------------------------------------------------- 2. plan d'un document
def outline_lines(result, alias):
    return [(n.kind, n.label, depth) for n, depth in _walk(document_outline(result, alias), 0)]


def _walk(node, depth):
    yield node, depth
    for child in node.children:
        yield from _walk(child, depth + 1)


def test_TU_REQTRACK_0510_a_document_outline(rich_result):
    assert outline_lines(rich_result, "SPEC") == [
        ("document", "SPEC — spec.docx", 0),
        ("heading", "1 Exigences", 1),
        ("heading", "1.1 Seuils", 2),
        ("element", "EX_0001 : Seuils d'alarme", 3),
        ("heading", "1.2 Schémas", 2),
        ("element", "EX_0002 : Schéma de principe", 3),
        ("heading", "2 Tableau d'exigences", 1),
        ("element", "EX_0003 : Ligne 1", 2),
        ("element", "EX_0004 : Ligne 2", 2),
        ("heading", "3 Divers", 1),
        ("element", "EX_0005 : Exigence simple", 2),
        # titre porté par la ligne de début de l'élément : l'élément prend sa place et son niveau
        ("element", "EX_0006 : Exigence portée par un titre", 2),
    ]
    root = document_outline(rich_result, "SPEC")
    carried = next(n for n in root.walk() if n.element is not None and n.element.id == "EX_0006")
    assert carried.level == 2 and carried.heading.level == 2
    assert [e.id for e in root.elements()] == [f"EX_000{i}" for i in range(1, 7)]
    # document modificateur : ses blocs, sous ses titres
    assert outline_lines(rich_result, "RT") == [
        ("document", "RT — rapport.md", 0), ("heading", "Rapport d'essais", 1),
        ("element", "TS_0001", 2), ("element", "TS_0002", 2)]
    # titres absents (ancien résultat) : éléments sous la racine
    no_headings = type("R", (), {"project": rich_result.project, "graph": rich_result.graph, "doc_headings": {}})()
    assert [kind for kind, _, depth in outline_lines(no_headings, "PT")] == ["document", "element", "element"]


# --------------------------------------------------------------------------- 3. rapports enrichis
def report_spec(fmt: str) -> ReportSpec:
    return ReportSpec.from_dict({"name": "riche", "title": "Contenu riche", "format": fmt, "sections": [
        {"kind": "elements", "documents": ["SPEC"], "columns": ["id", "text"]},
        {"kind": "document", "documents": ["SPEC"]}]})


def test_TU_REQTRACK_0510_a_report_model(rich_result):
    data = build_report(rich_result, report_spec("html"))
    elements, document = data.sections
    texts = {row[0]: row[1] for row in elements.tables[0].rows}
    assert isinstance(texts["EX_0002"], RichText) and str(texts["EX_0002"]) == flat_text(_el(rich_result, "EX_0002"))
    assert type(texts["EX_0005"]) is str and texts["EX_0005"] == _el(rich_result, "EX_0005").text.strip()
    clone = pickle.loads(pickle.dumps(texts["EX_0001"]))
    assert isinstance(clone, RichText) and clone == texts["EX_0001"] and len(clone.blocks) == 3
    flow = document.flow
    assert [(type(i).__name__, getattr(i, "level", None)) for i in flow[:4]] == [
        ("FlowHeading", 0), ("FlowHeading", 1), ("FlowHeading", 2), ("FlowElement", None)]
    assert flow[0].text == "SPEC — spec.docx : Spécification Word"
    first = flow[3]
    assert first.element_id == "EX_0001" and ("justification", "T") in first.details and first.status == "ok"
    assert sum(isinstance(i, FlowElement) for i in flow) == 6
    assert [i.text for i in flow if isinstance(i, FlowHeading)][1:] == [
        "1 Exigences", "1.1 Seuils", "1.2 Schémas", "2 Tableau d'exigences", "3 Divers"]
    bare = build_report(rich_result, ReportSpec.from_dict({"name": "n", "sections": [
        {"kind": "document", "documents": ["SPEC"], "options": {"attributes": False, "status": "non"}}]}))
    assert all(not i.details and i.status is None for i in bare.sections[0].flow if isinstance(i, FlowElement))
    filtered = build_report(rich_result, ReportSpec.from_dict({"name": "f", "sections": [
        {"kind": "document", "documents": ["SPEC"], "filters": {"id_regex": "EX_0001"}}]}))
    assert [i.element_id for i in filtered.sections[0].flow if isinstance(i, FlowElement)] == ["EX_0001"]
    preset_data = build_report(rich_result, preset("presentation_documents"))
    assert [s.kind for s in preset_data.sections] == ["document"]
    assert [i.text for i in preset_data.sections[0].flow if isinstance(i, FlowHeading) and i.level == 0] == [
        "SPEC — spec.docx : Spécification Word", "PT — plan.md", "RT — rapport.md"]


def test_TU_REQTRACK_0510_a_html(rich_result, tmp_path):
    text = generate_report(rich_result, report_spec("html"), tmp_path / "r.html").read_text(encoding="utf-8")
    images = rich_images()
    png = base64.b64encode(images["png"]).decode("ascii")
    jpeg = base64.b64encode(images["jpeg"]).decode("ascii")
    assert f"data:image/png;base64,{png}" in text and f"data:image/jpeg;base64,{jpeg}" in text
    assert text.count('<table class="rich">') == 2 * 3                   # EX_0001, EX_0003, EX_0004 × 2 sections
    assert '<td rowspan="2">T et P</td>' in text and "<th>Grandeur</th>" in text
    assert "[image non affichable : " in text and "(EMF)]" in text
    assert re.search(r'<h4 class="flow-h1">1 Exigences</h4>', text) and '<h5 class="flow-h2">1.1 Seuils</h5>' in text
    assert 'class="flow-el st-ok"' in text and 'class="flow-el st-ko"' in text
    assert "[image : schéma PNG]" not in text                           # images intégrées, pas mentionnées


def test_TU_REQTRACK_0510_a_docx(rich_result, tmp_path):
    import docx
    doc = docx.Document(str(generate_report(rich_result, report_spec("docx"), tmp_path / "r.docx")))
    elements_table = doc.tables[1]
    by_id = {row.cells[0].text: row.cells[1] for row in elements_table.rows[1:]}
    nested = by_id["EX_0001"].tables
    assert len(nested) == 1 and nested[0].cell(0, 0).text == "Grandeur" and len(nested[0].rows) == 3
    assert nested[0].cell(1, 0).text == nested[0].cell(2, 0).text == "T et P"   # fusion verticale
    assert "[image non affichable : " in by_id["EX_0002"].text and not by_id["EX_0005"].tables
    # images : PNG et JPEG d'EX_0002, icône d'EX_0004, dans chacune des deux sections
    assert len(doc.inline_shapes) == 2 * 3
    # présentation : styles de titre, tableaux des éléments au premier niveau
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert "1.1 Seuils" in headings and "SPEC — spec.docx : Spécification Word" in headings
    assert len(doc.tables) == 1 + 1 + 3                                  # en-tête, éléments, 3 tableaux d'éléments


def test_TU_REQTRACK_0510_a_xlsx(rich_result, tmp_path):
    import openpyxl
    wb = openpyxl.load_workbook(generate_report(rich_result, report_spec("xlsx"), tmp_path / "r.xlsx"))
    sheets = wb.worksheets[1:]
    texts = {row[0].value: row[1].value for row in sheets[0].iter_rows(min_row=2)}
    assert texts["EX_0002"] == flat_text(_el(rich_result, "EX_0002"))
    assert "[image : photo JPEG]" in texts["EX_0002"] and texts["EX_0004"].endswith("[image : icône]")
    assert texts["EX_0005"] == _el(rich_result, "EX_0005").text
    header, *flow_rows = list(sheets[1].iter_rows(values_only=True))
    assert list(header) == ["Niveau", "Identifiant", "Titre", "Texte", "Détails"]
    assert len(flow_rows) == 1 + 5 + 6                                   # document, titres, éléments
    assert [(r[0], r[2]) for r in flow_rows[:3]] == [("0", "SPEC — spec.docx : Spécification Word"),
                                                     ("1", "1 Exigences"), ("2", "1.1 Seuils")]
    rows = {r[1]: r for r in flow_rows if r[1]}
    assert list(rows) == [f"EX_000{i}" for i in range(1, 7)]
    assert rows["EX_0002"][3] == texts["EX_0002"] and "[image : schéma EMF]" in rows["EX_0002"][3]
    assert rows["EX_0001"][4].startswith("justification : T\n") and rows["EX_0001"][0] is None


def test_TU_REQTRACK_0510_a_plain_reports_unchanged(rich_result, tmp_path):
    """Sans contenu riche, la colonne texte reste une chaîne, et le rendu ne contient aucun tableau riche."""
    spec = ReportSpec.from_dict({"name": "p", "sections": [
        {"kind": "elements", "documents": ["PT"], "columns": ["id", "text"]}]})
    data = build_report(rich_result, spec)
    assert all(type(row[1]) is str for row in data.sections[0].tables[0].rows)
    html = generate_report(rich_result, spec, tmp_path / "p.html").read_text(encoding="utf-8")
    assert 'class="rich' not in html.split("</style>", 1)[1]
