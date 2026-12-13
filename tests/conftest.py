"""Fixtures communes : génération de documents de test et isolation de l'environnement
(SDD_REQTRACK_NFR_0070_a)."""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from reqtrack import guard

from vtools import MINI_DOCS, MINI_LINKS  # noqa: F401 - mini-projet V partagé par les fixtures


@pytest.fixture(autouse=True)
def _isolation(tmp_path, monkeypatch):
    """Répertoire de configuration temporaire et garde d'écriture vierge pour chaque test."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "_config"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "_appdata"))
    guard.clear()
    yield
    guard.clear()


# --------------------------------------------------------------------------- Markdown / texte
@pytest.fixture
def write_md(tmp_path):
    def _write(name: str, content: str, encoding: str = "utf-8") -> Path:
        path = tmp_path / name
        path.write_bytes(textwrap.dedent(content).lstrip("\n").encode(encoding))
        return path
    return _write


# --------------------------------------------------------------------------- DOCX
@pytest.fixture
def make_docx(tmp_path):
    """Crée un DOCX. ``blocks`` : liste de ("p", texte, style) | ("table", [[cellules]], options)
    | ("merged", [[cellules]]) | ("nested", texte_externe, [[cellules internes]])
    | ("image", octets, texte_de_remplacement) | ("text_image", texte, octets, texte_de_remplacement).

    Options d'un tableau (SDD_REQTRACK_FR_0680_a) : ``header`` (nombre de lignes d'en-tête),
    ``merges`` (liste de ((ligne, colonne), (ligne, colonne)) à fusionner), ``images``
    ({(ligne, colonne): (octets, texte de remplacement)})."""
    docx = pytest.importorskip("docx")
    from vtools import add_docx_image, mark_header_rows

    def _make(name: str, blocks: list, header: str | None = None, footer: str | None = None) -> Path:
        doc = docx.Document()
        if header:
            doc.sections[0].header.paragraphs[0].text = header
        if footer:
            doc.sections[0].footer.paragraphs[0].text = footer
        for block in blocks:
            kind = block[0]
            if kind == "p":
                doc.add_paragraph(block[1], style=block[2] if len(block) > 2 else None)
            elif kind in ("table", "merged"):
                rows = block[1]
                options = block[2] if len(block) > 2 else {}
                table = doc.add_table(rows=len(rows), cols=len(rows[0]))
                for i, row in enumerate(rows):
                    for j, value in enumerate(row):
                        table.cell(i, j).text = value
                if kind == "merged":
                    merged = table.cell(0, 0).merge(table.cell(0, 1))
                    merged.text = rows[0][0]
                for (r0, c0), (r1, c1) in options.get("merges", ()):
                    merged = table.cell(r0, c0).merge(table.cell(r1, c1))
                    merged.text = rows[r0][c0]
                for (r, c), (data, alt) in options.get("images", {}).items():
                    add_docx_image(table.cell(r, c).add_paragraph(), data, alt)
                mark_header_rows(table, options.get("header", 0))
            elif kind == "nested":
                table = doc.add_table(rows=1, cols=1)
                cell = table.cell(0, 0)
                cell.text = block[1]
                inner_rows = block[2]
                inner = cell.add_table(rows=len(inner_rows), cols=len(inner_rows[0]))
                for i, row in enumerate(inner_rows):
                    for j, value in enumerate(row):
                        inner.cell(i, j).text = value
            elif kind == "image":
                add_docx_image(doc.add_paragraph(), block[1], block[2] if len(block) > 2 else "")
            elif kind == "text_image":
                add_docx_image(doc.add_paragraph(block[1]), block[2], block[3] if len(block) > 3 else "")
        path = tmp_path / name
        doc.save(path)
        return path
    return _make


# --------------------------------------------------------------------------- PDF
@pytest.fixture
def make_pdf(tmp_path):
    """Crée un PDF : ``pages`` = liste de listes de lignes ; en-tête / pied optionnels."""
    pytest.importorskip("reportlab")
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    def _make(name: str, pages: list[list[str]], header: str | None = None,
              footer: bool = False) -> Path:
        path = tmp_path / name
        c = canvas.Canvas(str(path), pagesize=A4)
        width, height = A4
        for n, lines in enumerate(pages, start=1):
            y = height - 50
            if header:
                c.drawString(50, y, header)
                y -= 30
            for line in lines:
                c.drawString(50, y, line)
                y -= 16
            if footer:
                c.drawString(50, 30, f"Page {n}/{len(pages)}")
            c.showPage()
        c.save()
        return path
    return _make


# --------------------------------------------------------------------------- JUnit
JUNIT_SAMPLE = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="4">
    <testcase classname="tests.unit.test_a" name="test_TU_X_0001_a_ok" time="0.010">
      <properties><property name="test_id" value="TU_X_0009_a"/></properties>
    </testcase>
    <testcase classname="tests.unit.test_a" name="test_TU_X_0002_a_ko" time="0.020">
      <failure message="assert 1 == 2">trace</failure>
    </testcase>
    <testcase classname="tests.unit.test_b" name="test_TU_X_0003_a_err" time="0.030">
      <error message="boom">trace</error>
    </testcase>
    <testcase classname="tests.unit.test_b" name="test_TU_X_0004_a_skip" time="0">
      <skipped message="non applicable"/>
    </testcase>
  </testsuite>
</testsuites>
"""


