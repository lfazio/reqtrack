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


def open_designer(app, spec=None, **kw):
    """Ouvre le concepteur de rapport (non modal) sur le projet et le résultat de l'IHM ``app``."""
    from reqtrack.gui.report_designer import ReportDesigner
    kw.setdefault("dialogs", app.dialogs)
    d = ReportDesigner(app, app.project, app.result, spec, modal=False, app=app, **kw)
    d.geometry("1024x740+0+0")
    app.update()
    d.flush()
    app.update()
    return d


def timed_update(widget) -> float:
    """Durée en millisecondes d'un passage de la boucle d'événements."""
    start = time.perf_counter()
    widget.update()
    return (time.perf_counter() - start) * 1000


def designer_drag(d, source, source_iid, target_iid, frac) -> float:
    """Glisser-déposer à la souris dans le concepteur ``d`` : pression sur ``source_iid`` (palette ou
    structure), mouvements puis relâchement à la hauteur ``frac`` de la ligne ``target_iid`` de la
    structure ; retourne la pire durée d'un passage de la boucle d'événements (ms)."""
    def point(widget, iid, f=0.5):
        x, y, _w, h = widget.bbox(iid)
        return widget.winfo_rootx() + x + 140, widget.winfo_rooty() + y + int(h * f)
    source.see(source_iid)
    d.tree.see(target_iid)
    d.update()
    sx, sy = point(source, source_iid)
    tx, ty = point(d.tree, target_iid, frac)
    source.event_generate("<ButtonPress-1>", x=sx - source.winfo_rootx(), y=sy - source.winfo_rooty(),
                          rootx=sx, rooty=sy)
    worst = 0.0
    for k in range(1, 6):
        x, y = sx + (tx - sx) * k // 5, sy + (ty - sy) * k // 5
        source.event_generate("<B1-Motion>", x=x - source.winfo_rootx(), y=y - source.winfo_rooty(), rootx=x, rooty=y)
        worst = max(worst, timed_update(d))
    source.event_generate("<ButtonRelease-1>", x=tx - source.winfo_rootx(), y=ty - source.winfo_rooty(),
                          rootx=tx, rooty=ty)
    return max(worst, timed_update(d))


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
    rebuild_docx(path)


_BUILD_DOCX = None


def rebuild_docx(md_path: Path) -> Path | None:
    """Régénère, par ``docs/build_docx.py``, le DOCX voisin d'une copie Markdown modifiée, s'il
    existe : le projet de la documentation lit BU, SRS, SDS et SDD en DOCX, et leurs sources restent
    les fichiers Markdown. Refuse de toucher aux documents d'origine."""
    global _BUILD_DOCX
    md_path = Path(md_path)
    target = md_path.with_suffix(".docx")
    if md_path.suffix != ".md" or not target.is_file():
        return None
    originals = (ROOT / "docs").resolve()
    assert originals not in md_path.resolve().parents, f"document d'origine : {md_path}"
    if _BUILD_DOCX is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("reqtrack_build_docx", ROOT / "docs" / "build_docx.py")
        _BUILD_DOCX = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_BUILD_DOCX)
    return _BUILD_DOCX.convert(md_path)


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


def docx_sequence(path) -> list:
    """Corps d'un DOCX dans son ordre : ``("p", texte, images)`` pour un paragraphe (``images`` :
    nombre d'images qu'il porte) et ``("table", lignes)`` pour un tableau, chaque cellule étant la
    liste de ses paragraphes ``(texte, images)``."""
    import docx
    from docx.oxml.ns import qn
    doc = docx.Document(str(path))

    def para(p) -> tuple[str, int]:
        text = "".join("\n" if n.tag == qn("w:br") else (n.text or "") for n in p.iter(qn("w:t"), qn("w:br")))
        return text, len(p.findall(".//" + qn("w:drawing")))

    out: list = []
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            out.append(("p", *para(child)))
        elif child.tag == qn("w:tbl"):
            out.append(("table", [[[para(p) for p in tc.findall(qn("w:p"))] for tc in tr.findall(qn("w:tc"))]
                                  for tr in child.findall(qn("w:tr"))]))
    return out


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


