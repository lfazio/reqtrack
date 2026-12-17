"""Rendu DOCX (SDD_REQTRACK_FR_0380_a, SDD_REQTRACK_FR_0730_a), par python-docx.

Titre (style ``Title``), tableau d'en-tête, logo, ``Heading 1`` par section, tableaux
``Table Grid`` à en-tête gras et ombré, ombrage des lignes selon leur statut, section en
orientation paysage pour les sections qui le demandent. Le contenu riche d'un élément (tableaux,
images) est restitué dans sa cellule ou sous son titre dans la présentation d'un document. Le
document est produit en mémoire puis écrit par la garde (écriture atomique).

Rapports conçus (SDD_REQTRACK_FR_0810_a) et modèle de document (SDD_REQTRACK_FR_0840_a) :
``DesignedDocx`` part d'un document vierge mis en page selon ``PageLayout`` (format, marges,
orientation, en-tête et pied à champs ``PAGE`` et ``NUMPAGES``, page de garde REQTRACK), ou du
modèle de document Word (page de garde, styles, en-têtes et pieds du modèle). Il rend les blocs :
sommaire par champ ``TOC``, titres numérotés, fiches, tableaux stylés à en-tête répété, colonnes
en tableau sans bordure, sections de mise en page, sections prédéfinies. Les fonds de statut sont
toujours gardés. Un rapport à sections rendu avec un modèle passe aussi par ce rendu.
"""
from __future__ import annotations

import io
from pathlib import Path

from .. import guard
from ..compat import require
from ..core.richtext import ImageBlock, TableBlock, TextBlock, cell_blocks, unavailable_label
from ..i18n import tr
from ..log import logger
from .model import (ColumnsBlock, EmbeddedBlock, FieldsBlock, FlowElement, FlowHeading, HeadingBlock, ImageData,
                    LayoutBlock, PageBreakBlock, PageLayout, ParagraphBlock, ReportData, RichBlock, RichText,
                    Section, Table, TocBlock, clean_text)
from .model import TableBlock as TableBlk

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


def _flow(doc, flow, base: int = 2, heading=None) -> None:
    """Présentation d'un document ; ``heading(conteneur, texte, niveau)`` ajoute un titre (par défaut
    le style « Heading N » de python-docx)."""
    from docx.shared import Pt
    for item in flow:
        if isinstance(item, FlowHeading):
            level = min(base + max(item.level, 0), 9)
            if heading is None:
                doc.add_heading(clean_text(item.text), level=level)
            else:
                heading(doc, clean_text(item.text), level)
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
    if data.blocks is not None or data.template is not None:
        return DesignedDocx(data).render()
    docx = require("docx", "python-docx")
    from docx.enum.section import WD_SECTION
    from docx.shared import Cm
    doc = docx.Document()
    h = data.header
    if h.get("logo"):
        doc.add_picture(h["logo"], width=Cm(4))
    doc.add_heading(clean_text(h.get("title", "")), level=0)
    meta = [(tr(f"report.header.{k}"), str(h[k])) for k in ("author", "date", "project", "version", "view") if h.get(k)]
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


# --------------------------------------------------------------------------- rapports conçus
BAND_FILL = "F3F5F8"
DEFAULT_ACCENT = "1F3864"
BOX_STYLES = {"note": ("Encadré note", "EEF4FB", "2F75B5"), "alert": ("Encadré alerte", "FDECEA", "C00000")}
DEFAULT_STYLES = {"paragraph": "Normal", "quote": "Quote", "bullet": "List Bullet", "caption": "Caption",
                  "toc": "TOC Heading", "title": "Title"}
FIELDS_LABEL_CM = 3.5
HEADING_SIZES = {1: 16, 2: 13, 3: 12, 4: 11, 5: 11, 6: 11}
# éléments de w:settings qui suivent w:updateFields (ordre du schéma)
_AFTER_UPDATE_FIELDS = ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
                        "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
                        "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown",
                        "smartTagType", "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol",
                        "listSeparator")


def _hex(color: str, default: str = DEFAULT_ACCENT) -> str:
    value = (color or "").strip().lstrip("#")
    return value.upper() if len(value) == 6 and all(c in "0123456789abcdefABCDEF" for c in value) else default


