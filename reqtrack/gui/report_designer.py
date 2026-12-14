"""Concepteur graphique de rapport (SDD_REQTRACK_FR_0820_a).

Fenêtre en quatre zones : palette des blocs, structure du rapport en arbre, propriétés du bloc
choisi et aperçu (``ReportPreview``). Un bloc se place par double clic ou par glisser-déposer
(tiers haut d'une ligne : avant ; tiers bas : après ; milieu d'une boucle ou d'une condition :
dedans) ; la structure se réorganise de même. Les propriétés se règlent par des listes et des
champs ; « Insérer un champ » ne propose que les variables en portée. Chaque modification est
annulable (instantanés ``spec.to_dict()``) ; les blocs en erreur sont en rouge, avec une infobulle.

Toutes les opérations sont pilotables par programme : ``insert_node``, ``move_node``,
``remove_node``, ``wrap_node``, ``select``, ``set_props``, ``undo``, ``redo``, ``field_choices``,
``errors``, ``preview_text``, ``click_preview``, ``spec`` et ``save``.
"""
from __future__ import annotations

import copy
import re
import tempfile
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable

from .. import system
from ..core.model import LINK_KINDS, ROLES, SEVERITIES
from ..errors import ReqtrackError
from ..i18n import tr
from ..reports import RENDERERS, SECTION_BUILDERS, generate_report, spec_errors
from ..reports.builders import DERIVATION_NAMES, STATUS_NAMES, report_title
from ..reports.doc_template import create_template, effective_template, load_template, style_for
from ..reports.model import (CONDITION_OPS, COVERAGE_FILTERS, LOOP_SOURCES, NODE_TYPES, PAGE_SIZES,
                             PARAGRAPH_STYLES, STYLE_KEYS, TABLE_STYLES, TEMPLATE_NONE, TEMPLATE_PROJECT, Filters,
                             Node, PageLayout, ReportSpec)
from ..reports.template import (DEFAULT_FIELD, PREVIEW_LIMIT, SOURCES, error_paths, field_choices, field_label,
                                kind_fields, loop_var, node_at, project_attributes, scope_at, spec_from_sections,
                                template_errors)
from .project_tab import unique_name
from .report_preview import ReportPreview
from .report_wizard import format_attributes, parse_attributes
from .widgets import GREY, KO_COLOR, PAD, Debouncer, Dialogs, ParamForm, RegexField, install_tree_expand, \
    link_scroll, portable_path, split_list

HISTORY = 50
DELAY_MS = 300
DRAG_PX = 6
CONTAINERS = ("loop", "if", "section", "columns", "column")
ICONS = {"loop": "↻", "if": "◇", "section": "▭", "columns": "▥", "column": "▯", "heading": "H", "paragraph": "¶",
         "fields": "▤", "table": "▦", "element_text": "≡", "image": "▣", "page_break": "↧", "toc": "☰",
         "predefined": "◫"}
COLORS = {"loop": "#1f5fa8", "condition": "#8e44ad", "layout": "#8a4b08", "predefined": "#2e7d32"}
CATEGORIES = ("loop", "condition", "content", "layout", "predefined")
IMAGE_TYPES = (("Images", "*.png *.jpg *.jpeg *.gif *.bmp"), ("*", "*"))
TEMPLATE_TYPES = (("Word", "*.docx *.dotx"), ("*", "*"))
OUTPUT_TYPES = (("HTML, DOCX, XLSX", "*.html *.docx *.xlsx"), ("*", "*"))
_LAST = re.compile(r"(body|children|else)\[(\d+)\]$")


# --------------------------------------------------------------------------- chemins (fonctions pures)
def parent_of(path: str) -> tuple[str, int]:
    """Conteneur et rang d'un nœud : ``body[2]`` → ("", 2) ; ``body[0].children[1]`` → ("body[0]", 1) ;
    ``body[0].else[0]`` → ("body[0].else", 0)."""
    match = _LAST.search(path)
    if match is None:
        raise ValueError(path)
    head = path[:match.start()].rstrip(".")
    kind, index = match.group(1), int(match.group(2))
    if kind == "body":
        return "", index
    return (f"{head}.else" if kind == "else" else head), index


def child_path(container: str, index: int) -> str:
    if not container:
        return f"body[{index}]"
    if container.endswith(".else"):
        return f"{container[:-5]}.else[{index}]"
    return f"{container}.children[{index}]"


def container_node(container: str) -> str:
    """Chemin du nœud qui porte un conteneur (la condition pour sa branche « Sinon »)."""
    return container[:-5] if container.endswith(".else") else container


def container_list(spec: ReportSpec, container: str) -> list[Node] | None:
    """Liste des blocs d'un conteneur ("" : corps du rapport ; ``<chemin>.else`` : branche Sinon)."""
    if not container:
        return spec.body
    node = node_at(spec, container_node(container))
    if node is None:
        return None
    if container.endswith(".else"):
        return node.orelse if node.type == "if" else None
    return node.children if node.type in CONTAINERS else None


def inside(path: str, container: str) -> bool:
    """Vrai si ``container`` est le nœud ``path`` ou l'un de ses descendants."""
    return bool(path) and (container == path or container.startswith(path + "."))


def outer_scope(spec: ReportSpec, path: str) -> dict:
    """Variables en portée à l'emplacement du nœud ``path`` (hors sa propre variable)."""
    container, _ = parent_of(path)
    owner = container_node(container)
    return scope_at(spec, owner) if owner else {}


# --------------------------------------------------------------------------- palette et résumés
@dataclass(frozen=True)
class PaletteEntry:
    key: str
    category: str
    label: str
    type: str
    props: dict
    description: str


def palette_entries() -> list[PaletteEntry]:
    out = []
    for src in LOOP_SOURCES:
        label = tr(f"report.source.{src}")
        out.append(PaletteEntry(f"loop:{src}", "loop", label, "loop", {"over": src},
                                tr("gui.designer.desc.loop", source=label, item=tr(f"report.item.{src}"))))
    out.append(PaletteEntry("if", "condition", tr("report.node.if"), "if", {}, tr("gui.designer.desc.if")))
    for kind in ("heading", "paragraph", "fields", "table", "element_text", "image"):
        out.append(PaletteEntry(kind, "content", tr(f"report.node.{kind}"), kind, {}, tr(f"gui.designer.desc.{kind}")))
    for kind in ("section", "columns", "page_break", "toc"):
        out.append(PaletteEntry(kind, "layout", tr(f"report.node.{kind}"), kind, {}, tr(f"gui.designer.desc.{kind}")))
    for kind, stype in SECTION_BUILDERS.items():
        out.append(PaletteEntry(f"predefined:{kind}", "predefined", tr(f"report.section.{kind}"), "predefined",
                                {"section": {"kind": kind}}, stype.description))
    return out


def _short(text: Any, size: int = 48) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= size else text[:size - 1] + "…"


def node_summary(node: Node) -> str:
    """Libellé d'un bloc dans la structure : pictogramme et résumé de ses réglages."""
    t, g = node.type, node.get
    icon = ICONS.get(t, "•")
    if t == "loop":
        over = g("over") or ""
        item = tr(f"report.item.{over}") if over in LOOP_SOURCES else "?"
        of = g("of")
        of_text = ", ".join(of) if isinstance(of, list) else (of or "")
        if over == "documents":
            text = tr("gui.designer.sum.loop_docs", item=item, var=loop_var(node),
                      of=of_text or (tr("gui.designer.sum.role", role=g("role")) if g("role")
                                     else tr("gui.designer.sum.all")))
        else:
            text = tr("gui.designer.sum.loop", item=item, var=loop_var(node), of=of_text or "?")
        extras = []
        if g("group_by"):
            extras.append(tr("gui.designer.sum.group", field=field_label(g("group_by"))))
        if g("sort"):
            extras.append(tr("gui.designer.sum.sort", keys=", ".join(g("sort"))))
        if g("filters"):
            extras.append(tr("gui.designer.sum.filtered"))
        if g("limit"):
            extras.append(tr("gui.designer.sum.limit", count=g("limit")))
        return f"{icon} {text}" + "".join(f" · {e}" for e in extras)
    if t == "if":
        joiner = f" {tr('gui.designer.sum.or' if g('match') == 'any' else 'gui.designer.sum.and')} "
        parts = [" ".join(p for p in (c.get("field", "?"), tr(f"report.op.{c.get('op', 'is')}"),
                                      "" if c.get("op") in ("empty", "not_empty") else str(c.get("value", "")))
                          if p) for c in g("conditions") or []]
        return f"{icon} " + tr("gui.designer.sum.if", conditions=_short(joiner.join(parts), 60)
                               or tr("gui.designer.sum.always"))
    if t == "section":
        orientation = g("orientation")
        return f"{icon} " + tr("report.node.section") + (f" ({tr(f'report.orientation.{orientation}')})"
                                                          if orientation else "")
    if t == "column":
        return f"{icon} " + tr("gui.designer.sum.column", width=g("width"))
    if t == "heading":
        return f"H{g('level')}  {_short(g('text'))}"
    if t == "paragraph":
        style = g("style") or "normal"
        prefix = "" if style == "normal" else tr(f"report.style.{style}") + " : "
        return f"{icon} {prefix}{_short(g('text'))}"
    if t == "fields":
        labels = ", ".join(r.get("label", "") for r in g("rows") or [])
        return f"{icon} " + tr("report.node.fields") + (f" : {_short(labels)}" if labels else "")
    if t == "table":
        rows = g("rows") or {}
        over = rows.get("over", "")
        source = tr(f"report.source.{over}") if over in LOOP_SOURCES else "?"
        title = f" « {_short(g('title'), 30)} »" if g("title") else ""
        of = rows.get("of", "")
        return f"{icon} " + tr("report.node.table") + title + f" : {source}" + (f" {tr('gui.designer.sum.of')} {of}"
                                                                                  if of else "")
    if t == "element_text":
        return f"{icon} " + tr("gui.designer.sum.element_text", var=g("of") or "?")
    if t == "image":
        return f"{icon} " + tr("report.node.image") + (f" : {Path(g('path')).name}" if g("path") else "")
    if t == "toc":
        return f"{icon} " + tr("report.node.toc") + (f" : {_short(g('title'))}" if g("title") else "")
    if t == "predefined":
        section = g("section") or {}
        kind = section.get("kind", "")
        label = section.get("title") or (tr(f"report.section.{kind}") if kind in SECTION_BUILDERS else kind or "?")
        return f"{icon} " + tr("gui.designer.sum.predefined", label=label)
    return f"{icon} " + tr(f"report.node.{t}")


def max_loop_depth(nodes: list[Node], depth: int = 0) -> int:
    best = depth
    for node in nodes:
        inner = depth + (1 if node.type == "loop" else 0)
        best = max(best, inner, max_loop_depth(node.children, inner), max_loop_depth(node.orelse, inner))
    return best


# --------------------------------------------------------------------------- éditeur de lignes
@dataclass
class Col:
    key: str
    label: str
    kind: str = "entry"          # entry | combo (choix libellés, lecture seule) | edit (liste modifiable) | int
    choices: tuple = ()          # combo : (valeur, libellé) ; edit : valeurs proposées
    width: int = 14
    menu: Callable | None = None  # menu(parent, entry) -> bouton « Insérer un champ »


STRUCTURE_WIDTH = 250            # largeur de la structure jusqu'à une fenêtre de 1024 pixels
LABEL_WRAP = 140                 # libellés des propriétés : les longs passent sur deux lignes
HINT_WRAP = 420                  # aides sous les propriétés