# --------------------------------------------------------------------------- souris sur un arbre
class At:
    """Événement de souris minimal (coordonnées dans le widget et à l'écran)."""

    def __init__(self, x=0, y=0):
        self.x, self.y, self.x_root, self.y_root = x, y, x, y


def tree_point(tree, item, part: str = "text") -> tuple[int, int]:
    """Point du signe d'ouverture (``part="indicator"``) ou du texte d'une ligne, amenée en vue."""
    tree.see(item)
    tree.update()
    x0, y0, width, height = tree.bbox(item)
    while y0 + height > tree.winfo_height() and tree.yview()[1] < 1:   # ligne coupée au bas de l'arbre
        tree.yview_scroll(1, "units")
        tree.update()
        x0, y0, width, height = tree.bbox(item)
    y = y0 + height // 2
    for x in range(0, x0 + width):
        if tree.identify_row(y) == item and str(tree.identify_element(x, y)).endswith(part):
            return x, y
    raise AssertionError(f"{part} introuvable pour {item}")


def tree_ctrl_click(tree, item, part: str = "indicator") -> None:
    """Ctrl-clic sur le signe d'ouverture (ou le texte) d'une ligne."""
    x, y = tree_point(tree, item, part)
    tree.event_generate("<Control-Button-1>", x=x, y=y)
    tree.event_generate("<ButtonRelease-1>", x=x, y=y)
    tree.update()


def tree_click(tree, item, modifier: str = "") -> None:
    """Clic sur une ligne, au début de sa première colonne, comme à la souris ; ``modifier`` : "Shift"
    (plage depuis la dernière ligne cliquée) ou "Control" (ligne ajoutée ou retirée de la sélection)."""
    tree.see(item)
    tree.update()
    x0, y0, _width, height = tree.bbox(item)
    x, y = x0 + 10, y0 + height // 2
    assert tree.identify_row(y) == item, f"ligne {item} hors de vue"
    tree.event_generate(f"<{modifier}-Button-1>" if modifier else "<Button-1>", x=x, y=y)
    tree.event_generate("<ButtonRelease-1>", x=x, y=y)
    tree.update()


def tree_nodes(tree, parent: str = "") -> list[str]:
    """Toutes les lignes, ordre d'affichage (préfixe)."""
    out = []
    for iid in tree.get_children(parent):
        out.append(iid)
        out += tree_nodes(tree, iid)
    return out


def tree_open_state(tree) -> dict[str, bool]:
    """État d'ouverture des nœuds qui ont des enfants."""
    return {i: bool(tree.tk.getboolean(tree.item(i, "open"))) for i in tree_nodes(tree) if tree.get_children(i)}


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


# --------------------------------------------------------------------------- images et tableaux Word
def png_bytes(width: int = 40, height: int = 20, color=(200, 30, 30), fmt: str = "PNG") -> bytes:
    """Image synthétique (Pillow, fourni avec pdfplumber) au format demandé."""
    import io

    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format=fmt)
    return buf.getvalue()


def add_docx_image(paragraph, data: bytes, alt: str = "", width_cm: float = 2.0):
    """Image en ligne à la fin d'un paragraphe python-docx, avec texte de remplacement."""
    import io

    from docx.shared import Cm
    shape = paragraph.add_run().add_picture(io.BytesIO(data), width=Cm(width_cm))
    if alt:
        shape._inline.docPr.set("descr", alt)
    return shape


