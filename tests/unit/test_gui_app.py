"""TU_REQTRACK_0350_a — application et exécuteurs (SDD_REQTRACK_FR_0430_a).

Les essais d'exécuteurs n'ont pas besoin d'affichage ; les essais de l'application sont ignorés
sans tkinter ou sans affichage (``xvfb-run``)."""
import gc
import sys
import threading
import time

import pytest

pytest.importorskip("tkinter")

from reqtrack import system                                       # noqa: E402
from reqtrack.core.analysis import analyse                        # noqa: E402
from reqtrack.errors import AnalysisCancelled                     # noqa: E402
from reqtrack.gui import app as app_module                        # noqa: E402
from reqtrack.gui.app import TAB_CLASSES, App                     # noqa: E402
from reqtrack.gui import worker as worker_module                  # noqa: E402
from reqtrack.gui.worker import AnalysisWorker, TaskWorker        # noqa: E402
from reqtrack.i18n import tr                                      # noqa: E402
from reqtrack.reports import PRESETS                              # noqa: E402


def join(worker, timeout=10):
    worker.thread.join(timeout)
    assert not worker.running
    return worker.poll()


# --------------------------------------------------------------------------- exécuteurs
def test_TU_REQTRACK_0350_a_analysis_worker_messages_in_order(make_project):
    project = make_project({"UP": ("REQ", "[R] A_1_a : Alpha\n")})
    seen = {}

    def fake(p, progress=None, cancel=None, use_cache=True):
        seen.update(project=p, cancel=cancel, use_cache=use_cache)
        progress(10.0, "lecture")
        progress(60.0, "capture")
        return "résultat"
    worker = AnalysisWorker(project, use_cache=False, analyse_func=fake).start()
    messages = join(worker)
    assert messages == [("progress", 10.0, "lecture"), ("progress", 60.0, "capture"), ("done", "résultat")]
    assert worker.finished and worker.poll() == []
    # le projet analysé est une copie : l'utilisateur peut continuer à éditer
    assert seen["project"] is not project and seen["project"].documents[0].alias == "UP"
    assert seen["use_cache"] is False and seen["cancel"] is worker.cancel_event


def test_TU_REQTRACK_0350_a_analysis_worker_cancel_and_error(make_project):
    project = make_project({"UP": ("REQ", "[R] A_1_a : Alpha\n")})
    started = threading.Event()

    def slow(p, progress=None, cancel=None, use_cache=True):
        started.set()
        if not cancel.wait(10):
            return "pas annulé"
        raise AnalysisCancelled("annulée")
    worker = AnalysisWorker(project, analyse_func=slow).start()
    assert started.wait(5) and worker.running and not worker.finished
    worker.cancel()
    (kind, exc), = join(worker)
    assert kind == "error" and isinstance(exc, AnalysisCancelled)

    def broken(p, **_kw):
        raise RuntimeError("panne")
    (kind, exc), = join(AnalysisWorker(project, analyse_func=broken).start())
    assert kind == "error" and str(exc) == "panne"

    # analyse réelle (fonction par défaut)
    messages = join(AnalysisWorker(project, use_cache=False).start())
    assert messages[0][0] == "progress" and messages[-1][0] == "done"
    assert [e.id for e in messages[-1][1].graph.elements("UP")] == ["A_1_a"]


def test_TU_REQTRACK_0350_a_task_worker():
    assert join(TaskWorker(lambda a, b=0: a + b, 2, b=3).start()) == [("done", 5)]
    (kind, exc), = join(TaskWorker(lambda: 1 / 0).start())
    assert kind == "error" and isinstance(exc, ZeroDivisionError)


def _no_worker_running(timeout=10.0):
    deadline = time.monotonic() + timeout          # fils d'essais précédents éventuellement en fin de course
    while worker_module._switch_state["active"] and time.monotonic() < deadline:
        time.sleep(0.01)
    assert worker_module._switch_state["active"] == 0


