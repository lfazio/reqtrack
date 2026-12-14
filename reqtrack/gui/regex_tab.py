"""Onglet Testeur regex (SDD_REQTRACK_FR_0520_a).

À chaque modification (différée de 300 ms) : correspondances surlignées en jaune, chaque groupe
nommé dans une couleur d'une palette cyclique, liste des correspondances. « Charger un document »
propose les documents déclarés du projet, extraits avec leur type concret comme l'analyse les lit,
puis « Autre fichier… » (registre d'extracteurs) ; lecture seule. L'expression peut être copiée
dans un type de document du projet.
"""
from __future__ import annotations

import bisect
import copy
import re
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk

from ..core import library as libs
from ..core.model import AttributeRule, DerivedRule, ReferenceRule
from ..errors import ProjectError
from ..extractors import extract
from ..i18n import tr
from .base import Tab
from .widgets import (KO_COLOR, PAD, Debouncer, FormDialog, RegexField, ScrolledTree, document_filetypes,
                      link_scroll)

DELAY = 300
LIMIT = 2000
MATCH_COLOR = "#fff176"
PALETTE = ("#81d4fa", "#a5d6a7", "#ffab91", "#ce93d8", "#f48fb1", "#c5e1a5", "#ffcc80", "#80cbc4")
TARGETS = ("start", "end", "scope_start", "scope_end", "revision", "derived", "ignore", "reference", "attribute")


@dataclass
class MatchInfo:
    index: int
    start: int
    end: int
    text: str
    groups: dict[str, tuple[int, int, str]] = field(default_factory=dict)


def find_matches(pattern: str, flags: int, text: str, limit: int = LIMIT) -> list[MatchInfo]:
    """Correspondances de ``pattern`` dans ``text`` (au plus ``limit``) ; lève ``re.error``."""
    compiled = re.compile(pattern, flags)
    out: list[MatchInfo] = []
    for i, m in enumerate(compiled.finditer(text), start=1):
        if i > limit:
            break
        groups = {name: (m.start(name), m.end(name), m.group(name))
                  for name in compiled.groupindex if m.group(name) is not None}
        out.append(MatchInfo(i, m.start(), m.end(), m.group(0), groups))
    return out


def group_colors(names) -> dict[str, str]:
    """Couleur de chaque groupe nommé, dans l'ordre de déclaration (palette cyclique)."""
    return {name: PALETTE[i % len(PALETTE)] for i, name in enumerate(names)}


def copy_rule(doc_type, target: str, spec, name: str = "") -> None:
    """Affecte l'expression ``spec`` à la règle ``target`` d'un type de document."""
    if target not in TARGETS:
        raise ValueError(target)
    if target == "start":
        doc_type.element.start = spec
    elif target == "end":
        doc_type.element.end = spec
    elif target in ("scope_start", "scope_end", "revision"):
        setattr(doc_type, target, spec)
    elif target == "derived":
        if doc_type.derived is None:
            doc_type.derived = DerivedRule(spec)
        else:
            doc_type.derived.marker = spec
    elif target == "ignore":
        doc_type.ignore_lines.append(spec)
    elif target == "reference":
        doc_type.references.append(ReferenceRule(name or "reference", spec))
    else:
        doc_type.attributes.append(AttributeRule(name or "attribut", spec))


