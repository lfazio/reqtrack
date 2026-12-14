"""TU_REQTRACK_0360_a — éditeurs : projet, types de documents, vérifications, ``RegexField``
(SDD_REQTRACK_FR_0440_a, SDD_REQTRACK_FR_0450_a, SDD_REQTRACK_FR_0460_a)."""
import re
from types import SimpleNamespace

import pytest

pytest.importorskip("tkinter")

from tkinter import ttk                                                       # noqa: E402

from reqtrack import system                                                  # noqa: E402
from reqtrack.core.checks import ParamSpec                                   # noqa: E402
from reqtrack.core.model import (DEFAULT_FLAGS, AttributeRule, CheckSpec, ReferenceRule,  # noqa: E402
                                 RegexSpec)
from reqtrack.core.project_io import validate_project                        # noqa: E402
from reqtrack.gui.doctype_editor import flow_mapping, inline_mapping  # noqa: E402
from reqtrack.gui.project_tab import portable_path, unique_name              # noqa: E402
from reqtrack.extractors import supported_extensions                         # noqa: E402
from reqtrack.gui.app import JUNIT_TYPES, MARKDOWN_TYPES                     # noqa: E402
from reqtrack.gui import widgets                                             # noqa: E402
from reqtrack.gui.report_wizard import LOGO_TYPES, OUTPUT_TYPES              # noqa: E402
from reqtrack.gui.widgets import (GREY, KO_COLOR, OK_COLOR, Dialogs, FormDialog, ParamDialog,  # noqa: E402
                                  ParamForm, RegexField, document_filetypes, regex_error, split_list)
from reqtrack.i18n import tr                                                 # noqa: E402


# --------------------------------------------------------------------------- fonctions pures
def test_TU_REQTRACK_0360_a_helpers(tmp_path):
    assert unique_name("SRS", ["UP"]) == "SRS"
    assert unique_name("SRS", ["SRS", "SRS_2"]) == "SRS_3"
    assert unique_name is widgets.unique_name                             # ré-exporté par l'onglet Projet
    (tmp_path / "sous").mkdir()
    assert portable_path(tmp_path / "sous" / "a.md", tmp_path) == "sous/a.md"
    assert portable_path("sous/a.md", tmp_path) == "sous/a.md"            # relatif : au projet, pas au répertoire courant
    assert portable_path("../b.md", tmp_path / "p") == str((tmp_path / "b.md").resolve())
    assert portable_path(tmp_path.parent / "b.md", tmp_path) == str((tmp_path.parent / "b.md").resolve())
    assert split_list(" a, b ,,c ") == ["a", "b", "c"] and split_list(None) == []
    assert regex_error(r"(?P<id>\d+)", 0, ("id",)) == ""
    assert regex_error(r"\d+", 0, ("id",)) == tr("rule.group_missing", group="id")
    assert regex_error("(").startswith(tr("rule.syntax", error="missing ), unterminated subpattern"))
    assert inline_mapping("", "x") == {}
    assert inline_mapping("{a: 1, b: oui}", "x") == {"a": 1, "b": "oui"}
    assert flow_mapping({"tables": True, "n": 2}) == "{tables: true, n: 2}" and flow_mapping({}) == ""
    # clés d'une table des verdicts paramétrée ou à réponses multiples : relues à l'identique
    verdicts = {"{{succes}}": "PASSED", "PASS|OK": "PASSED", "Non conforme|NC": "FAILED", "N/A": "NOT_APPLICABLE",
                "": "NOT_RUN", "a: b": "X", "#x": "Y", "true": "Z"}
    assert inline_mapping(flow_mapping(verdicts), "x") == verdicts
    assert flow_mapping({"{{succes}}": "PASSED"}) == "{'{{succes}}': PASSED}"
    with pytest.raises(ValueError):
        inline_mapping("[1, 2]", "options")
    with pytest.raises(ValueError):
        inline_mapping("{a: [", "options")


# --------------------------------------------------------------------------- RegexField
def test_TU_REQTRACK_0360_a_regex_field_indicator_and_message(tk_root):
    changes = []
    field = RegexField(tk_root, groups=("id",), on_change=lambda: changes.append(1))
    assert len(changes) == 1                             # validation initiale
    assert not field.valid and field.error == tr("gui.regex.empty")
    assert field.indicator.cget("fg") == GREY

    field.entry.insert(0, "^(?P<id>X")                   # frappe : validation immédiate
    assert not field.valid and field.indicator.cget("fg") == KO_COLOR
    assert "position" in field.message.cget("text") and field.message.winfo_manager() == "grid"

    field.entry.insert("end", ")")
    assert field.valid and field.indicator.cget("fg") == OK_COLOR
    assert field.message.cget("text") == "" and field.message.winfo_manager() == ""

    field.set(r"^\w+")
    assert field.error == tr("rule.group_missing", group="id")
    field.set(r"^(?P<id>\w+)", ["IGNORECASE", "MULTILINE"])
    assert field.valid and field.flags == ["IGNORECASE", "MULTILINE"]
    assert field.flag_value() == re.IGNORECASE | re.MULTILINE
    assert field.get_spec() == RegexSpec(r"^(?P<id>\w+)", ["IGNORECASE", "MULTILINE"])
    assert len(changes) > 5                              # appelé à chaque frappe et à chaque set

    optional = RegexField(tk_root, optional=True, any_groups=("ref", "refs"))
    assert optional.valid and optional.get_spec() is None
    optional.set(r"\[S\] (?P<x>.+)")
    assert optional.error == tr("rule.groups_missing", groups="ref / refs")
    optional.set_spec(RegexSpec(r"\[S\] (?P<refs>.+)", []))
    assert optional.valid and optional.flags == []
    optional.set_spec(None)
    assert optional.pattern == "" and optional.valid


