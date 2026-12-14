"""Éditeur de type de document (SDD_REQTRACK_FR_0450_a).

Fenêtre modale éditant toutes les règles d'un ``DocType`` ; chaque expression est validée à
la frappe (``RegexField``) et OK est refusé tant qu'une règle est invalide. La page Paramètres
déclare les paramètres d'un type générique, cités ``{{nom}}`` dans ses textes
(SDD_REQTRACK_FR_0670_a). « Essayer sur un document » instancie le type avec les valeurs
d'essai, puis extrait et capture un document choisi dans un fil séparé, en lecture seule.
"""
from __future__ import annotations

import copy
import dataclasses
import tkinter as tk
from tkinter import ttk

from ..compat import yaml_error_types, yaml_load
from ..core import library as libs
from ..core.capture import capture_document, rule_errors
from ..core.model import (LINK_KINDS, ROLES, AttributeRule, DerivedRule, DocType, ElementRule, ReferenceRule,
                          RegexSpec, StructureRule, TypeParam)
from ..errors import ProjectError
from ..extractors import extract
from ..extractors.base import extractor_names
from ..i18n import tr
from .widgets import (PAD, Dialogs, IdCopy, ModalDialog, RegexField, ScrolledTree, VScrollFrame,
                      document_filetypes, regex_error, unique_name)
from .worker import TaskWorker


def inline_mapping(text: str, what: str) -> dict:
    """Mapping YAML écrit sur une ligne (``{clé: valeur}``) ; vide → {}."""
    text = text.strip()
    if not text:
        return {}
    try:
        value = yaml_load(text)
    except yaml_error_types() as exc:
        raise ValueError(tr("gui.type.yaml", what=what, error=exc)) from exc
    if not isinstance(value, dict):
        raise ValueError(tr("gui.type.mapping", what=what))
    return value


def _flow_value(value) -> str:
    """Valeur écrite telle quelle si elle se relit à l'identique, sinon entre apostrophes
    (``###``, ``a: b``, ``[x]``… seraient sinon lus comme commentaire ou structure)."""
    if isinstance(value, bool):
        return str(value).lower()
    text = str(value)
    try:
        if yaml_load("{k: " + text + "}") == {"k": value}:
            return text
    except yaml_error_types():
        pass
    return "'" + text.replace("'", "''") + "'"


def _flow_key(key) -> str:
    """Clé écrite telle quelle si elle se relit à l'identique, sinon entre apostrophes
    (``{{succes}}``, ``PASS|OK``, ``N/A``, clé vide… d'une table des verdicts)."""
    text = str(key)
    try:
        if text and yaml_load("{" + text + ": v}") == {key: "v"}:
            return text
    except yaml_error_types():
        pass
    return "'" + text.replace("'", "''") + "'"


def flow_mapping(data: dict) -> str:
    """Écriture inverse de ``inline_mapping`` (une ligne)."""
    if not data:
        return ""
    return "{" + ", ".join(f"{_flow_key(k)}: {_flow_value(v)}" for k, v in data.items()) + "}"


def trial_capture(dt: DocType, path) -> tuple[list, list[str], list]:
    """Extraction + capture d'un document avec le type en cours d'édition (aucune écriture) :
    éléments, avertissements de l'extracteur et titres retenus (plan obtenu)."""
    source = extract(path, dt.extractor_options, dt.extractor)
    result = capture_document(source, "essai", dt)
    return result.elements, list(source.warnings), list(result.headings)


