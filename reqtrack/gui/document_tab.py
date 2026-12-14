"""Onglet Document (SDD_REQTRACK_FR_0720_a).

Présente les éléments capturés d'un document dans l'ordre et le plan du document : à gauche, le
plan (titres et éléments) ; à droite, la page, rendue par tranches pour garder l'interface
réactive. Un choix dans le plan fait défiler la page ; un double clic ouvre l'élément dans
l'onglet Éléments.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core.model import Derivation
from ..core.richtext import OutlineNode, document_outline, element_blocks, uses_style_prefix
from ..i18n import tr
from .base import Tab
from .rich_view import RichRenderer
from .widgets import DERIVED_COLOR, KO_COLOR, OK_COLOR, PAD, IdCopy, ScrolledTree

CHUNK = 40           # blocs (titres ou éléments) rendus par passage de la boucle d'événements


def element_tags(result, element) -> tuple[str, ...]:
    """Marques de couleur d'un élément, comme dans l'onglet Éléments."""
    tags = []
    if element.derivation is not None and element.derivation != Derivation.TRACED:
        tags.append("derived")
    status = result.vv.status(element.key) if result is not None else None
    if status is not None and status.value == "FAILED":
        tags.append("failed")
    elif status is not None and status.value in ("VERIFIED", "PASSED"):
        tags.append("verified")
    return tuple(tags)


class DocumentTab(Tab):
    key = "document"
    title_key = "gui.tab.document"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        ttk.Label(bar, text=tr("gui.document.choose")).pack(side="left")
        self.doc_var = tk.StringVar(self)
        self.doc_box = ttk.Combobox(bar, textvariable=self.doc_var, state="readonly", width=48)
        self.doc_box.pack(side="left", padx=PAD)
        self.doc_box.bind("<<ComboboxSelected>>", lambda _e: self.show(self._alias_of(self.doc_var.get())))
        self.info = ttk.Label(bar, foreground="#555")
        self.info.pack(side="left", padx=PAD)

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)
        self.outline_view = ScrolledTree(panes, show="tree", height=25, selectmode="extended")
        self.outline_view.tree.column("#0", width=300)
        panes.add(self.outline_view, weight=1)
        page = ttk.Frame(panes)
        self.page = tk.Text(page, wrap="word", state="disabled", font="TkDefaultFont", padx=12, pady=8,
                            background="#ffffff", cursor="arrow")
        scroll = ttk.Scrollbar(page, orient="vertical", command=self.page.yview)
        self.page.configure(yscrollcommand=scroll.set)
        self.page.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        panes.add(page, weight=3)
        tree = self.outline_view.tree
        for tag, color in (("derived", DERIVED_COLOR), ("failed", KO_COLOR), ("verified", OK_COLOR)):
            tree.tag_configure(tag, foreground=color)
        tree.tag_configure("heading", font="TkHeadingFont")
        tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        tree.bind("<Double-1>", self._on_double)
        self.renderer = RichRenderer(self.page, wide_cell_images=True)
        self.alias: str | None = None
        self.outline: OutlineNode | None = None
        self.node_of: dict[str, OutlineNode] = {}
        self.mark_of: dict[str, str] = {}
        self.iid_of_key: dict[tuple, str] = {}
        self._iid_of_node: dict[int, str] = {}       # id(nœud) → ligne du plan (nœuds non hachables)
        self._queue: list = []
        self._plain_style = False
        self._job: str | None = None
        self.copier = IdCopy(tree, self._element_id)
        self.bind("<Destroy>", self._on_destroy, add="+")

    # ------------------------------------------------------------------ cycle de vie
    def _on_destroy(self, event) -> None:
        if event.widget is self:
            self._cancel()

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _labels(self) -> dict[str, str]:
        labels = {}
        if self.result is None:
            return labels
        for alias in self.result.graph.doc_order:
            doc = self.project.document(alias) if self.project is not None else None
            labels[alias] = f"{alias} — {doc.description}" if doc is not None and doc.description else alias
        return labels

    def _alias_of(self, label: str) -> str | None:
        return next((a for a, text in self._labels().items() if text == label), None)

    def refresh(self, result) -> None:
        super().refresh(result)
        labels = self._labels()
        self.doc_box.configure(values=list(labels.values()))
        if result is None:
            self._cancel()
            self.outline_view.clear()
            self.renderer.clear()
            self.alias = None
            self.doc_var.set("")
            self.info.configure(text=tr("gui.need_analysis"))
            return
        alias = self.alias if self.alias in labels else next(iter(labels), None)
        self.alias = None
        if alias is not None:
            self.show(alias)

    # ------------------------------------------------------------------ affichage
    def show(self, alias: str | None) -> bool:
        """Affiche le plan et la page d'un document ; le rendu se poursuit par tranches."""
        if self.result is None or alias is None or alias not in self.result.graph.doc_order:
            return False
        if alias == self.alias:
            return True
        self._cancel()
        self.alias = alias
        self.doc_var.set(self._labels().get(alias, alias))
        self.renderer.store = getattr(self.result, "images", None)
        self.page.update_idletasks()             # largeur de la page à jour avant le rendu
        self.outline = document_outline(self.result, alias)
        self._plain_style = uses_style_prefix(self.result, alias)
        self._fill_outline()
        self.renderer.clear()
        self._queue = [n for n in self.outline.walk() if n.kind != "document"]
        self._queue.reverse()
        elements = len(self.outline.elements())
        headings = sum(1 for n in self.outline.walk() if n.kind == "heading")
        self.info.configure(text=tr("gui.document.count", headings=headings, elements=elements)
                            if elements or headings else tr("gui.document.empty"))
        self._render_chunk()
        return True

    def _fill_outline(self) -> None:
        tree = self.outline_view.tree
        self.outline_view.clear()
        self.node_of.clear()
        self.mark_of.clear()
        self.iid_of_key.clear()
        self._iid_of_node.clear()

        def add(parent: str, node: OutlineNode, index: list[int]) -> None:
            for child in node.children:
                index[0] += 1
                if child.kind == "heading":
                    iid = tree.insert(parent, "end", text=child.label, open=True, tags=("heading",))
                    self.mark_of[iid] = f"h{index[0]}"
                    add(iid, child, index)
                else:                    # un élément qui porte un titre a aussi des enfants
                    e = child.element
                    iid = tree.insert(parent, "end", text=child.label, open=True,
                                      tags=element_tags(self.result, e))
                    self.mark_of[iid] = f"e{index[0]}"
                    self.iid_of_key[e.key] = iid
                self.node_of[iid] = child
                self._iid_of_node[id(child)] = iid
                if child.kind != "heading":
                    add(iid, child, index)

        add("", self.outline, [0])

    def _render_node(self, node: OutlineNode) -> None:
        mark = self.mark_of[self._iid_of_node[id(node)]]
        if node.kind == "heading":
            self.renderer.heading(node.level, node.label, mark)
        else:
            e = node.element
            self.renderer.element(e.id, e.title, element_blocks(e, self._plain_style), mark)
            self.renderer.insert("\n")
            self.page.mark_set(mark + ".end", "end-1c")
            self.page.mark_gravity(mark + ".end", "left")

    def _render_chunk(self) -> None:
        self._job = None
        for _ in range(CHUNK):
            if not self._queue:
                return
            self._render_node(self._queue.pop())
        if self._queue:
            self._job = self.after(1, self._render_chunk)

    def finish(self) -> None:
        """Termine aussitôt le rendu en cours."""
        self._cancel()
        while self._queue:
            self._render_node(self._queue.pop())

    @property
    def rendering(self) -> bool:
        return bool(self._queue)

    # ------------------------------------------------------------------ navigation
    def _element_id(self, iid: str) -> str | None:
        node = self.node_of.get(iid)
        return node.element.id if node is not None and node.kind == "element" and node.element is not None else None

    def outline_items(self, parent: str = "") -> list[tuple[str, str]]:
        """(nature, libellé) de chaque nœud du plan, dans l'ordre du document."""
        tree = self.outline_view.tree
        out = []
        for iid in tree.get_children(parent):
            out.append((self.node_of[iid].kind, tree.item(iid, "text")))
            out += self.outline_items(iid)
        return out

    def select(self, key: tuple) -> bool:
        """Montre un élément dans la page de son document."""
        if self.result is None or not self.show(key[0]):
            return False
        iid = self.iid_of_key.get(key)
        if iid is None:
            return False
        tree = self.outline_view.tree
        tree.selection_set(iid)
        tree.focus(iid)
        tree.see(iid)
        self._on_select()
        return True

    def selected_key(self) -> tuple | None:
        sel = self.outline_view.tree.selection()
        node = self.node_of.get(sel[0]) if sel else None
        return node.element.key if node is not None and node.element is not None else None

    def _on_select(self) -> None:
        sel = self.outline_view.tree.selection()
        if not sel or sel[0] not in self.mark_of:
            return
        mark = self.mark_of[sel[0]]
        if mark not in self.page.mark_names():
            self.finish()
        self.page.tag_remove("selected", "1.0", "end")
        if mark + ".end" in self.page.mark_names():
            self.page.tag_add("selected", mark, mark + ".end")
        self.page.see("end")
        self.page.see(mark)

    def _on_double(self, event) -> None:
        iid = self.outline_view.tree.identify_row(event.y)
        node = self.node_of.get(iid)
        if node is not None and node.element is not None:
            self.app.select_element(node.element.key)

    def page_text(self) -> str:
        """Texte de la page rendue, tableaux et images incorporés compris."""
        return self.renderer.plain_text()

