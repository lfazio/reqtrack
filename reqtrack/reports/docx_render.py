"""Rendu DOCX (SDD_REQTRACK_FR_0380_a, SDD_REQTRACK_FR_0730_a), par python-docx.

Titre (style ``Title``), tableau d'en-tête, logo, ``Heading 1`` par section, tableaux
``Table Grid`` à en-tête gras et ombré, ombrage des lignes selon leur statut, section en
orientation paysage pour les sections qui le demandent. Le contenu riche d'un élément (tableaux,
images) est restitué dans sa cellule ou sous son titre dans la présentation d'un document. Le
document est produit en mémoire puis écrit par la garde (écriture atomique).
"""
from __future__ import annotations

import io
from pathlib import Path

from .. import guard
from ..compat import require
from ..core.richtext import ImageBlock, TableBlock, TextBlock, cell_blocks, unavailable_label
from ..i18n import tr
from ..log import logger
from .model import FlowElement, FlowHeading, ReportData, RichText, Table, clean_text

FILLS = {"ok": "C6EFCE", "ko": "FFC7CE", "warn": "FFEB9C"}
HEADER_FILL = "D9D9D9"
RICH_HEADER_FILL = "EEF1F5"
PAGE_IMAGE_CM = 15.0             # largeur maximale d'une image sous un titre
CELL_IMAGE_CM = 5.0              # largeur maximale d'une image dans une cellule de tableau


