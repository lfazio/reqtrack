"""Onglet Couverture (SDD_REQTRACK_FR_0480_a).

Lien (avec taux) → élément amont (vert couvert / rouge non couvert) → éléments aval qui le
couvrent ; les éléments aval dérivés sont listés en violet sous un nœud « Dérivés » du lien.
Après les liens d'un groupe de plusieurs documents aval (même amont, même nature), un nœud
« A + B>amont » donne leur couverture combinée.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core.graph import LinkCoverage
from ..core.model import Element, Link
from ..i18n import tr
from .base import Tab
from .widgets import DERIVED_COLOR, KO_COLOR, OK_COLOR, PAD, IdCopy, ScrolledTree

COLORS = {"covered": OK_COLOR, "uncovered": KO_COLOR, "derived": DERIVED_COLOR}


def coverage_entries(result) -> dict[str, tuple[list[Link], LinkCoverage]]:
    """Nœuds de l'onglet dans l'ordre : libellé → (liens, couverture). Chaque lien a son nœud ;
    un groupe de plusieurs documents aval a en plus celui de sa couverture combinée."""
    entries = {}
    for group, combined in result.graph.coverage_groups():
        for link in group:
            entries[link.label] = ([link], result.coverage.get(link.label) or result.graph.coverage(link))
        if len(group) > 1:
            entries[combined.link.label] = (group, combined)
    return entries


def coverage_rows(result, label: str, only_uncovered: bool = False,
                  links: list[Link] | None = None) -> list[tuple[Element, list[Element]]]:
    """(élément amont, éléments aval couvrants) d'un lien, ou des liens ``links`` d'un groupe, dans
    l'ordre du document amont."""
    links = links or [result.coverage[label].link]
    sources = {(l.downstream, l.kind) for l in links}
    rows = []
    for up in result.graph.elements(links[0].upstream):
        downs = [e.down for e in result.graph.down_edges.get(up.key, []) if (e.down.doc, e.kind) in sources]
        if not (only_uncovered and downs):
            rows.append((up, downs))
    return rows


def link_label(cov) -> str:
    return f"{cov.link.label} ({cov.link.kind}) — {cov.percent:.1f} % ({cov.covered}/{cov.total})"


class CoverageTab(Tab):
    key = "coverage"
    title_key = "gui.tab.coverage"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        self.only_uncovered = tk.BooleanVar(self, False)
        ttk.Checkbutton(bar, text=tr("gui.coverage.only_uncovered"), variable=self.only_uncovered,
                        command=lambda: self.refresh(self.result)).pack(side="left")
        legend = ttk.Frame(bar)
        legend.pack(side="right")
        for tag in ("covered", "uncovered", "derived"):
            tk.Label(legend, text="■ " + tr(f"gui.coverage.{tag}"), fg=COLORS[tag]).pack(side="left", padx=PAD)
        self.view = ScrolledTree(self, [("title", tr("report.col.title"), 420), ("status", tr("report.col.status"), 160)],
                                 show="tree headings", height=25, selectmode="extended")
        self.view.tree.heading("#0", text=tr("gui.coverage.tree"))
        self.view.tree.column("#0", width=420)
        self.view.pack(fill="both", expand=True)
        for tag, color in COLORS.items():
            self.view.tree.tag_configure(tag, foreground=color)
        self.view.tree.tag_configure("link", font="TkHeadingFont")
        self.view.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.view.tree.bind("<Double-1>", self._on_double)
        self.link_iid: dict[str, str] = {}
        self.entries: dict[str, tuple[list[Link], LinkCoverage]] = {}
        self.key_of: dict[str, tuple] = {}
        self.populated: set[str] = set()
        self.copier = IdCopy(self.view.tree, lambda iid: self.key_of[iid][1] if iid in self.key_of else None)

    def refresh(self, result) -> None:
        super().refresh(result)
        self.view.clear()
        self.link_iid, self.entries, self.key_of, self.populated = {}, {}, {}, set()
        if result is None:
            return
        self.entries = coverage_entries(result)
        for label, (_links, cov) in self.entries.items():
            iid = self.view.tree.insert("", "end", text=link_label(cov), tags=("link",))
            self.link_iid[label] = iid
            self.view.tree.insert(iid, "end", text="…")

    def _on_open(self, _event=None) -> None:
        iid = self.view.tree.focus()
        label = next((l for l, i in self.link_iid.items() if i == iid), None)
        if label is not None:
            self.populate(label)

    def populate(self, label: str) -> None:
        if label in self.populated:
            return
        tree = self.view.tree
        parent = self.link_iid[label]
        tree.delete(*tree.get_children(parent))
        links = self.entries[label][0]
        for up, downs in coverage_rows(self.result, label, self.only_uncovered.get(), links):
            tag = "covered" if downs else "uncovered"
            iid = tree.insert(parent, "end", text=up.id, values=(up.title, tr(f"gui.coverage.{tag}")), tags=(tag,))
            self.key_of[iid] = up.key
            for down in downs:
                child = tree.insert(iid, "end", text=f"{down.doc}:{down.id}", values=(down.title, ""))
                self.key_of[child] = down.key
        link = links[0]
        derived = self.result.graph.derived(link.downstream) if len(links) == 1 else []   # sous chaque lien
        if derived:
            node = tree.insert(parent, "end", text=tr("gui.coverage.derived_node", count=len(derived),
                                                      doc=link.downstream), tags=("derived",))
            for e in derived:
                iid = tree.insert(node, "end", text=f"{e.doc}:{e.id}", values=(e.title, e.derivation.value),
                                  tags=("derived",))
                self.key_of[iid] = e.key
        self.populated.add(label)

    def show_link(self, label: str) -> None:
        """Déplie et sélectionne le nœud d'un lien."""
        if label not in self.link_iid:
            return
        self.populate(label)
        tree, iid = self.view.tree, self.link_iid[label]
        tree.item(iid, open=True)
        tree.selection_set(iid)
        tree.focus(iid)
        tree.see(iid)

    def children_of(self, label: str) -> list[tuple[str, tuple]]:
        """(texte, étiquettes) des nœuds sous un lien (remplit le nœud si nécessaire)."""
        self.populate(label)
        tree = self.view.tree
        return [(tree.item(i, "text"), tuple(tree.item(i, "tags"))) for i in tree.get_children(self.link_iid[label])]

    def _on_double(self, event) -> None:
        iid = self.view.tree.identify_row(event.y)
        if iid in self.key_of:
            self.app.select_element(self.key_of[iid])
