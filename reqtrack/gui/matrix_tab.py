"""Onglet Matrice (SDD_REQTRACK_FR_0490_a).

Matrice éléments amont (lignes) × éléments aval (colonnes) d'un lien sur un ``tk.Canvas`` :
seules les cellules visibles sont dessinées (virtualisation recalculée au défilement et au
redimensionnement) ; les en-têtes sont redessinés au bord de la vue, donc figés.
"""
from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk

from ..core.model import Element
from ..i18n import tr
from .base import Tab
from .widgets import PAD, copy_text, link_scroll, notify_status

CELL = 18
ROW_HEADER = 260
COL_HEADER = 170
GRID = "#d0d0d0"
HEADER_BG = "#eeeeee"
MARK = "#1565c0"


def visible_range(offset: float, size: float, cell: float, count: int) -> tuple[int, int]:
    """Indices ``[premier, dernier)`` des cellules de taille ``cell`` visibles dans
    ``[offset, offset + size)``, bornés par ``count``."""
    if count <= 0 or size <= 0 or cell <= 0:
        return 0, 0
    first = min(count, max(0, int(offset // cell)))
    last = min(count, max(0, int(math.ceil((offset + size) / cell))))
    return first, max(first, last)


@dataclass
class MatrixModel:
    rows: list[Element] = field(default_factory=list)       # éléments amont
    cols: list[Element] = field(default_factory=list)       # éléments aval
    marks: dict[int, set[int]] = field(default_factory=dict)  # ligne → colonnes marquées

    def has(self, row: int, col: int) -> bool:
        return col in self.marks.get(row, ())


def matrix_model(result, label: str) -> MatrixModel:
    link = result.coverage[label].link
    g = result.graph
    rows, cols = g.elements(link.upstream), g.elements(link.downstream)
    col_index = {e.key: i for i, e in enumerate(cols)}
    marks: dict[int, set[int]] = {}
    for r, up in enumerate(rows):
        hits = {col_index[e.down.key] for e in g.down_edges.get(up.key, [])
                if e.kind == link.kind and e.down.key in col_index}
        if hits:
            marks[r] = hits
    return MatrixModel(rows, cols, marks)


class MatrixTab(Tab):
    key = "matrix"
    title_key = "gui.tab.matrix"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        ttk.Label(bar, text=tr("gui.matrix.link")).pack(side="left")
        self.link_var = tk.StringVar(self)
        self.link_box = ttk.Combobox(bar, textvariable=self.link_var, state="readonly", width=40)
        self.link_box.pack(side="left", padx=PAD)
        self.link_box.bind("<<ComboboxSelected>>", lambda _e: self.show_link(self.link_var.get()))
        self.info = ttk.Label(bar, foreground="#555")
        self.info.pack(side="left", padx=PAD)
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="white", highlightthickness=0)
        ys = ttk.Scrollbar(frame, orient="vertical", command=self._yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self._xview)
        link_scroll(self.canvas, ys, xs, commands=False)       # défilement virtualisé : rappels propres
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.canvas.bind("<Configure>", lambda _e: self.redraw())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda _e: self.hide_tip())
        self.canvas.bind("<Double-1>", self._on_double)
        self.canvas.bind("<Button-3>", self._context_menu)
        self.menu = tk.Menu(self, tearoff=False)
        for seq, delta in (("<Button-4>", -3), ("<Button-5>", 3)):
            self.canvas.bind(seq, lambda _e, d=delta: self._yview("scroll", d, "units"))
        self.canvas.bind("<MouseWheel>", lambda e: self._yview("scroll", -1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self._xview("scroll", -1 if e.delta > 0 else 1, "units"))
        self.model = MatrixModel()
        self.drawn: tuple[int, int, int, int] = (0, 0, 0, 0)
        self.tip_text = ""

    # ------------------------------------------------------------------ données
    def refresh(self, result) -> None:
        super().refresh(result)
        labels = list(result.coverage) if result is not None else []
        self.link_box.configure(values=labels)
        current = self.link_var.get()
        self.show_link(current if current in labels else (labels[0] if labels else ""))

    def show_link(self, label: str) -> None:
        self.link_var.set(label)
        if self.result is None or not label:
            self.model = MatrixModel()
        else:
            self.model = matrix_model(self.result, label)
        n_marks = sum(len(v) for v in self.model.marks.values())
        self.info.configure(text=tr("gui.matrix.info", rows=len(self.model.rows), cols=len(self.model.cols),
                                    marks=n_marks))
        width = ROW_HEADER + len(self.model.cols) * CELL
        height = COL_HEADER + len(self.model.rows) * CELL
        self.canvas.configure(scrollregion=(0, 0, width, height))
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.redraw()

    # ------------------------------------------------------------------ défilement
    def _xview(self, *args) -> None:
        self.canvas.xview(*args)
        self.redraw()

    def _yview(self, *args) -> None:
        self.canvas.yview(*args)
        self.redraw()

    def scroll_to(self, row: int = 0, col: int = 0) -> None:
        """Place la cellule (row, col) en haut à gauche de la zone visible."""
        width = ROW_HEADER + len(self.model.cols) * CELL
        height = COL_HEADER + len(self.model.rows) * CELL
        self.canvas.xview_moveto(col * CELL / width if width else 0)
        self.canvas.yview_moveto(row * CELL / height if height else 0)
        self.redraw()

    # ------------------------------------------------------------------ dessin
    @property
    def drawn_cells(self) -> int:
        r0, r1, c0, c1 = self.drawn
        return (r1 - r0) * (c1 - c0)

    def redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        x0, y0 = c.canvasx(0), c.canvasy(0)
        w, h = max(c.winfo_width(), 1), max(c.winfo_height(), 1)
        m = self.model
        r0, r1 = visible_range(y0, h - COL_HEADER, CELL, len(m.rows))
        c0, c1 = visible_range(x0, w - ROW_HEADER, CELL, len(m.cols))
        self.drawn = (r0, r1, c0, c1)
        right = ROW_HEADER + c1 * CELL
        bottom = COL_HEADER + r1 * CELL
        for r in range(r0, r1 + 1):
            y = COL_HEADER + r * CELL
            c.create_line(ROW_HEADER + c0 * CELL, y, right, y, fill=GRID)
        for col in range(c0, c1 + 1):
            x = ROW_HEADER + col * CELL
            c.create_line(x, COL_HEADER + r0 * CELL, x, bottom, fill=GRID)
        for r in range(r0, r1):
            for col in m.marks.get(r, ()):
                if c0 <= col < c1:
                    c.create_text(ROW_HEADER + col * CELL + CELL / 2, COL_HEADER + r * CELL + CELL / 2,
                                  text="✕", fill=MARK, tags=("mark",))
        # en-têtes figés : dessinés au bord de la vue courante
        c.create_rectangle(x0, y0 + COL_HEADER, x0 + ROW_HEADER, y0 + h, fill=HEADER_BG, outline="")
        for r in range(r0, r1):
            e = m.rows[r]
            c.create_text(x0 + 4, COL_HEADER + r * CELL + CELL / 2, text=f"{e.id}", anchor="w",
                          font="TkSmallCaptionFont", tags=("rowhead",))
        c.create_rectangle(x0 + ROW_HEADER, y0, x0 + w, y0 + COL_HEADER, fill=HEADER_BG, outline="")
        for col in range(c0, c1):
            e = m.cols[col]
            c.create_text(ROW_HEADER + col * CELL + CELL / 2, y0 + COL_HEADER - 4, text=e.id, angle=90,
                          anchor="w", font="TkSmallCaptionFont", tags=("colhead",))
        c.create_rectangle(x0, y0, x0 + ROW_HEADER, y0 + COL_HEADER, fill="#dddddd", outline=GRID)
        label = self.link_var.get()
        if label:
            down, _, up = label.partition(">")
            c.create_text(x0 + 8, y0 + COL_HEADER - 8, text=f"{up} ↓  /  {down} →", anchor="sw",
                          font="TkHeadingFont")

    # ------------------------------------------------------------------ infobulle et clics
    def cell_at(self, x: int, y: int) -> tuple[int, int] | None:
        """Cellule sous le point (coordonnées de la fenêtre), None sur les en-têtes."""
        if x < ROW_HEADER or y < COL_HEADER:
            return None
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        row, col = int((cy - COL_HEADER) // CELL), int((cx - ROW_HEADER) // CELL)
        if 0 <= row < len(self.model.rows) and 0 <= col < len(self.model.cols):
            return row, col
        return None

    def tooltip(self, row: int, col: int) -> str:
        up, down = self.model.rows[row], self.model.cols[col]
        state = tr("gui.matrix.linked") if self.model.has(row, col) else tr("gui.matrix.not_linked")
        return f"{up.doc}:{up.id} ← {down.doc}:{down.id} — {state}\n{up.title}\n{down.title}"

    def _on_motion(self, event) -> None:
        cell = self.cell_at(event.x, event.y)
        if cell is None:
            self.hide_tip()
            return
        self.show_tip(event.x, event.y, self.tooltip(*cell))

    def show_tip(self, x: int, y: int, text: str) -> None:
        c = self.canvas
        c.delete("tip")
        self.tip_text = text
        cx, cy = c.canvasx(x) + 14, c.canvasy(y) + 14
        item = c.create_text(cx + 4, cy + 2, text=text, anchor="nw", tags=("tip",))
        bbox = c.bbox(item)
        rect = c.create_rectangle(bbox[0] - 4, bbox[1] - 2, bbox[2] + 4, bbox[3] + 2, fill="#ffffe0",
                                  outline="#999", tags=("tip",))
        c.tag_lower(rect, item)

    def hide_tip(self) -> None:
        self.canvas.delete("tip")
        self.tip_text = ""

    def ids_at(self, x: int, y: int) -> tuple[str | None, str | None]:
        """(identifiant amont, identifiant aval) sous le point : les deux sur une cellule, un seul sur
        l'en-tête d'une ligne ou d'une colonne, aucun ailleurs."""
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        row = int((cy - COL_HEADER) // CELL) if y >= COL_HEADER else None
        col = int((cx - ROW_HEADER) // CELL) if x >= ROW_HEADER else None
        up = self.model.rows[row].id if row is not None and 0 <= row < len(self.model.rows) else None
        down = self.model.cols[col].id if col is not None and 0 <= col < len(self.model.cols) else None
        if (row is not None and up is None) or (col is not None and down is None):
            return None, None                                  # au-delà de la dernière ligne ou colonne
        return up, down

    def copy_ids(self, ids) -> list[str]:
        """Copie des identifiants dans le presse-papiers, un par ligne."""
        ids = [i for i in ids if i]
        if ids:
            copy_text(self.canvas, "\n".join(ids))
            notify_status(self, tr("gui.copy.done_one", id=ids[0]) if len(ids) == 1
                          else tr("gui.copy.done_many", n=len(ids)))
        return ids

    def menu_entries(self, x: int, y: int) -> list[tuple[str, list[str]]]:
        """Articles du menu contextuel au point : (libellé, identifiants copiés)."""
        up, down = self.ids_at(x, y)
        entries = []
        if up:
            entries.append((tr("gui.matrix.copy_up", id=up), [up]))
        if down:
            entries.append((tr("gui.matrix.copy_down", id=down), [down]))
        if up and down:
            entries.append((tr("gui.matrix.copy_both"), [up, down]))
        return entries

    def _context_menu(self, event) -> None:
        entries = self.menu_entries(event.x, event.y)
        if not entries:
            return
        self.menu.delete(0, "end")
        for label, ids in entries:
            self.menu.add_command(label=label, command=lambda i=ids: self.copy_ids(i))
        self.menu.tk_popup(event.x_root, event.y_root)

    def _on_double(self, event) -> None:
        cell = self.cell_at(event.x, event.y)
        if cell is not None:
            row, col = cell
            target = self.model.cols[col] if self.model.has(row, col) else self.model.rows[row]
            self.app.select_element(target.key)
