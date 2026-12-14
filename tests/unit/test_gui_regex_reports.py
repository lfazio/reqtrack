"""TU_REQTRACK_0380_a — testeur regex, onglet Rapports et assistant de rapport
(SDD_REQTRACK_FR_0520_a, SDD_REQTRACK_FR_0530_a)."""
import copy
import dataclasses
import re
import tempfile
import webbrowser

import pytest

pytest.importorskip("tkinter")

from reqtrack import system                                                      # noqa: E402
from reqtrack.core.model import DocType, ElementRule, RegexSpec                 # noqa: E402
from reqtrack.extractors import extract                                     # noqa: E402
from reqtrack.gui import regex_tab                                          # noqa: E402
from reqtrack.gui.regex_tab import PALETTE, TARGETS, copy_rule, find_matches, group_colors  # noqa: E402
from reqtrack.gui.report_wizard import format_attributes, parse_attributes, section_label  # noqa: E402
from reqtrack.gui.reports_tab import required_params                            # noqa: E402
from reqtrack.i18n import tr                                                     # noqa: E402
from reqtrack.reports import PRESETS, preset                                     # noqa: E402
from reqtrack.reports.model import ReportSpec, SectionSpec                      # noqa: E402

SAMPLE = "[R] A_1_a : Alpha\ntexte\n[R] A_2_a : Beta\n"
PATTERN = r"^\[(?P<tag>\w+)\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+)$"


# --------------------------------------------------------------------------- fonctions pures
def test_TU_REQTRACK_0380_a_find_matches_and_colors():
    matches = find_matches(PATTERN, re.MULTILINE, SAMPLE)
    assert [(m.index, m.start, m.end, m.text) for m in matches] == [
        (1, 0, 17, "[R] A_1_a : Alpha"), (2, 24, 40, "[R] A_2_a : Beta")]
    assert matches[0].groups == {"tag": (1, 2, "R"), "id": (4, 9, "A_1_a"), "title": (12, 17, "Alpha")}
    assert len(find_matches(r"\w", 0, SAMPLE, limit=5)) == 5
    assert find_matches(r"(?P<x>Z)?A", 0, "A")[0].groups == {}           # groupe non capturé absent
    with pytest.raises(re.error):
        find_matches("(", 0, SAMPLE)
    colors = group_colors([f"g{i}" for i in range(len(PALETTE) + 1)])
    assert colors["g0"] == PALETTE[0] and colors[f"g{len(PALETTE)}"] == PALETTE[0]


def test_TU_REQTRACK_0380_a_copy_rule_targets():
    dt = DocType("T", ElementRule(RegexSpec(r"(?P<id>X)")))
    for target in TARGETS:
        copy_rule(dt, target, RegexSpec(f"motif_{target}"), name="nom")
    assert dt.element.start.pattern == "motif_start" and dt.element.end.pattern == "motif_end"
    assert dt.scope_start.pattern == "motif_scope_start" and dt.revision.pattern == "motif_revision"
    assert dt.derived.marker.pattern == "motif_derived"
    copy_rule(dt, "derived", RegexSpec("autre"))
    assert dt.derived.marker.pattern == "autre"
    assert [r.pattern for r in dt.ignore_lines] == ["motif_ignore"]
    assert (dt.references[0].name, dt.attributes[0].name) == ("nom", "nom")
    with pytest.raises(ValueError):
        copy_rule(dt, "inconnu", RegexSpec("x"))


def test_TU_REQTRACK_0380_a_wizard_helpers():
    assert parse_attributes(" justification = ^T$ ; methode=I ") == {"justification": "^T$", "methode": "I"}
    assert parse_attributes("") == {}
    with pytest.raises(ValueError):
        parse_attributes("sans_egal")
    assert format_attributes({"a": "1", "b": "2"}) == "a=1; b=2"
    assert section_label(0, SectionSpec("coverage", "Couverture")) == "1. coverage — Couverture"
    assert [p.name for p in required_params(preset("impact"))] == ["element"]
    assert required_params(preset("impact", element="UP:A_1_a")) == []
    assert [p.name for p in required_params(preset("comparaison"))] == ["snapshot"]


