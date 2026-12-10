"""Extracteur DOCX (SDD_REQTRACK_FR_0120_a, SDD_REQTRACK_FR_0570_a, SDD_REQTRACK_FR_0580_a).

Parcourt le corps du document dans l'ordre (paragraphes et tableaux, tableaux imbriqués
compris). Chaque cellule commence sur sa propre ligne ; les cellules fusionnées ne sont
restituées qu'une fois. Le texte de chaque paragraphe est calculé à partir du XML, en tenant
compte des modifications suivies, qui ne sont jamais acceptées ni refusées : le document n'est
qu'ouvert en lecture. Options :

* ``style_prefix`` (bool) : préfixe chaque paragraphe par ``[[Nom du style]] `` ;
* ``headers_footers`` (bool) : ajoute en-têtes (début) et pieds de page (fin) ;
* ``revisions`` (``final`` par défaut, ou ``original``) : version analysée ;
* ``heading_styles`` (expression) : noms de style des titres, groupe ``level`` facultatif.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..compat import require
from ..core.model import DEFAULT_HEADING_STYLES, Heading, Location, Revision, TextBuilder, TextSource, split_number

HEADER_STYLE = "En-tête"
FOOTER_STYLE = "Pied de page"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
BODY_TEXT_LEVEL = 9                       # w:outlineLvl 9 : corps de texte, pas un titre

# Éléments parcourus comme du contenu en ligne (python-docx ne lit que w:r et w:hyperlink).
_CONTAINERS = {W + n for n in ("hyperlink", "smartTag", "customXml", "fldSimple", "dir", "bdo", "sdtContent")}
# Révisions : (nature, version dans laquelle le contenu figure).
_REVISIONS = {W + "ins": ("insertion", "final"), W + "moveTo": ("déplacement", "final"),
              W + "del": ("suppression", "original"), W + "moveFrom": ("déplacement", "original")}


def _run_text(run, parts: list[str]) -> None:
    for child in run.iterchildren():
        tag = child.tag
        if tag in (W + "t", W + "delText"):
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


def paragraph_text(p_element, version: str = "final") -> tuple[str, list[Revision]]:
    """Texte d'un paragraphe (élément ``w:p``) dans la version demandée et révisions rencontrées,
    positionnées dans ce texte ; un passage exclu de la version donne une étendue nulle."""
    parts: list[str] = []
    revisions: list[Revision] = []

    def size() -> int:
        if len(parts) > 1:
            joined = "".join(parts)
            parts[:] = [joined]
        return len(parts[0]) if parts else 0

    def walk(element) -> None:
        for child in element.iterchildren():
            tag = child.tag
            if tag == W + "r":
                _run_text(child, parts)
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


class _Walker:
    def __init__(self, document, options: dict) -> None:
        self.builder = TextBuilder()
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

    # ------------------------------------------------------------------ parcours
    def paragraph(self, par, style_override: str | None = None, headings: bool = True) -> None:
        self.counter += 1
        style = style_override or self._style(par)[0]
        text, revisions = paragraph_text(par._p, self.version)
        heading = self._heading(par, style, text) if headings else None
        if self.prefix and style:
            shift = len(f"[[{style}]] ")
            text = f"[[{style}]] {text}"
            revisions = [r.shifted(shift) for r in revisions]
            if heading is not None:
                heading = Heading(shift, heading.level, heading.number, heading.title)
        self.builder.add(text, Location(paragraph=self.counter, style=style), revisions, heading)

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
        # L'ensemble conserve les nœuds lxml eux-mêmes : tant qu'ils sont référencés, lxml
        # renvoie le même objet mandataire pour un même nœud (un id() seul serait recyclé).
        seen: set = set()
        for row in table.rows:
            for cell in row.cells:
                if cell._tc in seen:
                    continue
                seen.add(cell._tc)
                self.blocks(cell._tc, cell)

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
