"""TU_REQTRACK_0610_a — concepteur de rapport et aperçu (SDD_REQTRACK_FR_0820_a, FR_0830_a, FR_0530_a,
FR_0440_a)."""
from __future__ import annotations

import hashlib
import time

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("docx")

from vtools import designer_drag as drag, open_designer, png_bytes, pump_until, timed_update  # noqa: E402

from reqtrack.gui.report_designer import ReportDesigner, palette_entries  # noqa: E402
from reqtrack.i18n import tr  # noqa: E402
from reqtrack.reports import find_spec  # noqa: E402
from reqtrack.reports.doc_template import create_template, load_template  # noqa: E402
from reqtrack.reports.model import ReportSpec  # noqa: E402

FRAME_MS = 200
SLACK_PX = 32                    # marge du panneau des propriétés avec la police de référence (pixels)
REF_WIDEST = 161                 # libellé le plus large de la palette avec la police de référence (Xvfb, pixels)


def required_slack(d) -> int:
    """Marge exigée du panneau des propriétés. Avec la police de référence : SLACK_PX, de quoi absorber
    une police plus large d'environ 7 % (polices des postes d'intégration continue Linux). Une police
    plus large en consomme déjà sa part, proportionnelle au contenu du panneau : la marge exigée
    diminue d'autant, sans descendre sous 0 (aucun champ rogné)."""
    grow = (d.palette_width - 44) / REF_WIDEST - 1               # palette : libellé le plus large + 44
    return max(0, min(SLACK_PX, round(SLACK_PX - grow * d.props.winfo_reqwidth())))


def types(nodes) -> list[str]:
    return [n.type for n in nodes]


# --------------------------------------------------------------------------- 1. structure
def test_TU_REQTRACK_0610_a_structure_editing(mini_app):
    d = open_designer(mini_app)
    assert d.spec().designed and d.spec().body == [] and d.tree.exists("root")
    keys = [e.key for e in palette_entries()]
    assert {"loop:documents", "loop:elements", "loop:downstream", "if", "heading", "table", "columns",
            "predefined:coverage"} <= set(keys)
    loop = d.insert_entry("loop:documents", "", None)
    assert loop == "body[0]" and d.spec().body[0].get("over") == "documents"
    d.set_props(loop, of=["UP", "DOWN"])
    heading = d.insert_node("heading", loop)
    node = d.spec().body[0].children[0]
    assert (node.get("level"), node.get("text")) == (1, "{d.alias} — {d.title}")        # prérempli selon la portée
    elements = d.insert_entry("loop:elements", loop, None)
    assert d.spec().body[0].children[1].get("of") == "d"
    h2 = d.insert_node("heading", elements)
    assert d.spec().body[0].children[1].children[0].props == {"level": 2, "text": "{e.id} : {e.title}"}
    cond = d.insert_node("if", elements)
    alert = d.insert_node("paragraph", cond, None, style="alert", text="Échec : {e.id}")
    other = d.insert_node("paragraph", cond + ".else", None, text="OK : {e.id}")
    assert (alert, other) == ("body[0].children[1].children[1].children[0]", "body[0].children[1].children[1].else[0]")
    assert all(p in d.iids for p in (loop, heading, elements, h2, cond, cond + ".else", alert, other))
    # envelopper, dupliquer, couper, coller, supprimer, déplacer
    wrapped = d.wrap_node(h2, "if")
    assert types(d.spec().body[0].children[1].children) == ["if", "if"] and \
        types(node_at(d, wrapped).children) == ["heading"]
    d.undo()
    copy_path = d.duplicate_node(heading)
    assert copy_path == "body[0].children[1]" and types(d.spec().body[0].children) == ["heading", "heading", "loop"]
    d.select(copy_path)
    d.cut_selected()
    assert types(d.spec().body[0].children) == ["heading", "loop"]
    d.select(elements)
    pasted = d.paste()
    assert pasted == "body[0].children[1].children[2]" and node_at(d, pasted).type == "heading"
    d.remove_node(pasted)
    moved = d.move_node(h2, "", 0)
    assert moved == "body[0]" and types(d.spec().body) == ["heading", "loop"]
    with pytest.raises(ValueError):
        d.move_node("body[1]", "body[1].children[1]", 0)                     # dans ses propres descendants
    d.undo()
    assert types(d.spec().body) == ["loop"]
    # colonnes : un bloc inséré dans des colonnes est enveloppé dans une colonne
    cols = d.insert_node("columns", "")
    column = d.insert_node("paragraph", cols, 0, text="x")
    assert column == "body[1].children[0]" and node_at(d, column).props == {"width": 50}
    assert types(node_at(d, column).children) == ["paragraph"]
    # annuler et rétablir exactement
    snapshots = []
    while True:
        snapshots.append(d.spec().to_dict())
        if not d.undo():
            break
    assert d.spec().body == [] and len(snapshots) > 10
    for expected in reversed(snapshots[:-1]):
        assert d.redo() and d.spec().to_dict() == expected
    assert not d.redo()
    # sélection d'un bloc : propriétés affichées en moins de 200 ms
    for path in [p for p in d.iids if p]:
        start = time.perf_counter()
        d.select(path)
        d.update()
        assert (time.perf_counter() - start) * 1000 < FRAME_MS, path


