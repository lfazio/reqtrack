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
from .model import (ColumnsBlock, EmbeddedBlock, FieldsBlock, FlowElement, FlowHeading, HeadingBlock, ImageData,
                    LayoutBlock, PageBreakBlock, ParagraphBlock, ReportData, RichBlock, Table, TocBlock)
from .model import TableBlock as TableBlk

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


class _Look:
    """Mise en forme du classeur : REQTRACK, ou couleurs et police du modèle de document."""

    def __init__(self, data: ReportData) -> None:
        from openpyxl.styles import Font, PatternFill
        tpl = data.template
        self.fills = {k: PatternFill("solid", start_color=v, end_color=v) for k, v in FILLS.items()}
        fill = ((getattr(tpl, "table_header_fill", "") or HEADER_FILL) if tpl is not None else HEADER_FILL).lstrip("#")
        self.head_fill = PatternFill("solid", start_color=fill, end_color=fill)
        self.font_name = (getattr(tpl, "fonts", {}) or {}).get("body") if tpl is not None else None
        if tpl is None:
            self.head_font = Font(bold=True)
        else:
            self.head_font = Font(bold=True, name=self.font_name, color="FFFFFF" if _dark(fill) else None)
        self.bold = Font(bold=True, name=self.font_name)


def _dark(color: str) -> bool:
    """Couleur sombre (luminance perçue sous 0,5) : texte blanc par-dessus."""
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return False
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255 < 0.5


class _Sheet:
    """Feuille d'un tableau, remplie ligne à ligne : en-tête, remplissage par statut ; ``finish`` fige
    les volets, pose le filtre et ajuste les largeurs."""

    def __init__(self, wb, name: str, headers: list[str], look: _Look) -> None:
        self.ws = wb.create_sheet(name)
        self.name, self.look, self.row, self.columns = name, look, 2, len(headers)
        self.widths = [len(str(hd)) for hd in headers]
        for col, header in enumerate(headers, 1):
            cell = _put(self.ws, 1, col, header)
            cell.font, cell.fill = look.head_font, look.head_fill

    def add(self, values, status) -> None:
        from openpyxl.styles import Alignment
        fill = self.look.fills.get(status)
        for col, value in enumerate(values, 1):
            cell = _put(self.ws, self.row, col, value)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if fill:
                cell.fill = fill
            if col <= len(self.widths):
                longest = max((len(part) for part in str(value).split("\n")), default=0)
                self.widths[col - 1] = max(self.widths[col - 1], longest)
        self.row += 1

    def finish(self):
        from openpyxl.utils import get_column_letter
        ws = self.ws
        ws.freeze_panes = "A2"
        last = get_column_letter(max(self.columns, 1))
        ws.auto_filter.ref = f"A1:{last}{self.row - 1}"
        for col, width in enumerate(self.widths, 1):
            ws.column_dimensions[get_column_letter(col)].width = min(max(width + 2, 8), MAX_WIDTH)
        return ws


def _table_sheet(wb, name: str, table: Table, look: _Look):
    """Feuille d'un tableau : en-tête, volets figés, filtre, remplissage par statut, largeurs."""
    sheet = _Sheet(wb, name, table.headers, look)
    for i, values in enumerate(table.rows):
        sheet.add(values, table.status(i))
    return sheet.finish()


def _link(cell, sheet: str, row: int = 1) -> None:
    from openpyxl.styles import Font
    from openpyxl.worksheet.hyperlink import Hyperlink
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"'{sheet}'!A{row}")
    cell.font = Font(color="2F5496", underline="single")


def _cover_sheet(ws, data: ReportData) -> None:
    """Feuille « Page de garde » : lignes de la page de garde du modèle, champs remplacés, logo."""
    from openpyxl.styles import Font
    from .doc_template import cover_image, cover_rows
    look_font = (getattr(data.template, "fonts", {}) or {}).get("body")
    row = 1
    image = cover_image(data.template)
    if image:
        try:
            from openpyxl.drawing.image import Image  # nécessite Pillow
            picture = Image(io.BytesIO(image))
            scale = min(1.0, 160 / max(picture.height or 1, 1))
            picture.width, picture.height = picture.width * scale, picture.height * scale
            ws.add_image(picture, "A1")
            row = 10
        except Exception as exc:     # Pillow absent ou image illisible : page de garde sans logo
            logger.warning("logo du modèle non intégré au classeur : %s", exc)
    for cells in cover_rows(data.template, data.fields):
        for col, cell in enumerate(cells, 1):
            target = _put(ws, row, col, cell.text)
            target.font = Font(bold=cell.bold, italic=cell.italic, size=cell.size or None,
                               color=cell.color or None, name=look_font)
        row += 1
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 60


