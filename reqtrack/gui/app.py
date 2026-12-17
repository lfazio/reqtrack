"""Fenêtre principale (SDD_REQTRACK_FR_0430_a).

Menus, barre d'outils, carnet d'onglets, barre d'état ; l'analyse s'exécute dans un
``AnalysisWorker`` dont la file est vidée toutes les 100 ms par ``_poll``. Le projet (YAML)
est le seul fichier modifié par les éditeurs ; les documents ne sont jamais écrits.
"""
from __future__ import annotations

import dataclasses
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from types import MappingProxyType
from typing import Callable

from .. import __version__, guard, system
from ..core.analysis import analyse
from ..core.views import apply_view
from ..core.model import Project
from ..core.project_io import (import_doc_types, load_preferences, load_project,
                               merge_doc_types, save_preferences, save_project)
from ..errors import AnalysisCancelled, ReqtrackError
from ..i18n import tr
from ..log import LOG_FILE, logger, setup_logging
from .checks_tab import ChecksTab
from .conformity_tab import ConformityTab
from .coverage_tab import CoverageTab
from .dashboard_tab import DashboardTab
from .document_tab import DocumentTab
from .elements_tab import ElementsTab
from .graph_tab import GraphTab
from .impact_tab import ImpactTab
from .issues_tab import IssuesTab
from .matrix_tab import MatrixTab
from .project_tab import ProjectTab
from .regex_tab import RegexTab
from .reports_tab import ReportsTab
from . import theme
from .vcycle_tab import VCycleTab
from .widgets import PAD, Dialogs, FormDialog, VScrollFrame, install_tree_expand
from .worker import AnalysisWorker, TaskWorker

TAB_CLASSES = (ProjectTab, DashboardTab, ChecksTab, ElementsTab, DocumentTab, CoverageTab, MatrixTab,
               ConformityTab, VCycleTab, GraphTab, IssuesTab, ImpactTab, RegexTab, ReportsTab)
PROJECT_TYPES = (("REQTRACK", "*.rqtk.yaml *.yaml *.yml"), ("*", "*"))
YAML_TYPES = (("YAML", "*.yaml *.yml"), ("*", "*"))
JUNIT_TYPES = (("JUnit XML", "*.xml"), ("*", "*"))
MARKDOWN_TYPES = (("Markdown", "*.md"), ("*", "*"))
DEFAULT_SIZE = (1280, 800)
MIN_SIZE = (900, 600)


def default_geometry(screen_width: int, screen_height: int) -> str:
    """Taille initiale : ``DEFAULT_SIZE`` ramenée à l'écran (marges pour la barre des tâches et
    la barre de titre), sans descendre sous ``MIN_SIZE``."""
    width = max(MIN_SIZE[0], min(DEFAULT_SIZE[0], screen_width - 40))
    height = max(MIN_SIZE[1], min(DEFAULT_SIZE[1], screen_height - 100))
    return f"{width}x{height}"


