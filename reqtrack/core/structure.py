"""Structure des documents : titres et sections (SDD_REQTRACK_FR_0580_a, SDD_REQTRACK_FR_0590_a).

Les extracteurs fournissent les titres qu'ils reconnaissent (styles et niveaux hiérarchiques DOCX,
signets PDF, lignes ``#`` Markdown). Un type de document peut les remplacer par une expression
régulière et limiter le niveau retenu. La section d'une position est le chemin des titres qui la
précèdent et l'englobent.
"""
from __future__ import annotations

import bisect
import re
from typing import Iterable, Sequence

from .model import (SECTION_SEPARATOR, DocType, Heading, Revision, TextSource, markdown_headings,  # noqa: F401
                    split_number)



def number_depth(number: str, separators: str = ".") -> int:
    """Nombre de parties non vides d'un numéro, découpé par chacun des caractères ``separators``."""
    parts = re.split("[" + re.escape(separators or ".") + "]", number) if number else []
    return len([p for p in parts if p.strip()]) or 1


def _group(m: re.Match, name: str) -> str:
    try:
        return (m.group(name) or "").strip()
    except IndexError:
        return ""


def split_heading(text: str, numbering: re.Pattern | None = None) -> tuple[str, str] | None:
    """(numéro, intitulé) d'un titre selon l'expression de numérotation (groupe ``number``,
    groupe ``title`` facultatif, sinon le texte qui suit) ; None si elle ne le reconnaît pas.
    Sans expression : ``split_number`` (nombres séparés par des points)."""
    text = " ".join(text.split())
    if numbering is None:
        number, title = split_number(text)
        return (number, title) if number else None
    m = numbering.match(text)
    if m is None or not _group(m, "number"):
        return None
    title = _group(m, "title") if "title" in numbering.groupindex else text[m.end():]
    return _group(m, "number"), " ".join(title.split())


def headings_from_regex(text: str, pattern: re.Pattern, numbering: re.Pattern | None = None,
                        separators: str = ".") -> list[Heading]:
    """Titres reconnus par l'expression d'un type : niveau d'après le groupe ``level``, sinon la
    longueur de ``hashes``, sinon la profondeur du numéro, sinon 1. Un titre sans groupe
    ``number`` renseigné reçoit le numéro que la numérotation trouve dans son intitulé."""
    out: list[Heading] = []
    for m in pattern.finditer(text):
        number, title, level = _group(m, "number"), _group(m, "title"), _group(m, "level")
        hashes = _group(m, "hashes")
        if not number and (numbering is not None or not title):
            split = split_heading(title or m.group(0).strip(), numbering)
            if split is not None:
                number, title = split
            elif not title:
                title = m.group(0).strip()
        if level.isdigit():
            depth = int(level)
        elif hashes:
            depth = len(hashes)
        elif number:
            depth = number_depth(number, separators)
        else:
            depth = 1
        out.append(Heading(m.start(), max(depth, 1), number, " ".join(title.split())))
    return out


def renumber(headings: Iterable[Heading], numbering: re.Pattern) -> list[Heading]:
    """Titres de l'extracteur découpés par la numérotation du type ; niveau conservé, titre que
    l'expression ne reconnaît pas gardé tel quel."""
    out = []
    for h in headings:
        split = split_heading(f"{h.number} {h.title}" if h.number else h.title, numbering)
        out.append(h if split is None else Heading(h.offset, h.level, split[0], split[1]))
    return out


def document_headings(source: TextSource, doc_type: DocType, pattern: re.Pattern | None = None,
                      numbering: re.Pattern | None = None) -> list[Heading]:
    """Titres retenus pour un document : expression du type s'il y en a une, sinon ceux de
    l'extracteur, découpés par la numérotation du type ; niveau limité par ``max_level``."""
    rule = doc_type.structure
    if rule is not None and numbering is None and rule.numbering is not None:
        numbering = rule.numbering.compile()
    if rule is not None and rule.heading is not None:
        headings = headings_from_regex(source.text, pattern or rule.heading.compile(), numbering,
                                       rule.level_separators)
    else:
        headings = list(source.headings)
        if numbering is not None:
            headings = renumber(headings, numbering)
    max_level = rule.max_level if rule is not None else 6
    return [h for h in headings if h.level <= max_level]


class SectionIndex:
    """Chemin des titres englobants pour toute position : chemins calculés une fois par titre
    (pile des niveaux), puis recherche dichotomique de la position."""

    def __init__(self, headings: Sequence[Heading]) -> None:
        self.offsets: list[int] = []
        self.paths: list[str] = []
        self.parents: list[str] = []
        stack: list[Heading] = []
        for h in sorted(headings, key=lambda x: x.offset):
            while stack and stack[-1].level >= h.level:
                stack.pop()
            self.parents.append(_path(stack))
            stack.append(h)
            self.offsets.append(h.offset)
            self.paths.append(_path(stack))

    def at(self, pos: int, line_end: int | None = None) -> str:
        """Section d'un élément commençant en ``pos`` et dont la première ligne finit en ``line_end`` :
        un titre porté par cette première ligne est l'élément lui-même, qui appartient alors à la
        section parente de ce titre."""
        idx = bisect.bisect_right(self.offsets, pos if line_end is None else line_end) - 1
        if idx < 0:
            return ""
        return self.parents[idx] if self.offsets[idx] >= pos else self.paths[idx]


def _path(stack: Sequence[Heading]) -> str:
    return SECTION_SEPARATOR.join(h.label() for h in stack if h.label())


def section_at(headings: Sequence[Heading], pos: int) -> str:
    return SectionIndex(headings).at(pos)


class RevisionIndex:
    """Révisions rencontrant une étendue ``[start, end]`` ; une révision d'étendue nulle (passage
    exclu de la version analysée) compte si elle est située dans l'étendue."""

    def __init__(self, revisions: Sequence[Revision]) -> None:
        self.revisions = sorted(revisions, key=lambda r: (r.start, r.end))
        self.starts = [r.start for r in self.revisions]
        self.longest = max((r.end - r.start for r in self.revisions), default=0)

    def within(self, start: int, end: int) -> list[Revision]:
        lo = bisect.bisect_left(self.starts, start - self.longest)
        hi = bisect.bisect_right(self.starts, end)
        out = []
        for r in self.revisions[lo:hi]:
            if r.start == r.end:
                if start <= r.start <= end:
                    out.append(r)
            elif r.start < end and r.end > start:
                out.append(r)
        return out


def authors(revisions: Iterable[Revision]) -> list[str]:
    return sorted({r.author for r in revisions if r.author}, key=str.casefold)