# --------------------------------------------------------------------------- listes de règles
class RuleList(ttk.LabelFrame):
    """Liste éditable : arbre des règles et, dessous, formulaire de la règle choisie.

    ``current`` est l'indice de la règle chargée dans le formulaire. Une modification en cours
    (``pending``) est appliquée par ``commit`` au changement de ligne et à la validation de
    l'éditeur : elle n'est jamais perdue sans avertissement. « Dupliquer » crée une variante de la
    règle choisie ; « Ajouter » crée une nouvelle règle depuis le formulaire, sans toucher à la
    règle chargée ; un double clic place le curseur dans le champ principal (SDD_REQTRACK_FR_0450_a).
    """

    columns: tuple = ()

    def __init__(self, master, title: str, items=(), height: int = 4, label: str = "") -> None:
        super().__init__(master, text=title, padding=PAD)
        self.label = label or title                       # nom de la liste dans les messages de l'éditeur
        self.items = list(items)
        self.current: int | None = None
        self._loaded: tuple = ()                          # état du formulaire au chargement de ``current``
        self._state: list = []                            # lecteurs de l'état du formulaire
        self.focus_entry = None                           # champ qui reçoit le curseur au double clic
        self.name_entry = None                            # champ du nom, sélectionné après « Dupliquer »
        self.view = ScrolledTree(self, self.columns, height=height)
        self.view.grid(row=0, column=0, sticky="nsew")
        buttons = ttk.Frame(self)
        buttons.grid(row=0, column=1, sticky="ns", padx=PAD)
        for key, func in (("add", self.on_add), ("duplicate", self.on_duplicate), ("apply", self.on_update),
                          ("remove", self.on_remove), ("up", lambda: self.on_move(-1)),
                          ("down", lambda: self.on_move(1))):
            ttk.Button(buttons, text=tr(f"gui.btn.{key}"), command=func).pack(fill="x", pady=1)
        self.form = ttk.Frame(self)
        self.form.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(PAD, 0))
        self.form.columnconfigure(1, weight=1)
        self.message = tk.Label(self, fg="#c62828", anchor="w", justify="left")
        self.message.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)                    # place disponible donnée à la liste
        self.build_form(self.form)
        self.view.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.view.tree.bind("<Double-1>", self._on_double)
        self.fill()

    # à redéfinir
    def build_form(self, frame) -> None: ...                       # pragma: no cover
    def row(self, item) -> tuple: ...                              # pragma: no cover
    def form_item(self, index: int | None = None): ...             # pragma: no cover
    def load_form(self, item) -> None: ...                         # pragma: no cover
    def item_error(self, item) -> str: ...                         # pragma: no cover

    def _field(self, label: str, row: int, widget, value=None) -> None:
        """Champ du formulaire ; ``value`` lit sa valeur (par défaut celle du widget)."""
        ttk.Label(self.form, text=label).grid(row=row, column=0, sticky="nw", padx=PAD)
        widget.grid(row=row, column=1, sticky="ew")
        if value is None:
            value = (lambda w=widget: (w.pattern, tuple(w.flags))) if isinstance(widget, RegexField) else widget.get
        self._state.append(value)

    def form_state(self) -> tuple:
        return tuple(read() for read in self._state)

    def fill(self) -> None:
        """Lignes reconstruites ; plus aucune règle chargée (le formulaire garde sa saisie)."""
        self.current = None
        self.view.clear()
        for i, item in enumerate(self.items):
            self.view.tree.insert("", "end", iid=str(i), values=self.row(item))

    def selected(self) -> int | None:
        sel = self.view.tree.selection()
        return int(sel[0]) if sel else None

    def _select(self, index: int | None) -> None:
        """Sélectionne la ligne ``index`` et charge sa règle, sans appliquer la modification en cours."""
        self.current = index
        if index is None:
            self.view.tree.selection_set(())
            return
        self.load_form(self.items[index])
        self._loaded = self.form_state()
        self.message.configure(text="")
        self.view.tree.selection_set(str(index))
        self.view.tree.see(str(index))

    def select(self, index: int) -> bool:
        """Choisit une règle : la modification en cours est d'abord appliquée ; si elle est invalide,
        le message s'affiche, la ligne d'origine reste choisie et le formulaire garde la saisie."""
        if index == self.current:
            return True
        if not self.commit():
            self.view.tree.selection_set(str(self.current))
            return False
        self._select(index)
        return True

    def _on_select(self, _event=None) -> None:
        index = self.selected()
        if index is not None and index < len(self.items):
            self.select(index)

    def pending(self) -> bool:
        """Vrai si le formulaire diffère de la règle chargée (modification non appliquée)."""
        return self.current is not None and self.form_state() != self._loaded

    def commit(self) -> bool:
        """Applique la modification en cours ; False (message affiché) si elle est invalide."""
        return not self.pending() or self.update(self.current)

    def _error(self, exc: ValueError) -> bool:
        self.message.configure(text=str(exc))
        return False

    def add(self, item=None) -> bool:
        """Nouvelle règle (``item`` ou formulaire) ajoutée en fin de liste et choisie ; la règle
        chargée n'est pas modifiée."""
        try:
            new = item if item is not None else self.form_item(None)
        except ValueError as exc:
            return self._error(exc)
        self.items.append(new)
        self.fill()
        self._select(len(self.items) - 1)
        return True

    def update(self, index: int, item=None) -> bool:
        """Remplace la règle ``index`` par ``item`` ou par le formulaire ; la ligne reste choisie."""
        try:
            new = item if item is not None else self.form_item(index)
        except ValueError as exc:
            return self._error(exc)
        self.items[index] = new
        self.view.tree.item(str(index), values=self.row(new))
        self.message.configure(text="")
        if index == self.current:
            self._loaded = self.form_state()
        return True

    def copy_item(self, item):
        """Variante d'une règle : ``<nom>_copie`` rendu unique ; une règle sans nom est copiée telle quelle."""
        item = copy.deepcopy(item)
        if not hasattr(item, "name"):
            return item
        names = {getattr(i, "name", None) for i in self.items}
        return dataclasses.replace(item, name=unique_name(f"{item.name}_copie", names))

    def duplicate(self, index: int) -> int | None:
        """Copie de la règle ``index`` insérée juste après elle, choisie, son nom prêt à être changé.
        La modification en cours est d'abord appliquée ; None si elle est invalide."""
        if not self.commit():
            return None
        self.items.insert(index + 1, self.copy_item(self.items[index]))
        self.fill()
        self._select(index + 1)
        entry = self.name_entry or self.focus_entry
        if entry is not None:
            entry.focus_set()
            entry.select_range(0, "end")
            entry.icursor("end")
        return index + 1

    def edit(self, index: int) -> bool:
        """Choisit la règle et place le curseur dans son champ principal (double clic)."""
        if not self.select(index):
            return False
        if self.focus_entry is not None:
            self.focus_entry.focus_set()
            self.focus_entry.icursor("end")
        self.event_generate("<<RuleEdit>>")
        return True

    def _on_double(self, event) -> str | None:
        iid = self.view.tree.identify_row(event.y)
        if iid:
            self.edit(int(iid))
            return "break"
        return None

    def remove(self, index: int) -> bool:
        """Retire une règle ; la modification en cours d'une autre règle est d'abord appliquée."""
        if self.current not in (None, index) and not self.commit():
            return False
        current = self.current
        del self.items[index]
        self.fill()
        if current is not None and current != index:
            self._select(current - (current > index))
        elif self.items:
            self._select(min(index, len(self.items) - 1))
        return True

    def move(self, index: int, delta: int) -> int:
        """Déplace une règle ; la modification en cours de cette règle la suit."""
        target = max(0, min(len(self.items) - 1, index + delta))
        if self.current not in (None, index) and not self.commit():
            return index
        keep, loaded = self.current == index, self._loaded
        self.items.insert(target, self.items.pop(index))
        self.fill()
        if keep:                                           # saisie en cours conservée telle quelle
            self.current, self._loaded = target, loaded
            self.view.tree.selection_set(str(target))
            self.view.tree.see(str(target))
        else:
            self._select(target)
        return target

    def on_add(self) -> None:
        self.add()

    def on_duplicate(self) -> None:
        index = self.selected()
        if index is not None:
            self.duplicate(index)

    def on_update(self) -> None:
        if self.current is not None:
            self.update(self.current)

    def on_remove(self) -> None:
        index = self.selected()
        if index is not None:
            self.remove(index)

    def on_move(self, delta: int) -> None:
        index = self.selected()
        if index is not None:
            self.move(index, delta)

    def errors(self) -> list[str]:
        out = []
        for i, item in enumerate(self.items, start=1):
            err = self.item_error(item)
            if err:
                out.append(f"{self.cget('text')} n° {i} : {err}")
        return out


