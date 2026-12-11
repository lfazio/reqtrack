"""Construit le projet d'exemple de REQTRACK (``examples/demo/``) : quatre documents de formats et de
conventions d'identifiants différents, décrits par ``demo.rqtk.yaml`` (essai TA_REQTRACK_0002_a).

- ``specification.docx`` : exigences fonctionnelles ``EXF-NNN`` dans un tableau (une ligne par
  exigence, ligne d'en-tête répétée) et exigences non fonctionnelles ``ENF-NNN`` en paragraphes de
  style « Exigence », sous des titres de niveaux 1 et 2 ; deux modifications suivies non acceptées
  (EXF-002, ENF-003) ; un schéma (image PNG) dans EXF-001 et un tableau de délais dans ENF-002 ;
- ``conception.pdf`` : éléments de conception ``CPT_NNN`` (en-tête et pied de page sur chaque page,
  une exigence à cheval sur deux pages) sous des titres numérotés repris en signets, citant la
  spécification par ``Couvre :`` ;
- ``essais.md`` : cas d'essai ``ESSAI-NN`` citant la conception par ``Vérifie :`` ;
- ``essais_junit.xml`` : résultats JUnit, l'identifiant du cas étant porté par une propriété.

Usage : ``python examples/build_demo.py [RÉPERTOIRE] [--force]`` (par défaut ``examples/demo``).
"""
from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

FUNCTIONAL = [
    ("EXF-001", "Acquisition des mesures", "Le système acquiert le débit et la pression de chaque pompe toutes les secondes.", "haute"),
    ("EXF-002", "Détection des seuils", "Le système signale tout dépassement des seuils haut et bas configurés.", "haute"),
    ("EXF-003", "Historique", "Le système conserve l'historique des mesures pendant 90 jours.", "normale"),
    ("EXF-004", "Commande à distance", "L'opérateur démarre et arrête chaque pompe depuis le poste de supervision.", "haute"),
    ("EXF-005", "Export des données", "L'opérateur exporte l'historique d'une période au format CSV.", "basse"),
]
NON_FUNCTIONAL = [
    ("ENF-001", "Disponibilité", "Le service de supervision est disponible 99,5 % du temps.", "haute"),
    ("ENF-002", "Temps de réponse", "Toute commande opérateur est prise en compte en moins de 2 secondes.", "normale"),
    ("ENF-003", "Traçabilité des actions", "Chaque action opérateur est journalisée avec son auteur et sa date.", "normale"),
]
NF_SECTIONS = {"ENF-001": "2.1 Performances", "ENF-003": "2.2 Sécurité"}
# Modifications suivies non acceptées : (identifiant, texte conservé, texte supprimé, texte inséré, auteur, date)
REVISIONS = {
    "EXF-002": ("Le système signale tout dépassement des seuils haut et bas configurés", "", " par l'opérateur",
                "A. Martin", "2026-11-20T09:30:00Z"),
    "ENF-003": ("Chaque action opérateur est journalisée avec son auteur", " et sa date", ", sa date et le poste utilisé",
                "B. Leroy", "2026-11-24T14:05:00Z"),
}
DESIGN_SECTIONS = {"CPT_010": "1 Acquisition et alarmes", "CPT_030": "2 Données et commande",
                   "CPT_050": "3 Sûreté de fonctionnement"}
DESIGN = [
    ("CPT_010", "Module d'acquisition", "EXF-001", ["Le module interroge les automates par Modbus TCP et horodate chaque mesure."]),
    ("CPT_020", "Moteur d'alarmes", "EXF-002, ENF-002", ["Les seuils sont évalués à chaque nouvelle mesure ; une alarme est",
                                                        "publiée sur le bus interne en moins de 500 ms."]),
    ("CPT_030", "Base historique", "EXF-003, EXF-005", ["Les mesures sont stockées dans une base de séries temporelles purgée",
                                                       "chaque nuit au-delà de 90 jours ; l'export CSV lit cette base."]),
    ("CPT_040", "Service de commande", "EXF-004, ENF-002", [
        "Les commandes sont transmises aux automates après confirmation de l'opérateur.",
        "Chaque commande est acquittée par l'automate ; sans acquittement sous 2 secondes,",
        "la commande est déclarée en échec et une alarme est levée.",
        "Les commandes simultanées sur une même pompe sont refusées.",
        "Le service conserve la dernière commande de chaque pompe pour la reprise après coupure."]),
    ("CPT_050", "Redondance", "ENF-001", ["Deux serveurs fonctionnent en mode actif / passif avec bascule automatique."]),
    ("CPT_060", "Journal d'audit", "ENF-003", ["Chaque action est écrite dans un journal signé, consultable par l'administrateur."]),
]
TESTS = [
    ("ESSAI-01", "Acquisition nominale", "CPT_010", "T"),
    ("ESSAI-02", "Alarme de seuil haut", "CPT_020", "T"),
    ("ESSAI-03", "Purge de l'historique", "CPT_030", "T"),
    ("ESSAI-04", "Démarrage et arrêt d'une pompe", "CPT_040", "D"),
    ("ESSAI-05", "Bascule du serveur actif", "CPT_050", "D"),
    ("ESSAI-06", "Consultation du journal d'audit", "CPT_060", "I"),
]
RESULTS = [("ESSAI-01", ""), ("ESSAI-02", ""), ("ESSAI-03", '<failure message="purge non déclenchée à 90 jours"/>'),
           ("ESSAI-04", ""), ("ESSAI-05", '<skipped message="banc redondant indisponible"/>')]

