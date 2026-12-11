"""Rendu XLSX (SDD_REQTRACK_FR_0390_a, SDD_REQTRACK_FR_0730_a), par openpyxl.

Feuille « Synthèse » (en-tête, logo, sommaire avec liens et paragraphes des sections), puis
une feuille par tableau : en-tête gras, volets figés, filtre automatique, remplissage des lignes
selon leur statut, largeurs ajustées. Les textes issus des documents restent du texte : une
valeur commençant par « = » n'est jamais interprétée comme une formule. Le contenu riche d'un
élément y est rendu en texte (images mentionnées) ; la présentation d'un document devient une
feuille d'une ligne par titre ou élément.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from .. import guard
from ..compat import require
from ..i18n import tr
from ..log import logger
from .model import FlowElement, FlowHeading, ReportData, Table

FILLS = {"ok": "C6EFCE", "ko": "FFC7CE", "warn": "FFEB9C"}
HEADER_FILL = "D9D9D9"
MAX_WIDTH = 80
MAX_CELL = 32767
_FORBIDDEN = re.compile(r"[\[\]:*?/\\]")


def sheet_name(title: str, used: set[str]) -> str:
    """Nom de feuille valide (≤ 31 caractères, sans caractère interdit) et unique."""
    base = _FORBIDDEN.sub("_", title or "Feuille").strip().strip("'") or "Feuille"
    name, n = base[:31], 1
    while name.casefold() in used:
        n += 1
        suffix = f" ({n})"
        name = base[:31 - len(suffix)] + suffix
    used.add(name.casefold())
    return name


def cell_text(value) -> str:
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    return ILLEGAL_CHARACTERS_RE.sub("", str(value))[:MAX_CELL]


def _put(ws, row: int, col: int, value):
    cell = ws.cell(row=row, column=col, value=cell_text(value))
    if isinstance(cell.value, str) and cell.value.startswith("="):
        cell.data_type = "s"  # jamais de formule
    return cell


def _flow_table(section) -> Table:
    """Présentation d'un document à plat : une ligne par titre ou élément."""
    rows, status = [], []
    for item in section.flow:
        if isinstance(item, FlowHeading):
            rows.append([str(item.level), "", item.text, "", ""])
            status.append(None)
        elif isinstance(item, FlowElement):
            rows.append(["", item.element_id, item.title, str(item.text),
                         "\n".join(f"{k} : {v}" for k, v in item.details)])
            status.append(item.status)
    headers = [tr("report.col.level"), tr("report.col.id"), tr("report.col.title"), tr("report.col.text"),
               tr("report.col.details")]
    return Table(headers, rows, status, title=section.title)


def xlsx_bytes(data: ReportData) -> bytes:
    openpyxl = require("openpyxl")
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.hyperlink import Hyperlink

    fills = {k: PatternFill("solid", start_color=v, end_color=v) for k, v in FILLS.items()}
    head_fill = PatternFill("solid", start_color=HEADER_FILL, end_color=HEADER_FILL)
    bold = Font(bold=True)
    wb = openpyxl.Workbook()
    used: set[str] = set()
    summary = wb.active
    summary.title = sheet_name(tr("report.sheet.summary"), used)
    h = data.header
    row = 1
    if h.get("logo"):
        try:
            from openpyxl.drawing.image import Image  # nécessite Pillow
            summary.add_image(Image(h["logo"]), "D1")
        except ImportError:
            logger.warning("logo non intégré au classeur (Pillow absent) : %s", h["logo"])
    _put(summary, row, 1, h.get("title", "")).font = Font(bold=True, size=14)
    row += 1
    for key in ("author", "date", "project", "version"):
        if h.get(key):
            _put(summary, row, 1, tr(f"report.header.{key}")).font = bold
            _put(summary, row, 2, h[key])
            row += 1
    row += 1
    _put(summary, row, 1, tr("report.header.toc")).font = bold
    row += 1
    sheets = []
    for section in data.sections:
        _put(summary, row, 1, section.title).font = bold
        row += 1
        for paragraph in section.paragraphs:
            _put(summary, row, 2, paragraph)
            row += 1
        tables = list(section.tables)
        if section.flow:
            tables.append(_flow_table(section))
        for table in tables:
            name = sheet_name(table.title or section.title, used)
            link = _put(summary, row, 2, name)
            link.hyperlink = Hyperlink(ref=link.coordinate, location=f"'{name}'!A1")
            link.font = Font(color="2F5496", underline="single")
            row += 1
            sheets.append((name, table))
    summary.column_dimensions["A"].width = 28
    summary.column_dimensions["B"].width = 90

    for name, table in sheets:
        ws = wb.create_sheet(name)
        widths = [len(str(hd)) for hd in table.headers]
        for col, header in enumerate(table.headers, 1):
            cell = _put(ws, 1, col, header)
            cell.font, cell.fill = bold, head_fill
        for i, values in enumerate(table.rows):
            fill = fills.get(table.status(i))
            for col, value in enumerate(values, 1):
                cell = _put(ws, i + 2, col, value)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if fill:
                    cell.fill = fill
                if col <= len(widths):
                    longest = max((len(part) for part in str(value).split("\n")), default=0)
                    widths[col - 1] = max(widths[col - 1], longest)
        ws.freeze_panes = "A2"
        last = get_column_letter(max(len(table.headers), 1))
        ws.auto_filter.ref = f"A1:{last}{len(table.rows) + 1}"
        for col, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(col)].width = min(max(width + 2, 8), MAX_WIDTH)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_xlsx(data: ReportData, path) -> Path:
    return guard.atomic_write_bytes(path, xlsx_bytes(data))
