"""Contenu riche des éléments et plan des documents (SDD_REQTRACK_FR_0700_a, SDD_REQTRACK_FR_0710_a).

Fonctions pures du résultat d'analyse, sans dépendance à tkinter : blocs d'un élément (texte,
tableau, image), texte à plat, plan d'un document (titres et éléments) et magasin d'images en
lecture seule (contenu des documents relus, puis répertoire du cache).
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterator, Mapping

from ..i18n import tr
from .model import Element, Heading, ImageRef, RichTable


# --------------------------------------------------------------------------- magasin d'images
class ImageStore:
    """Contenu des images par empreinte SHA-256 : en mémoire (documents relus pendant l'analyse),
    sinon dans le répertoire d'images du cache. Lecture seule."""

    def __init__(self, memory: Mapping[str, bytes] | None = None, directory: str | Path | None = None) -> None:
        self._memory = dict(memory or {})
        self.directory = Path(directory) if directory else None

    def __contains__(self, sha256: str) -> bool:
        return self.get(sha256) is not None

    def get(self, sha256: str) -> bytes | None:
        data = self._memory.get(sha256)
        if data is not None:
            return data
        if self.directory is not None and sha256 and self.directory.is_dir():
            for path in self.directory.glob(f"{sha256}.*"):
                try:
                    return path.read_bytes()
                except OSError:
                    return None
        return None

    def data(self, ref: ImageRef) -> bytes | None:
        return self.get(ref.sha256)


# --------------------------------------------------------------------------- blocs d'un élément
@dataclass(frozen=True)
class TextBlock:
    """Morceau de texte ; ``images`` : images en ligne (qui partagent une ligne avec du texte), à
    leur position relative au texte du bloc."""
    text: str
    images: tuple[ImageRef, ...] = ()

    def runs(self) -> list[str | ImageRef]:
        """Morceaux de texte et images en ligne, dans leur ordre ; morceaux vides omis."""
        if not self.images:
            return [self.text] if self.text else []
        out: list[str | ImageRef] = []
        pos = 0
        for img in sorted(self.images, key=lambda i: i.offset):
            at = min(max(img.offset, pos), len(self.text))
            if at > pos:
                out.append(self.text[pos:at])
            out.append(img)
            pos = at
        if pos < len(self.text):
            out.append(self.text[pos:])
        return out


@dataclass(frozen=True)
class TableBlock:
    table: RichTable


@dataclass(frozen=True)
class ImageBlock:
    image: ImageRef


Block = TextBlock | TableBlock | ImageBlock


STYLE_PREFIX = re.compile(r"^\[\[[^\]\n]*\]\] ?", re.MULTILINE)


def strip_style(text: str) -> str:
    """Texte sans les préfixes ``[[Style]] `` ajoutés par l'option d'extraction ``style_prefix``."""
    return STYLE_PREFIX.sub("", text)


def strip_style_images(text: str, images) -> tuple[str, tuple[ImageRef, ...]]:
    """``strip_style`` du texte, et positions des images recalées sur le texte obtenu."""
    images = tuple(images)
    matches = [(m.start(), m.end()) for m in STYLE_PREFIX.finditer(text)]
    if not matches:
        return text, images

    def moved(offset: int) -> int:
        removed = 0
        for start, end in matches:
            if end <= offset:
                removed += end - start
            elif start < offset:
                removed += offset - start
            else:
                break
        return offset - removed

    return STYLE_PREFIX.sub("", text), tuple(replace(i, offset=moved(i.offset)) for i in images)


def is_inline(text: str, offset: int) -> bool:
    """Vrai si une image placée à ``offset`` partage sa ligne avec du texte (préfixe de style
    ignoré) : image en ligne, par opposition à une image seule dans son paragraphe."""
    offset = min(max(offset, 0), len(text))
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    line = text[start:end if end >= 0 else len(text)]
    return bool(strip_style(line).strip())


def uses_style_prefix(result, alias: str) -> bool:
    """Vrai si le document est extrait avec l'option ``style_prefix`` (préfixe à retirer des vues
    de présentation, qui montrent le document comme à l'origine)."""
    graph = getattr(result, "graph", None)
    dt = graph.doc_type(alias) if graph is not None and hasattr(graph, "doc_type") else None
    return bool(dt is not None and dt.extractor_options.get("style_prefix"))


def element_blocks(element: Element, plain_style: bool = False) -> list[Block]:
    """Texte de l'élément découpé en blocs, dans l'ordre du document : l'étendue d'un tableau est
    remplacée par sa grille, une image seule sur sa ligne coupe le texte, une image en ligne reste
    dans le bloc de texte de sa ligne ; morceaux de texte sans sauts de ligne de bord, vides omis.
    ``plain_style`` retire les préfixes de style des textes et des cellules (vues de présentation)."""
    blocks = _blocks(element.text, element.tables, element.images) if element.rich else \
        ([TextBlock(element.text)] if element.text else [])
    if not plain_style:
        return blocks
    out: list[Block] = []
    for b in blocks:
        if isinstance(b, TextBlock):
            # préfixe retiré : les sauts de ligne de bord qu'il laissait sont retirés à leur tour
            text, images = strip_style_images(b.text, b.images)
            lead = len(text) - len(text.lstrip("\n"))
            text = text.strip("\n")
            images = tuple(replace(i, offset=min(max(i.offset - lead, 0), len(text))) for i in images)
            if text.strip() or images:
                out.append(TextBlock(text, images))
        elif isinstance(b, TableBlock):
            rows = tuple(tuple(_plain_cell(c) for c in row) for row in b.table.rows)
            out.append(TableBlock(replace(b.table, rows=rows)))
        else:
            out.append(b)
    return out


def _plain_cell(cell):
    text, images = strip_style_images(cell.text, cell.images)
    return replace(cell, text=text, images=images)


def cell_blocks(cell) -> list[Block]:
    """Contenu d'une cellule de tableau en blocs, dans son ordre : texte (images en ligne
    comprises) et images seules sur leur ligne."""
    if not cell.images:
        return [TextBlock(cell.text)] if cell.text.strip() else []
    return _blocks(cell.text, (), cell.images)


def _blocks(text: str, tables, images) -> list[Block]:
    spans = [(max(t.start, 0), max(t.end, t.start, 0)) for t in tables]
    inline = [i for i in images
              if not any(s <= i.offset < e for s, e in spans) and is_inline(text, i.offset)]
    inline_ids = {id(i) for i in inline}
    events: list[tuple[int, int, Block]] = [(s, e, TableBlock(t)) for (s, e), t in zip(spans, tables)]
    for img in images:
        if id(img) not in inline_ids:
            events.append((max(img.offset, 0), max(img.offset, 0), ImageBlock(img)))
    events.sort(key=lambda e: (e[0], e[1]))
    blocks: list[Block] = []
    placed: set[int] = set()
    pos = 0

    def flush(upto: int) -> None:
        upto = max(upto, pos)
        piece = text[pos:upto]
        s = pos + len(piece) - len(piece.lstrip("\n"))
        e = max(pos + len(piece.rstrip("\n")), s)
        own = [i for i in inline if id(i) not in placed and s <= i.offset <= e]
        placed.update(id(i) for i in own)
        if text[s:e].strip() or own:
            blocks.append(TextBlock(text[s:e], tuple(i.shifted(-s) for i in own)))

    for start, end, block in events:
        start = min(start, len(text))
        if start < pos:          # image d'une ligne déjà couverte par un tableau
            blocks.append(block)
            continue
        flush(start)
        blocks.append(block)
        pos = max(pos, min(end, len(text)), start)
    flush(len(text))
    for img in inline:           # image en ligne hors de tout morceau de texte : à la fin
        if id(img) not in placed:
            blocks.append(ImageBlock(img))
    return blocks


def image_label(image: ImageRef) -> str:
    return tr("rich.image", label=image.label)


def unavailable_label(image: ImageRef) -> str:
    return tr("rich.image_unavailable", name=image.name or image.label, format=image.format)


def flat_text(element: Element) -> str:
    """Texte de l'élément où chaque image est mentionnée par « [image : texte de remplacement] » :
    sur sa propre ligne pour une image seule dans son paragraphe, à sa place dans la ligne pour une
    image en ligne (rapports XLSX) ; les tableaux restent leur texte et les images de leurs
    cellules sont mentionnées à la fin."""
    refs = element.image_refs()
    if not refs:
        return element.text
    text, out, pos = element.text, "", 0
    for img in sorted(element.images, key=lambda i: i.offset):
        at = min(max(img.offset, pos), len(text))
        piece = text[pos:at]
        if out.endswith("\n") and piece.startswith("\n"):
            piece = piece[1:]
        if is_inline(text, img.offset):
            out += piece + image_label(img)
            pos = at
            continue
        out += piece
        if out and not out.endswith("\n"):
            out += "\n"
        out += image_label(img) + "\n"
        pos = at
    rest = text[pos:]
    if out.endswith("\n") and rest.startswith("\n"):
        rest = rest[1:]
    out = (out + rest).rstrip("\n")
    cell_images = refs[len(element.images):]
    if cell_images:
        out += "\n" + "\n".join(image_label(i) for i in cell_images)
    return out


# --------------------------------------------------------------------------- plan d'un document
@dataclass
class OutlineNode:
    kind: str                                  # document | heading | element
    label: str
    level: int = 0
    heading: Heading | None = None
    element: Element | None = None
    children: list["OutlineNode"] = field(default_factory=list)

    def walk(self) -> Iterator["OutlineNode"]:
        """Nœuds dans l'ordre du document, racine comprise."""
        yield self
        for child in self.children:
            yield from child.walk()

    def elements(self) -> list[Element]:
        return [n.element for n in self.walk() if n.element is not None]


def _line_end(text: str, pos: int) -> int:
    end = text.find("\n", pos)
    return pos + len(text) if end < 0 else pos + end


def document_outline(result, alias: str) -> OutlineNode:
    """Arbre du plan d'un document : titres imbriqués selon leur niveau, éléments (blocs des
    documents modificateurs compris) sous le dernier titre qui les précède. Un titre porté par la
    première ligne d'un élément est l'élément lui-même : le nœud de l'élément prend la place et le
    niveau du titre, et ce qui suit, plus profond, se range sous lui."""
    doc = result.project.document(alias)
    root = OutlineNode("document", alias if doc is None else f"{alias} — {Path(doc.path).name}")
    headings = sorted(getattr(result, "doc_headings", {}).get(alias, ()), key=lambda h: h.offset)
    elements = sorted(result.graph.document_elements(alias), key=lambda e: (e.start, e.id))
    offsets = [h.offset for h in headings]
    # titre porté par la première ligne d'un élément : premier titre de cette ligne
    carried: dict[int, Element] = {}
    owner: dict[int, int] = {}                   # id(élément) → indice de son titre
    for e in elements:
        k = bisect.bisect_left(offsets, e.start)
        if k < len(headings) and headings[k].offset <= _line_end(e.text, e.start) and k not in carried:
            carried[k] = e
            owner[id(e)] = k
    # nœud de chaque titre (ou de l'élément qui le porte) et nœud parent (pile des niveaux)
    nodes: list[OutlineNode] = []
    parents: list[OutlineNode] = []
    stack: list[OutlineNode] = []
    for k, h in enumerate(headings):
        while stack and stack[-1].level >= h.level:
            stack.pop()
        parent = stack[-1] if stack else root
        e = carried.get(k)
        node = OutlineNode("heading", h.label(), h.level, heading=h) if e is None else \
            OutlineNode("element", _element_label(e), h.level, heading=h, element=e)
        nodes.append(node)
        parents.append(parent)
        stack.append(node)
    # insertion des titres et des éléments dans l'ordre des positions
    items: list[tuple[int, int, OutlineNode, OutlineNode]] = []
    for h, node, parent in zip(headings, nodes, parents):
        items.append((h.offset, 1, node, parent))
    for e in elements:
        if id(e) in owner:
            continue
        idx = bisect.bisect_right(offsets, e.start) - 1
        parent = root if idx < 0 else nodes[idx]
        items.append((e.start, 0, OutlineNode("element", _element_label(e), element=e), parent))
    for _pos, _order, node, parent in sorted(items, key=lambda x: (x[0], x[1])):
        parent.children.append(node)
    return root


def _element_label(e: Element) -> str:
    return f"{e.id} : {e.title}" if e.title else e.id