class IgnoreList(RuleList):
    columns = (("pattern", tr("gui.type.pattern"), 360), ("flags", tr("gui.type.flags"), 160))

    def build_form(self, frame) -> None:
        self.pattern = RegexField(frame, width=50, quiet_empty=True)
        self._field(tr("gui.type.pattern"), 0, self.pattern)
        self.focus_entry = self.pattern.entry

    def row(self, item: RegexSpec) -> tuple:
        return item.pattern, ", ".join(item.flags)

    def form_item(self, index: int | None = None) -> RegexSpec:
        if not self.pattern.valid:
            raise ValueError(self.pattern.error)
        return self.pattern.get_spec()

    def load_form(self, item: RegexSpec) -> None:
        self.pattern.set_spec(item)

    def item_error(self, item: RegexSpec) -> str:
        return regex_error(item.pattern, item.flag_value())


class ReferenceList(RuleList):
    columns = (("name", tr("gui.col.name"), 90), ("pattern", tr("gui.type.pattern"), 280),
               ("item", tr("gui.type.item_pattern"), 180), ("kind", tr("report.col.kind"), 80))

    def build_form(self, frame) -> None:
        self.name = tk.StringVar(self)
        self.kind = tk.StringVar(self, LINK_KINDS[0])
        self.name_entry = ttk.Entry(frame, textvariable=self.name, width=20)
        self._field(tr("gui.col.name"), 0, self.name_entry)
        self.pattern = RegexField(frame, any_groups=("ref", "refs"), width=50, quiet_empty=True)
        self._field(tr("gui.type.pattern"), 1, self.pattern)
        self.focus_entry = self.pattern.entry
        self.item_pattern = RegexField(frame, optional=True, width=50, show_flags=False)
        self._field(tr("gui.type.item_pattern"), 2, self.item_pattern)
        self._field(tr("report.col.kind"), 3, ttk.Combobox(frame, textvariable=self.kind, values=LINK_KINDS,
                                                           state="readonly", width=12))

    def row(self, item: ReferenceRule) -> tuple:
        return item.name, item.pattern.pattern, item.item_pattern or "", item.kind

    def form_item(self, index: int | None = None) -> ReferenceRule:
        if not self.name.get().strip():
            raise ValueError(tr("gui.type.name_missing"))
        for field in (self.pattern, self.item_pattern):
            if not field.valid:
                raise ValueError(field.error)
        return ReferenceRule(self.name.get().strip(), self.pattern.get_spec(), self.item_pattern.pattern or None,
                             self.kind.get())

    def load_form(self, item: ReferenceRule) -> None:
        self.name.set(item.name)
        self.pattern.set_spec(item.pattern)
        self.item_pattern.set(item.item_pattern or "")
        self.kind.set(item.kind)

    def item_error(self, item: ReferenceRule) -> str:
        err = regex_error(item.pattern.pattern, item.pattern.flag_value())
        if not err and not {"ref", "refs"} & set(item.pattern.compile().groupindex):
            err = tr("rule.groups_missing", groups="ref / refs")
        return err or (regex_error(item.item_pattern) if item.item_pattern else "")


