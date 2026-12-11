"""TU_REQTRACK_0500_a : tableaux et images DOCX, rattachement aux éléments, cache et impact
(SDD_REQTRACK_FR_0680_a, SDD_REQTRACK_FR_0690_a, SDD_REQTRACK_FR_0700_a, SDD_REQTRACK_FR_0010_a,
SDD_REQTRACK_FR_0040_a)."""
from __future__ import annotations

import copy

import pytest

docx = pytest.importorskip("docx")
pytest.importorskip("PIL")

from docx.oxml import parse_xml                                       # noqa: E402
from docx.oxml.ns import nsdecls, qn                                  # noqa: E402
from vtools import add_docx_image, mark_header_rows, png_bytes        # noqa: E402

from reqtrack import extractors                                       # noqa: E402
from reqtrack.core.cache import CaptureCache                          # noqa: E402
from reqtrack.core.capture import capture, capture_document, slice_source  # noqa: E402
from reqtrack.core.impact import element_record                       # noqa: E402
from reqtrack.core.model import (DocType, Element, ElementRule, ImageRef, RegexSpec, RichTable,  # noqa: E402
                                 TableCell, TextBuilder)
from reqtrack.core.richtext import ImageStore                         # noqa: E402

START = r"^\[Exigence\]\s+(?P<id>EX_\d{4})\s*:\s*(?P<title>.+)$"
PNG_A = png_bytes(30, 15)
PNG_B = png_bytes(96, 48, (30, 90, 200))


def doc_type(**kw) -> DocType:
    rule = ElementRule(RegexSpec(START), kw.pop("end", None), kw.pop("stop_at_heading", False))
    return DocType("EX", rule, **kw)


def grid_table(doc, rows, header=0):
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            table.cell(i, j).text = value
    mark_header_rows(table, header)
    return table


def flat_reference(path) -> str:
    """Texte attendu : chaque paragraphe du corps et chaque cellule, une fois, dans l'ordre."""
    lines: list[str] = []

    def blocks(container):
        for child in container.iterchildren():
            if child.tag == qn("w:p"):
                lines.append("".join(t.text or "" for t in child.iter(qn("w:t"))))
            elif child.tag == qn("w:tbl"):
                for tr in child.iterchildren(qn("w:tr")):
                    for tc in tr.iterchildren(qn("w:tc")):
                        pr = tc.find(qn("w:tcPr"))
                        vm = pr.find(qn("w:vMerge")) if pr is not None else None
                        if vm is not None and vm.get(qn("w:val")) in (None, "continue"):
                            continue
                        blocks(tc)
    blocks(docx.Document(str(path)).element.body)
    return "".join(line + "\n" for line in lines)


# --------------------------------------------------------------------------- 1-2. extraction
@pytest.fixture
def sample(tmp_path):
    d = docx.Document()
    d.add_paragraph("Avant")
    t = grid_table(d, [["Grandeur", "Bas", "Haut"], ["T", "10", "90"], ["P", "1", "5"]], header=1)
    t.cell(0, 1).merge(t.cell(0, 2)).text = "Seuils"           # fusion horizontale (gridSpan)
    t.cell(1, 0).merge(t.cell(2, 0)).text = "TP"               # fusion verticale (vMerge)
    add_docx_image(t.cell(1, 1).add_paragraph(), PNG_A, "pictogramme")
    outer = d.add_table(rows=1, cols=1)
    outer.cell(0, 0).text = "externe"
    inner = outer.cell(0, 0).add_table(rows=1, cols=2)
    inner.cell(0, 0).text, inner.cell(0, 1).text = "i1", "i2"
    add_docx_image(d.add_paragraph("Image : "), PNG_B, "schéma", 2.54)
    path = tmp_path / "sample.docx"
    d.save(path)
    return path


def test_TU_REQTRACK_0500_a_text_unchanged(sample):
    before = sample.read_bytes()
    rich = extractors.extract(sample)
    plain = extractors.extract(sample, {"images": False})
    assert rich.text == plain.text == flat_reference(sample)
    assert rich.text == "Avant\nGrandeur\nSeuils\nTP\n10\n\n90\n1\n5\nexterne\ni1\ni2\n\nImage : \n"
    assert plain.images == [] and plain.image_data == {} and len(plain.tables) == 2
    assert all(c.images == () for t in plain.tables for row in t.rows for c in row)
    assert sample.read_bytes() == before