def test_TU_REQTRACK_0360_a_param_form_and_dialogs(tk_root):
    params = [ParamSpec("attribute", "str", True, label="Attribut"), ParamSpec("pattern", "regex", True),
              ParamSpec("values", "list", False), ParamSpec("strict", "bool", False, default=False),
              ParamSpec("mode", "choice", False, choices=("subset", "equal")), ParamSpec("depth", "int", False),
              ParamSpec("element", "element", False), ParamSpec("snapshot", "path", False)]
    form = ParamForm(tk_root, params, {"values": ["A", "B"], "mode": "equal"}, element_values=["UP:A_1_a"])
    assert form.errors() == [tr("gui.params.required", name="attribute"), f"pattern : {tr('gui.regex.empty')}"]
    assert form.errors(allow_missing=True) == []
    form.set_value("attribute", "justification")
    form.set_value("pattern", r"^[IADT]$")
    form.set_value("strict", True)
    form.set_value("depth", "deux")
    assert form.errors() == [tr("gui.params.int", name="depth")]
    form.set_value("depth", 3)
    form.set_value("element", "UP:A_1_a")
    assert form.errors() == []
    assert form.values() == {"attribute": "justification", "pattern": r"^[IADT]$", "values": ["A", "B"],
                             "strict": True, "mode": "equal", "depth": 3, "element": "UP:A_1_a"}
    form.set_value("pattern", "(")
    assert form.errors(allow_missing=True)[0].startswith("pattern : ")

    dialog = ParamDialog(tk_root, "Paramètres", params[:1], modal=False)
    assert dialog.ok() is False and dialog.error_label.cget("text") == tr("gui.params.required", name="attribute")
    dialog.form.set_value("attribute", "x")
    assert dialog.ok() is True and dialog.result == {"attribute": "x"}

    form_dialog = FormDialog(tk_root, "Formulaire", [("motif", "Motif", "regex"), ("nom", "Nom", "entry"),
                                                     ("type", "Type", "readonly", ["A", "B"]),
                                                     ("ok", "Coché", "check")], {"type": "B"}, modal=False)
    form_dialog.set("motif", "(")
    assert form_dialog.ok() is False and form_dialog.error_label.cget("text").startswith("motif : ")
    form_dialog.set("motif", r"\d+")
    form_dialog.set("nom", "n")
    assert form_dialog.ok() is True
    assert form_dialog.result == {"nom": "n", "type": "B", "ok": False, "motif": r"\d+"}
    cancelled = FormDialog(tk_root, "x", [("a", "A", "entry")], modal=False)
    cancelled.cancel()
    assert cancelled.result is None


# --------------------------------------------------------------------------- onglet Projet
def test_TU_REQTRACK_0360_a_project_documents_and_links(mini_app, monkeypatch):
    app = mini_app
    tab = app.tab("project")
    assert [r[0] for r in tab.documents.rows()] == ["UP", "DOWN", "TST", "RES"]
    assert tab.documents.rows()[0][3:] == ("3", tr("gui.state.ok"), "", "")
    assert tab.links.rows() == [("DOWN", "couvre", "UP"), ("TST", "vérifie", "DOWN"), ("RES", "résultat", "TST")]
    app.mark_modified(False)

    new = app.project.base_dir / "nouveau doc.md"
    doc = tab.add_document(new, doc_type="REQ")
    assert (doc.alias, doc.path, doc.type) == ("NOUVEAU_DOC", "nouveau doc.md", "REQ")
    assert app.modified and tab.documents.rows()[-1][:4] == ("NOUVEAU_DOC", "REQ", "nouveau doc.md", "—")
    with pytest.raises(ValueError, match="UP"):
        tab.add_document(new, alias="UP")
    with pytest.raises(ValueError):
        tab.add_document(new, alias="X", doc_type="INCONNU")
    with pytest.raises(ValueError):
        tab.add_document("", alias="Y")

    tab.add_link("NOUVEAU_DOC", "DOWN", "couvre")
    for args in (("NOUVEAU_DOC", "DOWN", "couvre"), ("NOUVEAU_DOC", "NOUVEAU_DOC", "couvre"),
                 ("NOUVEAU_DOC", "ABSENT", "couvre"), ("NOUVEAU_DOC", "UP", "inconnue")):
        with pytest.raises(ValueError):
            tab.add_link(*args)
    app.project.checks.append(CheckSpec("derived_justified", "error", ["NOUVEAU_DOC"], {}, "c"))
    tab.update_document("NOUVEAU_DOC", new_alias="NV", description="renommé")
    assert app.project.links[-1].downstream == "NV" and app.project.checks[-1].documents == ["NV"]
    assert app.project.document("NV").description == "renommé"
    tab.update_document("NV", path=app.project.base_dir / "autre.md")
    assert app.project.document("NV").path == "autre.md"
    tab.remove_link(len(app.project.links) - 1)
    tab.add_link("NV", "UP", "couvre")
    tab.remove_document("NV")
    assert app.project.document("NV") is None and app.project.checks[-1].documents == []
    assert all("NV" not in (l.downstream, l.upstream) for l in app.project.links)

    # liens par le formulaire ; erreurs affichées par l'application
    tab.link_vars["downstream"].set("RES")
    tab.link_vars["upstream"].set("UP")
    tab.on_add_link()
    assert ("RES", "couvre", "UP") in tab.links.rows()
    tab.on_add_link()
    assert app.dialogs.errors[-1] == tr("gui.project.link_dup")
    tab.links.tree.selection_set(str(len(app.project.links) - 1))
    tab.on_remove_link()
    assert ("RES", "couvre", "UP") not in tab.links.rows()

    # informations et propagation
    tab.vars["version"].set("2.0")
    tab.propagate.set(False)
    tab._propagate_changed()
    assert app.project.version == "2.0" and app.project.settings["propagate_status"] is False

    # « Ouvrir » délègue à l'application du système : le document n'est jamais écrit
    opened = []
    monkeypatch.setattr(system, "open_file", opened.append)
    before = (app.project.base_dir / "UP.md").read_bytes()
    tab.documents.tree.selection_set("UP")
    tab.on_open_document()
    assert opened == [app.project.base_dir / "UP.md"]
    assert (app.project.base_dir / "UP.md").read_bytes() == before
    tab.on_show_document()
    assert app.current_tab() == "elements"