def _el(tag: str, **attrs):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    element = OxmlElement(tag)
    for key, value in attrs.items():
        element.set(qn(f"w:{key}"), str(value))
    return element


def _field_run(paragraph, instr: str, cached: str = "1") -> None:
    """Champ simple (``PAGE``, ``NUMPAGES``) avec son résultat provisoire."""
    fld = _el("w:fldSimple", instr=instr)
    run = _el("w:r")
    text = _el("w:t")
    text.text = cached
    run.append(text)
    fld.append(run)
    paragraph._p.append(fld)


def _complex_field(paragraph, kind: str, instr: str = "") -> None:
    """Morceau d'un champ complexe : ``begin`` (avec son instruction), ``separate`` ou ``end``."""
    from docx.oxml.ns import qn
    run = paragraph.add_run()
    run._r.append(_el("w:fldChar", fldCharType=kind))
    if kind == "begin" and instr:
        code = paragraph.add_run()._r
        text = _el("w:instrText")
        text.set(qn("xml:space"), "preserve")
        text.text = f" {instr} "
        code.append(text)
        paragraph.add_run()._r.append(_el("w:fldChar", fldCharType="separate"))


def _update_fields_on_open(doc) -> None:
    """``w:updateFields`` : Word recalcule le sommaire et les numéros de page à l'ouverture."""
    from docx.oxml.ns import qn
    settings = doc.settings.element
    for old in settings.findall(qn("w:updateFields")):
        settings.remove(old)
    element = _el("w:updateFields", val="true")
    for child in settings:
        if child.tag in {qn(f"w:{name}") for name in _AFTER_UPDATE_FIELDS}:
            child.addprevious(element)
            return
    settings.append(element)


def _table_borders(table, kind: str) -> None:
    """Bordures explicites : ``grid`` (toutes), ``plain`` (horizontales), ``none`` (aucune)."""
    from docx.oxml.ns import qn
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    borders = _el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        visible = kind == "grid" or (kind == "plain" and side in ("top", "bottom", "insideH"))
        borders.append(_el(f"w:{side}", val="single", sz=4, space=0, color="A6A6A6") if visible
                       else _el(f"w:{side}", val="nil"))
    tbl_pr.append(borders)


def _table_look(table, first_row: bool, first_col: bool, bands: bool) -> None:
    from docx.oxml.ns import qn
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblLook")):
        tbl_pr.remove(old)
    tbl_pr.append(_el("w:tblLook", val="04A0", firstRow=int(first_row), lastRow=0, firstColumn=int(first_col),
                      lastColumn=0, noHBand=int(not bands), noVBand=1))


def _set_widths(table, widths_cm: list[float]) -> None:
    """Largeurs fixes : grille (``tblGrid``) et chaque cellule."""
    from docx.oxml.ns import qn
    from docx.shared import Cm
    table.autofit = False
    grid = table._tbl.tblGrid
    for col, width in zip(grid.findall(qn("w:gridCol")), widths_cm):
        col.set(qn("w:w"), str(int(Cm(width).twips)))
    for row in table.rows:
        for cell, width in zip(row.cells, widths_cm):
            cell.width = Cm(width)


def _repeat_header(table) -> None:
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    tr_pr.append(_el("w:tblHeader", val="true"))


def column_widths(widths, count: int, available_cm: float) -> list[float]:
    """Largeurs en cm : valeurs relatives données (0 = automatique), le reste partagé également."""
    widths = [max(float(w or 0), 0) for w in (list(widths) + [0] * count)[:count]]
    known, free = sum(widths), widths.count(0)
    if free:
        share = (100 - known) / free if known < 100 else (known / (count - free))
        widths = [w or max(share, 1) for w in widths]
    total = sum(widths) or 1
    return [available_cm * w / total for w in widths]


def _is_cell(box) -> bool:
    return not hasattr(box, "sections")