def test_TU_REQTRACK_0350_a_workers_lower_their_priority(monkeypatch):
    threads = []
    monkeypatch.setattr(worker_module.system, "lower_thread_priority",
                        lambda: threads.append(threading.current_thread()) or True)
    worker = TaskWorker(lambda: 42).start()
    assert join(worker) == [("done", 42)]
    assert threads == [worker.thread] and threads[0] is not threading.main_thread()


def test_TU_REQTRACK_0350_a_gil_switch_interval_while_working():
    _no_worker_running()
    normal = sys.getswitchinterval()
    fast = min(normal, worker_module.FAST_SWITCH_S)
    release, seen = threading.Event(), []

    def work():
        seen.append((sys.getswitchinterval(), gc.get_freeze_count() > before))
        return release.wait(10)
    before = gc.get_freeze_count()                               # objets gelés au démarrage (3.12)
    first, second = TaskWorker(work).start(), TaskWorker(work).start()
    deadline = time.monotonic() + 10
    while len(seen) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert seen == [(pytest.approx(fast), True)] * 2            # réduit et tas antérieur gelé
    assert worker_module._switch_state["active"] == 2
    release.set()
    assert join(first) == [("done", True)] and join(second) == [("done", True)]
    _no_worker_running()
    assert sys.getswitchinterval() == pytest.approx(normal)      # restauré après le dernier fil
    assert gc.get_freeze_count() == 0                            # dégelé après le dernier fil
    # un fil qui ne peut pas démarrer ne laisse pas l'intervalle réduit
    with pytest.raises(RuntimeError):
        first.start()
    assert worker_module._switch_state["active"] == 0 and sys.getswitchinterval() == pytest.approx(normal)



# --------------------------------------------------------------------------- fenêtre principale
def test_TU_REQTRACK_0350_a_default_geometry_fits_screen():
    assert app_module.default_geometry(1920, 1080) == "1280x800"
    assert app_module.default_geometry(1366, 768) == "1280x668"
    assert app_module.default_geometry(1024, 768) == "984x668"
    assert app_module.default_geometry(800, 600) == "900x600"          # jamais sous la taille minimale


def test_TU_REQTRACK_0350_a_menus_tabs_and_status_bar(make_app):
    app = make_app()
    labels = [app.menubar.entrycget(i, "label") for i in range(app.menubar.index("end") + 1)]
    assert labels == [tr(f"gui.menu.{k}") for k in ("file", "analysis", "reports", "tools", "help")]
    file_menu = app.menus["file"]
    entries = [file_menu.entrycget(i, "label") for i in range(file_menu.index("end") + 1)
               if file_menu.type(i) != "separator"]
    assert entries == [tr(f"gui.cmd.{k}") for k in ("new", "open", "recent", "save", "save_as", "quit")]
    presets = app.menus["reports"].nametowidget(app.menus["reports"].entrycget(2, "menu"))
    assert presets.index("end") + 1 == len(PRESETS)
    assert app.recent_menu.entrycget(0, "label") == tr("gui.recent.none")
    assert app.recent_menu.entrycget(0, "state") == "disabled"

    assert list(app.tabs) == [cls.key for cls in TAB_CLASSES]
    assert [app.notebook.tab(t, "text") for t in app.notebook.tabs()] == [tr(c.title_key) for c in TAB_CLASSES]
    assert app.current_tab() == "project"
    assert app.status_var.get() == tr("gui.status.ready") and app.progress_var.get() == 0
    assert app.title() == f"{tr('gui.untitled')} — REQTRACK {app_module.__version__}"
    assert str(app.cancel_button.cget("state")) == "disabled"