def test_TU_REQTRACK_0500_a_table_structure(sample):
    source = extractors.extract(sample)
    seuils, nested = source.tables
    assert (seuils.start, seuils.end) == (source.text.index("Grandeur"), source.text.index("externe"))
    assert seuils.header_rows == 1 and seuils.columns == 3 and len(seuils.rows) == 3
    assert [[(c.text, c.colspan, c.rowspan) for c in row] for row in seuils.rows] == [
        [("Grandeur", 1, 1), ("Seuils", 2, 1)],
        [("TP", 1, 2), ("10\n", 1, 1), ("90", 1, 1)],
        [("1", 1, 1), ("5", 1, 1)]]
    assert seuils.grid_columns() == [[0, 1], [0, 1, 2], [1, 2]]
    assert [source.text[a:b] for a, b in seuils.row_spans] == ["Grandeur\nSeuils\n", "TP\n10\n\n90\n", "1\n5\n"]
    # un tableau imbriqué reste du texte dans sa cellule
    assert [[c.text for c in row] for row in nested.rows] == [["externe\ni1\ni2\n"]]
    # image de cellule : position relative au texte de la cellule, contenu gardé
    (cell_image,) = seuils.rows[1][1].images
    assert cell_image.offset == 3 and cell_image.alt == "pictogramme" and cell_image.content_type == "image/png"
    assert (cell_image.width, cell_image.height) == (76, 38)          # 2 cm à 96 ppp
    assert source.image_data[cell_image.sha256] == PNG_A
    # image hors tableau
    (image,) = source.images
    assert image.offset == source.text.index("Image : ") + len("Image : ")
    assert (image.width, image.height, image.alt, image.format) == (96, 48, "schéma", "PNG")
    assert image.displayable and image.extension == ".png" and image.label == "schéma"
    assert source.image_data[image.sha256] == PNG_B


def _vml_run(rid: str) -> str:
    return (f'<w:r {nsdecls("w", "r")} xmlns:v="urn:schemas-microsoft-com:vml" '
            f'xmlns:o="urn:schemas-microsoft-com:office:office"><w:pict>'
            f'<v:shape style="width:72pt;height:0.5in"><v:imagedata r:id="{rid}" o:title="ancien schéma"/>'
            f'</v:shape></w:pict></w:r>')


def test_TU_REQTRACK_0500_a_vml_and_deleted_images(tmp_path):
    d = docx.Document()
    p = d.add_paragraph("VML : ")
    shape = add_docx_image(p, PNG_A, "à remplacer")
    rid = shape._inline.graphic.graphicData.pic.blipFill.blip.embed
    p._p.remove(shape._inline.getparent().getparent())             # le run DrawingML est retiré
    p._p.append(parse_xml(_vml_run(rid)))
    q = d.add_paragraph("Supprimée : ")
    gone = add_docx_image(q, PNG_B, "retirée")
    run = gone._inline.getparent().getparent()
    deleted = parse_xml(f'<w:del {nsdecls("w")} w:id="9" w:author="Alice" w:date="2026-12-01T10:00:00Z"/>')
    q._p.replace(run, deleted)
    deleted.append(run)
    path = tmp_path / "vml.docx"
    d.save(path)
    final = extractors.extract(path)
    (vml,) = final.images
    assert (vml.width, vml.height, vml.alt) == (96, 48, "ancien schéma")      # 72 pt, 0,5 pouce
    assert vml.offset == final.text.index("VML : ") + 6 and final.image_data[vml.sha256] == PNG_A
    # image d'une suppression suivie : absente de la version finale, présente dans l'originale
    original = extractors.extract(path, {"revisions": "original"})
    assert sorted(i.alt for i in original.images) == ["ancien schéma", "retirée"]
    assert final.text == original.text == "VML : \nSupprimée : \n"


# --------------------------------------------------------------------------- 3. rattachement
@pytest.fixture
def spec(tmp_path):
    d = docx.Document()
    d.add_heading("1 Exigences", 1)
    d.add_paragraph("[Exigence] EX_0001 : Seuils")
    d.add_paragraph("Les seuils sont :")
    grid_table(d, [["Grandeur", "Bas"], ["T", "10"]], header=1)
    d.add_paragraph("[Justification] T")
    add_docx_image(d.add_paragraph("[Exigence] EX_0002 : Schéma "), PNG_B, "schéma")
    d.add_heading("2 Tableau d'exigences", 1)
    grid_table(d, [["Exigence", "Description"], ["[Exigence] EX_0003 : Ligne 1", "desc 1"],
                   ["[Exigence] EX_0004 : Ligne 2", "desc 2"]], header=1)
    t = d.tables[-1]
    add_docx_image(t.cell(2, 1).add_paragraph(), PNG_A, "icône")
    d.add_paragraph("Hors exigence")
    path = tmp_path / "spec.docx"
    d.save(path)
    return path


