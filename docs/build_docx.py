"""Génère la version DOCX de chaque document Markdown de la documentation REQTRACK.

Usage : python docs/build_docx.py [fichier.md ...]   (par défaut : tous les *_REQTRACK.md)

Conversion volontairement simple, adaptée au sous-ensemble Markdown utilisé dans la
documentation : titres, paragraphes, listes, tableaux, blocs de code, `code`, **gras** et images
(`![légende](chemin relatif au fichier Markdown)`, insérées avec leur légende).
Chaque ligne d'étiquette ([Exigence], [Source], ...) devient un paragraphe distinct, ce qui
permet d'analyser indifféremment la version Markdown ou la version DOCX avec les mêmes règles.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DOCS = Path(__file__).resolve().parent
INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")
TAG = re.compile(r"^(\[[^\]]+\])(\s.*)?$")
TAG_COLOR = RGBColor(0x1F, 0x4E, 0x79)
IMAGE = re.compile(r"^!\[(?P<caption>[^\]]*)\]\((?P<src>[^)\s]+)\)$")
IMAGE_MAX_WIDTH = Cm(16)
SCREEN_DPI = 96


def add_image(doc, path: Path, caption: str) -> None:
    """Image centrée, au plus 16 cm de large (taille d'écran à 96 ppp sinon), puis sa légende."""
    from PIL import Image
    with Image.open(path) as image:
        natural = Cm(image.width / SCREEN_DPI * 2.54)
    doc.add_picture(str(path), width=min(natural, IMAGE_MAX_WIDTH))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[-1].paragraph_format.keep_with_next = True
    if caption:
        legend = doc.add_paragraph()
        legend.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = legend.add_run(caption)
        run.italic = True
        run.font.size = Pt(9)


def add_inline(par, text: str, bold: bool = False) -> None:
    """Ajoute du texte comportant **gras** et `code` à un paragraphe."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = par.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = par.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.bold = bold
        else:
            run = par.add_run(part)
            run.bold = bold


def shade(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def add_table(doc, rows: list[list[str]]) -> None:
    ncols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncols)
    table.style = "Table Grid"
    for i, row in enumerate(rows):
        for j in range(ncols):
            cell = table.cell(i, j)
            cell.text = ""
            add_inline(cell.paragraphs[0], row[j] if j < len(row) else "", bold=(i == 0))
            if i == 0:
                shade(cell, "D9E2F3")
    doc.add_paragraph()


def restart_numbering(doc) -> int:
    """Nouvelle numérotation, repartant à 1, fondée sur celle du style « List Number »."""
    numbering = doc.part.numbering_part.element
    style_num = doc.styles["List Number"].element.pPr.numPr.numId.val
    num = numbering.add_num(numbering.num_having_numId(style_num).abstractNumId.val)
    num.add_lvlOverride(ilvl=0).add_startOverride(1)
    return num.numId


def numbered(par, num_id: int) -> None:
    num_pr = par._p.get_or_add_pPr().get_or_add_numPr()
    num_pr.get_or_add_ilvl().val = 0
    num_pr.get_or_add_numId().val = num_id


def split_row(line: str) -> list[str]:
    line = line.strip().strip("|")
    cells = re.split(r"(?<!\\)\|", line)
    return [c.strip().replace("\\|", "|") for c in cells]


def convert(md_path: Path) -> Path:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    i = 0
    list_num = None              # numérotation de la liste numérotée en cours
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        # une liste numérotée se poursuit à travers les lignes indentées (image, suite d'item)
        if not re.match(r"^\d+\.\s", stripped) and line[:1] not in (" ", "\t"):
            list_num = None
        # Bloc de code
        if stripped.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            for c in code:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                run = p.add_run(c if c else " ")
                run.font.name = "Consolas"
                run.font.size = Pt(8.5)
            doc.add_paragraph()
            continue
        # Tableau
        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not re.fullmatch(r"\|?[\s:|-]+\|?", lines[i].strip()):
                    rows.append(split_row(lines[i]))
                i += 1
            add_table(doc, rows)
            continue
        # Image
        m = IMAGE.match(stripped)
        if m:
            add_image(doc, md_path.parent / m.group("src"), m.group("caption"))
            i += 1
            continue
        # Titres
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            if level == 1:
                p = doc.add_heading(m.group(2), level=0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                doc.add_heading(m.group(2), level=min(level - 1, 9))
            i += 1
            continue
        # Listes
        m = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m:
            par = doc.add_paragraph(style="List Number")
            if list_num is None or m.group(1) == "1":
                list_num = restart_numbering(doc)
            numbered(par, list_num)
            add_inline(par, m.group(2))
            i += 1
            continue
        m = re.match(r"^[-*]\s+(.*)$", stripped)
        if m:
            add_inline(doc.add_paragraph(style="List Bullet"), m.group(1))
            i += 1
            continue
        # Ligne d'étiquette : [Exigence] ID : Titre, [Source] ..., etc.
        m = TAG.match(stripped)
        if m:
            p = doc.add_paragraph()
            run = p.add_run(m.group(1))
            run.bold = True
            run.font.color.rgb = TAG_COLOR
            rest = m.group(2) or ""
            is_header = m.group(1) in ("[Exigence]", "[Besoin]", "[Test]", "[Résultat]")
            add_inline(p, rest, bold=is_header)
            if is_header:
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.keep_with_next = True
            i += 1
            continue
        # Paragraphe (lignes consécutives fusionnées)
        para = [stripped]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^(#{1,6}\s|```|\||\d+\.\s|[-*]\s|\[|!\[)", lines[i].strip()
        ):
            para.append(lines[i].strip())
            i += 1
        add_inline(doc.add_paragraph(), " ".join(para))

    out = md_path.with_suffix(".docx")
    doc.save(out)
    return out


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or sorted(DOCS.glob("*_REQTRACK.md")) + [DOCS / "notice" / "NOTICE_REQTRACK.md"]
    for p in paths:
        print(f"{p.name} -> {convert(p).name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