def test_TU_REQTRACK_0360_a_project_dialogs(mini_app):
    app, tab = mini_app, mini_app.tab("project")
    dialog = tab.document_dialog(path=str(app.project.base_dir / "plan.md"), modal=False)
    assert dialog.values()["alias"] == "PLAN" and dialog.values()["type"] == "REQ"
    dialog.set("alias", "UP")
    assert dialog.ok() is False and "UP" in dialog.error_label.cget("text")
    dialog.set("alias", "PLAN")
    assert dialog.ok() is True and dialog.result["path"].endswith("plan.md")
    edit = tab.document_dialog(app.project.document("UP"), modal=False)
    assert edit.values()["path"] == "UP.md" and edit.ok() is True       # alias inchangé accepté

    # sans type propre au projet, les types de la bibliothèque standard restent proposés
    app.project.doc_types.clear()
    dialog = tab.document_dialog(path=str(app.project.base_dir / "autre.md"), modal=False)
    assert dialog.values()["type"] == "EXIGENCE_BALISEE"
    dialog.cancel()


def test_TU_REQTRACK_0360_a_project_types(mini_app):
    app, tab = mini_app, mini_app.tab("project")
    # types du projet d'abord, puis ceux de la bibliothèque standard
    assert [r[0] for r in tab.types.rows()][:3] == ["REQ", "TEST", "RES"]
    assert [r[1] for r in tab.types.rows()][:4] == [tr("gui.library.origin_project")] * 3 + [tr("gui.library.standard")]
    assert tab.types.rows()[0][5] == "UP, DOWN"
    name = tab.duplicate_type("REQ")
    assert name == "REQ_copie" and app.project.doc_types[name] is not app.project.doc_types["REQ"]
    with pytest.raises(ValueError, match="UP, DOWN"):
        tab.remove_type("REQ")                          # type utilisé
    with pytest.raises(ValueError):
        tab.add_type(app.project.doc_types["TEST"])
    renamed = app.project.doc_types["RES"]
    renamed.name = "RESULTAT"
    tab.replace_type("RES", renamed)
    assert list(app.project.doc_types) == ["REQ", "TEST", "RESULTAT", "REQ_copie"]
    assert app.project.document("RES").type == "RESULTAT"
    with pytest.raises(ValueError):
        tab.replace_type("RESULTAT", app.project.doc_types["TEST"])
    tab.types.tree.selection_set("REQ_copie")
    tab.on_remove_type()
    assert "REQ_copie" not in app.project.doc_types
    tab.types.tree.selection_set("REQ")
    tab.on_remove_type()                                # refus affiché, rien supprimé
    assert "REQ" in app.project.doc_types and "UP, DOWN" in app.dialogs.errors[-1]


# --------------------------------------------------------------------------- éditeur de type
def test_TU_REQTRACK_0360_a_doctype_editor_validation(mini_app):
    tab = mini_app.tab("project")
    original = mini_app.project.doc_types["REQ"]
    editor = tab.type_editor("REQ", modal=False)
    assert editor.errors() == []
    built = editor.build()
    assert built == original

    editor.regex["start"].set(r"^\[R\]\s+(?P<id>\S+")    # expression invalide : OK refusé
    assert editor.ok() is False and editor.result is None and editor.winfo_exists()
    assert editor.error_label.cget("text").startswith(tr("gui.type.start"))
    editor.regex["start"].set(r"^\[R\]\s+(?P<ident>\S+)")
    assert tr("rule.group_missing", group="id") in editor.errors()[0]
    editor.regex["start"].set(r"^\[R\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+?)\s*$")
    editor.name.set("TEST")
    assert editor.errors() == [tr("gui.type.exists", name="TEST")]
    editor.name.set("")
    assert editor.errors() == [tr("gui.type.name_missing")]
    editor.name.set("REQ_V2")
    editor.options.set("{a: [")
    assert editor.ok() is False
    editor.options.set("{include_headers: true}")
    editor.verdict_map.set("{OK: PASSED}")
    assert editor.ok() is True
    dt = editor.result
    assert dt.name == "REQ_V2" and dt.extractor_options == {"include_headers": True}
    assert dt.verdict_map == {"OK": "PASSED"} and dt.derived.justification_attribute == "derivee"
    assert [r.name for r in dt.references] == ["source"]

    new = tab.type_editor(modal=False)                  # nouveau type : valeurs par défaut valides
    assert new.errors() == [] and new.build().name == "NOUVEAU_TYPE"
    new.cancel()
    assert new.result is None


