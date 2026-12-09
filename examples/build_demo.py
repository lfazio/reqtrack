"""Construit le projet d'exemple de REQTRACK (``examples/demo/``) : quatre documents de formats et de
conventions d'identifiants différents, décrits par ``demo.rqtk.yaml`` (essai TA_REQTRACK_0002_a).

- ``specification.docx`` : exigences fonctionnelles ``EXF-NNN`` dans un tableau et exigences non
  fonctionnelles ``ENF-NNN`` en paragraphes de style « Exigence » ;
- ``conception.pdf`` : éléments de conception ``CPT_NNN`` (en-tête et pied de page sur chaque page,
  une exigence à cheval sur deux pages) citant la spécification par ``Couvre :`` ;
- ``essais.md`` : cas d'essai ``ESSAI-NN`` citant la conception par ``Vérifie :`` ;
- ``essais_junit.xml`` : résultats JUnit, l'identifiant du cas étant porté par une propriété.

Usage : ``python examples/build_demo.py [RÉPERTOIRE] [--force]`` (par défaut ``examples/demo``).
"""
from __future__ import annotations

import argparse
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
  # style_prefix préfixe chaque paragraphe par [[nom du style]].
  SPECIFICATION_WORD:
    role: exigence
    extractor: docx
    extractor_options: {style_prefix: true}
    element:
      start: '^\\[\\[[^\\]]+\\]\\]\\s*(?P<id>E[XN]F-\\d{3})\\s*:\\s*(?P<title>.+?)\\s*$'
      end: '^(?=\\[\\[Heading)'
    attributes:
      - {name: priorite, pattern: 'Priorité\\s*:\\s*(?P<value>\\w+)'}

  # Conception PDF : en-tête et numéros de page retirés par ignore_lines.
  CONCEPTION_PDF:
    role: exigence
    extractor: pdf
    ignore_lines: ['Supervision des stations de pompage — .*', 'Page \\d+/\\d+']
    element:
      start: '^(?P<id>CPT_\\d{3})\\s+—\\s+(?P<title>.+?)\\s*$'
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


def write_docx(path: Path) -> None:
    import docx
    from docx.enum.style import WD_STYLE_TYPE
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
    for ident, title, text, prio in FUNCTIONAL:
        cells = table.add_row().cells
        cells[0].text, cells[1].text, cells[2].text = f"{ident} : {title}", text, f"Priorité : {prio}"
    doc.add_paragraph("2. Exigences non fonctionnelles", style="Heading 1")
    for ident, title, text, prio in NON_FUNCTIONAL:
        doc.add_paragraph(f"{ident} : {title}", style="Exigence")
        doc.add_paragraph(text)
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
        lines += [f"{ident} — {title}", *body, f"Couvre : {refs}", ""]
    per_page = 14                               # CPT_040 commence en bas de la page 1
    pages = [lines[i:i + per_page] for i in range(0, len(lines), per_page)]
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    for n, page in enumerate(pages, start=1):
        c.setFont(font, 8)
        c.drawString(50, height - 40, HEADER)
        c.drawString(50, 30, f"Page {n}/{len(pages)}")
        c.setFont(font, 11)
        y = height - 80
        for line in page:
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
