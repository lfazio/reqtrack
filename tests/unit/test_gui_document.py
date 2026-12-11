"""TU_REQTRACK_0520_a : onglet Document et détail enrichi de l'onglet Éléments (SDD_REQTRACK_FR_0720_a)."""
from __future__ import annotations

import re
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("docx")
pytest.importorskip("PIL")

from vtools import open_and_analyse, pump_until, rich_project  # noqa: E402

from reqtrack.i18n import tr                                    # noqa: E402

MAX_EVENT_S = 0.2           # SP_REQTRACK_NFR_0040_a
SPEC_OUTLINE = [
    ("heading", "1 Exigences"), ("heading", "1.1 Seuils"), ("element", "EX_0001 : Seuils d'alarme"),
    ("heading", "1.2 Schémas"), ("element", "EX_0002 : Schéma de principe"),
    ("heading", "2 Tableau d'exigences"), ("element", "EX_0003 : Ligne 1"), ("element", "EX_0004 : Ligne 2"),
    ("heading", "3 Divers"), ("element", "EX_0005 : Exigence simple"),
    ("element", "EX_0006 : Exigence portée par un titre")]


@pytest.fixture
def rich_app(make_app, tmp_path):
    app = make_app()
    open_and_analyse(app, rich_project(tmp_path / "riche"), use_cache=False)
    app.select_tab("document")
    return app


def finish_rendering(app, tab) -> tuple[float, int]:
    """Boucle d'événements jusqu'à la fin du rendu : pire durée d'un passage et nombre de passages."""
    worst, passes = 0.0, 0
    while tab.rendering:
        t0 = time.perf_counter()
        app.update()
        worst = max(worst, time.perf_counter() - t0)
        passes += 1
        time.sleep(0.002)
    return worst, passes


# --------------------------------------------------------------------------- 1-2. plan et page
def test_TU_REQTRACK_0520_a_outline_and_page(rich_app):
    app, tab = rich_app, rich_app.tab("document")
    assert app.current_tab() == "document" and tab.alias == "SPEC"
    assert list(tab.doc_box.cget("values")) == ["SPEC — Spécification Word", "PT", "RT"]
    worst, _ = finish_rendering(app, tab)
    assert worst < MAX_EVENT_S
    assert tab.outline_items() == SPEC_OUTLINE
    assert str(tab.info.cget("text")) == tr("gui.document.count", headings=5, elements=6)
    page = tab.page_text()
    for line in ("1 Exigences\n", "1.1 Seuils\n", "[Exigence] EX_0001 : Seuils d'alarme\nLes seuils sont :\n",
                 "[Justification] T\n", "Grandeur\tBas\tHaut\nT et P\t10\t90\n1\t5",
                 "EX_0004 Ligne 2\nExigence\tDescription\n[Exigence] EX_0004 : Ligne 2\tdesc 2"):
        assert line in page, line
    # la ligne qui porte l'identifiant est en gras, sans en-tête répété ; un élément d'une ligne de
    # tableau reçoit son identifiant et son titre en gras avant la ligne
    assert page.count("EX_0001 : Seuils d'alarme") == 1 and "EX_0001 Seuils" not in page
    bold = tab.page.tag_ranges("element_id")
    bold_text = [tab.page.get(a, b) for a, b in zip(bold[::2], bold[1::2])]
    assert "[Exigence] EX_0001 : Seuils d'alarme\n" in bold_text and "EX_0004" in bold_text
    # images : PNG (Tk), JPEG (Pillow) et icône de cellule affichées, EMF remplacée par son cadre
    renderer = tab.renderer
    assert renderer.images_shown == 3 and renderer.placeholders == 1
    assert "[image : schéma PNG]" in page and "[image : photo JPEG]" in page
    assert "[image non affichable : " in page and "(EMF)]" in page
    assert len(tab.page.image_names()) == 2 and len(renderer.windows) == 4     # 3 tableaux et le cadre EMF
    # marques des titres et des éléments, titres mis en forme selon leur niveau
    marks = set(tab.page.mark_names())
    assert {f"h{i}" for i in (1, 2, 4, 6, 9)} <= marks and {f"e{i}" for i in (3, 5, 7, 8, 10, 11)} <= marks
    assert tab.page.tag_ranges("heading1") and tab.page.tag_ranges("heading2") and tab.page.tag_ranges("element_id")
    assert str(tab.page.cget("state")) == "disabled"
    # document modificateur, puis retour : rendu refait, rien de plus
    assert tab.show("RT") and tab.outline_items() == [("heading", "Rapport d'essais"), ("element", "TS_0001"),
                                                      ("element", "TS_0002")]
    finish_rendering(app, tab)
    assert "Schéma incomplet." in tab.page_text() and tab.renderer.images_shown == 0
    assert tab.show("SPEC") and tab.show("SPEC") and not tab.show("ABSENT")
    finish_rendering(app, tab)
    assert tab.page_text() == page
    tab.refresh(None)
    assert tab.outline_items() == [] and tab.page_text() == "" and tab.alias is None