def xlsx_bytes(data: ReportData) -> bytes:
    if data.blocks is not None:
        return _designed_xlsx(data)
    openpyxl = require("openpyxl")
    from openpyxl.styles import Font

    look = _Look(data)
    bold = look.bold if data.template is not None else Font(bold=True)
    wb = openpyxl.Workbook()
    used: set[str] = set()
    summary = wb.active
    if data.template is not None:
        summary.title = sheet_name(tr("report.sheet.cover"), used)
        _cover_sheet(summary, data)
        summary = wb.create_sheet()
    summary.title = sheet_name(tr("report.sheet.summary"), used)
    h = data.header
    row = 1
    _add_logo(summary, h.get("logo"))
    _put(summary, row, 1, h.get("title", "")).font = Font(bold=True, size=14, name=look.font_name)
    row += 1
    for key in ("author", "date", "project", "version", "view"):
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
            _link(_put(summary, row, 2, name), name)
            row += 1
            sheets.append((name, table))
    summary.column_dimensions["A"].width = 28
    summary.column_dimensions["B"].width = 90

    for name, table in sheets:
        _table_sheet(wb, name, table, look)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- rapports conçus
PAPER_SIZES = {"A4": 9, "A3": 8, "Letter": 1}
def _add_logo(ws, logo, anchor: str = "D1") -> None:
    """Logo du rapport dans la feuille ``ws`` (Pillow nécessaire, sinon avertissement)."""
    if not logo:
        return
    try:
        from openpyxl.drawing.image import Image  # nécessite Pillow
        ws.add_image(Image(logo), anchor)
    except ImportError:
        logger.warning("logo non intégré au classeur (Pillow absent) : %s", logo)


NOTE_FILLS = {"note": "EEF4FB", "alert": "FDECEA"}


