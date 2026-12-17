"""Onglet Tableau de bord (SDD_REQTRACK_FR_0610_a).

Vue rapide du projet analysé, dessinée sur un canevas d'après ``core.overview.dashboard_data`` :
indicateurs, couverture par lien, statuts de vérification par document d'exigences, résultats
des documents modificateurs, anomalies par sévérité et documents en cours de révision. Chaque
zone est cliquable et ouvre la vue détaillée correspondante.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk

from ..core.model import Derivation
from ..core.overview import (HAIRLINE, INK, INK_SECONDARY, SERIES_COLOR, STATUS_COLORS, VSTATUS_COLORS,
                             VSTATUS_ORDER, Dashboard, dashboard_data)
from ..i18n import tr
from .base import Tab
from .widgets import Debouncer, link_scroll

MARGIN, GAP = 20, 16
TILE_H, BAR_H, ROW_H = 90, 14, 30
LABEL_MIN, VALUE_W = 120, 170
SEVERITY_COLORS = {"error": STATUS_COLORS["ko"], "warning": STATUS_COLORS["warn"], "info": SERIES_COLOR}


@dataclass(frozen=True)
class Zone:
    """Zone cliquable : rectangle, action et argument."""

    x1: float
    y1: float
    x2: float
    y2: float
    action: str
    arg: str = ""

    def contains(self, x: float, y: float) -> bool:
        return self.x1 <= x <= self.x2 and self.y1 <= y <= self.y2


class DashboardTab(Tab):
    key = "dashboard"
    title_key = "gui.tab.dashboard"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="white", highlightthickness=0)
        ys = ttk.Scrollbar(frame, orient="vertical")
        link_scroll(self.canvas, ys)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        base = tkfont.nametofont("TkDefaultFont").actual()
        self.font_big = tkfont.Font(self, family=base["family"], size=20, weight="bold")
        self.font_head = tkfont.Font(self, family=base["family"], size=max(int(base["size"]) + 1, 11), weight="bold")
        self.font_small = tkfont.Font(self, family=base["family"], size=max(int(base["size"]) - 1, 8))
        self.data: Dashboard | None = None
        self.zones: list[Zone] = []
        self.label_w = LABEL_MIN
        self._width = 0
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.resize = Debouncer(self, 150, self._on_resize)
        self.canvas.bind("<Configure>", self._on_configure)

    # ------------------------------------------------------------------ données
    def refresh(self, result) -> None:
        super().refresh(result)
        self.data = dashboard_data(result) if result is not None else None
        self.draw()

    def _on_configure(self, _event=None) -> None:
        # Premier affichage : le dessin fait avant que le canevas ait sa taille (largeur 1, dessin à la
        # largeur minimale) est refait aussitôt ; ensuite, les redimensionnements sont regroupés.
        if self._width <= 1 and self.canvas.winfo_width() > 1:
            self.resize.cancel()
            self.draw()
        else:
            self.resize.trigger()

    def _on_resize(self) -> None:
        if abs(self.canvas.winfo_width() - self._width) > 40:
            self.draw()

    # ------------------------------------------------------------------ dessin
    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        self.zones = []
        self._width = c.winfo_width()
        width = max(self._width - 2 * MARGIN, 760)
        if self.data is None:
            c.create_text(MARGIN, MARGIN, anchor="nw", text=tr("gui.dashboard.need_analysis"), fill=INK_SECONDARY,
                          font=self.font_head, tags=("message",))
            c.configure(scrollregion=(0, 0, width, 200))
            return
        d = self.data
        labels = [f"{l.downstream} → {l.upstream} ({l.kind})" for l in d.links] + [v.alias for v in d.vv] + \
            [f"{m.alias} → {m.target}" for m in d.modifiers] + [self._conformity_label(s) for s in d.conformity]
        default = tkfont.nametofont("TkDefaultFont")
        self.label_w = max([LABEL_MIN] + [default.measure(s) + 16 for s in labels])
        y = MARGIN
        started = d.started.strftime("%Y-%m-%d %H:%M") if d.started else "—"
        c.create_text(MARGIN, y, anchor="nw", fill=INK, font=self.font_head, tags=("header",),
                      text=tr("gui.dashboard.header", project=d.project, version=d.version, date=started,
                              duration=f"{d.duration:.2f}") + (tr("gui.dashboard.view", name=d.view) if d.view else ""))
        y += 34
        y = self._tiles(y, width)
        y = self._section(y, tr("gui.dashboard.coverage"))
        for link in d.links:
            y = self._bar_row(y, width, f"{link.downstream} → {link.upstream} ({link.kind})", link.covered, link.total,
                              "link", link.label)
        if d.vv:
            y = self._section(y, tr("gui.dashboard.vv"))
            y = self._vv_legend(y)
            for doc in d.vv:
                y = self._stacked_row(y, width, doc.alias, doc.counts, doc.total)
        if d.modifiers:
            y = self._section(y, tr("gui.dashboard.modifiers"))
            for m in d.modifiers:
                y = self._bar_row(y, width, f"{m.alias} → {m.target}", m.completed, m.total, "document", m.target,
                                  value=tr("gui.dashboard.completed", done=m.completed, total=m.total))
        if d.conformity:
            y = self._section(y, tr("gui.dashboard.conformity"))
            for s in d.conformity:
                rate = "—" if s.rate is None else f"{s.rate:.0f} %"
                y = self._bar_row(y, width, self._conformity_label(s), s.compliant, s.applicable, "conformity",
                                  s.alias, value=tr("gui.dashboard.conformity_value", done=s.compliant,
                                                    total=s.applicable, rate=rate, best=s.best))
        y = self._section(y, tr("gui.dashboard.issues"))
        x = MARGIN
        for sev in ("error", "warning", "info"):
            n = d.issues.get(sev, 0)
            label = tr(f"gui.dashboard.severity.{sev}", n=n)
            c.create_rectangle(x, y + 4, x + 12, y + 16, fill=SEVERITY_COLORS[sev], outline="", tags=("severity",))
            item = c.create_text(x + 18, y + 10, anchor="w", text=label, fill=INK, tags=("severity", f"sev:{sev}"))
            x2 = c.bbox(item)[2]
            self._zone(x - 4, y, x2 + 4, y + 20, "issues", sev)
            x = x2 + 32
        y += ROW_H + 4
        y = self._section(y, tr("gui.dashboard.revised"))
        if not d.revised:
            c.create_text(MARGIN, y, anchor="nw", text=tr("gui.dashboard.no_revision"), fill=INK_SECONDARY,
                          tags=("revised",))
            y += ROW_H
        for doc in d.revised:
            text = tr("gui.dashboard.revised_doc", alias=doc.alias, count=doc.revisions,
                      authors=", ".join(doc.authors) or "?")
            item = c.create_text(MARGIN, y, anchor="nw", text="✎ " + text, fill=INK, tags=("revised", f"rev:{doc.alias}"))
            box = c.bbox(item)
            self._zone(box[0] - 4, box[1] - 2, box[2] + 4, box[3] + 2, "document", doc.alias)
            y += ROW_H - 6
        c.configure(scrollregion=(0, 0, width + 2 * MARGIN, y + MARGIN))

    @staticmethod
    def _conformity_label(s) -> str:
        return tr("gui.dashboard.conformity_label", alias=s.alias, gaps=s.gaps, missing=s.missing)

    def _zone(self, x1, y1, x2, y2, action: str, arg: str = "") -> None:
        self.zones.append(Zone(x1, y1, x2, y2, action, arg))

    def _section(self, y: float, title: str) -> float:
        y += GAP
        self.canvas.create_text(MARGIN, y, anchor="nw", text=title, fill=INK, font=self.font_head, tags=("section",))
        return y + 30

    def _tiles(self, y: float, width: float) -> float:
        d, c = self.data, self.canvas
        pct = lambda v: "—" if v is None else f"{v:.0f} %"     # noqa: E731
        tiles = [
            ("documents", str(d.documents), tr("gui.dashboard.tile.documents"), "project", ""),
            ("elements", str(d.elements), tr("gui.dashboard.tile.elements"), "elements", ""),
            ("coverage", pct(d.coverage_percent), tr("gui.dashboard.tile.coverage"), "coverage", ""),
            ("verified", pct(d.verified_percent), tr("gui.dashboard.tile.verified"), "vcycle", ""),
            ("issues", str(sum(d.issues.values())),
             tr("gui.dashboard.tile.issues", error=d.issues["error"], warning=d.issues["warning"]), "issues", ""),
            ("derived", str(d.derived_justified + d.derived_unjustified),
             tr("gui.dashboard.tile.derived", justified=d.derived_justified, unjustified=d.derived_unjustified),
             "derived", ""),
        ]
        n = len(tiles)
        tile_w = (width - (n - 1) * GAP) / n
        for i, (key, value, caption, action, arg) in enumerate(tiles):
            x = MARGIN + i * (tile_w + GAP)
            c.create_rectangle(x, y, x + tile_w, y + TILE_H, outline=HAIRLINE, fill="#f9f9f9", tags=("tile", f"tile:{key}"))
            c.create_text(x + 12, y + 10, anchor="nw", text=value, fill=INK, font=self.font_big,
                          tags=("tile", f"tile:{key}", f"value:{key}"))
            c.create_text(x + 12, y + 46, anchor="nw", text=caption, fill=INK_SECONDARY, font=self.font_small,
                          width=tile_w - 18, tags=("tile", f"tile:{key}"))
            self._zone(x, y, x + tile_w, y + TILE_H, action, arg)
        return y + TILE_H + 4

    def _bar_row(self, y: float, width: float, label: str, part: int, total: int, action: str, arg: str,
                 value: str | None = None) -> float:
        c = self.canvas
        pct = 100.0 if total == 0 else 100.0 * part / total
        track_x, track_w = MARGIN + self.label_w, width - self.label_w - VALUE_W
        c.create_text(MARGIN, y + BAR_H / 2, anchor="w", text=label, fill=INK, tags=("bar", f"label:{arg}"))
        c.create_rectangle(track_x, y, track_x + track_w, y + BAR_H, fill=HAIRLINE, outline="", tags=("bar",))
        if part:
            c.create_rectangle(track_x, y, track_x + track_w * pct / 100, y + BAR_H, fill=SERIES_COLOR, outline="",
                               tags=("bar", f"fill:{arg}"))
        c.create_text(track_x + track_w + 10, y + BAR_H / 2, anchor="w", fill=INK, tags=("bar", f"bar_value:{arg}"),
                      text=value or f"{part}/{total} · {pct:.0f} %")
        self._zone(MARGIN, y - 6, MARGIN + width, y + BAR_H + 6, action, arg)
        return y + ROW_H

    def _vv_legend(self, y: float) -> float:
        c, x = self.canvas, MARGIN
        for status in VSTATUS_ORDER:
            c.create_rectangle(x, y + 2, x + 12, y + 14, fill=VSTATUS_COLORS[status], outline="", tags=("legend",))
            item = c.create_text(x + 17, y + 8, anchor="w", text=status.label, fill=INK_SECONDARY, tags=("legend",))
            x = c.bbox(item)[2] + 20
        return y + 26

    def _stacked_row(self, y: float, width: float, alias: str, counts: dict, total: int) -> float:
        c = self.canvas
        track_x, track_w = MARGIN + self.label_w, width - self.label_w - VALUE_W
        c.create_text(MARGIN, y + BAR_H / 2, anchor="w", text=alias, fill=INK, tags=("vv", f"label:{alias}"))
        c.create_rectangle(track_x, y, track_x + track_w, y + BAR_H, fill=HAIRLINE, outline="", tags=("vv",))
        x = track_x
        for status in VSTATUS_ORDER:
            n = counts.get(status, 0)
            if not n or not total:
                continue
            w = track_w * n / total
            # écart de 2 px entre les segments (couleur du fond)
            c.create_rectangle(x, y, x + max(w - 2, 1), y + BAR_H, fill=VSTATUS_COLORS[status], outline="",
                               tags=("vv", f"seg:{alias}:{status.name}"))
            x += w
        verified = counts.get(VSTATUS_ORDER[0], 0)
        c.create_text(track_x + track_w + 10, y + BAR_H / 2, anchor="w", fill=INK, tags=("vv", f"vv_value:{alias}"),
                      text=tr("gui.dashboard.verified", done=verified, total=total))
        self._zone(MARGIN, y - 6, MARGIN + width, y + BAR_H + 6, "document", alias)
        return y + ROW_H

    # ------------------------------------------------------------------ interactions
    def zone_at(self, x: float, y: float) -> Zone | None:
        return next((z for z in self.zones if z.contains(x, y)), None)

    def _on_motion(self, event) -> None:
        zone = self.zone_at(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        cursor = "hand2" if zone is not None else ""
        if self.canvas.cget("cursor") != cursor:
            self.canvas.configure(cursor=cursor)

    def _on_click(self, event) -> None:
        zone = self.zone_at(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        if zone is not None:
            self.activate(zone.action, zone.arg)

    def activate(self, action: str, arg: str = "") -> None:
        """Ouvre la vue détaillée d'un indicateur."""
        app = self.app
        if action == "link":
            app.show_coverage(arg)
        elif action == "document":
            app.show_document(arg)
        elif action == "issues":
            app.show_issues(arg or None)
        elif action == "conformity":
            app.show_conformity(arg)
        elif action == "derived":
            unjustified = self.data is not None and self.data.derived_unjustified
            wanted = Derivation.DERIVED_UNJUSTIFIED if unjustified else Derivation.DERIVED_JUSTIFIED
            app.select_tab("elements")
            app.tab("elements").set_filter(derivation=wanted.value)
        else:
            app.select_tab(action)