def test_TU_REQTRACK_0350_a_poll_progress_done_and_lazy_refresh(make_app, mini_project_file, pump):
    step = threading.Event()
    calls = []

    def fake(project, progress=None, cancel=None, use_cache=True):
        calls.append(use_cache)
        progress(25.0, "étape un")
        step.wait(10)
        return analyse(project, cancel=cancel, use_cache=False)
    app = make_app(mini_project_file, analyse_func=fake)
    app.no_cache.set(True)
    assert app.run_analysis() is True
    assert app.run_analysis() is False                  # une seule analyse à la fois
    assert app.analysing and str(app.run_button.cget("state")) == "disabled"
    assert str(app.cancel_button.cget("state")) == "normal"
    pump(app, lambda: app.status_var.get() == "étape un")
    assert app.progress_var.get() == 25.0 and app.result is None
    step.set()
    pump(app, lambda: not app.analysing)
    assert calls == [False]
    assert app.result is not None and app.progress_var.get() == 100
    assert app.summary_var.get() == tr("gui.summary", elements=10, error=0, warning=2, info=1)
    assert app.status_var.get() == tr("gui.status.done", duration=app.result.duration)
    assert str(app.run_button.cget("state")) == "normal"
    # rafraîchissement paresseux : seul l'onglet visible a reçu le résultat
    assert app.tab("project").result is app.result
    assert app.tab("elements").result is None and "elements" in app._stale
    app.select_tab("elements")
    assert app.tab("elements").result is app.result and "elements" not in app._stale


def test_TU_REQTRACK_0350_a_progress_messages_coalesced(make_app, mini_project_file, pump):
    emitted, release = threading.Event(), threading.Event()

    def fake(project, progress=None, cancel=None, use_cache=True):
        for pct in (10.0, 20.0, 30.0):
            progress(pct, f"étape {pct:.0f}")
        emitted.set()
        release.wait(10)
        raise AnalysisCancelled("fin")
    app = make_app(mini_project_file, analyse_func=fake)
    shown = []
    assert app.run_analysis() and emitted.wait(10)
    app.progress_var.trace_add("write", lambda *_a: shown.append(app.progress_var.get()))
    app.process_messages()                       # trois avancements en file : un seul affichage
    assert shown == [30.0] and app.status_var.get() == "étape 30"
    release.set()
    pump(app, lambda: not app.analysing)


def test_TU_REQTRACK_0350_a_cancel_and_failure(make_app, mini_project_file, pump):
    started = threading.Event()

    def cancellable(project, progress=None, cancel=None, use_cache=True):
        started.set()
        cancel.wait(10)
        raise AnalysisCancelled("annulée")
    app = make_app(mini_project_file, analyse_func=cancellable)
    app.run_analysis()
    assert started.wait(5)
    app.cancel_analysis()
    assert app.status_var.get() == tr("gui.status.cancelling")
    pump(app, lambda: not app.analysing)
    assert app.status_var.get() == tr("gui.status.cancelled")
    assert app.result is None and app.dialogs.errors == [] and app.progress_var.get() == 0
    app.cancel_analysis()                               # sans analyse en cours : sans effet
    assert app.status_var.get() == tr("gui.status.cancelled")

    def broken(project, **_kw):
        raise RuntimeError("panne")
    app.analyse_func = broken
    app.run_analysis()
    pump(app, lambda: not app.analysing)
    message = tr("gui.error.analysis", error="panne")
    assert app.dialogs.errors == [message] and app.status_var.get() == message.splitlines()[0]


def test_TU_REQTRACK_0350_a_background_tasks(make_app, pump):
    app = make_app()
    done, failed = [], []
    app.run_task(lambda x: x * 2, 21, on_done=done.append)
    app.run_task(lambda: 1 / 0, on_error=failed.append)
    app.run_task(lambda: 1 / 0)                          # sans gestionnaire : message d'erreur
    pump(app, lambda: not app.tasks)
    assert done == [42]
    assert len(failed) == 1 and isinstance(failed[0], ZeroDivisionError)
    assert app.dialogs.errors == ["division by zero"]


