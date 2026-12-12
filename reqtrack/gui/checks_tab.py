"""Onglet Vérifications (SDD_REQTRACK_FR_0460_a).

Liste des vérifications déclaratives du projet et formulaire dynamique construit d'après le
descripteur de paramètres (``ParamSpec``) du type de vérification choisi dans le registre.
Une vérification peut appliquer une vérification générique de bibliothèque (``use``,
SDD_REQTRACK_FR_0670_a) : sa nature est alors figée et seules les valeurs qui diffèrent de la
générique sont enregistrées ; « Copier dans le projet » la remplace par sa forme concrète.
Une vérification peut être désactivée sans être supprimée (colonne « Active », case du
formulaire, bouton « Activer / désactiver » sur une sélection multiple).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core import library as libs
from ..core.checks import CHECKS
from ..core.model import SEVERITIES, CheckSpec
from ..errors import ReqtrackError
from ..i18n import tr
from .base import Tab
from .widgets import PAD, FormDialog, ParamForm, ScrolledTree


ENABLED_MARK = {True: "✓", False: "—"}
DISABLED_COLOR = "#9e9e9e"


def generic_choice(name: str, generic) -> str:
    """Libellé d'une vérification générique dans la liste de choix : « NOM — description »."""
    return f"{name} — {generic.description}" if generic.description else name