def test_TU_REQTRACK_0360_a_doctype_editor_layout(mini_app):
    editor = mini_app.tab("project").type_editor("REQ", modal=False)
    general, references, attributes, params, structure, _trial = editor.pages.tabs()
    assert [editor.pages.tab(i, "text") for i in range(6)] == [
        tr(f"gui.type.page.{k}") for k in ("general", "references", "attributes", "params", "structure", "trial")]
    views = editor.page_views                                     # pages à ascenseur
    assert [str(views[k]) for k in ("general", "references", "attributes")] == [general, references, attributes]
    assert editor.ignore_lines.master is views["general"].content  # lignes ignorées : page Général
    assert editor.references.master is views["references"].content
    assert editor.attributes.master is views["attributes"].content
    assert str(editor.params.master) == params
    assert str(editor.numbering_field.master) == structure and str(editor.heading_field.master) == structure
    for page in range(6):                                         # à la taille par défaut, boutons visibles
        editor.pages.select(page)
        editor.update()
        assert editor.buttons.winfo_ismapped()
        assert editor.buttons.winfo_y() + editor.buttons.winfo_height() <= editor.winfo_height()
    for key, lst in (("references", editor.references), ("attributes", editor.attributes)):
        editor.pages.select(views[key])                           # 980 × 720 : liste et formulaire sans ascenseur
        editor.update()
        assert not views[key].scrolling and lst.form.winfo_ismapped()
        assert int(lst.view.tree.cget("height")) == 8
    # fenêtre basse : les pages défilent ; choisir un attribut amène son formulaire en vue
    editor.geometry("980x380")
    editor.pages.select(0)
    editor.update()
    assert views["general"].scrolling and views["general"].vbar.winfo_ismapped()
    editor.pages.select(views["attributes"])
    editor.update()
    view, attrs = views["attributes"], editor.attributes
    assert view.scrolling and view.canvas.yview()[0] == 0

    def shown(widget) -> bool:
        top = view.canvas.winfo_rooty()
        return top <= widget.winfo_rooty() and widget.winfo_rooty() + widget.winfo_height() <= top + view.canvas.winfo_height()

    assert not shown(attrs.form)
    attrs.view.tree.selection_set("1")
    editor.update()
    assert attrs.name.get() == attrs.items[1].name and shown(attrs.form) and view.canvas.yview()[0] > 0
    first = view.canvas.yview()[0]
    view.see(attrs.form)                                          # déjà visible : rien ne bouge
    assert view.canvas.yview()[0] == first
    view.see(attrs.view)                                          # au-dessus : remonte jusqu'à lui
    editor.update()
    assert shown(attrs.view) and view.canvas.yview()[0] < first
    view.canvas.yview_moveto(0)                                   # double clic : formulaire en vue, curseur
    editor.update()                                               # dans le champ Expression
    assert not shown(attrs.form)
    assert attrs.edit(1) is True
    editor.update()
    assert shown(attrs.form) and str(editor.focus_lastfor()) == str(attrs.pattern.entry)
    # un message d'erreur agrandit la page : la zone de défilement suit
    height = view.wanted_height()
    attrs.pattern.set("(")
    attrs.pattern.validate()
    editor.update()
    assert view.wanted_height() > height and view.canvas.cget("scrollregion").split()[-1] == str(view.wanted_height())
    editor.cancel()


def test_TU_REQTRACK_0360_a_doctype_editor_rule_lists(mini_app):
    editor = mini_app.tab("project").type_editor("REQ", modal=False)
    refs, attrs, ignore = editor.references, editor.attributes, editor.ignore_lines
    assert refs.view.rows()[0][0] == "source" and len(attrs.items) == 2

    refs.name.set("parent")
    refs.pattern.set(r"^\[P\]\s*(?P<id>.+)$")           # ni ref ni refs
    assert refs.add() is False and refs.message.cget("text") == tr("rule.groups_missing", groups="ref / refs")
    refs.pattern.set(r"^\[P\]\s*(?P<ref>\S+)$")
    refs.kind.set("raffine")
    assert refs.add() is True and refs.items[-1] == ReferenceRule("parent", RegexSpec(r"^\[P\]\s*(?P<ref>\S+)$"),
                                                                   None, "raffine")
    refs.view.tree.selection_set("1")
    refs._on_select()
    assert refs.name.get() == "parent"
    refs.name.set("")
    assert refs.update(1) is False and refs.message.cget("text") == tr("gui.type.name_missing")
    assert refs.move(1, -1) == 0 and refs.items[0].name == "parent"
    refs.remove(0)
    assert [r.name for r in refs.items] == ["source"]

    attrs.name.set("priorite")
    attrs.pattern.set(r"^\[P\]\s*(?P<value>\w+)")
    attrs.multiple.set(True)
    attrs.split.set("(")
    assert attrs.add() is False
    attrs.split.set(r"[,\s]+")
    assert attrs.add() is True
    assert attrs.items[-1] == AttributeRule("priorite", RegexSpec(r"^\[P\]\s*(?P<value>\w+)"), True, r"[,\s]+")
    assert attrs.view.rows()[-1][2] == tr("gui.yes")

    ignore.pattern.set(r"^Page \d+$")
    assert ignore.add() is True
    assert ignore.view.rows() == [(r"^Page \d+$", ", ".join(DEFAULT_FLAGS))]
    # règles invalides chargées depuis le projet : signalées par errors()
    attrs.items.append(AttributeRule("cassé", RegexSpec(r"(?P<valeur>x)")))
    assert any(e.endswith(tr("rule.group_missing", group="value")) for e in editor.errors())
    assert editor.ok() is False