# --------------------------------------------------------------------------- projet
def test_TU_REQTRACK_0350_a_open_save_and_preferences(make_app, mini_project_file, tmp_path):
    app = make_app()
    app.dialogs.open_files = [str(mini_project_file)]
    assert app.open_project() is True
    assert app.project.name == "Mini" and app.project_path == mini_project_file.resolve()
    assert app.title().startswith("mini.rqtk.yaml — REQTRACK")
    assert app.recent_menu.entrycget(0, "label") == str(mini_project_file.resolve())
    assert app.status_var.get() == tr("gui.status.opened", path=mini_project_file)
    assert app.open_project() is False                  # dialogue annulé

    app.tab("project").vars["name"].set("Renommé")
    assert app.modified and app.title().startswith("*mini.rqtk.yaml")
    target = tmp_path / "copie.rqtk.yaml"
    assert app.save_project_as(target) is True
    assert not app.modified and "Renommé" in target.read_text(encoding="utf-8")
    assert app.project_path == target.resolve()
    assert app.save_project() is True
    assert app.prefs.recent_projects[:2] == [str(target.resolve()), str(mini_project_file.resolve())]

    bad = tmp_path / "invalide.yaml"
    bad.write_text("project: [\n", encoding="utf-8")
    assert app.open_project(bad) is False
    assert app.dialogs.errors and str(bad) in app.dialogs.errors[-1]
    assert app.project_path == target.resolve()        # projet courant conservé

    app.geometry("920x620+40+60")                      # ≥ taille minimale, tient dans un écran 1024×768
    app.update()
    app.quit_app()
    other = make_app()                                  # préférences relues
    assert other.prefs.recent_projects[0] == str(target.resolve())
    assert other.prefs.geometry.startswith("920x620")
    assert other.recent_menu.entrycget(0, "label") == str(target.resolve())


def test_TU_REQTRACK_0350_a_confirm_discard(make_app, mini_project_file, tmp_path):
    app = make_app(mini_project_file)
    assert app.confirm_discard() is True                # rien à enregistrer
    app.mark_modified()
    app.dialogs.answers = [None]                        # Annuler
    assert app.confirm_discard() is False
    app.new_project()                                   # abandonné : le projet reste ouvert
    assert app.project.name == "Mini"
    app.dialogs.answers = [None]
    app.quit_app()
    assert app.winfo_exists()                           # fermeture annulée
    app.dialogs.answers = [True]                        # Oui : enregistrement puis abandon
    app.new_project()
    assert app.project.name == "Nouveau projet" and app.project_path is None and not app.modified
    assert app.status_var.get() == tr("gui.status.new")
    app.mark_modified()
    app.dialogs.answers = [True]
    app.dialogs.save_files = [""]                       # enregistrement annulé → abandon refusé
    assert app.confirm_discard() is False
    app.dialogs.answers = [False]                       # Non : modifications ignorées
    assert app.confirm_discard() is True


def test_TU_REQTRACK_0350_a_auto_analysis_on_open(make_app, mini_project_file, pump):
    app = make_app(mini_project_file, auto_analyse=True)
    assert app.worker is not None
    pump(app, lambda: not app.analysing)
    assert [e.id for e in app.result.graph.elements("UP")] == ["A_1_a", "A_2_a", "A_3_a"]


# --------------------------------------------------------------------------- outils
def test_TU_REQTRACK_0350_a_tools_snapshot_types_about_log(mini_app, tmp_path, monkeypatch):
    app = mini_app
    up = app.project.base_dir / "UP.md"
    before = up.read_bytes()
    snap = app.take_snapshot(tmp_path / "instantane.yaml")
    assert snap.is_file() and app.status_var.get() == tr("gui.status.snapshot", path=snap)
    assert app.take_snapshot(up) is None                # document déclaré : refusé par la garde
    assert up.read_bytes() == before and app.dialogs.errors
    app.dialogs.save_files = [""]
    assert app.take_snapshot() is None                  # dialogue annulé

    app.compare_snapshot(snap)
    assert app.current_tab() == "impact" and app.tab("impact").diff.empty

    exported = app.export_types(tmp_path / "types.yaml")
    assert exported.is_file()
    assert app.export_types(up) is None and up.read_bytes() == before
    app.mark_modified(False)
    names = app.import_types(exported)
    assert names == {"REQ": "REQ_2", "TEST": "TEST_2", "RES": "RES_2"}
    assert app.modified and set(app.project.doc_types) >= {"REQ_2", "TEST_2", "RES_2"}
    assert app.import_types(tmp_path / "absent.yaml") is None

    opened = []
    monkeypatch.setattr(system, "open_file", opened.append)
    app.open_log()
    assert opened == [system.config_dir() / app_module.LOG_FILE]
    app.about()
    assert app.dialogs.infos == [tr("gui.about", version=app_module.__version__)]