@pytest.fixture
def junit_file(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(JUNIT_SAMPLE, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- mini-projets
STD_TYPES = {
    "REQ": {
        "role": "exigence",
        "element": {"start": r"^\[R\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
        "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$",
                        "item_pattern": r"[A-Z]+\d*_\d+(?:_[a-z])?", "kind": "couvre"}],
        "attributes": [{"name": "justification", "pattern": r"^\[J\]\s*(?P<value>.+?)\s*$"},
                       {"name": "derivee", "pattern": r"^\[D\][ \t]*(?P<value>.*?)\s*$"}],
        "revision": r"^(?P<base>.+)_(?P<rev>[a-z])$",
        "derived": {"marker": r"^\[S\]\s*Dérivée\s*$", "justification_attribute": "derivee"},
    },
    "TEST": {
        "role": "test",
        "element": {"start": r"^\[T\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
        "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$",
                        "item_pattern": r"[A-Z]+\d*_\d+(?:_[a-z])?", "kind": "vérifie"}],
        "attributes": [{"name": "methode", "pattern": r"^\[M\]\s*(?P<value>.+?)\s*$", "split": r"[,\s]+"}],
        "revision": r"^(?P<base>.+)_(?P<rev>[a-z])$",
    },
    "RES": {
        "role": "résultat",
        "element": {"start": r"^\[X\]\s+(?P<id>\S+)\s*:\s*(?P<title>\S+)", "end": r"^(?=#)"},
        "references": [{"name": "cas", "pattern": r"^\[X\]\s+(?P<ref>\S+)", "kind": "résultat"}],
        "attributes": [{"name": "verdict", "pattern": r"^\[X\]\s+\S+\s*:\s*(?P<value>\S+)"},
                       {"name": "date", "pattern": r"^\[Date\]\s*(?P<value>\S+)"}],
        "verdict_attribute": "verdict",
        "verdict_map": {"OK": "PASSED", "KO": "FAILED", "NE": "NOT_RUN", "NA": "NOT_APPLICABLE"},
        "date_attribute": "date",
    },
}


@pytest.fixture
def make_project(tmp_path):
    """Crée un projet : ``docs`` = {alias: (type, contenu Markdown[, document modifié])} ;
    liens (aval, amont, nature)."""
    from reqtrack.core.project_io import project_from_dict

    def _make(docs: dict, links=(), checks=(), settings=None, types=None, subdir="proj"):
        base = tmp_path / subdir
        base.mkdir(parents=True, exist_ok=True)
        documents = []
        for alias, (dtype, content, *modifies) in docs.items():
            path = base / f"{alias}.md"
            path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
            documents.append({"alias": alias, "path": path.name, "type": dtype})
            if modifies:
                documents[-1]["modifies"] = modifies[0]
        data = {"schema_version": 1, "project": {"name": "Mini", "version": "1"},
                "settings": settings or {}, "doc_types": types or STD_TYPES, "documents": documents,
                "links": [{"downstream": d, "upstream": u, "kind": k} for d, u, k in links],
                "checks": list(checks)}
        return project_from_dict(data, base)
    return _make