def test_TU_REQTRACK_0360_a_rule_list_duplicate_and_pending(mini_app):
    editor = mini_app.tab("project").type_editor("REQ", modal=False)
    refs, attrs, ignore, params = editor.references, editor.attributes, editor.ignore_lines, editor.params
    # formulaire vierge : voyant gris, aucun message ; ajouter une règle vide reste refusé
    assert refs.current is None and not refs.pending()
    assert not refs.pattern.message.winfo_ismapped() and refs.pattern.indicator.cget("fg") == GREY
    assert not refs.pattern.valid and refs.pattern.message.cget("text") == ""
    refs.name.set("vide")
    assert refs.add() is False and refs.message.cget("text") == tr("gui.regex.empty")

    # Dupliquer : copie placée juste après l'original, choisie, nom prêt à être changé
    original = attrs.items[0]
    editor.pages.select(2)                                                # page « Attributs » affichée
    editor.update()
    assert attrs.duplicate(0) == 1
    assert [a.name for a in attrs.items] == ["justification", "justification_copie", "derivee"]
    assert attrs.items[1].pattern == original.pattern and attrs.items[1] is not original
    assert attrs.current == 1 and attrs.selected() == 1 and attrs.name.get() == "justification_copie"
    assert str(editor.focus_lastfor()) == str(attrs.name_entry) and attrs.name_entry.selection_present()
    assert attrs.duplicate(0) == 1 and attrs.items[1].name == "justification_copie_2"
    attrs.remove(1)
    assert [a.name for a in attrs.items] == ["justification", "justification_copie", "derivee"]
    assert ignore.add(RegexSpec(r"^Page \d+$")) is True                   # ligne ignorée : copie à l'identique
    assert ignore.duplicate(0) == 1 and ignore.items[1] == ignore.items[0]
    params.name.set("balise")
    params.required.set(False)
    params.default.set("R")
    assert params.add() is True and params.duplicate(0) == 1
    assert [p.name for p in params.items] == ["balise", "balise_copie"]
    params.description.set("Variante")                                   # pas de doublon refusé à tort
    assert params.commit() is True and params.items[1].description == "Variante"

    # modification gardée au changement de ligne, sans « Appliquer »
    attrs.select(1)
    attrs.pattern.set(r"^\[J2\]\s*(?P<value>.+?)\s*$")
    assert attrs.pending()
    attrs.view.tree.selection_set("2")
    editor.update()                                                       # ligne choisie à la souris
    assert attrs.current == 2 and attrs.name.get() == "derivee"
    assert attrs.items[1].pattern.pattern == r"^\[J2\]\s*(?P<value>.+?)\s*$" and not attrs.pending()
    assert attrs.items[0] == original                                     # l'original est intact
    # modification invalide : message, ancienne ligne resélectionnée, saisie conservée
    attrs.name.set("")
    assert attrs.select(0) is False
    editor.update()
    assert attrs.current == 2 and attrs.selected() == 2 and attrs.name.get() == ""
    assert attrs.message.cget("text") == tr("gui.type.name_missing") and attrs.items[2].name == "derivee"
    # OK refusé : page « Attributs » affichée, message « Attributs : … »
    editor.pages.select(0)
    assert editor.ok() is False
    assert editor.pages.index("current") == 2
    assert editor.error_label.cget("text") == f"{tr('gui.type.attributes')} : {tr('gui.type.name_missing')}"
    attrs.name.set("derivee_v2")
    # « Ajouter » depuis une ligne modifiée : nouvelle règle, original inchangé
    assert attrs.add() is True and attrs.current == 3
    assert [a.name for a in attrs.items] == ["justification", "justification_copie", "derivee", "derivee_v2"]
    # double clic : la ligne est chargée et le curseur va dans le champ Expression
    attrs.view.tree.see("0")
    editor.pages.select(2)
    editor.update()
    x, y, _w, h = attrs.view.tree.bbox("0", "#1")
    assert attrs.view.tree.bind("<Double-1>")                             # liaison du double clic
    assert attrs._on_double(SimpleNamespace(y=y + h // 2)) == "break"
    assert attrs._on_double(SimpleNamespace(y=10_000)) is None            # hors des lignes : rien
    editor.update()
    assert attrs.current == 0 and str(editor.focus_lastfor()) == str(attrs.pattern.entry)
    editor.pages.select(3)
    editor.update()
    assert params.edit(0) and str(editor.focus_lastfor()) == str(params.name_entry)
    # OK enregistre la modification non appliquée
    attrs.select(1)
    attrs.split.set(r"[,;]")
    assert editor.ok() is True
    dt = editor.result
    assert [a.name for a in dt.attributes] == ["justification", "justification_copie", "derivee", "derivee_v2"]
    assert dt.attributes[1].split == r"[,;]" and dt.attributes[1].pattern.pattern == r"^\[J2\]\s*(?P<value>.+?)\s*$"
    assert dt.attributes[0] == original and list(dt.params) == ["balise", "balise_copie"]
    assert dt.ignore_lines == [RegexSpec(r"^Page \d+$")] * 2


def test_TU_REQTRACK_0360_a_doctype_editor_trial(mini_app, pump):
    up = mini_app.project.base_dir / "UP.md"
    before = up.read_bytes()
    editor = mini_app.tab("project").type_editor("REQ", modal=False)
    assert editor.try_document(up) is True
    assert editor.trial_status.cget("text") == tr("gui.type.trying", path=up)
    pump(editor, lambda: editor.trial_worker.finished)
    assert [e.id for e in editor.trial_elements] == ["A_1_a", "A_2_a", "A_3_a"]
    assert editor.trial_status.cget("text") == tr("gui.type.trial_done", count=3, headings=0)
    assert editor.trial_view.rows()[0][:2] == ("A_1_a", "Alpha") and "justification=T" in editor.trial_view.rows()[0][4]
    assert up.read_bytes() == before                     # essai en lecture seule

    assert editor.try_document(mini_app.project.base_dir / "absent.md") is True
    pump(editor, lambda: editor.trial_worker.finished)
    assert editor.trial_elements == [] and editor.error_label.cget("text") == editor.trial_error

    editor.regex["start"].set("(")
    assert editor.try_document(up) is False and editor.trial_error
    mini_app.dialogs.open_files = [""]
    assert editor.try_document() is False                # dialogue annulé
    editor.destroy()


# --------------------------------------------------------------------------- vérifications
def test_TU_REQTRACK_0360_a_checks_tab(mini_app):
    app, tab = mini_app, mini_app.tab("checks")
    assert list(tab.documents.get(0, "end")) == ["UP", "DOWN", "TST", "RES"]
    tab.kind.set("attribute_pattern")
    tab.build_params()
    assert [p.name for p in tab.form.params] == ["attribute", "pattern"]
    tab.name.set("justification IADT")
    with pytest.raises(ValueError):
        tab.add_check()                                  # paramètres obligatoires manquants
    tab.on_new()
    assert tab.error.cget("text") and app.project.checks == []
    tab.form.set_value("attribute", "justification")
    tab.form.set_value("pattern", r"^[IADT](, [IADT])*$")
    tab.set_documents(["UP", "DOWN"])
    tab.severity.set("warning")
    app.mark_modified(False)
    spec = tab.add_check()
    assert spec == CheckSpec("attribute_pattern", "warning", ["UP", "DOWN"],
                             {"attribute": "justification", "pattern": r"^[IADT](, [IADT])*$"}, "justification IADT")
    assert app.modified and tab.view.rows() == [("justification IADT", "✓", tr("gui.library.origin_project"),
                                                 "attribute_pattern", "warning", "UP, DOWN")]

    tab.kind.set("derived_justified")
    tab.build_params()
    tab.name.set("dérivées")
    tab.set_documents([])
    tab.view.tree.selection_remove(tab.view.tree.selection())
    tab.on_apply()                                       # sans sélection : ajout
    assert tab.view.rows()[1] == ("dérivées", "✓", tr("gui.library.origin_project"), "derived_justified",
                                  "warning", tr("gui.all"))

    tab.select(0)
    assert tab.kind.get() == "attribute_pattern" and tab.form.raw("attribute") == "justification"
    assert [tab.documents.get(i) for i in tab.documents.curselection()] == ["UP", "DOWN"]
    tab.severity.set("error")
    tab.on_apply()
    assert app.project.checks[0].severity == "error"
    tab.kind.set("inconnue")
    with pytest.raises(ValueError):
        tab.form_spec()
    tab.select(1)
    tab.on_remove()
    assert [c.name for c in app.project.checks] == ["justification IADT"]

    # documents ajoutés ou retirés dans l'onglet Projet : liste resynchronisée, sélection conservée
    tab.set_documents(["UP", "RES"])
    project = app.tab("project")
    project.add_document(app.project.base_dir / "nouveau.md", alias="NEW", doc_type=app.project.documents[0].type)
    assert list(tab.documents.get(0, "end")) == ["UP", "DOWN", "TST", "RES", "NEW"]
    assert [tab.documents.get(i) for i in tab.documents.curselection()] == ["UP", "RES"]
    project.remove_document("RES")
    assert list(tab.documents.get(0, "end")) == ["UP", "DOWN", "TST", "NEW"]
    assert [tab.documents.get(i) for i in tab.documents.curselection()] == ["UP"]


def test_TU_REQTRACK_0360_a_project_modifier_documents(mini_app):
    app = mini_app
    tab = app.tab("project")
    app.mark_modified(False)
    # RES est relié par un lien résultat : il ne peut devenir modificateur qu'une fois le lien retiré
    with pytest.raises(ValueError, match="relié"):
        tab.update_document("RES", modifies="TST")
    tab.remove_link(2)
    assert tab.update_document("RES", modifies="TST").modifies == "TST" and app.modified
    assert {r[0]: r[5] for r in tab.documents.rows()}["RES"] == "TST"
    # un modificateur ne peut être relié ; ni lui-même, ni inconnu, ni en chaîne
    for down, up in (("RES", "TST"), ("TST", "RES")):
        with pytest.raises(ValueError, match="relié"):
            tab.add_link(down, up, "résultat")
    new = app.project.base_dir / "autre.md"
    for modifies, word in (("AUTRE", "lui-même"), ("ZZ", "inconnu"), ("RES", "chaîne")):
        with pytest.raises(ValueError, match=word):
            tab.add_document(new, alias="AUTRE", doc_type="RES", modifies=modifies)
    with pytest.raises(ValueError, match="relié"):         # TST, relié par des liens, ne peut modifier
        tab.update_document("TST", modifies="DOWN")
    tab.add_document(app.project.base_dir / "note.md", alias="NOTE", doc_type="REQ")
    tab.add_document(app.project.base_dir / "note_rt.md", alias="NOTE_RT", doc_type="RES", modifies="NOTE")
    with pytest.raises(ValueError, match="chaîne"):        # NOTE est modifié : il ne peut modifier à son tour
        tab.update_document("NOTE", modifies="TST")
    assert tab.add_document(new, alias="AUTRE", doc_type="RES", modifies="TST").modifies == "TST"
    # renommer le document modifié met à jour ses modificateurs ; le supprimer les rend indépendants
    tab.update_document("TST", new_alias="PLAN")
    assert [d.modifies for d in app.project.documents if d.alias in ("RES", "AUTRE")] == ["PLAN", "PLAN"]
    assert not validate_project(app.project)
    tab.remove_document("PLAN")
    assert {d.alias: d.modifies for d in app.project.documents if d.modifies} == {"NOTE_RT": "NOTE"}

    # dialogue : liste des documents modifiables (sans le document édité), validation et résultat
    dialog = tab.document_dialog(app.project.document("RES"), modal=False)
    combo = next(w for w in dialog.body.winfo_children()
                 if isinstance(w, ttk.Combobox) and str(w.cget("textvariable")) == str(dialog.vars["modifies"]))
    assert list(combo.cget("values"))[0] == "" and "RES" not in combo.cget("values") and "AUTRE" in combo.cget("values")
    dialog.set("modifies", "RES")
    assert dialog.ok() is False and "lui-même" in dialog.error_label.cget("text")
    dialog.set("modifies", "DOWN")
    assert dialog.ok() is True and dialog.result["modifies"] == "DOWN"


# --------------------------------------------------------------------------- sélecteurs de fichier
@pytest.fixture
def tcl_file_dialogs(tk_root):
    """Sélecteurs système remplacés, au niveau des commandes Tcl ``tk_getOpenFile`` et ``tk_getSaveFile``,
    par des enregistreurs : la façade ``Dialogs`` et tkinter s'exécutent réellement, sous Linux, Windows
    et macOS. Les commandes d'origine sont restaurées à la fin."""
    calls: list[tuple[str, dict]] = []
    answers: list[str] = []
    for name in ("tk_getOpenFile", "tk_getSaveFile"):
        tk_root.tk.call("rename", name, f"_reqtrack_{name}")

        def fake(*args, _name=name):
            calls.append((_name, dict(zip(args[::2], args[1::2]))))
            return answers.pop(0) if answers else ""
        tk_root.createcommand(name, fake)
    yield tk_root, calls, answers
    for name in ("tk_getOpenFile", "tk_getSaveFile"):
        tk_root.deletecommand(name)
        tk_root.tk.call("rename", f"_reqtrack_{name}", name)


def test_TU_REQTRACK_0360_a_system_file_dialogs(tcl_file_dialogs, tmp_path):
    root, calls, answers = tcl_file_dialogs
    dialogs = Dialogs()
    # sans filtre ni dossier (cas des documents avant correction : TypeError dans tkinter) : options omises
    answers.append(str(tmp_path / "a.md"))
    assert dialogs.ask_open_file(root) == str(tmp_path / "a.md")
    name, opts = calls[-1]
    assert name == "tk_getOpenFile" and not {"-filetypes", "-initialdir"} & set(opts)
    # filtre, dossier et titre transmis ; abandon → chaîne vide
    assert dialogs.ask_open_file(root, "Choisir", document_filetypes(), str(tmp_path)) == ""
    name, opts = calls[-1]
    assert opts["-title"] == "Choisir" and opts["-initialdir"] == str(tmp_path) and "*.docx" in opts["-filetypes"]
    answers.append(str(tmp_path / "r.html"))
    assert dialogs.ask_save_file(root) == str(tmp_path / "r.html")
    name, opts = calls[-1]
    assert name == "tk_getSaveFile" and not {"-filetypes", "-initialdir", "-initialfile", "-defaultextension"} & set(opts)
    dialogs.ask_save_file(root, "Enregistrer", (("YAML", "*.yaml"),), str(tmp_path), "p.yaml", ".yaml")
    name, opts = calls[-1]
    assert (opts["-initialfile"], opts["-defaultextension"], opts["-initialdir"]) == ("p.yaml", ".yaml", str(tmp_path))
    assert "*.yaml" in opts["-filetypes"]


def test_TU_REQTRACK_0360_a_document_filetypes():
    types = document_filetypes()
    patterns = {f"*{ext}" for ext in supported_extensions()}
    assert types[0][0] == tr("gui.files.documents") and set(types[0][1].split()) == patterns
    assert {p for _label, pats in types[1:-1] for p in pats.split()} == patterns       # un filtre par extracteur
    assert (tr("gui.files.docx"), "*.docx") in types and (tr("gui.files.pdf"), "*.pdf") in types
    assert types[-1] == (tr("gui.files.all"), "*")


def _browse_button(form, key):
    row = list(form.vars).index(key)
    return next(w for w in form.body.grid_slaves(row=row, column=2) if isinstance(w, ttk.Button))


def test_TU_REQTRACK_0360_a_file_choosers(mini_app, tk_root):
    app, tab = mini_app, mini_app.tab("project")
    base, calls, docs = app.project.base_dir, mini_app.dialogs.calls, document_filetypes()
    # « Ajouter » : documents pris en charge, depuis le dossier du projet
    app.dialogs.open_files = [""]
    tab.on_add_document()
    assert calls[-1] == {"kind": "open", "title": tr("gui.project.add_document"), "filetypes": docs,
                         "initialdir": str(base)}
    # « … » du dialogue de document : libellé du champ, dossier du fichier courant, filtre des documents
    (base / "annexes").mkdir()
    chosen = base / "annexes" / "plan.md"
    chosen.write_text("# Plan\n", encoding="utf-8")
    dialog = tab.document_dialog(app.project.document("UP"), modal=False)
    app.dialogs.open_files = [str(chosen)]
    _browse_button(dialog, "path").invoke()
    assert calls[-1] == {"kind": "open", "title": tr("report.col.path"), "filetypes": docs, "initialdir": str(base)}
    assert dialog.values()["path"] == str(chosen)
    app.dialogs.open_files = [""]
    _browse_button(dialog, "path").invoke()                            # abandon : valeur conservée
    assert calls[-1]["initialdir"] == str(base / "annexes") and dialog.values()["path"] == str(chosen)
    assert dialog.ok() is True
    assert tab.update_document("UP", path=dialog.result["path"]).path == "annexes/plan.md"   # relatif au projet
    assert dialog.start_dir("absent/x.md") == str(base) and FormDialog(tk_root, "x", [], modal=False).start_dir("") == ""
    # dialogue JUnit → Markdown : fichier XML à lire, Markdown à produire
    junit = app.junit_dialog(modal=False)
    app.dialogs.open_files, app.dialogs.save_files = [""], [str(base / "rtu.md")]
    _browse_button(junit, "xml").invoke()
    assert calls[-1] == {"kind": "open", "title": tr("gui.junit.xml"), "filetypes": list(JUNIT_TYPES),
                         "initialdir": str(base)}
    _browse_button(junit, "output").invoke()
    assert calls[-1]["kind"] == "save" and calls[-1]["filetypes"] == list(MARKDOWN_TYPES)
    assert junit.values()["output"] == str(base / "rtu.md")
    junit.cancel()
    # essai d'un type, testeur regex : documents pris en charge, depuis le dossier du projet
    editor = tab.type_editor("REQ", modal=False)
    app.dialogs.open_files = [""]
    assert editor.try_document() is False
    assert calls[-1] == {"kind": "open", "title": tr("gui.type.try"), "filetypes": docs, "initialdir": str(base)}
    editor.destroy()
    app.dialogs.open_files = [""]
    app.tab("regex").on_load()
    assert calls[-1] == {"kind": "open", "title": tr("gui.regex.load"), "filetypes": docs, "initialdir": str(base)}
    # paramètre de type chemin : titre = libellé du paramètre
    form = ParamForm(tk_root, [ParamSpec("snapshot", "path", False, label="Instantané")], dialogs=app.dialogs)
    app.dialogs.open_files = [str(base / "s.yaml")]
    next(w for w in form.grid_slaves(column=2) if isinstance(w, ttk.Button)).invoke()
    assert calls[-1]["title"] == "Instantané" and form.values()["snapshot"] == str(base / "s.yaml")
    # assistant de rapport : logo (image) et sortie (rapport), depuis le dossier du projet
    wizard = app.tab("reports").wizard(modal=False)
    app.dialogs.open_files, app.dialogs.save_files = [str(base / "logo.png")], [""]
    assert wizard.browse("logo", "Logo") == str(base / "logo.png")
    assert calls[-1] == {"kind": "open", "title": "Logo", "filetypes": list(LOGO_TYPES), "initialdir": str(base)}
    assert wizard.browse("output", "Sortie") == ""
    assert calls[-1]["kind"] == "save" and calls[-1]["filetypes"] == list(OUTPUT_TYPES)
    wizard.destroy()


# --------------------------------------------------------------------------- listes ouvertes vers le haut
def posted(combo):
    """Ouvre la liste de ``combo`` puis rend (haut, bas) de la liste à l'écran ; la liste est refermée."""
    combo.tk.call("ttk::combobox::Post", combo)
    combo.update()
    popdown = combo.tk.call("ttk::combobox::PopdownWindow", combo)
    top = int(combo.tk.call("winfo", "rooty", popdown))
    bottom = top + int(combo.tk.call("winfo", "height", popdown))
    combo.tk.call("ttk::combobox::Unpost", combo)
    combo.update()
    return top, bottom


def test_TU_REQTRACK_0360_a_link_lists_open_upward(mini_app):
    import tkinter as tk
    from reqtrack.gui.widgets import open_upward, opens_upward
    app = mini_app
    app.geometry("960x700+0+40")
    app.select_tab("project")
    app.update()
    app.main_view.scroll(100)                             # formulaire des liens visible
    app.update()
    combos = app.tab("project").link_combos
    for combo in combos.values():
        assert opens_upward(combo) and combo.cget("values")
        top, bottom = posted(combo)
        assert bottom <= combo.winfo_rooty() and top >= 0, (top, bottom, combo.winfo_rooty())
    # pas de place au-dessus dans l'écran : la liste s'ouvre dessous
    near_top = tk.Toplevel(app)
    near_top.geometry("+0+0")
    combo = open_upward(ttk.Combobox(near_top, values=[f"V{i}" for i in range(12)]))
    combo.pack()
    near_top.update()
    top, _ = posted(combo)
    assert top >= combo.winfo_rooty() + combo.winfo_height()
    # liste non marquée (autre dialogue) : placement de Tk, dessous
    plain = ttk.Combobox(near_top, values=["A", "B"])
    plain.pack()
    near_top.update()
    assert not opens_upward(plain)
    top, _ = posted(plain)
    assert top >= plain.winfo_rooty() + plain.winfo_height()
    open_upward(plain)                                    # redéfinition faite une seule fois par interpréteur
    assert opens_upward(plain)
    name = str(plain)
    plain.destroy()                                       # marque retirée avec le widget
    assert not int(app.tk.eval(f"info exists {{::reqtrack::upward({name})}}"))
    near_top.destroy()