def mark_header_rows(table, count: int) -> None:
    """Marque les ``count`` premières lignes d'un tableau python-docx comme lignes d'en-tête."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for row in table.rows[:count]:
        trpr = row._tr.get_or_add_trPr()
        flag = OxmlElement("w:tblHeader")
        flag.set(qn("w:val"), "true")
        trpr.append(flag)


EMF_PAYLOAD = b"\x01\x00\x00\x00EMF-synthetique"


def replace_media(path: Path, extension: str = ".png", new_extension: str = ".emf",
                  content_type: str = "image/x-emf", payload: bytes = EMF_PAYLOAD) -> Path:
    """Remplace, dans un DOCX créé par l'essai, chaque image d'extension ``extension`` par un
    contenu ``payload`` de type ``content_type`` (image non affichable, EMF par défaut)."""
    import zipfile
    tmp = path.with_suffix(".tmp.docx")
    path.replace(tmp)
    with zipfile.ZipFile(tmp) as zin, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            content = zin.read(item.filename)
            name = item.filename
            if name.startswith("word/media/") and name.endswith(extension):
                name, content = name[:-len(extension)] + new_extension, payload
            elif name == "word/_rels/document.xml.rels":
                content = content.replace(extension.encode(), new_extension.encode())
            elif name == "[Content_Types].xml":
                content = content.replace(b"</Types>", f'<Default Extension="{new_extension[1:]}" '
                                          f'ContentType="{content_type}"/></Types>'.encode())
            zout.writestr(name, content)
    tmp.unlink()
    return path


def emf_docx(path: Path, blocks: list) -> Path:
    """DOCX dont les images sont au format EMF (non affichable) : on écrit d'abord des PNG, puis on
    remplace les parties image dans l'archive par un contenu EMF et son type."""
    import docx
    doc = docx.Document()
    for text, data in blocks:
        paragraph = doc.add_paragraph(text)
        if data is not None:
            add_docx_image(paragraph, data, "schéma EMF")
    doc.save(path)
    return replace_media(path)


# --------------------------------------------------------------------------- projet à contenu riche
RICH_PLAN = """# Plan d'essais

[Test] TS_0001 : Essai des seuils
[Source] EX_0001
[Méthode] T

[Test] TS_0002 : Essai du schéma
[Source] EX_0002
[Méthode] D
"""
RICH_REPORT = """# Rapport d'essais

[Test] TS_0001
[Resultat] PASS

[Test] TS_0002
[Resultat] FAIL
[Justification] Schéma incomplet.
"""
RICH_PROJECT = """schema_version: 1
project: {name: Contenu riche, version: '1'}
documents:
  - {alias: SPEC, path: spec.docx, type: EXIGENCE_BALISEE, description: Spécification Word,
     params: {identifiant: 'EX_\\d{4}'}}
  - {alias: PT, path: plan.md, type: PLAN_TEST_BALISE, params: {identifiant: 'TS_\\d{4}', source: 'EX_\\d{4}'}}
  - {alias: RT, path: rapport.md, type: RAPPORT_TEST_BALISE, modifies: PT, params: {identifiant: 'TS_\\d{4}'}}
links:
  - {downstream: PT, upstream: SPEC, kind: vérifie}
"""
def rich_images() -> dict[str, bytes]:
    """Images du projet à contenu riche ; l'image « emf » est écrite en GIF puis remplacée."""
    return {"png": png_bytes(120, 60), "jpeg": png_bytes(80, 40, (20, 140, 60), "JPEG"),
            "emf": png_bytes(10, 10, (0, 0, 0), "GIF")}


MIXED_PROJECT = """schema_version: 1
project: {name: Contenu entremêlé, version: '1'}
documents:
  - {alias: SPEC, path: mixte.docx, type: EXIGENCE_BALISEE, description: Spécification Word,
     params: {identifiant: 'EX-\\d{3}'}}
"""
MIXED_DIAGRAM = "Diagramme des modes"
MIXED_ICON = "voyant rouge"
MIXED_CELL_IMAGE = "courbe de seuil"
MIXED_CELL_ICON = "repère P1"


