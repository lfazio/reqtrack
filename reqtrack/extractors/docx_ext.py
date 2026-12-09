"""Extracteur DOCX (SDD_REQTRACK_FR_0120_a).

Parcourt le corps du document dans l'ordre (paragraphes et tableaux, tableaux imbriqués
compris). Chaque cellule commence sur sa propre ligne ; les cellules fusionnées ne sont
restituées qu'une fois. Options :

* ``style_prefix`` (bool) : préfixe chaque paragraphe par ``[[Nom du style]] `` ;
* ``headers_footers`` (bool) : ajoute en-têtes (début) et pieds de page (fin).
"""
from __future__ import annotations

from pathlib import Path

from ..compat import require
from ..core.model import Location, TextBuilder, TextSource

HEADER_STYLE = "En-tête"
FOOTER_STYLE = "Pied de page"


def _style_name(paragraph) -> str | None:
    try:
        return paragraph.style.name if paragraph.style is not None else None
    except (KeyError, ValueError, AttributeError):
        return None


class _Walker:
    def __init__(self, options: dict) -> None:
        self.builder = TextBuilder()
        self.prefix = bool(options.get("style_prefix", False))
        self.counter = 0
        docx_text = require("docx.text.paragraph", "python-docx")
        docx_table = require("docx.table", "python-docx")
        ns = require("docx.oxml.ns", "python-docx")
        self.Paragraph = docx_text.Paragraph
        self.Table = docx_table.Table
        self.P = ns.qn("w:p")
        self.TBL = ns.qn("w:tbl")
        self.SDT = ns.qn("w:sdt")
        self.SDT_CONTENT = ns.qn("w:sdtContent")

    def paragraph(self, par, style_override: str | None = None) -> None:
        self.counter += 1
        style = style_override or _style_name(par)
        text = par.text
        if self.prefix and style:
            text = f"[[{style}]] {text}"
        self.builder.add(text, Location(paragraph=self.counter, style=style))

    def blocks(self, container_element, parent) -> None:
        """Parcourt les enfants w:p / w:tbl (et contrôles de contenu w:sdt) dans l'ordre."""
        for child in container_element.iterchildren():
            if child.tag == self.P:
                self.paragraph(self.Paragraph(child, parent))
            elif child.tag == self.TBL:
                self.table(self.Table(child, parent))
            elif child.tag == self.SDT:
                content = child.find(self.SDT_CONTENT)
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
                if par.text and par.text not in seen:
                    seen.add(par.text)
                    self.paragraph(par, style_override=style)


def extract_docx(path: Path, options: dict) -> TextSource:
    docx = require("docx", "python-docx")
    with open(path, "rb") as fh:  # lecture seule : le document n'est jamais réécrit
        document = docx.Document(fh)
    walker = _Walker(options)
    with_hf = bool(options.get("headers_footers", False))
    if with_hf:
        walker.header_footer([s.header for s in document.sections], HEADER_STYLE)
    walker.blocks(document.element.body, document)
    if with_hf:
        walker.header_footer([s.footer for s in document.sections], FOOTER_STYLE)
    return walker.builder.build()
