"""Validation — contenu riche des documents Word et vue Document (PTV §3.2 et §3.6).

TV_REQTRACK_0490_a (méthode T), TV_REQTRACK_0500_a (méthode D, captures d'écran).
"""
from __future__ import annotations

import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("docx")
pytest.importorskip("openpyxl")
pytest.importorskip("PIL")

from reqtrack.core.analysis import analyse                                  # noqa: E402
from reqtrack.core.impact import diff_snapshot, load_snapshot, save_snapshot  # noqa: E402
from reqtrack.core.model import DocType, ElementRule, RegexSpec             # noqa: E402
from reqtrack.core.capture import capture                                   # noqa: E402
from reqtrack.core.project_io import load_project                          # noqa: E402
from reqtrack import extractors                                             # noqa: E402
from reqtrack.reports import ReportSpec, generate_report, preset            # noqa: E402

from vtools import (MIXED_CELL_ICON, MIXED_CELL_IMAGE, MIXED_DIAGRAM, MIXED_ICON,  # noqa: E402
                    declared_documents, docx_sequence, fingerprints, mark_header_rows, mixed_project,
                    open_and_analyse, png_bytes, read_docx, read_html, read_xlsx)

DIAGRAM = "Schéma de la chaîne d'acquisition"
MAX_EVENT_S = 0.2


def replace_first_png(path, data: bytes) -> None:
    """Remplace, dans une copie de DOCX, le contenu de sa première image PNG."""
    tmp = path.with_suffix(".tmp")
    path.replace(tmp)
    done = False
    with zipfile.ZipFile(tmp) as zin, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            content = zin.read(item.filename)
            if not done and item.filename.startswith("word/media/") and item.filename.endswith(".png"):
                content, done = data, True
            zout.writestr(item, content)
    tmp.unlink()
    assert done