def test_TU_REQTRACK_0500_a_capture_attaches_rich_content(spec):
    source = extractors.extract(spec)
    result = capture_document(source, "SPEC", doc_type(stop_at_heading=True))
    e1, e2, e3, e4 = result.elements
    assert [e.id for e in result.elements] == ["EX_0001", "EX_0002", "EX_0003", "EX_0004"]
    # texte, références et attributs inchangés par rapport à la capture sans contenu riche
    plain = capture(extractors.extract(spec, {"images": False}), "SPEC", doc_type(stop_at_heading=True))
    assert [(e.text, e.start, e.end) for e in plain] == [(e.text, e.start, e.end) for e in result.elements]
    # tableau compris dans l'élément, positions relatives à son début
    (table,) = e1.tables
    assert e1.text[table.start:table.end] == "Grandeur\nBas\nT\n10\n"
    assert [e1.text[a:b] for a, b in table.row_spans] == ["Grandeur\nBas\n", "T\n10\n"]
    assert e1.images == [] and e1.rich and plain[0].tables == e1.tables      # images: false garde les tableaux
    assert not plain[1].rich and plain[1].text == e2.text
    # image de la ligne de début
    (image,) = e2.images
    assert image.offset == len("[Exigence] EX_0002 : Schéma ") and not e2.tables
    # tableau dont chaque ligne est une exigence : en-tête + sa ligne seulement
    for element, row, images in ((e3, "Ligne 1", 0), (e4, "Ligne 2", 1)):
        (t,) = element.tables
        assert t.header_rows == 1 and [c.text for c in t.rows[0]] == ["Exigence", "Description"]
        assert len(t.rows) == 2 and row in t.rows[1][0].text
        assert [len(c.images) for c in t.rows[1]] == [0, images]
    assert e4.image_refs()[0].alt == "icône" and e3.image_refs() == []
    # titres du texte analysé et contenu des seules images utilisées
    assert [h.label() for h in result.headings] == ["1 Exigences", "2 Tableau d'exigences"]
    assert set(result.image_data) == {image.sha256, e4.image_refs()[0].sha256}
    # sans contenu riche, le dictionnaire de l'élément est celui d'avant
    assert "tables" not in e2.to_dict() and "images" not in e1.to_dict()
    assert Element.from_dict("SPEC", e4.to_dict()).tables == e4.tables


def test_TU_REQTRACK_0500_a_positions_after_preprocess(spec):
    source = extractors.extract(spec)
    reference = {e.id: (e.tables, e.images) for e in capture(source, "SPEC", doc_type(stop_at_heading=True))}
    ignored = doc_type(stop_at_heading=True, ignore_lines=[RegexSpec(r"Les seuils.*")])
    (e1, e2, *_rest) = capture(source, "SPEC", ignored)
    (table,) = e1.tables
    assert "Les seuils" not in e1.text and e1.text[table.start:table.end] == "Grandeur\nBas\nT\n10\n"
    assert e2.images == reference["EX_0002"][1]
    # zone d'analyse : tableaux et images hors zone retirés, positions recalées
    zoned = doc_type(stop_at_heading=True, scope_start=RegexSpec(r"^2 Tableau"))
    elements = capture(source, "SPEC", zoned)
    assert [e.id for e in elements] == ["EX_0003", "EX_0004"]
    assert elements[1].tables == reference["EX_0004"][0]
    # découpe directe d'une source
    piece = slice_source(source, source.text.index("[Exigence] EX_0002"), len(source.text))
    assert len(piece.tables) == 1 and len(piece.images) == 1 and piece.images[0].offset == len(
        "[Exigence] EX_0002 : Schéma ")


def test_TU_REQTRACK_0500_a_partial_table_selection():
    cells = tuple(tuple(TableCell(f"{r}{c}") for c in "ab") for r in range(4))
    merged = (cells[0], (TableCell("M", rowspan=3), TableCell("1b")), (TableCell("2b"),), (TableCell("3b"),))
    table = RichTable(0, 40, merged, ((0, 10), (10, 20), (20, 30), (30, 40)), header_rows=1)
    kept = table.select([0, 2, 3])
    assert [[c.text for c in row] for row in kept.rows] == [["0a", "0b"], ["M", "2b"], ["3b"]]
    assert kept.rows[1][0].rowspan == 2 and kept.header_rows == 1 and kept.columns == 2
    assert kept.row_spans == ((0, 10), (20, 30), (30, 40))
    assert RichTable.from_dict(copy.deepcopy(kept.to_dict())) == kept
    assert table.shifted(5).row_spans[0] == (5, 15) and table.mapped(lambda p: p * 2).end == 80


