"""Onglet Cycle en V (SDD_REQTRACK_FR_0500_a).

Niveau d'un document d'exigences = longueur du plus long chemin de liens « couvre » vers une
racine ; les documents d'exigences descendent la branche gauche, les documents de test sont à
droite à la hauteur du niveau qu'ils vérifient, les rapports de résultats à leur droite.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from ..core.model import Derivation
from ..core.vv import Verdict, VStatus
from ..i18n import tr
from .base import Tab
from .widgets import DERIVED_COLOR, PAD

BOX_W, BOX_H = 190, 100
DX, DY = 108, 136
GAP, MARGIN = 16, 24
FILLS = {"ok": "#c8e6c9", "warn": "#fff3c4", "ko": "#ffcdd2", "none": "#eeeeee"}


@dataclass
class Box:
    alias: str
    x: float
    y: float
    side: str               # left | right | result | other
    level: int

    @property
    def center(self) -> tuple[float, float]:
        return self.x + BOX_W / 2, self.y + BOX_H / 2

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x <= self.x + BOX_W and self.y <= y <= self.y + BOX_H


def _role(project, alias: str) -> str | None:
    doc = project.document(alias)
    dt = project.doc_types.get(doc.type) if doc else None
    return dt.role if dt else None


def compute_levels(project) -> dict[str, int]:
    """Niveau de chaque document placé dans le V (absent : document hors V)."""
    roles = {d.alias: _role(project, d.alias) for d in project.documents}
    ups: dict[str, list[str]] = {}
    for link in project.links:
        if link.kind == "couvre" and roles.get(link.downstream) == roles.get(link.upstream) == "exigence":
            ups.setdefault(link.downstream, []).append(link.upstream)
    memo: dict[str, int] = {}

    def req_level(alias: str, visiting: frozenset = frozenset()) -> int:
        if alias in memo:
            return memo[alias]
        parents = [u for u in ups.get(alias, []) if u not in visiting]
        value = 1 + max(req_level(u, visiting | {alias}) for u in parents) if parents else 0
        memo[alias] = value
        return value

    levels = {a: req_level(a) for a, r in roles.items() if r == "exigence"}
    for role, kind, wanted in (("test", "vérifie", "exigence"), ("résultat", "résultat", "test")):
        for link in project.links:
            if (link.kind == kind and roles.get(link.downstream) == role and roles.get(link.upstream) == wanted
                    and link.upstream in levels):
                levels[link.downstream] = max(levels.get(link.downstream, -1), levels[link.upstream])
    for doc in project.documents:          # document modificateur : au niveau du document modifié
        if doc.modifies and doc.modifies in levels:
            levels[doc.alias] = levels[doc.modifies]
    return levels


def layout(project) -> dict[str, Box]:
    """Position des boîtes (coordonnées du canevas)."""
    levels = compute_levels(project)
    roles = {d.alias: _role(project, d.alias) for d in project.documents}
    req_levels = [lvl for a, lvl in levels.items() if roles[a] == "exigence"]
    bottom = max(req_levels, default=0)
    boxes: dict[str, Box] = {}
    used: dict[tuple[str, int], int] = {}
    tests_of: dict[str, str] = {}
    for link in project.links:
        if link.kind == "résultat" and roles.get(link.downstream) == "résultat":
            tests_of.setdefault(link.downstream, link.upstream)
    for doc in project.documents:
        if doc.modifies:
            tests_of[doc.alias] = doc.modifies
    for doc in project.documents:
        alias, role = doc.alias, roles.get(doc.alias)
        if alias not in levels or role not in ("exigence", "test") or doc.modifies:
            continue
        lvl = levels[alias]
        side = "left" if role == "exigence" else "right"
        n = used.get((side, lvl), 0)
        used[(side, lvl)] = n + 1
        y = MARGIN + lvl * DY
        if side == "left":
            x = MARGIN + lvl * DX - n * (BOX_W + GAP)
        else:
            x = MARGIN + bottom * DX + BOX_W + 2 * GAP + (bottom - lvl) * DX + n * (BOX_W + GAP)
        boxes[alias] = Box(alias, x, y, side, lvl)
    for doc in project.documents:
        alias = doc.alias
        if alias in boxes or alias not in levels or tests_of.get(alias) not in boxes:
            continue
        test = boxes[tests_of[alias]]
        n = used.get(("result", test.alias), 0)
        used[("result", test.alias)] = n + 1
        boxes[alias] = Box(alias, test.x + (n + 1) * (BOX_W + GAP), test.y, "result", test.level)
    others = [d.alias for d in project.documents if d.alias not in boxes]
    base_y = MARGIN + (bottom + 1) * DY + GAP
    for i, alias in enumerate(others):
        boxes[alias] = Box(alias, MARGIN + i * (BOX_W + GAP), base_y, "other", -1)
    if boxes:
        shift = MARGIN - min(b.x for b in boxes.values())
        for b in boxes.values():
            b.x += shift
    return boxes


def _percent(part: int, total: int) -> float | None:
    return None if total == 0 else round(100.0 * part / total, 1)


def box_stats(result, alias: str) -> dict:
    """Chiffres affichés dans la boîte d'un document."""
    g, vv = result.graph, result.vv
    elements = g.document_elements(alias)
    role = g.role(alias)
    cov = g.doc_coverage(alias)
    stats = {"alias": alias, "role": role, "elements": len(elements),
             "coverage": cov.percent if cov is not None else None, "verified": None,
             "justified": 0, "unjustified": 0, "verdicts": None, "modifies": g.modifier_targets.get(alias)}
    if role == "résultat":
        verdicts = {v: 0 for v in Verdict}
        for e in elements:
            verdict = vv.result_verdict.get(e.key)
            if verdict is not None:
                verdicts[verdict] += 1
        stats["verdicts"] = {v.value: n for v, n in verdicts.items()}
        stats["color"] = ("none" if not elements else "ko" if verdicts[Verdict.FAILED] else
                          "warn" if verdicts[Verdict.NOT_RUN] else "ok")
        return stats
    if role == "exigence":
        ok = sum(1 for e in elements if vv.req_status.get(e.key) == VStatus.VERIFIED)
        stats["verified"] = _percent(ok, len(elements))
    elif role == "test":
        ok = sum(1 for e in elements if vv.test_status.get(e.key) == Verdict.PASSED)
        stats["verified"] = _percent(ok, len(elements))
    counts = g.derivation_counts.get(alias, {})
    stats["justified"] = counts.get(Derivation.DERIVED_JUSTIFIED, 0)
    stats["unjustified"] = counts.get(Derivation.DERIVED_UNJUSTIFIED, 0) + counts.get(Derivation.DERIVED_UNDECLARED, 0)
    rates = [r for r in (stats["coverage"], stats["verified"]) if r is not None]
    worst = min(rates) if rates else None
    stats["color"] = "none" if worst is None else "ok" if worst >= 100 else "warn" if worst >= 80 else "ko"
    return stats


