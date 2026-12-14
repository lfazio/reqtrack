"""Onglet Anomalies (SDD_REQTRACK_FR_0510_a).

Liste triable (clic sur l'en-tête) et filtrable (sévérités, document) des anomalies ; un
double-clic sélectionne l'élément (ou le document) dans l'onglet Éléments. Sélection multiple (Maj-clic
pour une plage, Ctrl-clic ligne à ligne, Ctrl+A) ; Ctrl+C copie les lignes complètes, le menu contextuel
les copie aussi avec les en-têtes, ou copie les identifiants des éléments.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core.model import SEVERITIES
from ..i18n import tr
from .base import Tab
from .widgets import PAD, IdCopy, ScrolledTree

SEVERITY_COLORS = {"error": "#c62828", "warning": "#e65100", "info": "#1565c0"}
COLUMNS = ("severity", "code", "doc", "element", "message", "location")


class IssuesTab(Tab):
    key = "issues"
    title_key = "gui.tab.issues"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        self.severity_vars = {s: tk.BooleanVar(self, True) for s in SEVERITIES}
        for sev in SEVERITIES:
            ttk.Checkbutton(bar, text=tr(f"report.sev.{sev}"), variable=self.severity_vars[sev],
                            command=self.fill).pack(side="left", padx=(0, PAD))
        ttk.Label(bar, text=tr("report.col.doc")).pack(side="left", padx=(PAD * 3, PAD))
        self.doc_var = tk.StringVar(self, tr("gui.all"))
        self.doc_box = ttk.Combobox(bar, textvariable=self.doc_var, state="readonly", width=16)
        self.doc_box.pack(side="left")
        self.doc_box.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        self.count = ttk.Label(bar, foreground="#555")
        self.count.pack(side="left", padx=PAD * 2)
        widths = {"severity": 80, "code": 150, "doc": 70, "element": 220, "message": 520, "location": 90}
        self.view = ScrolledTree(self, [(c, tr(f"report.col.{c}"), widths[c]) for c in COLUMNS],
                                 sortable=True, height=25, selectmode="extended")
        self.view.pack(fill="both", expand=True)
        for sev, color in SEVERITY_COLORS.items():
            self.view.tree.tag_configure(sev, foreground=color)
        self.view.tree.bind("<Double-1>", self._on_double)
        self.issue_of: dict[str, object] = {}
        self.copier = IdCopy(self.view.tree, lambda iid: getattr(self.issue_of.get(iid), "element", None) or None,
                             rows=True)

    def refresh(self, result) -> None:
        super().refresh(result)
        docs = list(result.graph.doc_order) if result is not None else []
        self.doc_box.configure(values=[tr("gui.all")] + docs)
        if self.doc_var.get() not in docs:
            self.doc_var.set(tr("gui.all"))
        self.fill()

    def set_filters(self, severities=None, doc: str | None = None) -> None:
        if severities is not None:
            for sev, var in self.severity_vars.items():
                var.set(sev in severities)
        if doc is not None:
            self.doc_var.set(doc or tr("gui.all"))
        self.fill()

    def fill(self) -> None:
        self.view.clear()
        self.issue_of = {}
        if self.result is None:
            self.count.configure(text="")
            return
        wanted = {s for s, v in self.severity_vars.items() if v.get()}
        doc = self.doc_var.get()
        shown = 0
        for i, issue in enumerate(self.result.issues):
            if issue.severity not in wanted or (doc != tr("gui.all") and issue.doc != doc):
                continue
            loc = issue.location.label() if issue.location else ""
            iid = self.view.tree.insert("", "end", iid=str(i), tags=(issue.severity,), values=(
                issue.severity, issue.code, issue.doc, issue.element, issue.message, loc))
            self.issue_of[iid] = issue
            shown += 1
        self.count.configure(text=tr("gui.count", shown=shown, total=len(self.result.issues)))
        if self.view.sort_state:
            self.view.sort_by(*self.view.sort_state)

    def rows(self) -> list[tuple]:
        return self.view.rows()

    def activate(self, iid: str) -> None:
        issue = self.issue_of[iid]
        if issue.element:
            self.app.select_element((issue.doc, issue.element))
        else:
            self.app.show_document(issue.doc)

    def _on_double(self, event) -> None:
        iid = self.view.tree.identify_row(event.y)
        if iid in self.issue_of:
            self.activate(iid)