# --------------------------------------------------------------------------- TV_0490
def test_TV_REQTRACK_0490_a_word_tables_and_images(demo_copy, tmp_path):
    d = demo_copy.parent
    before = fingerprints(declared_documents(demo_copy))
    project = load_project(demo_copy)
    r = analyse(project, use_cache=False)
    # 1. schéma d'EXF-001 (ligne d'un tableau d'exigences) et tableau de délais d'ENF-002
    exf1 = r.graph.element(("SPEC", "EXF-001"))
    (row_table,) = exf1.tables
    assert row_table.header_rows == 1 and len(row_table.rows) == 2
    assert [c.text for c in row_table.rows[0]] == ["[[Normal]] Exigence", "[[Normal]] Description", "[[Normal]] Priorité"]
    (image,) = exf1.image_refs()
    assert image.alt == DIAGRAM and image.content_type == "image/png" and image.width > 200
    assert r.images.data(image)[:4] == b"\x89PNG"
    enf2 = r.graph.element(("SPEC", "ENF-002"))
    (delays,) = enf2.tables
    assert delays.header_rows == 1 and len(delays.rows) == 4 and "Démarrage d'une pompe" in delays.rows[1][0].text
    assert enf2.attr("priorite") == "normale"
    # texte, références et attributs inchangés sans lecture des images
    plain = load_project(demo_copy)
    plain.doc_types["SPECIFICATION_WORD"].extractor_options["images"] = False
    r_plain = analyse(plain, use_cache=False)
    for a, b in zip(r.graph.elements("SPEC"), r_plain.graph.elements("SPEC")):
        assert (a.id, a.text, a.attributes, [x.target for x in a.references]) == \
            (b.id, b.text, b.attributes, [x.target for x in b.references])
    assert not r_plain.graph.element(("SPEC", "EXF-001")).image_refs()
    assert [len(e.tables) for e in r.graph.elements("CONC")] == [0] * len(r.graph.elements("CONC"))
    # 2. présentation et rapport d'éléments avec la colonne texte, trois formats, relus
    elements = ReportSpec.from_dict({"name": "textes", "sections": [
        {"kind": "elements", "documents": ["SPEC"], "columns": ["id", "title", "text"]}]})
    for fmt in ("html", "docx", "xlsx"):
        generate_report(r, preset("presentation_documents"), tmp_path / f"presentation.{fmt}")
        generate_report(r, elements, tmp_path / f"textes.{fmt}")
    pres = read_html(tmp_path / "presentation.html")["text"]
    assert pres.count("data:image/png;base64,") == 1 and "Démarrage d&#x27;une pompe" in pres
    assert '<h4 class="flow-h1">1 Exigences fonctionnelles</h4>' in pres and "[[Normal]]" not in pres
    html = read_html(tmp_path / "textes.html")
    rich_tables = html["text"].count('<table class="rich">')
    assert rich_tables == 6 and html["rows"] == [8 + 5 * 2 + 4]           # 5 EXF (en-tête et ligne), ENF-002
    docx_pres = read_docx(tmp_path / "presentation.docx")
    assert docx_pres["images"] == 1 and len(docx_pres["doc"].tables) >= 1 + 6
    docx_list = read_docx(tmp_path / "textes.docx")
    cells = {row.cells[0].text: row.cells[2] for row in docx_list["doc"].tables[1].rows[1:]}
    assert docx_list["images"] == 1 and len(cells["EXF-001"].tables) == 1 and len(cells["ENF-002"].tables) == 1
    xlsx = read_xlsx(tmp_path / "textes.xlsx")
    texts = {row[0].value: row[2].value for row in xlsx["wb"].worksheets[1].iter_rows(min_row=2)}
    assert f"[image : {DIAGRAM}]" in texts["EXF-001"] and "Démarrage d'une pompe" in texts["ENF-002"]
    assert len(read_xlsx(tmp_path / "presentation.xlsx")["rows"]) == 1
    # 3. le schéma remplacé dans une copie : seule EXF-001 est modifiée
    snap = save_snapshot(r, tmp_path / "v1.snapshot.yaml")
    replace_first_png(d / "specification.docx", png_bytes(300, 80, (240, 200, 30)))
    diff = diff_snapshot(analyse(load_project(demo_copy), use_cache=True), load_snapshot(snap))
    assert diff.modified == [(("SPEC", "EXF-001"), ["text_hash"])] and not diff.added and not diff.removed
    # 4. DOCX dont chaque ligne d'un tableau est une exigence, et exigences suivies de titres
    import docx as python_docx
    doc = python_docx.Document()
    doc.add_paragraph("1 Exigences", style="Heading 1")
    table = doc.add_table(rows=3, cols=2)
    for row, values in zip(table.rows, (("Exigence", "Texte"), ("REQ-1 : Un", "a"), ("REQ-2 : Deux", "b"))):
        for cell, value in zip(row.cells, values):
            cell.text = value
    mark_header_rows(table, 1)
    doc.add_paragraph("REQ-3 : Trois")
    doc.add_paragraph("Corps de trois.")
    doc.add_paragraph("2 Annexe", style="Heading 1")
    doc.add_paragraph("Texte de l'annexe, hors exigence.")
    path = tmp_path / "lignes.docx"
    doc.save(path)
    dt = DocType("REQ", ElementRule(RegexSpec(r"^(?P<id>REQ-\d)\s*:\s*(?P<title>.+)$"), None, True))
    req1, req2, req3 = capture(extractors.extract(path), "L", dt)
    for e, row in ((req1, ["REQ-1 : Un", "a"]), (req2, ["REQ-2 : Deux", "b"])):
        (t,) = e.tables
        assert [[c.text for c in r_] for r_ in t.rows] == [["Exigence", "Texte"], row]
    assert req3.text == "REQ-3 : Trois\nCorps de trois." and not req3.tables
    # documents d'origine inchangés (seule la copie du schéma a été remplacée, par l'essai)
    after = fingerprints(declared_documents(demo_copy))
    changed = {Path(k).name for k in before if after[k] != before[k]}
    assert changed == {"specification.docx"}