class App(tk.Tk):
    POLL_MS = 100

    def __init__(self, project_path: str | Path | None = None, prefs_dir: Path | None = None,
                 analyse_func: Callable = analyse, dialogs: Dialogs | None = None,
                 auto_analyse: bool = True) -> None:
        super().__init__(className="Reqtrack")
        self.prefs_dir = prefs_dir
        self.prefs = load_preferences(prefs_dir)
        self.theme_var = tk.StringVar(self, theme.apply_theme(self, self.prefs.theme or theme.DEFAULT_THEME))
        install_tree_expand(self)                  # Ctrl-clic sur le signe d'un nœud de tout arbre
        self.dialogs = dialogs or Dialogs()
        self.analyse_func = analyse_func
        self.auto_analyse = auto_analyse
        self.project = Project(base_dir=Path.cwd())
        self.project_path: Path | None = None
        self.result = None              # résultat affiché : celui de la vue filtrée active, sinon complet
        self.full_result = None         # résultat complet de la dernière analyse (SDD_REQTRACK_FR_0870_a)
        self.view_name = ""             # vue filtrée active ("" : tout le projet)
        self.modified = False
        self.worker: AnalysisWorker | None = None
        self.tasks: list[tuple[TaskWorker, Callable | None, Callable | None]] = []
        self.no_cache = tk.BooleanVar(self, False)
        self.status_var = tk.StringVar(self, tr("gui.status.ready"))
        self.summary_var = tk.StringVar(self, "")
        self.progress_var = tk.DoubleVar(self, 0.0)
        self._stale: set[str] = set()
        self.option_add("*tearOff", False)
        self._build_menus()
        self._build_toolbar()
        self._build_notebook()
        self._build_statusbar()
        self.geometry(self.prefs.geometry or default_geometry(self.winfo_screenwidth(), self.winfo_screenheight()))
        self.minsize(*MIN_SIZE)
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        for seq, func in (("<F5>", self.run_analysis), ("<Control-o>", self.open_project),
                          ("<Control-s>", self.save_project), ("<Control-n>", self.new_project)):
            self.bind_all(seq, lambda _e, f=func: f())
        self._update_title()
        self.set_project(self.project)
        self._poll_job = self.after(self.POLL_MS, self._poll)
        if project_path:
            self.open_project(project_path)

    # ================================================================== construction
    def _build_menus(self) -> None:
        bar = tk.Menu(self)
        self.menus: dict[str, tk.Menu] = {}

        def menu(key: str) -> tk.Menu:
            m = tk.Menu(bar)
            bar.add_cascade(label=tr(f"gui.menu.{key}"), menu=m)
            self.menus[key] = m
            return m

        m = menu("file")
        m.add_command(label=tr("gui.cmd.new"), accelerator="Ctrl+N", command=self.new_project)
        m.add_command(label=tr("gui.cmd.open"), accelerator="Ctrl+O", command=self.open_project)
        self.recent_menu = tk.Menu(m)
        m.add_cascade(label=tr("gui.cmd.recent"), menu=self.recent_menu)
        m.add_separator()
        m.add_command(label=tr("gui.cmd.save"), accelerator="Ctrl+S", command=self.save_project)
        m.add_command(label=tr("gui.cmd.save_as"), command=self.save_project_as)
        m.add_separator()
        m.add_command(label=tr("gui.cmd.quit"), command=self.quit_app)
        self._update_recent_menu()

        m = menu("analysis")
        m.add_command(label=tr("gui.cmd.run"), accelerator="F5", command=self.run_analysis)
        m.add_command(label=tr("gui.cmd.cancel"), command=self.cancel_analysis)
        m.add_checkbutton(label=tr("gui.cmd.no_cache"), variable=self.no_cache)

        m = menu("reports")
        m.add_command(label=tr("gui.cmd.reports_tab"), command=lambda: self.select_tab("reports"))
        m.add_command(label=tr("gui.cmd.wizard"), command=lambda: self.tab("reports").new_report())
        presets = tk.Menu(m)
        m.add_cascade(label=tr("gui.cmd.presets"), menu=presets)
        from ..reports import PRESETS
        from ..reports.builders import report_title
        for name, spec in PRESETS.items():
            presets.add_command(label=report_title(spec),
                                command=lambda n=name: self.tab("reports").generate(n))

        m = menu("tools")
        m.add_command(label=tr("gui.cmd.snapshot"), command=self.take_snapshot)
        m.add_command(label=tr("gui.cmd.compare"), command=self.compare_snapshot)
        m.add_separator()
        m.add_command(label=tr("gui.cmd.import_types"), command=self.import_types)
        m.add_command(label=tr("gui.cmd.export_types"), command=self.export_types)
        m.add_separator()
        m.add_command(label=tr("gui.cmd.junit"), command=self.junit_dialog)
        m.add_separator()
        themes = tk.Menu(m)
        m.add_cascade(label=tr("gui.cmd.theme"), menu=themes)
        for name in theme.theme_names():
            themes.add_radiobutton(label=tr("gui.theme.standard") if name == theme.STANDARD else name,
                                   value=name, variable=self.theme_var, command=lambda n=name: self.set_theme(n))
        self.theme_menu = themes

        m = menu("help")
        m.add_command(label=tr("gui.cmd.about"), command=self.about)
        m.add_command(label=tr("gui.cmd.log"), command=self.open_log)
        self.configure(menu=bar)
        self.menubar = bar

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self, padding=(PAD, PAD, PAD, 0))
        bar.pack(side="top", fill="x")
        for key, func in (("new", self.new_project), ("open", self.open_project), ("save", self.save_project)):
            ttk.Button(bar, text=tr(f"gui.cmd.{key}"), command=func).pack(side="left")
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        self.run_button = ttk.Button(bar, text=tr("gui.cmd.run") + " (F5)", command=self.run_analysis)
        self.run_button.pack(side="left")
        self.cancel_button = ttk.Button(bar, text=tr("gui.cmd.cancel"), command=self.cancel_analysis,
                                        state="disabled")
        self.cancel_button.pack(side="left", padx=PAD)
        ttk.Checkbutton(bar, text=tr("gui.cmd.no_cache"), variable=self.no_cache).pack(side="left")
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Label(bar, text=tr("gui.view.label")).pack(side="left")
        self.view_var = tk.StringVar(self, tr("gui.view.all"))
        self.view_combo = ttk.Combobox(bar, textvariable=self.view_var, state="readonly", width=18,
                                       values=[tr("gui.view.all")])
        self.view_combo.pack(side="left", padx=PAD)
        self.view_combo.bind("<<ComboboxSelected>>", lambda _e: self.set_view(
            "" if self.view_var.get() == tr("gui.view.all") else self.view_var.get()))
        ttk.Label(bar, text=tr("gui.readonly_notice"), foreground="#555").pack(side="right")

    def _build_notebook(self) -> None:
        # onglets dans un contenu à ascenseur : une fenêtre plus basse que l'onglet affiché le fait défiler
        self.main_view = VScrollFrame(self, min_height=self.content_height)
        self.main_view.pack(fill="both", expand=True, padx=(PAD, 0), pady=PAD)
        self.notebook = ttk.Notebook(self.main_view.canvas)
        self.tabs: dict[str, object] = {}
        for cls in TAB_CLASSES:
            tab = cls(self.notebook, self)
            self.notebook.add(tab, text=tr(cls.title_key))
            self.tabs[cls.key] = tab
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self.main_view.set_content(self.notebook)

    def _build_statusbar(self) -> None:
        bar = ttk.Frame(self, padding=(PAD, 0, PAD, PAD))
        bar.pack(side="bottom", fill="x", before=self.main_view)
        ttk.Label(bar, textvariable=self.status_var, anchor="w").pack(side="left", fill="x", expand=True)
        ttk.Label(bar, textvariable=self.summary_var, anchor="e").pack(side="left", padx=PAD)
        self.progress = ttk.Progressbar(bar, variable=self.progress_var, maximum=100, length=200)
        self.progress.pack(side="right")

    # ================================================================== onglets
    def tab(self, key: str):
        return self.tabs[key]

    def current_tab(self) -> str:
        widget = self.nametowidget(self.notebook.select())
        return next(k for k, t in self.tabs.items() if t is widget)

    def select_tab(self, key: str) -> None:
        # contenu ajusté à l'onglet avant de l'afficher : il est placé d'emblée à sa largeur définitive
        self.main_view.relayout(self.content_height(self.tabs[key]))
        self.notebook.select(self.tabs[key])
        self._refresh_if_stale(key)

    def _on_tab_changed(self, _event=None) -> None:
        self.main_view.relayout()                # avant l'affichage de l'onglet : largeur définitive
        self._refresh_if_stale(self.current_tab())
        self.main_view.schedule()                # hauteur demandée après rafraîchissement

    def content_height(self, shown=None) -> int:
        """Hauteur demandée par l'onglet ``shown`` (par défaut l'onglet affiché), barre des onglets comprise :
        l'ascenseur apparaît au-delà."""
        tabs = [self.nametowidget(t) for t in self.notebook.tabs()]
        if not tabs:
            return self.notebook.winfo_reqheight()
        shown = shown or self.nametowidget(self.notebook.select())
        bar = self.notebook.winfo_reqheight() - max(t.winfo_reqheight() for t in tabs)
        return shown.winfo_reqheight() + max(bar, 0)

    def _refresh_if_stale(self, key: str) -> None:
        if key in self._stale:
            self._stale.discard(key)
            self.tabs[key].refresh(self.result)

    def refresh_views(self) -> None:
        """Marque tous les onglets « à rafraîchir » et rafraîchit le seul onglet visible."""
        self._stale = set(self.tabs)
        self._refresh_if_stale(self.current_tab())

    # ================================================================== navigation
    def select_element(self, key: tuple[str, str]) -> None:
        self.select_tab("elements")
        self.tab("elements").select(key)

    def show_document(self, alias: str) -> None:
        self.select_tab("elements")
        self.tab("elements").select_document(alias)

    def show_in_document(self, key: tuple[str, str]) -> bool:
        """Onglet Document, sur l'élément dans la page de son document ; faux si l'élément est inconnu."""
        self.select_tab("document")
        return self.tab("document").select(key)

    def show_impact(self, key: tuple[str, str]) -> None:
        self.select_tab("impact")
        self.tab("impact").show(key)

    def show_coverage(self, label: str) -> None:
        self.select_tab("coverage")
        self.tab("coverage").show_link(label)

    def show_matrix(self, label: str) -> None:
        self.select_tab("matrix")
        self.tab("matrix").show_link(label)

    def show_conformity(self, alias: str | None = None) -> bool:
        """Onglet Conformité, sur la matrice d'un document s'il est donné."""
        self.select_tab("conformity")
        return self.tab("conformity").show(alias) if alias else True

    def update_conformity(self, reports, issues, source=None) -> None:
        """Matrice de conformité recalculée après une saisie : le résultat courant reçoit la nouvelle
        matrice et les nouvelles anomalies de conformité ; les autres onglets sont à rafraîchir."""
        if self.result is None:
            return
        kept = tuple(i for i in self.result.issues if not i.code.startswith("conformity_"))
        if self.result.view is not None:    # accords des besoins hors de la vue : ni inconnus, ni signalés
            issues = [i for i in issues if i.code != "conformity_unknown"]
        self.result = dataclasses.replace(self.result, conformity=MappingProxyType(dict(reports)),
                                          issues=kept + tuple(issues))
        full = self.full_result
        if full is not None and self.result.base is full:     # vue active : le résultat complet suit
            from ..core.conformity import conformity_reports
            reports, issues = conformity_reports(self.project, full.graph, full.vv)
            kept = tuple(i for i in full.issues if not i.code.startswith("conformity_"))
            self.full_result = dataclasses.replace(full, conformity=MappingProxyType(dict(reports)),
                                                   issues=kept + tuple(issues))
            self.result = dataclasses.replace(self.result, base=self.full_result)
        elif full is not None:
            self.full_result = self.result
        self._update_summary()
        self._stale = {k for k, tab in self.tabs.items() if tab is not source}

    def show_issues(self, severity: str | None = None) -> None:
        """Onglet Anomalies, limité à une sévérité si elle est donnée."""
        self.select_tab("issues")
        self.tab("issues").set_filters(severities=[severity] if severity else ["error", "warning", "info"])

    # ================================================================== projet
    def set_project(self, project: Project) -> None:
        if project is not self.project:
            self.view_name = ""
        self.project = project
        self._update_view_choices()
        for tab in self.tabs.values():
            tab.set_project(project)
        self.refresh_views()
        self._update_title()
        self.main_view.schedule()

    def mark_modified(self, modified: bool = True) -> None:
        self.modified = modified
        self._update_title()

    def project_edited(self, source=None) -> None:
        """Un onglet a modifié la structure du projet : les autres onglets se resynchronisent."""
        self.mark_modified()
        for tab in self.tabs.values():
            if tab is not source:
                tab.project_edited()
        self._views_edited()

    def _update_title(self) -> None:
        name = self.project_path.name if self.project_path else tr("gui.untitled")
        self.title(f"{'*' if self.modified else ''}{name} — REQTRACK {__version__}")

    def confirm_discard(self) -> bool:
        """Vrai si le projet courant peut être abandonné (enregistré ou modifications ignorées)."""
        if not self.modified:
            return True
        answer = self.dialogs.ask_yes_no_cancel(self, tr("gui.confirm.title"), tr("gui.confirm.save"))
        if answer is None:
            return False
        return self.save_project() if answer else True

    def new_project(self) -> None:
        if not self.confirm_discard():
            return
        self.project_path = None
        self.result = self.full_result = None
        self.modified = False
        self.set_project(Project(base_dir=Path(self.prefs.last_dir or Path.cwd())))
        self.summary_var.set("")
        self.set_status(tr("gui.status.new"))

    def open_project(self, path: str | Path | None = None) -> bool:
        if not self.confirm_discard():
            return False
        if path is None:
            path = self.dialogs.ask_open_file(self, tr("gui.cmd.open"), PROJECT_TYPES, self.prefs.last_dir)
            if not path:
                return False
        path = Path(path)
        try:
            project = load_project(path)
        except (ReqtrackError, OSError) as exc:
            self.error(tr("gui.error.open", path=path, error=exc))
            return False
        self.project_path = path.resolve()
        self.result = self.full_result = None
        self.modified = False
        self.summary_var.set("")
        self.set_project(project)
        self.prefs.add_recent(path)
        self.prefs.last_dir = str(self.project_path.parent)
        self._save_prefs()
        self._update_recent_menu()
        self.set_status(tr("gui.status.opened", path=path))
        if self.auto_analyse:
            self.run_analysis()
        return True

    def save_project(self) -> bool:
        if self.project_path is None:
            return self.save_project_as()
        return self._save_to(self.project_path)

    def save_project_as(self, path: str | Path | None = None) -> bool:
        if path is None:
            path = self.dialogs.ask_save_file(self, tr("gui.cmd.save_as"), PROJECT_TYPES, self.prefs.last_dir,
                                              "projet.rqtk.yaml", ".yaml")
            if not path:
                return False
        return self._save_to(Path(path))

    def _save_to(self, path: Path) -> bool:
        try:
            save_project(self.project, path)
        except (ReqtrackError, OSError) as exc:
            self.error(tr("gui.error.save", path=path, error=exc))
            return False
        self.project_path = path.resolve()
        self.mark_modified(False)
        self.prefs.add_recent(path)
        self._save_prefs()
        self._update_recent_menu()
        self.set_status(tr("gui.status.saved", path=path))
        self.tab("project").set_project(self.project)       # chemins des documents recalculés
        return True

    def _update_recent_menu(self) -> None:
        self.recent_menu.delete(0, "end")
        for item in self.prefs.recent_projects:
            self.recent_menu.add_command(label=item, command=lambda p=item: self.open_project(p))
        if not self.prefs.recent_projects:
            self.recent_menu.add_command(label=tr("gui.recent.none"), state="disabled")

    def save_preferences(self) -> None:
        self._save_prefs()

    def set_theme(self, name: str) -> str:
        """Applique un thème de l'interface sans redémarrage et l'enregistre dans les préférences."""
        applied = theme.apply_theme(self, name)
        self.theme_var.set(applied)
        self.main_view.schedule()
        self.prefs.theme = applied
        self._save_prefs()
        self.set_status(tr("gui.theme.applied", theme=tr("gui.theme.standard") if applied == theme.STANDARD
                           else applied))
        return applied

    def _save_prefs(self) -> None:
        try:
            save_preferences(self.prefs, self.prefs_dir)
        except (ReqtrackError, OSError) as exc:
            logger.warning("préférences non enregistrées : %s", exc)

    def quit_app(self) -> None:
        if not self.confirm_discard():
            return
        self.prefs.geometry = self.geometry()
        self._save_prefs()
        if self.worker is not None:
            self.worker.cancel()
        try:
            self.after_cancel(self._poll_job)
        except tk.TclError:
            pass
        self.destroy()

    # ================================================================== analyse
    @property
    def analysing(self) -> bool:
        return self.worker is not None and not self.worker.finished

    def run_analysis(self) -> bool:
        if self.analysing:
            return False
        self.worker = AnalysisWorker(self.project, not self.no_cache.get(), self.analyse_func).start()
        self.progress_var.set(0)
        self.run_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.set_status(tr("gui.status.analysing"))
        return True

    def cancel_analysis(self) -> None:
        if self.analysing:
            self.worker.cancel()
            self.set_status(tr("gui.status.cancelling"))

    def _poll(self) -> None:
        try:
            self.process_messages()
        finally:
            self._poll_job = self.after(self.POLL_MS, self._poll)

    def process_messages(self) -> None:
        """Vide les files de l'analyse et des tâches (appelé par ``_poll``)."""
        if self.worker is not None and not self.worker.finished:
            messages = self.worker.poll()
            progress = [m for m in messages if m[0] == "progress"]
            if progress:                 # seul le dernier avancement est affiché
                self.progress_var.set(progress[-1][1])
                self.status_var.set(progress[-1][2])
            for message in messages:
                if message[0] == "progress":
                    continue
                elif message[0] == "done":
                    self._analysis_finished()
                    self.on_result(message[1])
                else:
                    self._analysis_finished()
                    self.on_analysis_error(message[1])
        for entry in list(self.tasks):
            worker, on_done, on_error = entry
            for message in worker.poll():
                if message[0] == "done":
                    self.tasks.remove(entry)
                    if on_done:
                        on_done(message[1])
                elif message[0] == "error":
                    self.tasks.remove(entry)
                    if on_error:
                        on_error(message[1])
                    else:
                        self.error(str(message[1]))

    def _analysis_finished(self) -> None:
        self.run_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")

    def on_result(self, result) -> None:
        self.full_result = result
        self.result = self._viewed(result)
        self.progress_var.set(100)
        self._update_summary()
        self.set_status(tr("gui.status.done", duration=result.duration))
        self.refresh_views()

    # ================================================================== vues filtrées
    def _viewed(self, result):
        """Résultat de la vue active ; une vue devenue inapplicable est abandonnée, avec un message."""
        if not self.view_name:
            return result
        try:
            return apply_view(result, self.view_name)
        except ReqtrackError as exc:
            self.view_name = ""
            self._update_view_choices()
            self.error(str(exc))
            return result

    def _update_view_choices(self) -> None:
        names = [v.name for v in self.project.views if v.name]
        if self.view_name not in names:
            self.view_name = ""
        self._views_signature = [v.to_dict() for v in self.project.views]
        self.view_combo.configure(values=[tr("gui.view.all")] + names)
        self.view_var.set(self.view_name or tr("gui.view.all"))

    def _views_edited(self) -> None:
        """Vues du projet modifiées : liste mise à jour, vue active recalculée si elle a changé."""
        if [v.to_dict() for v in self.project.views] == getattr(self, "_views_signature", None):
            return
        previous = self.view_name
        self._update_view_choices()
        if self.full_result is not None and (previous or self.view_name):
            self.set_view(self.view_name)

    def set_view(self, name: str = "") -> bool:
        """Applique la vue filtrée ``name`` (vide : tout le projet) au résultat affiché, sans relancer
        l'analyse ; faux si la vue est inconnue ou inapplicable."""
        if name and self.project.view(name) is None:
            self.error(tr("view.unknown", name=name, names=", ".join(v.name for v in self.project.views) or "—"))
            self.view_var.set(self.view_name or tr("gui.view.all"))
            return False
        self.view_name = name
        self.view_var.set(name or tr("gui.view.all"))
        if self.full_result is not None:
            self.result = self._viewed(self.full_result)
            self._update_summary()
            self.refresh_views()
            if self.view_name:
                self.set_status(tr("gui.status.view", name=self.view_name,
                                   elements=sum(len(self.result.graph.elements(a)) for a in self.result.graph.doc_order)))
            else:
                self.set_status(tr("gui.status.view_all"))
        return self.view_name == name

    def on_analysis_error(self, exc: Exception) -> None:
        self.progress_var.set(0)
        if isinstance(exc, AnalysisCancelled):
            self.set_status(tr("gui.status.cancelled"))
            return
        self.set_status(tr("gui.status.failed"))
        self.error(tr("gui.error.analysis", error=exc))

    def run_task(self, func: Callable, *args, on_done: Callable | None = None,
                 on_error: Callable | None = None, **kwargs) -> TaskWorker:
        worker = TaskWorker(func, *args, **kwargs).start()
        self.tasks.append((worker, on_done, on_error))
        return worker

    def require_result(self) -> bool:
        if self.result is None:
            self.dialogs.show_info(self, "REQTRACK", tr("gui.need_analysis"))
            return False
        return True

    # ================================================================== outils
    def take_snapshot(self, path: str | Path | None = None) -> Path | None:
        if not self.require_result():
            return None
        from ..core.impact import save_snapshot
        if path is None:
            path = self.dialogs.ask_save_file(self, tr("gui.cmd.snapshot"), YAML_TYPES, self.prefs.last_dir,
                                              "instantane.yaml", ".yaml")
            if not path:
                return None
        try:
            full = self.full_result or self.result          # vue active : instantané du projet complet
            guard.protect_project(full.project)
            produced = save_snapshot(full, path)
        except (ReqtrackError, OSError) as exc:
            self.error(str(exc))
            return None
        self.set_status(tr("gui.status.snapshot", path=produced))
        return produced

    def compare_snapshot(self, path: str | Path | None = None) -> None:
        if not self.require_result():
            return
        if path is None:
            path = self.dialogs.ask_open_file(self, tr("gui.cmd.compare"), YAML_TYPES, self.prefs.last_dir)
            if not path:
                return
        self.select_tab("impact")
        self.tab("impact").compare(path)

    def import_types(self, path: str | Path | None = None) -> dict | None:
        if path is None:
            path = self.dialogs.ask_open_file(self, tr("gui.cmd.import_types"), YAML_TYPES, self.prefs.last_dir)
            if not path:
                return None
        try:
            names = merge_doc_types(self.project, import_doc_types(path))
        except (ReqtrackError, OSError) as exc:
            self.error(str(exc))
            return None
        self.mark_modified()
        self.tab("project").set_project(self.project)
        renamed = {k: v for k, v in names.items() if k != v}
        self.set_status(tr("gui.status.imported", count=len(names), renamed=len(renamed)))
        return names

    def export_types(self, path: str | Path | None = None, checks: bool | None = None,
                     name: str = "") -> Path | None:
        """Exporte les types du projet vers une bibliothèque (SDD_REQTRACK_FR_0670_a) ; ses
        vérifications aussi si ``checks`` (question posée quand le chemin est choisi ici)."""
        from ..core.library import export_library, resolve_check, unique_check_names
        interactive = path is None
        if interactive:
            path = self.dialogs.ask_save_file(self, tr("gui.cmd.export_types"), YAML_TYPES, self.prefs.last_dir,
                                              "bibliotheque.yaml", ".yaml")
            if not path:
                return None
        if checks is None:
            checks = bool(interactive and self.project.checks and self.dialogs.ask_yes_no(
                self, tr("gui.cmd.export_types"), tr("gui.library.export_checks", count=len(self.project.checks))))
        try:
            generics = unique_check_names(dataclasses.replace(resolve_check(self.project, c, f"checks[{i}]"),
                                                              use=c.use)
                                          for i, c in enumerate(self.project.checks)) if checks else {}
            guard.protect_project(self.project)
            produced = export_library(path, self.project.doc_types, generics,
                                      name=name or self.project.name, version=self.project.version)
        except (ReqtrackError, OSError) as exc:
            self.error(str(exc))
            return None
        self.set_status(tr("gui.status.exported_library", path=produced, types=len(self.project.doc_types),
                           checks=len(generics)))
        return produced

    def junit_dialog(self, modal: bool = True) -> FormDialog:
        """Conversion JUnit → Markdown ; les documents du projet restent protégés."""
        fields = (("xml", tr("gui.junit.xml"), "file", JUNIT_TYPES),
                  ("output", tr("gui.junit.output"), "savefile", MARKDOWN_TYPES),
                  ("id_pattern", tr("gui.junit.id_pattern"), "regex"), ("title", tr("gui.junit.title"), "entry"),
                  ("version", tr("gui.junit.version"), "entry"), ("date", tr("gui.junit.date"), "entry"),
                  ("force", tr("gui.junit.force"), "check"))

        def check(values: dict) -> None:
            if not values["xml"] or not values["output"]:
                raise ValueError(tr("gui.junit.missing"))

        dialog = FormDialog(self, tr("gui.cmd.junit"), fields, {"id_pattern": r"T[UIVA]_\w+_\d{4}_[a-z]"},
                            self.dialogs, check, modal=modal, base_dir=self.project.base_dir)
        dialog.bind("<Destroy>", lambda e: self._junit_run(dialog) if e.widget is dialog else None, add="+")
        if modal:
            dialog.show()
        return dialog

    def _junit_run(self, dialog: FormDialog) -> None:
        values = dialog.result
        if not values:
            return
        from ..core.junit import junit_to_markdown, titles_of
        guard.protect_project(self.project)
        titles = None
        if self.result is not None:     # titres des cas lus dans les plans de test déjà analysés
            g = (self.full_result or self.result).graph
            titles = titles_of(e for alias in g.doc_order if g.role(alias) == "test" for e in g.elements(alias))
        self.run_task(junit_to_markdown, values["xml"], values["output"], values["id_pattern"],
                      title=values["title"] or None, version=values["version"], date=values["date"] or None,
                      force=bool(values["force"]), titles=titles,
                      on_done=lambda p: self.set_status(tr("cli.junit_done", path=p)))

    def about(self) -> None:
        self.dialogs.show_info(self, tr("gui.cmd.about"), tr("gui.about", version=__version__))

    def open_log(self) -> None:
        system.open_file(system.config_dir() / LOG_FILE)

    # ================================================================== messages
    def _update_summary(self) -> None:
        result = self.result
        n = sum(len(result.graph.elements(a)) for a in result.graph.doc_order)
        summary = tr("gui.summary", elements=n, error=result.count("error"),
                     warning=result.count("warning"), info=result.count("info"))
        if result.view is not None:
            summary = tr("gui.summary_view", name=result.view.name) + summary
        self.summary_var.set(summary)

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def error(self, message: str) -> None:
        logger.warning("IHM : %s", message)
        self.set_status(message.splitlines()[0] if message else "")
        self.dialogs.show_error(self, tr("gui.error"), message)

    def report_callback_exception(self, exc, val, tb) -> None:
        """Exception levée par un rappel de l'interface (bouton, menu, minuterie) : sa trace complète
        va au journal et un message l'annonce. Sans cela, elle n'est écrite que sur la console,
        absente de l'exécutable fenêtré, et l'action semble sans effet."""
        logger.error("erreur inattendue de l'interface", exc_info=(exc, val, tb))
        try:
            self.error(tr("gui.error.internal", error=f"{exc.__name__} : {val}"))
        except Exception:                 # l'affichage lui-même a échoué : la trace est déjà au journal
            logger.exception("message d'erreur non affiché")


def main(argv: list[str] | None = None) -> int:
    """Lance l'IHM ; ``argv`` peut contenir le chemin d'un projet à ouvrir."""
    argv = list(sys.argv[1:] if argv is None else argv)
    prefs = load_preferences()
    try:
        setup_logging(prefs.verbose)
    except (OSError, ReqtrackError):
        pass
    app = App(argv[0] if argv else None)
    app.mainloop()
    return 0
