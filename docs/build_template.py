"""Produit le modèle de document Word des rapports de la documentation REQTRACK (script de développeur).

Usage : python docs/build_template.py

Part du modèle de départ de REQTRACK (``reqtrack.reports.doc_template.starter_template_bytes``,
celui du bouton « Créer un modèle… »), puis le personnalise comme le ferait un utilisateur dans
Word : logo dessiné avec Pillow à la place du cadre de la page de garde, couleurs propres des
titres et des styles de tableau. Le résultat, ``docs/modeles/modele_reqtrack.docx``, sert au rapport
conçu ``fiches_srs`` du projet ``docs/reqtrack_docs.rqtk.yaml``. Le fichier n'est réécrit que si son
contenu change (les dates des membres de l'archive varient d'une génération à l'autre).
"""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent))

from docx import Document                                    # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH                 # noqa: E402
from docx.oxml.ns import qn                                   # noqa: E402
from docx.shared import Cm, RGBColor                          # noqa: E402

from reqtrack.reports.doc_template import starter_template_bytes  # noqa: E402

TARGET = DOCS / "modeles" / "modele_reqtrack.docx"
PRIMARY = "00505C"           # titres de niveau 1, titre, première ligne des tableaux
SECONDARY = "00838F"         # titres de niveaux 2 et 3
FIELDS_FILL = "D6EEF0"       # libellés des fiches


def logo_png() -> bytes:
    """Logo carré arrondi « RQ » suivi du nom, dessiné avec Pillow (fond transparent) ; la toile est
    dimensionnée d'après le texte mesuré."""
    from PIL import Image, ImageDraw, ImageFont

    def font(size: int):
        for name in ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()
    name_font, tag_font = font(88), font(36)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    width = 228 + max(probe.textbbox((0, 0), "REQTRACK", font=name_font)[2],
                      probe.textbbox((0, 0), "traçabilité des exigences", font=tag_font)[2]) + 16
    image = Image.new("RGBA", (width, 200), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 192, 192), radius=36, fill=(0, 0x50, 0x5C, 255))
    draw.polygon([(120, 150), (176, 150), (176, 94)], fill=(0, 0x83, 0x8F, 255))
    draw.text((100, 100), "RQ", font=font(92), fill="white", anchor="mm")
    draw.text((228, 70), "REQTRACK", font=name_font, fill=(0, 0x50, 0x5C, 255), anchor="lm")
    draw.text((232, 150), "traçabilité des exigences", font=tag_font, fill=(0x40, 0x40, 0x40, 255), anchor="lm")
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _fill(style, part: str, color: str, text: str) -> None:
    for conditional in style.element.findall(qn("w:tblStylePr")):
        if conditional.get(qn("w:type")) == part:
            conditional.find(f"{qn('w:tcPr')}/{qn('w:shd')}").set(qn("w:fill"), color)
            conditional.find(f"{qn('w:rPr')}/{qn('w:color')}").set(qn("w:val"), text)


def build() -> bytes:
    doc = Document(io.BytesIO(starter_template_bytes()))
    styles = doc.styles
    for name, color in (("Title", PRIMARY), ("Heading 1", PRIMARY), ("Heading 2", SECONDARY),
                        ("Heading 3", SECONDARY)):
        styles[name].font.color.rgb = RGBColor.from_string(color)
    _fill(styles["Tableau REQTRACK"], "firstRow", PRIMARY, "FFFFFF")
    _fill(styles["Fiche"], "firstCol", FIELDS_FILL, PRIMARY)
    placeholder = doc.paragraphs[0]                 # cadre du logo de la page de garde
    for run in list(placeholder.runs):
        run._r.getparent().remove(run._r)
    placeholder.alignment = WD_ALIGN_PARAGRAPH.LEFT
    placeholder.add_run().add_picture(io.BytesIO(logo_png()), width=Cm(8))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _members(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        return {name: package.read(name) for name in package.namelist()}


def main() -> int:
    data = build()
    if TARGET.exists() and _members(TARGET.read_bytes()) == _members(data):
        print(f"{TARGET.relative_to(DOCS.parent)} inchangé")
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes(data)
    print(f"{TARGET.relative_to(DOCS.parent)} écrit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
