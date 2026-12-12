"""TI_REQTRACK_0200_a — interface thémée sur une copie de la documentation REQTRACK."""
from __future__ import annotations

import time

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("ttkbootstrap")

from _docs import DOCS, sha256_tree                        # noqa: E402
from vtools import open_and_analyse                        # noqa: E402

from reqtrack.core import library as libs                  # noqa: E402
from reqtrack.gui import theme                             # noqa: E402
from reqtrack.gui.doctype_editor import DocTypeEditor      # noqa: E402

MAX_EVENT_S = 0.200


def _tag_colours(app) -> dict:
    """Couleurs porteuses de sens : niveaux de la matrice de conformité, statuts des anomalies."""
    out = {}
    for key in ("conformity", "issues", "coverage"):
        tree = app.tab(key).view.tree
        for tag in tree.tk.splitlist(tree.tk.call(tree, "tag", "names")):
            out[(key, tag)] = (str(tree.tag_configure(tag, "foreground")), str(tree.tag_configure(tag, "background")))
    return out


def test_TI_REQTRACK_0200_a_themed_gui_on_reqtrack_docs(make_app, docs_copy, expected_docs):
    def documents(directory):
        return {**sha256_tree(directory), **sha256_tree(directory, "*.docx")}
    originals, copies = documents(DOCS), documents(docs_copy.parent)
    app = make_app()
    app.geometry("1280x800")
    assert theme.current_theme(app) == theme.DEFAULT_THEME
    open_and_analyse(app, docs_copy)
    result, project = app.result, app.project
    # 1. chaque onglet au thème par défaut, rafraîchi en moins de 200 ms
    for key in app.tabs:
        start = time.perf_counter()
        app.select_tab(key)
        app.update()
        assert time.perf_counter() - start < MAX_EVENT_S, key
    colours = _tag_colours(app)
    assert colours
    # 2. changements de thème, l'analyse étant affichée : résultat, projet et couleurs conservés
    for name in ("pulse-light", theme.STANDARD, theme.DEFAULT_THEME):
        start = time.perf_counter()
        assert app.set_theme(name) == name
        app.update()
        assert time.perf_counter() - start < 1.0, name
        assert app.result is result and app.project is project and not app.modified
        assert _tag_colours(app) == colours, name
        assert app.summary_var.get() and len(app.tab("elements").view.tree.get_children("")) == \
            len(expected_docs["elements"])
    # 3. dialogues à leur taille par défaut : boutons visibles dans la fenêtre
    dialog = app.tab("project").document_dialog(project.documents[0], modal=False)
    editor = DocTypeEditor(app, libs.document_type(project, project.document("SRS")), project=project,
                           dialogs=app.dialogs, modal=False)
    for window in (dialog, editor):
        window.update()
        assert window.buttons.winfo_ismapped()
        assert window.buttons.winfo_y() + window.buttons.winfo_height() <= window.winfo_height()
        window.cancel()
    assert documents(DOCS) == originals and documents(docs_copy.parent) == copies