@pytest.fixture
def analysed(make_project):
    """Analyse sans cache d'un mini-projet ; retourne l'AnalysisResult."""
    from reqtrack.core.analysis import analyse

    def _run(*args, **kwargs):
        return analyse(make_project(*args, **kwargs), use_cache=False)
    return _run


@pytest.fixture
def std_types():
    """Copie modifiable des types standard des mini-projets."""
    import copy
    return copy.deepcopy(STD_TYPES)


# --------------------------------------------------------------------------- logo
def png_bytes(width: int = 2, height: int = 1) -> bytes:
    """PNG RVB valide minimal, sans dépendance."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x1f\x38\x64" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def logo_png(tmp_path):
    path = tmp_path / "logo.png"
    path.write_bytes(png_bytes(40, 20))
    return path


# --------------------------------------------------------------------------- IHM (tkinter)
_TK_PROBE: str | None = None        # None : non sondé ; "" : disponible ; sinon raison de l'abandon
TK_ATTEMPTS = 3
TK_TRANSIENT = ("init.tcl", "tk.tcl", "tcl_findLibrary")


def new_tk(factory):
    """Crée une fenêtre Tk par ``factory()``. Sur les postes Windows d'intégration continue,
    l'initialisation de la bibliothèque Tcl échoue parfois une fois (« Can't find a usable
    init.tcl », « invalid command name "tcl_findLibrary" »). C'est un défaut de l'environnement
    et non de l'outil : nouvelle tentative, jusqu'à ``TK_ATTEMPTS`` fois."""
    import time
    import tkinter
    for attempt in range(1, TK_ATTEMPTS + 1):
        try:
            return factory()
        except tkinter.TclError as exc:
            transient = any(marker in str(exc) for marker in TK_TRANSIENT)
            if not transient or attempt == TK_ATTEMPTS:
                raise
            time.sleep(0.2)


def tk_unavailable() -> str:
    """Raison pour laquelle l'IHM ne peut pas être essayée (tkinter ou affichage absent)."""
    global _TK_PROBE
    if _TK_PROBE is None:
        try:
            import tkinter
        except ImportError as exc:
            _TK_PROBE = f"tkinter indisponible : {exc}"
        else:
            try:
                new_tk(tkinter.Tk).destroy()
            except tkinter.TclError as exc:
                _TK_PROBE = f"aucun affichage (lancer sous xvfb-run) : {exc}"
            else:
                _TK_PROBE = ""
    return _TK_PROBE


def _require_tk() -> None:
    reason = tk_unavailable()
    if reason:
        pytest.skip(reason)


@pytest.fixture
def tk_root():
    """Fenêtre racine masquée, détruite après l'essai ; essai ignoré sans tkinter ou affichage."""
    _require_tk()
    import tkinter
    root = new_tk(tkinter.Tk)
    root.withdraw()
    yield root
    root.destroy()


class FakeDialogs:
    """Boîtes de dialogue scriptées : réponses prédéfinies (files FIFO), messages journalisés."""

    def __init__(self) -> None:
        self.open_files: list[str] = []
        self.save_files: list[str] = []
        self.answers: list = []
        self.errors: list[str] = []
        self.infos: list[str] = []
        self.asked: list[str] = []
        self.calls: list[dict] = []          # sélecteurs de fichier : titre, filtre et dossier demandés

    @staticmethod
    def _next(queue: list, default):
        return queue.pop(0) if queue else default

    def ask_open_file(self, parent, title="", filetypes=(), initialdir=""):
        self.asked.append(f"open:{title}")
        self.calls.append({"kind": "open", "title": title, "filetypes": list(filetypes),
                           "initialdir": str(initialdir or "")})
        return self._next(self.open_files, "")

    def ask_save_file(self, parent, title="", filetypes=(), initialdir="", initialfile="", defaultextension=""):
        self.asked.append(f"save:{title}")
        self.calls.append({"kind": "save", "title": title, "filetypes": list(filetypes),
                           "initialdir": str(initialdir or "")})
        return self._next(self.save_files, "")

    def ask_yes_no_cancel(self, parent, title, message):
        self.asked.append(f"yesnocancel:{message}")
        return self._next(self.answers, None)

    def ask_yes_no(self, parent, title, message):
        self.asked.append(f"yesno:{message}")
        return bool(self._next(self.answers, False))

    def show_error(self, parent, title, message):
        self.errors.append(message)

    def show_info(self, parent, title, message):
        self.infos.append(message)


