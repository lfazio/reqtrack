"""Génère le jeu volumineux de REQTRACK (essais TV_REQTRACK_0180_a, TV_REQTRACK_0270_a, TA_REQTRACK_0009_a).

Trois documents sur trois niveaux, 5 000 éléments sur 1 000 pages au total :

- ``specification.docx`` : exigences ``SPEC_NNNNN`` (DOCX, un saut de page toutes les 5 exigences) ;
- ``conception.pdf`` : exigences ``CONC_NNNNN`` citant la spécification (PDF avec en-tête et pied de
  page, retirés par ``ignore_lines``) ;
- ``tests.md`` : cas ``TEST_NNNNN`` vérifiant la conception (Markdown, pages séparées par ``---``) ;
- ``large.rqtk.yaml`` : projet REQTRACK décrivant ces documents.

Usage : ``python examples/generate_large.py RÉPERTOIRE [--elements 5000] [--pages 1000]``.
Le répertoire est créé ; un fichier existant n'est jamais remplacé (sauf ``--force``).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

LOREM = ("Le système doit traiter la donnée d'entrée dans le délai imparti et consigner le résultat "
         "dans le journal d'exploitation.")

PROJECT = """\
schema_version: 1
project:
  name: Jeu volumineux
  version: 1.0.0
  description: {elements} éléments sur {pages} pages (DOCX, PDF, Markdown)
doc_types:
  SPEC_DOCX:
    role: exigence
    extractor: docx
    element:
      start: '^\\[Exigence\\]\\s+(?P<id>SPEC_\\d{{5}})\\s*:\\s*(?P<title>.+?)\\s*$'
      end: '^(?=\\[Exigence\\]|Chapitre\\s)'
    attributes:
      - {{name: priorite, pattern: '^Priorité\\s*:\\s*(?P<value>\\S+)'}}
  CONC_PDF:
    role: exigence
    extractor: pdf
    ignore_lines: ['Jeu volumineux — conception', 'Page \\d+ / \\d+']
    element:
      start: '^\\[Exigence\\]\\s+(?P<id>CONC_\\d{{5}})\\s*:\\s*(?P<title>.+?)\\s*$'
    references:
      - {{name: source, pattern: '^Source\\s*:\\s*(?P<refs>.+)$', item_pattern: 'SPEC_\\d{{5}}', kind: couvre}}
  TESTS_MD:
    role: test
    element:
      start: '^\\[Test\\]\\s+(?P<id>TEST_\\d{{5}})\\s*:\\s*(?P<title>.+?)\\s*$'
      end: '^(?=---\\s*$)'
    references:
      - {{name: source, pattern: '^\\[Source\\]\\s*(?P<refs>.+)$', item_pattern: 'CONC_\\d{{5}}', kind: vérifie}}
    attributes:
      - {{name: methode, pattern: '^\\[Méthode\\]\\s*(?P<value>[IADT])\\s*$'}}
documents:
  - {{alias: SPEC, path: specification.docx, type: SPEC_DOCX}}
  - {{alias: CONC, path: conception.pdf, type: CONC_PDF}}
  - {{alias: TESTS, path: tests.md, type: TESTS_MD}}
links:
  - {{downstream: CONC, upstream: SPEC, kind: couvre}}
  - {{downstream: TESTS, upstream: CONC, kind: vérifie}}
"""


def split(total: int, parts: int = 3) -> list[int]:
    base, rest = divmod(total, parts)
    return [base + (1 if i < rest else 0) for i in range(parts)]


def page_of(i: int, count: int, pages: int) -> int:
    """Page (0 à pages - 1) de l'élément ``i`` (1 à count) : éléments répartis uniformément."""
    return (i - 1) * pages // count


def _check(path: Path, force: bool) -> Path:
    if path.exists() and not force:
        raise FileExistsError(f"{path} existe déjà (--force pour le remplacer)")
    return path


def write_docx(path: Path, count: int, pages: int) -> None:
    import docx
    doc = docx.Document()
    for i in range(1, count + 1):
        page = page_of(i, count, pages)
        if i > 1 and page != page_of(i - 1, count, pages):
            doc.add_page_break()
        if i == 1 or page // 20 != page_of(i - 1, count, pages) // 20:
            doc.add_paragraph(f"Chapitre {page // 20 + 1}", style="Heading 1")
        doc.add_paragraph(f"[Exigence] SPEC_{i:05d} : Fonction numéro {i}")
        doc.add_paragraph(f"{LOREM} Cas d'emploi {i}.")
        doc.add_paragraph(f"Priorité : {'haute' if i % 3 == 0 else 'normale'}")
    doc.save(path)


def write_pdf(path: Path, count: int, pages: int, spec_count: int) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    for page in range(pages):
        c.setFont("Helvetica", 9)
        c.drawString(50, height - 40, "Jeu volumineux — conception")
        c.drawString(50, 30, f"Page {page + 1} / {pages}")
        y = height - 80
        for i in (i for i in range(1, count + 1) if page_of(i, count, pages) == page):
            for line in (f"[Exigence] CONC_{i:05d} : Composant numéro {i}",
                         "Le composant réalise la fonction citée en respectant l'interface",
                         "décrite dans le dossier de conception.",
                         f"Source : SPEC_{(i - 1) % spec_count + 1:05d}"):
                c.drawString(50, y, line)
                y -= 14
            y -= 10
        c.showPage()
    c.save()


def write_md(path: Path, count: int, pages: int, conc_count: int) -> None:
    out = ["# Jeu volumineux — tests", ""]
    for i in range(1, count + 1):
        if i > 1 and page_of(i, count, pages) != page_of(i - 1, count, pages):
            out += ["---", ""]
        out += [f"[Test] TEST_{i:05d} : Essai numéro {i}", "",
                f"[Source] CONC_{(i - 1) % conc_count + 1:05d}", "", "[Méthode] T", "",
                f"[Procédure] Exécuter le scénario {i} et comparer au résultat attendu.", ""]
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")


def generate(directory: str | Path, elements: int = 5000, pages: int = 1000, force: bool = False) -> Path:
    """Crée le jeu dans ``directory`` ; retourne le chemin du projet."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    n_spec, n_conc, n_test = sorted(split(elements))     # chaque niveau couvre entièrement l'amont
    p_spec, p_conc, p_test = split(pages)
    targets = [_check(directory / name, force) for name in
               ("specification.docx", "conception.pdf", "tests.md", "large.rqtk.yaml")]
    write_docx(targets[0], n_spec, p_spec)
    write_pdf(targets[1], n_conc, p_conc, n_spec)
    write_md(targets[2], n_test, p_test, n_conc)
    targets[3].write_text(PROJECT.format(elements=elements, pages=pages), encoding="utf-8", newline="\n")
    return targets[3]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory")
    parser.add_argument("--elements", type=int, default=5000)
    parser.add_argument("--pages", type=int, default=1000)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(generate(args.directory, args.elements, args.pages, args.force))
    except FileExistsError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