def border_point(box: Box, tx: float, ty: float) -> tuple[float, float]:
    """Intersection du segment centre → (tx, ty) avec le bord de la boîte."""
    cx, cy = box.center
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    scale = min((BOX_W / 2) / abs(dx) if dx else float("inf"), (BOX_H / 2) / abs(dy) if dy else float("inf"))
    return cx + dx * scale, cy + dy * scale


class VCycleTab(Tab):
    key = "vcycle"
    title_key = "gui.tab.vcycle"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        ttk.Label(self, text=tr("gui.vcycle.help"), foreground="#555").pack(fill="x", pady=(0, PAD))
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="white", highlightthickness=0)
        ys = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.canvas.bind("<Button-1>", self._on_click)
        self.boxes: dict[str, Box] = {}
        self.stats: dict[str, dict] = {}

    def refresh(self, result) -> None:
        super().refresh(result)
        self.draw()

    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        project = self.result.project if self.result is not None else self.project
        self.boxes = layout(project)
        self.stats = {a: box_stats(self.result, a) for a in self.boxes} if self.result is not None else {}
        for link in project.links:
            down, up = self.boxes.get(link.downstream), self.boxes.get(link.upstream)
            if down is None or up is None:
                continue
            x1, y1 = border_point(down, *up.center)
            x2, y2 = border_point(up, *down.center)
            dash = () if link.kind == "couvre" else (4, 3)
            c.create_line(x1, y1, x2, y2, arrow="last", fill="#546e7a", width=1.5, dash=dash, tags=("link",))
        for doc in project.documents:          # document modificateur → document modifié (pointillés fins)
            down, up = self.boxes.get(doc.alias), self.boxes.get(doc.modifies) if doc.modifies else None
            if down is None or up is None:
                continue
            x1, y1 = border_point(down, *up.center)
            x2, y2 = border_point(up, *down.center)
            c.create_line(x1, y1, x2, y2, arrow="last", fill="#6a1b9a", width=1.5, dash=(2, 2), tags=("modifier",))
        for alias, box in self.boxes.items():
            self._draw_box(box, self.stats.get(alias))
        bbox = c.bbox("all")
        if bbox:
            c.configure(scrollregion=(0, 0, bbox[2] + MARGIN, bbox[3] + MARGIN))

    def _draw_box(self, box: Box, stats: dict | None) -> None:
        c = self.canvas
        tag = f"box:{box.alias}"
        fill = FILLS[stats["color"]] if stats else FILLS["none"]
        c.create_rectangle(box.x, box.y, box.x + BOX_W, box.y + BOX_H, fill=fill, outline="#455a64", width=1.5,
                           tags=("box", tag))
        x, y = box.x + 8, box.y + 6
        title = box.alias if stats is None else f"{box.alias} ({stats['elements']})"
        if stats is not None and stats.get("modifies"):
            title = tr("gui.vcycle.modifier", alias=box.alias, target=stats["modifies"], count=stats["elements"])
        c.create_text(x, y, text=title, anchor="nw", font="TkHeadingFont", tags=("box", tag))
        if stats is None:
            return
        fmt = lambda v: "—" if v is None else f"{v:.0f} %"     # noqa: E731
        if stats["verdicts"] is not None:
            v = stats["verdicts"]
            lines = [tr("gui.vcycle.verdicts", ok=v["PASSED"], ko=v["FAILED"], ne=v["NOT_RUN"],
                        na=v["NOT_APPLICABLE"])]
        else:
            verified_key = "gui.vcycle.passed" if stats["role"] == "test" else "gui.vcycle.verified"
            lines = [tr("gui.vcycle.coverage", value=fmt(stats["coverage"]))]
            if stats["verified"] is not None:
                lines.append(tr(verified_key, value=fmt(stats["verified"])))
        c.create_text(x, y + 22, text="\n".join(lines), anchor="nw", width=BOX_W - 16, tags=("box", tag))
        if stats["justified"] or stats["unjustified"]:
            c.create_text(x, y + 58, text=tr("gui.vcycle.derived", justified=stats["justified"],
                                             unjustified=stats["unjustified"]),
                          anchor="nw", width=BOX_W - 16, fill=DERIVED_COLOR, tags=("box", tag, "derived"))

    def box_at(self, x: float, y: float) -> str | None:
        return next((a for a, b in self.boxes.items() if b.contains(x, y)), None)

    def _on_click(self, event) -> None:
        alias = self.box_at(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        if alias is not None:
            self.click(alias)

    def click(self, alias: str) -> None:
        self.app.show_document(alias)