def test_TU_REQTRACK_0520_a_chunked_rendering(rich_app, monkeypatch):
    from reqtrack.gui import document_tab
    monkeypatch.setattr(document_tab, "CHUNK", 2)
    app, tab = rich_app, rich_app.tab("document")
    chunks = []
    render = tab._render_chunk

    def counted():
        chunks.append(len(tab._queue))
        render()
    tab._render_chunk = counted                    # tranche suivante relancée par after(1, ...)
    tab.alias = None
    assert tab.show("SPEC") and tab.rendering and len(tab._queue) == 11 - 2
    worst, _ = finish_rendering(app, tab)
    assert chunks == [11, 9, 7, 5, 3, 1] and worst < MAX_EVENT_S and not tab.rendering   # 1re tranche immédiate
    assert "[Exigence] EX_0006 : Exigence portée par un titre\nCorps" in tab.page_text()
    # un choix pendant le rendu termine d'abord la page
    tab.alias = None
    tab.show("SPEC")
    assert tab.rendering and tab.select(("SPEC", "EX_0006"))
    assert not tab.rendering and "Corps de l'exigence titre." in tab.page_text()


# --------------------------------------------------------------------------- 3. navigation
def test_TU_REQTRACK_0520_a_navigation(rich_app):
    app, tab = rich_app, rich_app.tab("document")
    finish_rendering(app, tab)
    key = ("SPEC", "EX_0002")
    assert tab.select(key) and tab.selected_key() == key
    selected = tab.page.tag_ranges("selected")
    assert selected and tab.page.get(selected[0], selected[1]).startswith("[Exigence] EX_0002 : Schéma de principe\n")
    assert not tab.select(("SPEC", "ABSENT")) and not tab.select(("ABSENT", "X"))
    # un titre choisi dans le plan : aucune clé, la page défile sans surlignage d'élément
    tree = tab.outline_view.tree
    heading = tree.get_children("")[0]
    tree.selection_set(heading)
    app.update()
    assert tab.selected_key() is None and not tab.page.tag_ranges("selected")
    # double clic sur un élément : onglet Éléments sur cet élément
    iid = tab.iid_of_key[key]
    tree.see(iid)
    app.update()
    x, y, _w, h = tree.bbox(iid)
    tab._on_double(SimpleNamespace(y=y + h // 2))
    elements = app.tab("elements")
    assert app.current_tab() == "elements" and elements.selected_key() == key
    # menu « Voir dans le document » de l'onglet Éléments
    assert elements.select(("SPEC", "EX_0004"))
    elements.show_selected_in_document()
    assert app.current_tab() == "document" and tab.selected_key() == ("SPEC", "EX_0004")
    assert app.show_in_document(("PT", "TS_0001")) and tab.alias == "PT"
    assert not app.show_in_document(("SPEC", "ABSENT"))


# --------------------------------------------------------------------------- 4. détail enrichi
def test_TU_REQTRACK_0520_a_rich_detail(rich_app):
    app = rich_app
    app.select_tab("elements")
    elements = app.tab("elements")
    assert elements.select(("SPEC", "EX_0001"))
    detail = elements.detail_text()
    assert detail.startswith("SPEC:EX_0001 — Seuils d'alarme\n") and tr("gui.detail.text") in detail
    assert "Grandeur\tBas\tHaut\nT et P\t10\t90" in detail and "justification : T" in detail
    assert detail.index("Grandeur") < detail.index("[Justification] T") < detail.index("justification : T")
    assert elements.select(("SPEC", "EX_0002"))
    renderer = elements.detail_renderer
    assert renderer.images_shown == 2 and renderer.placeholders == 1
    assert "[image : photo JPEG]" in elements.detail_text()
    # élément sans contenu riche : détail texte, identique à element_detail
    from reqtrack.gui.elements_tab import element_detail
    assert elements.select(("SPEC", "EX_0005"))
    assert elements.detail_text() == element_detail(app.result, app.result.graph.element(("SPEC", "EX_0005")))
    assert renderer.images_shown == 0 and not renderer.windows
    # le texte du détail riche reste celui d'element_detail, tableaux compris
    e1 = app.result.graph.element(("SPEC", "EX_0001"))
    plain = element_detail(app.result, e1)
    assert plain.split(tr("gui.detail.text"))[0] in detail
    pump_until(app, lambda: True)


# --------------------------------------------------------------------------- 5. réduction des images
def test_TU_REQTRACK_0520_a_image_scaling(tk_root, monkeypatch):
    import tkinter as tk

    from vtools import png_bytes

    from reqtrack.core.model import ImageRef
    from reqtrack.core.richtext import ImageStore
    from reqtrack.errors import MissingDependencyError
    from reqtrack.gui import rich_view

    def ref(data: bytes, content_type: str, width: int) -> ImageRef:
        import hashlib
        return ImageRef(0, hashlib.sha256(data).hexdigest(), content_type, width, 50, "img", "img")

    png, jpeg = png_bytes(300, 50), png_bytes(300, 50, fmt="JPEG")
    store = ImageStore({ref(png, "image/png", 300).sha256: png, ref(jpeg, "image/jpeg", 300).sha256: jpeg})
    renderer = rich_view.RichRenderer(tk.Text(tk_root), store)
    # PNG à sa taille si elle tient ; sinon réduite exactement (Pillow, lissage) ; JPEG par Pillow
    assert renderer.photo(ref(png, "image/png", 300), 400).width() == 300
    assert renderer.photo(ref(png, "image/png", 300), 120).width() == 120
    assert renderer.photo(ref(jpeg, "image/jpeg", 300), 120).width() == 120
    # sans Pillow : PNG réduite par Tk d'un facteur entier, JPEG non affichable
    def missing(module, pip_name=None):
        raise MissingDependencyError(module)
    monkeypatch.setattr(rich_view, "require", missing)
    assert renderer.photo(ref(png, "image/png", 300), 120).width() == 100
    assert renderer.photo(ref(jpeg, "image/jpeg", 300), 120) is None
    # image de cellule : largeur de sa colonne, ou la moitié de la page dans l'onglet Document
    assert not renderer.wide_cell_images
    assert rich_view.RichRenderer(tk.Text(tk_root), store, wide_cell_images=True).wide_cell_images


def test_TU_REQTRACK_0520_a_interleaved_content(make_app, tmp_path):
    """Texte, tableaux et images entremêlés : ordre du document, pictogramme dans sa phrase,
    cellule à texte, image et texte ; image en ligne non affichable remplacée par son libellé."""
    import tkinter as tk

    from vtools import MIXED_CELL_ICON, MIXED_CELL_IMAGE, MIXED_DIAGRAM, MIXED_ICON, mixed_project

    from reqtrack.core.richtext import element_blocks
    from reqtrack.gui.rich_view import RichRenderer
    app = make_app()
    app.geometry("1200x800")
    open_and_analyse(app, mixed_project(tmp_path / "mixte"), use_cache=False)
    app.select_tab("document")
    tab = app.tab("document")
    assert tab.show("SPEC")
    worst, _passes = finish_rendering(app, tab)
    assert worst < MAX_EVENT_S
    page = tab.page_text()
    order = ["selon les modes suivants :\n", "Mode\tComportement", "suit le diagramme :\n",
             f"[image : {MIXED_DIAGRAM}]", f"Le voyant [image : {MIXED_ICON}] signale un défaut de la pompe.\n",
             "Seuils de déclenchement par pompe :\n",
             f"P1\tSeuil haut [image : {MIXED_CELL_IMAGE}] 4 bar\tRepère [image : {MIXED_CELL_ICON}] sur le synoptique",
             "perte de communication"]
    positions = [page.index(m) for m in order]
    assert positions == sorted(positions)
    assert tab.renderer.images_shown == 4 and tab.renderer.placeholders == 0
    # pictogramme inséré dans la ligne de sa phrase
    text = tab.page
    icon = next(name for name, label in tab.renderer.embedded_text.items() if label == f"[image : {MIXED_ICON}]")
    line = text.index(icon).split(".")[0]
    assert text.get(f"{line}.0", f"{line}.end").startswith("Le voyant ")
    assert text.search("signale un défaut", f"{line}.0", f"{line}.end")
    # cellule : texte, image puis texte empilés dans leur ordre ; image en ligne côte à côte
    second = tab.renderer.windows[1]
    boxes = {}
    for box in second.grid_slaves():
        labels = [w for w in box.pack_slaves()]
        boxes[tuple(sorted(box.grid_info()[k] for k in ("row", "column")))] = labels
    seuil = boxes[(1, 1)]
    assert [bool(w.cget("image")) if isinstance(w, tk.Label) else "row" for w in seuil] == [False, True, False]
    assert seuil[0].cget("text") == "Seuil haut" and seuil[2].cget("text") == "4 bar"
    (row,) = boxes[(1, 2)]
    assert isinstance(row, tk.Frame)
    runs = row.pack_slaves()
    assert [w.cget("text") if not w.cget("image") else "IMG" for w in runs] == ["Repère ", "IMG", " sur le synoptique"]
    assert {w.pack_info()["side"] for w in runs} == {"left"}
    # sans magasin d'images : libellé en italique à la place du pictogramme, dans sa phrase
    plain = tk.Text(app)
    renderer = RichRenderer(plain)
    e = app.result.graph.element(("SPEC", "EX-001"))
    renderer.element(e.id, e.title, element_blocks(e, plain_style=True))
    shown = renderer.plain_text()
    assert re.search(r"Le voyant \[image non affichable : [^\]\n]+ \(PNG\)\] signale", shown)
    assert renderer.images_shown == 0 and renderer.placeholders == 4
    assert plain.tag_ranges("missing_image")
    assert shown.startswith("[Exigence] EX-001 : Pilotage des pompes\nLe système pilote")
