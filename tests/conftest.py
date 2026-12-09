"""Fixtures communes : génération de documents de test et isolation de l'environnement
(SDD_REQTRACK_NFR_0070_a)."""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from reqtrack import guard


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
    """Crée un DOCX. ``blocks`` : liste de ("p", texte, style) | ("table", [[cellules]])
    | ("merged", [[cellules]]) | ("nested", texte_externe, [[cellules internes]])."""
    docx = pytest.importorskip("docx")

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
                table = doc.add_table(rows=len(rows), cols=len(rows[0]))
                for i, row in enumerate(rows):
                    for j, value in enumerate(row):
                        table.cell(i, j).text = value
                if kind == "merged":
                    merged = table.cell(0, 0).merge(table.cell(0, 1))
                    merged.text = rows[0][0]
            elif kind == "nested":
                table = doc.add_table(rows=1, cols=1)
                cell = table.cell(0, 0)
                cell.text = block[1]
                inner_rows = block[2]
                inner = cell.add_table(rows=len(inner_rows), cols=len(inner_rows[0]))
                for i, row in enumerate(inner_rows):
                    for j, value in enumerate(row):
                        inner.cell(i, j).text = value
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
    """Crée un projet : ``docs`` = {alias: (type, contenu Markdown)} ; liens (aval, amont, nature)."""
    from reqtrack.core.project_io import project_from_dict

    def _make(docs: dict, links=(), checks=(), settings=None, types=None, subdir="proj"):
        base = tmp_path / subdir
        base.mkdir(parents=True, exist_ok=True)
        documents = []
        for alias, (dtype, content) in docs.items():
            path = base / f"{alias}.md"
            path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
            documents.append({"alias": alias, "path": path.name, "type": dtype})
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
                tkinter.Tk().destroy()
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
    root = tkinter.Tk()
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

    @staticmethod
    def _next(queue: list, default):
        return queue.pop(0) if queue else default

    def ask_open_file(self, parent, title="", filetypes=(), initialdir=""):
        self.asked.append(f"open:{title}")
        return self._next(self.open_files, "")

    def ask_save_file(self, parent, title="", filetypes=(), initialdir="", initialfile="", defaultextension=""):
        self.asked.append(f"save:{title}")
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
        app = App(project_path, **kwargs)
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