def mixed_docx(path: Path) -> Path:
    """DOCX dont la description d'EX-001 mêle, dans cet ordre : paragraphe, tableau, paragraphe,
    schéma seul dans son paragraphe, pictogramme placé dans une phrase, paragraphe, tableau dont
    une cellule mêle texte, image et texte et une autre porte une image en ligne, paragraphe ;
    EX-002 est du texte seul (SDD_REQTRACK_FR_0710_a)."""
    import docx
    d = docx.Document()
    d.add_heading("1 Exigences", 1)
    d.add_paragraph("[Exigence] EX-001 : Pilotage des pompes")
    d.add_paragraph("Le système pilote les pompes selon les modes suivants :")
    t = d.add_table(rows=3, cols=2)
    for i, row in enumerate([["Mode", "Comportement"], ["Auto", "Régulation sur consigne"],
                             ["Manuel", "Commande opérateur"]]):
        for j, value in enumerate(row):
            t.cell(i, j).text = value
    mark_header_rows(t, 1)
    d.add_paragraph("Le passage d'un mode à l'autre suit le diagramme :")
    add_docx_image(d.add_paragraph(), png_bytes(360, 120, (30, 80, 160)), MIXED_DIAGRAM, 8)
    p = d.add_paragraph("Le voyant ")
    add_docx_image(p, png_bytes(24, 24, (200, 30, 30)), MIXED_ICON, 0.5)
    p.add_run(" signale un défaut de la pompe.")
    d.add_paragraph("Seuils de déclenchement par pompe :")
    t = d.add_table(rows=2, cols=3)
    for j, value in enumerate(["Pompe", "Seuil", "Repère"]):
        t.cell(0, j).text = value
    t.cell(1, 0).text = "P1"
    cell = t.cell(1, 1)
    cell.text = "Seuil haut"
    add_docx_image(cell.add_paragraph(), png_bytes(90, 40, (20, 140, 60)), MIXED_CELL_IMAGE, 2.4)
    cell.add_paragraph("4 bar")
    cell = t.cell(1, 2)
    cell.text = "Repère "
    add_docx_image(cell.paragraphs[0], png_bytes(18, 18, (200, 120, 0)), MIXED_CELL_ICON, 0.5)
    cell.paragraphs[0].add_run(" sur le synoptique")
    mark_header_rows(t, 1)
    d.add_paragraph("En cas de perte de communication, la pompe passe en repli.")
    d.add_paragraph("[Exigence] EX-002 : Journal")
    d.add_paragraph("Le système journalise les commandes.")
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(path)
    return path


def mixed_project(directory: Path) -> Path:
    """Projet d'un document : ``mixed_docx``, type standard EXIGENCE_BALISEE. Retourne le projet."""
    mixed_docx(directory / "mixte.docx")
    return write(directory / "mixte.rqtk.yaml", MIXED_PROJECT)


def rich_project(directory: Path) -> Path:
    """Projet dont la spécification Word comporte titres, tableaux (fusions, en-tête, image de
    cellule, une exigence par ligne) et images PNG, JPEG et EMF ; un plan et son rapport
    modificateur en Markdown. Retourne le fichier projet (SDD_REQTRACK_FR_0710_a)."""
    import docx
    images = rich_images()
    directory.mkdir(parents=True, exist_ok=True)
    d = docx.Document()
    d.add_heading("1 Exigences", 1)
    d.add_heading("1.1 Seuils", 2)
    d.add_paragraph("[Exigence] EX_0001 : Seuils d'alarme")
    d.add_paragraph("Les seuils sont :")
    t = d.add_table(rows=3, cols=3)
    for i, row in enumerate([["Grandeur", "Bas", "Haut"], ["T", "10", "90"], ["P", "1", "5"]]):
        for j, value in enumerate(row):
            t.cell(i, j).text = value
    t.cell(1, 0).merge(t.cell(2, 0)).text = "T et P"
    mark_header_rows(t, 1)
    d.add_paragraph("[Justification] T")
    d.add_heading("1.2 Schémas", 2)
    d.add_paragraph("[Exigence] EX_0002 : Schéma de principe")
    d.add_paragraph("Voir les schémas :")
    add_docx_image(d.add_paragraph(), images["png"], "schéma PNG", 3.2)
    add_docx_image(d.add_paragraph(), images["jpeg"], "photo JPEG", 2.1)
    add_docx_image(d.add_paragraph(), images["emf"], "schéma EMF", 1.0)
    d.add_paragraph("[Justification] D")
    d.add_heading("2 Tableau d'exigences", 1)
    t = d.add_table(rows=3, cols=2)
    for i, row in enumerate([["Exigence", "Description"], ["[Exigence] EX_0003 : Ligne 1", "desc 1"],
                             ["[Exigence] EX_0004 : Ligne 2", "desc 2"]]):
        for j, value in enumerate(row):
            t.cell(i, j).text = value
    add_docx_image(t.cell(2, 1).add_paragraph(), images["png"], "icône")
    mark_header_rows(t, 1)
    d.add_heading("3 Divers", 1)
    d.add_paragraph("[Exigence] EX_0005 : Exigence simple")
    d.add_paragraph("Texte sans tableau ni image.")
    d.add_heading("[Exigence] EX_0006 : Exigence portée par un titre", 2)
    d.add_paragraph("Corps de l'exigence titre.")
    d.save(directory / "spec.docx")
    replace_media(directory / "spec.docx", ".gif")
    write(directory / "plan.md", RICH_PLAN)
    write(directory / "rapport.md", RICH_REPORT)
    return write(directory / "rich.rqtk.yaml", RICH_PROJECT)


