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



def number_depth(number: str) -> int:
    return len([p for p in number.strip(".").split(".") if p]) or 1


def _group(m: re.Match, name: str) -> str:
    try:
        return (m.group(name) or "").strip()
    except IndexError:
        return ""


def headings_from_regex(text: str, pattern: re.Pattern) -> list[Heading]:
    """Titres reconnus par l'expression d'un type : niveau d'après le groupe ``level``, sinon la
    longueur de ``hashes``, sinon la profondeur de ``number``, sinon 1."""
    out: list[Heading] = []
    for m in pattern.finditer(text):
        number, title, level = _group(m, "number"), _group(m, "title"), _group(m, "level")
        hashes = _group(m, "hashes")
        if not title and not number:
            number, title = split_number(m.group(0).strip())
        if level.isdigit():
            depth = int(level)
        elif hashes:
            depth = len(hashes)
        elif number:
            depth = number_depth(number)
        else:
            depth = 1
        out.append(Heading(m.start(), max(depth, 1), number, " ".join(title.split())))
    return out


def document_headings(source: TextSource, doc_type: DocType, pattern: re.Pattern | None = None) -> list[Heading]:
    """Titres retenus pour un document : expression du type s'il y en a une, sinon ceux de
    l'extracteur ; niveau limité par ``max_level``."""
    rule = doc_type.structure
    if rule is not None and rule.heading is not None:
        headings = headings_from_regex(source.text, pattern or rule.heading.compile())
    else:
        headings = list(source.headings)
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
