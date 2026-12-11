"""Dialogue des bibliothèques d'un projet (SDD_REQTRACK_FR_0670_a).

Liste les bibliothèques déclarées dans l'ordre de résolution (fichier, nom, version, nombre de
types et de vérifications, état), puis la bibliothèque standard, toujours consultée en dernier.
Ajouter, Retirer, Monter et Descendre modifient une copie de la liste ; OK la rend
(``result``), que l'onglet Projet applique au projet. Les fichiers ne sont que lus.
"""
from __future__ import annotations

from tkinter import ttk

from ..core import library as libs
from ..errors import ProjectError
from ..i18n import tr
from .widgets import PAD, Dialogs, ModalDialog, ScrolledTree, portable_path

LIBRARY_TYPES = (("YAML", "*.yaml *.yml"), ("*", "*"))
STANDARD_IID = "standard"


class LibrariesDialog(ModalDialog):
    """``result`` : liste des chemins de bibliothèques, tels qu'ils seront écrits dans le projet."""

    def __init__(self, master, project, dialogs: Dialogs | None = None, modal: bool = True) -> None:
        super().__init__(master, tr("gui.library.title"), modal)
        self.project = project
        self.dialogs = dialogs or Dialogs()
        self.entries: list[str] = list(project.libraries)
        self.geometry("960x360")
        ttk.Label(self.body, text=tr("gui.library.help"), foreground="#555", wraplength=920,
                  justify="left").pack(fill="x", pady=(0, PAD))
        row = ttk.Frame(self.body)
        row.pack(fill="both", expand=True)
        buttons = ttk.Frame(row)                       # placés d'abord : toujours visibles
        buttons.pack(side="right", fill="y", padx=(PAD, 0))
        self.view = ScrolledTree(row, [("file", tr("gui.library.file"), 220), ("name", tr("gui.col.name"), 140),
                                       ("version", tr("gui.project.version"), 60),
                                       ("types", tr("gui.library.types"), 50),
                                       ("checks", tr("gui.library.checks"), 90),
                                       ("state", tr("gui.col.state"), 200)], height=8)
        self.view.pack(side="left", fill="both", expand=True)
        for key, func in (("add", self.on_add), ("remove", self.on_remove),
                          ("up", lambda: self.on_move(-1)), ("down", lambda: self.on_move(1))):
            ttk.Button(buttons, text=tr(f"gui.btn.{key}"), command=func).pack(fill="x", pady=1)
        self.fill()

    # ------------------------------------------------------------------ affichage
    def describe(self, entry: str) -> tuple:
        """(nom, version, types, vérifications, état) d'une bibliothèque, lue sans être retenue."""
        try:
            lib = libs.load_library(libs.library_path(self.project, entry))
        except ProjectError as exc:
            return "", "", "", "", tr("gui.library.state_error", error=exc)
        return lib.label, lib.version, len(lib.doc_types), len(lib.checks), tr("gui.library.state_ok")

    def fill(self, select: int | None = None) -> None:
        self.view.clear()
        for i, entry in enumerate(self.entries):
            values = self.describe(entry)
            tags = ("error",) if values[4] != tr("gui.library.state_ok") else ()
            self.view.tree.insert("", "end", iid=str(i), values=(entry, *values), tags=tags)
        std = libs.standard_library()
        self.view.tree.insert("", "end", iid=STANDARD_IID, tags=("standard",),
                              values=(tr("gui.library.builtin"), std.label, std.version, len(std.doc_types),
                                      len(std.checks), tr("gui.library.always")))
        self.view.tree.tag_configure("error", foreground="#c62828")
        self.view.tree.tag_configure("standard", foreground="#555")
        if select is not None:
            self.view.tree.selection_set(str(select))

    def selected(self) -> int | None:
        sel = self.view.tree.selection()
        return int(sel[0]) if sel and sel[0] != STANDARD_IID else None

    # ------------------------------------------------------------------ API
    def add_library(self, path) -> str:
        """Ajoute une bibliothèque (chemin relatif au projet s'il s'y trouve) ; ValueError si illisible."""
        entry = portable_path(path, self.project.base_dir)
        if entry in self.entries:
            raise ValueError(tr("gui.library.dup", path=entry))
        try:
            libs.load_library(libs.library_path(self.project, entry))
        except ProjectError as exc:
            raise ValueError(str(exc)) from exc
        self.entries.append(entry)
        self.fill(len(self.entries) - 1)
        return entry

    def remove(self, index: int) -> None:
        del self.entries[index]
        self.fill()

    def move(self, index: int, delta: int) -> int:
        target = max(0, min(len(self.entries) - 1, index + delta))
        self.entries.insert(target, self.entries.pop(index))
        self.fill(target)
        return target

    def validate(self) -> list[str]:
        return list(self.entries)

    # ------------------------------------------------------------------ boutons
    def on_add(self) -> None:
        path = self.dialogs.ask_open_file(self, tr("gui.library.add"), LIBRARY_TYPES, str(self.project.base_dir))
        if not path:
            return
        try:
            self.add_library(path)
        except ValueError as exc:
            self.error_label.configure(text=str(exc))
            return
        self.error_label.configure(text="")

    def on_remove(self) -> None:
        index = self.selected()
        if index is not None:
            self.remove(index)

    def on_move(self, delta: int) -> None:
        index = self.selected()
        if index is not None:
            self.move(index, delta)