def test_TU_REQTRACK_0350_a_tools_need_result(make_app):
    app = make_app()
    assert app.take_snapshot() is None
    app.compare_snapshot()
    assert app.dialogs.infos == [tr("gui.need_analysis")] * 2


def test_TU_REQTRACK_0350_a_junit_dialog(mini_app, junit_file, tmp_path, pump):
    app = mini_app
    dialog = app.junit_dialog(modal=False)
    assert dialog.ok() is False                          # fichiers non renseignés
    assert dialog.error_label.cget("text") == tr("gui.junit.missing")
    dialog.set("xml", str(junit_file))
    dialog.set("output", str(tmp_path / "rapport_tu.md"))
    dialog.set("id_pattern", r"TU_X_\d{4}_[a-z]")
    assert dialog.ok() is True
    pump(app, lambda: not app.tasks)
    assert "[Test] TU_X_0002_a\n\n[Resultat] FAIL\n\n[Justification] Échec : assert 1 == 2" in (
        tmp_path / "rapport_tu.md").read_text(encoding="utf-8")
    assert app.status_var.get() == tr("cli.junit_done", path=tmp_path / "rapport_tu.md")

    xml = tmp_path / "mini.xml"                          # titres repris des plans de la dernière analyse
    xml.write_text('<testsuite><testcase classname="c" name="test_T_2_a"/></testsuite>', encoding="utf-8")
    dialog = app.junit_dialog(modal=False)
    dialog.set("xml", str(xml))
    dialog.set("output", str(tmp_path / "rapport_t.md"))
    dialog.set("id_pattern", r"T_\d_a")
    assert dialog.ok() is True
    pump(app, lambda: not app.tasks)
    assert "[Test] T_2_a : Test deux\n\n[Resultat] PASS\n" in (tmp_path / "rapport_t.md").read_text(encoding="utf-8")

    res = app.project.base_dir / "RES.md"               # document déclaré : jamais écrasé
    before = res.read_bytes()
    dialog = app.junit_dialog(modal=False)
    dialog.set("xml", str(junit_file))
    dialog.set("output", str(res))
    dialog.set("force", True)
    assert dialog.ok() is True
    pump(app, lambda: not app.tasks)
    assert res.read_bytes() == before and app.dialogs.errors

    app.junit_dialog(modal=False).cancel()              # annulé : aucune tâche
    assert app.tasks == []


def test_TU_REQTRACK_0350_a_main_entry(gui_required, monkeypatch, mini_project_file):
    shown, verbose = [], []

    def fake_mainloop(self):
        shown.append((self.project.name, self.project_path))
        self.quit_app()
    monkeypatch.setattr(App, "mainloop", fake_mainloop)
    monkeypatch.setattr(app_module, "setup_logging", verbose.append)
    assert app_module.main([str(mini_project_file)]) == 0
    assert shown == [("Mini", mini_project_file.resolve())] and verbose == [False]


