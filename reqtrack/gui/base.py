"""Classe de base des onglets (SDD_REQTRACK_FR_0430_a)."""
from __future__ import annotations

from tkinter import ttk

from .widgets import PAD


class Tab(ttk.Frame):
    """Onglet du carnet principal.

    ``set_project`` est appelé à chaque changement de projet (ouverture, nouveau, import) ;
    ``refresh`` reçoit le dernier résultat d'analyse (ou None). L'application ne rafraîchit
    que l'onglet visible ; les autres le sont lorsqu'ils deviennent visibles.
    """

    key = ""
    title_key = ""

    def __init__(self, master, app) -> None:
        super().__init__(master, padding=PAD)
        self.app = app
        self.result = None

    @property
    def project(self):
        return self.app.project

    def set_project(self, project) -> None:
        """Projet courant modifié ou remplacé."""

    def project_edited(self) -> None:
        """Projet courant modifié par un autre onglet (documents, types, liens)."""

    def refresh(self, result) -> None:
        self.result = result