# --------------------------------------------------------------------------- 4. fin au titre suivant
def test_TU_REQTRACK_0500_a_stop_at_heading(spec):
    source = extractors.extract(spec)
    spill = {e.id: e for e in capture(source, "SPEC", doc_type())}
    stop = {e.id: e for e in capture(source, "SPEC", doc_type(stop_at_heading=True))}
    assert "2 Tableau d'exigences" in spill["EX_0002"].text
    assert stop["EX_0002"].text == "[Exigence] EX_0002 : Schéma"
    # la fin explicite la plus proche l'emporte ; le titre borne la recherche de la fin
    ended = capture(source, "SPEC", doc_type(stop_at_heading=True, end=RegexSpec(r"^\[Justification\].*$")))
    assert ended[0].text.endswith("[Justification] T") and ended[1].text == stop["EX_0002"].text
    far = capture(source, "SPEC", doc_type(stop_at_heading=True, end=RegexSpec(r"^Hors exigence$")))
    assert far[1].text == stop["EX_0002"].text
    # le titre porté par la ligne de début n'arrête pas l'élément
    b = TextBuilder()
    from reqtrack.core.model import Heading, Location
    b.add("[Exigence] EX_0009 : Titre", Location(paragraph=1), (), Heading(0, 1, "", "EX_0009"))
    b.add("corps", Location(paragraph=2))
    b.add("Suite", Location(paragraph=3), (), Heading(0, 1, "", "Suite"))
    b.add("après", Location(paragraph=4))
    (e,) = capture(b.build(), "D", doc_type(stop_at_heading=True))
    assert e.text == "[Exigence] EX_0009 : Titre\ncorps"
    # YAML : écrit seulement s'il est vrai
    assert "stop_at_heading" not in doc_type().element.to_dict()
    assert ElementRule.from_dict(doc_type(stop_at_heading=True).element.to_dict(), "e").stop_at_heading


# --------------------------------------------------------------------------- 5. cache et impact
def test_TU_REQTRACK_0500_a_cache_and_impact(spec, tmp_path):
    source = extractors.extract(spec)
    captured = capture_document(source, "SPEC", doc_type(stop_at_heading=True))
    cache = CaptureCache(tmp_path / "cache")
    cache.put("SPEC", "k", captured.elements, {"revisions": 0}, captured.headings, captured.image_data)
    files = sorted(p.name for p in cache.image_dir.iterdir())
    assert len(files) == 2 and all(f.endswith(".png") for f in files)
    elements, info = cache.load("SPEC", "k")
    assert elements == captured.elements and info["headings"] == list(captured.headings)
    assert info["revisions"] == 0
    store = ImageStore({}, cache.image_dir)
    ref = elements[1].images[0]
    assert store.data(ref) == PNG_B and ref.sha256 in store and "0" * 64 not in store
    assert ImageStore({ref.sha256: b"m"}).get(ref.sha256) == b"m" and ImageStore().get(ref.sha256) is None
    # une image manquante rend l'entrée inutilisable
    cache.image_file(ref.sha256, ref.extension).unlink()
    assert cache.load("SPEC", "k") is None
    # condensat d'impact : inchangé sans image, modifié par une image différente
    plain = Element("D", "X", "t", "texte", None, 0, 5)
    assert element_record(plain)["text_hash"] == element_record(copy.deepcopy(plain))["text_hash"]
    from reqtrack.core.impact import text_hash
    assert element_record(plain)["text_hash"] == text_hash("texte")
    with_a = copy.deepcopy(plain)
    with_a.images = [ImageRef(0, "a" * 64, "image/png")]
    with_b = copy.deepcopy(plain)
    with_b.images = [ImageRef(0, "b" * 64, "image/png")]
    hashes = {element_record(e)["text_hash"] for e in (plain, with_a, with_b)}
    assert len(hashes) == 3


def test_TU_REQTRACK_0500_a_image_ref_formats():
    emf = ImageRef(0, "c" * 64, "image/x-emf", name="image3.emf")
    assert not emf.displayable and emf.format == "EMF" and emf.label == "image3.emf"
    jpeg = ImageRef(0, "d" * 64, "image/jpeg")
    assert jpeg.displayable and jpeg.format == "JPEG" and jpeg.extension == ".jpg" and jpeg.label == "d" * 12
    odd = ImageRef(0, "e" * 64, "application/x-inconnu", name="dessin.vsdx")
    assert odd.extension == ".vsdx" and ImageRef(0, "f" * 64, "", name="sans").extension == ".bin"
    assert ImageRef.from_dict(emf.to_dict()) == emf and "alt" not in emf.to_dict()