# --------------------------------------------------------------------------- matrice de conformité
# Projet de TU_REQTRACK_0540_a, repris par TU_REQTRACK_0550_a (IHM), TV_REQTRACK_0520_a et TV_REQTRACK_0530_a.
CONFORMITY_NEEDS = """# Besoins du client

[Besoin] BES_001_a : Saisie des mesures
Le système doit permettre la saisie des mesures.
[Conformité] C

[Besoin] BES_002_a : Export des mesures
Le système doit exporter les mesures.
[Conformité] C

[Besoin] BES_003_a : Import des mesures
Le système doit importer les mesures d'un autre outil.
[Conformité] PC

[Besoin] BES_004_a : Archivage papier
Le système doit imprimer une archive papier.
[Conformité] N/A

[Besoin] BES_005_a : Impression des rapports
Le système doit imprimer les rapports.

[Besoin] BES_006_a : Sauvegarde
Le système doit sauvegarder les mesures.
[Conformité] TOTAL

[Besoin] BES_007_b : Recherche
Le système doit rechercher une mesure par date.
[Conformité] C

[Besoin] BES_008_a : Statistiques
Le système doit calculer des statistiques.
[Conformité] C

[Besoin] BES_009_a : Alarmes
Le système doit signaler les dépassements.
[Conformité] NC
"""
CONFORMITY_SPEC = """# Spécification

[Exigence] SP_001_a : Formulaire de saisie
[Source] BES_001_a

[Exigence] SP_002_a : Export CSV
[Source] BES_002_a

[Exigence] SP_003_a : Import CSV
[Source] BES_003_a

[Exigence] SP_007_a : Recherche par date
[Source] BES_007_b

[Exigence] SP_008_a : Moyenne et écart type
[Source] BES_008_a, BES_001_a
"""
CONFORMITY_PLAN = """# Plan de validation

[Test] TV_001_a : Saisie et statistiques
[Source] SP_001_a, SP_008_a
[Méthode] T

[Test] TV_002_a : Export
[Source] SP_002_a
[Méthode] T

[Test] TV_003_a : Import
[Source] SP_003_a
[Méthode] T

[Test] TV_007_a : Recherche
[Source] SP_007_a
[Méthode] T
"""
CONFORMITY_RESULTS = """# Rapport de validation

[Test] TV_001_a
[Resultat] PASS

[Test] TV_002_a
[Resultat] FAIL
[Justification] export incomplet

[Test] TV_003_a
[Resultat] PASS

[Test] TV_007_a
[Resultat] PASS
"""
CONFORMITY_AGREEMENTS = """# Accords d'essai
schema_version: 1
agreements:
  BES:
    BES_001_a: C
    BES_002_a: {level: C, date: '2026-12-01'}
    BES_003_a: {level: PC, date: '2026-12-01'}
    BES_004_a: {level: N/A, comment: Sans objet pour ce client, date: '2026-12-01'}
    BES_005_a: {level: C, date: '2026-12-01'}
    BES_007_a: {level: C, comment: Accord sur l'indice a, date: '2026-11-20'}
    BES_008_a: {level: PC, comment: Statistiques limitées à la moyenne, date: '2026-12-01'}
    BES_099_a: {level: NC, comment: Besoin retiré, date: '2026-12-01'}
"""
# anomalies de conformité attendues, par exigence ("" : anomalie sans élément)
CONFORMITY_ISSUES = {
    "BES_002_a": ["conformity_unverified"],
    "BES_003_a": ["conformity_comment_missing"],
    "BES_005_a": ["conformity_expected_missing", "conformity_unverified"],
    "BES_006_a": ["conformity_invalid", "conformity_missing"],
    "BES_007_b": ["conformity_obsolete"],
    "BES_008_a": ["conformity_gap"],
    "BES_009_a": ["conformity_missing"],
    "": ["conformity_unknown"],
}