def _fast_body_inserts() -> None:
    """Ajout d'un paragraphe ou d'un tableau au corps (``w:body``) en temps constant.

    python-docx place chaque ajout avant le ``w:sectPr`` final en parcourant tous les enfants du
    corps : un rapport de plusieurs milliers de fiches devient quadratique. Le ``sectPr`` du corps
    étant toujours son dernier enfant, l'ajout se fait juste avant lui (ou à la fin s'il est absent) :
    résultat identique, en temps constant. Installé une fois, au premier rendu DOCX."""
    from docx.oxml.document import CT_Body
    if getattr(CT_Body, "_reqtrack_fast_insert", False):
        return
    from docx.oxml.ns import qn
    sect_pr = qn("w:sectPr")

    def insert(self, child):
        try:
            last = self[-1]                    # accès au dernier enfant : temps constant avec lxml
        except IndexError:
            last = None
        if last is not None and last.tag == sect_pr:
            last.addprevious(child)
        else:
            self.append(child)
        return child

    CT_Body._insert_p = insert
    CT_Body._insert_tbl = insert
    CT_Body._reqtrack_fast_insert = True


class DesignedDocx:
    """Document Word d'un rapport conçu, ou d'un rapport à sections rendu avec un modèle."""

    def __init__(self, data: ReportData) -> None:
        docx = require("docx", "python-docx")
        _fast_body_inserts()
        self.data = data
        self.page = data.page or PageLayout()
        self.tpl = data.template
        self._usable: float | None = None                # largeur utile de la section courante (EMU)
        self._style_cache: dict = {}                     # (type de bloc, niveau) -> nom de style
        self._style_ids: dict = {}                       # (nom, nature) -> identifiant de style Word
        self._conditional: dict = {}                     # (style de tableau, partie) -> booléen
        if self.tpl is not None:
            from .doc_template import open_document
            self.doc = open_document(self.tpl, data.fields, data.warnings)
        else:
            self.doc = docx.Document()
            self._setup_page()
            self._setup_styles()
        self._header_footer()
        self.landscape = self._is_landscape(self.doc.sections[-1])

    # ------------------------------------------------------------------ page et styles
    @staticmethod
    def _is_landscape(section) -> bool:
        return section.page_width is not None and section.page_height is not None and \
            section.page_width > section.page_height

    def _setup_page(self) -> None:
        from docx.shared import Mm
        page = self.page
        section = self.doc.sections[0]
        width, height = page.page_mm(page.landscape)
        _set_orientation(section, page.landscape)
        section.page_width, section.page_height = Mm(width), Mm(height)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(section, side, Mm(page.margins_mm))

    def _setup_styles(self) -> None:
        from docx.shared import Pt, RGBColor
        page = self.page
        styles = self.doc.styles
        accent = RGBColor.from_string(_hex(page.accent))
        normal = styles["Normal"]
        if page.font:
            normal.font.name = page.font
        if page.font_size:
            normal.font.size = Pt(page.font_size)
        for name in ["Title"] + [f"Heading {n}" for n in range(1, 7)]:
            style = styles[name]
            style.font.color.rgb = accent
            if page.font:
                style.font.name = page.font

    def _usable_emu(self) -> int:
        """Largeur utile de la dernière section, relue seulement après un changement de section
        (``doc.sections`` parcourt tout le corps)."""
        if self._usable is None:
            section = self.doc.sections[-1]
            self._usable = int(section.page_width - section.left_margin - section.right_margin)
        return self._usable

    def _usable_cm(self) -> float:
        return max(self._usable_emu() / 360000, 4.0)

    def _header_footer(self) -> None:
        """En-tête et pied de ``page`` ; ceux du modèle l'emportent. Absents de la page de garde."""
        page, tpl = self.page, self.tpl
        header = page.header if tpl is None or not tpl.has_header else ""
        footer = page.footer if tpl is None or not tpl.has_footer else ""
        if not header and not footer:
            return
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        section = self.doc.sections[-1]
        cover = (page.cover and tpl is None) or (tpl is not None and tpl.cover_size and not tpl.cover_section)
        if cover:
            section.different_first_page_header_footer = True
        if header:
            self._field_paragraph(section.header.paragraphs[0], header)
        if footer:
            paragraph = section.footer.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            self._field_paragraph(paragraph, footer)

    def _field_paragraph(self, paragraph, text: str) -> None:
        import re
        for part in re.split(r"(\{pages?\})", text):
            if part == "{page}":
                _field_run(paragraph, "PAGE")
            elif part == "{pages}":
                _field_run(paragraph, "NUMPAGES")
            elif part:
                for key, value in self.data.fields.items():
                    part = part.replace("{" + key + "}", value)
                paragraph.add_run(clean_text(part))

    def style(self, key: str, level: int = 0) -> str | None:
        """Style du modèle associé au type de bloc, sinon style REQTRACK s'il existe dans le document."""
        if (key, level) not in self._style_cache:
            self._style_cache[(key, level)] = self._find_style(key, level)
        return self._style_cache[(key, level)]

    def _find_style(self, key: str, level: int) -> str | None:
        if self.tpl is not None:
            from .doc_template import style_for
            name = style_for(self.tpl, self.page, key, level)
            if name:
                return name
        if key == "heading":
            name = f"Heading {min(max(level, 1), 9)}"
        elif key == "table":
            name = "Table Grid"
        elif key in BOX_STYLES:
            return self._box_style(key)
        else:
            name = DEFAULT_STYLES.get(key, "")
        return name if name and self._has_style(name) else None

    def _has_style(self, name: str) -> bool:
        try:
            self.doc.styles[name]
            return True
        except KeyError:
            return False

    def _box_style(self, key: str) -> str:
        """Style « Encadré note » ou « Encadré alerte », créé au besoin : fond et bordure gauche."""
        from docx.enum.style import WD_STYLE_TYPE
        name, fill, border = BOX_STYLES[key]
        if self._has_style(name):
            return name
        style = self.doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = self.doc.styles["Normal"]
        p_pr = style.element.get_or_add_pPr()
        borders = _el("w:pBdr")
        borders.append(_el("w:left", val="single", sz=24, space=6, color=border))
        p_pr.append(borders)
        p_pr.append(_el("w:shd", val="clear", color="auto", fill=fill))
        return name

    def _style_has(self, name: str | None, part: str) -> bool:
        """Le style de tableau porte-t-il une mise en forme conditionnelle (``firstRow``, ``firstCol``) ?"""
        if not name:
            return False
        if (name, part) not in self._conditional:
            try:
                element = self.doc.styles[name].element
            except KeyError:
                self._conditional[(name, part)] = False
            else:
                from docx.oxml.ns import qn
                self._conditional[(name, part)] = any(child.get(qn("w:type")) == part
                                                      for child in element.findall(qn("w:tblStylePr")))
        return self._conditional[(name, part)]

    def _style_id(self, name: str, kind: str = "paragraph") -> str | None:
        """Identifiant Word d'un style nommé (``None`` pour le style par défaut), mis en cache :
        python-docx le recherche à chaque affectation."""
        if (name, kind) not in self._style_ids:
            from docx.enum.style import WD_STYLE_TYPE
            nature = WD_STYLE_TYPE.TABLE if kind == "table" else WD_STYLE_TYPE.PARAGRAPH
            self._style_ids[(name, kind)] = self.doc.styles.get_style_id(name, nature)
        return self._style_ids[(name, kind)]

    def _par(self, box, text: str = "", style: str | None = None):
        """Paragraphe ajouté à ``box`` avec le style nommé ``style`` (identifiant mis en cache)."""
        paragraph = box.add_paragraph(text)
        if style:
            paragraph._p.style = self._style_id(style)
        return paragraph

    # ------------------------------------------------------------------ rendu
    def render(self) -> bytes:
        doc = self.doc
        if self.data.blocks is not None:
            if self.tpl is None and self.page.cover:
                self._cover()
            self.blocks(doc, self.data.blocks)
        else:
            for section in self.data.sections:
                self._sectioned(section)
        if any(isinstance(b, TocBlock) for b in self.data.blocks or ()):
            _update_fields_on_open(doc)
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    def _cover(self) -> None:
        """Page de garde REQTRACK : logo, titre, tableau d'en-tête, saut de page."""
        from docx.shared import Cm
        doc, h = self.doc, self.data.header
        if h.get("logo"):
            doc.add_picture(h["logo"], width=Cm(4))
        doc.add_heading(clean_text(h.get("title", "")), level=0)
        meta = [(tr(f"report.header.{k}"), str(h[k])) for k in ("author", "date", "project", "version", "view") if h.get(k)]
        if meta:
            self.fields(doc, FieldsBlock([(label, value, None) for label, value in meta]))
        doc.add_page_break()

    def _sectioned(self, section: Section) -> None:
        """Section d'un rapport à sections, aux styles du modèle ; l'orientation vaut jusqu'à la suivante."""
        if section.landscape != self.landscape:
            self._switch(section.landscape)
        self.heading(self.doc, clean_text(section.title), 1)
        self.section_content(self.doc, section, 2)

    def _switch(self, landscape: bool, new_page: bool = True):
        """Nouvelle section Word, dans l'orientation demandée ; rend l'orientation précédente."""
        from docx.enum.section import WD_SECTION
        previous = self.landscape
        new = self.doc.add_section(WD_SECTION.NEW_PAGE if new_page or landscape != previous else
                                   WD_SECTION.CONTINUOUS)
        new.different_first_page_header_footer = False
        _set_orientation(new, landscape)
        self.landscape = landscape
        self._usable = None
        return previous

    def blocks(self, box, blocks) -> None:
        in_cell = _is_cell(box)
        i = 0
        while i < len(blocks):
            b = blocks[i]
            nxt = blocks[i + 1] if i + 1 < len(blocks) else None
            # section prédéfinie en paysage : la nouvelle section commence avant son titre
            if not in_cell and isinstance(b, HeadingBlock) and isinstance(nxt, EmbeddedBlock) \
                    and nxt.section.landscape and not self.landscape:
                previous = self._switch(True)
                self.block(box, b)
                self.section_content(box, nxt.section, nxt.level + 1)
                self._switch(previous)
                i += 2
                continue
            self.block(box, b)
            i += 1

    def block(self, box, b) -> None:
        in_cell = _is_cell(box)
        if isinstance(b, HeadingBlock):
            self.heading(box, clean_text(b.label), b.level)
        elif isinstance(b, ParagraphBlock):
            self.paragraph(box, b.text, b.style)
        elif isinstance(b, FieldsBlock):
            self.fields(box, b)
        elif isinstance(b, TableBlk):
            if b.table.title:
                self.paragraph(box, b.table.title, "caption")
            self.table(box, b.table)
        elif isinstance(b, RichBlock):
            if isinstance(b.text, RichText):
                _rich_blocks(box, b.text, max_cm=min(PAGE_IMAGE_CM, self._usable_cm()))
            else:
                self._par(box, clean_text(b.text), self.style("paragraph"))
        elif isinstance(b, ImageData):
            self.image(box, b)
        elif isinstance(b, PageBreakBlock):
            if not in_cell:
                self.doc.add_page_break()
        elif isinstance(b, TocBlock):
            self.toc(box, b)
        elif isinstance(b, ColumnsBlock):
            self.columns(box, b)
        elif isinstance(b, LayoutBlock):
            if in_cell or (b.landscape == self.landscape and not b.break_before):
                self.blocks(box, b.blocks)
            else:
                previous = self._switch(b.landscape, b.break_before)
                self.blocks(box, b.blocks)
                if b.landscape != previous:
                    self._switch(previous)
        elif isinstance(b, EmbeddedBlock):
            if b.section.landscape and not self.landscape and not in_cell:
                previous = self._switch(True)
                self.section_content(box, b.section, b.level + 1)
                self._switch(previous)
            else:
                self.section_content(box, b.section, b.level + 1)

    def heading(self, box, text: str, level: int) -> None:
        from docx.shared import Pt, RGBColor
        level = min(max(level, 1), 9)
        name = self.style("heading", level)
        if name:
            self._par(box, text, name)
            return
        run = box.add_paragraph().add_run(text)       # modèle sans style de titre : mise en forme directe
        run.bold = True
        run.font.size = Pt(HEADING_SIZES.get(level, 11))
        accent = self.tpl.accent if self.tpl is not None else self.page.accent
        run.font.color.rgb = RGBColor.from_string(_hex(accent))

    def paragraph(self, box, text, style: str = "normal") -> None:
        from docx.shared import Pt, RGBColor
        key = {"normal": "paragraph", "more": "paragraph"}.get(style, style)
        name = self.style(key)
        prefix = "• " if style == "bullet" and not name else ""
        p = self._par(box, style=name or self.style("paragraph"))
        if isinstance(text, RichText):
            first = True
            for block in text.blocks:
                if isinstance(block, TextBlock):
                    _runs(p if first else box.add_paragraph(style=p.style), block, text.store, CELL_IMAGE_CM)
                elif isinstance(block, TableBlock):
                    _rich_table(box, block.table, text.store)
                elif isinstance(block, ImageBlock):
                    _image_paragraph(box.add_paragraph(), block.image, text.store, PAGE_IMAGE_CM)
                first = False
            return
        run = p.add_run(prefix + clean_text(text))
        if style == "more" or (style in ("caption", "quote") and not name):
            run.italic = True
            if style == "more":
                run.font.color.rgb = RGBColor(0x77, 0x77, 0x77)
            if style == "caption" and not name:
                run.font.size = Pt(9)

    def _new_table(self, box, rows: int, cols: int, key: str):
        """Tableau au style du modèle (fiche ou tableau), sinon « Table Grid » ; bordures explicites
        pour le style « sobre » ou quand aucun style n'existe."""
        table = self._add_table(box, rows, cols)
        name = (self.style("fields") if key == "fields" else None) or self.style("table")
        if name:
            table._tbl.tblStyle_val = self._style_id(name, "table")
        if self.tpl is None and self.page.table_style == "plain":
            _table_borders(table, "plain")
        elif not name:
            _table_borders(table, "grid")
        return table, name

    def fields(self, box, b: FieldsBlock) -> None:
        from docx.shared import Pt
        if not b.rows:
            return
        table, name = self._new_table(box, len(b.rows), 2, "fields")
        own = self._style_has(name, "firstCol")
        _table_look(table, False, own, False)
        for row, (label, value, status) in zip(table.rows, b.rows):
            row.cells[0].text = clean_text(label)
            if not own:
                for run in row.cells[0].paragraphs[0].runs:
                    run.bold = True
                _shade(row.cells[0], HEADER_FILL)
            if isinstance(value, RichText):
                _rich_blocks(row.cells[1], value, row.cells[1].paragraphs[0], CELL_IMAGE_CM)
            else:
                row.cells[1].text = clean_text(value)
            if FILLS.get(status):
                _shade(row.cells[1], FILLS[status])
            if self.tpl is None:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.size = Pt(9)
        available = self._usable_cm() if not _is_cell(box) else max(box.width / 360000 if box.width else 8.0, 4.0)
        _set_widths(table, [FIELDS_LABEL_CM, max(available - FIELDS_LABEL_CM, 2.0)])
        self._spacer(box)

    def table(self, box, table: Table) -> None:
        from docx.shared import Pt
        n_cols = max(len(table.headers), 1)
        t, name = self._new_table(box, len(table.rows) + 1, n_cols, "table")
        own = self._style_has(name, "firstRow")
        bands = self.tpl is None and self.page.table_style == "bands"
        _table_look(t, True, False, bands or (self.tpl is not None))
        rows = list(t.rows)
        for cell, text in zip(rows[0].cells, table.headers):
            cell.text = clean_text(text)
            if not own:
                for run in cell.paragraphs[0].runs:
                    run.bold = True
                _shade(cell, HEADER_FILL)
        _repeat_header(t)
        for i, (row, values) in enumerate(zip(rows[1:], table.rows)):
            fill = FILLS.get(table.status(i)) or (BAND_FILL if bands and i % 2 else None)
            for cell, value in zip(row.cells, values):
                if isinstance(value, RichText):
                    _rich_blocks(cell, value, cell.paragraphs[0], CELL_IMAGE_CM)
                else:
                    cell.text = clean_text(value)
                if fill:
                    _shade(cell, fill)
        if self.tpl is None:
            size = Pt(8 if n_cols > 8 else 9)
            for row in rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.size = size
        if table.col_widths and any(table.col_widths):
            available = self._usable_cm() if not _is_cell(box) else max((box.width or 0) / 360000, 4.0)
            _set_widths(t, column_widths(table.col_widths, n_cols, available))
        self._spacer(box)

    def _add_table(self, box, rows: int, cols: int):
        """Tableau ajouté à ``box`` ; au corps du document, à la largeur utile mise en cache (python-docx
        la relit sinon dans ``doc.sections``, qui parcourt tout le corps)."""
        body = getattr(self.doc, "_body", None) if box is self.doc else None
        if body is not None and hasattr(body, "add_table"):
            from docx.shared import Emu
            return body.add_table(rows, cols, Emu(self._usable_emu()))
        return box.add_table(rows, cols)

    def _spacer(self, box) -> None:
        """Paragraphe vide après un tableau : deux tableaux consécutifs ne fusionnent pas."""
        box.add_paragraph()

    def image(self, box, b: ImageData) -> None:
        from docx.shared import Cm
        paragraph = box.add_paragraph()
        try:
            from docx.image.image import Image
            info = Image.from_blob(b.data)
            natural = info.px_width / (info.horz_dpi or 96) * 2.54
            width = b.width_mm / 10 if b.width_mm else min(natural, self._usable_cm())
            paragraph.add_run().add_picture(io.BytesIO(b.data), width=Cm(width))
        except Exception as exc:          # format refusé par python-docx (SVG…) : cadre de remplacement
            logger.warning("image %s non intégrée au DOCX : %s", b.name, exc)
            paragraph.add_run(clean_text(f"[{b.name or b.caption}]")).italic = True
        if b.caption:
            self.paragraph(box, b.caption, "caption")

    def toc(self, box, b: TocBlock) -> None:
        """Champ ``TOC`` dont le résultat provisoire liste les titres ; recalculé à l'ouverture."""
        from docx.shared import Cm
        if b.title:
            name = self.style("toc")
            if name:
                self._par(box, clean_text(b.title), name)
            else:
                box.add_paragraph().add_run(clean_text(b.title)).bold = True
        first = box.add_paragraph()
        _complex_field(first, "begin", f'TOC \\o "1-{self.page.toc_depth}" \\h \\z \\u')
        paragraph = first
        for k, entry in enumerate(b.entries):
            if k:
                paragraph = box.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.6 * (min(entry.level, 4) - 1))
            paragraph.add_run(clean_text(entry.label))
        _complex_field(paragraph, "end")

    def columns(self, box, b: ColumnsBlock) -> None:
        if not b.columns:
            return
        t = self._add_table(box, 1, len(b.columns))
        _table_borders(t, "none")
        available = self._usable_cm() if not _is_cell(box) else max((box.width or 0) / 360000, 4.0)
        _set_widths(t, column_widths([w for w, _inner in b.columns], len(b.columns), available))
        for cell, (_w, inner) in zip(t.rows[0].cells, b.columns):
            self._fill_cell(cell, inner)
        self._spacer(box)

    def _fill_cell(self, cell, blocks) -> None:
        """Blocs dans une cellule : le paragraphe vide initial retiré s'il ne sert pas ; une cellule
        finit toujours par un paragraphe."""
        from docx.oxml.ns import qn
        first = cell.paragraphs[0]
        self.blocks(cell, blocks)
        content = [c for c in cell._tc if c.tag in (qn("w:p"), qn("w:tbl"))]
        if len(content) > 1 and first._p is content[0] and not first.text and not first.runs:
            cell._tc.remove(first._p)
            content.pop(0)
        if content and content[-1].tag == qn("w:tbl"):
            cell.add_paragraph()

    def section_content(self, box, section: Section, table_level: int) -> None:
        """Section prédéfinie : paragraphes, présentation, tableaux (titres au niveau ``table_level``)."""
        for text in section.paragraphs:
            self._par(box, clean_text(text), self.style("paragraph"))
        _flow(box, section.flow, base=table_level, heading=self.heading)
        for table in section.tables:
            if table.title:
                self.heading(box, clean_text(table.title), table_level)
            self.table(box, table)


def render_docx(data: ReportData, path) -> Path:
    return guard.atomic_write_bytes(path, docx_bytes(data))