def node_at(d, path):
    from reqtrack.reports.template import node_at as at
    return at(d.spec(), path)


# --------------------------------------------------------------------------- 2. glisser-déposer
def test_TU_REQTRACK_0610_a_drag_and_drop(mini_app):
    d = open_designer(mini_app)
    # séparateurs : palette et structure à leur largeur quelle que soit la taille de la fenêtre, puis
    # laissés tels que l'utilisateur les a placés
    expected = (d.palette_width + 20, d.palette_width + 270)                 # structure de 250 pixels
    for geometry in ("1400x760+0+0", "1024x740+0+0"):
        d.geometry(geometry)
        d.update()
        width = d.winfo_width()                  # largeur obtenue : l'écran du poste peut la limiter
        extra = max(width - 1024, 0) * 2 // 5    # 2/5 de la largeur au-delà de 1024 pixels
        assert d.sash_positions() == (expected[0], expected[1] + extra), (geometry, width)
        assert (d.main.sashpos(0), d.main.sashpos(1)) == d.sash_positions(), (geometry, width)
        if geometry.startswith("1400") and d.winfo_screenwidth() >= 1400:
            assert width == 1400 and extra == 150
    assert d.props_canvas.winfo_width() > 1024 - expected[1] - 60
    d.main.sashpos(1, expected[1] + 40)
    d.main.event_generate("<ButtonRelease-1>")
    d.geometry("1060x740+0+0")
    d.update()
    assert d.sashes_moved and d.main.sashpos(1) != expected[1]
    d.sashes_moved = False
    d.geometry("1024x740+0+0")
    d.update()
    loop = d.insert_entry("loop:elements", "", None)
    d.set_props(loop, of="UP")
    title = d.insert_node("heading", loop)
    cond = d.insert_node("if", loop)
    assert d.drop_target(title, 0.1) == (loop, 0, "before")
    assert d.drop_target(title, 0.9) == (loop, 1, "after")
    assert d.drop_target(loop, 0.5)[2] == "into" and d.drop_target(cond + ".else", 0.5) == (cond + ".else", 0, "into")
    assert d.drop_target("", 0.9) == ("", 1, "into")
    # à la souris : palette → après le titre, palette → dans la condition, structure → avant le titre
    drag(d, d.palette, "page_break", d.iids[title], 0.85)
    assert types(d.spec().body[0].children) == ["heading", "page_break", "if"]
    drag(d, d.palette, "paragraph", d.iids["body[0].children[2]"], 0.5)
    assert types(d.spec().body[0].children[2].children) == ["paragraph"]
    drag(d, d.tree, d.iids["body[0].children[1]"], d.iids[title], 0.1)
    assert types(d.spec().body[0].children) == ["page_break", "heading", "if"]
    history = len(d.history)
    drag(d, d.tree, d.iids["body[0].children[1]"], d.iids["body[0].children[1]"], 0.9)    # même place
    assert len(d.history) == history
    drag(d, d.tree, d.iids[loop], d.iids["body[0].children[2]"], 0.5)                # dans ses descendants
    assert types(d.spec().body) == ["loop"] and len(d.history) == history
    assert d.status.cget("text") == tr("gui.designer.drop_refused")
    assert [d.undo() for _ in range(3)] == [True, True, True]
    assert types(d.spec().body[0].children) == ["heading", "if"] and d.spec().body[0].children[1].children == []


