"""Onglet Graphe des documents (SDD_REQTRACK_FR_0610_a).

Dessine ``core.overview.graph_layout`` : un nœud par document, une flèche par lien (de l'aval
vers l'amont, avec sa nature et son taux de couverture), une flèche en pointillés par document
modificateur. Un clic sur un nœud ouvre ses éléments, sur une flèche la matrice du lien ; un
glisser déplace un nœud, dont la position est mémorisée par projet dans les préférences.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core.overview import (INK, INK_SECONDARY, NODE_FILLS, GraphEdge, GraphLayout, edge_points,
                             graph_layout)
from ..i18n import tr
from .base import Tab
from .widgets import PAD, link_scroll

DRAG_THRESHOLD = 4


class GraphTab(Tab):
    key = "graph"
    title_key = "gui.tab.graph"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        ttk.Label(bar, text=tr("gui.graph.help"), foreground="#555").pack(side="left")
        ttk.Button(bar, text=tr("gui.graph.auto_layout"), command=self.auto_layout).pack(side="right")
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="white", highlightthickness=0)
        ys = ttk.Scrollbar(frame, orient="vertical")
        xs = ttk.Scrollbar(frame, orient="horizontal")
        link_scroll(self.canvas, ys, xs)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.layout = GraphLayout()
        self._drag: dict | None = None
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    # ------------------------------------------------------------------ positions mémorisées
    def project_key(self) -> str:
        path = getattr(self.app, "project_path", None)
        return str(path.resolve()) if path else ""

    def positions(self) -> dict:
        return self.app.prefs.graph_positions.get(self.project_key(), {})

    def remember(self, alias: str, x: float, y: float) -> None:
        self.app.prefs.graph_positions.setdefault(self.project_key(), {})[alias] = [round(x, 1), round(y, 1)]
        self.app.save_preferences()

    def auto_layout(self) -> None:
        """Oublie les positions déplacées du projet et redessine la disposition calculée."""
        if self.app.prefs.graph_positions.pop(self.project_key(), None) is not None:
            self.app.save_preferences()
        self.draw()

    # ------------------------------------------------------------------ dessin
    def set_project(self, project) -> None:
        self.draw()

    def project_edited(self) -> None:
        self.draw()

    def refresh(self, result) -> None:
        super().refresh(result)
        self.draw()

    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        project = self.result.project if self.result is not None else self.project
        if project is None:
            return
        self.layout = graph_layout(project, self.result, self.positions())
        for i, edge in enumerate(self.layout.edges):
            self._draw_edge(i, edge)
        for node in self.layout.nodes.values():
            tag = f"node:{node.alias}"
            fill = NODE_FILLS.get(node.state, NODE_FILLS["none"])
            dash = (5, 3) if node.modifies else ()
            c.create_rectangle(node.x, node.y, node.x + node.width, node.y + node.height, fill=fill,
                               outline=INK_SECONDARY, width=1.2, dash=dash, tags=("node", tag))
            alias, kind, details = node.lines()
            cx = node.x + node.width / 2
            c.create_text(cx, node.y + 14, text=alias, fill=INK, font="TkHeadingFont", tags=("node", tag, "alias"))
            c.create_text(cx, node.y + 31, text=kind, fill=INK_SECONDARY, tags=("node", tag))
            if details:
                c.create_text(cx, node.y + 47, text=details, fill=INK, tags=("node", tag, "details"))
        self._scrollregion()

    def _draw_edge(self, index: int, edge: GraphEdge) -> None:
        c = self.canvas
        tag = f"edge:{index}"
        x1, y1, x2, y2 = edge_points(self.layout, edge)
        dash = (6, 4) if edge.dashed else ()
        c.create_line(x1, y1, x2, y2, arrow="last", fill=INK_SECONDARY, width=1.5, dash=dash,
                      tags=("edge", tag, f"from:{edge.downstream}", f"to:{edge.upstream}"))
        text = c.create_text((x1 + x2) / 2 + 4, (y1 + y2) / 2, text=edge.label, anchor="w", fill=INK_SECONDARY,
                             tags=("edge", tag, "edge_label", f"from:{edge.downstream}", f"to:{edge.upstream}"))
        box = c.bbox(text)
        if box:
            back = c.create_rectangle(box[0] - 2, box[1], box[2] + 2, box[3], fill="white", outline="",
                                      tags=("edge", tag, f"from:{edge.downstream}", f"to:{edge.upstream}"))
            c.tag_lower(back, text)

    def _redraw_edges(self, alias: str) -> None:
        """Redessine les flèches d'un nœud déplacé (sous les nœuds)."""
        c = self.canvas
        for i, edge in enumerate(self.layout.edges):
            if alias in (edge.downstream, edge.upstream):
                c.delete(f"edge:{i}")
                self._draw_edge(i, edge)
        c.tag_lower("edge", "node")

    def _scrollregion(self) -> None:
        bbox = self.canvas.bbox("all")
        if bbox:
            self.canvas.configure(scrollregion=(0, 0, bbox[2] + 24, bbox[3] + 24))

    # ------------------------------------------------------------------ interactions
    def _point(self, event) -> tuple[float, float]:
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def _on_press(self, event) -> None:
        x, y = self._point(event)
        alias = self.layout.node_at(x, y)
        self._drag = {"alias": alias, "x": x, "y": y, "moved": False} if alias else {"alias": None, "x": x, "y": y}

    def _on_drag(self, event) -> None:
        if not self._drag or not self._drag.get("alias"):
            return
        x, y = self._point(event)
        dx, dy = x - self._drag["x"], y - self._drag["y"]
        if not self._drag["moved"] and abs(dx) + abs(dy) < DRAG_THRESHOLD:
            return
        self.move_node(self._drag["alias"], dx, dy)
        self._drag.update(x=x, y=y, moved=True)

    def _on_release(self, event) -> None:
        drag, self._drag = self._drag, None
        if not drag:
            return
        if drag.get("alias"):
            if drag.get("moved"):
                node = self.layout.nodes[drag["alias"]]
                self.remember(node.alias, node.x, node.y)
                self._scrollregion()
            else:
                self.click_node(drag["alias"])
            return
        edge = self.layout.edge_at(*self._point(event))
        if edge is not None:
            self.click_edge(edge)

    def move_node(self, alias: str, dx: float, dy: float) -> None:
        node = self.layout.nodes[alias]
        node.x, node.y = max(node.x + dx, 0), max(node.y + dy, 0)
        items = self.canvas.find_withtag(f"node:{alias}")
        if items:                               # le rectangle est le premier objet du nœud
            x0, y0 = self.canvas.coords(items[0])[:2]
            self.canvas.move(f"node:{alias}", node.x - x0, node.y - y0)
        self._redraw_edges(alias)

    def click_node(self, alias: str) -> None:
        """Éléments du document (ceux du document modifié pour un modificateur)."""
        node = self.layout.nodes.get(alias)
        self.app.show_document(node.modifies if node is not None and node.modifies else alias)

    def click_edge(self, edge: GraphEdge) -> None:
        """Matrice du lien ; pour un modificateur, éléments du document modifié."""
        if edge.dashed:
            self.app.show_document(edge.upstream)
        else:
            self.app.show_matrix(edge.link)