class AttributeList(RuleList):
    columns = (("name", tr("gui.col.name"), 110), ("pattern", tr("gui.type.pattern"), 320),
               ("multiple", tr("gui.type.multiple"), 70), ("split", tr("gui.type.split"), 90))

    def build_form(self, frame) -> None:
        self.name = tk.StringVar(self)
        self.multiple = tk.BooleanVar(self, False)
        self.split = tk.StringVar(self)
        self.name_entry = ttk.Entry(frame, textvariable=self.name, width=20)
        self._field(tr("gui.col.name"), 0, self.name_entry)
        self.pattern = RegexField(frame, groups=("value",), width=50, quiet_empty=True)
        self._field(tr("gui.type.pattern"), 1, self.pattern)
        self.focus_entry = self.pattern.entry
        self._field(tr("gui.type.multiple"), 2, ttk.Checkbutton(frame, variable=self.multiple), self.multiple.get)
        self._field(tr("gui.type.split"), 3, ttk.Entry(frame, textvariable=self.split, width=20))

    def row(self, item: AttributeRule) -> tuple:
        return item.name, item.pattern.pattern, tr("gui.yes") if item.multiple else "", item.split or ""

    def form_item(self, index: int | None = None) -> AttributeRule:
        if not self.name.get().strip():
            raise ValueError(tr("gui.type.name_missing"))
        if not self.pattern.valid:
            raise ValueError(self.pattern.error)
        split = self.split.get().strip() or None
        if split and regex_error(split):
            raise ValueError(regex_error(split))
        return AttributeRule(self.name.get().strip(), self.pattern.get_spec(), bool(self.multiple.get()), split)

    def load_form(self, item: AttributeRule) -> None:
        self.name.set(item.name)
        self.pattern.set_spec(item.pattern)
        self.multiple.set(item.multiple)
        self.split.set(item.split or "")

    def item_error(self, item: AttributeRule) -> str:
        return regex_error(item.pattern.pattern, item.pattern.flag_value(), ("value",)) or \
            (regex_error(item.split) if item.split else "")