# --------------------------------------------------------------------------- 3. propriétés, champs, erreurs
def _group(widget) -> str:
    """Titre du groupe (cadre à libellé) qui contient ``widget``."""
    while widget is not None and widget.winfo_class() != "TLabelframe":
        widget = widget.master
    return widget.cget("text") if widget is not None else ""


def clipped_widgets(d) -> list[str]:
    """Boutons, listes et champs des propriétés qui dépassent le bord droit visible du panneau."""
    d.update()
    right = d.props_canvas.winfo_rootx() + d.props_canvas.winfo_width()
    out, stack = [], [d.props]
    while stack:
        widget = stack.pop()
        stack += widget.winfo_children()
        if widget.winfo_class() in ("TButton", "TMenubutton", "TCombobox", "TEntry", "TSpinbox", "TCheckbutton") \
                and widget.winfo_ismapped() and widget.winfo_rootx() + widget.winfo_width() > right + 1:
            out.append(f"{widget.winfo_class()} « {widget.cget('text') if 'text' in widget.keys() else ''} » "
                       f"{widget.winfo_rootx() + widget.winfo_width() - right} px dans « {_group(widget)} »")
    return out


def layout(d) -> str:
    """Disposition du concepteur, pour le diagnostic d'un débordement."""
    return (f"fenêtre {d.winfo_width()}x{d.winfo_height()}, séparateurs {d.main.sashpos(0)}/{d.main.sashpos(1)} "
            f"(palette {d.palette_width}), propriétés {d.props_canvas.winfo_width()} px")


