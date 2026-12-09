"""Extracteur Markdown et texte brut (SDD_REQTRACK_FR_0140_a)."""
from __future__ import annotations

from pathlib import Path

from ..compat import read_text
from ..core.model import Location, TextBuilder, TextSource


def extract_text(path: Path, options: dict) -> TextSource:
    text = read_text(path)
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    builder = TextBuilder()
    for number, line in enumerate(lines, start=1):
        builder.add(line, Location(line=number))
    return builder.build()
