"""Onglet Rapports (SDD_REQTRACK_FR_0530_a).

Rapports types et rapports personnalisés du projet ; génération dans un fil séparé (les
paramètres obligatoires — élément, instantané — sont demandés, les avertissements affichés) ;
création et modification par le concepteur graphique (SDD_REQTRACK_FR_0820_a), ou par
l'assistant rapide ; les définitions sont enregistrées dans le projet YAML.
"""
from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .. import system
from ..errors import ReqtrackError
from ..i18n import tr
from ..reports import EXTENSIONS, PRESETS, SECTION_BUILDERS, find_spec, generate_report
from ..reports.builders import report_title
from ..reports.model import ReportSpec
from .base import Tab
from .project_tab import unique_name
from .report_designer import ReportDesigner
from .report_wizard import ReportWizard
from .widgets import PAD, ParamDialog, ScrolledTree

FILETYPES = (("HTML", "*.html"), ("Word", "*.docx"), ("Excel", "*.xlsx"))


def required_params(spec: ReportSpec) -> list:
    """Paramètres obligatoires non renseignés dans les sections (``element``, ``snapshot``…)."""
    out, seen = [], set()
    for sec in spec.sections:
        stype = SECTION_BUILDERS.get(sec.kind)
        for option in stype.options if stype else ():
            if option.required and sec.options.get(option.name) in (None, "") and option.name not in seen:
                seen.add(option.name)
                out.append(option)
    return out