class ParamList(RuleList):
    """Paramètres d'un type générique : nom, description, valeur par défaut, obligatoire."""

    columns = (("name", tr("gui.type.param_name"), 130), ("description", tr("gui.type.param_description"), 300),
               ("default", tr("gui.type.param_default"), 220), ("required", tr("gui.type.param_required"), 90))

    def build_form(self, frame) -> None:
        self.name = tk.StringVar(self)
        self.description = tk.StringVar(self)
        self.default = tk.StringVar(self)
        self.required = tk.BooleanVar(self, True)
        self.name_entry = ttk.Entry(frame, textvariable=self.name, width=24)
        self._field(tr("gui.type.param_name"), 0, self.name_entry)
        self.focus_entry = self.name_entry
        self._field(tr("gui.type.param_description"), 1, ttk.Entry(frame, textvariable=self.description))
        self._field(tr("gui.type.param_default"), 2, ttk.Entry(frame, textvariable=self.default))
        self._field(tr("gui.type.param_required"), 3, ttk.Checkbutton(frame, variable=self.required),
                    self.required.get)

    def row(self, item: TypeParam) -> tuple:
        return item.name, item.description, "" if item.default is None else item.default, \
            tr("gui.yes") if item.required else ""

    def form_item(self, index: int | None = None) -> TypeParam:
        """Paramètre saisi ; ``index`` : paramètre remplacé (son nom n'est pas un doublon)."""
        name = self.name.get().strip()
        if not name:
            raise ValueError(tr("gui.type.name_missing"))
        if not libs.PARAM_RE.fullmatch("{{" + name + "}}"):
            raise ValueError(tr("gui.type.param_name_invalid", name=name))
        if any(p.name == name for i, p in enumerate(self.items) if i != index):
            raise ValueError(tr("gui.type.param_dup", name=name))
        return TypeParam(name, self.description.get().strip(),
                         None if self.required.get() else self.default.get())

    def load_form(self, item: TypeParam) -> None:
        self.name.set(item.name)
        self.description.set(item.description)
        self.default.set(item.default or "")
        self.required.set(item.required)

    def item_error(self, item: TypeParam) -> str:
        return ""

    def mapping(self) -> dict[str, TypeParam]:
        return {p.name: p for p in self.items}


