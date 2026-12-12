"""TU_REQTRACK_0560_a — thème de l'interface (SDD_REQTRACK_NFR_0100_a)."""
from __future__ import annotations

import logging
import time

import pytest

pytest.importorskip("tkinter")
tb = pytest.importorskip("ttkbootstrap")

import tkinter as tk                                     # noqa: E402
from tkinter import ttk                                  # noqa: E402

from reqtrack.core.project_io import load_preferences   # noqa: E402
from reqtrack.errors import MissingDependencyError      # noqa: E402
from reqtrack.gui import theme                           # noqa: E402
from reqtrack.i18n import tr                             # noqa: E402


def test_TU_REQTRACK_0560_a_apply_each_theme(tk_root):
    root = tk_root
    style = ttk.Style(root)
    original, background = style.theme_use(), root.cget("background")
    standard_layout = style.layout("TCheckbutton")
    plain = tk.Label(root)                                # sans couleur propre : suit le thème
    red = tk.Label(root, background="#ff0000")            # couleur explicite : conservée
    canvas = tk.Canvas(root, background="white")
    assert theme.available() and theme.theme_names() == [theme.STANDARD, *theme.LIGHT_THEMES]
    assert theme.current_theme(root) == theme.STANDARD
    # 1. chaque thème clair : thème Tk en usage, styles de base construits, fonds alignés
    for name in theme.LIGHT_THEMES:
        start = time.perf_counter()
        assert theme.apply_theme(root, name) == name == theme.current_theme(root)
        assert time.perf_counter() - start < 1.0, name
        assert style.theme_use() == name and tb.Style.instance.master is root
        bg = tb.Style.instance.colors.bg
        assert root.cget("background") == plain.cget("background") == tk.Label(root).cget("background") == bg
        assert tk.Frame(root).cget("background") == bg
        assert red.cget("background") == "#ff0000" and canvas.cget("background") == "white"
        assert style.layout("TCheckbutton") != standard_layout, name      # style de la classe construit
        assert str(style.lookup("TNotebook.Tab", "padding")), name
    # 2. nom inconnu, thème standard rétabli à l'identique, puis de nouveau un thème clair
    assert theme.apply_theme(root, "inconnu") == theme.DEFAULT_THEME
    assert theme.apply_theme(root, theme.STANDARD) == theme.STANDARD == theme.current_theme(root)
    assert style.theme_use() == original and style.layout("TCheckbutton") == standard_layout
    assert root.cget("background") == plain.cget("background") == background
    assert red.cget("background") == "#ff0000"
    assert theme.apply_theme(root, "pulse-light") == "pulse-light" and style.theme_use() == "pulse-light"
    assert plain.cget("background") == tb.Style.instance.colors.bg


def test_TU_REQTRACK_0560_a_second_window(make_app):
    first = make_app()
    assert theme.current_theme(first) == theme.DEFAULT_THEME and tb.Style.instance.master is first
    first.destroy()
    second = make_app()                                   # style rattaché à la nouvelle fenêtre
    assert theme.current_theme(second) == theme.DEFAULT_THEME and tb.Style.instance.master is second
    assert ttk.Style(second).theme_use() == theme.DEFAULT_THEME
    assert second.cget("background") == tb.Style.instance.colors.bg


def test_TU_REQTRACK_0560_a_without_library(make_app, monkeypatch, caplog):
    def missing(module, pip_name=None):
        raise MissingDependencyError(tr("compat.missing", module=module, pip=module))
    monkeypatch.setattr(theme, "require", missing)
    assert not theme.available() and theme.theme_names() == [theme.STANDARD]
    with caplog.at_level(logging.WARNING):
        app = make_app()
    assert theme.current_theme(app) == theme.STANDARD == app.theme_var.get()
    assert any("ttkbootstrap" in r.getMessage() for r in caplog.records)
    menu = app.theme_menu
    assert [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)] == [tr("gui.theme.standard")]
    assert app.tab("project").winfo_exists()              # interface entière, au thème standard


def test_TU_REQTRACK_0560_a_menu_and_preferences(make_app, tmp_path):
    app = make_app()
    menu = app.theme_menu
    labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)]
    assert labels == [tr("gui.theme.standard"), *theme.LIGHT_THEMES]
    assert all(menu.type(i) == "radiobutton" for i in range(len(labels)))
    assert app.theme_var.get() == theme.DEFAULT_THEME
    menu.invoke(labels.index("nord-light"))
    assert app.theme_var.get() == "nord-light" == theme.current_theme(app)
    assert app.status_var.get() == tr("gui.theme.applied", theme="nord-light")
    assert load_preferences(tmp_path / "_prefs").theme == "nord-light"
    assert theme.current_theme(make_app()) == "nord-light"          # réappliqué au démarrage suivant
    menu.invoke(0)
    assert app.theme_var.get() == theme.STANDARD and load_preferences(tmp_path / "_prefs").theme == theme.STANDARD
    assert app.status_var.get() == tr("gui.theme.applied", theme=tr("gui.theme.standard"))