# --------------------------------------------------------------------------- testeur regex
def test_TU_REQTRACK_0380_a_regex_tab_highlighting(mini_app, pump):
    app = mini_app
    app.select_tab("regex")
    tab = app.tab("regex")
    tab.set_text(SAMPLE)
    tab.set_pattern(PATTERN, ["MULTILINE"])
    assert tab.tagged("match") == ["[R] A_1_a : Alpha", "[R] A_2_a : Beta"]
    assert tab.tagged("g_id") == ["A_1_a", "A_2_a"] and tab.tagged("g_tag") == ["R", "R"]
    assert tab.tagged("g_title") == ["Alpha", "Beta"]
    assert tab.colors == {"tag": PALETTE[0], "id": PALETTE[1], "title": PALETTE[2]}
    assert tab.text.tag_cget("g_id", "background") == PALETTE[1]
    rows = tab.view.rows()
    assert rows[0][:3] == ("1", "1:1", "[R] A_1_a : Alpha") and rows[1][1] == "3:1"
    assert rows[0][3] == "tag='R'; id='A_1_a'; title='Alpha'"
    assert tab.status.cget("text").startswith(tr("gui.regex.count", count=2))
    tab.view.tree.selection_set("2")
    tab._show_selected()

    tab.set_pattern(r"(?P<id>")                               # invalide : message, aucun surlignage
    assert tab.matches == [] and tab.tagged("match") == [] and tab.status.cget("fg") == "#c62828"
    tab.set_pattern("")
    assert tab.status.cget("text") == tr("gui.regex.empty_pattern")

    tab.set_pattern(r"\bBeta\b")
    tab.text.insert("end", "Beta encore\n")                   # modification du texte : réévaluation différée
    app.update()
    assert tab.debouncer.pending and len(tab.matches) == 1
    pump(app, lambda: not tab.debouncer.pending, timeout=5)
    assert tab.tagged("match") == ["Beta", "Beta"]
    tab.field.entry.insert("end", "|Alpha")                   # frappe dans l'expression : idem
    assert tab.debouncer.pending
    tab.debouncer.flush()
    assert len(tab.matches) == 3


def test_TU_REQTRACK_0380_a_regex_tab_project_documents(mini_app, pump, monkeypatch):
    """« Charger un document » : documents déclarés du projet (type concret), puis « Autre fichier… »."""
    from reqtrack.core.model import DocumentRef
    from reqtrack.gui.widgets import KO_COLOR
    app = mini_app
    tab = app.tab("regex")
    menu = tab.load_menu

    def labels() -> list[str]:
        menu.tk.eval(menu.cget("postcommand"))                    # menu reconstruit à l'ouverture
        return ["-" if menu.type(i) == "separator" else menu.entrycget(i, "label")
                for i in range(menu.index("end") + 1)]
    entries = tab.document_entries()
    assert [e[0] for e in entries] == [d.alias for d in app.project.documents] and all(e[3] for e in entries)
    up = app.project.document("UP")
    assert entries[0][1] == tr("gui.regex.doc_entry", alias="UP", file="UP.md", type=up.type)
    assert labels() == [e[1] for e in entries] + ["-", tr("gui.regex.other_file")]
    # document déclaré : extracteur et options de son type concret ; « Extraire comme » renseigné
    calls = []
    monkeypatch.setattr(regex_tab, "extract", lambda path, options, name: calls.append((path, options, name)) or
                        extract(path, options, name))
    app.project.doc_types[up.type].extractor_options = {"encoding": "utf-8"}
    path = app.project.resolve_path(up)
    before = path.read_bytes()
    tab.as_type.set("")
    menu.invoke(0)
    assert tab.status.cget("text") == tr("gui.regex.loading", path=f"UP — {path}")
    pump(app, lambda: not app.tasks)
    assert calls == [(path, {"encoding": "utf-8"}, app.project.doc_types[up.type].extractor)]
    assert tab.as_type.get() == up.type and tab.get_text().startswith("[R] A_1_a : Alpha")
    assert tab.status.cget("text").startswith(tr("gui.regex.loaded", path=f"UP — {path}"))
    assert path.read_bytes() == before                              # lecture seule
    # fichier introuvable : article désactivé ; type inconnu : message, rien de chargé
    app.project.documents.append(DocumentRef("GONE", "absent.md", up.type))
    assert tab.document_entries()[-1][3] is False
    labels()
    gone = len(app.project.documents) - 1
    assert menu.entrycget(gone, "state") == "disabled" and "absent.md" in menu.entrycget(gone, "label")
    app.project.documents[-1].type = "INCONNU"
    assert tab.load_project_document("GONE") is None and tab.status.cget("fg") == KO_COLOR
    with pytest.raises(KeyError):
        tab.load_project_document("NULLE_PART")
    # « Autre fichier… » : fichier choisi par l'utilisateur
    app.dialogs.open_files = [str(app.project.base_dir / "DOWN.md")]
    tab.as_type.set("")
    menu.invoke(menu.index("end"))
    pump(app, lambda: not app.tasks)
    assert calls[-1] == (str(app.project.base_dir / "DOWN.md"), {}, None)
    # projet sans document : article désactivé, puis « Autre fichier… »
    app.project.documents.clear()
    assert labels() == [tr("gui.regex.no_documents"), "-", tr("gui.regex.other_file")]
    assert menu.entrycget(0, "state") == "disabled"