class ChecksTab(Tab):
    key = "checks"
    title_key = "gui.tab.checks"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        panes.add(left, weight=1)
        self.view = ScrolledTree(left, [("name", tr("gui.col.name"), 240), ("enabled", tr("gui.col.enabled"), 55),
                                        ("origin", tr("gui.col.origin"), 120),
                                        ("kind", tr("report.col.check"), 150),
                                        ("severity", tr("report.col.severity"), 80),
                                        ("documents", tr("gui.col.documents"), 200)], height=20, selectmode="extended")
        self.view.pack(fill="both", expand=True)
        self.view.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        for row in ((("gui.btn.new", self.on_new), ("gui.btn.apply", self.on_apply),
                     ("gui.btn.remove", self.on_remove), ("gui.checks.toggle", self.on_toggle)),
                    (("gui.checks.from_library", self.on_from_library), ("gui.checks.detach", self.on_detach))):
            buttons = ttk.Frame(left)
            buttons.pack(fill="x", pady=(PAD, 0))
            for key, func in row:
                ttk.Button(buttons, text=tr(key), command=func).pack(side="left", padx=(0, PAD))

        right = ttk.LabelFrame(panes, text=tr("gui.checks.form"), padding=PAD)
        panes.add(right, weight=1)
        right.columnconfigure(1, weight=1)
        self.name = tk.StringVar(self)
        self.kind = tk.StringVar(self, next(iter(CHECKS), ""))
        self.severity = tk.StringVar(self, "error")
        ttk.Label(right, text=tr("gui.col.name")).grid(row=0, column=0, sticky="w", padx=PAD)
        ttk.Entry(right, textvariable=self.name).grid(row=0, column=1, sticky="ew")
        ttk.Label(right, text=tr("report.col.check")).grid(row=1, column=0, sticky="w", padx=PAD)
        kind_box = self.kind_box = ttk.Combobox(right, textvariable=self.kind, values=sorted(CHECKS),
                                                state="readonly")
        kind_box.grid(row=1, column=1, sticky="w")
        kind_box.bind("<<ComboboxSelected>>", lambda _e: self.build_params())
        ttk.Label(right, text=tr("report.col.severity")).grid(row=2, column=0, sticky="w", padx=PAD)
        line = ttk.Frame(right)
        line.grid(row=2, column=1, sticky="w")
        ttk.Combobox(line, textvariable=self.severity, values=SEVERITIES, state="readonly").pack(side="left")
        self.enabled = tk.BooleanVar(self, True)
        ttk.Checkbutton(line, text=tr("gui.checks.enabled"), variable=self.enabled).pack(side="left", padx=PAD * 2)
        ttk.Label(right, text=tr("gui.col.documents")).grid(row=3, column=0, sticky="nw", padx=PAD)
        self.documents = tk.Listbox(right, selectmode="multiple", height=8, exportselection=False)
        self.documents.grid(row=3, column=1, sticky="ew")
        ttk.Label(right, text=tr("gui.checks.all_docs"), foreground="#555").grid(row=4, column=1, sticky="w")
        self.description = ttk.Label(right, foreground="#555", wraplength=420, justify="left")
        self.description.grid(row=5, column=0, columnspan=2, sticky="ew", pady=PAD)
        self.params_box = ttk.LabelFrame(right, text=tr("gui.checks.params"), padding=PAD)
        self.params_box.grid(row=6, column=0, columnspan=2, sticky="nsew")
        self.error = tk.Label(right, fg="#c62828", anchor="w", justify="left")
        self.error.grid(row=7, column=0, columnspan=2, sticky="ew")
        self.use_info = ttk.Label(right, foreground="#555", wraplength=420, justify="left")
        self.use_info.grid(row=8, column=0, columnspan=2, sticky="ew")
        self.use = ""                   # vérification générique appliquée par le formulaire ("" : aucune)
        self.form: ParamForm | None = None
        self.build_params()

    # ------------------------------------------------------------------ affichage
    def set_project(self, project) -> None:
        self._load_documents(project, ())
        self.fill()

    def project_edited(self) -> None:
        """Documents ajoutés, renommés ou retirés dans l'onglet Projet : liste mise à jour, sélection conservée."""
        names = list(self.documents.get(0, "end"))
        self._load_documents(self.project, [names[i] for i in self.documents.curselection()])
        selected = self.view.tree.selection()        # origines et natures : les bibliothèques ont pu changer
        self.fill()
        if selected and self.view.tree.exists(selected[0]):
            self.view.tree.selection_set(selected[0])

    def _load_documents(self, project, selected) -> None:
        self.documents.delete(0, "end")
        for i, doc in enumerate(project.documents):
            self.documents.insert("end", doc.alias)
            if doc.alias in selected:
                self.documents.selection_set(i)

    def fill(self) -> None:
        self.view.clear()
        for i, check in enumerate(self.project.checks):
            origin = tr("gui.library.origin_project")
            shown = check
            if check.use:
                try:
                    shown = libs.resolve_check(self.project, check)
                    library = libs.check_origin(self.project, check)
                    origin = tr("gui.library.standard") if library.standard else library.label
                except ReqtrackError:
                    origin = "?"
            tags = ("disabled",) if not check.enabled else ("library",) if check.use else ()
            self.view.tree.insert("", "end", iid=str(i), tags=tags,
                                  values=(shown.name or check.use, ENABLED_MARK[check.enabled], origin,
                                          shown.kind or "?", shown.severity, ", ".join(check.documents) or tr("gui.all")))
        self.view.tree.tag_configure("library", foreground="#555")
        self.view.tree.tag_configure("disabled", foreground=DISABLED_COLOR)

    def build_params(self, values: dict | None = None) -> None:
        if self.form is not None:
            self.form.destroy()
        ctype = CHECKS.get(self.kind.get())
        self.description.configure(text=ctype.description if ctype else "")
        self.form = ParamForm(self.params_box, ctype.params if ctype else [], values, dialogs=self.app.dialogs)
        self.form.pack(fill="both", expand=True)

    def selected(self) -> int | None:
        sel = self.view.tree.selection()
        return int(sel[0]) if sel else None

    def selected_indices(self) -> list[int]:
        return [int(i) for i in self.view.tree.selection()]

    def select(self, index: int | list[int]) -> None:
        indices = [index] if isinstance(index, int) else list(index)
        self.view.tree.selection_set([str(i) for i in indices])
        self._on_select()

    def set_use(self, use: str) -> None:
        """Passe le formulaire en mode « vérification générique » (nature figée) ou en mode libre."""
        self.use = use
        self.kind_box.configure(state="disabled" if use else "readonly")
        if not use:
            self.use_info.configure(text="")
            return
        entry = libs.available_checks(self.project).get(use)
        origin = "?" if entry is None else (tr("gui.library.standard") if entry.library.standard
                                            else entry.library.label)
        self.use_info.configure(text=tr("gui.checks.generic_info", name=use, origin=origin))

    def _on_select(self) -> None:
        index = self.selected()
        if index is None:
            return
        check = self.project.checks[index]
        shown = check
        if check.use:
            try:
                shown = libs.resolve_check(self.project, check)
            except ReqtrackError as exc:
                self.error.configure(text=str(exc))
        self.set_use(check.use)
        self.enabled.set(check.enabled)
        self.name.set(check.name)
        self.kind.set(shown.kind)
        self.severity.set(shown.severity)
        self.documents.selection_clear(0, "end")
        aliases = list(self.documents.get(0, "end"))
        for alias in check.documents:
            if alias in aliases:
                self.documents.selection_set(aliases.index(alias))
        self.build_params(shown.params)

    # ------------------------------------------------------------------ API
    def set_documents(self, aliases) -> None:
        self.documents.selection_clear(0, "end")
        names = list(self.documents.get(0, "end"))
        for alias in aliases:
            self.documents.selection_set(names.index(alias))

    def form_spec(self) -> CheckSpec:
        """Vérification décrite par le formulaire ; ValueError si incomplète."""
        if self.kind.get() not in CHECKS:
            raise ValueError(tr("val.check_unknown", kind=self.kind.get()))
        errors = self.form.errors()
        if errors:
            raise ValueError("\n".join(errors))
        docs = [self.documents.get(i) for i in self.documents.curselection()]
        if self.use:                    # seules les redéfinitions de la générique sont gardées
            entry = libs.available_checks(self.project).get(self.use)
            if entry is None:
                raise ValueError(tr("val.check_generic_unknown", name=self.use))
            generic = entry.item
            overrides = {k: v for k, v in self.form.values().items() if generic.params.get(k) != v}
            severity = "" if self.severity.get() == generic.severity else self.severity.get()
            return CheckSpec("", severity, docs, overrides, self.name.get().strip(), self.use, self.enabled.get())
        return CheckSpec(self.kind.get(), self.severity.get(), docs, self.form.values(), self.name.get().strip(),
                         enabled=self.enabled.get())

    def add_check(self, spec: CheckSpec | None = None) -> CheckSpec:
        spec = spec or self.form_spec()
        self.project.checks.append(spec)
        self._changed(len(self.project.checks) - 1)
        return spec

    def update_check(self, index: int, spec: CheckSpec | None = None) -> CheckSpec:
        spec = spec or self.form_spec()
        self.project.checks[index] = spec
        self._changed(index)
        return spec

    def remove_check(self, index: int) -> None:
        del self.project.checks[index]
        self._changed(None)

    def add_from_library(self, name: str, documents=None) -> CheckSpec:
        """Applique une vérification générique aux documents donnés (par défaut, ceux sélectionnés)."""
        if name not in libs.available_checks(self.project):
            raise ValueError(tr("val.check_generic_unknown", name=name))
        if documents is None:
            documents = [self.documents.get(i) for i in self.documents.curselection()]
        spec = self.add_check(CheckSpec("", "", list(documents), {}, "", name))
        self.select(len(self.project.checks) - 1)
        return spec

    def detach_check(self, index: int) -> CheckSpec:
        """Remplace une vérification générique par sa forme concrète, propre au projet."""
        spec = self.project.checks[index]
        if not spec.use:
            raise ValueError(tr("gui.checks.not_generic"))
        try:
            concrete = libs.resolve_check(self.project, spec)
        except ReqtrackError as exc:
            raise ValueError(str(exc)) from exc
        concrete = CheckSpec(concrete.kind, concrete.severity, list(concrete.documents), dict(concrete.params),
                             concrete.name, enabled=spec.enabled)
        self.update_check(index, concrete)
        self.select(index)
        return concrete

    def set_enabled(self, indices, flag: bool) -> None:
        """Active ou désactive des vérifications sans les supprimer ; le projet est marqué modifié."""
        indices = sorted(set(indices))
        for i in indices:
            self.project.checks[i].enabled = bool(flag)
        self.error.configure(text="")
        self.app.mark_modified()
        self.fill()
        if indices:
            self.select(indices)

    def library_dialog(self, modal: bool = True) -> FormDialog:
        choices = [generic_choice(n, e.item) for n, e in libs.available_checks(self.project).items()]

        def check(values: dict) -> None:
            if not values["check"]:
                raise ValueError(tr("gui.checks.choose"))
        return FormDialog(self, tr("gui.checks.from_library"),
                          (("check", tr("gui.checks.choose"), "readonly", choices),),
                          {"check": choices[0] if choices else ""}, self.app.dialogs, check, modal)

    def _changed(self, select: int | None) -> None:
        self.error.configure(text="")
        self.app.mark_modified()
        self.fill()
        if select is not None:
            self.view.tree.selection_set(str(select))

    # ------------------------------------------------------------------ boutons
    def _guarded(self, func, *args) -> None:
        try:
            func(*args)
        except ValueError as exc:
            self.error.configure(text=str(exc))

    def on_new(self) -> None:
        self._guarded(self.add_check)

    def on_apply(self) -> None:
        index = self.selected()
        if index is None:
            self._guarded(self.add_check)
        else:
            self._guarded(self.update_check, index)

    def on_remove(self) -> None:
        index = self.selected()
        if index is not None:
            self.remove_check(index)

    def on_from_library(self) -> None:
        values = self.library_dialog().show()
        if values:
            self._guarded(self.add_from_library, values["check"].split(" — ")[0])

    def on_toggle(self) -> None:
        """Toutes activées si l'une des vérifications sélectionnées est désactivée, sinon toutes désactivées."""
        indices = self.selected_indices()
        if indices:
            self.set_enabled(indices, any(not self.project.checks[i].enabled for i in indices))

    def on_detach(self) -> None:
        index = self.selected()
        if index is not None:
            self._guarded(self.detach_check, index)