HEADER = "Supervision des stations de pompage — Dossier de conception — Diffusion restreinte"

PROJECT = """\
schema_version: 1
project:
  name: Supervision des stations de pompage
  version: 1.0.0
  description: Projet d'exemple mêlant DOCX, PDF, Markdown et JUnit, chacun avec sa propre convention.
settings:
  propagate_status: true

doc_types:
  # Spécification Word : exigences EXF dans un tableau, ENF en paragraphes de style « Exigence ».
  # style_prefix préfixe chaque paragraphe par [[nom du style]] ; revisions: final analyse le texte
  # tel qu'il sera une fois les modifications suivies acceptées (original : texte d'origine).
  SPECIFICATION_WORD:
    role: exigence
    extractor: docx
    extractor_options: {style_prefix: true, revisions: final}
    element:
      start: '^\\[\\[[^\\]]+\\]\\]\\s*(?P<id>E[XN]F-\\d{3})\\s*:\\s*(?P<title>.+?)\\s*$'
      end: '^(?=\\[\\[Heading)'
    attributes:
      - {name: priorite, pattern: 'Priorité\\s*:\\s*(?P<value>\\w+)'}

  # Conception PDF : en-tête et numéros de page retirés par ignore_lines ; un titre numéroté
  # termine l'élément qui le précède (les signets du PDF donnent les sections).
  CONCEPTION_PDF:
    role: exigence
    extractor: pdf
    ignore_lines: ['Supervision des stations de pompage — .*', 'Page \\d+/\\d+']
    element:
      start: '^(?P<id>CPT_\\d{3})\\s+—\\s+(?P<title>.+?)\\s*$'
      end: '^(?=\\d+\\s+\\S)'
    references:
      - {name: couvre, pattern: '^Couvre\\s*:\\s*(?P<refs>.+)$', item_pattern: 'E[XN]F-\\d{3}', kind: couvre}

  # Cas d'essai Markdown.
  ESSAIS_MD:
    role: test
    element:
      start: '^##\\s+(?P<id>ESSAI-\\d{2})\\s*:\\s*(?P<title>.+?)\\s*$'
      end: '^(?=#{1,2}\\s)'
    references:
      - {name: verifie, pattern: '^Vérifie\\s*:\\s*(?P<refs>.+)$', item_pattern: 'CPT_\\d{3}', kind: vérifie}
    attributes:
      - {name: methode, pattern: '^Méthode\\s*:\\s*(?P<value>[IADT])\\s*$'}

  # Résultats JUnit capturés directement : l'identifiant du cas est une propriété « essai ».
  RESULTATS_JUNIT:
    role: résultat
    extractor: junit
    element:
      start: '^\\[testcase\\]\\s+(?P<id>\\S+)'
    references:
      - {name: cas, pattern: '^\\[property\\]\\s*essai\\s*=\\s*(?P<ref>ESSAI-\\d{2})', kind: résultat}
    attributes:
      - {name: verdict, pattern: '^\\[verdict\\]\\s*(?P<value>\\w+)'}
      - {name: message, pattern: '^\\[message\\]\\s*(?P<value>.+?)\\s*$'}
    verdict_attribute: verdict
    verdict_map: {passed: PASSED, failed: FAILED, error: FAILED, skipped: NOT_RUN}

documents:
  - {alias: SPEC, path: specification.docx, type: SPECIFICATION_WORD, description: Spécification du système}
  - {alias: CONC, path: conception.pdf, type: CONCEPTION_PDF, description: Dossier de conception}
  - {alias: ESSAIS, path: essais.md, type: ESSAIS_MD, description: Plan d'essais}
  - {alias: RESULTATS, path: essais_junit.xml, type: RESULTATS_JUNIT, description: Résultats de la campagne}

links:
  - {downstream: CONC, upstream: SPEC, kind: couvre}
  - {downstream: ESSAIS, upstream: CONC, kind: vérifie}
  - {downstream: RESULTATS, upstream: ESSAIS, kind: résultat}

checks:
  - name: Priorité renseignée
    kind: attribute_values
    severity: warning
    documents: [SPEC]
    params: {attribute: priorite, values: [haute, normale, basse]}
  - name: Méthode d'essai obligatoire
    kind: attribute_required
    severity: error
    documents: [ESSAIS]
    params: {attribute: methode}

reports:
  - name: essais_en_echec
    title: Essais en échec ou non exécutés
    format: html
    output: ../../build/demo_essais_en_echec.html
    sections:
      - {kind: failed_tests, title: Essais à reprendre}
"""


