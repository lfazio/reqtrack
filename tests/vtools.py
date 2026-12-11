"""Utilitaires communs des essais de validation (TV) et d'acceptation (TA).

Les essais travaillent toujours dans des répertoires temporaires ou sur des copies : les
documents du dépôt (``docs/``, ``examples/``) ne sont jamais modifiés.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    """Écrit un texte (dédenté) dans un fichier d'essai."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(textwrap.dedent(text).lstrip("\n").encode(encoding))
    return path


def make_project(directory: Path, project_yaml: str, name: str = "projet.rqtk.yaml", **documents: str) -> Path:
    """Écrit les documents Markdown ``nom=contenu`` puis le fichier projet ; retourne son chemin."""
    for filename, content in documents.items():
        write(directory / filename.replace("__", "."), content)
    return write(directory / name, project_yaml)


def analyse_file(path: Path, use_cache: bool = False):
    from reqtrack.core.analysis import analyse
    from reqtrack.core.project_io import load_project
    return analyse(load_project(path), use_cache=use_cache)


def codes(result, *wanted: str) -> list[tuple[str, str, str, str]]:
    """(code, document, élément, sévérité) des anomalies, éventuellement filtrées par code."""
    return [(i.code, i.doc, i.element, i.severity) for i in result.issues if not wanted or i.code in wanted]


def cli(*args, cwd: Path | None = None, timeout: float = 300) -> tuple[int, str, str]:
    """Exécute ``python -m reqtrack`` dans un sous-processus (interface utilisateur réelle)."""
    env = dict(os.environ, PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
               PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, "-m", "reqtrack", *map(str, args)], cwd=cwd, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def fingerprints(paths) -> dict[str, tuple[str, int, int]]:
    """Empreinte SHA-256, taille et date de modification (ns) de chaque fichier."""
    out = {}
    for p in map(Path, paths):
        st = p.stat()
        out[str(p)] = (hashlib.sha256(p.read_bytes()).hexdigest(), st.st_size, st.st_mtime_ns)
    return out


def tree_listing(directory: Path) -> set[str]:
    """Chemins relatifs de tous les fichiers d'un répertoire (détection de créations / suppressions)."""
    return {str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file()}


def declared_documents(project_path: Path) -> list[Path]:
    from reqtrack.core.project_io import load_project
    p = load_project(project_path, plugins=False)
    return [p.resolve_path(d) for d in p.documents]


# Mini-projet V (UP → DOWN → TST → RES) : documents Markdown par alias (type, texte) et liens.
MINI_DOCS = {
    "UP": ("REQ", """
        [R] A_1_a : Alpha
        Le système doit faire alpha.
        [J] T
        [R] A_2_a : Beta
        [J] I
        [R] A_3_a : Gamma
        [J] T
        """),
    "DOWN": ("REQ", """
        [R] B_1_a : Un
        [S] A_1_a
        [R] B_2_a : Deux
        [S] A_2_a, A_1_a
        [R] B_3_a : Trois
        [S] Dérivée
        [D] Raison de la dérivation
        """),
    "TST": ("TEST", """
        [T] T_1_a : Test un
        [S] B_1_a
        [M] T
        [T] T_2_a : Test deux
        [S] B_2_a
        [M] I
        """),
    "RES": ("RES", """
        [X] T_1_a : OK
        [Date] 2026-01-01
        [X] T_2_a : KO
        """),
}
MINI_LINKS = [("DOWN", "UP", "couvre"), ("TST", "DOWN", "vérifie"), ("RES", "TST", "résultat")]


def spy_open(monkeypatch, spy) -> None:
    """Remplace ``open`` par ``spy`` partout où les bibliothèques et l'outil ouvrent des fichiers :
    ``builtins.open`` et ``io.open`` (pathlib passe par ``io.open``)."""
    import builtins
    import io
    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)



# --------------------------------------------------------------------------- sélecteur de fichier Tk réel
TK_FILE_DIALOG_DATA = "::tk::dialog::file::__tk_filedialog"