class ReportsTab(Tab):
    key = "reports"
    title_key = "gui.tab.reports"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self.view = ScrolledTree(self, [("title", tr("report.col.title"), 280), ("kind", tr("gui.reports.col_kind"), 90),
                                        ("sections", tr("gui.col.sections"), 330),
                                        ("output", tr("gui.col.output"), 240)], show="tree headings", height=20)
        self.view.tree.heading("#0", text=tr("gui.col.name"))
        self.view.tree.column("#0", width=240)
        self.view.pack(fill="both", expand=True)
        self.view.tree.bind("<Double-1>", lambda _e: self.on_generate())
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(PAD, 0))
        for key, func in (("generate", self.on_generate), ("new", self.on_new), ("edit", self.on_edit),
                          ("duplicate", self.on_duplicate), ("remove", self.on_remove)):
            ttk.Button(bar, text=tr(f"gui.btn.{key}"), command=func).pack(side="left", padx=(0, PAD))
        ttk.Button(bar, text=tr("gui.reports.wizard"), command=self.on_wizard).pack(side="left", padx=(0, PAD))
        self.open_after = tk.BooleanVar(self, True)
        ttk.Checkbutton(bar, text=tr("gui.reports.open_after"), variable=self.open_after).pack(side="left", padx=PAD)
        self.last_label = ttk.Label(bar, foreground="#555")
        self.last_label.pack(side="left", padx=PAD)
        ttk.Button(bar, text=tr("gui.reports.open_last"), command=self.open_last).pack(side="right")
        self.last_output: Path | None = None
        self.origin: dict[str, tuple[str, str]] = {}

    # ------------------------------------------------------------------ liste
    def set_project(self, project) -> None:
        self.fill()

    def project_names(self) -> list[str]:
        return [str(r.get("name", "")) for r in self.project.reports]

    def fill(self) -> None:
        self.view.clear()
        self.origin = {}
        tree = self.view.tree
        presets = tree.insert("", "end", text=tr("gui.reports.presets"), open=True)
        for name, spec in PRESETS.items():
            iid = tree.insert(presets, "end", text=name,
                              values=(report_title(spec), self._nature(spec), self._kinds(spec), ""))
            self.origin[iid] = ("preset", name)
        custom = tree.insert("", "end", text=tr("gui.reports.custom"), open=True)
        for i, data in enumerate(self.project.reports):
            try:
                spec = ReportSpec.from_dict(data, f"reports[{i}]")
                values = (report_title(spec), self._nature(spec), self._kinds(spec), spec.output)
            except ReqtrackError as exc:
                values = (str(exc), "", "", "")
            name = str(data.get("name", ""))
            iid = tree.insert(custom, "end", text=name, values=values)
            self.origin[iid] = ("project", name)

    @staticmethod
    def _nature(spec: ReportSpec) -> str:
        return tr("gui.reports.kind_designed" if spec.designed else "gui.reports.kind_sections")

    @staticmethod
    def _kinds(spec: ReportSpec) -> str:
        if spec.designed:
            return tr("gui.reports.blocks", count=sum(1 for _ in spec.nodes()))
        return ", ".join(s.kind for s in spec.sections)

    def selected(self) -> tuple[str, str] | None:
        sel = self.view.tree.selection()
        return self.origin.get(sel[0]) if sel else None

    def select(self, name: str, origin: str | None = None) -> None:
        for iid, (o, n) in self.origin.items():
            if n == name and (origin is None or o == origin):
                self.view.tree.selection_set(iid)
                self.view.tree.see(iid)
                return

    # ------------------------------------------------------------------ génération
    def spec_for(self, name: str) -> ReportSpec:
        return find_spec(self.project, name)

    def default_output(self, spec: ReportSpec) -> tuple[str, str]:
        fmt = spec.format or (EXTENSIONS.get(Path(spec.output).suffix.lower()) if spec.output else None) or "html"
        initial = Path(spec.output).name if spec.output else f"{spec.name}.{fmt}"
        return initial, fmt

    def generate(self, name: str, path: str | Path | None = None, params: dict | None = None,
                 open_after: bool | None = None):
        """Génère le rapport ``name`` (fil séparé) ; retourne l'exécuteur, ou None si abandon."""
        if not self.app.require_result():
            return None
        try:
            spec = self.spec_for(name)
        except ReqtrackError as exc:
            self.app.error(str(exc))
            return None
        params = dict(params or {})
        missing = [p for p in required_params(spec) if p.name not in params]
        if missing:
            keys = [f"{e.doc}:{e.id}" for e in self.app.result.graph.elements()]
            values = ParamDialog(self, tr("gui.reports.params", name=name), missing, element_values=keys).show()
            if values is None:
                return None
            params.update(values)
        if path is None:
            initial, fmt = self.default_output(spec)
            path = self.app.dialogs.ask_save_file(self, tr("gui.btn.generate"), FILETYPES,
                                                  str(self.project.base_dir), initial, f".{fmt}")
            if not path:
                return None
        chosen = EXTENSIONS.get(Path(path).suffix.lower())
        if chosen and chosen != spec.format:          # le fichier choisi décide du format produit
            spec = copy.copy(spec)
            spec.format = chosen
        open_after = self.open_after.get() if open_after is None else open_after
        self.last_label.configure(text=tr("gui.reports.running", name=name))
        warnings: list[str] = []
        return self.app.run_task(generate_report, self.app.result, spec, path, params, None, warnings,
                                 on_done=lambda p: self._generated(p, open_after, warnings),
                                 on_error=self._failed)

    def _generated(self, path: Path, open_after: bool, warnings: list[str] | None = None) -> None:
        self.last_output = Path(path)
        self.last_label.configure(text=tr("cli.report_done", path=path))
        self.app.set_status(tr("cli.report_done", path=path))
        if warnings:
            self.app.dialogs.show_info(self, tr("gui.btn.generate"),
                                       tr("gui.reports.warnings", warnings="\n".join(warnings)))
        if open_after:
            system.open_file(path)

    def _failed(self, exc: Exception) -> None:
        self.last_label.configure(text="")
        self.app.error(tr("gui.reports.failed", error=exc))

    def open_last(self) -> None:
        if self.last_output is not None:
            system.open_file(self.last_output)

    # ------------------------------------------------------------------ définitions
    def wizard(self, spec: ReportSpec | None = None, modal: bool = True) -> ReportWizard:
        return ReportWizard(self, self.project, self.app.result, spec, self.app.dialogs, modal)

    def designer(self, spec: ReportSpec | None = None, modal: bool = True,
                 original_name: str | None = None) -> ReportDesigner:
        """Concepteur graphique ; « Enregistrer » range le rapport dans le projet (le rapport type
        ``original_name=None`` est enregistré comme rapport du projet)."""
        return ReportDesigner(self, self.project, self.app.result, spec, self.app.dialogs, modal,
                              on_save=self.save_designed, app=self.app, original_name=original_name)

    def save_designed(self, spec: ReportSpec, original_name: str | None) -> None:
        """Enregistrement depuis le concepteur : remplace ``original_name`` s'il est un rapport du
        projet, sinon ajoute le rapport (``ValueError`` si son nom est déjà pris)."""
        if original_name and original_name in self.project_names():
            self.replace_report(original_name, spec)
        else:
            self.add_report(spec)

    def add_report(self, spec: ReportSpec) -> None:
        if spec.name in self.project_names():
            raise ValueError(tr("gui.reports.exists", name=spec.name))
        self.project.reports.append(spec.to_dict())
        self._changed(spec.name)

    def replace_report(self, old_name: str, spec: ReportSpec) -> None:
        names = self.project_names()
        if spec.name != old_name and spec.name in names:
            raise ValueError(tr("gui.reports.exists", name=spec.name))
        if old_name in names:
            self.project.reports[names.index(old_name)] = spec.to_dict()
        else:                                   # rapport type modifié : copie dans le projet
            self.project.reports.append(spec.to_dict())
        self._changed(spec.name)

    def duplicate_report(self, name: str) -> str:
        spec = copy.deepcopy(self.spec_for(name))
        spec.name = unique_name(f"{name}_copie", set(self.project_names()) | set(PRESETS))
        self.project.reports.append(spec.to_dict())
        self._changed(spec.name)
        return spec.name

    def remove_report(self, name: str) -> None:
        names = self.project_names()
        if name not in names:
            raise ValueError(tr("gui.reports.preset_readonly", name=name))
        del self.project.reports[names.index(name)]
        self._changed(None)

    def _changed(self, select: str | None) -> None:
        self.app.mark_modified()
        self.fill()
        if select:
            self.select(select, "project")

    # ------------------------------------------------------------------ boutons
    def _guarded(self, func, *args) -> None:
        try:
            func(*args)
        except (ValueError, ReqtrackError) as exc:
            self.app.error(str(exc))

    def on_generate(self) -> None:
        sel = self.selected()
        if sel:
            self.generate(sel[1])

    def new_report(self, modal: bool = True) -> ReportDesigner:
        """« Nouveau » : concepteur sur un rapport vide."""
        designer = self.designer(modal=modal)
        designer.show()
        return designer

    def on_new(self) -> None:
        self.new_report()

    def edit_report(self, name: str, origin: str = "project", modal: bool = True) -> ReportDesigner | None:
        """« Modifier » : concepteur sur le rapport ``name`` (un rapport à sections y est converti en
        blocs prédéfinis ; un rapport type est enregistré comme rapport du projet)."""
        try:
            current = self.spec_for(name)
        except ReqtrackError as exc:
            self.app.error(str(exc))
            return None
        designer = self.designer(current, modal, name if origin == "project" else None)
        designer.show()
        return designer

    def on_edit(self) -> None:
        sel = self.selected()
        if sel:
            self.edit_report(sel[1], sel[0])

    def on_wizard(self) -> None:
        """« Assistant rapide… » : rapport à sections, en quatre étapes."""
        spec = self.wizard().show()
        if spec is not None:
            self._guarded(self.add_report, spec)

    def on_duplicate(self) -> None:
        sel = self.selected()
        if sel:
            self._guarded(self.duplicate_report, sel[1])

    def on_remove(self) -> None:
        sel = self.selected()
        if sel and self.app.dialogs.ask_yes_no(self, tr("gui.btn.remove"), tr("gui.reports.remove", name=sel[1])):
            self._guarded(self.remove_report, sel[1])