class _FlatWriter:
    """Feuille « Rapport » d'un rapport conçu : une ligne par bloc. Chaque tableau du modèle a sa
    feuille, qui réunit toutes ses itérations derrière une colonne « Contexte » (titre englobant) ;
    chaque tableau d'une section prédéfinie a la sienne."""

    def __init__(self, wb, ws, data: ReportData, used: set[str]) -> None:
        self.wb, self.ws, self.data, self.used = wb, ws, data, used
        self.look = _Look(data)
        self.page = data.page
        self.row = 1
        self.anchors: dict[str, int] = {}
        self.tocs: list[tuple[int, object]] = []
        self.grouped: dict[str, _Sheet] = {}
        self.context = ""
        tpl = data.template
        accent = (getattr(tpl, "accent", "") if tpl is not None else "") or self.page.accent or "#1F3864"
        self.accent = accent.lstrip("#").upper()[:6]
        self.heading_colors = getattr(tpl, "heading_colors", {}) if tpl is not None else {}

    def put(self, col: int, value, **font):
        from openpyxl.styles import Alignment, Font
        cell = _put(self.ws, self.row, col, value)
        cell.alignment = Alignment(vertical="top", wrap_text=col > 1)
        if font or self.look.font_name:
            cell.font = Font(name=self.look.font_name, **font)
        return cell

    def header(self) -> None:
        """En-tête REQTRACK (titre, informations et logo) quand le rapport a une page de garde sans modèle."""
        h = self.data.header
        _add_logo(self.ws, h.get("logo"))
        self.put(1, h.get("title", ""), bold=True, size=14)
        self.row += 1
        for key in ("author", "date", "project", "version", "view"):
            if h.get(key):
                self.put(1, tr(f"report.header.{key}"), bold=True)
                self.put(2, h[key])
                self.row += 1
        self.row += 1

    def blocks(self, blocks) -> None:
        for b in blocks:
            self.block(b)

    def block(self, b) -> None:
        from openpyxl.styles import Alignment, PatternFill
        from openpyxl.worksheet.pagebreak import Break
        if isinstance(b, HeadingBlock):
            color = self.heading_colors.get(b.level) or self.accent
            cell = self.put(1, b.label, bold=True, size={1: 14, 2: 12}.get(b.level, 11), color=color.lstrip("#"))
            cell.alignment = Alignment(indent=max(b.level - 1, 0), vertical="top")
            self.anchors[b.anchor] = self.row
            self.context = b.label
            self.row += 1
        elif isinstance(b, ParagraphBlock):
            italic = b.style in ("caption", "more", "quote")
            cell = self.put(2, ("• " if b.style == "bullet" else "") + str(b.text), italic=italic,
                            bold=b.style == "alert")
            if b.style in NOTE_FILLS:
                cell.fill = PatternFill("solid", start_color=NOTE_FILLS[b.style], end_color=NOTE_FILLS[b.style])
            self.row += 1
        elif isinstance(b, FieldsBlock):
            for label, value, status in b.rows:
                label_cell = self.put(1, label, bold=True)
                label_cell.fill = self.look.head_fill
                value_cell = self.put(2, value)
                if self.look.fills.get(status):
                    value_cell.fill = self.look.fills[status]
                self.row += 1
        elif isinstance(b, TableBlk):
            self.grouped_table(b)
        elif isinstance(b, RichBlock):
            self.put(2, str(b.text))
            self.row += 1
        elif isinstance(b, ImageData):
            self.put(2, tr("report.designed.image", name=b.caption or b.name), italic=True)
            self.row += 1
        elif isinstance(b, PageBreakBlock):
            self.ws.row_breaks.append(Break(id=self.row - 1))
        elif isinstance(b, TocBlock):
            self.put(1, b.title, bold=True)
            self.row += 1
            self.tocs.append((self.row, b))
            self.row += len(b.entries) + 1
        elif isinstance(b, ColumnsBlock):
            for _width, inner in b.columns:
                self.blocks(inner)
        elif isinstance(b, LayoutBlock):
            self.blocks(b.blocks)
        elif isinstance(b, EmbeddedBlock):
            for text in b.section.paragraphs:
                self.put(2, text)
                self.row += 1
            tables = list(b.section.tables)
            if b.section.flow:
                tables.append(_flow_table(b.section))
            for table in tables:
                self.table(table, table.title or b.section.title)

    def table(self, table: Table, title: str) -> None:
        name = sheet_name(title or tr("report.sheet.table"), self.used)
        self.link_row(title, name, 1)
        _table_sheet(self.wb, name, table, self.look)

    def grouped_table(self, b) -> None:
        table = b.table
        key = b.path or f"#{len(self.grouped)}"
        sheet = self.grouped.get(key)
        if sheet is None:
            name = sheet_name(table.title or tr("report.sheet.table"), self.used)
            sheet = self.grouped[key] = _Sheet(self.wb, name, [tr("report.col.context")] + list(table.headers),
                                               self.look)
        self.link_row(table.title, sheet.name, sheet.row)
        for i, values in enumerate(table.rows):
            sheet.add([self.context] + list(values), table.status(i))

    def link_row(self, title: str, sheet: str, row: int) -> None:
        if title:
            self.put(1, title, italic=True)
        _link(self.put(2, tr("report.designed.see_sheet", name=sheet)), sheet, row)
        self.row += 1

    def finish(self) -> None:
        from openpyxl.styles import Alignment
        for sheet in self.grouped.values():
            sheet.finish()
        for start, toc in self.tocs:
            for k, entry in enumerate(toc.entries):
                cell = _put(self.ws, start + k, 1, entry.label)
                _link(cell, self.ws.title, self.anchors.get(entry.anchor, 1))
                cell.alignment = Alignment(indent=max(entry.level - 1, 0))
        self.ws.column_dimensions["A"].width = 45
        self.ws.column_dimensions["B"].width = 100


def _print_setup(ws, page, fields: dict[str, str] | None) -> None:
    """Mise en page d'impression : orientation, papier, ajustement à la largeur ; en-tête et pied de
    ``page`` sauf avec un modèle de document (``fields`` à ``None``)."""
    ws.page_setup.orientation = "landscape" if page.landscape else "portrait"
    ws.page_setup.paperSize = PAPER_SIZES.get(page.size, 9)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    if fields is None:
        return
    for text, target in ((page.header, ws.oddHeader.left), (page.footer, ws.oddFooter.right)):
        if text:
            for key, value in fields.items():
                text = text.replace("{" + key + "}", value)
            text = text.replace("&", "&&").replace("{pages}", "&N").replace("{page}", "&P")
            target.text = cell_text(text)[:240]


def _designed_xlsx(data: ReportData) -> bytes:
    openpyxl = require("openpyxl")
    wb = openpyxl.Workbook()
    used: set[str] = set()
    ws = wb.active
    if data.template is not None:
        ws.title = sheet_name(tr("report.sheet.cover"), used)
        _cover_sheet(ws, data)
        ws = wb.create_sheet()
    ws.title = sheet_name(tr("report.sheet.report"), used)
    writer = _FlatWriter(wb, ws, data, used)
    if data.template is None and data.page.cover:
        writer.header()
    writer.blocks(data.blocks)
    writer.finish()
    for sheet in wb.worksheets:
        _print_setup(sheet, data.page, data.fields if data.template is None else None)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_xlsx(data: ReportData, path) -> Path:
    return guard.atomic_write_bytes(path, xlsx_bytes(data))