def answer_file_dialog(widget, path, timeout: float = 10.0) -> list[dict]:
    """Répond au sélecteur de fichier Tk réel (X11, implémenté en Tcl) dès qu'il s'affiche : saisit
    ``path`` et valide, comme l'utilisateur. Retourne une liste complétée, à l'ouverture, du titre,
    du dossier initial et du filtre affichés par le sélecteur."""
    seen: list[dict] = []
    deadline = time.monotonic() + timeout

    def poll():
        names = [n for n in widget.tk.splitlist(widget.tk.eval("info commands *.__tk_filedialog"))
                 if int(widget.tk.call("winfo", "exists", n)) and int(widget.tk.call("winfo", "ismapped", n))]
        if not names:
            if time.monotonic() < deadline:
                widget.after(50, poll)
            return
        fd = names[0]
        seen.append({"title": str(widget.tk.call("wm", "title", fd)),
                     "dir": str(widget.tk.eval(f"set {TK_FILE_DIALOG_DATA}(selectPath)")),
                     "filter": str(widget.tk.eval(f"set {TK_FILE_DIALOG_DATA}(filterType)"))})
        widget.tk.call(f"{fd}.contents.f2.ent", "delete", 0, "end")
        widget.tk.call(f"{fd}.contents.f2.ent", "insert", 0, str(path))
        widget.tk.call(f"{fd}.contents.f2.ok", "invoke")

    widget.after(50, poll)
    return seen


def confirm_form(parent, values: dict | None = None, browse: str | None = None, timeout: float = 10.0) -> list:
    """Remplit puis valide le prochain ``FormDialog`` modal ouvert sous ``parent`` ; ``browse`` : clé d'un
    champ fichier dont le bouton « … » est d'abord actionné. Retourne une liste complétée des valeurs
    du formulaire au moment de sa validation."""
    from tkinter import ttk

    from reqtrack.gui.widgets import FormDialog
    done: list = []
    deadline = time.monotonic() + timeout

    def poll():
        forms = [w for w in parent.winfo_children() if isinstance(w, FormDialog) and w.winfo_ismapped()]
        if not forms:
            if time.monotonic() < deadline:
                parent.after(50, poll)
            return
        form = forms[0]
        for key, value in (values or {}).items():
            form.set(key, value)
        if browse is not None:                # formulaire sans champ regex : rang du champ = rang de la clé
            row = list(form.vars).index(browse)
            button = next(w for w in form.body.grid_slaves(row=row, column=2) if isinstance(w, ttk.Button))
            button.invoke()
        done.append(form.values())
        form.ok()

    parent.after(50, poll)
    return done

def pump_until(app, condition, timeout: float = 120.0) -> float:
    """Traite les événements de l'IHM jusqu'à ``condition()`` ; retourne la pire durée d'un ``update``."""
    worst, t_end = 0.0, time.monotonic() + timeout
    while not condition():
        if time.monotonic() > t_end:
            raise TimeoutError("condition non atteinte")
        t0 = time.perf_counter()
        app.update()
        worst = max(worst, time.perf_counter() - t0)
        time.sleep(0.005)
    app.update()
    return worst


def open_and_analyse(app, project_path: Path, use_cache: bool = True, timeout: float = 120.0) -> float:
    """Ouvre un projet dans l'IHM, lance l'analyse et attend la fin ; retourne la pire durée d'événement."""
    assert app.open_project(project_path) is True
    app.no_cache.set(not use_cache)
    assert app.run_analysis() is True
    worst = pump_until(app, lambda: not app.analysing, timeout)
    assert app.result is not None, "analyse non terminée"
    return worst