# --------------------------------------------------------------------------- TV_0500
def _pump(app, tab) -> float:
    worst = 0.0
    while tab.rendering:
        t0 = time.perf_counter()
        app.update()
        worst = max(worst, time.perf_counter() - t0)
        time.sleep(0.002)
    app.update()
    return worst


def test_TV_REQTRACK_0490_a_interleaved_content(tmp_path):
    """Étape 5 : description d'exigence mêlant paragraphes, tableaux, schéma, pictogramme dans une
    phrase et cellule à texte et image entremêlés."""
    from reqtrack.core.richtext import ImageBlock, TableBlock, TextBlock, cell_blocks, element_blocks
    project_file = mixed_project(tmp_path / "mixte")
    before = fingerprints(declared_documents(project_file))
    r = analyse(load_project(project_file), use_cache=False)
    assert not r.issues
    e = r.graph.element(("SPEC", "EX-001"))
    blocks = element_blocks(e)
    assert [type(b).__name__ for b in blocks] == ["TextBlock", "TableBlock", "TextBlock", "ImageBlock",
                                                  "TextBlock", "TableBlock", "TextBlock"]
    assert blocks[3].image.alt == MIXED_DIAGRAM
    icon_line = blocks[4]
    assert [x if isinstance(x, str) else x.alt for x in icon_line.runs()][:3] == \
        ["Le voyant ", MIXED_ICON, " signale un défaut de la pompe.\nSeuils de déclenchement par pompe :"]
    seuil = cell_blocks(blocks[5].table.rows[1][1])
    assert [type(b) for b in seuil] == [TextBlock, ImageBlock, TextBlock] and seuil[1].image.alt == MIXED_CELL_IMAGE
    (repere,) = cell_blocks(blocks[5].table.rows[1][2])
    assert [x if isinstance(x, str) else x.alt for x in repere.runs()] == ["Repère ", MIXED_CELL_ICON, " sur le synoptique"]
    assert isinstance(blocks[1], TableBlock) and len(blocks[1].table.rows) == 3
    # texte capturé et références inchangés par la lecture des images
    plain = load_project(project_file)
    r_plain = analyse(plain, use_cache=False)
    assert r_plain.graph.element(("SPEC", "EX-001")).text == e.text
    # présentation HTML et DOCX : même ordre que le document
    for fmt in ("html", "docx"):
        generate_report(r, preset("presentation_documents"), tmp_path / f"presentation.{fmt}")
    html = read_html(tmp_path / "presentation.html")["text"]
    marks = ["selon les modes suivants", "Régulation sur consigne", "suit le diagramme", f'alt="{MIXED_DIAGRAM}"',
             "Le voyant", f'alt="{MIXED_ICON}"', "signale un défaut", "Seuil haut", f'alt="{MIXED_CELL_IMAGE}"',
             "4 bar", f'alt="{MIXED_CELL_ICON}"', "sur le synoptique", "perte de communication"]
    positions = [html.index(m) for m in marks]
    assert positions == sorted(positions)
    seq = docx_sequence(tmp_path / "presentation.docx")
    start = next(i for i, item in enumerate(seq) if item[0] == "p" and "selon les modes" in item[1])
    kinds = [item[0] for item in seq[start:start + 7]]
    assert kinds == ["p", "table", "p", "p", "p", "table", "p"]
    assert seq[start + 3] == ("p", "", 1)
    assert seq[start + 4][1].startswith("Le voyant  signale un défaut") and seq[start + 4][2] == 1
    assert seq[start + 5][1][1][1:] == [[("Seuil haut", 0), ("", 1), ("4 bar", 0)], [("Repère  sur le synoptique", 1)]]
    assert fingerprints(declared_documents(project_file)) == before