@pytest.fixture
def make_app(tmp_path):
    """Fabrique d'applications : préférences dans un répertoire temporaire, dialogues scriptés,
    analyse automatique désactivée par défaut ; toutes les fenêtres sont détruites à la fin."""
    _require_tk()
    import tkinter

    from reqtrack.gui.app import App
    apps = []

    def _make(project_path=None, **kwargs):
        kwargs.setdefault("prefs_dir", tmp_path / "_prefs")
        kwargs.setdefault("dialogs", FakeDialogs())
        kwargs.setdefault("auto_analyse", False)
        app = new_tk(lambda: App(project_path, **kwargs))
        apps.append(app)
        app.update()
        return app
    yield _make
    for app in apps:
        try:
            if app.worker is not None:
                app.worker.cancel()
            app.after_cancel(app._poll_job)
            app.destroy()
        except tkinter.TclError:
            pass


@pytest.fixture
def pump():
    """Traite les événements tkinter jusqu'à ce que ``condition()`` soit vraie (ou délai dépassé) ;
    retourne la durée maximale d'un ``update()``."""
    import time

    def _pump(widget, condition, timeout: float = 30.0) -> float:
        worst = 0.0
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                raise AssertionError("délai dépassé en attendant l'IHM")
            t0 = time.perf_counter()
            widget.update()
            worst = max(worst, time.perf_counter() - t0)
            time.sleep(0.005)
        return worst
    return _pump




@pytest.fixture
def mini_project_file(make_project, tmp_path):
    """Mini-projet V (UP → DOWN → TST → RES) enregistré en YAML ; retourne le chemin du projet."""
    from reqtrack.core.project_io import save_project
    project = make_project(MINI_DOCS, MINI_LINKS, subdir="mini")
    path = tmp_path / "mini" / "mini.rqtk.yaml"
    save_project(project, path)
    return path


@pytest.fixture
def mini_app(make_app, mini_project_file):
    """Application ouverte sur le mini-projet, avec le résultat de son analyse (sans fil)."""
    from reqtrack.core.analysis import analyse
    app = make_app(mini_project_file)
    app.on_result(analyse(app.project, use_cache=False))
    app.update()
    return app


@pytest.fixture
def gui_required():
    """Ignore l'essai sans tkinter ou sans affichage."""
    _require_tk()


@pytest.fixture
def mini_docs():
    """(documents, liens) du mini-projet V, modifiables."""
    return dict(MINI_DOCS), list(MINI_LINKS)


@pytest.fixture
def mini_result(analysed):
    """Résultat d'analyse du mini-projet V."""
    return analysed(MINI_DOCS, MINI_LINKS)


# --------------------------------------------------------------------------- jeux d'essai de dépôt
ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
DOCS_PROJECT_FILE = DOCS_DIR / "reqtrack_docs.rqtk.yaml"
EXAMPLES_DIR = ROOT / "examples"


def _copy_files(sources, target: Path) -> None:
    import shutil
    target.mkdir(parents=True, exist_ok=True)
    for path in sources:
        shutil.copy2(path, target / path.name)


@pytest.fixture
def expected_docs() -> dict:
    """Valeurs attendues de l'analyse de la documentation REQTRACK (``integration/expected_docs.yaml``)."""
    from reqtrack.compat import read_text, yaml_load
    return yaml_load(read_text(Path(__file__).parent / "integration" / "expected_docs.yaml"))