# --------------------------------------------------------------------------- éditeur
class DocTypeEditor(ModalDialog):
    """Édition d'un type ; ``result`` reçoit le ``DocType`` validé (None si annulé)."""

    def __init__(self, master, doc_type: DocType | None = None, other_names=(), project=None,
                 dialogs: Dialogs | None = None, modal: bool = True, document=None) -> None:
        super().__init__(master, tr("gui.type.title", name=doc_type.name if doc_type else tr("gui.type.new")), modal)
        self.other_names = set(other_names)
        self.project = project
        self.document = document                 # document dont on adapte le type : essai et valeurs proposés
        self.dialogs = dialogs or Dialogs()
        self.trial_worker: TaskWorker | None = None
        self.trial_elements: list = []
        self.trial_error = ""
        dt = doc_type or DocType("NOUVEAU_TYPE", ElementRule(RegexSpec(r"^(?P<id>REQ_\d+)\s*:\s*(?P<title>.+)$")))
        self.geometry("980x720")
        pages = ttk.Notebook(self.body)
        pages.pack(fill="both", expand=True)
        self.pages = pages
        # Pages « Général », « Références » et « Attributs » : ascenseur si la fenêtre est trop basse pour elles
        self.page_views: dict[str, VScrollFrame] = {}
        pages.add(self._scrolled("general", pages, lambda f: self._general(f, dt)), text=tr("gui.type.page.general"))
        pages.add(self._scrolled("references", pages, lambda f: self._references(f, dt)),
                  text=tr("gui.type.page.references"))
        pages.add(self._scrolled("attributes", pages, lambda f: self._attributes(f, dt)),
                  text=tr("gui.type.page.attributes"))
        params_page = self._params(pages, dt)
        pages.add(params_page, text=tr("gui.type.page.params"))
        pages.add(self._structure(pages, dt), text=tr("gui.type.page.structure"))
        self.trial_page = self._trial(pages, dt)
        pages.add(self.trial_page, text=tr("gui.type.page.trial"))
        pages.bind("<<NotebookTabChanged>>", lambda _e: [v.schedule() for v in self.page_views.values()], add="+")
        # page de chaque liste de règles : affichée quand sa modification en cours est refusée à OK
        self.rule_lists = {self.ignore_lines: self.page_views["general"],
                           self.references: self.page_views["references"],
                           self.attributes: self.page_views["attributes"], self.params: params_page}
        for lst, page in self.rule_lists.items():
            if isinstance(page, VScrollFrame):           # règle choisie ou double-cliquée : formulaire en vue
                bring = (lambda _e, v=page, f=lst.form: self.after_idle(v.see, f))
                lst.view.tree.bind("<<TreeviewSelect>>", bring, add="+")
                lst.bind("<<RuleEdit>>", bring, add="+")

    def _scrolled(self, key: str, parent, build) -> VScrollFrame:
        """Page dans un cadre à ascenseur vertical (``VScrollFrame``) ; ``build(parent)`` construit son contenu."""
        holder = VScrollFrame(parent)
        holder.set_content(build(holder.canvas))
        self.page_views[key] = holder
        return holder

    # ------------------------------------------------------------------ pages
    def _general(self, parent, dt: DocType) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=PAD)
        frame.columnconfigure(1, weight=1)
        self.name = tk.StringVar(self, dt.name)
        self.role = tk.StringVar(self, dt.role)
        self.extractor = tk.StringVar(self, dt.extractor or "")
        self.options = tk.StringVar(self, flow_mapping(dt.extractor_options))
        self.verdict_attribute = tk.StringVar(self, dt.verdict_attribute or "")
        self.verdict_map = tk.StringVar(self, flow_mapping(dt.verdict_map))
        self.date_attribute = tk.StringVar(self, dt.date_attribute or "")
        self.justification = tk.StringVar(self, dt.derived.justification_attribute if dt.derived else "")
        row = 0

        def add(label: str, widget) -> None:
            nonlocal row
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="nw", padx=PAD, pady=2)
            widget.grid(row=row, column=1, sticky="ew", pady=2)
            row += 1

        add(tr("gui.col.name"), ttk.Entry(frame, textvariable=self.name, width=30))
        add(tr("report.col.role"), ttk.Combobox(frame, textvariable=self.role, values=ROLES, state="readonly", width=14))
        add(tr("gui.col.extractor"), ttk.Combobox(frame, textvariable=self.extractor,
                                                  values=[""] + extractor_names(), state="readonly", width=14))
        add(tr("gui.type.options"), ttk.Entry(frame, textvariable=self.options))
        self.regex: dict[str, RegexField] = {
            "start": RegexField(frame, groups=("id",)),
            "end": RegexField(frame, optional=True),
            "scope_start": RegexField(frame, optional=True),
            "scope_end": RegexField(frame, optional=True),
            "revision": RegexField(frame, groups=("base", "rev"), optional=True),
            "derived": RegexField(frame, optional=True),
        }
        values = {"start": dt.element.start, "end": dt.element.end, "scope_start": dt.scope_start,
                  "scope_end": dt.scope_end, "revision": dt.revision,
                  "derived": dt.derived.marker if dt.derived else None}
        self.stop_at_heading = tk.BooleanVar(self, dt.element.stop_at_heading)
        for key, field in self.regex.items():
            field.set_spec(values[key])
            add(tr(f"gui.type.{key}"), field)
            if key == "end":
                add(tr("gui.type.stop_at_heading"), ttk.Checkbutton(frame, variable=self.stop_at_heading))
        add(tr("gui.type.justification"), ttk.Entry(frame, textvariable=self.justification, width=30))
        add(tr("gui.type.verdict_attribute"), ttk.Entry(frame, textvariable=self.verdict_attribute, width=30))
        add(tr("gui.type.verdict_map"), ttk.Entry(frame, textvariable=self.verdict_map))
        add(tr("gui.type.date_attribute"), ttk.Entry(frame, textvariable=self.date_attribute, width=30))
        self.ignore_lines = IgnoreList(frame, tr("gui.type.ignore"), dt.ignore_lines)
        self.ignore_lines.grid(row=row, column=0, columnspan=2, sticky="nsew", pady=(PAD, 0))
        frame.rowconfigure(row, weight=1)
        return frame

    def _references(self, parent, dt: DocType) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=PAD)
        self.references = ReferenceList(frame, tr("gui.type.references"), dt.references, height=8)
        self.references.pack(fill="both", expand=True)
        return frame

    def _attributes(self, parent, dt: DocType) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=PAD)
        self.attributes = AttributeList(frame, tr("gui.type.attributes"), dt.attributes, height=8)
        self.attributes.pack(fill="both", expand=True)
        return frame

    def _params(self, parent, dt: DocType) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=PAD)
        self.params = ParamList(frame, tr("gui.type.params"), dt.params.values(), label=tr("gui.type.page.params"))
        self.params.pack(fill="both", expand=True)
        return frame

    def show_rule(self, lst: RuleList, index: int) -> bool:
        """Affiche la page d'une liste de règles et choisit sa règle ``index``."""
        self.pages.select(self.rule_lists[lst])
        return lst.select(index)

    def commit_rules(self) -> None:
        """Applique les modifications en cours des listes de règles ; ValueError (page de la liste
        affichée) si l'une est invalide."""
        for lst, page in self.rule_lists.items():
            if not lst.commit():
                self.pages.select(page)
                raise ValueError(f"{lst.label} : {lst.message.cget('text')}")

    def _structure(self, parent, dt: DocType) -> ttk.Frame:
        """Titres et numérotation : expression de titre, expression de numérotation, séparateurs
        des niveaux d'un numéro, niveau maximal (SDD_REQTRACK_FR_0450_a)."""
        rule = dt.structure or StructureRule()
        frame = ttk.Frame(parent, padding=PAD)
        frame.columnconfigure(1, weight=1)
        self.heading_field = RegexField(frame, any_groups=("title", "number"), optional=True)
        self.heading_field.set_spec(rule.heading)
        self.numbering_field = RegexField(frame, groups=("number",), optional=True)
        self.numbering_field.set_spec(rule.numbering)
        self.level_separators = tk.StringVar(self, rule.level_separators)
        self.max_level = tk.StringVar(self, str(rule.max_level))
        rows = ((tr("gui.type.heading"), self.heading_field),
                (tr("gui.type.numbering"), self.numbering_field),
                (tr("gui.type.level_separators"), ttk.Entry(frame, textvariable=self.level_separators, width=10)),
                (tr("gui.type.max_level"), ttk.Spinbox(frame, from_=1, to=9, textvariable=self.max_level,
                                                        width=5, state="readonly")))
        for row, (label, widget) in enumerate(rows):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="nw", padx=PAD, pady=2)
            widget.grid(row=row, column=1, sticky="w" if row > 1 else "ew", pady=2)
        ttk.Label(frame, text=tr("gui.type.structure_help"), foreground="#555", justify="left",
                  wraplength=820).grid(row=len(rows), column=0, columnspan=2, sticky="w", padx=PAD, pady=(PAD, 0))
        return frame

    def structure_rule(self) -> StructureRule | None:
        """Structure saisie ; None si elle reste aux valeurs par défaut (rien n'est enregistré)."""
        rule = StructureRule(self.heading_field.get_spec(), int(self.max_level.get() or 6),
                             self.numbering_field.get_spec(), self.level_separators.get())
        return None if rule.is_default() else rule

    def _trial_values(self, dt: DocType) -> str:
        """Valeurs d'essai proposées : celles du premier document du projet qui utilise ce type."""
        if self.project is None or not dt.params:
            return ""
        doc = self.document or next((d for d in self.project.documents if d.type == dt.name), None)
        return flow_mapping(doc.params) if doc else ""

    def _trial(self, parent, dt: DocType) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=PAD)
        values = ttk.Frame(frame)
        values.pack(fill="x", pady=(0, PAD))
        ttk.Label(values, text=tr("gui.type.trial_params")).pack(side="left")
        self.trial_params = tk.StringVar(self, self._trial_values(dt))
        ttk.Entry(values, textvariable=self.trial_params).pack(side="left", fill="x", expand=True, padx=PAD)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Button(top, text=tr("gui.type.try"), command=self.try_document).pack(side="left")
        if self.document is not None and self.project is not None:
            ttk.Button(top, text=tr("gui.type.try_on", alias=self.document.alias),
                       command=self.try_own_document).pack(side="left", padx=(PAD, 0))
        self.trial_status = ttk.Label(top, text="")
        self.trial_status.pack(side="left", padx=PAD)
        panes = ttk.PanedWindow(frame, orient="horizontal")
        panes.pack(fill="both", expand=True, pady=PAD)
        self.trial_view = ScrolledTree(panes, [("id", tr("report.col.id"), 115), ("title", tr("report.col.title"), 165),
                                               ("location", tr("report.col.location"), 85),
                                               ("references", tr("report.col.references"), 115),
                                               ("attributes", tr("gui.type.attributes"), 110)], height=18,
                                       selectmode="extended")
        self.trial_copier = IdCopy(self.trial_view.tree)
        panes.add(self.trial_view, weight=3)
        self.trial_outline = ScrolledTree(panes, [("level", tr("gui.type.level"), 60)], height=18)
        self.trial_outline.tree.configure(show="tree headings")
        self.trial_outline.tree.heading("#0", text=tr("gui.type.trial_outline"))
        self.trial_outline.tree.column("#0", width=230, stretch=True)
        self.trial_outline.tree.column("level", width=60, minwidth=55, stretch=False)
        panes.add(self.trial_outline, weight=2)
        self.trial_headings: list = []
        return frame

    # ------------------------------------------------------------------ construction du type
    def build(self) -> DocType:
        """DocType décrit par le formulaire ; ValueError si la saisie est incomplète."""
        name = self.name.get().strip()
        if not name:
            raise ValueError(tr("gui.type.name_missing"))
        if name in self.other_names:
            raise ValueError(tr("gui.type.exists", name=name))
        spec = {k: f.get_spec() for k, f in self.regex.items()}
        derived = None
        if spec["derived"] is not None:
            derived = DerivedRule(spec["derived"], self.justification.get().strip())
        return DocType(
            name=name, role=self.role.get(), element=ElementRule(spec["start"], spec["end"], self.stop_at_heading.get()),
            extractor=self.extractor.get() or None,
            extractor_options=inline_mapping(self.options.get(), tr("gui.type.options")),
            ignore_lines=list(self.ignore_lines.items), scope_start=spec["scope_start"], scope_end=spec["scope_end"],
            references=list(self.references.items), attributes=list(self.attributes.items),
            revision=spec["revision"], verdict_attribute=self.verdict_attribute.get().strip() or None,
            verdict_map={str(k): str(v) for k, v in
                         inline_mapping(self.verdict_map.get(), tr("gui.type.verdict_map")).items()},
            date_attribute=self.date_attribute.get().strip() or None, derived=derived,
            structure=self.structure_rule(), params=self.params.mapping())

    def errors(self) -> list[str]:
        errors = [f"{tr('gui.type.' + k)} : {f.error}" for k, f in self.regex.items() if not f.valid]
        for key, field in (("heading", self.heading_field), ("numbering", self.numbering_field)):
            if not field.valid:
                errors.append(f"{tr('gui.type.' + key)} : {field.error}")
        if not self.level_separators.get():
            errors.append(f"{tr('gui.type.level_separators')} : {tr('rule.separators')}")
        for lst in (self.references, self.attributes, self.ignore_lines):
            errors += lst.errors()
        if errors:
            return errors
        try:
            dt = self.build()
        except ValueError as exc:
            return [str(exc)]
        undeclared = libs.undeclared_params(dt)
        if undeclared:
            return [tr("val.param_undeclared", params=", ".join(undeclared), type=dt.name)]
        return [str(e) for e in rule_errors(dt)]

    def trial_type(self) -> DocType:
        """Type validé puis instancié avec les valeurs d'essai ; ValueError sinon."""
        dt = self.validate()
        values = inline_mapping(self.trial_params.get(), tr("gui.type.trial_params"))
        try:
            return libs.instantiate(dt, values)
        except ProjectError as exc:
            raise ValueError(exc.message) from exc

    def validate(self) -> DocType:
        self.commit_rules()                      # une modification non appliquée n'est pas perdue
        errors = self.errors()
        if errors:
            raise ValueError("\n".join(errors))
        return self.build()

    # ------------------------------------------------------------------ essai
    def try_own_document(self) -> bool:
        """Essai sur le document dont on adapte le type."""
        return self.try_document(self.project.resolve_path(self.document))

    def try_document(self, path=None) -> bool:
        if path is None:
            base = str(self.project.base_dir) if self.project is not None else ""
            path = self.dialogs.ask_open_file(self, tr("gui.type.try"), document_filetypes(), base)
            if not path:
                return False
        try:
            dt = self.trial_type()
        except ValueError as exc:
            self.show_trial([], [], str(exc))
            return False
        self.pages.select(self.trial_page)
        self.trial_status.configure(text=tr("gui.type.trying", path=path))
        self.trial_worker = TaskWorker(trial_capture, dt, path).start()
        self.after(100, self._poll_trial)
        return True

    def _poll_trial(self) -> None:
        if self.trial_worker is None:
            return
        for message in self.trial_worker.poll():
            if message[0] == "done":
                elements, warnings, headings = message[1]
                self.show_trial(elements, warnings, headings=headings)
            else:
                self.show_trial([], [], str(message[1]))
        if not self.trial_worker.finished:
            self.after(100, self._poll_trial)

    def show_trial(self, elements: list, warnings: list[str], error: str = "", headings=()) -> None:
        self.trial_elements, self.trial_error = list(elements), error
        self.trial_headings = list(headings)
        self.trial_view.clear()
        self.trial_outline.clear()
        stack: list[tuple[int, str]] = []                  # (niveau, ligne) des titres englobants
        for h in self.trial_headings:
            while stack and stack[-1][0] >= h.level:
                stack.pop()
            label = f"{h.number} {h.title}".strip()
            iid = self.trial_outline.tree.insert(stack[-1][1] if stack else "", "end", text=label,
                                                 values=(h.level,), open=True)
            stack.append((h.level, iid))
        for i, e in enumerate(elements):
            refs = ", ".join(r.target for r in e.references)
            attrs = "; ".join(f"{k}={', '.join(v)}" for k, v in e.attributes.items())
            self.trial_view.tree.insert("", "end", iid=str(i), values=(e.id, e.title, e.location.label(), refs, attrs))
        if error:
            text = tr("gui.type.trial_error", error=error)
        else:
            text = tr("gui.type.trial_done", count=len(elements), headings=len(self.trial_headings))
            if warnings:
                text += " — " + "; ".join(warnings[:3])
        self.trial_status.configure(text=text, foreground="#c62828" if error else "")
        self.error_label.configure(text=error)

    def destroy(self) -> None:
        self.trial_worker = None
        super().destroy()

