"""Extracteur PDF (SDD_REQTRACK_FR_0130_a, SDD_REQTRACK_FR_0580_a) : pdfplumber, repli pypdf.

Option ``engine``. Les signets du document sont fournis comme titres : chacun est rattaché à la
première ligne de sa page qui contient son intitulé, à défaut à la première ligne de la page.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

from ..compat import pdf_backend, require
from ..core.model import Heading, Location, TextBuilder, TextSource, split_number
from ..i18n import tr
from ..log import logger

Bookmark = tuple  # (niveau, intitulé, numéro de page à partir de 1)


def _pages_pdfplumber(fh) -> list[str]:
    pdfplumber = require("pdfplumber")
    texts = []
    with pdfplumber.open(fh) as pdf:
        for page in pdf.pages:
            texts.append(page.extract_text() or "")
            # Libère les objets de la page (caractères, mise en page) : sans cela, les objets de toutes
            # les pages restent vivants et les passes du ramasse-miettes s'allongent au point de
            # bloquer l'interface pendant l'analyse d'un document volumineux (SP_REQTRACK_NFR_0040_a).
            page.close()
    return texts


def _pages_pypdf(fh) -> list[str]:
    pypdf = require("pypdf")
    reader = pypdf.PdfReader(fh)
    return [page.extract_text() or "" for page in reader.pages]


ENGINES = {"pdfplumber": _pages_pdfplumber, "pypdf": _pages_pypdf}


def _bookmarks_pypdf(fh) -> list[Bookmark]:
    pypdf = require("pypdf")
    reader = pypdf.PdfReader(fh)
    out: list[Bookmark] = []

    def walk(items, level: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            page = reader.get_destination_page_number(item)
            if page is not None and page >= 0:
                out.append((level, str(item.title or ""), page + 1))

    walk(reader.outline, 1)
    return out


def _bookmarks_pdfminer(fh) -> list[Bookmark]:
    """Repli sans pypdf : signets lus par pdfminer (fourni avec pdfplumber)."""
    document = require("pdfminer.pdfdocument", "pdfplumber")
    pdfpage = require("pdfminer.pdfpage", "pdfplumber")
    parser = require("pdfminer.pdfparser", "pdfplumber")
    pdftypes = require("pdfminer.pdftypes", "pdfplumber")
    doc = document.PDFDocument(parser.PDFParser(fh))
    pages = {page.pageid: n for n, page in enumerate(pdfpage.PDFPage.create_pages(doc), start=1)}
    resolve = pdftypes.resolve1
    out: list[Bookmark] = []
    try:
        outlines = list(doc.get_outlines())
    except document.PDFNoOutlines:
        return out
    for level, title, dest, action, _se in outlines:
        if dest is None and action is not None:
            dest = (resolve(action) or {}).get("D")
        if isinstance(dest, (bytes, str)):
            dest = resolve(doc.get_dest(dest))
        if isinstance(dest, dict):
            dest = dest.get("D")
        dest = resolve(dest)
        if isinstance(dest, list) and dest and getattr(dest[0], "objid", None) in pages:
            out.append((level, str(title or ""), pages[dest[0].objid]))
    return out


def read_bookmarks(fh) -> list[Bookmark]:
    """Signets du PDF (pypdf, repli pdfminer) ; un plan illisible est ignoré et journalisé."""
    reader = _bookmarks_pypdf if importlib.util.find_spec("pypdf") else _bookmarks_pdfminer
    try:
        fh.seek(0)
        return reader(fh)
    except Exception as exc:          # plan corrompu : le texte reste analysé, sans titres
        logger.warning("signets PDF illisibles : %s", exc)
        return []


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _anchor(lines: list[str], bookmarks: list[Bookmark]) -> dict[int, list[Heading]]:
    """Ligne (indice) de rattachement de chaque signet d'une page, dans l'ordre des signets."""
    anchored: dict[int, list[Heading]] = {}
    cursor = 0
    for level, title, _page in bookmarks:
        wanted = _norm(title)
        index = next((i for i in range(cursor, len(lines)) if wanted and wanted in _norm(lines[i])), None)
        if index is None:
            index = 0
        else:
            cursor = index
        number, label = split_number(title)
        anchored.setdefault(index, []).append(Heading(0, level, number, label))
    return anchored


def extract_pdf(path: Path, options: dict) -> TextSource:
    engine = options.get("engine") or "auto"
    if engine == "auto":
        engine = pdf_backend()
    reader = ENGINES[engine]
    with open(path, "rb") as fh:  # lecture seule
        pages = reader(fh)
        bookmarks = read_bookmarks(fh) if options.get("bookmarks", True) else []
    by_page: dict[int, list[Bookmark]] = {}
    for mark in bookmarks:
        by_page.setdefault(mark[2], []).append(mark)
    builder = TextBuilder()
    for number, text in enumerate(pages, start=1):
        # pypdf termine chaque page par un saut de ligne : il ne crée pas de ligne vide.
        text = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        lines = text.split("\n") if text.strip() else [""]
        if not text.strip():
            builder.warnings.append(tr("ext.empty_page", page=number))
        anchored = _anchor(lines, by_page.get(number, []))
        for line_no, line in enumerate(lines, start=1):
            for heading in anchored.get(line_no - 1, ()):
                builder.headings.append(Heading(builder.pos, heading.level, heading.number, heading.title))
            builder.add(line, Location(page=number, line=line_no))
    return builder.build()
