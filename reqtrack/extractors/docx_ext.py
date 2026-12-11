"""Extracteur DOCX (SDD_REQTRACK_FR_0120_a, SDD_REQTRACK_FR_0570_a, SDD_REQTRACK_FR_0580_a,
SDD_REQTRACK_FR_0680_a).

Parcourt le corps du document dans l'ordre (paragraphes et tableaux, tableaux imbriqués
compris). Chaque cellule commence sur sa propre ligne ; les cellules fusionnées ne sont
restituées qu'une fois. Le texte de chaque paragraphe est calculé à partir du XML, en tenant
compte des modifications suivies, qui ne sont jamais acceptées ni refusées : le document n'est
qu'ouvert en lecture. Options :

* ``style_prefix`` (bool) : préfixe chaque paragraphe par ``[[Nom du style]] `` ;
* ``headers_footers`` (bool) : ajoute en-têtes (début) et pieds de page (fin) ;
* ``revisions`` (``final`` par défaut, ou ``original``) : version analysée ;
* ``heading_styles`` (expression) : noms de style des titres, groupe ``level`` facultatif ;
* ``images`` (bool, vrai par défaut) : relève les images.

La structure des tableaux de premier niveau (cellules, fusions, lignes d'en-tête) et les images
(contenu, format, dimensions, texte de remplacement) sont relevées à côté du texte, qu'elles ne
modifient pas.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from ..compat import require
from ..core.model import (DEFAULT_HEADING_STYLES, Heading, ImageRef, Location, Revision, RichTable, TableCell,
                          TextBuilder, TextSource, split_number)
from ..log import logger

HEADER_STYLE = "En-tête"
FOOTER_STYLE = "Pied de page"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
V = "{urn:schemas-microsoft-com:vml}"
O = "{urn:schemas-microsoft-com:office:office}"
EMU_PER_PIXEL = 9525                      # 914 400 EMU par pouce, 96 pixels par pouce
CSS_UNITS = {"pt": 96 / 72, "px": 1.0, "in": 96.0, "cm": 96 / 2.54, "mm": 96 / 25.4, "pc": 16.0}
_IMAGES = (W + "drawing", W + "pict", W + "object")
BODY_TEXT_LEVEL = 9                       # w:outlineLvl 9 : corps de texte, pas un titre

# Éléments parcourus comme du contenu en ligne (python-docx ne lit que w:r et w:hyperlink).
_CONTAINERS = {W + n for n in ("hyperlink", "smartTag", "customXml", "fldSimple", "dir", "bdo", "sdtContent")}
# Révisions : (nature, version dans laquelle le contenu figure).
_REVISIONS = {W + "ins": ("insertion", "final"), W + "moveTo": ("déplacement", "final"),
              W + "del": ("suppression", "original"), W + "moveFrom": ("déplacement", "original")}


def _alternate(element):
    """Branche lue d'un ``mc:AlternateContent`` : ``mc:Choice`` s'il porte une image, sinon ``mc:Fallback``."""
    for branch in (element.find(MC + "Choice"), element.find(MC + "Fallback")):
        if branch is not None and any(c.tag in _IMAGES for c in branch.iterchildren()):
            return branch
    return None


def _run_text(run, parts: list[str], on_image=None) -> None:
    for child in run.iterchildren():
        tag = child.tag
        if on_image is not None and tag in _IMAGES:
            on_image(child)
        elif on_image is not None and tag == MC + "AlternateContent":
            branch = _alternate(child)
            if branch is not None:
                for sub in branch.iterchildren():
                    if sub.tag in _IMAGES:
                        on_image(sub)
                        break
        elif tag in (W + "t", W + "delText"):
            parts.append(child.text or "")
        elif tag in (W + "tab", W + "ptab"):
            parts.append("\t")
        elif tag == W + "cr":
            parts.append("\n")
        elif tag == W + "br":
            if child.get(W + "type", "textWrapping") == "textWrapping":
                parts.append("\n")
        elif tag == W + "noBreakHyphen":
            parts.append("-")


def paragraph_text(p_element, version: str = "final", images: list | None = None) -> tuple[str, list[Revision]]:
    """Texte d'un paragraphe (élément ``w:p``) dans la version demandée et révisions rencontrées,
    positionnées dans ce texte ; un passage exclu de la version donne une étendue nulle.

    Si ``images`` est une liste, chaque image de la version analysée y est ajoutée sous la forme
    (position dans le texte, nœud ``w:drawing`` / ``w:pict`` / ``w:object``)."""
    parts: list[str] = []
    revisions: list[Revision] = []
    on_image = None if images is None else (lambda node: images.append((size(), node)))

    def size() -> int:
        if len(parts) > 1:
            joined = "".join(parts)
            parts[:] = [joined]
        return len(parts[0]) if parts else 0

    def walk(element) -> None:
        for child in element.iterchildren():
            tag = child.tag
            if tag == W + "r":
                _run_text(child, parts, on_image)
            elif tag in _CONTAINERS:
                walk(child)
            elif tag == W + "sdt":
                content = child.find(W + "sdtContent")
                if content is not None:
                    walk(content)
            elif tag in _REVISIONS:
                kind, shown_in = _REVISIONS[tag]
                start = size()
                if shown_in == version:
                    walk(child)
                end = size()
                revisions.append(Revision(kind, child.get(W + "author", ""), child.get(W + "date", ""),
                                          start, end))

    walk(p_element)
    return "".join(parts), revisions


def _int_attr(element, path: str) -> int | None:
    found = element.find(path) if element is not None else None
    if found is None:
        return None
    try:
        return int(found.get(W + "val"))
    except (TypeError, ValueError):
        return None


class _Numbering:
    """Numérotation automatique des titres (listes à plusieurs niveaux de ``numbering.xml``) :
    formats décimal, lettres et chiffres romains, valeur de départ et gabarit ``%1.%2``. Le texte
    capturé n'est pas modifié : le numéro ne sert qu'à nommer la section."""

    FORMATS = {
        "decimal": str,
        "decimalZero": lambda n: f"{n:02d}",
        "upperLetter": lambda n: _letters(n).upper(),
        "lowerLetter": lambda n: _letters(n),
        "upperRoman": lambda n: _roman(n),
        "lowerRoman": lambda n: _roman(n).lower(),
    }

    def __init__(self, document) -> None:
        self.nums: dict[str, str] = {}                      # numId → abstractNumId
        self.levels: dict[tuple[str, int], tuple[str, str, int]] = {}  # (abstrait, niveau) → (format, gabarit, départ)
        self.counters: dict[str, dict[int, int]] = {}
        try:
            root = document.part.numbering_part.element
        except (KeyError, NotImplementedError, AttributeError):
            return
        for num in root.iterchildren(W + "num"):
            abstract = num.find(W + "abstractNumId")
            if abstract is not None:
                self.nums[num.get(W + "numId")] = abstract.get(W + "val")
        for abstract in root.iterchildren(W + "abstractNum"):
            aid = abstract.get(W + "abstractNumId")
            for lvl in abstract.iterchildren(W + "lvl"):
                fmt = lvl.find(W + "numFmt")
                text = lvl.find(W + "lvlText")
                start = _int_attr(lvl, W + "start")
                self.levels[(aid, int(lvl.get(W + "ilvl", "0")))] = (
                    fmt.get(W + "val") if fmt is not None else "decimal",
                    text.get(W + "val") if text is not None else "",
                    1 if start is None else start)

    def number(self, num_id: str | None, ilvl: int) -> str:
        """Fait avancer le compteur du niveau et renvoie le numéro formaté."""
        aid = self.nums.get(num_id or "")
        if aid is None or num_id == "0" or (aid, ilvl) not in self.levels:
            return ""
        counters = self.counters.setdefault(aid, {})
        fmt, template, start = self.levels[(aid, ilvl)]
        counters[ilvl] = counters.get(ilvl, start - 1) + 1
        for deeper in [k for k in counters if k > ilvl]:
            del counters[deeper]

        def value(match: re.Match) -> str:
            level = int(match.group(1)) - 1
            lfmt, _tpl, lstart = self.levels.get((aid, level), ("decimal", "", 1))
            n = counters.get(level, lstart)
            return self.FORMATS.get(lfmt, lambda _n: "")(n)

        return re.sub(r"%(\d)", value, template).strip().rstrip(".")


def _letters(n: int) -> str:
    out = ""
    while n > 0:
        n, rest = divmod(n - 1, 26)
        out = chr(97 + rest) + out
    return out


def _roman(n: int) -> str:
    out = ""
    for value, digits in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                          (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + digits, n - value
    return out


def _flag(value, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "non", "no", "off", "")
    return bool(value)


def _css_length(style: str, name: str) -> int:
    """Longueur ``name`` d'un style VML (``width:120pt;height:40pt``) en pixels à 96 ppp."""
    m = re.search(rf"(?:^|;)\s*{name}\s*:\s*([\d.]+)\s*([a-z]*)", style or "", re.IGNORECASE)
    if not m:
        return 0
    try:
        return round(float(m.group(1)) * CSS_UNITS.get(m.group(2).lower() or "px", 1.0))
    except ValueError:
        return 0