class RowEditor(ttk.Frame):
    """Grille de lignes (dictionnaires) : ajout, retrait, déplacement ; ``on_change(lignes)`` à chaque saisie."""

    def __init__(self, master, columns: list[Col], rows: list[dict], on_change: Callable[[list[dict]], None],
                 new_row: dict | None = None, add_label: str = "") -> None:
        super().__init__(master)
        self.columns, self.on_change = columns, on_change
        self.new_row = dict(new_row or {})
        self.data = [dict(r) for r in rows]
        self.add_label = add_label or tr("gui.designer.add_row")
        self.vars: list[dict[str, tk.StringVar]] = []
        self._build()

    def _build(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        self.vars = []
        for c, col in enumerate(self.columns):
            ttk.Label(self, text=col.label, foreground=GREY).grid(row=0, column=c, sticky="w", padx=(0, 4))
        for r, row in enumerate(self.data, start=1):
            vars_ = {}
            for c, col in enumerate(self.columns):
                cell = ttk.Frame(self)
                cell.grid(row=r, column=c, sticky="w", padx=(0, 4), pady=1)
                value = row.get(col.key, "")
                if col.kind == "combo":
                    labels = dict(col.choices)
                    var = tk.StringVar(self, labels.get(value, str(value)))
                    ttk.Combobox(cell, textvariable=var, values=[lab for _v, lab in col.choices], state="readonly",
                                 width=col.width).pack(side="left")
                elif col.kind == "edit":
                    var = tk.StringVar(self, str(value))
                    ttk.Combobox(cell, textvariable=var, values=list(col.choices), width=col.width).pack(side="left")
                elif col.kind == "int":
                    var = tk.StringVar(self, "" if value in (None, "") else str(value))
                    ttk.Spinbox(cell, textvariable=var, from_=0, to=100, width=col.width).pack(side="left")
                else:
                    var = tk.StringVar(self, str(value))
                    entry = ttk.Entry(cell, textvariable=var, width=col.width)
                    entry.pack(side="left")
                    if col.menu is not None:
                        col.menu(cell, entry).pack(side="left", padx=(2, 0))
                var.trace_add("write", lambda *_a: self._changed())
                vars_[col.key] = var
            self.vars.append(vars_)
            bar = ttk.Frame(self)
            bar.grid(row=r, column=len(self.columns), sticky="w")
            for text, func in (("−", self.remove), ("↑", lambda i: self.move(i, -1)), ("↓", lambda i: self.move(i, 1))):
                ttk.Button(bar, text=text, width=2, padding=(2, 1),         # compacts : la ligne tient
                           command=lambda i=r - 1, f=func: f(i)).pack(side="left")
        ttk.Button(self, text=self.add_label, command=self.add).grid(row=len(self.data) + 1, column=0, sticky="w",
                                                                    pady=(2, 0))

    def rows(self) -> list[dict]:
        out = []
        for vars_ in self.vars:
            row = {}
            for col in self.columns:
                raw = vars_[col.key].get()
                if col.kind == "combo":
                    raw = {lab: v for v, lab in col.choices}.get(raw, raw)
                if col.kind == "int":
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        raw = int(raw)
                    except ValueError:
                        continue
                if raw not in ("", None):
                    row[col.key] = raw
            out.append(row)
        return out

    def _changed(self) -> None:
        self.data = self.rows()
        self.on_change(self.data)

    def add(self) -> None:
        self.data = self.rows() + [dict(self.new_row)]
        self._build()
        self.on_change(self.data)

    def remove(self, index: int) -> None:
        self.data = self.rows()
        if 0 <= index < len(self.data):
            del self.data[index]
            self._build()
            self.on_change(self.data)

    def move(self, index: int, delta: int) -> None:
        self.data = self.rows()
        target = index + delta
        if 0 <= index < len(self.data) and 0 <= target < len(self.data):
            self.data[index], self.data[target] = self.data[target], self.data[index]
            self._build()
            self.on_change(self.data)


class _Tip:
    """Infobulle : erreur d'un bloc de la structure (en rouge) ou aide d'un bouton compact."""

    def __init__(self, master) -> None:
        self.master = master
        self.window: tk.Toplevel | None = None
        self.text = ""

    def show(self, text: str, x: int, y: int, color: str = KO_COLOR) -> None:
        if self.window is not None and text == self.text:
            self.window.geometry(f"+{x + 16}+{y + 12}")
            return
        self.hide()
        self.text = text
        self.window = tk.Toplevel(self.master)
        self.window.overrideredirect(True)
        tk.Label(self.window, text=text, background="#fff8e1", foreground=color, relief="solid", borderwidth=1,
                 justify="left", padx=6, pady=3, wraplength=420).pack()
        self.window.geometry(f"+{x + 16}+{y + 12}")

    def hide(self) -> None:
        if self.window is not None:
            try:
                self.window.destroy()
            except tk.TclError:
                pass
        self.window, self.text = None, ""


# --------------------------------------------------------------------------- concepteur
class ReportDesigner(tk.Toplevel):
    """Concepteur d'un rapport conçu ; ``on_save(spec, nom_d_origine)`` enregistre dans le projet."""

    def __init__(self, master, project, result=None, spec: ReportSpec | None = None, dialogs: Dialogs | None = None,
                 modal: bool = True, on_save: Callable | None = None, app=None,
                 original_name: str | None = None) -> None:
        super().__init__(master)
        install_tree_expand(self)
        self.project, self.analysis = project, result
        self.dialogs, self.modal, self.on_save, self.app = dialogs or Dialogs(), modal, on_save, app
        if spec is None:
            existing = {str(r.get("name", "")) for r in getattr(project, "reports", [])}
            spec = ReportSpec(unique_name("nouveau_rapport", existing), format="docx", page=PageLayout(), body=[])
        elif not spec.designed:
            spec = spec_from_sections(copy.deepcopy(spec))
        else:
            spec = copy.deepcopy(spec)
        if spec.page is None:
            spec.page = PageLayout()
        self._spec = spec
        self.original_name = original_name
        self.history: list[tuple[dict, str]] = []
        self.future: list[tuple[dict, str]] = []
        self._last_edit: tuple | None = None
        self.dirty = False
        self.saved: ReportSpec | None = None
        self.clipboard: dict | None = None
        self.selected = ""
        self.iids: dict[str, str] = {}
        self.paths: dict[str, str] = {}
        self.collapsed: set[str] = set()
        self.error_map: dict[str, list[str]] = {}
        self._errors: list[str] = []
        self._tpl_cache: tuple = (None, None, "")
        self._counter = 0
        self.entries = {e.key: e for e in palette_entries()}
        self.title(tr("gui.designer.title", name=report_title(spec)))
        self.transient(master.winfo_toplevel())
        self.geometry("1000x700")
        self.minsize(760, 520)
        self._build_toolbar()
        self.status = ttk.Label(self, padding=(8, 3), anchor="w")
        self.status.pack(side="bottom", fill="x")
        self.main = ttk.Panedwindow(self, orient="horizontal")
        self.main.pack(fill="both", expand=True, padx=6, pady=(2, 0))
        self.main.add(self._build_palette(self.main), weight=0)
        self.main.add(self._build_structure(self.main), weight=2)
        right = ttk.Panedwindow(self.main, orient="vertical")
        self.main.add(right, weight=3)
        right.add(self._build_props(right), weight=1)
        frame = ttk.Labelframe(right, text=tr("gui.designer.preview"), padding=2)
        self.preview = ReportPreview(frame, on_click=self._preview_clicked)
        self.preview.pack(fill="both", expand=True)
        self.preview.set_result(result)
        right.add(frame, weight=1)
        self.right = right
        self.debouncer = Debouncer(self, DELAY_MS, self._update_now)
        self.tip = _Tip(self)
        self._drag: dict | None = None
        self.drop_line = tk.Frame(self.tree, background="#f0ad4e", height=3)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        for seq, func in (("<Control-z>", self.undo), ("<Control-y>", self.redo), ("<Control-s>", self.save)):
            self.bind(seq, lambda _e, f=func: (f(), "break")[1])
        self.refresh_tree()
        self.select("")
        # séparateurs placés d'après la taille réelle de la fenêtre (connue à son affichage, puis à chaque
        # redimensionnement), tant que l'utilisateur ne les a pas déplacés
        self._sash_size: tuple[int, int] = (0, 0)
        self.sashes_moved = False
        self.main.bind("<Configure>", self._place_sashes, add="+")
        for paned in (self.main, self.right):
            paned.bind("<ButtonRelease-1>", lambda _e: setattr(self, "sashes_moved", True), add="+")
        self.update_idletasks()
        self._place_sashes()
        self._update_now()

    def sash_positions(self) -> tuple[int, int]:
        """Positions voulues des séparateurs : palette à sa largeur, structure de 250 pixels jusqu'à une
        fenêtre de 1024 pixels, puis les 2/5 de la largeur supplémentaire ; le reste aux propriétés, qui
        tiennent ainsi entières dans 1000 pixels même avec une police plus large."""
        extra = max(self.winfo_width() - 1024, 0) * 2 // 5
        return self.palette_width + 20, self.palette_width + STRUCTURE_WIDTH + 20 + extra

    def _place_sashes(self, _event=None) -> None:
        """Séparateurs aux positions voulues ; propriétés et aperçu à 55 % / 45 % de la hauteur."""
        size = (self.main.winfo_width(), self.main.winfo_height())
        if self.sashes_moved or size[0] <= 1 or size == self._sash_size:
            return
        self._sash_size = size
        try:
            first, second = self.sash_positions()
            self.main.sashpos(0, first)
            self.main.sashpos(1, second)
            self.right.sashpos(0, max(size[1] * 11 // 20, 300))       # le volet droit a la hauteur de main
        except tk.TclError:
            pass

    # ================================================================== construction
    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self, padding=(6, 6, 6, 2))
        bar.pack(fill="x")
        for key, func in (("save", self.save), ("cancel", self.cancel)):
            ttk.Button(bar, text=tr(f"gui.designer.{key}"), command=func).pack(side="left", padx=(0, PAD))
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        for key, func in (("undo", self.undo), ("redo", self.redo)):
            ttk.Button(bar, text=tr(f"gui.designer.{key}"), command=func).pack(side="left", padx=(0, PAD))
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(bar, text=tr("gui.designer.layout"), command=lambda: self.select("")).pack(side="left",
                                                                                            padx=(0, PAD))
        ttk.Button(bar, text=tr("gui.designer.check"), command=self.check).pack(side="left", padx=(0, PAD))
        ttk.Button(bar, text=tr("gui.designer.generate"), command=self.generate).pack(side="right", padx=(PAD, 0))
        ttk.Button(bar, text=tr("gui.designer.preview_html"), command=self.preview_html).pack(side="right",
                                                                                            padx=(PAD, 0))
        self.format_var = tk.StringVar(self, self._spec.format or "")
        combo = ttk.Combobox(bar, textvariable=self.format_var, values=[""] + list(RENDERERS), width=6,
                             state="readonly")
        combo.pack(side="right", padx=(PAD, 0))
        combo.bind("<<ComboboxSelected>>", lambda _e: self.set_props("", format=self.format_var.get()))
        ttk.Label(bar, text=tr("gui.designer.format")).pack(side="right", padx=(8, 0))

    def _build_palette(self, parent) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=(0, 0, 4, 0))
        ttk.Label(frame, text=tr("gui.designer.palette"), font="TkHeadingFont").pack(anchor="w")
        self.palette = ttk.Treeview(frame, show="tree", selectmode="browse", height=18)
        bar = ttk.Scrollbar(frame, orient="vertical")
        link_scroll(self.palette, bar)
        self.pal_desc = ttk.Label(frame, wraplength=160, justify="left", padding=(2, 6), foreground="#555")
        self.pal_desc.pack(side="bottom", fill="x")
        bar.pack(side="right", fill="y")
        self.palette.pack(fill="both", expand=True)
        self.palette.column("#0", width=160)
        for cat in CATEGORIES:
            self.palette.insert("", "end", iid=f"cat:{cat}", text=tr(f"report.category.{cat}"),
                                open=cat != "predefined", tags=("cat",))
        for entry in self.entries.values():
            icon = ICONS.get(entry.type, "")
            self.palette.insert(f"cat:{entry.category}", "end", iid=entry.key, text=f"{icon} {entry.label}",
                                tags=(entry.category,))
        self.palette.tag_configure("cat", font="TkHeadingFont")
        for cat, color in COLORS.items():
            self.palette.tag_configure(cat, foreground=color)
        # largeur selon le libellé le plus long des familles ouvertes (indentation comprise), bornée
        font = tkfont.Font(font=ttk.Style(self).lookup("Treeview", "font") or "TkDefaultFont")
        widest = max(font.measure(self.palette.item(e.key, "text")) for e in self.entries.values()
                     if e.category != "predefined")
        self.palette_width = min(max(widest + 44, 160), 220)
        self.palette.column("#0", width=self.palette_width)
        self.pal_desc.configure(wraplength=self.palette_width)
        self.palette.bind("<<TreeviewSelect>>", lambda _e: self._palette_selected())
        self.palette.bind("<Double-1>", lambda e: self._palette_double(e))
        self.palette.bind("<ButtonPress-1>", lambda e: self._drag_start(e, "palette"), add="+")
        self.palette.bind("<B1-Motion>", self._drag_motion, add="+")
        self.palette.bind("<ButtonRelease-1>", self._drag_end, add="+")
        return frame

    def _build_structure(self, parent) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=(4, 0))
        ttk.Label(frame, text=tr("gui.designer.structure"), font="TkHeadingFont").pack(anchor="w")
        bar = ttk.Frame(frame, padding=(0, 4, 0, 0))
        bar.pack(side="bottom", fill="x")
        add = ttk.Menubutton(bar, text=tr("gui.designer.add"))
        add["menu"] = self._insert_menu(add)
        add.pack(side="left", padx=(0, 3))
        actions = ttk.Menubutton(bar, text=tr("gui.designer.actions"))
        actions["menu"] = self._actions_menu(actions)
        actions.pack(side="left", padx=(0, 3))
        for text, func in (("✕", self.remove_selected), ("↑", lambda: self.move_selected(-1)),
                           ("↓", lambda: self.move_selected(1))):
            ttk.Button(bar, text=text, width=2, command=lambda f=func: self._guard(f)).pack(side="left", padx=(0, 2))
        holder = ttk.Frame(frame)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, show="tree", selectmode="browse")
        ys = ttk.Scrollbar(holder, orient="vertical")
        xs = ttk.Scrollbar(holder, orient="horizontal")
        link_scroll(self.tree, ys, xs)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.column("#0", width=420, minwidth=300, stretch=True)
        self.tree.tag_configure("root", font="TkHeadingFont")
        self.tree.tag_configure("else", foreground="#8e44ad", font=("TkDefaultFont", 9, "italic"))
        for cat, color in COLORS.items():
            self.tree.tag_configure(cat, foreground=color)
        self.tree.tag_configure("error", foreground=KO_COLOR)
        self.tree.tag_configure("drop", background="#fff4c2")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._tree_selected())
        self.tree.bind("<<TreeviewOpen>>", lambda _e: self._opened(True))
        self.tree.bind("<<TreeviewClose>>", lambda _e: self._opened(False))
        self.tree.bind("<ButtonPress-1>", lambda e: self._drag_start(e, "tree"), add="+")
        self.tree.bind("<B1-Motion>", self._drag_motion, add="+")
        self.tree.bind("<ButtonRelease-1>", self._drag_end, add="+")
        self.tree.bind("<Motion>", self._tree_motion, add="+")
        self.tree.bind("<Leave>", lambda _e: self.tip.hide(), add="+")
        self.tree.bind("<Button-3>", self._context_menu)
        for seq, func in (("<Delete>", self.remove_selected), ("<Control-c>", self.copy_selected),
                          ("<Control-x>", self.cut_selected), ("<Control-v>", self.paste),
                          ("<Control-d>", self.duplicate_selected), ("<Alt-Up>", lambda: self.move_selected(-1)),
                          ("<Alt-Down>", lambda: self.move_selected(1))):
            self.tree.bind(seq, lambda _e, f=func: (self._guard(f), "break")[1])
        return frame

    def _build_props(self, parent) -> ttk.Labelframe:
        self.props_box = ttk.Labelframe(parent, text=tr("gui.designer.props"), padding=4)
        self.prop_error = tk.Label(self.props_box, fg=KO_COLOR, justify="left", anchor="w", wraplength=480)
        self.prop_error.pack(side="bottom", fill="x")
        canvas = tk.Canvas(self.props_box, highlightthickness=0, borderwidth=0, height=260)
        bar = ttk.Scrollbar(self.props_box, orient="vertical")
        link_scroll(canvas, bar)
        bar.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        self.props = ttk.Frame(canvas)
        window = canvas.create_window((0, 0), window=self.props, anchor="nw")
        self.props.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        self.props_canvas = canvas
        return self.props_box

    def _insert_menu(self, master, at: Callable | None = None) -> tk.Menu:
        """Menu « Ajouter » : une cascade par catégorie de la palette."""
        menu = tk.Menu(master, tearoff=False)
        for cat in CATEGORIES:
            sub = tk.Menu(menu, tearoff=False)
            for entry in self.entries.values():
                if entry.category == cat:
                    sub.add_command(label=entry.label, command=lambda k=entry.key: self._guard(self.insert_entry, k))
            menu.add_cascade(label=tr(f"report.category.{cat}"), menu=sub)
        return menu

    # ================================================================== structure
    def refresh_tree(self) -> None:
        tree = self.tree
        tree.delete(*tree.get_children(""))
        self.iids, self.paths = {}, {}
        tree.insert("", "end", iid="root", text=self._root_label(), open=True,
                    tags=("error",) if "" in self.error_map else ("root",))
        self.iids[""], self.paths["root"] = "root", ""
        for i, node in enumerate(self._spec.body or []):
            self._insert_item("root", node, f"body[{i}]")

    def _insert_item(self, parent: str, node: Node, path: str) -> None:
        self._counter += 1
        iid = f"i{self._counter}"
        category = node.spec.category if node.spec else "content"
        tags = ("error",) if path in self.error_map else ((category,) if category in COLORS else ())
        self.tree.insert(parent, "end", iid=iid, text=node_summary(node), open=path not in self.collapsed,
                         tags=tags)
        self.iids[path], self.paths[iid] = iid, path
        for j, child in enumerate(node.children):
            self._insert_item(iid, child, f"{path}.children[{j}]")
        if node.type == "if":
            else_path = f"{path}.else"
            self._counter += 1
            else_iid = f"i{self._counter}"
            label = tr("gui.designer.else") if node.orelse else tr("gui.designer.else_empty")
            self.tree.insert(iid, "end", iid=else_iid, text=f"↳ {label}", open=else_path not in self.collapsed,
                             tags=("else",))
            self.iids[else_path], self.paths[else_iid] = else_iid, else_path
            for j, child in enumerate(node.orelse):
                self._insert_item(else_iid, child, f"{path}.else[{j}]")

    def _root_label(self) -> str:
        spec, page = self._spec, self._spec.page or PageLayout()
        bits = [f"{page.size} {tr(f'report.orientation.{page.orientation}').lower()}"]
        if page.cover:
            bits.append(tr("gui.designer.cover").lower())
        if page.toc:
            bits.append(tr("report.node.toc").lower())
        tpl_path = self.template_path()
        if tpl_path is not None:
            bits.append(tr("gui.designer.sum.template", name=tpl_path.name))
        return "▣ " + tr("gui.designer.root", title=report_title(spec)) + " — " + ", ".join(bits)

    def _update_labels(self) -> None:
        self.tree.item("root", text=self._root_label())
        for path, iid in self.iids.items():
            if path and not path.endswith(".else"):
                node = node_at(self._spec, path)
                if node is not None:
                    self.tree.item(iid, text=node_summary(node))
        self.title(tr("gui.designer.title", name=report_title(self._spec)))

    def _opened(self, opened: bool) -> None:
        path = self.paths.get(self.tree.focus())
        if path is None:
            return
        if opened:
            self.collapsed.discard(path)
        else:
            self.collapsed.add(path)

    def _tree_selected(self) -> None:
        sel = self.tree.selection()
        path = self.paths.get(sel[0]) if sel else None
        if path is not None and path != self.selected:
            self.selected = path
            self.show_props()
            self.preview.highlight(path)

    def select(self, path: str) -> None:
        """Sélectionne le bloc ``path`` ("" : la racine « Rapport »), dans la structure et l'aperçu."""
        iid = self.iids.get(path)
        if iid is None:
            raise ValueError(tr("gui.designer.no_node", path=path))
        self.selected = path
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.tree.see(iid)
        self.show_props()
        self.preview.highlight(path)

    @property
    def selected_node(self) -> Node | None:
        return node_at(self._spec, self.selected) if self.selected and not self.selected.endswith(".else") else None

    # ================================================================== API de modification
    def _record(self, key: tuple | None = None) -> None:
        """Instantané pour l'annulation ; des saisies successives d'un même champ n'en font qu'un."""
        if key is not None and key == self._last_edit:
            return
        self._last_edit = key
        self.history.append((self._spec.to_dict(), self.selected))
        del self.history[:-HISTORY]
        self.future.clear()

    def _changed(self, select: str | None = None) -> None:
        """Après une modification de structure : arbre, sélection, propriétés et aperçu différé."""
        self.dirty = True
        self._last_edit = None
        self.refresh_tree()
        target = select if select is not None else self.selected
        while target not in self.iids and target:
            target = container_node(parent_of(target)[0]) if not target.endswith(".else") else container_node(target)
        self.select(target)
        self.debouncer.trigger()

    def _target(self) -> tuple[str, int]:
        """Emplacement d'insertion d'après la sélection : dans un conteneur, sinon après le bloc."""
        sel = self.selected
        if not sel:
            return "", len(self._spec.body)
        if sel.endswith(".else"):
            return sel, len(container_list(self._spec, sel) or [])
        node = node_at(self._spec, sel)
        if node is not None and node.type in CONTAINERS:
            return sel, len(node.children)
        container, index = parent_of(sel)
        return container, index + 1

    def new_node(self, type_: str, container: str = "", **props) -> Node:
        """Bloc prérempli d'après les variables en portée à l'emplacement ``container``."""
        if type_ not in NODE_TYPES:
            raise ValueError(tr("report.error.node_type", type=type_))
        owner = container_node(container)
        scope = scope_at(self._spec, owner) if owner else {}
        names = list(scope)
        elements = [n for n in names if scope[n].kind == "element"]
        last = names[-1] if names else ""
        node = Node(type_)
        if type_ == "loop":
            over = props.get("over") or "elements"
            info = SOURCES[over]
            var = info.var
            while var in scope:
                var += "2"
            node.props.update({"over": over, "var": var})
            if over != "documents":
                fits = [n for n in reversed(names) if scope[n].kind in info.of]
                if fits:
                    node.props["of"] = fits[0]
                elif "alias" in info.of and self.project.documents:
                    node.props["of"] = self.project.documents[0].alias
        elif type_ == "if":
            if elements:
                node.props["conditions"] = [{"field": f"{elements[-1]}.vstatus", "op": "is", "value": "FAILED"}]
        elif type_ == "heading":
            node.props["level"] = min(max(len(names), 1), 6)
            if not last:
                node.props["text"] = tr("gui.designer.new_heading")
            elif scope[last].kind == "element":
                node.props["text"] = "{%s.id} : {%s.title}" % (last, last)
            elif scope[last].kind == "document":
                node.props["text"] = "{%s.alias} — {%s.title}" % (last, last)
            else:
                node.props["text"] = "{%s.%s}" % (last, DEFAULT_FIELD.get(scope[last].kind) or "key")
        elif type_ == "paragraph":
            node.props["text"] = tr("gui.designer.new_paragraph")
        elif type_ == "fields":
            var = elements[-1] if elements else ""
            node.props["rows"] = ([{"label": field_label("id"), "value": f"{{{var}.id}}"},
                                   {"label": field_label("vstatus"), "value": f"{{{var}.vstatus}}", "status": var}]
                                  if var else [{"label": tr("gui.designer.new_label"), "value": "{project.name}"}])
        elif type_ == "table":
            if elements:
                rows, var = {"over": "downstream", "of": elements[-1], "var": "a", "max_depth": 1}, "a"
                while var in scope:
                    var += "2"
                rows["var"] = var
            else:
                alias = self.project.documents[0].alias if self.project.documents else ""
                rows, var = {"over": "elements", "of": alias, "var": "x"}, "x"
            node.props["rows"] = rows
            node.props["columns"] = [{"label": field_label("id"), "value": f"{{{var}.id}}", "width": 30},
                                     {"label": field_label("title"), "value": f"{{{var}.title}}", "width": 50},
                                     {"label": field_label("vstatus"), "value": f"{{{var}.vstatus}}", "width": 20}]
        elif type_ == "element_text":
            if elements:
                node.props["of"] = elements[-1]
        elif type_ == "columns":
            node.children = [Node("column", {"width": 50}), Node("column", {"width": 50})]
        elif type_ == "predefined":
            node.props["section"] = {"kind": "summary"}
        for key, value in props.items():
            if value is None:
                node.props.pop(key, None)
            else:
                node.props[key] = copy.deepcopy(value)
        return node

    def insert_node(self, type_: str, parent_path: str = "", index: int | None = None, **props) -> str:
        """Insère un bloc dans le conteneur ``parent_path`` ("" : le corps ; ``<chemin>.else`` : la
        branche Sinon d'une condition) au rang ``index`` (fin par défaut) ; rend son chemin."""
        node = self.new_node(type_, parent_path, **props)
        return self._place(node, parent_path, index)

    def insert_entry(self, key: str, parent_path: str | None = None, index: int | None = None) -> str:
        """Insère l'entrée ``key`` de la palette (``loop:elements``, ``heading``, ``predefined:coverage``…)."""
        entry = self.entries[key]
        if parent_path is None:
            parent_path, index = self._target()
        return self.insert_node(entry.type, parent_path, index, **copy.deepcopy(entry.props))

    def _place(self, node: Node, parent_path: str, index: int | None) -> str:
        target = container_list(self._spec, parent_path)
        if target is None:
            raise ValueError(tr("gui.designer.no_container", path=parent_path or "body"))
        owner = node_at(self._spec, container_node(parent_path)) if parent_path else None
        if owner is not None and owner.type == "columns" and node.type != "column":
            node = Node("column", {"width": 50}, [node])
        index = len(target) if index is None else max(0, min(index, len(target)))
        self._record()
        target.insert(index, node)
        path = child_path(parent_path, index)
        self._changed(path)
        return path

    def _path_of(self, wanted: Node) -> str:
        for path, node in self._spec.nodes():
            if node is wanted:
                return path
        return ""

    def move_node(self, path: str, parent_path: str, index: int) -> str:
        """Déplace le bloc ``path`` dans le conteneur ``parent_path`` au rang ``index`` ; rend son nouveau chemin."""
        if inside(path, parent_path):
            raise ValueError(tr("gui.designer.drop_refused"))
        source_container, source_index = parent_of(path)
        source = container_list(self._spec, source_container)
        target = container_list(self._spec, parent_path)
        if source is None or target is None or source_index >= len(source):
            raise ValueError(tr("gui.designer.no_node", path=path))
        if source is target and index in (source_index, source_index + 1):
            return path                             # même place : rien à annuler
        self._record()
        node = source.pop(source_index)
        if source is target and source_index < index:
            index -= 1
        owner = node_at(self._spec, container_node(parent_path)) if parent_path else None
        if owner is not None and owner.type == "columns" and node.type != "column":
            node = Node("column", {"width": 50}, [node])
        target.insert(max(0, min(index, len(target))), node)
        new_path = self._path_of(node)
        self._changed(new_path)
        return new_path

    def remove_node(self, path: str) -> None:
        container, index = parent_of(path)
        nodes = container_list(self._spec, container)
        if nodes is None or index >= len(nodes):
            raise ValueError(tr("gui.designer.no_node", path=path))
        self._record()
        del nodes[index]
        neighbour = child_path(container, min(index, len(nodes) - 1)) if nodes else (container_node(container)
                                                                                    if container else "")
        self._changed(neighbour)

    def wrap_node(self, path: str, type_: str = "loop") -> str:
        """Enveloppe le bloc ``path`` dans une boucle ou une condition ; rend le chemin de l'enveloppe."""
        if type_ not in ("loop", "if", "section"):
            raise ValueError(type_)
        container, index = parent_of(path)
        nodes = container_list(self._spec, container)
        if nodes is None or index >= len(nodes):
            raise ValueError(tr("gui.designer.no_node", path=path))
        wrapper = self.new_node(type_, container)
        self._record()
        wrapper.children = [nodes[index]]
        nodes[index] = wrapper
        self._changed(path)
        return path

    def duplicate_node(self, path: str) -> str:
        node = node_at(self._spec, path)
        if node is None:
            raise ValueError(tr("gui.designer.no_node", path=path))
        container, index = parent_of(path)
        return self._place(copy.deepcopy(node), container, index + 1)

    def set_props(self, path: str, /, **values) -> None:
        """Modifie les propriétés d'un bloc ; ``""`` : la racine (en-tête : name, title, author, logo,
        format, output ; mise en page : size, orientation, template, styles…). ``None`` retire une valeur."""
        if not path:
            self._record()
            for key, value in values.items():
                self._set_root(key, value)
            self.dirty = True
            self._last_edit = None
            self._update_labels()
            self.show_props()
            self.debouncer.trigger()
            return
        node = node_at(self._spec, path)
        if node is None:
            raise ValueError(tr("gui.designer.no_node", path=path))
        for key in values:
            if node.spec is None or node.spec.prop(key) is None:
                raise ValueError(tr("report.error.unknown_prop", prop=key))
        self._record()
        for key, value in values.items():
            if value is None:
                node.props.pop(key, None)
            else:
                node.props[key] = copy.deepcopy(value)
        self._changed(path)

    def _set_root(self, key: str, value) -> None:
        spec, page = self._spec, self._spec.page
        if key in ("name", "title", "author", "logo", "format", "output"):
            setattr(spec, key, "" if value is None else str(value).strip() if key == "name" else str(value))
            if key == "format":
                self.format_var.set(spec.format)
        elif key in PageLayout.__dataclass_fields__:
            default = getattr(PageLayout(), key)
            setattr(page, key, copy.deepcopy(default if value is None else value))
        else:
            raise ValueError(tr("report.error.unknown_prop", prop=key))

    def _edit(self, path: str, name: str, value) -> None:
        """Saisie dans le panneau des propriétés : pas de reconstruction du panneau (le curseur reste)."""
        node = node_at(self._spec, path)
        if node is None:
            return
        self._record((path, name))
        if value is None or (value == "" and name != "text"):
            node.props.pop(name, None)
        else:
            node.props[name] = value
        self.dirty = True
        iid = self.iids.get(path)
        if iid is not None:
            self.tree.item(iid, text=node_summary(node))
        self.debouncer.trigger()

    def _edit_root(self, key: str, value, rebuild: bool = False) -> None:
        self._record(("", key))
        self._set_root(key, value)
        self.dirty = True
        self._update_labels()
        self.debouncer.trigger()
        if rebuild:
            self.after_idle(self.show_props)

    # ------------------------------------------------------------------ annulation
    def undo(self) -> bool:
        if not self.history:
            return False
        self.future.append((self._spec.to_dict(), self.selected))
        self._restore(*self.history.pop())
        return True

    def redo(self) -> bool:
        if not self.future:
            return False
        self.history.append((self._spec.to_dict(), self.selected))
        self._restore(*self.future.pop())
        return True

    def _restore(self, data: dict, selected: str) -> None:
        spec = ReportSpec.from_dict(data)
        spec.page = spec.page or PageLayout()
        spec.body = spec.body if spec.body is not None else []
        self._spec = spec
        self.format_var.set(spec.format)
        self._last_edit = None
        self.dirty = True
        self.refresh_tree()
        self.select(selected if selected in self.iids else "")
        self.debouncer.trigger()

    # ------------------------------------------------------------------ commandes de la structure
    def _guard(self, func, *args):
        try:
            return func(*args)
        except (ValueError, ReqtrackError) as exc:
            self.status.configure(text=str(exc), foreground=KO_COLOR)
            return None

    def _node_selected(self) -> str | None:
        sel = self.selected
        return sel if sel and not sel.endswith(".else") else None

    def remove_selected(self) -> None:
        if self._node_selected():
            self.remove_node(self.selected)

    def move_selected(self, delta: int) -> None:
        path = self._node_selected()
        if not path:
            return
        container, index = parent_of(path)
        nodes = container_list(self._spec, container) or []
        target = index + delta
        if 0 <= target < len(nodes):
            self.move_node(path, container, target + (1 if delta > 0 else 0))

    def _wrap_selected(self, type_: str) -> None:
        if self._node_selected():
            self.wrap_node(self.selected, type_)

    def copy_selected(self) -> None:
        node = self.selected_node
        if node is not None:
            self.clipboard = node.to_dict()

    def cut_selected(self) -> None:
        if self.selected_node is not None:
            self.copy_selected()
            self.remove_node(self.selected)

    def paste(self) -> str | None:
        if self.clipboard is None:
            return None
        container, index = self._target()
        return self._place(Node.from_dict(copy.deepcopy(self.clipboard), "clipboard"), container, index)

    def duplicate_selected(self) -> None:
        if self._node_selected():
            self.duplicate_node(self.selected)

    def _actions_menu(self, master, insert: bool = False) -> tk.Menu:
        """Actions sur le bloc choisi : presse-papiers, suppression, déplacement, enveloppement."""
        menu = tk.Menu(master, tearoff=False)
        for key, func, accel in (("cut", self.cut_selected, "Ctrl+X"), ("copy", self.copy_selected, "Ctrl+C"),
                                 ("paste", self.paste, "Ctrl+V"), ("duplicate", self.duplicate_selected, "Ctrl+D"),
                                 ("remove", self.remove_selected, "Suppr")):
            menu.add_command(label=tr(f"gui.designer.{key}"), accelerator=accel,
                             command=lambda f=func: self._guard(f))
        menu.add_separator()
        menu.add_command(label=tr("gui.designer.up"), accelerator="Alt+↑",
                         command=lambda: self._guard(self.move_selected, -1))
        menu.add_command(label=tr("gui.designer.down"), accelerator="Alt+↓",
                         command=lambda: self._guard(self.move_selected, 1))
        menu.add_separator()
        menu.add_command(label=tr("gui.designer.wrap_loop"), command=lambda: self._guard(self._wrap_selected, "loop"))
        menu.add_command(label=tr("gui.designer.wrap_if"), command=lambda: self._guard(self._wrap_selected, "if"))
        if insert:
            menu.add_cascade(label=tr("gui.designer.insert"), menu=self._insert_menu(menu))
        return menu

    def _context_menu(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if iid and iid in self.paths:
            self.select(self.paths[iid])
        menu = self._actions_menu(self, insert=True)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # ================================================================== palette et glisser-déposer
    def _palette_selected(self) -> None:
        sel = self.palette.selection()
        entry = self.entries.get(sel[0]) if sel else None
        self.pal_desc.configure(text=entry.description if entry else "")

    def _palette_double(self, event) -> str:
        iid = self.palette.identify_row(event.y)
        if iid in self.entries:
            self._guard(self.insert_entry, iid)
        return "break"

    def drop_target(self, path: str, frac: float) -> tuple[str, int, str] | None:
        """Emplacement désigné en lâchant sur la ligne du bloc ``path`` à la hauteur relative ``frac`` :
        (conteneur, rang, mode) avec mode ``before``, ``after`` ou ``into``."""
        spec = self._spec
        if path == "":
            return ("", 0, "before") if frac < 1 / 3 else ("", len(spec.body), "into")
        if path.endswith(".else"):
            owner = container_node(path)
            node = node_at(spec, owner)
            if node is None:
                return None
            if frac < 1 / 3:
                return owner, len(node.children), "before"
            return path, len(node.orelse), "into"
        node = node_at(spec, path)
        if node is None:
            return None
        container, index = parent_of(path)
        if frac < 1 / 3:
            return container, index, "before"
        if frac > 2 / 3:
            return container, index + 1, "after"
        if node.type in CONTAINERS:
            return path, len(node.children), "into"
        return (container, index, "before") if frac < 0.5 else (container, index + 1, "after")

    def drop(self, source: tuple[str, str], path: str, frac: float) -> str | None:
        """Dépôt de ``source`` (``("palette", clé)`` ou ``("node", chemin)``) sur la ligne ``path``."""
        target = self.drop_target(path, frac)
        if target is None:
            return None
        container, index, _mode = target
        if source[0] == "palette":
            return self.insert_entry(source[1], container, index)
        if inside(source[1], container):
            raise ValueError(tr("gui.designer.drop_refused"))
        return self.move_node(source[1], container, index)

    def _drag_start(self, event, origin: str) -> None:
        widget = self.palette if origin == "palette" else self.tree
        iid = widget.identify_row(event.y)
        if origin == "palette":
            source = ("palette", iid) if iid in self.entries else None
        else:
            path = self.paths.get(iid)
            source = ("node", path) if path and not path.endswith(".else") else None
        self._drag = {"source": source, "x": event.x_root, "y": event.y_root, "active": False, "ghost": None,
                      "target": None, "label": widget.item(iid, "text") if iid else ""} if source else None

    def _drag_motion(self, event) -> None:
        drag = self._drag
        if drag is None:
            return
        if not drag["active"]:
            if abs(event.x_root - drag["x"]) + abs(event.y_root - drag["y"]) < DRAG_PX:
                return
            drag["active"] = True
            ghost = tk.Toplevel(self)
            ghost.overrideredirect(True)
            tk.Label(ghost, text=drag["label"], background="#fff4c2", relief="solid", borderwidth=1, padx=6,
                     pady=2).pack()
            drag["ghost"] = ghost
            self.status.configure(text=tr("gui.designer.drop_hint"), foreground="")
        drag["ghost"].geometry(f"+{event.x_root + 12}+{event.y_root + 8}")
        self._show_drop(event.x_root, event.y_root)

    def _show_drop(self, x_root: int, y_root: int) -> None:
        drag = self._drag
        self.drop_line.place_forget()
        for iid in self.tree.tag_has("drop"):
            self.tree.item(iid, tags=tuple(t for t in self.tree.item(iid, "tags") if t != "drop"))
        drag["target"] = None
        x, y = x_root - self.tree.winfo_rootx(), y_root - self.tree.winfo_rooty()
        if not (0 <= x < self.tree.winfo_width() and 0 <= y < self.tree.winfo_height()):
            return
        iid = self.tree.identify_row(y)
        if not iid:                                   # sous la dernière ligne : fin du rapport
            iid, frac = "root", 0.9
        else:
            bx, by, bw, bh = self.tree.bbox(iid) or (0, y, self.tree.winfo_width(), 1)
            frac = (y - by) / max(bh, 1)
        path = self.paths.get(iid)
        if path is None:
            return
        target = self.drop_target(path, frac)
        if target is None:
            return
        drag["refused"] = drag["source"][0] == "node" and inside(drag["source"][1], target[0])
        self.status.configure(text=tr("gui.designer.drop_refused" if drag["refused"] else "gui.designer.drop_hint"),
                              foreground=KO_COLOR if drag["refused"] else "")
        if drag["refused"]:
            return
        drag["target"] = (path, frac)
        bbox = self.tree.bbox(iid)
        if target[2] == "into" or not bbox:
            self.tree.item(iid, tags=tuple(self.tree.item(iid, "tags")) + ("drop",))
        else:
            bx, by, bw, bh = bbox
            self.drop_line.place(x=bx + 16, y=by + (0 if target[2] == "before" else bh - 2), width=max(bw - 20, 40))
            self.drop_line.lift()

    def _drag_end(self, event) -> None:
        drag, self._drag = self._drag, None
        self.drop_line.place_forget()
        for iid in self.tree.tag_has("drop"):
            self.tree.item(iid, tags=tuple(t for t in self.tree.item(iid, "tags") if t != "drop"))
        if drag is None or not drag["active"]:
            return
        if drag["ghost"] is not None:
            drag["ghost"].destroy()
        if drag["target"] is not None:
            self._refresh_status()
            self._guard(self.drop, drag["source"], *drag["target"])
        elif drag.get("refused"):
            self.status.configure(text=tr("gui.designer.drop_refused"), foreground=KO_COLOR)
        else:
            self._refresh_status()

    def _tree_motion(self, event) -> None:
        if self._drag is not None and self._drag["active"]:
            return
        path = self.paths.get(self.tree.identify_row(event.y))
        messages = self.error_map.get(path) if path is not None else None
        if messages:
            self.tip.show("\n".join(messages), event.x_root, event.y_root)
        else:
            self.tip.hide()

    # ================================================================== propriétés
    def show_props(self) -> None:
        self._show_prop_error()
        for child in self.props.winfo_children():
            child.destroy()
        self.props_canvas.yview_moveto(0)
        path = self.selected
        f = self.props
        f.columnconfigure(1, weight=1)
        if not path:
            self.props_box.configure(text=tr("gui.designer.props_of", name=tr("gui.designer.props_root")))
            self._props_root(f)
            return
        if path.endswith(".else"):
            self.props_box.configure(text=tr("gui.designer.props_of", name=tr("gui.designer.else")))
            self._hint(f, 0, tr("gui.designer.hint.else"))
            return
        node = node_at(self._spec, path)
        if node is None:
            return
        self.props_box.configure(text=tr("gui.designer.props_of", name=tr(f"report.node.{node.type}")))
        builder = getattr(self, f"_props_{node.type}", None)
        if builder is not None:
            builder(f, path, node)

    # ------------------------------------------------------------------ éléments de formulaire
    @staticmethod
    def _label(parent, row: int, text: str) -> None:
        ttk.Label(parent, text=text, wraplength=LABEL_WRAP, justify="left").grid(row=row, column=0, sticky="nw",
                                                                             padx=(0, 8), pady=2)

    @staticmethod
    def _hint(parent, row: int, text: str) -> None:
        ttk.Label(parent, text=text, foreground="#5a6b7d", wraplength=HINT_WRAP, justify="left",
                  font=("TkDefaultFont", 9, "italic")).grid(row=row, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _entry(self, parent, value, on_change: Callable[[str], None], width: int = 30) -> ttk.Entry:
        var = tk.StringVar(parent, "" if value is None else str(value))
        entry = ttk.Entry(parent, textvariable=var, width=width)
        var.trace_add("write", lambda *_a: on_change(var.get()))
        entry.var = var
        return entry

    def _combo(self, parent, value, choices: list[tuple[Any, str]], on_change: Callable, width: int = 18,
               rebuild: bool = False) -> ttk.Combobox:
        labels = {v: lab for v, lab in choices}
        values = {lab: v for v, lab in choices}
        var = tk.StringVar(parent, labels.get(value, "" if value is None else str(value)))
        combo = ttk.Combobox(parent, textvariable=var, values=[lab for _v, lab in choices], state="readonly",
                             width=width)

        def changed(_event=None) -> None:
            on_change(values.get(var.get(), var.get()))
            if rebuild:
                self.after_idle(self.show_props)
        combo.bind("<<ComboboxSelected>>", changed)
        combo.var = var
        combo.value = lambda: values.get(var.get(), var.get())     # valeur choisie, et non son libellé
        return combo

    def _spin(self, parent, value, on_change: Callable[[int], None], low: int = 0, high: int = 999,
              width: int = 5) -> ttk.Spinbox:
        var = tk.StringVar(parent, "" if value is None else str(value))
        spin = ttk.Spinbox(parent, textvariable=var, from_=low, to=high, width=width)

        def changed(*_a) -> None:
            try:
                on_change(int(var.get()))
            except ValueError:
                pass
        var.trace_add("write", changed)
        spin.var = var
        return spin

    def _check(self, parent, text: str, value: bool, on_change: Callable[[bool], None]) -> ttk.Checkbutton:
        var = tk.BooleanVar(parent, bool(value))
        button = ttk.Checkbutton(parent, text=text, variable=var, command=lambda: on_change(bool(var.get())))
        button.var = var
        return button

    def _row(self, parent, row: int, label: str, *widgets) -> ttk.Frame:
        self._label(parent, row, label)
        frame = ttk.Frame(parent)
        frame.grid(row=row, column=1, sticky="w", pady=2)
        for widget in widgets:
            widget(frame).pack(side="left", padx=(0, 4))
        return frame

    def _text_box(self, parent, value: str, on_change: Callable[[str], None], height: int = 4) -> tk.Text:
        text = tk.Text(parent, height=height, width=40, wrap="word", font="TkDefaultFont", undo=True)
        text.insert("1.0", value or "")

        def changed(_e=None) -> None:
            if text.edit_modified():
                text.edit_modified(False)
                on_change(text.get("1.0", "end-1c"))
        text.bind("<<Modified>>", changed)
        text.edit_modified(False)
        text.changed = lambda: on_change(text.get("1.0", "end-1c"))
        return text

    def _field_button(self, parent, target, path: str, extra: tuple = (), compact: bool = False) -> ttk.Menubutton:
        """Bouton « Insérer un champ » : une cascade par variable en portée, puis les champs globaux.
        ``compact`` : forme courte « {…} » avec infobulle, pour les grilles de lignes."""
        if compact:
            button = ttk.Menubutton(parent, text=tr("gui.designer.field_short"), padding=(4, 1))
            button.bind("<Enter>", lambda e: self.tip.show(tr("gui.designer.field_tip"), e.x_root, e.y_root, GREY),
                        add="+")
            button.bind("<Leave>", lambda _e: self.tip.hide(), add="+")
        else:
            button = ttk.Menubutton(parent, text=tr("gui.designer.field"))
        menu = tk.Menu(button, tearoff=False)
        menu.subs = []
        menu.configure(postcommand=lambda: self._fill_field_menu(menu, target, path, extra))
        button["menu"] = menu
        return button

    def _fill_field_menu(self, menu: tk.Menu, target, path: str, extra: tuple) -> None:
        menu.delete(0, "end")
        for sub in menu.subs:
            sub.destroy()
        menu.subs = []
        scope = scope_at(self._spec, path) if path else {}
        for name, items in self.field_choices(path):
            sub = tk.Menu(menu, tearoff=False)
            attrs = tk.Menu(sub, tearoff=False)
            menu.subs += [sub, attrs]
            for ref, label in items:
                target_menu = attrs if ".attr." in ref else sub
                target_menu.add_command(label=label, accelerator="{" + ref + "}",
                                        command=lambda r=ref: self._insert_field(target, r))
            if attrs.index("end") is not None:
                sub.add_separator()
                sub.add_cascade(label=tr("gui.designer.attributes"), menu=attrs)
            kind = scope[name].kind if name in scope else ""
            label = f"{name} — {tr(f'report.kind.{kind}')}" if kind else tr(f"gui.designer.fields_{name}")
            menu.add_cascade(label=label, menu=sub)
        for ref, label in extra:
            menu.add_command(label=label, accelerator="{" + ref + "}", command=lambda r=ref: self._insert_field(target, r))

    @staticmethod
    def _insert_field(target, ref: str) -> None:
        text = "{" + ref + "}"
        target.insert("insert", text)
        if isinstance(target, tk.Text):
            target.changed()

    def _text_row(self, parent, row: int, label: str, path: str, value: str, on_change: Callable,
                  width: int = 26, extra: tuple = ()) -> ttk.Entry:
        self._label(parent, row, label)
        frame = ttk.Frame(parent)
        frame.grid(row=row, column=1, sticky="w", pady=2)
        entry = self._entry(frame, value, on_change, width)
        entry.pack(side="left")
        self._field_button(frame, entry, path, extra).pack(side="left", padx=(4, 0))
        return entry

    # ------------------------------------------------------------------ racine
    def template_path(self) -> Path | None:
        try:
            return effective_template(self.project, self._spec)
        except (OSError, ValueError):
            return None

    def doc_template(self):
        """(modèle lu ou None, erreur de lecture) du modèle de document qui s'applique au rapport."""
        path = self.template_path()
        if path is None:
            return None, ""
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = None
        key = (str(path), mtime)
        if self._tpl_cache[0] != key:
            try:
                tpl, error = load_template(path), ""
            except ReqtrackError as exc:
                tpl, error = None, str(exc)
            self._tpl_cache = (key, tpl, error)
        return self._tpl_cache[1], self._tpl_cache[2]

    def _props_root(self, f) -> None:
        spec, page = self._spec, self._spec.page
        tpl, tpl_error = self.doc_template()
        box = ttk.Labelframe(f, text=tr("gui.designer.report_group"), padding=4)
        box.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        box.columnconfigure(1, weight=1)
        for row, key in enumerate(("name", "title", "author")):
            self._label(box, row, tr("gui.wizard.title_field") if key == "title" else tr(f"gui.wizard.{key}"))
            self._entry(box, getattr(spec, key), lambda v, k=key: self._edit_root(k, v), 26).grid(
                row=row, column=1, sticky="w", pady=1)
        for row, key in ((3, "logo"), (4, "output")):
            self._label(box, row, tr(f"gui.wizard.{key}"))
            frame = ttk.Frame(box)
            frame.grid(row=row, column=1, sticky="w", pady=1)
            entry = self._entry(frame, getattr(spec, key), lambda v, k=key: self._edit_root(k, v), 22)
            entry.pack(side="left")
            ttk.Button(frame, text="…", width=3, command=lambda k=key, e=entry: self._browse_root(k, e)).pack(
                side="left", padx=(4, 0))

        layout = ttk.Labelframe(f, text=tr("gui.designer.page_group"), padding=4)
        layout.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        state = "disabled" if tpl is not None else "normal"
        row = 0
        frame = self._row(layout, row, tr("report.page.size"),
                          lambda p: self._combo(p, page.size, [(s, s) for s in PAGE_SIZES],
                                                lambda v: self._edit_root("size", v), 7),
                          lambda p: self._combo(p, page.orientation,
                                                [(o, tr(f"report.orientation.{o}")) for o in ("portrait", "landscape")],
                                                lambda v: self._edit_root("orientation", v), 9))
        self._disable(frame, state)
        row += 1
        frame = self._row(layout, row, tr("report.page.margins_mm"),
                          lambda p: self._spin(p, int(page.margins_mm), lambda v: self._edit_root("margins_mm", v),
                                               0, 60, 4))
        self._disable(frame, state)
        row += 1
        globals_extra = (("page", tr("report.field.page")), ("pages", tr("report.field.pages")))
        for key in ("header", "footer"):
            entry = self._text_row(layout, row, tr(f"report.page.{key}"), "", getattr(page, key),
                                   lambda v, k=key: self._edit_root(k, v), 22, globals_extra)
            row += 1
        self._row(layout, row, "",
                  lambda p: self._check(p, tr("report.page.cover"), page.cover, lambda v: self._edit_root("cover", v)))
        row += 1
        self._row(layout, row, "", lambda p: self._check(p, tr("report.page.numbering"), page.numbering,
                                                         lambda v: self._edit_root("numbering", v)))
        row += 1
        self._row(layout, row, "",
                  lambda p: self._check(p, tr("report.page.toc"), page.toc, lambda v: self._edit_root("toc", v)),
                  lambda p: ttk.Label(p, text=tr("report.page.toc_depth")),
                  lambda p: self._spin(p, page.toc_depth, lambda v: self._edit_root("toc_depth", min(max(v, 1), 6)),
                                       1, 6, 3))
        row += 1
        frame = self._row(layout, row, tr("report.page.font"),
                          lambda p: self._entry(p, page.font, lambda v: self._edit_root("font", v.strip()), 10),
                          lambda p: self._spin(p, int(page.font_size or 0), lambda v: self._edit_root("font_size", v),
                                               0, 24, 3),
                          lambda p: ttk.Label(p, text=tr("report.page.accent")),
                          lambda p: self._entry(p, page.accent, lambda v: self._edit_root("accent", v.strip()), 7))
        self._disable(frame, state)
        row += 1
        frame = self._row(layout, row, tr("report.page.table_style"),
                          lambda p: self._combo(p, page.table_style,
                                                [(s, tr(f"report.table_style.{s}")) for s in TABLE_STYLES],
                                                lambda v: self._edit_root("table_style", v), 10))
        self._disable(frame, state)
        row += 1
        if tpl is not None:
            self._hint(layout, row, tr("gui.designer.by_template"))
        self._template_group(f, 2, tpl, tpl_error)

    @staticmethod
    def _disable(frame, state: str) -> None:
        for child in frame.winfo_children():
            try:
                child.configure(state=state if not isinstance(child, ttk.Combobox) or state == "disabled"
                                else "readonly")
            except tk.TclError:
                pass

    def _browse_root(self, key: str, entry: ttk.Entry) -> None:
        base = str(self.project.base_dir)
        if key == "logo":
            path = self.dialogs.ask_open_file(self, tr("gui.wizard.logo"), IMAGE_TYPES, base)
        else:
            path = self.dialogs.ask_save_file(self, tr("gui.wizard.output"), OUTPUT_TYPES, base)
        if path:
            entry.var.set(portable_path(path, self.project.base_dir))

    def _template_group(self, f, row: int, tpl, error: str) -> None:
        page = self._spec.page
        box = ttk.Labelframe(f, text=tr("gui.designer.template_group"), padding=4)
        box.grid(row=row, column=0, columnspan=3, sticky="ew")
        value = (page.template or TEMPLATE_PROJECT).strip()
        mode = value.lower() if value.lower() in (TEMPLATE_PROJECT, TEMPLATE_NONE) else "other"
        var = tk.StringVar(box, mode)
        project_value = str(self.project.setting("report_template") or "")
        ttk.Radiobutton(box, variable=var, value=TEMPLATE_PROJECT,
                        text=tr("gui.designer.template_project", path=project_value) if project_value
                        else tr("gui.designer.template_project_none"),
                        command=lambda: self._edit_root("template", TEMPLATE_PROJECT, True)).grid(
            row=0, column=0, columnspan=3, sticky="w")
        other = ttk.Frame(box)
        other.grid(row=1, column=0, columnspan=3, sticky="w")
        path_var = tk.StringVar(box, value if mode == "other" else "")
        ttk.Radiobutton(other, variable=var, value="other", text=tr("gui.designer.template_other"),
                        command=lambda: path_var.get() and self._edit_root("template", path_var.get(), True)).pack(
            side="left")
        entry = ttk.Entry(other, textvariable=path_var, width=22)
        entry.pack(side="left", padx=(4, 0))
        entry.bind("<Return>", lambda _e: path_var.get() and self._edit_root("template", path_var.get(), True))
        entry.bind("<FocusOut>", lambda _e: (var.get() == "other" and path_var.get()
                                             and path_var.get() != page.template
                                             and self._edit_root("template", path_var.get(), True)))
        ttk.Button(other, text="…", width=3, command=self._browse_template).pack(side="left", padx=(4, 0))
        ttk.Radiobutton(box, variable=var, value=TEMPLATE_NONE, text=tr("gui.designer.template_none"),
                        command=lambda: self._edit_root("template", TEMPLATE_NONE, True)).grid(
            row=2, column=0, columnspan=3, sticky="w")
        buttons = ttk.Frame(box)
        buttons.grid(row=3, column=0, columnspan=3, sticky="w", pady=(2, 2))
        ttk.Button(buttons, text=tr("gui.designer.template_create"), command=self.create_template).pack(side="left")
        ttk.Button(buttons, text=tr("gui.designer.template_open"), command=self.open_template).pack(
            side="left", padx=(4, 0))
        if error:
            text, color = error, KO_COLOR
        elif tpl is not None:
            text, color = tpl.summary(), "#333"
        else:
            text, color = tr("gui.designer.template_absent"), "#555"
        self.template_summary = tk.Label(box, text=text, fg=color, justify="left", anchor="w", wraplength=440)
        self.template_summary.grid(row=4, column=0, columnspan=3, sticky="w")
        if tpl is None:
            return
        styles = ttk.Labelframe(box, text=tr("gui.designer.template_styles"), padding=2)
        styles.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        for i, key in enumerate(STYLE_KEYS):
            kind = "table" if key in ("table", "fields") else "paragraph"
            current = page.styles.get(key, "")
            mapping = dict(page.styles)
            mapping.pop(key, None)
            auto = style_for(tpl, PageLayout(styles=mapping), key)
            auto_label = tr("gui.designer.template_auto", style=auto) if auto else tr("gui.designer.template_auto_none")
            choices = [("", auto_label)] + [(n, n) for n in tpl.style_names(kind)]
            r, c = divmod(i, 2)
            ttk.Label(styles, text=tr(f"report.style_key.{key}")).grid(row=r, column=2 * c, sticky="w", padx=(0, 4))
            self._combo(styles, current, choices, lambda v, k=key: self._set_style(k, v), 22).grid(
                row=r, column=2 * c + 1, sticky="w", padx=(0, 8), pady=1)

    def _set_style(self, key: str, value: str) -> None:
        styles = dict(self._spec.page.styles)
        if value:
            styles[key] = value
        else:
            styles.pop(key, None)
        self._edit_root("styles", styles)

    def _browse_template(self) -> None:
        path = self.dialogs.ask_open_file(self, tr("gui.designer.template_group"), TEMPLATE_TYPES,
                                          str(self.project.base_dir))
        if path:
            self.set_props("", template=portable_path(path, self.project.base_dir))

    def create_template(self, path: str | Path | None = None) -> Path | None:
        """« Créer un modèle… » : modèle de départ écrit par la garde, puis choisi pour ce rapport."""
        if path is None:
            path = self.dialogs.ask_save_file(self, tr("gui.designer.template_create"), TEMPLATE_TYPES,
                                              str(self.project.base_dir), "modele_rapport.docx", ".docx")
            if not path:
                return None
        try:
            produced = create_template(path, self.project)
        except (ReqtrackError, OSError) as exc:
            self.dialogs.show_error(self, tr("gui.designer.template_create"), str(exc))
            return None
        self.set_props("", template=portable_path(produced, self.project.base_dir))
        return produced

    def open_template(self) -> None:
        path = self.template_path()
        if path is not None and path.exists():
            system.open_file(path)

    # ------------------------------------------------------------------ boucles
    def _props_loop(self, f, path: str, node: Node) -> int:
        return self._loop_form(f, 0, path, node.props, lambda name, value: self._edit(path, name, value),
                               outer_scope(self._spec, path), table=False)

    def _loop_form(self, f, row: int, path: str, props: dict, set_: Callable, scope: dict, table: bool) -> int:
        over = props.get("over", "")
        info = SOURCES.get(over)
        self._row(f, row, tr("report.prop.over"),
                  lambda p: self._combo(p, over, [(s, tr(f"report.source.{s}")) for s in LOOP_SOURCES],
                                        lambda v: set_("over", v), 22, rebuild=True))
        row += 1
        if info is not None and "aliases" in info.of:
            aliases = [d.alias for d in self.project.documents]
            chosen = props.get("of") or []
            chosen = chosen if isinstance(chosen, list) else [chosen]
            self._label(f, row, tr("report.prop.of_documents"))
            box = tk.Listbox(f, selectmode="multiple", height=min(6, max(3, len(aliases))), exportselection=False,
                             width=18)
            for alias in aliases:
                box.insert("end", alias)
                if alias in chosen:
                    box.selection_set("end")
            box.grid(row=row, column=1, sticky="w", pady=2)
            box.bind("<<ListboxSelect>>", lambda _e: set_("of", [box.get(i) for i in box.curselection()] or None))
            row += 1
            self._row(f, row, tr("report.prop.role"),
                      lambda p: self._combo(p, props.get("role", ""), [("", "—")] + [(r, r) for r in ROLES],
                                            lambda v: set_("role", v or None), 12))
            row += 1
        elif info is not None:
            choices = [n for n, v in scope.items() if v.kind in info.of]
            if "alias" in info.of:
                choices += [d.alias for d in self.project.documents]
            of_var = tk.StringVar(f, props.get("of", "") if isinstance(props.get("of", ""), str) else "")
            combo = ttk.Combobox(f, textvariable=of_var, values=choices, width=16)
            of_var.trace_add("write", lambda *_a: set_("of", of_var.get().strip() or None))
            self._label(f, row, tr("report.prop.of"))
            combo.grid(row=row, column=1, sticky="w", pady=2)
            row += 1
        self._row(f, row, tr("report.prop.var"),
                  lambda p: self._entry(p, props.get("var", ""), lambda v: set_("var", v.strip() or None), 6),
                  lambda p: ttk.Label(p, text=tr("gui.designer.var_default", var=info.var if info else "?"),
                                      foreground=GREY))
        row += 1
        if over in ("downstream", "upstream"):
            self._row(f, row, tr("report.prop.kind"),
                      lambda p: self._combo(p, props.get("kind", ""), [("", "—")] + [(k, k) for k in LINK_KINDS],
                                            lambda v: set_("kind", v or None), 8))
            row += 1
            self._row(f, row, tr("report.prop.max_depth"),
                      lambda p: self._spin(p, props.get("max_depth", 1), lambda v: set_("max_depth", v), 0, 20, 3))
            row += 1
        if over == "issues":
            chosen = set(props.get("severities") or [])
            frame = ttk.Frame(f)
            self._label(f, row, tr("report.prop.severities"))
            frame.grid(row=row, column=1, sticky="w")
            vars_ = {}
            for sev in SEVERITIES:
                vars_[sev] = tk.BooleanVar(frame, sev in chosen)
                ttk.Checkbutton(frame, text=tr(f"report.sev.{sev}"),
                                variable=vars_[sev],
                                command=lambda: set_("severities", [s for s in SEVERITIES if vars_[s].get()] or None)
                                ).pack(side="left")
            row += 1
        if over == "values":
            self._row(f, row, tr("report.prop.attribute"),
                      lambda p: self._combo(p, props.get("attribute", ""),
                                            [(a, a) for a in project_attributes(self.project)],
                                            lambda v: set_("attribute", v or None), 16))
            row += 1
        item_kind = info.kind if info is not None else ""
        if over == "items":
            group = scope.get(props.get("of", "")) if isinstance(props.get("of"), str) else None
            item_kind = group.item_kind if group is not None else ""
        fields = kind_fields(item_kind, self.project) if item_kind else []
        sort_rows = [{"field": k.lstrip("-"), "order": "desc" if k.startswith("-") else "asc"}
                     for k in props.get("sort") or []]
        self._label(f, row, tr("report.prop.sort"))
        RowEditor(f, [Col("field", tr("gui.designer.col.field"), "edit", tuple(fields), 14),
                      Col("order", tr("gui.designer.col.order"), "combo",
                          (("asc", tr("gui.designer.asc")), ("desc", tr("gui.designer.desc_order"))), 10)],
                  sort_rows, lambda rows: set_("sort", [("-" if r.get("order") == "desc" else "") + r["field"]
                                                        for r in rows if r.get("field")] or None),
                  {"field": fields[0] if fields else "", "order": "asc"}, tr("gui.designer.add_key")).grid(
            row=row, column=1, sticky="w", pady=2)
        row += 1
        if not table:
            self._row(f, row, tr("report.prop.group_by"),
                      lambda p: self._combo(p, props.get("group_by", ""),
                                            [("", "—")] + [(x, field_label(x)) for x in fields],
                                            lambda v: set_("group_by", v or None), 22, rebuild=True))
            row += 1
        self._row(f, row, tr("report.prop.limit"),
                  lambda p: self._spin(p, props.get("limit", 0), lambda v: set_("limit", v or None), 0, 9999, 5))
        row += 1
        if not table:
            self._text_row(f, row, tr("report.prop.empty"), path, props.get("empty", ""),
                           lambda v: set_("empty", v or None), 20)
            row += 1
            var = props.get("var") or (info.var if info else "")
            self._hint(f, row, tr("gui.designer.hint.group", var=var) if props.get("group_by")
                       else tr("gui.designer.hint.loop", limit=PREVIEW_LIMIT))
            row += 1
        if item_kind == "element":
            row = self._filters_form(f, row, props.get("filters") or {}, lambda d: set_("filters", d or None))
        return row

    def _filters_form(self, f, row: int, current: dict, set_: Callable[[dict], None]) -> int:
        flt = Filters.from_dict(current, "filters") if current else Filters()
        box = ttk.Labelframe(f, text=tr("report.prop.filters"), padding=4)
        box.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        box.columnconfigure(1, weight=1)
        widgets: dict[str, Any] = {}
        building = True

        def changed() -> None:
            if building:
                return
            try:
                attributes = parse_attributes(widgets["attributes"].get())
            except ValueError:
                return
            value = Filters(id_regex=widgets["id_regex"].pattern, title_regex=widgets["title_regex"].pattern,
                            text_regex=widgets["text_regex"].pattern, section_regex=widgets["section_regex"].pattern,
                            attributes=attributes, coverage=widgets["coverage"].value() or "all",
                            vstatus=split_list(widgets["vstatus"].get()),
                            derivation=split_list(widgets["derivation"].get())).to_dict()
            set_(value)
        for r, key in enumerate(("id_regex", "title_regex", "text_regex", "section_regex")):
            label = tr(f"gui.wizard.{key}") if key != "section_regex" else tr("gui.designer.section_regex")
            ttk.Label(box, text=label).grid(row=r, column=0, sticky="w", padx=(0, 6))
            field = RegexField(box, optional=True, width=20, show_flags=False, on_change=changed)
            field.set(getattr(flt, key))
            field.grid(row=r, column=1, sticky="ew")
            widgets[key] = field
        ttk.Label(box, text=tr("gui.wizard.coverage")).grid(row=4, column=0, sticky="w")
        cov = self._combo(box, flt.coverage, [(c, tr(f"gui.designer.coverage.{c}")) for c in COVERAGE_FILTERS],
                          lambda _v: changed(), 14)
        cov.grid(row=4, column=1, sticky="w")
        widgets["coverage"] = cov
        values = (("vstatus", ", ".join(flt.vstatus), ", ".join(STATUS_NAMES)),
                  ("derivation", ", ".join(flt.derivation), ", ".join(DERIVATION_NAMES)),
                  ("attributes", format_attributes(flt.attributes), ""))
        for r, (key, value, hint) in enumerate(values, start=5):
            ttk.Label(box, text=tr(f"gui.wizard.{key}")).grid(row=r, column=0, sticky="w")
            entry = self._entry(box, value, lambda _v: changed(), 24)
            entry.grid(row=r, column=1, sticky="w")
            if hint:
                entry.bind("<Enter>", lambda _e, h=hint: self.status.configure(text=h, foreground=""))
            widgets[key] = entry
        building = False
        return row + 1

    # ------------------------------------------------------------------ condition
    def _props_if(self, f, path: str, node: Node) -> int:
        var = tk.StringVar(f, node.get("match") or "all")
        frame = ttk.Frame(f)
        frame.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(frame, text=tr("report.prop.match")).pack(side="left", anchor="n")
        choices = ttk.Frame(frame)                                   # l'un sous l'autre : le panneau reste étroit
        choices.pack(side="left")
        for value in ("all", "any"):
            ttk.Radiobutton(choices, text=tr(f"report.match.{value}"), value=value, variable=var,
                            command=lambda: self._edit(path, "match", var.get())).pack(side="top", anchor="w", padx=4)
        refs = [ref for _name, items in self.field_choices(path) for ref, _label in items]
        suggestions = tuple(dict.fromkeys(STATUS_NAMES + DERIVATION_NAMES + SEVERITIES))
        editor = RowEditor(f, [Col("field", tr("gui.designer.col.field"), "edit", tuple(refs), 10),
                               Col("op", tr("gui.designer.col.op"), "combo",
                                   tuple((op, tr(f"report.op.{op}")) for op in CONDITION_OPS), 10),
                               Col("value", tr("gui.designer.col.value"), "edit", suggestions, 7)],
                           node.get("conditions") or [], lambda rows: self._edit(path, "conditions", rows),
                           {"field": refs[0] if refs else "", "op": "is", "value": ""},
                           tr("gui.designer.add_condition"))
        editor.grid(row=1, column=0, columnspan=3, sticky="w", pady=4)
        self._hint(f, 2, tr("gui.designer.hint.if"))
        return 3

    # ------------------------------------------------------------------ mise en page
    def _props_section(self, f, path: str, node: Node) -> int:
        self._row(f, 0, tr("report.prop.orientation"),
                  lambda p: self._combo(p, node.get("orientation") or "",
                                        [("", tr("gui.designer.as_page"))] +
                                        [(o, tr(f"report.orientation.{o}")) for o in ("portrait", "landscape")],
                                        lambda v: self._edit(path, "orientation", v or None), 14))
        self._row(f, 1, "", lambda p: self._check(p, tr("report.prop.break_before"), node.get("break_before"),
                                                  lambda v: self._edit(path, "break_before", v)))
        self._hint(f, 2, tr("gui.designer.desc.section"))
        return 3

    def _props_columns(self, f, path: str, node: Node) -> int:
        ttk.Button(f, text=tr("gui.designer.add_column"),
                   command=lambda: self._guard(self.insert_node, "column", path, None, width=50)).grid(
            row=0, column=0, columnspan=2, sticky="w")
        self._hint(f, 1, tr("gui.designer.desc.columns"))
        return 2

    def _props_column(self, f, path: str, node: Node) -> int:
        self._row(f, 0, tr("report.prop.width"),
                  lambda p: self._spin(p, node.get("width"), lambda v: self._edit(path, "width", v), 5, 100, 4))
        return 1

    def _props_page_break(self, f, path: str, node: Node) -> int:
        self._hint(f, 0, tr("gui.designer.desc.page_break"))
        return 1

    def _props_toc(self, f, path: str, node: Node) -> int:
        self._text_row(f, 0, tr("report.prop.title"), path, node.get("title"),
                       lambda v: self._edit(path, "title", v or None))
        self._hint(f, 1, tr("gui.designer.hint.toc", depth=self._spec.page.toc_depth))
        return 2

    # ------------------------------------------------------------------ contenus
    def _props_heading(self, f, path: str, node: Node) -> int:
        self._row(f, 0, tr("report.prop.level"),
                  lambda p: self._combo(p, node.get("level"), [(n, str(n)) for n in range(1, 7)],
                                        lambda v: self._edit(path, "level", int(v)), 4))
        self._text_row(f, 1, tr("report.prop.text"), path, node.get("text"), lambda v: self._edit(path, "text", v))
        self._hint(f, 2, tr("gui.designer.hint.text"))
        return 3

    def _props_paragraph(self, f, path: str, node: Node) -> int:
        self._row(f, 0, tr("report.prop.style"),
                  lambda p: self._combo(p, node.get("style") or "normal",
                                        [(s, tr(f"report.style.{s}")) for s in PARAGRAPH_STYLES],
                                        lambda v: self._edit(path, "style", v), 12))
        self._label(f, 1, tr("report.prop.text"))
        frame = ttk.Frame(f)
        frame.grid(row=1, column=1, sticky="w", pady=2)
        text = self._text_box(frame, node.get("text"), lambda v: self._edit(path, "text", v))
        text.pack(side="top", anchor="w")
        self._field_button(frame, text, path).pack(side="top", anchor="w", pady=(2, 0))
        self._hint(f, 2, tr("gui.designer.hint.text"))
        return 3

    def _scope_vars(self, path: str, kinds: tuple[str, ...] = ()) -> list[str]:
        scope = scope_at(self._spec, path)
        return [n for n, v in scope.items() if not kinds or v.kind in kinds]

    def _props_fields(self, f, path: str, node: Node) -> int:
        menu = lambda parent, entry: self._field_button(parent, entry, path, compact=True)  # noqa: E731
        status_choices = tuple([("", "—")] + [(n, n) for n in self._scope_vars(path)])
        editor = RowEditor(f, [Col("label", tr("gui.designer.col.label"), "entry", (), 10),
                               Col("value", tr("gui.designer.col.value"), "entry", (), 13, menu),   # 1024×768
                               Col("status", tr("gui.designer.col.status"), "combo", status_choices, 5)],
                           node.get("rows") or [], lambda rows: self._edit(path, "rows", rows),
                           {"label": "", "value": ""})
        editor.grid(row=0, column=0, columnspan=3, sticky="w")
        self._hint(f, 1, tr("gui.designer.hint.fields"))
        return 2

    def _props_table(self, f, path: str, node: Node) -> int:
        self._text_row(f, 0, tr("report.prop.title"), path, node.get("title"),
                       lambda v: self._edit(path, "title", v or None))
        box = ttk.Labelframe(f, text=tr("report.prop.rows"), padding=4)
        box.grid(row=1, column=0, columnspan=3, sticky="ew", pady=2)

        def set_rows(name: str, value) -> None:
            rows = dict(node.get("rows") or {})
            if value is None:
                rows.pop(name, None)
            else:
                rows[name] = value
            self._edit(path, "rows", rows)
            if name == "over":
                self.after_idle(self.show_props)
        self._loop_form(box, 0, path, dict(node.get("rows") or {}), set_rows, outer_scope(self._spec, path), True)
        menu = lambda parent, entry: self._field_button(parent, entry, path, compact=True)  # noqa: E731
        # colonnes : grille sur toute la largeur, sous son libellé
        ttk.Label(f, text=tr("report.prop.columns")).grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        RowEditor(f, [Col("label", tr("gui.designer.col.label"), "entry", (), 10),
                      Col("value", tr("gui.designer.col.value"), "entry", (), 12, menu),
                      Col("width", tr("gui.designer.col.width"), "int", (), 3)],
                  node.get("columns") or [], lambda rows: self._edit(path, "columns", rows),
                  {"label": "", "value": ""}).grid(row=3, column=0, columnspan=3, sticky="w", pady=2)
        self._row(f, 4, "",
                  lambda p: self._check(p, tr("report.prop.row_status"), node.get("row_status"),
                                        lambda v: self._edit(path, "row_status", v)),
                  lambda p: self._check(p, tr("report.prop.total"), node.get("total"),
                                        lambda v: self._edit(path, "total", v)))
        self._text_row(f, 5, tr("report.prop.empty"), path, node.get("empty"),
                       lambda v: self._edit(path, "empty", v or None))
        return 6

    def _props_element_text(self, f, path: str, node: Node) -> int:
        self._row(f, 0, tr("report.prop.of"),
                  lambda p: self._combo(p, node.get("of") or "",
                                        [(n, n) for n in self._scope_vars(path, ("element",))],
                                        lambda v: self._edit(path, "of", v or None), 8))
        self._row(f, 1, "", lambda p: self._check(p, tr("report.prop.title_line"), node.get("title_line"),
                                                  lambda v: self._edit(path, "title_line", v)))
        self._hint(f, 2, tr("gui.designer.desc.element_text"))
        return 3

    def _props_image(self, f, path: str, node: Node) -> int:
        self._label(f, 0, tr("report.prop.path"))
        frame = ttk.Frame(f)
        frame.grid(row=0, column=1, sticky="w", pady=2)
        entry = self._entry(frame, node.get("path"), lambda v: self._edit(path, "path", v.strip() or None), 24)
        entry.pack(side="left")

        def browse() -> None:
            chosen = self.dialogs.ask_open_file(self, tr("report.node.image"), IMAGE_TYPES, str(self.project.base_dir))
            if chosen:
                entry.var.set(portable_path(chosen, self.project.base_dir))
        ttk.Button(frame, text="…", width=3, command=browse).pack(side="left", padx=(4, 0))
        self._row(f, 1, tr("report.prop.width_mm"),
                  lambda p: self._spin(p, node.get("width_mm"), lambda v: self._edit(path, "width_mm", v or None),
                                       0, 400, 5))
        self._text_row(f, 2, tr("report.prop.caption"), path, node.get("caption"),
                       lambda v: self._edit(path, "caption", v or None))
        return 3

    def _props_predefined(self, f, path: str, node: Node) -> int:
        section = dict(node.get("section") or {})
        kind = section.get("kind", "")
        stype = SECTION_BUILDERS.get(kind)

        def set_section(name: str, value) -> None:
            data = dict(node.get("section") or {})
            if value in (None, "", [], {}):
                data.pop(name, None)
            else:
                data[name] = value
            self._edit(path, "section", data)
        self._row(f, 0, tr("report.prop.section"),
                  lambda p: self._combo(p, kind, [(k, tr(f"report.section.{k}")) for k in SECTION_BUILDERS],
                                        lambda v: self._edit(path, "section", {"kind": v}), 24, rebuild=True))
        self._row(f, 1, tr("report.prop.level"),
                  lambda p: self._spin(p, node.get("level"), lambda v: self._edit(path, "level", v), 1, 6, 3))
        self._row(f, 2, tr("report.prop.title"),
                  lambda p: self._entry(p, section.get("title", ""), lambda v: set_section("title", v), 26))
        row = 3
        for key, values in (("documents", [d.alias for d in self.project.documents]),
                            ("links", [link.label for link in self.project.links])):
            self._label(f, row, tr(f"gui.wizard.{key}"))
            box = tk.Listbox(f, selectmode="multiple", height=min(5, max(2, len(values))), exportselection=False,
                             width=24)
            for value in values:
                box.insert("end", value)
                if value in (section.get(key) or []):
                    box.selection_set("end")
            box.grid(row=row, column=1, sticky="w", pady=2)
            box.bind("<<ListboxSelect>>",
                     lambda _e, b=box, k=key: set_section(k, [b.get(i) for i in b.curselection()]))
            row += 1
        if stype is not None and stype.columns:
            self._row(f, row, tr("gui.wizard.columns"),
                      lambda p: self._entry(p, ", ".join(section.get("columns") or []),
                                            lambda v: set_section("columns", split_list(v)), 26))
            row += 1
            self._hint(f, row, ", ".join(stype.columns))
            row += 1
            self._row(f, row, tr("gui.wizard.sort"),
                      lambda p: self._entry(p, ", ".join(section.get("sort") or []),
                                            lambda v: set_section("sort", split_list(v)), 26))
            row += 1
        if stype is not None and stype.filters:
            row = self._filters_form(f, row, section.get("filters") or {}, lambda d: set_section("filters", d))
        if stype is not None and stype.options:
            box = ttk.Labelframe(f, text=tr("gui.wizard.options"), padding=4)
            box.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
            keys = [f"{e.doc}:{e.id}" for e in self.analysis.graph.elements()] if self.analysis else []
            form = ParamForm(box, stype.options, section.get("options") or {}, keys, self.dialogs,
                             field_width=24, label_wrap=LABEL_WRAP)
            form.pack(fill="x")

            def options_changed(*_a) -> None:
                if not form.errors(allow_missing=True):
                    set_section("options", form.values())
            for var in form.vars.values():
                var.trace_add("write", options_changed)
            for field in form.widgets.values():
                field.var.trace_add("write", options_changed)
            row += 1
        if stype is not None:
            self._hint(f, row, stype.description)
            row += 1
        return row

    # ================================================================== état, aperçu, erreurs
    def field_choices(self, path: str) -> list[tuple[str, list[tuple[str, str]]]]:
        """Champs insérables dans le bloc ``path`` : par variable en portée, puis projet et rapport."""
        return field_choices(self._spec, path, self.project) if path else field_choices(self._spec, "", self.project)

    def errors(self) -> list[str]:
        """Erreurs de la spécification : en-tête, format, modèle de document et blocs (avec leur chemin)."""
        spec = self._spec
        out = [] if spec.name else [tr("gui.wizard.name_missing")]
        out += spec_errors(spec, self.project, RENDERERS)
        _tpl, error = self.doc_template()
        if error:
            out.append(error)
        return out

    def _update_now(self) -> None:
        """Vérification, couleurs de la structure, barre d'état et aperçu (appelé 300 ms après une saisie)."""
        spec = self._spec
        errors = template_errors(spec, self.project)
        self.error_map = error_paths(errors)
        self._errors = self.errors()
        root_errors = [e for e in self._errors if not any(e == str(t) for t in errors)]
        if root_errors:
            self.error_map[""] = root_errors
        for path, iid in self.iids.items():
            if path.endswith(".else"):
                continue
            if path == "":
                tags = ("error",) if root_errors else ("root",)
            else:
                node = node_at(spec, path)
                category = node.spec.category if node is not None and node.spec else "content"
                tags = ("error",) if path in self.error_map else ((category,) if category in COLORS else ())
            self.tree.item(iid, tags=tags)
        self._refresh_status()
        self._show_prop_error()
        tpl, _error = self.doc_template()
        self.preview.render(copy.deepcopy(spec), tpl)
        self.preview.highlight(self.selected, see=False)

    def _show_prop_error(self) -> None:
        """Erreurs du bloc choisi, sous ses propriétés."""
        self.prop_error.configure(text="\n".join(self.error_map.get(self.selected, [])))

    def _refresh_status(self) -> None:
        text = tr("gui.designer.status", errors=len(self._errors), depth=max_loop_depth(self._spec.body or []),
                  limit=PREVIEW_LIMIT)
        if self.analysis is not None:
            text += tr("gui.designer.status_result", count=len(self.analysis.graph.elements()))
        self.status.configure(text=text, foreground=KO_COLOR if self._errors else "")

    def flush(self) -> None:
        """Applique aussitôt une mise à jour différée et termine l'aperçu (essais)."""
        self.debouncer.flush()
        self.preview.wait()

    def preview_text(self) -> str:
        self.flush()
        return self.preview.plain_text()

    def _preview_clicked(self, path: str) -> None:
        if path in self.iids:
            self.select(path)

    def click_preview(self, index: str) -> str | None:
        """Clic dans l'aperçu à l'index ``index`` du texte : sélectionne le bloc qui l'a produit."""
        self.flush()
        path = self.preview.path_at(index)
        if path is not None and path in self.iids:
            self.select(path)
        return path

    def check(self) -> list[str]:
        """« Vérifier » : liste les erreurs et sélectionne le premier bloc en erreur."""
        self.debouncer.flush()
        errors = self._errors
        if errors:
            first = next((p for p in self.iids if p and p in self.error_map), "")
            self.select(first)
            self.dialogs.show_info(self, tr("gui.designer.errors_title"), "\n".join(errors[:25]))
        else:
            self.dialogs.show_info(self, tr("gui.designer.errors_title"), tr("gui.designer.no_errors"))
        return errors

    # ================================================================== enregistrement, sortie
    def spec(self) -> ReportSpec:
        return copy.deepcopy(self._spec)

    def save(self) -> bool:
        spec = self.spec()
        if not spec.name:
            self.dialogs.show_error(self, tr("gui.designer.save"), tr("gui.wizard.name_missing"))
            return False
        errors = self.errors()
        if errors and not self.dialogs.ask_yes_no(self, tr("gui.designer.save"),
                                                  tr("gui.designer.save_errors", count=len(errors),
                                                     errors="\n".join(errors[:10]))):
            return False
        if self.on_save is not None:
            try:
                self.on_save(spec, self.original_name)
            except (ValueError, ReqtrackError) as exc:
                self.dialogs.show_error(self, tr("gui.designer.save"), str(exc))
                return False
        self.original_name = spec.name
        self.saved = spec
        self.dirty = False
        self.status.configure(text=tr("gui.designer.saved", name=spec.name), foreground="")
        return True

    def cancel(self) -> None:
        if self.dirty and not self.dialogs.ask_yes_no(self, tr("gui.designer.cancel"), tr("gui.designer.unsaved")):
            return
        self.tip.hide()
        self.destroy()

    def show(self) -> ReportSpec | None:
        if self.modal:
            self.wait_visibility()
            self.grab_set()
            self.wait_window()
        return self.saved

    def preview_html(self, open_browser: bool = True) -> Path | None:
        """Aperçu HTML complet dans un dossier temporaire (jamais un document du projet)."""
        if self.analysis is None:
            self.dialogs.show_info(self, "REQTRACK", tr("gui.need_analysis"))
            return None
        spec = self.spec()
        spec.format = "html"
        try:
            directory = Path(tempfile.mkdtemp(prefix="reqtrack_apercu_"))
            path = generate_report(self.analysis, spec, directory / "apercu.html")
        except (ReqtrackError, OSError) as exc:
            self.dialogs.show_error(self, tr("gui.designer.preview_html"), str(exc))
            return None
        if open_browser:
            webbrowser.open(Path(path).as_uri())
        return Path(path)

    def generate(self, path: str | Path | None = None, open_after: bool = True):
        """« Générer… » : produit le rapport (fil séparé si l'application est connue)."""
        if self.analysis is None:
            self.dialogs.show_info(self, "REQTRACK", tr("gui.need_analysis"))
            return None
        spec = self.spec()
        fmt = spec.format or "docx"
        if path is None:
            initial = Path(spec.output).name if spec.output else f"{spec.name}.{fmt}"
            path = self.dialogs.ask_save_file(self, tr("gui.designer.generate"), OUTPUT_TYPES,
                                              str(self.project.base_dir), initial, f".{fmt}")
            if not path:
                return None
        warnings: list[str] = []

        def done(produced) -> None:
            self.status.configure(text=tr("cli.report_done", path=produced), foreground="")
            if warnings:
                self.dialogs.show_info(self, tr("gui.designer.generate"),
                                       tr("gui.reports.warnings", warnings="\n".join(warnings)))
            if open_after:
                system.open_file(produced)

        def failed(exc) -> None:
            self.dialogs.show_error(self, tr("gui.designer.generate"), tr("gui.reports.failed", error=exc))
        if self.app is not None:
            return self.app.run_task(generate_report, self.analysis, spec, path, None, None, warnings,
                                     on_done=done, on_error=failed)
        try:
            produced = generate_report(self.analysis, spec, path, warnings=warnings)
        except (ReqtrackError, OSError) as exc:
            failed(exc)
            return None
        done(produced)
        return produced