def test_TU_REQTRACK_0350_a_no_untranslated_label(mini_app):
    """Aucun libellé de la fenêtre (menus, onglets, en-têtes, boutons) n'est une clé inconnue « <clé> »."""
    import re
    import tkinter as tk
    from tkinter import ttk
    unknown = re.compile(r"<[a-z_]+\.[\w.]+>")
    app = mini_app
    for key in app.tabs:
        app.select_tab(key)
    texts = []

    def walk(widget) -> None:
        for option in ("text", "label"):
            try:
                texts.append(str(widget.cget(option)))
            except tk.TclError:
                pass
        if isinstance(widget, tk.Menu) and widget.index("end") is not None:
            texts.extend(str(widget.entrycget(i, "label")) for i in range(widget.index("end") + 1)
                         if widget.type(i) not in ("separator", "tearoff"))
        if isinstance(widget, ttk.Treeview):
            texts.extend(str(widget.heading(c, "text")) for c in ("#0", *widget["columns"]))
        if isinstance(widget, ttk.Notebook):
            texts.extend(str(widget.tab(t, "text")) for t in widget.tabs())
        for child in widget.winfo_children():
            walk(child)
    walk(app)
    assert len(texts) > 200
    assert [t for t in texts if unknown.search(t)] == []


def test_TU_REQTRACK_0350_a_callback_errors_shown_and_logged(make_app, caplog):
    """Une exception dans un rappel de l'interface n'est plus silencieuse : trace au journal, message affiché."""
    import logging
    import tkinter as tk
    from tkinter import ttk
    app = make_app()

    def boom():
        raise RuntimeError("panne simulée")
    button = ttk.Button(app, command=boom)
    with caplog.at_level(logging.ERROR, logger="reqtrack"):
        button.invoke()                    # Tk transmet l'exception du rappel à report_callback_exception
    assert app.dialogs.errors[-1] == tr("gui.error.internal", error="RuntimeError : panne simulée")
    record = next(r for r in caplog.records if r.levelno == logging.ERROR)
    assert record.exc_info[0] is RuntimeError and "panne simulée" in caplog.text
    # le message ne peut pas être affiché : la trace reste au journal, sans nouvelle exception
    def broken(*_args):
        raise tk.TclError("affichage impossible")
    app.dialogs.show_error = broken
    caplog.clear()
    with caplog.at_level(logging.ERROR, logger="reqtrack"):
        button.invoke()
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR] == [
        "erreur inattendue de l'interface", "message d'erreur non affiché"]


# --------------------------------------------------------------------------- ascenseur de la fenêtre principale
def wheel(widget, down: bool = True) -> None:
    """Un cran de molette au-dessus de ``widget`` (X11 : boutons 4 et 5 ; Windows : MouseWheel)."""
    widget.event_generate("<Button-5>" if down else "<Button-4>", x=2, y=2)
    widget.update()