def _header_row(tr) -> bool:
    trpr = tr.find(W + "trPr")
    flag = trpr.find(W + "tblHeader") if trpr is not None else None
    return flag is not None and flag.get(W + "val", "true").lower() not in ("0", "false", "off")


class _Walker:
    def __init__(self, document, options: dict) -> None:
        self.builder = TextBuilder()
        self.with_images = _flag(options.get("images"), True)
        self.table_depth = 0
        # Cellule de tableau de premier niveau en cours : (position de début de son texte, images)
        self.cell: tuple[int, list[ImageRef]] | None = None
        self.prefix = bool(options.get("style_prefix", False))
        self.version = str(options.get("revisions") or "final")
        self.heading_styles = re.compile(str(options.get("heading_styles") or DEFAULT_HEADING_STYLES),
                                         re.IGNORECASE)
        self.counter = 0
        self.numbering = _Numbering(document)
        # Par identifiant de style du paragraphe (w:pStyle, None : style par défaut) : nom du style et
        # (niveau hiérarchique, numId, ilvl). python-docx résout le style à chaque accès en parcourant
        # tous les styles du document lorsque le paragraphe n'en déclare aucun : une seule résolution
        # par identifiant évite ce coût, proportionnel au nombre de paragraphes.
        self._styles: dict[str | None, tuple[str | None, tuple[int | None, str | None, int | None]]] = {}
        docx_text = require("docx.text.paragraph", "python-docx")
        docx_table = require("docx.table", "python-docx")
        self.Paragraph = docx_text.Paragraph
        self.Table = docx_table.Table
        self.Cell = docx_table._Cell

    # ------------------------------------------------------------------ titres
    def _style(self, par) -> tuple[str | None, tuple[int | None, str | None, int | None]]:
        """Nom du style du paragraphe et (niveau hiérarchique, numId, ilvl) hérités de ses styles de base."""
        style_id = par._p.style
        if style_id in self._styles:
            return self._styles[style_id]
        try:
            style = par.style
        except (KeyError, ValueError, AttributeError):
            style = None
        level = num_id = ilvl = None
        current, depth = style, 0
        while current is not None and depth < 20:
            ppr = current.element.find(W + "pPr")
            if ppr is not None:
                if level is None:
                    level = _int_attr(ppr, W + "outlineLvl")
                numpr = ppr.find(W + "numPr")
                if numpr is not None and num_id is None:
                    nid = numpr.find(W + "numId")
                    num_id = nid.get(W + "val") if nid is not None else None
                    ilvl = _int_attr(numpr, W + "ilvl")
            current, depth = getattr(current, "base_style", None), depth + 1
        info = (style.name if style is not None else None, (level, num_id, ilvl))
        self._styles[style_id] = info
        return info

    def _heading(self, par, style: str | None, text: str) -> Heading | None:
        ppr = par._p.find(W + "pPr")
        s_level, s_num, s_ilvl = self._style(par)[1]
        outline = _int_attr(ppr, W + "outlineLvl")
        if outline is None:
            outline = s_level
        level = None
        m = self.heading_styles.search(style or "") if style else None
        if m:
            group = m.groupdict().get("level")
            level = int(group) if group and group.isdigit() else (outline + 1 if outline is not None else 1)
        elif outline is not None and outline < BODY_TEXT_LEVEL:
            level = outline + 1
        # numérotation automatique : propre au paragraphe, sinon celle du style
        numpr = ppr.find(W + "numPr") if ppr is not None else None
        num_id, ilvl = s_num, s_ilvl
        if numpr is not None:
            nid = numpr.find(W + "numId")
            num_id = nid.get(W + "val") if nid is not None else num_id
            p_ilvl = _int_attr(numpr, W + "ilvl")
            ilvl = p_ilvl if p_ilvl is not None else ilvl
        auto = ""
        if num_id:
            auto = self.numbering.number(num_id, ilvl if ilvl is not None else max((level or 1) - 1, 0))
        if level is None or not text.strip():
            return None
        number, title = split_number(text)
        return Heading(0, level, auto or number, title if not auto else " ".join(text.split()))

    # ------------------------------------------------------------------ images
    def _image(self, par, node, offset: int) -> ImageRef | None:
        """Image désignée par un nœud ``w:drawing`` (DrawingML) ou ``w:pict`` / ``w:object`` (VML) ;
        None pour une image liée, absente ou illisible."""
        alt = name = ""
        width = height = 0
        if node.tag == W + "drawing":
            blip = next(node.iter(A + "blip"), None)
            rid = blip.get(R + "embed") if blip is not None else None
            extent = next(node.iter(WP + "extent"), None)
            if extent is not None:
                try:
                    width = round(int(extent.get("cx", "0")) / EMU_PER_PIXEL)
                    height = round(int(extent.get("cy", "0")) / EMU_PER_PIXEL)
                except ValueError:
                    pass
            doc_pr = next(node.iter(WP + "docPr"), None)
            if doc_pr is not None:
                alt = (doc_pr.get("descr") or doc_pr.get("title") or "").strip()
                name = (doc_pr.get("name") or "").strip()
        else:
            data = next(node.iter(V + "imagedata"), None)
            rid = data.get(R + "id") if data is not None else None
            shape = next(node.iter(V + "shape"), None)
            if shape is not None:
                style = shape.get("style", "")
                width, height = _css_length(style, "width"), _css_length(style, "height")
                alt = (shape.get("alt") or "").strip()
            if not alt and data is not None:
                alt = (data.get(O + "title") or "").strip()
        if not rid:
            return None
        try:
            part = par.part.related_parts[rid]
            blob = part.blob
        except (KeyError, AttributeError, ValueError) as exc:
            logger.warning("image %s illisible : %s", rid, exc)
            return None
        if not blob:
            return None
        sha = hashlib.sha256(blob).hexdigest()
        self.builder.add_image_data(sha, blob)
        partname = str(getattr(part, "partname", "") or "").rsplit("/", 1)[-1]
        return ImageRef(offset, sha, str(getattr(part, "content_type", "") or ""), width, height, alt,
                        name or partname)

    # ------------------------------------------------------------------ parcours
    def paragraph(self, par, style_override: str | None = None, headings: bool = True) -> None:
        self.counter += 1
        style = style_override or self._style(par)[0]
        found: list | None = [] if self.with_images else None
        text, revisions = paragraph_text(par._p, self.version, found)
        heading = self._heading(par, style, text) if headings else None
        shift = 0
        if self.prefix and style:
            shift = len(f"[[{style}]] ")
            text = f"[[{style}]] {text}"
            revisions = [r.shifted(shift) for r in revisions]
            if heading is not None:
                heading = Heading(shift, heading.level, heading.number, heading.title)
        base = self.builder.pos + shift
        self.builder.add(text, Location(paragraph=self.counter, style=style), revisions, heading)
        for pos, node in found or ():
            image = self._image(par, node, base + pos)
            if image is None:
                continue
            if self.cell is not None:
                cell_start, cell_images = self.cell
                cell_images.append(image.shifted(-cell_start))
            else:
                self.builder.add_image(image)

    def blocks(self, container_element, parent) -> None:
        """Parcourt les enfants w:p / w:tbl (et contrôles de contenu w:sdt) dans l'ordre."""
        for child in container_element.iterchildren():
            if child.tag == W + "p":
                self.paragraph(self.Paragraph(child, parent))
            elif child.tag == W + "tbl":
                self.table(self.Table(child, parent))
            elif child.tag == W + "sdt":
                content = child.find(W + "sdtContent")
                if content is not None:
                    self.blocks(content, parent)

    def table(self, table) -> None:
        """Chaque cellule commence sur sa propre ligne, une seule fois : une cellule fusionnée
        horizontalement (``w:gridSpan``) n'est lue qu'une fois et la cellule de continuation d'une
        fusion verticale (``w:vMerge``) n'est pas relue. Un tableau de premier niveau est aussi
        enregistré avec sa structure ; un tableau imbriqué reste du texte de sa cellule."""
        top = self.table_depth == 0
        self.table_depth += 1
        start = self.builder.pos
        rows: list[list[list]] = []                  # [texte, colspan, rowspan, images]
        spans: list[tuple[int, int]] = []
        header_rows, header_open = 0, True
        origin: dict[int, tuple[int, int]] = {}      # colonne de grille → (ligne, rang) de la cellule
        try:
            for r, tr in enumerate(table._tbl.tr_lst):
                row_start = self.builder.pos
                cells: list[list] = []
                col = int(getattr(tr, "grid_before", 0) or 0)
                for tc in tr.tc_lst:
                    span = max(int(tc.grid_span or 1), 1)
                    if tc.vMerge == "continue" and col in origin:
                        o_row, o_idx = origin[col]
                        if top and o_row < r:
                            rows[o_row][o_idx][2] = r - o_row + 1
                        col += span
                        continue
                    outer, mark = self.cell, self.builder.mark()
                    images: list[ImageRef] = []
                    if top:
                        self.cell = (self.builder.pos, images)
                    try:
                        self.blocks(tc, self.Cell(tc, table))
                    finally:
                        self.cell = outer
                    if top:
                        cells.append([self.builder.text_from(mark), span, 1, images])
                    origin[col] = (r, len(cells) - 1)
                    col += span
                if top:
                    rows.append(cells)
                    spans.append((row_start, self.builder.pos))
                    if header_open and _header_row(tr):
                        header_rows += 1
                    else:
                        header_open = False
        finally:
            self.table_depth -= 1
        if top and rows:
            self.builder.add_table(RichTable(
                start, self.builder.pos,
                tuple(tuple(TableCell(t, cs, rs, tuple(imgs)) for t, cs, rs, imgs in row) for row in rows),
                tuple(spans), header_rows))

    def header_footer(self, parts, style: str) -> None:
        seen: set[str] = set()
        for part in parts:
            if part is None or getattr(part, "is_linked_to_previous", False):
                continue
            for par in part.paragraphs:
                text, _revisions = paragraph_text(par._p, self.version)
                if text and text not in seen:
                    seen.add(text)
                    self.paragraph(par, style_override=style, headings=False)


def extract_docx(path: Path, options: dict) -> TextSource:
    docx = require("docx", "python-docx")
    with open(path, "rb") as fh:  # lecture seule : le document n'est jamais réécrit
        document = docx.Document(fh)
    walker = _Walker(document, options)
    with_hf = bool(options.get("headers_footers", False))
    if with_hf:
        walker.header_footer([s.header for s in document.sections], HEADER_STYLE)
    walker.blocks(document.element.body, document)
    if with_hf:
        walker.header_footer([s.footer for s in document.sections], FOOTER_STYLE)
    return walker.builder.build()