def _conformity_data(needs_path: str, needs_type: str = "md") -> dict:
    tag = {"balise": "Besoin", "identifiant": r"BES_\d{3}_[a-z]"}
    if needs_type == "docx":
        tag["fin"] = r"^(?=\[Besoin\])"
    return {
        "documents": [
            {"alias": "BES", "path": needs_path, "type": "EXIGENCE_BALISEE", "params": tag},
            {"alias": "SRS", "path": "spec.md", "type": "EXIGENCE_BALISEE",
             "params": {"identifiant": r"SP_\d{3}_[a-z]", "source": r"BES_\d{3}_[a-z]"}},
            {"alias": "PTV", "path": "plan.md", "type": "PLAN_TEST_BALISE",
             "params": {"identifiant": r"TV_\d{3}_[a-z]", "source": r"SP_\d{3}_[a-z]"}},
            {"alias": "RTV", "path": "rapport.md", "type": "RAPPORT_TEST_BALISE", "modifies": "PTV",
             "params": {"identifiant": r"TV_\d{3}_[a-z]"}},
        ],
        "links": [{"downstream": "SRS", "upstream": "BES", "kind": "couvre"},
                  {"downstream": "PTV", "upstream": "SRS", "kind": "vérifie"}],
        "conformity": {"file": "projet.conformite.yaml", "documents": ["BES"]},
    }


def needs_docx(path: Path, text: str = CONFORMITY_NEEDS) -> Path:
    """Besoins de ``conformity_project`` en Word : un titre de niveau 1, un paragraphe par ligne."""
    import docx
    doc = docx.Document()
    for line in text.splitlines():
        if line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.strip():
            doc.add_paragraph(line)
    doc.save(path)
    return path


def conformity_project(directory: Path, agreements: bool = True, configured: bool = True,
                       word: bool = False) -> Path:
    """Besoins aux niveaux attendus C, C, PC, N/A, absent, invalide, C (indice b), C, NC ; une SRS, un
    plan et son rapport (PASS et FAIL) ; fichier des accords couvrant chaque cas d'anomalie. ``word`` :
    besoins lus dans un DOCX (mêmes paragraphes) ; ``configured=False`` : projet sans matrice."""
    directory.mkdir(parents=True, exist_ok=True)
    needs = "besoins.md"
    if word:
        needs = "besoins.docx"
        needs_docx(directory / needs)
    data = _conformity_data(needs, "docx" if word else "md")
    if not configured:
        del data["conformity"]
    files = {"spec__md": CONFORMITY_SPEC, "plan__md": CONFORMITY_PLAN, "rapport__md": CONFORMITY_RESULTS}
    if not word:
        files["besoins__md"] = CONFORMITY_NEEDS
    if agreements and configured:
        files["projet__conformite__yaml"] = CONFORMITY_AGREEMENTS
    return yaml_project(directory, data, **files)


def campaign_warnings(result, needs: str = "BU") -> set[str]:
    """Avertissements de l'analyse de ``docs/`` qui dépendent des verdicts de la dernière campagne.

    Les besoins sont convenus « C » avec le client : tant que la V&V ne le déclare pas vérifié (un
    essai en échec, ou TA_REQTRACK_0008_a sans les résultats de l'intégration continue), l'analyse
    signale ``conformity_unverified``. L'essai vérifie que ces avertissements désignent exactement les
    besoins non vérifiés, et retourne leurs identifiants : les autres comptes ne dépendent pas de la
    campagne et restent comparés à ``expected_docs.yaml``."""
    from reqtrack.core.vv import VStatus

    got = {i.element for i in result.issues if i.code == "conformity_unverified"}
    assert all(i.severity == "warning" and i.doc == needs for i in result.issues if i.code == "conformity_unverified")
    unverified = {row.element.id for row in result.conformity[needs].rows
                  if row.agreed == "C" and result.vv.req_status[row.element.key] != VStatus.VERIFIED}
    assert got == unverified
    return got