class RegexTab(Tab):
    key = "regex"
    title_key = "gui.tab.regex"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, PAD))
        # Ligne 1 : l'expression, sur toute la largeur. Ligne 2 : le document à éprouver.
        ttk.Label(top, text=tr("gui.regex.pattern")).pack(side="left")
        self.debouncer = Debouncer(self, DELAY, self.update_matches)
        self.field = RegexField(top, optional=True, width=70, on_change=self._schedule)
        self.field.pack(side="left", fill="x", expand=True, padx=(PAD, 0))
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        self.load_button = ttk.Menubutton(bar, text=tr("gui.regex.load"))
        self.load_menu = tk.Menu(self.load_button, tearoff=False, postcommand=self._fill_load_menu)
        self.load_button["menu"] = self.load_menu
        self.load_button.pack(side="left")
        ttk.Label(bar, text=tr("gui.regex.as_type")).pack(side="left", padx=(PAD, 0))
        self.as_type = tk.StringVar(self, "")              # extraction selon un type du projet (options comprises)
        self.type_box = ttk.Combobox(bar, textvariable=self.as_type, state="readonly", width=24, values=[""])
        self.type_box.pack(side="left", padx=PAD)
        ttk.Button(bar, text=tr("gui.regex.copy"), command=self.on_copy).pack(side="right")
        self.status = tk.Label(self, anchor="w")
        self.status.pack(fill="x")
        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True)
        text_frame = ttk.Frame(panes)
        panes.add(text_frame, weight=3)
        self.text = tk.Text(text_frame, wrap="none", undo=True, font="TkFixedFont", height=16)
        ys = ttk.Scrollbar(text_frame, orient="vertical")
        xs = ttk.Scrollbar(text_frame, orient="horizontal")
        link_scroll(self.text, ys, xs)
        self.text.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)
        self.text.tag_configure("match", background=MATCH_COLOR)
        self.text.bind("<<Modified>>", self._on_modified)
        self.view = ScrolledTree(panes, [("n", "n°", 50), ("position", tr("gui.regex.position"), 90),
                                         ("text", tr("gui.regex.text"), 420), ("groups", tr("gui.regex.groups"), 420)],
                                 height=8)
        panes.add(self.view, weight=2)
        self.view.tree.bind("<<TreeviewSelect>>", lambda _e: self._show_selected())
        self.matches: list[MatchInfo] = []
        self.colors: dict[str, str] = {}
        self.set_text(tr("gui.regex.sample"))

    # ------------------------------------------------------------------ texte
    def set_text(self, text: str) -> None:
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.edit_modified(False)
        self.update_matches()

    def get_text(self) -> str:
        return self.text.get("1.0", "end-1c")

    def _on_modified(self, _event=None) -> None:
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self._schedule()

    def _schedule(self) -> None:
        if hasattr(self, "debouncer"):
            self.debouncer.trigger()

    def set_pattern(self, pattern: str, flags=None) -> None:
        """Saisie par programme : expression évaluée immédiatement."""
        self.field.set(pattern, flags)
        self.debouncer.cancel()
        self.update_matches()

    # ------------------------------------------------------------------ correspondances
    def update_matches(self) -> None:
        text = self.get_text()
        for tag in self.text.tag_names():
            if tag == "match" or tag.startswith("g_"):
                self.text.tag_remove(tag, "1.0", "end")
        self.view.clear()
        self.matches = []
        pattern = self.field.pattern
        if not pattern:
            self.status.configure(text=tr("gui.regex.empty_pattern"), fg="#555")
            return
        if not self.field.valid:
            self.status.configure(text=self.field.error, fg=KO_COLOR)
            return
        try:
            self.matches = find_matches(pattern, self.field.flag_value(), text)
        except re.error as exc:                     # pragma: no cover - déjà signalé par RegexField
            self.status.configure(text=str(exc), fg=KO_COLOR)
            return
        starts = [0] + [i + 1 for i, ch in enumerate(text) if ch == "\n"]

        def index(offset: int) -> str:
            line = bisect.bisect_right(starts, offset) - 1
            return f"{line + 1}.{offset - starts[line]}"

        names = list(re.compile(pattern, self.field.flag_value()).groupindex)
        self.colors = group_colors(names)
        for name, color in self.colors.items():
            self.text.tag_configure(f"g_{name}", background=color)
        for m in self.matches:
            if m.end > m.start:
                self.text.tag_add("match", index(m.start), index(m.end))
            for name, (start, end, _value) in m.groups.items():
                if end > start:
                    self.text.tag_add(f"g_{name}", index(start), index(end))
            groups = "; ".join(f"{k}={v[2]!r}" for k, v in m.groups.items())
            line = bisect.bisect_right(starts, m.start) - 1
            self.view.tree.insert("", "end", iid=str(m.index), values=(
                m.index, f"{line + 1}:{m.start - starts[line] + 1}", m.text.replace("\n", "⏎")[:300], groups))
        for name in self.colors:
            self.text.tag_raise(f"g_{name}")
        suffix = tr("gui.regex.limited", limit=LIMIT) if len(self.matches) >= LIMIT else ""
        legend = ", ".join(self.colors) if self.colors else ""
        self.status.configure(text=tr("gui.regex.count", count=len(self.matches)) + suffix
                              + (f" — {tr('gui.regex.groups')} : {legend}" if legend else ""), fg="#2e7d32")

    def tagged(self, tag: str) -> list[str]:
        """Textes couverts par une étiquette de surlignage (essais)."""
        ranges = self.text.tag_ranges(tag)
        return [self.text.get(ranges[i], ranges[i + 1]) for i in range(0, len(ranges), 2)]

    def _show_selected(self) -> None:
        sel = self.view.tree.selection()
        if sel:
            m = self.matches[int(sel[0]) - 1]
            self.text.see(f"1.0 + {m.start} chars")

    # ------------------------------------------------------------------ chargement
    def set_project(self, project) -> None:
        self._fill_types()

    def project_edited(self) -> None:
        self._fill_types()

    def _fill_types(self) -> None:
        names = list(libs.available_types(self.project))       # projet, bibliothèques, standard
        self.type_box.configure(values=[""] + names)
        if self.as_type.get() not in names:
            self.as_type.set("")

    def document_entries(self) -> list[tuple[str, str, object, bool]]:
        """(alias, libellé, chemin, présent) de chaque document déclaré, dans l'ordre du projet."""
        out = []
        for doc in self.project.documents:
            path = self.project.resolve_path(doc)
            label = tr("gui.regex.doc_entry", alias=doc.alias, file=path.name, type=doc.type)
            present = path.is_file()
            out.append((doc.alias, label if present else tr("gui.regex.doc_missing", entry=label), path, present))
        return out

    def _fill_load_menu(self) -> None:
        """Menu « Charger un document », reconstruit à chaque ouverture : documents du projet, puis fichier."""
        menu = self.load_menu
        menu.delete(0, "end")
        entries = self.document_entries()
        for alias, label, _path, present in entries:
            menu.add_command(label=label, state="normal" if present else "disabled",
                             command=lambda a=alias: self.load_project_document(a))
        if not entries:
            menu.add_command(label=tr("gui.regex.no_documents"), state="disabled")
        menu.add_separator()
        menu.add_command(label=tr("gui.regex.other_file"), command=self.on_load)

    def load_project_document(self, alias: str):
        """Charge un document déclaré, extrait avec son type concret (paramètres du document compris),
        c'est-à-dire tel que l'analyse le lit ; « Extraire comme » prend son type."""
        doc = self.project.document(alias)
        if doc is None:
            raise KeyError(alias)
        try:
            dt = libs.document_type(self.project, doc)
        except ProjectError as exc:
            self.status.configure(text=str(exc), fg=KO_COLOR)
            return None
        if doc.type in self.type_box.cget("values"):
            self.as_type.set(doc.type)
        path = self.project.resolve_path(doc)
        return self.load_document(path, dt.extractor, dt.extractor_options, label=f"{alias} — {path}")

    def on_load(self) -> None:
        """« Autre fichier… » : charge un fichier choisi ; si un type est choisi dans « Extraire comme »,
        avec son extracteur et ses options d'extraction."""
        path = self.app.dialogs.ask_open_file(self, tr("gui.regex.load"), document_filetypes(),
                                             str(self.project.base_dir))
        if path:
            dt = libs.find_type(self.project, self.as_type.get())
            self.load_document(path, dt.extractor if dt else None, dt.extractor_options if dt else None)

    def load_document(self, path, extractor: str | None = None, options: dict | None = None, label: str = ""):
        """Extraction en arrière-plan (lecture seule) puis affichage du texte ; ``label`` : désignation du
        document dans la ligne d'état (par défaut, son chemin)."""
        label = label or path
        self.status.configure(text=tr("gui.regex.loading", path=label), fg="#555")

        def done(source) -> None:
            self.set_text(source.text)
            self.status.configure(text=tr("gui.regex.loaded", path=label) + " — " + self.status.cget("text"))

        def failed(exc) -> None:
            self.status.configure(text=str(exc), fg=KO_COLOR)
        return self.app.run_task(extract, path, options or {}, extractor, on_done=done, on_error=failed)

    # ------------------------------------------------------------------ copie vers un type
    def copy_to_doc_type(self, type_name: str, target: str, name: str = "") -> None:
        if not self.field.valid or not self.field.pattern:
            raise ValueError(self.field.error or tr("gui.regex.empty"))
        dt = self.project.doc_types[type_name]
        copy_rule(dt, target, copy.deepcopy(self.field.get_spec()), name)
        self.app.mark_modified()
        self.app.tab("project").set_project(self.project)

    def copy_dialog(self, modal: bool = True) -> FormDialog:
        fields = (("type", tr("report.col.type"), "readonly", list(self.project.doc_types)),
                  ("target", tr("gui.regex.target"), "readonly", list(TARGETS)),
                  ("name", tr("gui.regex.rule_name"), "entry"))

        def check(values: dict) -> None:
            if values["type"] not in self.project.doc_types or values["target"] not in TARGETS:
                raise ValueError(tr("gui.regex.copy_missing"))
            if values["target"] in ("reference", "attribute") and not values["name"].strip():
                raise ValueError(tr("gui.type.name_missing"))
        values = {"type": next(iter(self.project.doc_types), ""), "target": "start"}
        return FormDialog(self, tr("gui.regex.copy"), fields, values, self.app.dialogs, check, modal)

    def on_copy(self) -> None:
        if not self.project.doc_types:
            self.app.error(tr("gui.project.no_type"))
            return
        values = self.copy_dialog().show()
        if values:
            try:
                self.copy_to_doc_type(values["type"], values["target"], values["name"].strip())
            except ValueError as exc:
                self.app.error(str(exc))
