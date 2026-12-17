"""Onglet Impact (SDD_REQTRACK_FR_0510_a).

Éléments amont et aval d'un élément choisi (complétion, profondeur maximale) ; comparaison
du projet avec un instantané : éléments ajoutés, supprimés, modifiés et impactés.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..compat import yaml_error_types
from ..core.impact import diff_snapshot, downstream, load_snapshot, upstream
from ..i18n import tr
from .base import Tab
from .widgets import KO_COLOR, PAD, IdCopy, ScrolledTree

COMPLETION_LIMIT = 300


def resolve_key(result, text: str) -> tuple[str, str] | None:
    """« DOC:ID » ou identifiant seul (s'il est unique)."""
    text = text.strip()
    g = result.graph
    if ":" in text:
        key = tuple(text.split(":", 1))
        if g.element(key) is not None:
            return key
    matches = [e.key for e in g.elements() if e.id == text]
    return matches[0] if len(matches) == 1 else None


class ImpactTab(Tab):
    key = "impact"
    title_key = "gui.tab.impact"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        ttk.Label(bar, text=tr("report.col.element")).pack(side="left")
        self.element_var = tk.StringVar(self)
        self.element_box = ttk.Combobox(bar, textvariable=self.element_var, width=50)
        self.element_box.pack(side="left", padx=PAD)
        self.element_box.bind("<KeyRelease>", lambda _e: self.complete())
        self.element_box.bind("<Return>", lambda _e: self.show())
        self.element_box.bind("<<ComboboxSelected>>", lambda _e: self.show())
        ttk.Label(bar, text=tr("gui.impact.depth")).pack(side="left")
        self.depth_var = tk.StringVar(self, "0")
        ttk.Spinbox(bar, from_=0, to=50, textvariable=self.depth_var, width=4).pack(side="left", padx=PAD)
        ttk.Button(bar, text=tr("gui.impact.compute"), command=self.show).pack(side="left")
        self.message = tk.Label(bar, fg=KO_COLOR)
        self.message.pack(side="left", padx=PAD)

        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True)
        trees = ttk.Frame(panes)
        panes.add(trees, weight=3)
        cols = [("title", tr("report.col.title"), 190), ("kind", tr("report.col.kind"), 70),
                ("vstatus", tr("report.col.vstatus"), 115)]
        self.trees: dict[str, ScrolledTree] = {}
        for i, direction in enumerate(("up", "down")):
            box = ttk.LabelFrame(trees, text=tr(f"gui.impact.{direction}"), padding=PAD)
            box.grid(row=0, column=i, sticky="nsew", padx=(0, PAD) if i == 0 else 0)
            tree = ScrolledTree(box, cols, show="tree headings", height=14, selectmode="extended")
            tree.tree.heading("#0", text=tr("report.col.id"))
            tree.tree.column("#0", width=280)
            tree.pack(fill="both", expand=True)
            tree.tree.bind("<Double-1>", lambda e, t=tree: self._on_double(t, e))
            tree.copier = IdCopy(tree.tree, lambda iid, d=direction: self._key_id(self.key_of.get((d, iid))))
            self.trees[direction] = tree
        trees.columnconfigure(0, weight=1)
        trees.columnconfigure(1, weight=1)
        trees.rowconfigure(0, weight=1)

        cmp_box = ttk.LabelFrame(panes, text=tr("gui.impact.compare"), padding=PAD)
        panes.add(cmp_box, weight=2)
        row = ttk.Frame(cmp_box)
        row.pack(fill="x")
        self.snapshot_var = tk.StringVar(self)
        ttk.Entry(row, textvariable=self.snapshot_var, width=60).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="…", width=3, command=self._choose_snapshot).pack(side="left", padx=PAD)
        ttk.Button(row, text=tr("gui.impact.compare_btn"), command=lambda: self.compare(self.snapshot_var.get())
                   ).pack(side="left")
        lists = ttk.Frame(cmp_box)
        lists.pack(fill="both", expand=True, pady=(PAD, 0))
        self.diff_trees: dict[str, ScrolledTree] = {}
        for i, key in enumerate(("added", "removed", "modified", "impacted")):
            box = ttk.LabelFrame(lists, text=tr(f"gui.impact.{key}"), padding=2)
            box.grid(row=0, column=i, sticky="nsew", padx=1)
            lists.columnconfigure(i, weight=1)
            cols = [("element", tr("report.col.element"), 200)]
            if key == "modified":
                cols.append(("fields", tr("report.col.fields"), 120))
            tree = ScrolledTree(box, cols, height=6, selectmode="extended")
            tree.pack(fill="both", expand=True)
            tree.copier = IdCopy(tree.tree, lambda iid, k=key: self._key_id(self.diff_key.get((k, iid))))
            self.diff_trees[key] = tree
        lists.rowconfigure(0, weight=1)
        self.key_of: dict[tuple[str, str], tuple] = {}
        self.diff_key: dict[tuple[str, str], tuple] = {}         # (liste, ligne) → élément comparé
        self.current: tuple | None = None

    @staticmethod
    def _key_id(key) -> str | None:
        return key[1] if key else None

    # ------------------------------------------------------------------ complétion
    def refresh(self, result) -> None:
        super().refresh(result)
        self.all_keys = [f"{e.doc}:{e.id}" for e in result.graph.elements()] if result is not None else []
        self.element_box.configure(values=self.all_keys[:COMPLETION_LIMIT])
        if self.current is not None and result is not None and result.graph.element(self.current) is not None:
            self.show(self.current)
        else:
            self.current = None
            for tree in self.trees.values():
                tree.clear()

    def complete(self) -> list[str]:
        text = self.element_var.get().strip().lower()
        values = [k for k in getattr(self, "all_keys", []) if text in k.lower()][:COMPLETION_LIMIT]
        self.element_box.configure(values=values)
        return values

    # ------------------------------------------------------------------ impact
    def depth(self) -> int | None:
        try:
            value = int(self.depth_var.get())
        except ValueError:
            return None
        return value if value > 0 else None

    def show(self, key: tuple | None = None) -> bool:
        if self.result is None:
            self.message.configure(text=tr("gui.need_analysis"))
            return False
        if key is None:
            key = resolve_key(self.result, self.element_var.get())
            if key is None:
                self.message.configure(text=tr("report.error.element", element=self.element_var.get()))
                return False
        self.current = tuple(key)
        self.element_var.set(f"{key[0]}:{key[1]}")
        self.message.configure(text="")
        self.key_of = {}
        for direction, walk in (("up", upstream), ("down", downstream)):
            tree = self.trees[direction]
            tree.clear()
            root, flat = walk(self.result.graph, self.current, self.depth())
            self._insert(tree, "", root.children, direction)
            tree.tree.heading("#0", text=f"{tr('report.col.id')} ({len(flat)})")
        return True

    def _insert(self, tree: ScrolledTree, parent: str, nodes, direction: str) -> None:
        for node in nodes:
            e = node.element
            status = self.result.vv.status(e.key)
            iid = tree.tree.insert(parent, "end", text=f"{e.doc}:{e.id}", open=True,
                                   values=(e.title, node.kind or "", status.label if status is not None else ""))
            self.key_of[(direction, iid)] = e.key
            self._insert(tree, iid, node.children, direction)

    def items(self, direction: str) -> list[str]:
        """Textes de tous les nœuds d'un arbre (ordre préfixe)."""
        tree = self.trees[direction].tree
        out: list[str] = []

        def walk(parent: str) -> None:
            for iid in tree.get_children(parent):
                out.append(tree.item(iid, "text"))
                walk(iid)
        walk("")
        return out

    def _on_double(self, tree: ScrolledTree, event) -> None:
        iid = tree.tree.identify_row(event.y)
        direction = "up" if tree is self.trees["up"] else "down"
        key = self.key_of.get((direction, iid))
        if key is not None:
            self.app.select_element(key)

    # ------------------------------------------------------------------ comparaison
    def _choose_snapshot(self) -> None:
        path = self.app.dialogs.ask_open_file(self, tr("gui.cmd.compare"), (("YAML", "*.yaml *.yml"),),
                                              str(self.project.base_dir))
        if path:
            self.snapshot_var.set(path)

    def compare(self, path) -> bool:
        if self.result is None:
            self.message.configure(text=tr("gui.need_analysis"))
            return False
        self.snapshot_var.set(str(path))
        full = self.result.base if self.result.base is not None else self.result   # vue : projet complet
        try:
            diff = diff_snapshot(full, load_snapshot(path))
        except (OSError, *yaml_error_types()) as exc:
            self.message.configure(text=tr("report.error.snapshot", path=path, error=exc))
            return False
        self.message.configure(text="")
        rows = {"added": [((d, i), (f"{d}:{i}",)) for d, i in diff.added],
                "removed": [((d, i), (f"{d}:{i}",)) for d, i in diff.removed],
                "modified": [((d, i), (f"{d}:{i}", ", ".join(fields))) for (d, i), fields in diff.modified],
                "impacted": [((d, i), (f"{d}:{i}",)) for d, i in diff.impacted]}
        if self.result.view is not None:      # vue active : éléments présents limités à la vue
            index = self.result.graph.index
            for key in ("added", "modified", "impacted"):
                rows[key] = [(e, v) for e, v in rows[key] if e[1] in index.get(e[0], {})]
        self.diff_key = {}
        for key, tree in self.diff_trees.items():
            tree.clear()
            for element, values in rows[key]:
                self.diff_key[(key, tree.tree.insert("", "end", values=values))] = element
        self.diff = diff
        return True

    def diff_rows(self, key: str) -> list[tuple]:
        return self.diff_trees[key].rows()
