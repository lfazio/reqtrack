"""Extracteur Markdown et texte brut (SDD_REQTRACK_FR_0140_a, SDD_REQTRACK_FR_0580_a).

Pour un document Markdown (``.md``, ``.markdown``), les lignes ``#`` hors blocs de code sont
fournies comme titres ; l'option ``markdown_headings`` (bool) force ou supprime ce choix.
"""
from __future__ import annotations

from pathlib import Path

from ..compat import read_text
from ..core.model import Location, TextBuilder, TextSource, markdown_headings

MARKDOWN_SUFFIXES = (".md", ".markdown")


def extract_text(path: Path, options: dict) -> TextSource:
    text = read_text(path)
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    wanted = options.get("markdown_headings")
    if wanted is None:
        wanted = path.suffix.lower() in MARKDOWN_SUFFIXES
    headings = dict(markdown_headings(lines)) if wanted else {}
    builder = TextBuilder()
    for number, line in enumerate(lines, start=1):
        builder.add(line, Location(line=number), heading=headings.get(number - 1))
    return builder.build()