def test_TU_REQTRACK_0380_a_regex_tab_load_and_copy(mini_app, pump, monkeypatch):
    app = mini_app
    tab = app.tab("regex")
    up = app.project.base_dir / "UP.md"
    before = up.read_bytes()
    tab.set_pattern(r"^\[J\]\s*(?P<value>.+)$", ["MULTILINE"])
    tab.load_document(up)
    assert tab.status.cget("text") == tr("gui.regex.loading", path=up)
    pump(app, lambda: not app.tasks)
    assert tab.get_text().startswith("[R] A_1_a : Alpha") and tab.tagged("g_value") == ["T", "I", "T"]
    assert tab.status.cget("text").startswith(tr("gui.regex.loaded", path=up))
    assert up.read_bytes() == before                           # lecture seule
    tab.load_document(app.project.base_dir / "absent.md")
    pump(app, lambda: not app.tasks)
    assert tab.status.cget("fg") == "#c62828"
    app.dialogs.open_files = [str(up)]
    tab.on_load()
    pump(app, lambda: not app.tasks)
    assert tab.get_text().startswith("[R] A_1_a")
    # « Extraire comme » : extracteur et options d'un type du projet
    calls = []
    monkeypatch.setattr(regex_tab, "extract", lambda path, options, name: calls.append((options, name)) or
                        extract(path, options, name))
    from reqtrack.core.library import available_types
    assert list(tab.type_box.cget("values")) == ["", *available_types(app.project)]   # bibliothèques comprises
    app.project.doc_types["REQ"].extractor_options = {"encoding": "utf-8"}
    tab.as_type.set("REQ")
    app.dialogs.open_files = [str(up)]
    tab.on_load()
    pump(app, lambda: not app.tasks)
    assert calls == [({"encoding": "utf-8"}, app.project.doc_types["REQ"].extractor)]
    tab.as_type.set("")
    app.dialogs.open_files = [str(up)]
    tab.on_load()
    pump(app, lambda: not app.tasks)
    assert calls[-1] == ({}, None)
    app.tab("project").add_type(dataclasses.replace(copy.deepcopy(app.project.doc_types["REQ"]), name="REQ_BIS"))
    assert "REQ_BIS" in tab.type_box.cget("values")                   # type ajouté dans l'onglet Projet

    app.mark_modified(False)
    tab.copy_to_doc_type("REQ", "attribute", "justification_bis")
    assert app.modified and app.project.doc_types["REQ"].attributes[-1].name == "justification_bis"
    assert app.project.doc_types["REQ"].attributes[-1].pattern == RegexSpec(r"^\[J\]\s*(?P<value>.+)$", ["MULTILINE"])
    dialog = tab.copy_dialog(modal=False)
    dialog.set("target", "reference")
    assert dialog.ok() is False and dialog.error_label.cget("text") == tr("gui.type.name_missing")
    dialog.set("type", "INCONNU")
    assert dialog.ok() is False and dialog.error_label.cget("text") == tr("gui.regex.copy_missing")
    dialog.cancel()
    tab.set_pattern("(")
    with pytest.raises(ValueError):
        tab.copy_to_doc_type("REQ", "start")