def _shade(cell, fill: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def _set_orientation(section, landscape: bool) -> None:
    from docx.enum.section import WD_ORIENT
    wanted = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    if section.orientation != wanted:
        section.orientation = wanted
        section.page_width, section.page_height = section.page_height, section.page_width


# --------------------------------------------------------------------------- contenu riche
def _picture(run, ref, store, max_cm: float) -> bool:
    """Image dans un run, réduite à ``max_cm`` ; faux si elle n'est pas affichable."""
    from docx.shared import Cm
    data = store.data(ref) if store is not None else None
    if not data or not ref.displayable:
        return False
    width_cm = ref.width / 96 * 2.54 if ref.width > 0 else max_cm
    try:
        run.add_picture(io.BytesIO(data), width=Cm(min(width_cm, max_cm)))
        return True
    except Exception as exc:     # format refusé par python-docx : cadre de remplacement
        logger.warning("image %s non intégrée au DOCX : %s", ref.label, exc)
        return False


def _image_paragraph(paragraph, ref, store, max_cm: float) -> None:
    if not _picture(paragraph.add_run(), ref, store, max_cm):
        run = paragraph.add_run(clean_text(unavailable_label(ref)))
        run.italic = True


def _runs(paragraph, block: TextBlock, store, max_cm: float) -> None:
    """Texte d'un bloc dans un paragraphe, ses images en ligne en runs à leur place."""
    for run in block.runs():
        if isinstance(run, str):
            paragraph.add_run(clean_text(run))
        elif not _picture(paragraph.add_run(), run, store, max_cm):
            paragraph.add_run(clean_text(unavailable_label(run))).italic = True


def _cell_content(target, cell, store) -> None:
    """Contenu d'une cellule, dans son ordre : paragraphes de texte (images en ligne comprises)
    et images seules sur leur ligne."""
    if not cell.images:
        target.text = clean_text(cell.text)
        return
    target.text = ""
    pending = target.paragraphs[0]
    for block in cell_blocks(cell):
        paragraph, pending = (pending, None) if pending is not None else (target.add_paragraph(), None)
        if isinstance(block, TextBlock):
            _runs(paragraph, block, store, CELL_IMAGE_CM)
        else:
            _image_paragraph(paragraph, block.image, store, CELL_IMAGE_CM)


def _rich_table(container, rich, store) -> None:
    """Tableau d'un élément dans un document ou une cellule : fusions et lignes d'en-tête."""
    n_rows, n_cols = len(rich.rows), max(rich.columns, 1)
    if not n_rows:
        return
    t = container.add_table(rows=n_rows, cols=n_cols)
    t.style = "Table Grid"
    for r, (row, cols) in enumerate(zip(rich.rows, rich.grid_columns())):
        for cell, col in zip(row, cols):
            if col >= n_cols:
                continue
            target = t.cell(r, col)
            last_r = min(r + max(cell.rowspan, 1) - 1, n_rows - 1)
            last_c = min(col + max(cell.colspan, 1) - 1, n_cols - 1)
            if (last_r, last_c) != (r, col):
                target = target.merge(t.cell(last_r, last_c))
            _cell_content(target, cell, store)
            if r < rich.header_rows:
                for paragraph in target.paragraphs:
                    for run in paragraph.runs:
                        run.bold = True
                _shade(target, RICH_HEADER_FILL)


def _rich_blocks(container, value: RichText, first=None, max_cm: float = PAGE_IMAGE_CM) -> None:
    """Blocs d'une ``RichText`` ajoutés à un document ou à une cellule ; ``first`` : paragraphe
    vide à remplir d'abord (premier paragraphe d'une cellule)."""
    pending = first

    def paragraph():
        nonlocal pending
        if pending is not None:
            p, pending = pending, None
            return p
        return container.add_paragraph()

    for block in value.blocks:
        if isinstance(block, TextBlock):
            _runs(paragraph(), block, value.store, max_cm)
        elif isinstance(block, TableBlock):
            _rich_table(container, block.table, value.store)
        elif isinstance(block, ImageBlock):
            _image_paragraph(paragraph(), block.image, value.store, max_cm)


def _table(doc, table: Table) -> None:
    from docx.shared import Pt
    n_cols = max(len(table.headers), 1)
    t = doc.add_table(rows=len(table.rows) + 1, cols=n_cols)
    t.style = "Table Grid"
    rows = t.rows
    for cell, text in zip(rows[0].cells, table.headers):
        cell.text = clean_text(text)
        for run in cell.paragraphs[0].runs:
            run.bold = True
        _shade(cell, HEADER_FILL)
    for i, (row, values) in enumerate(zip(list(rows)[1:], table.rows)):
        fill = FILLS.get(table.status(i))
        for cell, value in zip(row.cells, values):
            if isinstance(value, RichText):
                _rich_blocks(cell, value, cell.paragraphs[0], CELL_IMAGE_CM)
            else:
                cell.text = clean_text(value)
            if fill:
                _shade(cell, fill)
    for row in rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(8 if n_cols > 8 else 9)


def _flow(doc, flow) -> None:
    from docx.shared import Pt
    for item in flow:
        if isinstance(item, FlowHeading):
            doc.add_heading(clean_text(item.text), level=min(2 + max(item.level, 0), 9))
        elif isinstance(item, FlowElement):
            p = doc.add_paragraph()
            p.add_run(clean_text(item.element_id)).bold = True
            if item.title:
                p.add_run(" " + clean_text(item.title)).bold = True
            if isinstance(item.text, RichText):
                _rich_blocks(doc, item.text)
            elif item.text:
                doc.add_paragraph(clean_text(item.text))
            if item.details:
                details = doc.add_paragraph()
                for i, (name, value) in enumerate(item.details):
                    label = details.add_run(("" if i == 0 else "\n") + clean_text(name) + " : ")
                    label.bold = True
                    label.font.size = Pt(8)
                    details.add_run(clean_text(value)).font.size = Pt(8)


def docx_bytes(data: ReportData) -> bytes:
    docx = require("docx", "python-docx")
    from docx.enum.section import WD_SECTION
    from docx.shared import Cm
    doc = docx.Document()
    h = data.header
    if h.get("logo"):
        doc.add_picture(h["logo"], width=Cm(4))
    doc.add_heading(clean_text(h.get("title", "")), level=0)
    meta = [(tr(f"report.header.{k}"), str(h[k])) for k in ("author", "date", "project", "version") if h.get(k)]
    if meta:
        t = doc.add_table(rows=len(meta), cols=2)
        t.style = "Table Grid"
        for row, (label, value) in zip(t.rows, meta):
            row.cells[0].text, row.cells[1].text = label, clean_text(value)
            for run in row.cells[0].paragraphs[0].runs:
                run.bold = True
            _shade(row.cells[0], HEADER_FILL)
    landscape = False
    for section in data.sections:
        if section.landscape != landscape:
            new = doc.add_section(WD_SECTION.NEW_PAGE)
            _set_orientation(new, section.landscape)
            landscape = section.landscape
        doc.add_heading(clean_text(section.title), level=1)
        for paragraph in section.paragraphs:
            doc.add_paragraph(clean_text(paragraph))
        for table in section.tables:
            if table.title:
                doc.add_heading(clean_text(table.title), level=2)
            _table(doc, table)
        _flow(doc, section.flow)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def render_docx(data: ReportData, path) -> Path:
    return guard.atomic_write_bytes(path, docx_bytes(data))
