"""Onglet Projet (SDD_REQTRACK_FR_0440_a).

Édite le modèle de projet en mémoire (enregistré en YAML par l'application) : informations,
documents déclarés (avec les valeurs des paramètres de leur type), liens, vues filtrées
(SDD_REQTRACK_FR_0870_a), types de documents de toutes origines (projet, bibliothèques, standard ;
SDD_REQTRACK_FR_0670_a) et bibliothèques déclarées. Aucun document n'est ouvert en écriture : « Ouvrir » délègue à l'application
associée du système.
"""
from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .. import system
from ..core import library as libs
from ..core.checks import ParamSpec
from ..core.model import LINK_KINDS, DocType, DocumentRef, Link, ViewCondition, ViewSpec
from ..core.project_io import view_issues
from ..errors import ProjectError, ReqtrackError
from ..i18n import tr
from ..reports.doc_template import create_template, effective_template, load_template
from .base import Tab
from .doctype_editor import DocTypeEditor
from .library_dialog import LibrariesDialog
from .widgets import KO_COLOR, PAD, Debouncer, FormDialog, ParamDialog, ScrolledTree, document_filetypes, \
    open_upward, portable_path, unique_name

TEMPLATE_TYPES = (("Word", "*.docx *.dotx"), ("*", "*"))

__all__ = ["ProjectTab", "portable_path", "unique_name"]


def origin_label(library) -> str:
    """Origine affichée d'un type ou d'une vérification."""
    if library is None:
        return tr("gui.library.origin_project")
    return tr("gui.library.standard") if library.standard else library.label


def params_text(values: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in values.items())


def type_param_specs(dt: DocType) -> list[ParamSpec]:
    """Paramètres d'un type présentés au formulaire (``TypeParam`` → ``ParamSpec``)."""
    return [ParamSpec(p.name, "str", p.required, p.default, label=p.description or p.name)
            for p in dt.params.values()]