REVISION_IDS = itertools.count(1)          # identifiants uniques des révisions du document
DIAGRAM_ALT = "Schéma de la chaîne d'acquisition"
DELAYS = [("Commande", "Délai maximal"), ("Démarrage d'une pompe", "2 s"), ("Arrêt d'une pompe", "2 s"),
          ("Acquittement d'une alarme", "1 s")]


def acquisition_diagram() -> bytes:
    """Schéma de la chaîne d'acquisition (PNG dessiné avec Pillow, fourni avec pdfplumber)."""
    import io

    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (560, 120), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.load_default(size=16)
    except TypeError:                       # Pillow < 10.1 : police bitmap par défaut
        font = ImageFont.load_default()
    boxes = [("Pompe", 20), ("Automate", 210), ("Supervision", 400)]
    for label, x in boxes:
        draw.rounded_rectangle((x, 35, x + 140, 85), radius=10, outline="#1f4e79", width=3, fill="#eaf1f8")
        width = draw.textlength(label, font=font)
        draw.text((x + 70 - width / 2, 50), label, fill="#1f3864", font=font)
    for ((_, x1), (_, x2)), link in zip(zip(boxes, boxes[1:]), ("capteurs", "Modbus TCP")):
        draw.line((x1 + 145, 60, x2 - 8, 60), fill="#555555", width=3)
        draw.polygon([(x2 - 4, 60), (x2 - 16, 53), (x2 - 16, 67)], fill="#555555")
        middle = (x1 + 140 + x2) / 2
        draw.text((middle - draw.textlength(link, font=font) / 2, 95), link, fill="#555555", font=font)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def mark_header(row) -> None:
    """Ligne d'en-tête répétée en haut de chaque page (``w:tblHeader``)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    flag = OxmlElement("w:tblHeader")
    flag.set(qn("w:val"), "true")
    row._tr.get_or_add_trPr().append(flag)


def tracked(paragraph, kept: str, deleted: str, inserted: str, author: str, date: str, end: str = ".") -> None:
    """Paragraphe comportant une suppression et une insertion suivies (non acceptées)."""
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from xml.sax.saxutils import escape, quoteattr

    def run(tag: str, text: str) -> str:
        return f'<w:r><w:{tag} xml:space="preserve">{escape(text)}</w:{tag}></w:r>'

    paragraph.add_run(kept)
    attrs = f'w:author={quoteattr(author)} w:date={quoteattr(date)}'
    if deleted:
        paragraph._p.append(parse_xml(f'<w:del {nsdecls("w")} w:id="{next(REVISION_IDS)}" {attrs}>'
                                      f'{run("delText", deleted)}</w:del>'))
    if inserted:
        paragraph._p.append(parse_xml(f'<w:ins {nsdecls("w")} w:id="{next(REVISION_IDS)}" {attrs}>'
                                      f'{run("t", inserted)}</w:ins>'))
    paragraph.add_run(end)


def write_docx(path: Path) -> None:
    import io

    import docx
    from docx.enum.style import WD_STYLE_TYPE
    from docx.shared import Cm
    doc = docx.Document()
    style = doc.styles.add_style("Exigence", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = doc.styles["Normal"]
    style.font.bold = True
    doc.add_paragraph("Spécification du système de supervision", style="Title")
    doc.add_paragraph("1. Exigences fonctionnelles", style="Heading 1")
    doc.add_paragraph("Les exigences fonctionnelles sont présentées dans le tableau suivant.")
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ("Exigence", "Description", "Priorité")):
        cell.text = text
    mark_header(table.rows[0])
    for ident, title, text, prio in FUNCTIONAL:
        cells = table.add_row().cells
        cells[0].text, cells[2].text = f"{ident} : {title}", f"Priorité : {prio}"
        if ident in REVISIONS:
            tracked(cells[1].paragraphs[0], *REVISIONS[ident])
        else:
            cells[1].text = text
        if ident == "EXF-001":
            shape = cells[1].add_paragraph().add_run().add_picture(io.BytesIO(acquisition_diagram()), width=Cm(8))
            shape._inline.docPr.set("descr", DIAGRAM_ALT)
    doc.add_paragraph("2. Exigences non fonctionnelles", style="Heading 1")
    for ident, title, text, prio in NON_FUNCTIONAL:
        if ident in NF_SECTIONS:
            doc.add_paragraph(NF_SECTIONS[ident], style="Heading 2")
        doc.add_paragraph(f"{ident} : {title}", style="Exigence")
        if ident in REVISIONS:
            tracked(doc.add_paragraph(), *REVISIONS[ident])
        else:
            doc.add_paragraph(text)
        if ident == "ENF-002":
            delays = doc.add_table(rows=len(DELAYS), cols=2)
            delays.style = "Table Grid"
            for row, values in zip(delays.rows, DELAYS):
                for cell, value in zip(row.cells, values):
                    cell.text = value
            mark_header(delays.rows[0])
        doc.add_paragraph(f"Priorité : {prio}")
    doc.add_paragraph("3. Glossaire", style="Heading 1")
    doc.add_paragraph("Automate : contrôleur programmable piloté par la supervision.")
    doc.save(path)


def write_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    font = "Helvetica"
    for candidate in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if Path(candidate).is_file():           # police Unicode pour les tirets et accents
            pdfmetrics.registerFont(TTFont("DejaVu", candidate))
            font = "DejaVu"
    lines: list[str] = ["Dossier de conception", ""]
    for ident, title, refs, body in DESIGN:
        if ident in DESIGN_SECTIONS:
            lines.append(DESIGN_SECTIONS[ident])
        lines += [f"{ident} — {title}", *body, f"Couvre : {refs}", ""]
    per_page = 19                               # CPT_040 commence en bas de la page 1
    pages = [lines[i:i + per_page] for i in range(0, len(lines), per_page)]
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    sections = set(DESIGN_SECTIONS.values())
    for n, page in enumerate(pages, start=1):
        c.setFont(font, 8)
        c.drawString(50, height - 40, HEADER)
        c.drawString(50, 30, f"Page {n}/{len(pages)}")
        c.setFont(font, 11)
        y = height - 80
        for line in page:
            if line in sections:                # signet de la section, au niveau de son titre
                key = f"s{len(sections)}_{line.split()[0]}"
                c.bookmarkPage(key, fit="XYZ", left=0, top=y + 14)
                c.addOutlineEntry(line, key, level=0)
            c.drawString(50, y, line)
            y -= 18
        c.showPage()
    c.save()


def write_md(path: Path) -> None:
    out = ["# Plan d'essais de la supervision", "",
           "Chaque essai vérifie un ou plusieurs éléments de conception.", ""]
    for ident, title, refs, method in TESTS:
        out += [f"## {ident} : {title}", "", f"Vérifie : {refs}", "", f"Méthode : {method}", "",
                "Procédure : exécuter le scénario sur le banc d'essai et comparer au résultat attendu.", ""]
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")


def write_junit(path: Path) -> None:
    cases = "".join(
        f'    <testcase classname="essais.supervision" name="test_{ident.lower().replace("-", "_")}" time="0.4">\n'
        f'      <properties><property name="essai" value="{ident}"/></properties>{outcome}\n    </testcase>\n'
        for ident, outcome in RESULTS)
    path.write_text('<?xml version="1.0" encoding="utf-8"?>\n<testsuites>\n'
                    f'  <testsuite name="supervision" tests="{len(RESULTS)}">\n{cases}  </testsuite>\n</testsuites>\n',
                    encoding="utf-8", newline="\n")


def build(directory: str | Path = HERE / "demo", force: bool = False) -> Path:
    """Crée le projet d'exemple dans ``directory`` ; retourne le chemin du fichier projet."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    names = ("specification.docx", "conception.pdf", "essais.md", "essais_junit.xml", "demo.rqtk.yaml")
    targets = [directory / n for n in names]
    existing = [str(t) for t in targets if t.exists()]
    if existing and not force:
        raise FileExistsError(f"fichiers existants (--force pour les remplacer) : {', '.join(existing)}")
    write_docx(targets[0])
    write_pdf(targets[1])
    write_md(targets[2])
    write_junit(targets[3])
    targets[4].write_text(PROJECT, encoding="utf-8", newline="\n")
    return targets[4]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", nargs="?", default=str(HERE / "demo"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(build(args.directory, args.force))
    except FileExistsError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
