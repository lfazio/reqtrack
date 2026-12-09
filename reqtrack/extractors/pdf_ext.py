"""Extracteur PDF (SDD_REQTRACK_FR_0130_a) : pdfplumber, repli pypdf. Option ``engine``."""
from __future__ import annotations

from pathlib import Path

from ..compat import pdf_backend, require
from ..core.model import Location, TextBuilder, TextSource
from ..i18n import tr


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


def extract_pdf(path: Path, options: dict) -> TextSource:
    engine = options.get("engine") or "auto"
    if engine == "auto":
        engine = pdf_backend()
    reader = ENGINES[engine]
    with open(path, "rb") as fh:  # lecture seule
        pages = reader(fh)
    builder = TextBuilder()
    for number, text in enumerate(pages, start=1):
        # pypdf termine chaque page par un saut de ligne : il ne crée pas de ligne vide.
        text = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        if not text.strip():
            builder.warnings.append(tr("ext.empty_page", page=number))
            builder.add("", Location(page=number, line=1))
            continue
        for line_no, line in enumerate(text.split("\n"), start=1):
            builder.add(line, Location(page=number, line=line_no))
    return builder.build()