def test_TV_REQTRACK_0500_a_document_view(make_app, demo_copy, docs_copy, screenshot, tmp_path):
    mixed = mixed_project(tmp_path / "mixte")
    before = fingerprints([*declared_documents(demo_copy), *declared_documents(docs_copy), *declared_documents(mixed)])
    app = make_app()
    app.geometry("1280x800")
    open_and_analyse(app, demo_copy, use_cache=False)
    # 1. spécification de la démonstration : plan, page, choix d'ENF-002
    app.select_tab("document")
    tab = app.tab("document")
    assert tab.show("SPEC")
    assert _pump(app, tab) < MAX_EVENT_S
    headings = [label for kind, label in tab.outline_items() if kind == "heading"]
    assert headings == ["1 Exigences fonctionnelles", "2 Exigences non fonctionnelles", "2.1 Performances",
                        "2.2 Sécurité", "3 Glossaire"]
    elements = [label for kind, label in tab.outline_items() if kind == "element"]
    assert elements[0] == "EXF-001 : Acquisition des mesures" and len(elements) == 8
    page = tab.page_text()
    assert "Exigence\tDescription\tPriorité\nEXF-001 : Acquisition des mesures" in page
    assert f"[image : {DIAGRAM}]" in page and "Démarrage d'une pompe\t2 s" in page and "[[Normal]]" not in page
    assert tab.renderer.images_shown == 1 and tab.renderer.placeholders == 0
    assert tab.select(("SPEC", "ENF-002"))
    screenshot(app, "TV_0500_onglet_document")
    # 2. EXF-001 ouverte dans l'onglet Éléments par un double clic, puis retour au document
    tree = tab.outline_view.tree
    iid = tab.iid_of_key[("SPEC", "EXF-001")]
    tree.see(iid)
    app.update()
    _x, y, _w, h = tree.bbox(iid)
    tab._on_double(SimpleNamespace(y=y + h // 2))
    elements_tab = app.tab("elements")
    assert app.current_tab() == "elements" and elements_tab.selected_key() == ("SPEC", "EXF-001")
    detail = elements_tab.detail_text()
    assert elements_tab.detail_renderer.images_shown == 1 and f"[image : {DIAGRAM}]" in detail
    assert "[[Normal]]" not in detail and "Exigence\tDescription\tPriorité" in detail
    screenshot(app, "TV_0500_detail_enrichi")
    elements_tab.show_selected_in_document()
    assert app.current_tab() == "document" and tab.selected_key() == ("SPEC", "EXF-001")
    # 3. SRS de la documentation REQTRACK
    open_and_analyse(app, docs_copy, use_cache=False)
    app.select_tab("document")
    assert tab.show("SRS")
    assert _pump(app, tab) < MAX_EVENT_S
    items = tab.outline_items()
    assert ("heading", "3 Exigences fonctionnelles") in items
    assert sum(kind == "element" for kind, _ in items) == len(app.result.graph.elements("SRS"))
    assert tab.select(("SRS", "SP_REQTRACK_FR_0918_a"))
    screenshot(app, "TV_0500_srs_document")
    # 4. exigence à contenu entremêlé : page puis détail, dans l'ordre du document
    open_and_analyse(app, mixed, use_cache=False)
    app.select_tab("document")
    assert tab.show("SPEC")
    assert _pump(app, tab) < MAX_EVENT_S
    page = tab.page_text()
    order = ["selon les modes suivants", "Mode\tComportement", f"[image : {MIXED_DIAGRAM}]",
             f"Le voyant [image : {MIXED_ICON}] signale un défaut", f"Seuil haut [image : {MIXED_CELL_IMAGE}] 4 bar",
             f"Repère [image : {MIXED_CELL_ICON}] sur le synoptique", "perte de communication"]
    assert [page.index(m) for m in order] == sorted(page.index(m) for m in order)
    assert tab.renderer.images_shown == 4
    assert tab.select(("SPEC", "EX-001"))
    screenshot(app, "TV_0500_contenu_entremele")
    app.select_element(("SPEC", "EX-001"))
    app.update()
    detail = elements_tab.detail_text()
    assert f"Le voyant [image : {MIXED_ICON}] signale" in detail and elements_tab.detail_renderer.images_shown == 4
    screenshot(app, "TV_0500_detail_entremele")
    assert fingerprints([*declared_documents(demo_copy), *declared_documents(docs_copy),
                         *declared_documents(mixed)]) == before