def test_TU_REQTRACK_0350_a_vscrollframe(tk_root):
    """Contenu à ascenseur : largeur visible, au moins la hauteur visible ; ascenseur seulement au-delà."""
    import tkinter as tk
    from tkinter import ttk
    from reqtrack.gui.widgets import VScrollFrame
    top = tk.Toplevel(tk_root)
    top.geometry("320x300+0+0")
    view = VScrollFrame(top)
    view.pack(fill="both", expand=True)
    content = ttk.Frame(view.canvas, width=200, height=600)
    button = ttk.Button(content, text="bouton")
    button.place(x=10, y=10)
    tree = ttk.Treeview(content, height=3)
    tree.place(x=10, y=80)
    view.set_content(content)
    top.update()
    assert view.scrolling and view.vbar.winfo_ismapped()
    assert view.vbar.winfo_rootx() + view.vbar.winfo_width() == top.winfo_rootx() + top.winfo_width()  # à droite
    assert content.winfo_height() == 600 and content.winfo_width() == view.winfo_width() - view.vbar.winfo_width()
    assert view.canvas.yview()[0] == 0
    wheel(button)                                         # molette au-dessus d'un bouton : le contenu défile
    first = view.canvas.yview()[0]
    assert first > 0
    wheel(tree)                                           # au-dessus d'une liste : la liste garde sa molette
    assert view.canvas.yview()[0] == first
    view.event_generate("<MouseWheel>", delta=120)      # vers le haut (Windows, macOS)
    view.update()
    view.scroll(-100)
    assert view.canvas.yview()[0] == 0
    view.scroll(100)                                      # tout en bas : la fin du contenu est visible
    assert view.canvas.yview()[1] == 1.0
    other = tk.Toplevel(tk_root)                          # une autre fenêtre ne fait pas défiler ce contenu
    other_button = ttk.Button(other, text="autre")
    other_button.pack()
    other.update()
    before = view.canvas.yview()
    wheel(other_button, down=False)
    assert view.canvas.yview() == before
    other.destroy()
    child = tk.Toplevel(content)                          # fenêtre ouverte depuis le contenu : sa molette lui reste
    child_button = ttk.Button(child, text="fille")
    child_button.pack()
    child.update()
    wheel(child_button, down=False)
    assert view.canvas.yview() == before
    child.destroy()
    # hauteur demandée qui grandit (message d'erreur…) : la zone de défilement suit
    content.configure(height=800)
    top.update()
    assert content.winfo_height() == 800 and view.canvas.cget("scrollregion").split()[-1] == "800"
    view.scroll(100)
    assert view.canvas.yview()[1] == 1.0
    view.see(button)                                      # widget au-dessus de la partie visible : remonte
    assert view.canvas.yview()[0] == 0
    # une seule liaison de la molette pour tous les cadres, retirée du registre avec le cadre
    script = tk_root.bind_all("<Button-5>")
    second = VScrollFrame(top)
    second.set_content(ttk.Frame(second.canvas))
    assert tk_root.bind_all("<Button-5>") == script and str(second.canvas) in tk_root._reqtrack_vscroll
    second.destroy()
    assert str(second.canvas) not in tk_root._reqtrack_vscroll and str(view.canvas) in tk_root._reqtrack_vscroll
    content.configure(height=600)
    # fenêtre assez haute : ascenseur masqué, contenu à la hauteur visible, revenu en haut
    top.geometry("320x700")
    top.update()
    assert not view.scrolling and not view.vbar.winfo_ismapped()
    assert content.winfo_height() == view.winfo_height() >= 600 and content.winfo_width() == view.winfo_width()
    assert view.canvas.yview() == (0.0, 1.0)
    before = view.canvas.yview()
    wheel(button)                                         # rien à faire défiler
    assert view.canvas.yview() == before
    view.schedule()
    view.schedule()                                       # un seul ajustement différé à la fois
    top.destroy()                                         # ajustement en attente annulé avec la fenêtre


def test_TU_REQTRACK_0350_a_main_window_scrolls(mini_app):
    """Fenêtre plus basse que l'onglet affiché : ascenseur à droite ; onglet court : pas d'ascenseur."""
    app = mini_app
    view = app.main_view
    app.geometry("960x600+0+0")                           # taille minimale de la fenêtre principale
    app.select_tab("project")
    app.update()
    assert app.content_height() > view.winfo_height()
    assert view.scrolling and view.vbar.winfo_ismapped() and app.notebook.winfo_height() == app.content_height()
    assert view.vbar.winfo_rootx() + view.vbar.winfo_width() == app.winfo_rootx() + app.winfo_width()
    tab = app.tab("project")
    export = next(w for frame in tab.types.master.winfo_children() for w in frame.winfo_children()
                  if w.winfo_class() == "TButton" and w.cget("text") == tr("gui.btn.export"))
    bottom = view.canvas.winfo_rooty() + view.canvas.winfo_height()
    assert export.winfo_rooty() + export.winfo_height() > bottom      # bas de l'onglet caché…
    wheel(tab.documents.tree)                             # la liste défile seule
    assert view.canvas.yview()[0] == 0
    for _ in range(20):
        wheel(export.master)                              # … atteint à la molette
    app.update()
    assert view.canvas.yview()[1] == 1.0
    assert export.winfo_rooty() + export.winfo_height() <= bottom
    app.select_tab("dashboard")                           # onglet court : contenu à la hauteur visible
    app.update()
    assert not view.scrolling and not view.vbar.winfo_ismapped() and view.canvas.yview() == (0.0, 1.0)
    assert app.notebook.winfo_width() == view.winfo_width()
    app.notebook.select(app.tab("project"))               # changement d'onglet par l'utilisateur
    app.update()
    assert view.scrolling