def yaml_project(directory: Path, data: dict, name: str = "projet.rqtk.yaml", **documents: str) -> Path:
    """Écrit les documents ``nom=contenu`` (``__`` → ``.``) puis le projet ``data`` sérialisé en YAML."""
    import yaml
    for filename, content in documents.items():
        write(directory / filename.replace("__", "."), content)
    base = {"schema_version": 1, "project": {"name": "Essai de validation", "version": "1.0"}}
    path = directory / name
    path.write_text(yaml.safe_dump({**base, **data}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- projet des exigences dérivées
# Projet de TV_REQTRACK_0360_a, repris par TV_REQTRACK_0370_a (rapports) et TV_REQTRACK_0380_a (IHM).
DERIVED_TYPE = {
    "role": "exigence",
    "element": {"start": r"^\[R\]\s+(?P<id>[A-Z]+_\d{2})\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "item_pattern": r"[A-Z]+_\d{2}",
                    "kind": "couvre"}],
    "attributes": [{"name": "derivee", "pattern": r"^\[D\][ \t]*(?P<value>.*?)\s*$"}],
    "derived": {"marker": r"^\[S\]\s*Dérivée\s*$", "justification_attribute": "derivee"},
}
DERIVED_UP = "[R] UP_01 : Amont un\n[R] UP_02 : Amont deux\n"
DERIVED_DOWN = """
[R] DN_01 : Tracée
[S] UP_01
[R] DN_02 : Dérivée justifiée
[S] Dérivée
[D] Besoin interne de journalisation
[R] DN_03 : Dérivée sans justification
[S] Dérivée
[R] DN_04 : Dérivée à justification vide
[S] Dérivée
[D]
[R] DN_05 : Sans référence ni marqueur
[R] DN_06 : Marquée dérivée avec une référence
[S] UP_02
[S] Dérivée
[D] Raison
"""


def _derived_classes():
    from reqtrack.core.model import Derivation as D
    return {"DN_01": D.TRACED, "DN_02": D.DERIVED_JUSTIFIED, "DN_03": D.DERIVED_UNJUSTIFIED,
            "DN_04": D.DERIVED_UNJUSTIFIED, "DN_05": D.DERIVED_UNDECLARED, "DN_06": D.INCONSISTENT}


DERIVED_CLASSES = _derived_classes()


def derived_project(directory: Path, severity: str = "error", allow_derived: bool = True,
                    with_option: bool = True) -> Path:
    """Deux exigences amont, six aval couvrant chaque classe de dérivation ; vérifications de dérivation."""
    import copy
    up_type, down_type = copy.deepcopy(DERIVED_TYPE), copy.deepcopy(DERIVED_TYPE)
    if not with_option:
        del down_type["derived"]
    checks = [{"name": "justifiées", "kind": "derived_justified", "severity": severity, "documents": ["DN"]},
              {"name": "cohérence", "kind": "derived_consistency", "severity": "warning", "documents": ["DN"]},
              {"name": "source", "kind": "reference_required", "severity": "error", "documents": ["DN"],
               "params": {"allow_derived": allow_derived}}]
    data = {"doc_types": {"UPT": up_type, "DNT": down_type},
            "documents": [{"alias": "UP", "path": "up.md", "type": "UPT"}, {"alias": "DN", "path": "dn.md", "type": "DNT"}],
            "links": [{"downstream": "DN", "upstream": "UP", "kind": "couvre"}], "checks": checks}
    return yaml_project(directory, data, up__md=DERIVED_UP, dn__md=DERIVED_DOWN)


# --------------------------------------------------------------------------- édition de copies
_BLOCK = r"^\[(?:Exigence|Besoin|Test|Résultat)\]\s+{ident}\b.*?(?=^\[(?:Exigence|Besoin|Test|Résultat)\]\s|^#{{1,6}}\s|\Z)"


def edit_element(path: Path, ident: str, transform) -> None:
    """Remplace le bloc de l'élément ``ident`` d'une copie de document par ``transform(bloc)``."""
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(_BLOCK.format(ident=re.escape(ident)), re.MULTILINE | re.DOTALL)
    matches = list(pattern.finditer(text))
    assert len(matches) == 1, (path.name, ident, len(matches))
    m = matches[0]
    path.write_text(text[:m.start()] + transform(m.group(0)) + text[m.end():], encoding="utf-8")


def replace_source(block: str, new: str) -> str:
    """Remplace la ligne ``[Source]`` d'un bloc (``new`` vide : ligne supprimée)."""
    out, n = re.subn(r"^\[Source\][^\n]*\n?", new + ("\n" if new else ""), block, count=1, flags=re.MULTILINE)
    assert n == 1, block
    return out


# --------------------------------------------------------------------------- relecture des rapports
def read_html(path):
    text = path.read_text(encoding="utf-8")
    return {"text": text,
            "sections": re.findall(r'<section id="(s\d+)"', text),
            "toc": re.findall(r'<a href="#(s\d+)"', text),
            "rows": [b.count("<tr") for b in re.findall(r"<tbody>(.*?)</tbody>", text, re.S)]}


def read_docx(path):
    import docx
    doc = docx.Document(str(path))
    return {"doc": doc, "title": [p.text for p in doc.paragraphs if p.style.name == "Title"],
            "headings": [p.text for p in doc.paragraphs if p.style.name == "Heading 1"],
            "header": [c.text for row in doc.tables[0].rows for c in row.cells] if doc.tables else [],
            "rows": [len(t.rows) - 1 for t in doc.tables[1:]], "images": len(doc.inline_shapes)}


NOTICE = ROOT / "docs" / "notice" / "NOTICE_REQTRACK.md"
NOTICE_SECTIONS = ("Présentation", "Installation", "Prise en main avec l'exemple", "Décrire un projet",
                   "Mettre au point les expressions", "Vérifications", "Analyser et explorer les résultats",
                   "Impact et évolutions", "Rapports", "Résultats de tests", "Ligne de commande", "Dépannage")
NOTICE_IMAGE = re.compile(r"^[ \t]*!\[(?P<caption>[^\]]*)\]\((?P<src>[^)\s]+)\)[ \t]*$", re.M)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def check_notice() -> list[Path]:
    """Notice d'utilisation : sections attendues, chaque image citée présente (PNG légendé),
    aucune capture orpheline, DOCX contenant toutes les images. Renvoie les images citées."""
    text = NOTICE.read_text(encoding="utf-8")
    headings = [re.sub(r"^\d+\.\s*", "", h) for h in re.findall(r"^## (.+)$", text, re.M)]
    for wanted in NOTICE_SECTIONS:
        assert any(h.startswith(wanted) for h in headings), wanted
    assert "jamais" in text and "lecture seule" in text
    cited = NOTICE_IMAGE.findall(text)
    assert len(cited) >= 20
    images = [(NOTICE.parent / src).resolve() for _, src in cited]
    for (caption, src), path in zip(cited, images):
        assert caption.strip(), src
        assert path.is_file(), src
        with path.open("rb") as fh:
            assert fh.read(8) == PNG_MAGIC, src
    captures = {p.resolve() for p in (NOTICE.parent / "captures").glob("*.png")}
    assert captures == set(images), sorted(p.name for p in captures ^ set(images))
    assert read_docx(NOTICE.with_suffix(".docx"))["images"] == len(images)
    return images


def read_xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    first = wb.worksheets[0]
    return {"wb": wb, "summary": first.title,
            "header": [str(c.value) for row in first.iter_rows() for c in row if c.value is not None],
            "images": len(getattr(first, "_images", [])), "rows": [ws.max_row - 1 for ws in wb.worksheets[1:]]}


# --------------------------------------------------------------------------- DOCX en révision
REVISION_TAGS = {"ins": ("ins", "t"), "del": ("del", "delText"), "moveFrom": ("moveFrom", "t"),
                 "moveTo": ("moveTo", "t")}


def revised_docx(path: Path, paragraphs: list, date: str = "2026-12-01T10:00:00Z") -> Path:
    """Crée un DOCX à modifications suivies non acceptées.

    ``paragraphs`` : liste de ``(style, contenu)`` ; ``contenu`` est un texte, ou une liste de
    morceaux ``texte`` ou ``(nature, texte, auteur)`` avec nature ``ins``, ``del``, ``moveFrom`` ou
    ``moveTo``. Un style absent du modèle est créé (style de paragraphe basé sur Normal)."""
    import docx
    from docx.enum.style import WD_STYLE_TYPE
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from xml.sax.saxutils import escape, quoteattr

    doc = docx.Document()
    names = {s.name for s in doc.styles}
    ident = 0
    for style, content in paragraphs:
        if style and style not in names:
            doc.styles.add_style(style, WD_STYLE_TYPE.PARAGRAPH).base_style = doc.styles["Normal"]
            names.add(style)
        par = doc.add_paragraph(style=style or None)
        for part in [content] if isinstance(content, str) else content:
            if isinstance(part, str):
                par.add_run(part)
                continue
            kind, text, author = part
            tag, text_tag = REVISION_TAGS[kind]
            ident += 1
            par._p.append(parse_xml(
                f'<w:{tag} {nsdecls("w")} w:id="{ident}" w:author={quoteattr(author)} w:date="{date}">'
                f'<w:r><w:{text_tag} xml:space="preserve">{escape(text)}</w:{text_tag}></w:r></w:{tag}>'))
    doc.save(path)
    return path


def docx_revision_count(path: Path) -> int:
    """Nombre de révisions (insertions, suppressions, déplacements) d'un DOCX, lu sans l'outil."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    return len(re.findall(r"<w:(?:ins|del|moveFrom|moveTo)\b", xml))


def bookmarked_pdf(path: Path, pages: list) -> Path:
    """Crée un PDF à signets : ``pages`` = liste de ``(lignes, [(intitulé du signet, niveau), …])``,
    niveaux à partir de 0 (reportlab) ; chaque signet désigne sa page."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    _width, height = A4
    for n, (lines, marks) in enumerate(pages):
        for i, line in enumerate(lines):
            c.drawString(50, height - 50 - 16 * i, line)
        for j, (title, level) in enumerate(marks):
            key = f"p{n}m{j}"
            c.bookmarkPage(key)
            c.addOutlineEntry(title, key, level=level)
        c.showPage()
    c.save()
    return path


# --------------------------------------------------------------------------- souris sur un canevas
def visible(canvas, x: float, y: float) -> tuple[int, int]:
    """Fait défiler le canevas pour montrer (x, y) et renvoie la position dans la fenêtre."""
    region = [float(v) for v in str(canvas.cget("scrollregion")).split()] or [0, 0, 1, 1]
    height = canvas.winfo_height()
    if not canvas.canvasy(0) <= y <= canvas.canvasy(height) - 10 and region[3] > height:
        canvas.yview_moveto(max(y - height / 2, 0) / region[3])
        canvas.update()
    return int(x - canvas.canvasx(0)), int(y - canvas.canvasy(0))


def mouse_click(canvas, x: float, y: float) -> None:
    wx, wy = visible(canvas, x, y)
    canvas.event_generate("<Motion>", x=wx, y=wy)
    canvas.event_generate("<ButtonPress-1>", x=wx, y=wy)
    canvas.event_generate("<ButtonRelease-1>", x=wx, y=wy)
    canvas.update()


def mouse_drag(canvas, x: float, y: float, dx: float, dy: float, steps: int = 6) -> None:
    wx, wy = visible(canvas, x, y)
    canvas.event_generate("<ButtonPress-1>", x=wx, y=wy)
    for i in range(1, steps + 1):
        canvas.event_generate("<B1-Motion>", x=int(wx + dx * i / steps), y=int(wy + dy * i / steps))
        canvas.update()
    canvas.event_generate("<ButtonRelease-1>", x=int(wx + dx), y=int(wy + dy))
    canvas.update()


# Bibliothèque et plan de recette communs aux essais des bibliothèques (TV_0460, TV_0480, TA_0017)
# et aux captures de la notice.
ESSAIS_LIBRARY = r"""
library: {name: Essais partagés, version: '1.2'}
doc_types:
  ESSAIS_GENERIQUE:
    params:
      prefixe: {description: Préfixe des identifiants des essais}
      niveau: {description: Marque de titre qui ouvre un essai, default: '##'}
      cible: {description: Identifiants vérifiés, default: 'CPT_\d{3}'}
    role: test
    element:
      start: '^{{niveau}}\s+(?P<id>{{prefixe}}-\d{2})\s*:\s*(?P<title>.+?)\s*$'
      end: '^(?=#{1,2}\s)'
    references:
      - {name: verifie, pattern: '^Vérifie\s*:\s*(?P<refs>.+)$', item_pattern: '{{cible}}', kind: vérifie}
    attributes:
      - {name: methode, pattern: '^Méthode\s*:\s*(?P<value>[IADT])\s*$'}
checks:
  METHODE_OBLIGATOIRE:
    description: Méthode d'essai renseignée
    kind: attribute_required
    severity: error
    params: {attribute: methode}
"""

RECETTE_DOC = """
# Recette

### REC-01 : Alarme de niveau haut
Vérifie : CPT_010
Méthode : D

### REC-02 : Journal des commandes
Vérifie : CPT_040
"""
