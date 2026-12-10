"""Onglet Projet (SDD_REQTRACK_FR_0440_a).

Édite le modèle de projet en mémoire (enregistré en YAML par l'application) : informations,
documents déclarés, liens et types de documents. Aucun document n'est ouvert en écriture :
« Ouvrir » délègue à l'application associée du système.
"""
from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .. import system
from ..core.model import LINK_KINDS, DocType, DocumentRef, Link
from ..i18n import tr
from .base import Tab
from .doctype_editor import DocTypeEditor
from .widgets import PAD, FormDialog, ScrolledTree, document_filetypes


def portable_path(path: str | Path, base: Path) -> str:
    """Chemin relatif au répertoire du projet s'il s'y trouve, absolu sinon."""
    target = Path(path).expanduser().resolve()
    try:
        return target.relative_to(Path(base).resolve()).as_posix()
    except ValueError:
        return str(target)


def unique_name(base: str, existing) -> str:
    existing = set(existing)
    if base not in existing:
        return base
    n = 2
    while f"{base}_{n}" in existing:
        n += 1
    return f"{base}_{n}"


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
        bottom.columnconfigure(0, weight=1)
        bottom.columnconfigure(1, weight=1)
        bottom.rowconfigure(0, weight=1)
        self._build_links(bottom).grid(row=0, column=0, sticky="nsew", padx=(0, PAD))
        self._build_types(bottom).grid(row=0, column=1, sticky="nsew")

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

    def _buttons(self, parent, items) -> ttk.Frame:
        frame = ttk.Frame(parent)
        for key, func in items:
            ttk.Button(frame, text=tr(f"gui.btn.{key}"), command=func).pack(side="top", fill="x", pady=1)
        return frame

    def _build_documents(self, parent) -> ttk.LabelFrame:
        box = ttk.LabelFrame(parent, text=tr("gui.project.documents"), padding=PAD)
        cols = [("alias", tr("gui.col.alias"), 90), ("type", tr("report.col.type"), 110),
                ("path", tr("report.col.path"), 320), ("elements", tr("report.col.elements"), 70),
                ("state", tr("gui.col.state"), 220), ("modifies", tr("gui.col.modifies"), 80)]
        self.documents = ScrolledTree(box, cols, height=8)
        self.documents.pack(side="left", fill="both", expand=True)
        self.documents.tree.bind("<Double-1>", lambda _e: self.on_edit_document())
        self._buttons(box, (("add", self.on_add_document), ("edit", self.on_edit_document),
                            ("remove", self.on_remove_document), ("open", self.on_open_document),
                            ("show", self.on_show_document))).pack(side="left", fill="y", padx=PAD)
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
            combo = ttk.Combobox(form, textvariable=self.link_vars[key], state="readonly", width=12,
                                 values=LINK_KINDS if key == "kind" else ())
            combo.grid(row=0, column=i, padx=1)
            self.link_combos[key] = combo
        ttk.Button(form, text=tr("gui.btn.add"), command=self.on_add_link).grid(row=0, column=3, padx=PAD)
        ttk.Button(form, text=tr("gui.btn.remove"), command=self.on_remove_link).grid(row=0, column=4)
        return box

    def _build_types(self, parent) -> ttk.LabelFrame:
        box = ttk.LabelFrame(parent, text=tr("gui.project.types"), padding=PAD)
        self.types = ScrolledTree(box, [("name", tr("gui.col.name"), 130), ("role", tr("report.col.role"), 90),
                                        ("extractor", tr("gui.col.extractor"), 90),
                                        ("used", tr("gui.col.used"), 120)], height=6)
        self.types.pack(side="left", fill="both", expand=True)
        self.types.tree.bind("<Double-1>", lambda _e: self.on_edit_type())
        self._buttons(box, (("new", self.on_new_type), ("edit", self.on_edit_type),
                            ("duplicate", self.on_duplicate_type), ("remove", self.on_remove_type),
                            ("import", self.app.import_types), ("export", self.app.export_types))
                      ).pack(side="left", fill="y", padx=PAD)
        return box

    # ================================================================== affichage
    def set_project(self, project) -> None:
        self._loading = True
        try:
            for key, var in self.vars.items():
                var.set(getattr(project, key) or "")
            self.propagate.set(bool(project.setting("propagate_status")))
            self.base_label.configure(text=tr("gui.project.base_dir", path=project.base_dir))
        finally:
            self._loading = False
        self.fill()

    def refresh(self, result) -> None:
        super().refresh(result)
        self.fill_documents()

    def fill(self) -> None:
        self.fill_documents()
        self.fill_links()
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
            self.documents.tree.insert("", "end", iid=doc.alias,
                                       values=(doc.alias, doc.type, doc.path, count, state, doc.modifies), tags=tags)
        self.documents.tree.tag_configure("error", foreground="#c62828")
        aliases = [d.alias for d in self.project.documents]
        self.link_combos["downstream"].configure(values=aliases)
        self.link_combos["upstream"].configure(values=aliases)

    def fill_links(self) -> None:
        self.links.clear()
        for i, link in enumerate(self.project.links):
            self.links.tree.insert("", "end", iid=str(i), values=(link.downstream, link.kind, link.upstream))

    def fill_types(self) -> None:
        self.types.clear()
        for name, dt in self.project.doc_types.items():
            used = ", ".join(d.alias for d in self.project.documents if d.type == name)
            self.types.tree.insert("", "end", iid=name, values=(name, dt.role, dt.extractor or tr("gui.auto"), used))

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

    # ================================================================== documents (API)
    def _check_document(self, alias: str, doc_type: str, path: str, current: str | None = None,
                        modifies: str = "") -> None:
        if not alias.strip():
            raise ValueError(tr("val.alias_empty"))
        if alias != current and self.project.document(alias) is not None:
            raise ValueError(tr("val.alias_dup", alias=alias))
        if doc_type not in self.project.doc_types:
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

    def add_document(self, path: str | Path, alias: str | None = None, doc_type: str | None = None,
                     description: str = "", modifies: str = "") -> DocumentRef:
        alias = alias or unique_name(Path(path).stem.upper().replace(" ", "_"),
                                     (d.alias for d in self.project.documents))
        doc_type = doc_type or next(iter(self.project.doc_types), "")
        self._check_document(alias, doc_type, str(path), modifies=modifies)
        doc = DocumentRef(alias, portable_path(path, self.project.base_dir), doc_type, description, modifies)
        self.project.documents.append(doc)
        self._changed()
        return doc

    def update_document(self, alias: str, new_alias: str | None = None, doc_type: str | None = None,
                        path: str | Path | None = None, description: str | None = None,
                        modifies: str | None = None) -> DocumentRef:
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
        if new_alias != alias:
            for link in self.project.links:
                link.downstream = new_alias if link.downstream == alias else link.downstream
                link.upstream = new_alias if link.upstream == alias else link.upstream
            for check in self.project.checks:
                check.documents = [new_alias if d == alias else d for d in check.documents]
            for other in self.project.documents:
                other.modifies = new_alias if other.modifies == alias else other.modifies
        doc.alias, doc.type, doc.path, doc.modifies = new_alias, doc_type, path_text, modifies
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

    # ================================================================== types (API)
    def add_type(self, dt: DocType) -> None:
        if dt.name in self.project.doc_types:
            raise ValueError(tr("gui.type.exists", name=dt.name))
        self.project.doc_types[dt.name] = dt
        self._changed()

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
        dt = copy.deepcopy(self.project.doc_types[name])
        dt.name = unique_name(f"{name}_copie", self.project.doc_types)
        self.project.doc_types[dt.name] = dt
        self._changed()
        return dt.name

    def remove_type(self, name: str) -> None:
        used = [d.alias for d in self.project.documents if d.type == name]
        if used:
            raise ValueError(tr("gui.type.used", name=name, documents=", ".join(used)))
        del self.project.doc_types[name]
        self._changed()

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
                  ("type", tr("report.col.type"), "readonly", list(self.project.doc_types)),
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
                      "type": next(iter(self.project.doc_types), ""), "path": path, "modifies": ""}
        current = doc.alias if doc else None
        dialog = FormDialog(self, tr("gui.project.document"), fields, values, self.app.dialogs,
                            lambda v: self._check_document(v["alias"], v["type"], v["path"], current,
                                                           v.get("modifies") or ""), modal,
                            base_dir=self.project.base_dir)
        return dialog

    def on_add_document(self) -> None:
        if not self.project.doc_types:
            self.app.error(tr("gui.project.no_type"))
            return
        path = self.app.dialogs.ask_open_file(self, tr("gui.project.add_document"), document_filetypes(),
                                             str(self.project.base_dir))
        if not path:
            return
        values = self.document_dialog(path=path).show()
        if values:
            self._guarded(self.add_document, values["path"], values["alias"], values["type"], values["description"],
                          values.get("modifies") or "")

    def on_edit_document(self) -> None:
        alias = self._selected(self.documents)
        if alias is None:
            return
        values = self.document_dialog(self.project.document(alias)).show()
        if values:
            self._guarded(self.update_document, alias, values["alias"], values["type"], values["path"],
                          values["description"], values.get("modifies") or "")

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

    def on_add_link(self) -> None:
        v = {k: var.get() for k, var in self.link_vars.items()}
        self._guarded(self.add_link, v["downstream"], v["upstream"], v["kind"])

    def on_remove_link(self) -> None:
        index = self._selected(self.links)
        if index is not None:
            self.remove_link(int(index))

    def type_editor(self, name: str | None = None, modal: bool = True) -> DocTypeEditor:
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