# --------------------------------------------------------------------------- assistant
def test_TU_REQTRACK_0380_a_wizard_four_steps_to_report_spec(mini_app, monkeypatch, tmp_path):
    app = mini_app
    tab = app.tab("reports")
    wiz = tab.wizard(modal=False)
    assert wiz.step == 0 and str(wiz.prev_button.cget("state")) == "disabled"
    wiz.set_header(name="exigences_aval", title="Exigences aval", author="Équipe", format="xlsx",
                   output="build/aval.xlsx")
    wiz.next_step()
    assert wiz.step == 1 and wiz.step_label.cget("text") == tr("gui.wizard.step", n=2, total=4,
                                                               name=tr("gui.wizard.step2"))
    wiz.add_section("coverage")
    wiz.add_section("elements", documents=["DOWN"], columns=["id", "title", "vstatus", "attr:derivee"],
                    sort=["-id"], filters={"id_regex": "^B_", "coverage": "all"})
    wiz.add_section("impact", options={"element": "UP:A_1_a"})
    with pytest.raises(ValueError):
        wiz.add_section("inconnue")
    assert wiz.move_section(1, -1) == 0
    assert list(wiz.chosen.get(0, "end")) == ["1. elements", "2. coverage", "3. impact"]
    wiz.remove_section(2)
    assert len(wiz.sections) == 2

    wiz.next_step()                                            # étape 3 : première section affichée
    assert wiz.step == 2 and wiz.shown == 0
    assert [wiz.form["documents"].get(i) for i in wiz.form["documents"].curselection()] == ["DOWN"]
    assert {c for c, v in wiz.form["columns"].items() if v.get()} == {"id", "title", "vstatus"}
    assert wiz.form["extra_columns"].get() == "attr:derivee"
    wiz.form["title"].set("Exigences DOWN")
    wiz.form["id_regex"].set("(")                              # filtre invalide : étape suivante refusée
    wiz.next_step()
    assert wiz.step == 2 and "id_regex" in wiz.error_label.cget("text")
    wiz.form["id_regex"].set("^B_[12]")
    wiz.form["attributes"].set("justification")
    wiz.next_step()
    assert wiz.step == 2 and tr("gui.wizard.attr_syntax", value="justification") in wiz.error_label.cget("text")
    wiz.form["attributes"].set("")
    wiz.show_section(1)                                        # changement de section : saisie conservée
    assert wiz.sections[0].title == "Exigences DOWN" and wiz.sections[0].filters.id_regex == "^B_[12]"
    wiz.configure_section(1, title="Couverture")
    assert wiz.form["title"].get() == "Couverture"
    with pytest.raises(ValueError):
        wiz.configure_section(1, inconnu=1)

    wiz.next_step()                                            # étape 4 : récapitulatif YAML
    assert wiz.step == 3 and str(wiz.next_button.cget("state")) == "disabled"
    summary = wiz.yaml_text.get("1.0", "end-1c")
    assert "name: exigences_aval" in summary and "id_regex: ^B_[12]" in summary
    assert wiz.error_label.cget("text") == "" and wiz.errors() == []

    monkeypatch.setattr(tempfile, "mkdtemp", lambda prefix="": str(tmp_path / "apercu"))
    (tmp_path / "apercu").mkdir()
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    preview = wiz.preview()
    assert preview == tmp_path / "apercu" / "apercu.html" and opened == [preview.as_uri()]
    html = preview.read_text(encoding="utf-8")
    assert "Exigences aval" in html and "B_2_a" in html and "B_3_a" not in html.split("Exigences DOWN")[1][:2000]

    assert wiz.finish() is True
    spec = wiz.result
    assert (spec.name, spec.title, spec.author, spec.format, spec.output) == (
        "exigences_aval", "Exigences aval", "Équipe", "xlsx", "build/aval.xlsx")
    first = spec.sections[0]
    assert (first.kind, first.title, first.documents, first.columns, first.sort) == (
        "elements", "Exigences DOWN", ["DOWN"], ["id", "title", "vstatus", "attr:derivee"], ["-id"])
    assert first.filters.id_regex == "^B_[12]" and spec.sections[1].title == "Couverture"

    app.mark_modified(False)
    tab.add_report(spec)
    assert app.modified and app.project.reports[-1] == spec.to_dict()
    assert ReportSpec.from_dict(app.project.reports[-1]) == spec
    assert tab.selected() == ("project", "exigences_aval")
    with pytest.raises(ValueError):
        tab.add_report(spec)


def test_TU_REQTRACK_0380_a_wizard_errors_and_edit(mini_app):
    app = mini_app
    wiz = app.tab("reports").wizard(modal=False)
    wiz.set_header(name="")
    wiz.go_to(3)
    assert tr("gui.wizard.name_missing") in wiz.errors() and tr("gui.wizard.no_section") in wiz.errors()
    assert wiz.finish() is False and wiz.winfo_exists()
    wiz.set_header(name="x", format="pdf")
    wiz.add_section("elements", documents=["ABSENT"])
    problems = wiz.errors()
    assert any("ABSENT" in p for p in problems) and any("pdf" in p for p in problems)
    wiz.go_to(2)
    assert wiz.shown == 0
    wiz.remove_section(0)
    wiz.go_to(2)
    assert wiz.shown is None and wiz.section_var.get() == ""
    wiz.cancel()
    assert wiz.result is None

    current = app.tab("reports").spec_for("synthese_couverture")
    edit = app.tab("reports").wizard(current, modal=False)
    assert edit.header["name"].get() == "synthese_couverture" and len(edit.sections) == len(current.sections)
    edit.set_header(name="synthese_perso")
    assert edit.finish() is True
    app.tab("reports").replace_report("", edit.result)         # rapport type modifié : copié dans le projet
    assert app.tab("reports").project_names() == ["synthese_perso"]
    assert PRESETS["synthese_couverture"].name == "synthese_couverture"      # rapport type intact


