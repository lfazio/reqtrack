"""TV_REQTRACK_0540_a — présentation moderne de l'interface (méthode D, captures)."""
from __future__ import annotations

import pytest

pytest.importorskip("tkinter")
tb = pytest.importorskip("ttkbootstrap")

from tkinter import ttk                                   # noqa: E402

from vtools import open_and_analyse                       # noqa: E402

from reqtrack.core import library as libs                 # noqa: E402
from reqtrack.core.project_io import load_preferences     # noqa: E402
from reqtrack.gui import theme                            # noqa: E402
from reqtrack.gui.doctype_editor import DocTypeEditor     # noqa: E402
from reqtrack.gui.widgets import KO_COLOR, OK_COLOR       # noqa: E402
from reqtrack.i18n import tr                              # noqa: E402


def _tag_colours(tree) -> dict[str, str]:
    """Couleur de texte de chaque marque de l'arbre (``tag names`` de Tk 8.6)."""
    return {tag: str(tree.tag_configure(tag, "foreground"))
            for tag in tree.tk.splitlist(tree.tk.call(tree, "tag", "names"))}


def _buttons_visible(window) -> bool:
    window.update()
    return window.buttons.winfo_ismapped() and \
        window.buttons.winfo_y() + window.buttons.winfo_height() <= window.winfo_height()


def test_TV_REQTRACK_0540_a_modern_presentation(make_app, demo_copy, screenshot, tmp_path):
    # 1. thème par défaut au démarrage ; tableau de bord, éléments, dialogue
    app = make_app()
    app.geometry("1024x768")
    assert theme.current_theme(app) == theme.DEFAULT_THEME == ttk.Style(app).theme_use()
    open_and_analyse(app, demo_copy)
    app.select_tab("dashboard")
    screenshot(app, "TV_0540_tableau_de_bord")
    app.select_tab("coverage")
    coverage = app.tab("coverage").view.tree
    colours = _tag_colours(coverage)
    assert {OK_COLOR, KO_COLOR} & set(colours.values())               # couleurs des statuts
    screenshot(app, "TV_0540_couverture")
    dialog = app.tab("project").document_dialog(app.project.documents[0], modal=False)
    assert _buttons_visible(dialog)
    screenshot(dialog, "TV_0540_dialogue")
    dialog.cancel()
    # 2. autre thème clair, puis thème standard, choisis par le menu, sans redémarrage
    menu = app.theme_menu
    labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)]
    menu.invoke(labels.index("minty-light"))
    assert ttk.Style(app).theme_use() == "minty-light" and app.result is not None
    assert _tag_colours(coverage) == colours
    screenshot(app, "TV_0540_theme_minty")
    menu.invoke(labels.index(tr("gui.theme.standard")))
    assert theme.current_theme(app) == theme.STANDARD
    screenshot(app, "TV_0540_theme_standard")
    # 3. thème retrouvé au redémarrage
    menu.invoke(labels.index("united-light"))
    assert load_preferences(tmp_path / "_prefs").theme == "united-light"
    again = make_app()
    assert theme.current_theme(again) == "united-light" == ttk.Style(again).theme_use()
    # 4. taille minimale : fenêtre principale et éditeur de type, boutons visibles
    again.geometry("900x600")
    open_and_analyse(again, demo_copy)
    again.update()
    assert (again.winfo_width(), again.winfo_height()) == (900, 600)
    doc = again.project.documents[0]
    editor = DocTypeEditor(again, libs.document_type(again.project, doc), project=again.project,
                           dialogs=again.dialogs, modal=False)
    assert _buttons_visible(editor)
    screenshot(editor, "TV_0540_editeur_type")
    editor.cancel()
    screenshot(again, "TV_0540_taille_minimale")