class ProjectTab(Tab):
    key = "project"
    title_key = "gui.tab.project"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self._loading = False
        self._build_info()
        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True)
        panes.add(self._build_documents(panes), weight=3)
        bottom = ttk.Frame(panes)
        panes.add(bottom, weight=2)
        bottom.columnconfigure(0, weight=1, uniform="half")     # moitiés égales, quelle que soit la largeur demandée
        bottom.columnconfigure(1, weight=1, uniform="half")
        bottom.rowconfigure(0, weight=1)
        bottom.rowconfigure(1, weight=1)
        self._build_links(bottom).grid(row=0, column=0, sticky="nsew", padx=(0, PAD))
        self._build_views(bottom).grid(row=1, column=0, sticky="nsew", padx=(0, PAD), pady=(PAD, 0))
        self._build_types(bottom).grid(row=0, column=1, rowspan=2, sticky="nsew")

    # ================================================================== construction
    def _build_info(self) -> None:
        box = ttk.LabelFrame(self, text=tr("gui.project.info"), padding=PAD)
        box.pack(fill="x", pady=(0, PAD))
        self.vars = {k: tk.StringVar(self) for k in ("name", "version", "description")}
        for col, key in enumerate(("name", "version", "description")):
            ttk.Label(box, text=tr(f"gui.project.{key}")).grid(row=0, column=2 * col, sticky="w", padx=PAD)
            ttk.Entry(box, textvariable=self.vars[key], width=60 if key == "description" else 28
                      ).grid(row=0, column=2 * col + 1, sticky="ew")
            self.vars[key].trace_add("write", lambda *_a, k=key: self._info_changed(k))
        box.columnconfigure(5, weight=1)
        self.propagate = tk.BooleanVar(self, True)
        ttk.Checkbutton(box, text=tr("gui.project.propagate"), variable=self.propagate,
                        command=self._propagate_changed).grid(row=1, column=0, columnspan=2, sticky="w")
        self.base_label = ttk.Label(box, foreground="#555")
        self.base_label.grid(row=1, column=2, columnspan=4, sticky="w")
        ttk.Label(box, text=tr("gui.project.template")).grid(row=2, column=0, sticky="w", padx=PAD, pady=(PAD, 0))
        self.template_var = tk.StringVar(self)
        line = ttk.Frame(box)
        line.grid(row=2, column=1, columnspan=5, sticky="ew", pady=(PAD, 0))
        # largeur demandée réduite : le champ s'étire, les boutons restent visibles en 1024×768
        ttk.Entry(line, textvariable=self.template_var, width=20).pack(side="left", fill="x", expand=True)
        for key, func in (("browse", self.on_browse_template), ("template_create", self.on_create_template),
                          ("template_open", self.open_report_template)):
            ttk.Button(line, text=tr(f"gui.project.{key}"), command=func).pack(side="left", padx=(PAD, 0))
        self.template_summary = tk.Label(box, anchor="w", justify="left", fg="#555")
        self.template_summary.grid(row=3, column=1, columnspan=5, sticky="w")
        self._template_debouncer = Debouncer(self, 400, self.refresh_template_summary)
        self.template_var.trace_add("write", lambda *_a: self._template_typed())

    def _buttons(self, parent, items) -> ttk.Frame:
        frame = ttk.Frame(parent)
        for key, func in items:
            ttk.Button(frame, text=tr(f"gui.btn.{key}"), command=func).pack(side="top", fill="x", pady=(0, 1))
        return frame

    def _build_documents(self, parent) -> ttk.LabelFrame:
        box = ttk.LabelFrame(parent, text=tr("gui.project.documents"), padding=PAD)
        cols = [("alias", tr("gui.col.alias"), 90), ("type", tr("report.col.type"), 160),
                ("path", tr("report.col.path"), 260), ("elements", tr("report.col.elements"), 70),
                ("state", tr("gui.col.state"), 160), ("modifies", tr("gui.col.modifies"), 80),
                ("params", tr("gui.col.params"), 200)]
        self._buttons(box, (("add", self.on_add_document), ("edit", self.on_edit_document),     # placés d'abord :
                            ("params", self.on_document_params), ("adapt", self.on_adapt_type),    # toujours visibles
                            ("remove", self.on_remove_document), ("open", self.on_open_document),
                            ("show", self.on_show_document))
                      ).pack(side="right", fill="y", padx=(PAD, 0))
        self.documents = ScrolledTree(box, cols, height=7)
        self.documents.pack(side="left", fill="both", expand=True)
        self.documents.tree.bind("<Double-1>", lambda _e: self.on_edit_document())
        return box

    def _build_links(self, parent) -> ttk.LabelFrame:
        box = ttk.LabelFrame(parent, text=tr("gui.project.links"), padding=PAD)
        self.links = ScrolledTree(box, [("downstream", tr("report.col.downstream"), 110),
                                        ("kind", tr("report.col.kind"), 90),
                                        ("upstream", tr("report.col.upstream"), 110)], height=6)
        self.links.pack(fill="both", expand=True)
        form = ttk.Frame(box)
        form.pack(fill="x", pady=(PAD, 0))
        self.link_vars = {k: tk.StringVar(self) for k in ("downstream", "kind", "upstream")}
        self.link_vars["kind"].set(LINK_KINDS[0])
        self.link_combos = {}
        for i, key in enumerate(("downstream", "kind", "upstream")):
            combo = ttk.Combobox(form, textvariable=self.link_vars[key], state="readonly", width=7,
                                 values=LINK_KINDS if key == "kind" else ())
            combo.grid(row=0, column=i, padx=1, sticky="ew")
            open_upward(combo)                       # formulaire en bas de la fenêtre : liste vers le haut
            form.columnconfigure(i, weight=1)
            self.link_combos[key] = combo
        ttk.Button(form, text=tr("gui.btn.add"), command=self.on_add_link).grid(row=0, column=3, padx=PAD)
        ttk.Button(form, text=tr("gui.btn.remove"), command=self.on_remove_link).grid(row=0, column=4)
        return box

    def _build_views(self, parent) -> ttk.LabelFrame:
        box = ttk.LabelFrame(parent, text=tr("gui.project.views"), padding=PAD)
        self._buttons(box, (("add", self.on_add_view), ("edit", self.on_edit_view), ("remove", self.on_remove_view))
                      ).pack(side="right", fill="y", padx=(PAD, 0))
        self.views = ScrolledTree(box, [("name", tr("gui.col.name"), 80), ("conditions", tr("gui.col.conditions"), 200),
                                        ("elements", tr("report.col.elements"), 60)], height=3)
        self.views.pack(side="left", fill="both", expand=True)
        self.views.tree.bind("<Double-1>", lambda _e: self.on_edit_view())
        return box

    def _build_types(self, parent) -> ttk.LabelFrame:
        box = ttk.LabelFrame(parent, text=tr("gui.project.types"), padding=PAD)
        self.types = ScrolledTree(box, [("name", tr("gui.col.name"), 170), ("origin", tr("gui.col.origin"), 90),
                                        ("role", tr("report.col.role"), 70),
                                        ("extractor", tr("gui.col.extractor"), 70),
                                        ("params", tr("gui.col.params"), 130),
                                        ("used", tr("gui.col.used"), 110)], height=6)
        self._buttons(box, (("new", self.on_new_type), ("edit", self.on_edit_type),
                            ("duplicate", self.on_duplicate_type), ("remove", self.on_remove_type),
                            ("libraries", self.on_libraries),
                            ("import", self.app.import_types), ("export", self.app.export_types))
                      ).pack(side="right", fill="y", padx=(PAD, 0))
        self.types.pack(side="left", fill="both", expand=True)
        self.types.tree.bind("<Double-1>", lambda _e: self.on_edit_type())
        return box

    # ================================================================== affichage
    def set_project(self, project) -> None:
        self._loading = True
        try:
            for key, var in self.vars.items():
                var.set(getattr(project, key) or "")
            self.propagate.set(bool(project.setting("propagate_status")))
            self.base_label.configure(text=tr("gui.project.base_dir", path=project.base_dir))
            self.template_var.set(str(project.settings.get("report_template") or ""))
        finally:
            self._loading = False
        self.refresh_template_summary()
        self.fill()

    def refresh(self, result) -> None:
        super().refresh(result)
        self.fill_documents()
        self.fill_views()

    def fill(self) -> None:
        self.fill_documents()
        self.fill_links()
        self.fill_views()
        self.fill_types()

    def doc_state(self, alias: str) -> tuple[str, str, bool]:
        """(nombre d'éléments, état, en erreur) d'un document d'après le dernier résultat."""
        result = self.result
        if result is None or alias not in result.elements_by_doc:
            return "—", tr("gui.state.not_analysed"), False
        stat = next((s for s in result.doc_stats if s.alias == alias), None)
        count = str(len(result.graph.document_elements(alias)))
        if stat and stat.error:
            return count, tr("gui.state.error", error=stat.error), True
        return count, tr("gui.state.cache") if stat and stat.from_cache else tr("gui.state.ok"), False

    def fill_documents(self) -> None:
        self.documents.clear()
        for doc in self.project.documents:
            count, state, failed = self.doc_state(doc.alias)
            tags = ("error",) if failed else ()
            self.documents.tree.insert("", "end", iid=doc.alias, tags=tags,
                                       values=(doc.alias, doc.type, doc.path, count, state, doc.modifies,
                                               params_text(doc.params)))
        self.documents.tree.tag_configure("error", foreground="#c62828")
        aliases = [d.alias for d in self.project.documents]
        self.link_combos["downstream"].configure(values=aliases)
        self.link_combos["upstream"].configure(values=aliases)

    def fill_links(self) -> None:
        self.links.clear()
        for i, link in enumerate(self.project.links):
            self.links.tree.insert("", "end", iid=str(i), values=(link.downstream, link.kind, link.upstream))

    def fill_views(self) -> None:
        """Vues du projet avec le nombre d'éléments de leur périmètre d'après la dernière analyse."""
        from ..core.views import view_scope
        self.views.clear()
        full = getattr(self.app, "full_result", None)
        for i, view in enumerate(self.project.views):
            count = "—"
            if full is not None:
                try:
                    count = str(len(view_scope(full, view)))
                except ReqtrackError:
                    count = tr("gui.view.invalid")
            self.views.tree.insert("", "end", iid=str(i), values=(
                view.name, " ; ".join(c.label() for c in view.conditions), count))

    def fill_types(self) -> None:
        """Tous les types disponibles : ceux du projet, puis ceux des bibliothèques (en gris)."""
        self.types.clear()
        for name, entry in libs.available_types(self.project).items():
            dt = entry.item
            used = ", ".join(d.alias for d in self.project.documents if d.type == name)
            params = ", ".join(p.name + ("" if p.required else "?") for p in dt.params.values())
            self.types.tree.insert("", "end", iid=name, tags=("library",) if entry.library else (),
                                   values=(name, origin_label(entry.library), dt.role,
                                           dt.extractor or tr("gui.auto"), params, used))
        self.types.tree.tag_configure("library", foreground="#555")

    # ================================================================== informations
    def _info_changed(self, key: str) -> None:
        if self._loading:
            return
        value = self.vars[key].get()
        if getattr(self.project, key) != value:
            setattr(self.project, key, value)
            self.app.mark_modified()

    def _propagate_changed(self) -> None:
        self.project.settings["propagate_status"] = bool(self.propagate.get())
        self.app.mark_modified()

    # ================================================================== modèle de rapport (API)
    def _template_typed(self) -> None:
        if self._loading:
            return
        self._store_template(self.template_var.get().strip())
        self._template_debouncer.trigger()

    def _store_template(self, value: str) -> None:
        if value:
            self.project.settings["report_template"] = value
        else:
            self.project.settings.pop("report_template", None)
        self.app.mark_modified()

    def set_report_template(self, path: str | Path | None) -> str:
        """Modèle de document par défaut des rapports du projet (``None`` ou vide : aucun) ; le chemin
        est enregistré relatif au projet. Le modèle n'est jamais modifié."""
        value = portable_path(path, self.project.base_dir) if path else ""
        self._loading = True
        try:
            self.template_var.set(value)
        finally:
            self._loading = False
        self._store_template(value)
        self.refresh_template_summary()
        return value

    def refresh_template_summary(self) -> str:
        """Résumé du modèle par défaut (page de garde, champs, polices, accent, styles) ou son erreur."""
        self._template_debouncer.cancel()
        path = effective_template(self.project) if self.project.settings.get("report_template") else None
        if path is None:
            text, color = tr("gui.project.template_none"), "#555"
        else:
            try:
                text, color = load_template(path).summary(), "#333"
            except ReqtrackError as exc:
                text, color = str(exc), KO_COLOR
        self.template_summary.configure(text=text, fg=color)
        return text

    def create_report_template(self, path: str | Path) -> Path:
        """« Créer un modèle… » : modèle de départ écrit par la garde, puis déclaré modèle par défaut."""
        produced = create_template(path, self.project)
        self.set_report_template(produced)
        return produced

    def on_browse_template(self) -> None:
        path = self.app.dialogs.ask_open_file(self, tr("gui.project.template"), TEMPLATE_TYPES,
                                              str(self.project.base_dir))
        if path:
            self.set_report_template(path)

    def on_create_template(self) -> None:
        path = self.app.dialogs.ask_save_file(self, tr("gui.project.template_create"), TEMPLATE_TYPES,
                                              str(self.project.base_dir), "modele_rapport.docx", ".docx")
        if not path:
            return
        try:
            self.create_report_template(path)
        except (ReqtrackError, OSError) as exc:
            self.app.error(str(exc))

    def open_report_template(self) -> None:
        path = effective_template(self.project) if self.project.settings.get("report_template") else None
        if path is not None and path.exists():
            system.open_file(path)

    # ================================================================== documents (API)
    def _check_document(self, alias: str, doc_type: str, path: str, current: str | None = None,
                        modifies: str = "") -> None:
        if not alias.strip():
            raise ValueError(tr("val.alias_empty"))
        if alias != current and self.project.document(alias) is not None:
            raise ValueError(tr("val.alias_dup", alias=alias))
        if libs.find_type(self.project, doc_type) is None:
            raise ValueError(tr("val.type_unknown", type=doc_type))
        if not str(path).strip():
            raise ValueError(tr("gui.project.path_missing"))
        if modifies:
            target = self.project.document(modifies)
            if modifies in (alias, current):
                raise ValueError(tr("val.modifies_self"))
            if target is None:
                raise ValueError(tr("val.modifies_unknown", alias=modifies))
            if target.modifies:
                raise ValueError(tr("val.modifies_chain", alias=modifies))
            if current and any(current in (l.downstream, l.upstream) for l in self.project.links):
                raise ValueError(tr("val.modifier_linked", alias=current))
        if current and any(d.modifies == current for d in self.project.documents) and modifies:
            raise ValueError(tr("val.modifies_chain", alias=current))

    def check_params(self, doc_type: str, params: dict | None) -> dict:
        """Valeurs des paramètres d'un document, contrôlées par l'instanciation de son type."""
        params = {str(k): str(v) for k, v in (params or {}).items()}
        dt = libs.find_type(self.project, doc_type)
        if dt is None:
            raise ValueError(tr("val.type_unknown", type=doc_type))
        try:
            libs.instantiate(dt, params)
        except ProjectError as exc:
            raise ValueError(exc.message) from exc
        return params

    def default_type(self) -> str:
        return next(iter(libs.available_types(self.project)), "")

    def add_document(self, path: str | Path, alias: str | None = None, doc_type: str | None = None,
                     description: str = "", modifies: str = "", params: dict | None = None) -> DocumentRef:
        alias = alias or unique_name(Path(path).stem.upper().replace(" ", "_"),
                                     (d.alias for d in self.project.documents))
        doc_type = doc_type or self.default_type()
        self._check_document(alias, doc_type, str(path), modifies=modifies)
        params = self.check_params(doc_type, params)
        doc = DocumentRef(alias, portable_path(path, self.project.base_dir), doc_type, description, modifies,
                          params=params)
        self.project.documents.append(doc)
        self._changed()
        return doc

    def update_document(self, alias: str, new_alias: str | None = None, doc_type: str | None = None,
                        path: str | Path | None = None, description: str | None = None,
                        modifies: str | None = None, params: dict | None = None) -> DocumentRef:
        """Modifie un document ; sans ``params``, les valeurs que le nouveau type déclare sont gardées."""
        doc = self.project.document(alias)
        new_alias = new_alias if new_alias is not None else doc.alias
        doc_type = doc_type if doc_type is not None else doc.type
        if path is None:
            path_text = doc.path
        elif Path(path).is_absolute():
            path_text = portable_path(path, self.project.base_dir)
        else:
            path_text = str(path)
        modifies = modifies if modifies is not None else doc.modifies
        self._check_document(new_alias, doc_type, path_text, current=alias, modifies=modifies)
        if params is None:
            declared = libs.find_type(self.project, doc_type).params
            params = {k: v for k, v in doc.params.items() if k in declared}
        params = self.check_params(doc_type, params)
        if new_alias != alias:
            for link in self.project.links:
                link.downstream = new_alias if link.downstream == alias else link.downstream
                link.upstream = new_alias if link.upstream == alias else link.upstream
            for check in self.project.checks:
                check.documents = [new_alias if d == alias else d for d in check.documents]
            for view in self.project.views:
                for condition in view.conditions:
                    condition.document = new_alias if condition.document == alias else condition.document
            for other in self.project.documents:
                other.modifies = new_alias if other.modifies == alias else other.modifies
        doc.alias, doc.type, doc.path, doc.modifies, doc.params = new_alias, doc_type, path_text, modifies, params
        if description is not None:
            doc.description = description
        self._changed()
        return doc

    def remove_document(self, alias: str) -> None:
        self.project.documents = [d for d in self.project.documents if d.alias != alias]
        self.project.links = [l for l in self.project.links if alias not in (l.downstream, l.upstream)]
        for check in self.project.checks:
            check.documents = [d for d in check.documents if d != alias]
        for other in self.project.documents:         # ses modificateurs redeviennent indépendants
            other.modifies = "" if other.modifies == alias else other.modifies
        self._changed()

    def open_document(self, alias: str) -> Path:
        """Ouvre le document avec l'application du système (REQTRACK ne l'écrit jamais)."""
        path = self.project.resolve_path(self.project.document(alias))
        system.open_file(path)
        return path

    # ================================================================== liens (API)
    def add_link(self, downstream: str, upstream: str, kind: str = "couvre") -> Link:
        aliases = {d.alias for d in self.project.documents}
        if downstream not in aliases or upstream not in aliases:
            raise ValueError(tr("val.link_doc_unknown", alias=downstream if downstream not in aliases else upstream))
        if kind not in LINK_KINDS:
            raise ValueError(tr("val.link_kind", kind=kind, expected=", ".join(LINK_KINDS)))
        if downstream == upstream:
            raise ValueError(tr("gui.project.link_self"))
        for alias in (downstream, upstream):
            if self.project.document(alias).modifies:
                raise ValueError(tr("val.modifier_linked", alias=alias))
        if any((l.downstream, l.upstream, l.kind) == (downstream, upstream, kind) for l in self.project.links):
            raise ValueError(tr("gui.project.link_dup"))
        link = Link(downstream, upstream, kind)
        self.project.links.append(link)
        self._changed()
        return link

    def remove_link(self, index: int) -> None:
        del self.project.links[index]
        self._changed()

    # ================================================================== vues (API)
    def check_view(self, view: ViewSpec, current: str | None = None) -> None:
        """ValueError si la vue est inapplicable : nom vide ou déjà pris, aucune condition, document
        inconnu ou modificateur, attribut vide ou non déclaré, expression invalide."""
        if not view.name:
            raise ValueError(tr("val.view_name_empty"))
        if view.name != current and self.project.view(view.name) is not None:
            raise ValueError(tr("val.view_dup", name=view.name))
        problems = view_issues(self.project, [view])
        if problems:
            raise ValueError("; ".join(p.message for p in problems))

    def add_view(self, view: ViewSpec) -> ViewSpec:
        self.check_view(view)
        self.project.views.append(view)
        self._changed()
        return view

    def update_view(self, name: str, view: ViewSpec) -> ViewSpec:
        index = next(i for i, v in enumerate(self.project.views) if v.name == name)
        self.check_view(view, current=name)
        self.project.views[index] = view
        self._changed()
        return view

    def remove_view(self, name: str) -> None:
        self.project.views = [v for v in self.project.views if v.name != name]
        self._changed()

    # ================================================================== types (API)
    def add_type(self, dt: DocType) -> None:
        """Ajoute un type au projet ; un type de bibliothèque de même nom est alors masqué."""
        if dt.name in self.project.doc_types:
            raise ValueError(tr("gui.type.exists", name=dt.name))
        self.project.doc_types[dt.name] = dt
        self._changed()

    def is_project_type(self, name: str) -> bool:
        return name in self.project.doc_types

    def copy_type_to_project(self, name: str) -> DocType:
        """Copie un type de bibliothèque dans le projet, sous le même nom, pour l'adapter."""
        if self.is_project_type(name):
            return self.project.doc_types[name]
        dt = libs.find_type(self.project, name)
        if dt is None:
            raise ValueError(tr("val.type_unknown", type=name))
        dt = copy.deepcopy(dt)
        self.project.doc_types[name] = dt
        self._changed()
        return dt

    def replace_type(self, old_name: str, dt: DocType) -> None:
        if dt.name != old_name and dt.name in self.project.doc_types:
            raise ValueError(tr("gui.type.exists", name=dt.name))
        self.project.doc_types = {(dt.name if n == old_name else n): (dt if n == old_name else t)
                                  for n, t in self.project.doc_types.items()}
        for doc in self.project.documents:
            if doc.type == old_name:
                doc.type = dt.name
        self._changed()

    def duplicate_type(self, name: str) -> str:
        """Copie adaptable d'un type (du projet ou d'une bibliothèque) sous un nouveau nom."""
        dt = copy.deepcopy(libs.find_type(self.project, name))
        dt.name = unique_name(f"{name}_copie", libs.available_types(self.project))
        self.project.doc_types[dt.name] = dt
        self._changed()
        return dt.name

    def type_users(self, name: str) -> list[str]:
        """Alias des documents qui utilisent le type ``name``."""
        return [d.alias for d in self.project.documents if d.type == name]

    def adapted_type(self, alias: str, only_this: bool = True) -> DocType:
        """Copie de travail du type du document ``alias``, à adapter puis à enregistrer par
        ``adapt_document_type``. Pour ce document seul, si d'autres documents utilisent le type, la copie
        reçoit un nouveau nom ``<type>_<alias>`` ; sinon elle garde le nom du type."""
        doc = self.project.document(alias)
        dt = libs.find_type(self.project, doc.type)
        if dt is None:
            raise ValueError(tr("val.type_unknown", type=doc.type))
        dt = copy.deepcopy(dt)
        if only_this and len(self.type_users(doc.type)) > 1:
            dt.name = unique_name(f"{doc.type}_{alias}", libs.available_types(self.project))
        return dt

    def adapt_document_type(self, alias: str, dt: DocType, only_this: bool = True) -> str:
        """Enregistre ``dt``, type adapté du document ``alias`` : pour ce document seul (nouveau type du
        projet) ou pour tous les documents de son type (type du projet remplacé, ou type de bibliothèque
        copié dans le projet, qu'il masque). Rend le nom du type."""
        doc = self.project.document(alias)
        old = doc.type
        users = self.type_users(old)
        targets = [alias] if only_this and len(users) > 1 else users
        if targets == users and self.is_project_type(old):
            self.replace_type(old, dt)
            return dt.name
        if dt.name in self.project.doc_types or (len(targets) < len(users) and dt.name == old):
            raise ValueError(tr("gui.type.exists", name=dt.name))
        self.project.doc_types[dt.name] = dt
        for d in self.project.documents:
            if d.alias in targets:
                d.type = dt.name
        self._changed()
        return dt.name

    def adapt_type_editor(self, alias: str, only_this: bool = True, modal: bool = True) -> DocTypeEditor:
        """Éditeur ouvert sur la copie de travail du type du document, page « Attributs », avec
        l'attribut du verdict choisi s'il existe, sinon le premier attribut."""
        doc = self.project.document(alias)
        dt = self.adapted_type(alias, only_this)
        if dt.name == doc.type:                  # même nom : seul l'ancien type peut porter ce nom
            others = [n for n in self.project.doc_types if n != doc.type]
        else:                                    # copie propre au document : aucun nom déjà pris
            others = [*self.project.doc_types, doc.type]
        editor = DocTypeEditor(self, dt, others, self.project, self.app.dialogs, modal=modal, document=doc)
        names = [a.name for a in dt.attributes]
        if names:
            editor.show_rule(editor.attributes, names.index(dt.verdict_attribute)
                             if dt.verdict_attribute in names else 0)
        else:
            editor.pages.select(editor.rule_lists[editor.attributes])
        return editor

    def remove_type(self, name: str) -> None:
        """Retire un type du projet ; s'il masquait un type de bibliothèque, ce dernier reprend sa place."""
        if not self.is_project_type(name):
            raise ValueError(tr("gui.library.type_readonly", name=name,
                                origin=origin_label(libs.type_origin(self.project, name))))
        used = [d.alias for d in self.project.documents if d.type == name]
        fallback = any(name in lib.doc_types for lib in libs.libraries(self.project))
        if used and not fallback:
            raise ValueError(tr("gui.type.used", name=name, documents=", ".join(used)))
        del self.project.doc_types[name]
        self._changed()

    # ================================================================== bibliothèques (API)
    def set_libraries(self, entries: list[str]) -> None:
        """Remplace la liste des bibliothèques déclarées puis les recharge."""
        if list(entries) == list(self.project.libraries):
            return
        self.project.libraries = list(entries)
        libs.load_libraries(self.project)
        self._changed()

    def libraries_dialog(self, modal: bool = True) -> LibrariesDialog:
        return LibrariesDialog(self, self.project, self.app.dialogs, modal=modal)

    def _changed(self) -> None:
        self.app.project_edited(self)
        self.fill()

    # ================================================================== boutons
    def _selected(self, tree: ScrolledTree) -> str | None:
        sel = tree.tree.selection()
        return sel[0] if sel else None

    def _guarded(self, func, *args):
        try:
            return func(*args)
        except ValueError as exc:
            self.app.error(str(exc))
            return None

    def document_dialog(self, doc: DocumentRef | None = None, path: str = "", modal: bool = True) -> FormDialog:
        fields = (("alias", tr("gui.col.alias"), "entry"),
                  ("type", tr("report.col.type"), "readonly", list(libs.available_types(self.project))),
                  ("path", tr("report.col.path"), "file", document_filetypes()),
                  ("description", tr("gui.project.description"), "entry"),
                  ("modifies", tr("gui.project.modifies"), "readonly",
                   [""] + [d.alias for d in self.project.documents if doc is None or d.alias != doc.alias]))
        if doc is not None:
            values = {"alias": doc.alias, "type": doc.type, "path": doc.path, "description": doc.description,
                      "modifies": doc.modifies}
        else:
            values = {"alias": unique_name(Path(path).stem.upper().replace(" ", "_"),
                                           (d.alias for d in self.project.documents)) if path else "",
                      "type": self.default_type(), "path": path, "modifies": ""}
        current = doc.alias if doc else None
        dialog = FormDialog(self, tr("gui.project.document"), fields, values, self.app.dialogs,
                            lambda v: self._check_document(v["alias"], v["type"], v["path"], current,
                                                           v.get("modifies") or ""), modal,
                            base_dir=self.project.base_dir)
        return dialog

    def view_dialog(self, view: ViewSpec | None = None, modal: bool = True) -> FormDialog:
        """Formulaire d'une vue : nom, description, éléments sans l'attribut, puis une ligne
        (document, attribut, expression) par condition, plus une ligne vide pour en ajouter une."""
        docs = [""] + [d.alias for d in self.project.documents if not d.modifies]
        types = [libs.find_type(self.project, d.type) for d in self.project.documents]
        attributes = sorted({a.name for dt in types if dt is not None for a in dt.attributes})
        conditions = list(view.conditions) if view is not None else []
        fields = [("name", tr("gui.view.name"), "entry"), ("description", tr("gui.project.description"), "entry"),
                  ("include_missing", tr("gui.view.include_missing"), "check")]
        values = {"name": view.name, "description": view.description,
                  "include_missing": view.include_missing} if view is not None else {}
        for n in range(1, max(2, len(conditions) + 1) + 1):
            fields += [(f"document{n}", tr("gui.view.document", n=n), "readonly", docs),
                       (f"attribute{n}", tr("gui.view.attribute", n=n), "combo", attributes),
                       (f"pattern{n}", tr("gui.view.pattern", n=n), "entry")]
            if n <= len(conditions):
                c = conditions[n - 1]
                values.update({f"document{n}": c.document, f"attribute{n}": c.attribute, f"pattern{n}": c.pattern})
        current = view.name if view is not None else None
        return FormDialog(self, tr("gui.project.view"), fields, values, self.app.dialogs,
                          lambda v: self.check_view(self.view_from_values(v), current), modal)

    def view_from_values(self, values: dict) -> ViewSpec:
        """Vue décrite par les valeurs du formulaire ; une ligne sans document est ignorée."""
        conditions = []
        n = 1
        while f"document{n}" in values:
            doc = str(values.get(f"document{n}") or "").strip()
            if doc:
                conditions.append(ViewCondition(doc, str(values.get(f"attribute{n}") or "").strip(),
                                                str(values.get(f"pattern{n}") or "")))
            n += 1
        return ViewSpec(str(values.get("name") or "").strip(), conditions,
                        str(values.get("description") or "").strip(), bool(values.get("include_missing")))

    def params_dialog(self, doc_type: str, values: dict | None = None, modal: bool = True) -> ParamDialog | None:
        """Dialogue des valeurs de paramètres d'un type (None si le type n'en déclare pas)."""
        dt = libs.find_type(self.project, doc_type)
        if dt is None or not dt.params:
            return None
        return ParamDialog(self, tr("gui.library.params_title", type=doc_type), type_param_specs(dt),
                           values, modal=modal)

    def ask_params(self, doc_type: str, values: dict | None = None) -> dict | None:
        """Valeurs saisies, réduites à celles qui diffèrent du défaut ; None si abandon."""
        dialog = self.params_dialog(doc_type, values)
        if dialog is None:
            return {}
        result = dialog.show()
        if result is None:
            return None
        dt = libs.find_type(self.project, doc_type)
        return {k: str(v) for k, v in result.items() if k in dt.params and str(v) != dt.params[k].default}

    def on_add_document(self) -> None:
        path = self.app.dialogs.ask_open_file(self, tr("gui.project.add_document"), document_filetypes(),
                                             str(self.project.base_dir))
        if not path:
            return
        values = self.document_dialog(path=path).show()
        if not values:
            return
        params = self.ask_params(values["type"])
        if params is not None:
            self._guarded(self.add_document, values["path"], values["alias"], values["type"], values["description"],
                          values.get("modifies") or "", params)

    def on_edit_document(self) -> None:
        alias = self._selected(self.documents)
        if alias is None:
            return
        doc = self.project.document(alias)
        values = self.document_dialog(doc).show()
        if not values:
            return
        params = self.ask_params(values["type"], doc.params) if values["type"] != doc.type else None
        if values["type"] != doc.type and params is None:
            return
        self._guarded(self.update_document, alias, values["alias"], values["type"], values["path"],
                      values["description"], values.get("modifies") or "", params)

    def on_document_params(self) -> None:
        alias = self._selected(self.documents)
        if alias is None:
            return
        doc = self.project.document(alias)
        dt = libs.find_type(self.project, doc.type)
        if dt is None or not dt.params:
            self.app.dialogs.show_info(self, tr("gui.btn.params"), tr("gui.library.no_params", type=doc.type))
            return
        params = self.ask_params(doc.type, doc.params)
        if params is not None:
            self._guarded(lambda: self.update_document(alias, params=params))

    def on_adapt_type(self) -> None:
        alias = self._selected(self.documents)
        if alias is None:
            return
        doc = self.project.document(alias)
        users = self.type_users(doc.type)
        only_this = True
        if len(users) > 1:
            copy_name = unique_name(f"{doc.type}_{alias}", libs.available_types(self.project))
            note = "" if self.is_project_type(doc.type) else tr("gui.project.adapt_library_note")
            answer = self.app.dialogs.ask_yes_no_cancel(
                self, tr("gui.project.adapt_title", type=doc.type),
                tr("gui.project.adapt_question", type=doc.type, documents=", ".join(users), alias=alias,
                   copy=copy_name, note=note))
            if answer is None:
                return
            only_this = bool(answer)
        editor = self._guarded(self.adapt_type_editor, alias, only_this)
        if editor is None:
            return
        dt = editor.show()
        if dt is not None:
            self._guarded(self.adapt_document_type, alias, dt, only_this)

    def on_remove_document(self) -> None:
        alias = self._selected(self.documents)
        if alias and self.app.dialogs.ask_yes_no(self, tr("gui.btn.remove"), tr("gui.project.remove_doc", alias=alias)):
            self.remove_document(alias)

    def on_open_document(self) -> None:
        alias = self._selected(self.documents)
        if alias:
            self.open_document(alias)

    def on_show_document(self) -> None:
        alias = self._selected(self.documents)
        if alias:
            self.app.show_document(alias)

    def on_add_view(self) -> None:
        values = self.view_dialog().show()
        if values is not None:
            self._guarded(self.add_view, self.view_from_values(values))

    def on_edit_view(self) -> None:
        iid = self._selected(self.views)
        if iid is None:
            return
        view = self.project.views[int(iid)]
        values = self.view_dialog(view).show()
        if values is not None:
            self._guarded(self.update_view, view.name, self.view_from_values(values))

    def on_remove_view(self) -> None:
        iid = self._selected(self.views)
        if iid is not None:
            self.remove_view(self.project.views[int(iid)].name)

    def on_add_link(self) -> None:
        v = {k: var.get() for k, var in self.link_vars.items()}
        self._guarded(self.add_link, v["downstream"], v["upstream"], v["kind"])

    def on_remove_link(self) -> None:
        index = self._selected(self.links)
        if index is not None:
            self.remove_link(int(index))

    def type_editor(self, name: str | None = None, modal: bool = True) -> DocTypeEditor:
        """Éditeur d'un type du projet (un type de bibliothèque est d'abord copié par ``on_edit_type``)."""
        dt = self.project.doc_types.get(name) if name else None
        others = [n for n in self.project.doc_types if n != name]
        return DocTypeEditor(self, dt, others, self.project, self.app.dialogs, modal=modal)

    def on_new_type(self) -> None:
        dt = self.type_editor().show()
        if dt is not None:
            self._guarded(self.add_type, dt)

    def on_edit_type(self) -> None:
        name = self._selected(self.types)
        if name is None:
            return
        if not self.is_project_type(name):
            origin = origin_label(libs.type_origin(self.project, name))
            if not self.app.dialogs.ask_yes_no(self, tr("gui.library.copy_type_title"),
                                               tr("gui.library.copy_type", name=name, origin=origin)):
                return
            self.copy_type_to_project(name)
        dt = self.type_editor(name).show()
        if dt is not None:
            self._guarded(self.replace_type, name, dt)

    def on_duplicate_type(self) -> None:
        name = self._selected(self.types)
        if name:
            self.duplicate_type(name)

    def on_remove_type(self) -> None:
        name = self._selected(self.types)
        if name:
            self._guarded(self.remove_type, name)

    def on_libraries(self) -> None:
        entries = self.libraries_dialog().show()
        if entries is not None:
            self.set_libraries(entries)