def test_TU_REQTRACK_0380_a_wizard_preview_needs_result(make_app):
    wiz = make_app().tab("reports").wizard(modal=False)
    assert wiz.preview(open_browser=False) is None
    assert wiz.summary_status.cget("text") == tr("gui.need_analysis")


# --------------------------------------------------------------------------- onglet Rapports
def test_TU_REQTRACK_0380_a_reports_tab_generation(mini_app, pump, tmp_path, monkeypatch):
    app = mini_app
    app.select_tab("reports")
    tab = app.tab("reports")
    tree = tab.view.tree
    presets_node, custom_node = tree.get_children("")
    assert [tree.item(i, "text") for i in tree.get_children(presets_node)] == list(PRESETS)
    assert tree.get_children(custom_node) == ()
    opened = []
    monkeypatch.setattr(system, "open_file", opened.append)

    out = tmp_path / "synthese.html"
    assert tab.generate("synthese_couverture", out, open_after=True) is not None
    assert tab.last_label.cget("text") == tr("gui.reports.running", name="synthese_couverture")
    pump(app, lambda: not app.tasks)
    assert out.is_file() and opened == [out] and tab.last_output == out
    assert app.status_var.get() == tr("cli.report_done", path=out)
    tab.open_last()
    assert opened == [out, out]

    impact = tmp_path / "impact.xlsx"                          # paramètre obligatoire fourni
    tab.generate("impact", impact, params={"element": "UP:A_1_a"}, open_after=False)
    pump(app, lambda: not app.tasks)
    assert impact.is_file() and opened == [out, out]

    up = app.project.base_dir / "UP.md"                       # document déclaré : refusé, intact
    before = up.read_bytes()
    tab.generate("synthese_couverture", up, open_after=False)
    pump(app, lambda: not app.tasks)
    assert up.read_bytes() == before and tab.last_label.cget("text") == ""
    assert app.dialogs.errors[-1].startswith(tr("gui.reports.failed", error="").strip())

    assert tab.generate("inconnu", out) is None and "inconnu" in app.dialogs.errors[-1]
    app.dialogs.save_files = [""]
    assert tab.generate("synthese_couverture") is None         # sortie non choisie
    assert tab.default_output(PRESETS["synthese_couverture"]) == ("synthese_couverture.html", "html")

    tab.open_after.set(False)
    tab.select("non_couverts", "preset")
    app.dialogs.save_files = [str(tmp_path / "non_couverts.docx")]
    tab.on_generate()
    pump(app, lambda: not app.tasks)
    assert (tmp_path / "non_couverts.docx").is_file()


def test_TU_REQTRACK_0380_a_reports_tab_definitions(mini_app):
    app = mini_app
    tab = app.tab("reports")
    name = tab.duplicate_report("synthese_couverture")
    assert name == "synthese_couverture_copie" and tab.project_names() == [name]
    assert tab.duplicate_report(name) == "synthese_couverture_copie_copie"
    with pytest.raises(ValueError):
        tab.remove_report("synthese_couverture")             # rapport type : lecture seule
    spec = tab.spec_for(name)
    spec.title = "Synthèse maison"
    tab.replace_report(name, spec)
    assert app.project.reports[0]["title"] == "Synthèse maison"
    with pytest.raises(ValueError):
        tab.replace_report(name, tab.spec_for("synthese_couverture_copie_copie"))
    app.project.reports.append({"name": "cassé", "sections": [{"kind": 3}]})
    tab.fill()                                                  # définition invalide : affichée, sans erreur
    custom = tab.view.tree.get_children("")[1]
    assert [tab.view.tree.item(i, "text") for i in tab.view.tree.get_children(custom)][-1] == "cassé"
    tab.select("cassé", "project")
    app.dialogs.answers = [True]
    tab.on_remove()
    assert "cassé" not in tab.project_names()
    tab.select(name, "project")
    tab.on_duplicate()
    assert len(tab.project_names()) == 3
    app.dialogs.answers = [False]
    tab.on_remove()                                             # suppression refusée par l'utilisateur
    assert len(tab.project_names()) == 3