def test_TU_REQTRACK_0610_a_properties_fields_errors(mini_app):
    (mini_app.project.base_dir / "logo.png").write_bytes(png_bytes(20, 10))
    d = open_designer(mini_app)
    d.geometry("1000x700+0+0")                                   # taille par défaut de la fenêtre
    d.update()
    docs = d.insert_entry("loop:documents", "", None)
    elements = d.insert_entry("loop:elements", docs, None)
    table = d.insert_node("table", elements)
    names = lambda path: [n for n, _f in d.field_choices(path)]   # noqa: E731
    assert names("") == ["project", "report"]
    assert names(docs) == ["d", "project", "report"]
    assert names(elements) == ["d", "e", "project", "report"]
    assert names(table) == ["d", "e", "a", "project", "report"]
    refs = dict(d.field_choices(elements))["e"]
    assert ("e.attr.justification", "justification") in refs or any(r == "e.attr.justification" for r, _l in refs)
    # propriétés de chaque type de bloc
    for type_, props in (("heading", {"level": 3, "text": "{e.id}"}), ("paragraph", {"style": "note", "text": "n"}),
                         ("fields", {"rows": [{"label": "Statut", "value": "{e.vstatus}", "status": "e"}]}),
                         ("element_text", {"of": "e", "title_line": True}), ("toc", {"title": "Table"}),
                         ("page_break", {}), ("image", {"path": "logo.png", "width_mm": 20}),
                         ("predefined", {"section": {"kind": "coverage"}, "level": 2}),
                         ("section", {"orientation": "landscape", "break_before": False}),
                         ("if", {"conditions": [{"field": "e.vstatus", "op": "is", "value": "FAILED"}]})):
        path = d.insert_node(type_, elements)
        d.set_props(path, **props)
        d.select(path)
        d.update()
        for name, value in props.items():
            assert node_at(d, path).get(name) == value, (type_, name)
        assert clipped_widgets(d) == [], (type_, layout(d))      # propriétés entières en 1024×768
    for path in ("", docs, elements, table):                     # racine, boucles et tableau
        d.select(path)
        assert clipped_widgets(d) == [], (path or "racine", layout(d))
    # largeur demandée par le panneau, pour chaque bloc, chaque source de boucle et chaque section
    # prédéfinie : une marge reste pour une police plus large (postes d'intégration continue)
    def slack() -> tuple[int, int]:
        d.update()
        return d.props_canvas.winfo_width() - d.props.winfo_reqwidth(), required_slack(d)
    short = {}
    for entry in palette_entries():
        path = d.insert_entry(entry.key, elements, None)
        d.select(path)
        if slack()[0] < slack()[1]:
            short[entry.key] = slack()
        d.remove_node(path)
    for path in ("", docs, elements, table):
        d.select(path)
        if slack()[0] < slack()[1]:
            short[path or "racine"] = slack()
    assert short == {}, (sorted(short.items()), layout(d))
    d.set_props(elements, sort=["-id"], limit=2, group_by="", filters={"id_regex": "^A"}, empty="Rien")
    assert node_at(d, elements).props["filters"] == {"id_regex": "^A"}
    d.set_props("", title="Fiches", author="Moi", size="A3", numbering=True)
    spec = d.spec()
    assert (spec.title, spec.author, spec.page.size, spec.page.numbering) == ("Fiches", "Moi", "A3", True)
    # champ hors de portée : bloc en rouge, message sous les propriétés et infobulle
    bad = d.insert_node("paragraph", "", None, text="{e.title}")
    d.flush()
    d.update()
    message = tr("report.error.scope", var="e")
    assert d.error_map[bad] == [message] and d.tree.item(d.iids[bad], "tags") == ("error",)
    assert f"{bad} : {message}" in d.errors()
    d.select(bad)
    d.update()
    assert d.prop_error.cget("text") == message
    d.tree.see(d.iids[bad])
    d.update()
    x, y, _w, h = d.tree.bbox(d.iids[bad])
    d.tree.event_generate("<Motion>", warp=True, x=x + 60, y=y + h // 2)   # le pointeur réel sur la ligne
    d.update()
    assert d.tip.text == message
    assert d.check() and d.selected == bad and mini_app.dialogs.infos[-1].startswith(f"{bad} : ")
    d.remove_node(bad)
    d.flush()
    assert bad not in d.error_map


# --------------------------------------------------------------------------- 4. aperçu
def test_TU_REQTRACK_0610_a_preview(mini_app):
    d = open_designer(mini_app)
    assert tr("gui.designer.no_result") not in d.preview_text()
    loop = d.insert_entry("loop:elements", "", None)
    d.set_props(loop, of="DOWN")
    d.insert_node("heading", loop)
    cond = d.insert_node("if", loop, None, conditions=[{"field": "e.vstatus", "op": "is", "value": "FAILED"}])
    d.insert_node("paragraph", cond, None, style="alert", text="Échec : {e.id}")
    d.insert_node("paragraph", cond + ".else", None, text="OK : {e.id}")
    text = d.preview_text()
    assert "B_1_a : Un" in text and "OK : B_1_a" in text and "Échec : B_2_a" in text
    assert "B_3_a : Trois" in text                                   # trois éléments, limite de l'aperçu atteinte
    d.set_props(loop, filters={"id_regex": "B_[12]"})
    text = d.preview_text()
    assert "B_3_a" not in text and "OK : B_1_a" in text
    index = d.preview.text.search("Échec : B_2_a", "1.0")
    assert d.click_preview(index) == cond + ".children[0]" and d.selected == cond + ".children[0]"
    assert d.click_preview(d.preview.text.search("OK : B_1_a", "1.0")) == cond + ".else[0]"
    # chaque modification puis l'aperçu : passages de la boucle d'événements sous 200 ms
    worst = 0.0
    for limit in range(1, 6):
        d.set_props(loop, limit=limit)
        d.after(320, lambda: None)
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            worst = max(worst, timed_update(d))
    assert worst < FRAME_MS and d.preview.duration * 1000 < FRAME_MS and not d.preview.slow
    # sans résultat d'analyse, l'aperçu l'indique
    empty = ReportDesigner(mini_app, mini_app.project, None, None, dialogs=type(mini_app.dialogs)(), modal=False)
    empty.flush()
    assert tr("gui.designer.no_result") in empty.preview_text()


# --------------------------------------------------------------------------- 5. modèle de document
def test_TU_REQTRACK_0610_a_template_group(mini_app, tmp_path):
    project = mini_app.project
    path = create_template(project.base_dir / "modeles" / "societe.docx", project)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    tpl = load_template(path)
    project.settings["report_template"] = "modeles/societe.docx"
    d = open_designer(mini_app, ReportSpec.from_dict({"name": "f", "title": "Fiches", "body": [
        {"type": "heading", "text": "{report.title}"}]}))
    d.select("")
    d.update()
    assert d.template_path() == path and d.template_summary.cget("text") == tpl.summary()
    combos = [w for w in d.template_summary.master.winfo_children() if w.winfo_class() == "TLabelframe"]
    values = [c.cget("values") for frame in combos for c in frame.winfo_children() if c.winfo_class() == "TCombobox"]
    assert len(values) == 12 and any("Encadré note" in v for v in values) and any("Tableau REQTRACK" in v for v in values)
    text = d.preview_text()
    assert "Fiches" in text and "Mini" in text and "{report.title}" not in text    # page de garde du modèle
    # correspondance des styles, puis aucun modèle, puis un autre modèle
    d._set_style("note", "Normal")
    assert d.spec().page.styles == {"note": "Normal"}
    d.set_props("", template="none")
    d.update()
    assert d.template_path() is None
    d.select("root" if False else "")
    d.update()
    assert d.template_summary.cget("text") == tr("gui.designer.template_absent")
    other = d.create_template(tmp_path / "autre.docx")
    assert other.exists() and d.spec().page.template.endswith("autre.docx") and d.template_path() == other
    assert load_template(other).style_names("paragraph")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest            # modèle du projet jamais modifié
    d.set_props("", template="absent.docx")
    d.flush()
    assert any("absent.docx" in e for e in d.errors())


# --------------------------------------------------------------------------- 6. onglets Rapports et Projet
def test_TU_REQTRACK_0610_a_reports_tab_and_conversion(mini_app, monkeypatch):
    app = mini_app
    tab = app.tab("reports")
    preset_spec = find_spec(app.project, "synthese_couverture")
    d = tab.edit_report("synthese_couverture", "preset", modal=False)
    d.flush()
    assert types(d.spec().body) == ["predefined"] * len(preset_spec.sections) and d.errors() == []
    assert [n.get("section") for n in d.spec().body] == [s.to_dict() for s in preset_spec.sections]   # sans perte
    d.set_props("", name="synthese_maison")
    app.modified = False
    assert d.save() and d.winfo_exists()                       # la fenêtre reste ouverte
    assert app.modified and "synthese_maison" in tab.project_names()
    assert find_spec(app.project, "synthese_maison").designed
    rows = {tab.view.tree.item(i, "text"): tab.view.tree.item(i, "values")
            for c in tab.view.tree.get_children("") for i in tab.view.tree.get_children(c)}
    nature = [v for k, v in rows.items() if "synthese_maison" in str(k) or "Synthèse" in str(k)]
    assert any(tr("gui.reports.kind_designed") in v for v in nature)
    d.set_props("", title="Encore")
    app.dialogs.answers = [False]
    d.cancel()                                                 # modifications non enregistrées : confirmation
    assert d.winfo_exists() and app.dialogs.asked[-1] == f"yesno:{tr('gui.designer.unsaved')}"
    d.dirty = False
    d.cancel()
    assert not d.winfo_exists()
    new = tab.new_report(modal=False)
    assert new.spec().body == [] and new.original_name is None
    new.destroy()
    edit = tab.edit_report("synthese_maison", "project", modal=False)
    assert edit.original_name == "synthese_maison" and edit.spec().title == preset_spec.title
    edit.destroy()
    opened = []
    class Wizard:
        def show(self):
            opened.append("assistant")
            return None
    monkeypatch.setattr(type(tab), "wizard", lambda self, spec=None, modal=True: Wizard())
    tab.on_wizard()
    assert opened == ["assistant"]


def test_TU_REQTRACK_0610_a_designer_outputs(mini_app, tmp_path, monkeypatch):
    d = open_designer(mini_app)
    loop = d.insert_entry("loop:elements", "", None)
    d.set_props(loop, of="UP")
    d.insert_node("heading", loop)
    d.set_props("", name="sortie", format="html")
    produced = []
    monkeypatch.setattr("reqtrack.system.open_file", lambda p: produced.append(p))
    d.generate(tmp_path / "sortie.html", open_after=False)
    pump_until(mini_app, lambda: (tmp_path / "sortie.html").exists())
    html = (tmp_path / "sortie.html").read_text(encoding="utf-8")
    assert "A_1_a : Alpha" in html and '<body class="designed">' in html and produced == []
    preview = d.preview_html(open_browser=False)
    assert preview.exists() and preview.parent != mini_app.project.base_dir and "A_2_a" in preview.read_text("utf-8")
    # onglet Rapports : le fichier choisi décide du format, même si le rapport en déclare un autre
    reports = mini_app.tab("reports")
    reports.save_designed(d.spec(), None)
    target = tmp_path / "sortie.xlsx"
    assert reports.generate("sortie", target, open_after=False) is not None, mini_app.dialogs.errors
    pump_until(mini_app, lambda: not mini_app.tasks)
    assert target.read_bytes()[:2] == b"PK" and "sortie" in [r["name"] for r in mini_app.project.reports]
    import openpyxl
    assert openpyxl.load_workbook(target).sheetnames[0] == "Rapport"
    assert reports.spec_for("sortie").format == "html"                        # le rapport garde son format


def widgets_of(root, cls) -> list:
    """Descendants de ``root`` de la classe ``cls``, dans l'ordre de création."""
    out, stack = [], [root]
    while stack:
        widget = stack.pop(0)
        stack += widget.winfo_children()
        if isinstance(widget, cls):
            out.append(widget)
    return out


def test_TU_REQTRACK_0610_a_commands_grids_dialogs(mini_app, tmp_path, monkeypatch):
    """Commandes du menu « Actions », grilles de lignes, sélecteurs de fichier, boucles particulières,
    blocs en colonnes et image dans l'aperçu, Vérifier et Enregistrer refusés."""
    import tkinter.ttk as ttk
    from reqtrack.gui.report_designer import RowEditor
    from reqtrack.gui.widgets import RegexField
    base = mini_app.project.base_dir
    (base / "logo.png").write_bytes(png_bytes(40, 20))
    dialogs = mini_app.dialogs
    d = open_designer(mini_app)
    loop = d.insert_entry("loop:elements", "", None)
    d.set_props(loop, of="UP")
    d.insert_node("heading", loop)
    para = d.insert_node("paragraph", loop, None, text="p {e.id}")
    # menu « Actions » : monter, descendre, dupliquer, copier, coller, envelopper, supprimer
    menu = d._actions_menu(d, insert=True)
    act = lambda key: menu.invoke(menu.index(tr(f"gui.designer.{key}")))       # noqa: E731
    d.select(para)
    act("up")
    assert types(d.spec().body[0].children) == ["paragraph", "heading"] and d.selected == loop + ".children[0]"
    act("down")
    assert types(d.spec().body[0].children) == ["heading", "paragraph"] and d.selected == para
    act("down")                                                     # déjà le dernier : rien
    assert types(d.spec().body[0].children) == ["heading", "paragraph"]
    act("duplicate")
    assert types(d.spec().body[0].children) == ["heading", "paragraph", "paragraph"]
    act("copy")
    assert d.clipboard["type"] == "paragraph"
    act("paste")
    assert types(d.spec().body[0].children) == ["heading", "paragraph", "paragraph", "paragraph"]
    act("wrap_loop")
    assert d.spec().body[0].children[3].type == "loop"
    d.select(loop + ".children[3]")
    act("wrap_if")
    assert d.spec().body[0].children[3].type == "if"
    act("remove")
    assert types(d.spec().body[0].children) == ["heading", "paragraph", "paragraph"]
    act("cut")
    assert types(d.spec().body[0].children) == ["heading", "paragraph"] and d.clipboard["type"] == "paragraph"
    d.select("")                                                    # racine : aucune commande de bloc
    for key in ("up", "down", "duplicate", "wrap_loop", "remove"):
        act(key)
    assert types(d.spec().body) == ["loop"]
    d.clipboard = None
    assert d.paste() is None
    d.select(loop)
    d._guard(d.move_node, loop, loop, 0)                             # erreur : message dans la barre d'état
    assert d.status.cget("text") == tr("gui.designer.drop_refused")
    # palette : description, double clic
    first = next(iid for iid in d.palette.get_children(d.palette.get_children("")[0]))
    d.palette.selection_set(first)
    d.update()
    assert d.pal_desc.cget("text") == d.entries[first].description
    d.palette.see(first)
    d.update()
    x, y, _w, h = d.palette.bbox(first)
    count = len(d.spec().body)
    event = type("Event", (), {"x": x + 10, "y": y + h // 2})()      # Tk ne simule pas un double clic
    assert d._palette_double(event) == "break"
    assert len(d.spec().body) == count + 1 or len(node_at(d, loop).children) == 3
    # grilles de lignes : colonnes d'un tableau, lignes d'une fiche
    table = d.insert_node("table", loop)
    d.select(table)
    d.update()
    editor = next(e for e in widgets_of(d.props, RowEditor) if [c.key for c in e.columns] == ["label", "value", "width"])
    count = len(node_at(d, table).get("columns"))
    editor.add()
    editor.vars[-1]["label"].set("Nouveau")
    editor.vars[-1]["value"].set("{a.id}")
    editor.vars[-1]["width"].set("15")
    assert node_at(d, table).get("columns")[-1] == {"label": "Nouveau", "value": "{a.id}", "width": 15}
    editor.vars[-1]["width"].set("abc")                             # largeur invalide : ignorée
    assert "width" not in node_at(d, table).get("columns")[-1]
    editor.move(count, -1)
    assert node_at(d, table).get("columns")[count - 1]["label"] == "Nouveau"
    editor.move(0, -1)                                              # hors limites : rien
    editor.remove(count - 1)
    assert len(node_at(d, table).get("columns")) == count and editor.remove(99) is None
    fields = d.insert_node("fields", loop, None, rows=[{"label": "Statut", "value": "{e.vstatus}"}])
    d.select(fields)
    d.update()
    editor = next(e for e in widgets_of(d.props, RowEditor) if "status" in [c.key for c in e.columns])
    status = next(c for c in editor.columns if c.key == "status")
    value, label = next((v, lab) for v, lab in status.choices if v)
    editor.vars[0]["status"].set(label)
    assert node_at(d, fields).get("rows")[0]["status"] == value
    # boucle des anomalies (sévérités), boucle des valeurs d'un attribut, filtres
    issues = d.insert_entry("loop:issues", "", None)
    d.select(issues)
    d.update()
    box = next(c for c in widgets_of(d.props, ttk.Checkbutton) if c.cget("text") == tr("report.sev.error"))
    box.invoke()
    assert node_at(d, issues).get("severities") == ["error"]
    box.invoke()
    assert "severities" not in node_at(d, issues).props                # plus aucune : toutes les sévérités
    values = d.insert_entry("loop:values", loop, None)
    d.select(values)
    d.update()
    combos = [c for c in widgets_of(d.props, ttk.Combobox) if "justification" in c.cget("values")]
    assert combos
    combos[0].var.set("justification")
    combos[0].event_generate("<<ComboboxSelected>>")
    assert node_at(d, values).get("attribute") == "justification"
    d.select(loop)
    d.update()
    regex = widgets_of(d.props, RegexField)[0]
    regex.var.set("^A_1")
    assert node_at(d, loop).get("filters") == {"id_regex": "^A_1"}           # couverture : valeur, non libellé
    coverage = next(c for c in widgets_of(d.props, ttk.Combobox)
                    if tr("gui.designer.coverage.uncovered") in c.cget("values"))
    coverage.var.set(tr("gui.designer.coverage.uncovered"))
    coverage.event_generate("<<ComboboxSelected>>")
    assert node_at(d, loop).get("filters") == {"id_regex": "^A_1", "coverage": "uncovered"}
    d.flush()
    assert not any(e.startswith(loop + " ") for e in d.errors())
    # section prédéfinie avec options
    pre = d.insert_node("predefined", "", None, section={"kind": "issues"})
    d.select(pre)
    d.update()
    assert any(tr("gui.wizard.options") == f.cget("text") for f in widgets_of(d.props, ttk.Labelframe))
    # colonnes et image dans l'aperçu
    cols = d.insert_node("columns", "")
    d.insert_node("heading", cols, 0, text="Gauche")
    d.insert_node("paragraph", cols, None, text="Droite")
    image = d.insert_node("image", "", None, path="logo.png", caption="Logo")
    text = d.preview_text()
    assert "Gauche" in text and "Droite" in text and "Logo" in text and d.preview.renderer.photos
    # sélecteurs : logo, sortie, image, modèle ; « Créer un modèle… » abandonné ou en erreur ; « Ouvrir »
    entry = d._entry(d, "", lambda v: None, 10)
    dialogs.open_files = [str(base / "logo.png")]
    d._browse_root("logo", entry)
    assert entry.var.get() == "logo.png" and dialogs.calls[-1]["initialdir"] == str(base)
    dialogs.save_files = [str(base / "sortie.docx")]
    d._browse_root("output", entry)
    assert entry.var.get() == "sortie.docx"
    d.select(image)
    d.update()
    dialogs.open_files = [str(base / "logo.png")]
    next(b for b in widgets_of(d.props, ttk.Button) if b.cget("text") == "…").invoke()
    assert node_at(d, image).get("path") == "logo.png"
    assert d.create_template() is None                                 # sélecteur abandonné
    errors = len(dialogs.errors)
    assert d.create_template(tmp_path) is None and len(dialogs.errors) == errors + 1     # un répertoire
    made = create_template(base / "modeles" / "m.docx", mini_app.project)
    dialogs.open_files = [str(made)]
    d._browse_template()
    assert d.spec().page.template == "modeles/m.docx"
    opened = []
    monkeypatch.setattr("reqtrack.system.open_file", lambda p: opened.append(p))
    d.open_template()
    assert opened == [made]
    # Vérifier sans erreur, Enregistrer sans nom, puis avec une erreur refusée
    d.flush()
    assert d.check() == [] and dialogs.infos[-1] == tr("gui.designer.no_errors")
    d.set_props("", name="")
    assert not d.save() and dialogs.errors[-1] == tr("gui.wizard.name_missing")
    d.set_props("", name="essai")
    d.insert_node("paragraph", "", None, text="{e.title}")
    d.flush()
    dialogs.answers = [False]
    assert not d.save() and dialogs.asked[-1].startswith("yesno:")
    # aperçu : calcul en tâche de fond lorsqu'il a été lent, puis erreur du moteur affichée
    d.preview.slow = True
    d.set_props(cols + ".children[0].children[0]", text="Gauche bis")
    assert "Gauche bis" in d.preview_text() and not d.preview.busy
    d.preview.slow = False
    d.set_props(image, path="absent.png")
    text = d.preview_text()
    assert "absent.png" in d.preview.error and d.preview.error in text


def test_TU_REQTRACK_0610_a_project_tab_template(mini_app, monkeypatch):
    app = mini_app
    ptab = app.tab("project")
    base = app.project.base_dir
    assert ptab.template_summary.cget("text") == tr("gui.project.template_none")
    created = ptab.create_report_template(base / "modeles" / "defaut.docx")
    assert created.exists() and app.project.settings["report_template"] == "modeles/defaut.docx"
    assert ptab.template_var.get() == "modeles/defaut.docx"
    assert ptab.template_summary.cget("text") == load_template(created).summary()
    opened = []
    monkeypatch.setattr("reqtrack.system.open_file", lambda p: opened.append(p))
    ptab.open_report_template()
    assert opened == [created]
    assert ptab.set_report_template(base / "absent.docx") == "absent.docx"
    assert ptab.template_summary.cget("fg") != "#333" and ptab.template_summary.cget("text")
    ptab.set_report_template(None)
    assert "report_template" not in app.project.settings and app.modified
