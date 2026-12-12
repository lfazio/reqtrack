"""Thème de l'interface (SDD_REQTRACK_NFR_0100_a).

Seul module à connaître la bibliothèque de thèmes ttkbootstrap, facultative. Il ne remplace pas les
classes des widgets : les onglets restent écrits avec ``tkinter.ttk``, et le thème construit les
styles de base de chaque classe. Bibliothèque absente ou en échec : thème standard de Tk.
"""
from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk

from ..compat import require
from ..errors import MissingDependencyError

logger = logging.getLogger(__name__)

STANDARD = "standard"
DEFAULT_THEME = "bootstrap-light"
# thèmes clairs seulement : les couleurs porteuses de sens des vues (statuts, couverture,
# conformité) sont choisies pour un fond clair
LIGHT_THEMES = ("bootstrap-light", "pulse-light", "minty-light", "sandstone-light", "united-light",
                "nord-light", "solarized-light")
# classes ttkbootstrap dont un exemplaire éphémère construit le style de base (orientations comprises)
_BASE_WIDGETS = ("Button", "Checkbutton", "Combobox", "Entry", "Frame", "Label", "Labelframe",
                 "Menubutton", "Notebook", "Radiobutton", "Separator", "Sizegrip", "Spinbox", "Treeview")
_ORIENTED_WIDGETS = ("Panedwindow", "Progressbar", "Scale", "Scrollbar")
# widgets Tk ordinaires dont le fond suit celui du thème quand ils n'ont pas de couleur propre
_TK_CLASSES = ("Toplevel", "Frame", "Label", "Canvas")


def _bootstrap():
    """Module ttkbootstrap, ou ``None`` s'il n'est pas installé."""
    try:
        return require("ttkbootstrap")
    except MissingDependencyError:
        return None


def available() -> bool:
    return _bootstrap() is not None


def theme_names() -> list[str]:
    """Thèmes proposés : le thème standard, puis les thèmes clairs si la bibliothèque est présente."""
    return [STANDARD, *LIGHT_THEMES] if available() else [STANDARD]


def current_theme(root: tk.Misc) -> str:
    return getattr(root, "_reqtrack_theme", STANDARD)


def apply_theme(root: tk.Tk, name: str = DEFAULT_THEME) -> str:
    """Applique le thème ``name`` à la fenêtre principale ``root`` et retourne le thème appliqué.

    Un nom inconnu donne le thème par défaut ; un échec (bibliothèque absente, erreur Tcl) le thème
    standard, avec un avertissement au journal."""
    style = ttk.Style(root)
    if not hasattr(root, "_reqtrack_standard"):            # thème et fond d'origine, relevés une fois
        root._reqtrack_standard = (style.theme_use(), root.cget("background"))
    if name not in LIGHT_THEMES and name != STANDARD:
        name = DEFAULT_THEME
    applied = STANDARD
    if name != STANDARD:
        try:
            background = _apply_bootstrap(root, name)
            applied = name
        except Exception as exc:          # bibliothèque absente ou défaillante : jamais bloquant
            logger.warning("thème « %s » non appliqué (%s) : thème standard", name, exc)
    if applied == STANDARD:
        theme, background = root._reqtrack_standard
        style.theme_use(theme)
    _set_background(root, background)
    root._reqtrack_theme = applied
    return applied


def _keep_tk_widgets(root: tk.Misc) -> None:
    """Soustrait les widgets Tk ordinaires au repeint de ttkbootstrap (option ``autostyle=False``).

    À chaque changement de thème, ttkbootstrap repeint tous les widgets de la fenêtre, y compris les
    widgets Tk : il en remplacerait les couleurs porteuses de sens (message d'erreur en rouge, fond
    des vues dessinées, rendu des textes). Le thème ne s'applique donc qu'aux widgets ttk ; le fond
    des widgets Tk sans couleur propre est aligné par :func:`_set_background`."""
    stack = [root]
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        if not isinstance(widget, ttk.Widget):
            widget._tb_no_autostyle = True


def _apply_bootstrap(root: tk.Tk, name: str) -> str:
    tb = require("ttkbootstrap")
    _keep_tk_widgets(root)
    # ttkbootstrap crée son style (singleton) et ses images sur la racine par défaut de tkinter :
    # celle-ci désigne la fenêtre le temps de la construction, et le singleton d'une autre
    # fenêtre (détruite, ou précédente dans les essais) est remplacé
    previous = getattr(tk, "_default_root", None)
    tk._default_root = root
    try:
        style = tb.Style.instance
        if style is None or style.master is not root:
            tb.Style.instance = None
            style = tb.Style(name)
        else:
            style.theme_use(name)
        for cls in _BASE_WIDGETS:
            getattr(tb, cls)(root).destroy()
        for cls in _ORIENTED_WIDGETS:
            for orient in ("horizontal", "vertical"):
                getattr(tb, cls)(root, orient=orient).destroy()
        return style.colors.bg
    finally:
        tk._default_root = previous


def _set_background(root: tk.Tk, background: str) -> None:
    """Fond de la fenêtre et des widgets Tk ordinaires sans couleur propre : base d'options pour les
    widgets à venir, parcours des widgets existants lors d'un changement de thème."""
    # au premier appel, les widgets créés avant le thème portent le fond d'origine de Tk
    old = getattr(root, "_reqtrack_background", root._reqtrack_standard[1])
    for cls in _TK_CLASSES:
        root.option_add(f"*{cls}.background", background)
    stack = [root]
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        # la fenêtre principale peut avoir son propre nom de classe (« Reqtrack ») : désignée à part
        if widget is root or (widget.winfo_class() in _TK_CLASSES and widget.cget("background") == old):
            widget.configure(background=background)
    root._reqtrack_background = background
