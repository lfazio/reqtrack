"""Onglet Vérifications (SDD_REQTRACK_FR_0460_a).

Liste des vérifications déclaratives du projet et formulaire dynamique construit d'après le
descripteur de paramètres (``ParamSpec``) du type de vérification choisi dans le registre.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core.checks import CHECKS
from ..core.model import SEVERITIES, CheckSpec
from ..i18n import tr
from .base import Tab
from .widgets import PAD, ParamForm, ScrolledTree


class ChecksTab(Tab):
    key = "checks"
    title_key = "gui.tab.checks"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        panes.add(left, weight=1)
        self.view = ScrolledTree(left, [("name", tr("gui.col.name"), 260), ("kind", tr("report.col.check"), 150),
                                        ("severity", tr("report.col.severity"), 80),
                                        ("documents", tr("gui.col.documents"), 200)], height=20)
        self.view.pack(fill="both", expand=True)
        self.view.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(PAD, 0))
        for key, func in (("new", self.on_new), ("apply", self.on_apply), ("remove", self.on_remove)):
            ttk.Button(buttons, text=tr(f"gui.btn.{key}"), command=func).pack(side="left", padx=(0, PAD))

        right = ttk.LabelFrame(panes, text=tr("gui.checks.form"), padding=PAD)
        panes.add(right, weight=1)
        right.columnconfigure(1, weight=1)
        self.name = tk.StringVar(self)
        self.kind = tk.StringVar(self, next(iter(CHECKS), ""))
        self.severity = tk.StringVar(self, "error")
        ttk.Label(right, text=tr("gui.col.name")).grid(row=0, column=0, sticky="w", padx=PAD)
        ttk.Entry(right, textvariable=self.name).grid(row=0, column=1, sticky="ew")
        ttk.Label(right, text=tr("report.col.check")).grid(row=1, column=0, sticky="w", padx=PAD)
        kind_box = ttk.Combobox(right, textvariable=self.kind, values=sorted(CHECKS), state="readonly")
        kind_box.grid(row=1, column=1, sticky="w")
        kind_box.bind("<<ComboboxSelected>>", lambda _e: self.build_params())
        ttk.Label(right, text=tr("report.col.severity")).grid(row=2, column=0, sticky="w", padx=PAD)
        ttk.Combobox(right, textvariable=self.severity, values=SEVERITIES, state="readonly"
                     ).grid(row=2, column=1, sticky="w")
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

    def _load_documents(self, project, selected) -> None:
        self.documents.delete(0, "end")
        for i, doc in enumerate(project.documents):
            self.documents.insert("end", doc.alias)
            if doc.alias in selected:
                self.documents.selection_set(i)

    def fill(self) -> None:
        self.view.clear()
        for i, check in enumerate(self.project.checks):
            self.view.tree.insert("", "end", iid=str(i), values=(check.name, check.kind, check.severity,
                                                                 ", ".join(check.documents) or tr("gui.all")))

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

    def select(self, index: int) -> None:
        self.view.tree.selection_set(str(index))
        self._on_select()

    def _on_select(self) -> None:
        index = self.selected()
        if index is None:
            return
        check = self.project.checks[index]
        self.name.set(check.name)
        self.kind.set(check.kind)
        self.severity.set(check.severity)
        self.documents.selection_clear(0, "end")
        aliases = list(self.documents.get(0, "end"))
        for alias in check.documents:
            if alias in aliases:
                self.documents.selection_set(aliases.index(alias))
        self.build_params(check.params)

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
        return CheckSpec(self.kind.get(), self.severity.get(), docs, self.form.values(), self.name.get().strip())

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
