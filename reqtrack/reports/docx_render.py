"""Rendu DOCX (SDD_REQTRACK_FR_0380_a), par python-docx.

Titre (style ``Title``), tableau d'en-tête, logo, ``Heading 1`` par section, tableaux
``Table Grid`` à en-tête gras et ombré, ombrage des lignes selon leur statut, section en
orientation paysage pour les sections qui le demandent. Le document est produit en mémoire
puis écrit par la garde (écriture atomique).
"""
from __future__ import annotations

import io
from pathlib import Path

from .. import guard
from ..compat import require
from ..i18n import tr
from .model import ReportData, Table, clean_text

FILLS = {"ok": "C6EFCE", "ko": "FFC7CE", "warn": "FFEB9C"}
HEADER_FILL = "D9D9D9"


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
            cell.text = clean_text(value)
            if fill:
                _shade(cell, fill)
    for row in rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(8 if n_cols > 8 else 9)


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
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def render_docx(data: ReportData, path) -> Path:
    return guard.atomic_write_bytes(path, docx_bytes(data))