@pytest.fixture
def docs_copy(tmp_path) -> Path:
    """Copie des sources Markdown, des documents déclarés (BU, SRS, SDS et SDD sont lus en DOCX), du
    fichier des accords de conformité, des modèles de document (``modeles/``) et du projet de la
    documentation ; retourne le fichier projet.
    Les documents d'origine (``docs/``) ne sont jamais modifiés : les essais travaillent sur la copie."""
    from reqtrack.compat import read_text, yaml_load
    data = yaml_load(read_text(DOCS_PROJECT_FILE))
    declared = [DOCS_DIR / d["path"] for d in data["documents"]]
    agreements = [DOCS_DIR / data["conformity"]["file"]] if data.get("conformity") else []
    _copy_files(sorted({*DOCS_DIR.glob("*.md"), *declared, *agreements, DOCS_PROJECT_FILE}), tmp_path / "docs")
    _copy_files(sorted((DOCS_DIR / "modeles").glob("*.docx")), tmp_path / "docs" / "modeles")
    return tmp_path / "docs" / DOCS_PROJECT_FILE.name


@pytest.fixture
def rich_result(tmp_path):
    """Résultat d'analyse du projet à contenu riche de ``vtools.rich_project`` (spécification Word
    à titres, tableaux et images PNG, JPEG et EMF ; plan et rapport modificateur), sans cache."""
    pytest.importorskip("docx")
    pytest.importorskip("PIL")
    from vtools import rich_project
    from reqtrack.core.analysis import analyse
    from reqtrack.core.project_io import load_project
    return analyse(load_project(rich_project(tmp_path / "riche")), use_cache=False)


@pytest.fixture
def demo_copy(tmp_path) -> Path:
    """Copie du projet d'exemple ``examples/demo`` (DOCX, PDF, Markdown, JUnit) ; retourne le fichier projet."""
    _copy_files([p for p in (EXAMPLES_DIR / "demo").iterdir() if p.is_file()], tmp_path / "demo")
    return tmp_path / "demo" / "demo.rqtk.yaml"


def _load_example(name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"reqtrack_example_{name}", EXAMPLES_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def large_project(tmp_path_factory) -> Path:
    """Jeu volumineux de ``examples/generate_large.py`` (5 000 éléments, 1 000 pages), généré une fois."""
    pytest.importorskip("docx")
    pytest.importorskip("reportlab")
    return _load_example("generate_large").generate(tmp_path_factory.mktemp("large"))


@pytest.fixture
def screenshot(tmp_path):
    """Capture d'écran d'une fenêtre (preuve des démonstrations IHM) dans ``$REQTRACK_SHOTS`` ou un
    répertoire temporaire ; retourne le chemin de l'image et vérifie qu'elle n'est pas uniforme."""
    import os
    out = Path(os.environ.get("REQTRACK_SHOTS") or tmp_path / "captures")

    def _shot(window, name: str) -> Path | None:
        if os.environ.get("REQTRACK_NO_SHOTS"):  # intégration continue : capture d'écran impossible
            return None
        try:
            from PIL import ImageGrab
        except ImportError:                       # Pillow absent : démonstration sans image
            return None
        import time
        window.update_idletasks()
        window.update()
        time.sleep(0.15)
        window.update()
        x, y = window.winfo_rootx(), window.winfo_rooty()
        box = (x, y, x + window.winfo_width(), y + window.winfo_height())
        display = os.environ.get("DISPLAY")
        image = ImageGrab.grab(bbox=box, xdisplay=display) if display else ImageGrab.grab(bbox=box)
        assert len(image.getcolors(1 << 16) or range(300)) > 8, f"capture « {name} » uniforme"
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{name}.png"
        image.save(path)
        return path
    return _shot


@pytest.fixture(scope="session")
def unit_campaign(tmp_path_factory) -> dict:
    """Essais unitaires exécutés une fois par session dans un sous-processus, avec mesure de la
    couverture du cœur (TV_REQTRACK_0350_a, TA_REQTRACK_0011_a) : code de retour, sortie, taux."""
    pytest.importorskip("pytest_cov")
    import json
    import subprocess
    import sys
    report = tmp_path_factory.mktemp("couverture") / "couverture.json"
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/unit",
                           "--cov=reqtrack.core", f"--cov-report=json:{report}"],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=900)
    percent = json.loads(report.read_text(encoding="utf-8"))["totals"]["percent_covered"] if report.is_file() else 0.0
    return {"returncode": proc.returncode, "output": proc.stdout[-3000:] + proc.stderr[-2000:], "core_percent": percent}
