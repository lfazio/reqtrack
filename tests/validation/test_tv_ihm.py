"""Validation — démonstrations dans l'interface graphique (méthode D), pilotées sous affichage
virtuel ; chaque démonstration enregistre des captures d'écran (``$REQTRACK_SHOTS``).

TV_REQTRACK_0020_a, TV_REQTRACK_0090_a, TV_REQTRACK_0270_a, TV_REQTRACK_0280_a, TV_REQTRACK_0290_a,
TV_REQTRACK_0300_a, TV_REQTRACK_0320_a, TV_REQTRACK_0380_a, TV_REQTRACK_0480_a.
"""
from __future__ import annotations

import re
import shutil
import time
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("tkinter")

from reqtrack import system                                                      # noqa: E402
from reqtrack.compat import read_text, yaml_load                                  # noqa: E402
from reqtrack.core import library as libs                                      # noqa: E402
from reqtrack.core.model import CheckSpec                            # noqa: E402
from reqtrack.core.project_io import load_project                                 # noqa: E402
from reqtrack.i18n import tr                                                      # noqa: E402

from reqtrack.gui.issues_tab import COLUMNS as ISSUE_COLUMNS                     # noqa: E402
from reqtrack.gui.matrix_tab import CELL, COL_HEADER, ROW_HEADER                  # noqa: E402
from reqtrack.gui.widgets import DERIVED_COLOR, Dialogs                         # noqa: E402

from vtools import At, tree_click, tree_ctrl_click, tree_open_state, tree_point  # noqa: E402
from vtools import (DERIVED_CLASSES, answer_file_dialog, confirm_form, derived_project,  # noqa: E402
                    fingerprints, open_and_analyse, pump_until, rebuild_docx, write)

MAX_EVENT_S = 0.2          # SP_REQTRACK_NFR_0040_a : interface réactive


# --------------------------------------------------------------------------- TV_0020
def test_TV_REQTRACK_0020_a_user_preferences(make_app, tmp_path, screenshot):
    prefs = tmp_path / "configuration"
    first, second = derived_project(tmp_path / "p1"), derived_project(tmp_path / "p2")
    app = make_app(prefs_dir=prefs)
    assert app.prefs.recent_projects == []
    assert app.open_project(first) and app.open_project(second)
    app.geometry("940x640+30+40")                      # ≥ taille minimale, tient dans un écran 1024×768
    app.update()
    screenshot(app, "TV_0020_avant_fermeture")
    app.quit_app()
    assert (prefs / "settings.yaml").is_file()
    assert yaml_load(read_text(prefs / "settings.yaml"))["schema_version"] == 1

    again = make_app(prefs_dir=prefs)
    again.update()
    labels = [again.recent_menu.entrycget(i, "label") for i in range(again.recent_menu.index("end") + 1)]
    assert labels[:2] == [str(second.resolve()), str(first.resolve())]
    assert again.geometry().startswith("940x640")
    screenshot(again, "TV_0020_relance")


# --------------------------------------------------------------------------- TV_0090
def test_TV_REQTRACK_0090_a_type_library(make_app, docs_copy, tmp_path, expected_docs):
    app = make_app()
    assert app.open_project(docs_copy)
    project_tab = app.tab("project")
    # les types de bibliothèque qu'utilisent les documents sont copiés dans le projet, puis exportés
    used = {d.type for d in app.project.documents}
    for name in sorted(used):
        project_tab.copy_type_to_project(name)
    srs = app.project.document("SRS")
    srs_type, srs_params = srs.type, dict(srs.params)
    exported = app.export_types(tmp_path / "types.yaml")
    assert exported and set(yaml_load(read_text(exported))["doc_types"]) == used == set(app.project.doc_types)
    original = {n: t.to_dict() for n, t in app.project.doc_types.items()}
    assert app.save_project()                               # projet (copie) enregistré avec ses types

    app.new_project()
    assert app.project.doc_types == {}
    names = app.import_types(exported)
    assert names == {n: n for n in original}
    assert {n: t.to_dict() for n, t in app.project.doc_types.items()} == original        # identiques
    # utilisables immédiatement : un document SRS déclaré avec le type importé est analysé
    project_tab = app.tab("project")
    project_tab.add_document(docs_copy.parent / "SRS_REQTRACK.md", alias="SRS", doc_type=srs_type,
                             params=srs_params)
    worst = (app.run_analysis(), pump_until(app, lambda: not app.analysing))[1]
    assert len(app.result.graph.elements("SRS")) == expected_docs["elements"]["SRS"]
    assert worst < MAX_EVENT_S
    # conflit de nom : renommage
    names = app.import_types(exported)
    assert names[srs_type] == f"{srs_type}_2" and set(app.project.doc_types) >= {srs_type, f"{srs_type}_2"}


# --------------------------------------------------------------------------- TV_0270
def test_TV_REQTRACK_0270_a_main_window_non_blocking(make_app, large_project, tmp_path, screenshot,
                                                    record_testsuite_property):
    work = tmp_path / "large"
    shutil.copytree(large_project.parent, work, ignore=shutil.ignore_patterns(".reqtrack_cache"))
    app = make_app()
    # fenêtre principale : menus, barre d'outils, onglets, barre d'état
    menus = [app.menubar.entrycget(i, "label") for i in range(app.menubar.index("end") + 1)]
    assert len(menus) == 5 and app.run_button.winfo_exists() and app.cancel_button.winfo_exists()
    assert len(app.notebook.tabs()) == len(app.tabs) >= 9 and app.progress.winfo_exists()
    assert app.open_project(work / large_project.name)
    app.no_cache.set(True)
    app.select_tab("elements")
    sizes = ["960x640", "920x620", "940x630"]              # ≥ taille minimale, dans un écran 1024×768

    def interact(i):
        """Redimensionnement puis défilement, chacun suivi d'un ``update()`` chronométré."""
        app.geometry(sizes[i % 3])
        t0 = time.perf_counter()
        app.update()
        resize = time.perf_counter() - t0
        app.tab("elements").view.tree.yview_moveto((i % 10) / 10)
        t0 = time.perf_counter()
        app.update()
        return resize, time.perf_counter() - t0

    # référence : les mêmes actions sans analyse en cours (coût propre au système de fenêtres)
    reference = [interact(i) for i in range(30)]
    assert app.run_analysis()
    progress, timings = set(), []
    deadline = time.monotonic() + 120
    i = 0
    while app.analysing:                         # défilement et redimensionnement pendant l'analyse
        assert time.monotonic() < deadline
        timings.append(interact(i))
        progress.add(round(app.progress_var.get()))
        i += 1
        time.sleep(0.01)
    app.update()
    assert app.result is not None and sum(len(app.result.graph.elements(a)) for a in app.result.graph.doc_order) == 5000
    assert len(progress) >= 3 and max(progress) == 100, sorted(progress)
    worst = max(max(pair) for pair in timings)
    measures = {                                 # relevés par poste (propriétés JUnit)
        "pire_evenement_ms": worst,
        "redimensionnement_ms": max(r for r, _ in timings), "defilement_ms": max(s for _, s in timings),
        "reference_redimensionnement_ms": max(r for r, _ in reference),
        "reference_defilement_ms": max(s for _, s in reference)}
    for name, value in measures.items():
        record_testsuite_property(f"TV_0270_{name}", round(value * 1000, 1))
    record_testsuite_property("TV_0270_evenements_lents", sum(max(p) >= MAX_EVENT_S for p in timings))
    detail = ", ".join(f"{k} {v * 1000:.0f}" for k, v in measures.items())
    assert worst < MAX_EVENT_S, f"événement traité en {worst * 1000:.0f} ms ({detail})"
    screenshot(app, "TV_0270_analyse_terminee")

    # relance puis annulation : la main est rendue, les résultats précédents sont conservés
    previous = app.result
    assert app.run_analysis()
    pump_until(app, lambda: app.progress_var.get() > 0 or not app.analysing, timeout=60)
    app.cancel_analysis()
    pump_until(app, lambda: not app.analysing, timeout=60)
    assert app.result is previous
    assert app.status_var.get() in (tr("gui.status.cancelled"), tr("gui.status.done", duration=app.result.duration)) \
        or app.status_var.get().startswith(tr("gui.status.done", duration=0)[:10])
    assert str(app.run_button.cget("state")) == "normal"

    # 3. fenêtre à sa taille minimale : l'ascenseur de droite fait apparaître le bas de l'onglet Projet
    from reqtrack.gui.app import MIN_SIZE
    app.geometry(f"{MIN_SIZE[0]}x{MIN_SIZE[1]}")
    app.select_tab("project")
    app.update()
    view, combos = app.main_view, list(app.tab("project").link_combos.values())

    def hidden() -> list:
        bottom = view.canvas.winfo_rooty() + view.canvas.winfo_height()
        return [c for c in combos if c.winfo_rooty() + c.winfo_height() > bottom]
    assert view.scrolling and view.vbar.winfo_ismapped() and hidden() == combos
    assert view.vbar.winfo_rootx() + view.vbar.winfo_width() == app.winfo_rootx() + app.winfo_width()
    app.tk.eval(f"{view.vbar.cget('command')} moveto 1.0")     # ascenseur tiré jusqu'en bas
    app.update()
    assert hidden() == [] and view.canvas.yview()[1] == 1.0
    screenshot(app, "TV_0270_ascenseur")
    label = app.tab("project").base_label                  # molette vers le haut, hors des listes
    for _ in range(30):
        label.event_generate("<Button-4>", x=2, y=2)
    app.update()
    assert view.canvas.yview()[0] == 0 and hidden() == combos


# --------------------------------------------------------------------------- TV_0280
REQ_DOC = "# Spécification\n\n[R] SPEC_01 : Première\n[S] BES_01\n[P] haute\n\n[R] SPEC_02 : Seconde\n[S] BES_02\n"
BES_DOC = "[B] BES_01 : Besoin un\n[B] BES_02 : Besoin deux\n"


def test_TV_REQTRACK_0280_a_project_type_and_check_editors(make_app, tmp_path, screenshot):
    d = tmp_path / "nouveau"
    write(d / "besoins.md", BES_DOC)
    write(d / "spec.md", REQ_DOC)
    app = make_app()
    app.new_project()
    tab = app.tab("project")
    tab.project.base_dir = d
    # un type par document, créé dans l'éditeur
    for name, start, refs in (("BESOIN", r"^\[B\]\s+(?P<id>BES_\d{2})\s*:\s*(?P<title>.+?)\s*$", None),
                              ("SPEC", r"^\[R\]\s+(?P<id>SPEC_\d{2})\s*:\s*(?P<title>.+?)\s*$", True)):
        editor = tab.type_editor(modal=False)
        editor.name.set(name)
        editor.role.set("exigence")
        editor.regex["start"].set(start[:-4] + "(")                    # expression invalide
        assert editor.errors() and editor.ok() is False and editor.winfo_exists()
        assert editor.regex["start"].valid is False
        editor.regex["start"].set(start)                               # corrigée
        if refs:
            references = editor.references
            references.name.set("source")
            references.pattern.set(r"^\[S\]\s*(?P<refs>.+)$", ["MULTILINE"])
            references.item_pattern.set(r"BES_\d{2}")
            references.kind.set("couvre")
            assert references.add() is True
            attributes = editor.attributes
            attributes.name.set("prio")
            attributes.pattern.set(r"^\[P\]\s*(?P<value>\w+)", ["MULTILINE"])
            assert attributes.add() is True
            # essai sur un document : éléments capturés affichés
            assert editor.try_document(d / "spec.md") is True
            pump_until(editor, lambda: editor.trial_worker.finished)
            assert [e.id for e in editor.trial_elements] == ["SPEC_01", "SPEC_02"]
            screenshot(editor, "TV_0280_editeur_de_type")
        assert editor.ok() is True
        tab.add_type(editor.result)
    # deux documents ajoutés par « Ajouter » et le sélecteur de fichier, puis le fichier du premier changé
    # par « … » du dialogue de document ; sous X11, le sélecteur Tk réel est piloté comme par l'utilisateur
    write(d / "archives" / "besoins.md", BES_DOC)
    if app.tk.call("tk", "windowingsystem") == "x11":
        scripted = app.dialogs

        class SystemFiles(type(scripted)):                 # vrais sélecteurs de fichier, messages scriptés
            ask_open_file = Dialogs.ask_open_file
            ask_save_file = Dialogs.ask_save_file
        app.dialogs = SystemFiles()
        for chosen, alias, doc_type in ((d / "archives" / "besoins.md", "BES", "BESOIN"),
                                        (d / "spec.md", "SPEC", "SPEC")):
            seen = answer_file_dialog(app, chosen)
            form = confirm_form(tab, {"alias": alias, "type": doc_type})
            tab.on_add_document()
            assert seen and seen[0]["title"] == tr("gui.project.add_document") and Path(seen[0]["dir"]) == d
            assert tr("gui.files.documents") in seen[0]["filter"] and form and form[0]["path"] == str(chosen)
        assert tab.project.document("BES").path == "archives/besoins.md"
        tab.documents.tree.selection_set("BES")
        seen = answer_file_dialog(app, d / "besoins.md")
        form = confirm_form(tab, browse="path")
        tab.on_edit_document()
        assert seen and seen[0]["title"] == tr("report.col.path") and Path(seen[0]["dir"]) == d / "archives"
        assert form and form[0]["path"] == str(d / "besoins.md")
        app.dialogs = scripted                               # dialogues scriptés pour la suite
    else:                     # sélecteurs natifs (Windows, macOS) : non pilotables, façade couverte par TU
        tab.add_document(d / "besoins.md", alias="BES", doc_type="BESOIN")
        tab.add_document(d / "spec.md", alias="SPEC", doc_type="SPEC")
    assert [(x.alias, x.path) for x in tab.project.documents] == [("BES", "besoins.md"), ("SPEC", "spec.md")]
    tab.add_link("SPEC", "BES", "couvre")
    # une vérification
    checks = app.tab("checks")
    checks.kind.set("attribute_required")
    checks.build_params()
    checks.name.set("priorité")
    checks.form.set_value("attribute", "prio")
    checks.set_documents(["SPEC"])
    checks.severity.set("warning")
    checks.add_check()
    # enregistrement et relecture du YAML
    assert app.save_project_as(d / "projet.rqtk.yaml")
    data = yaml_load(read_text(d / "projet.rqtk.yaml"))
    assert set(data["doc_types"]) == {"BESOIN", "SPEC"}
    assert [x["alias"] for x in data["documents"]] == ["BES", "SPEC"]
    assert data["links"] == [{"downstream": "SPEC", "upstream": "BES", "kind": "couvre"}]
    assert data["checks"][0]["kind"] == "attribute_required" and data["checks"][0]["documents"] == ["SPEC"]
    reloaded = load_project(d / "projet.rqtk.yaml")
    assert reloaded.doc_types["SPEC"].attributes[0].name == "prio"
    assert reloaded.checks == [CheckSpec("attribute_required", "warning", ["SPEC"], {"attribute": "prio"}, "priorité")]
    # le projet construit dans l'IHM s'analyse : la vérification signale SPEC_02
    open_and_analyse(app, d / "projet.rqtk.yaml", use_cache=False)
    assert [(i.code, i.element) for i in app.result.issues if i.check == "priorité"] == [("attribute_required", "SPEC_02")]
    assert app.result.coverage["SPEC>BES"].percent == 100.0
    screenshot(app, "TV_0280_projet_construit")
    # 4. liste déroulante du formulaire des liens : ouverte au-dessus de son champ
    app.select_tab("project")
    app.main_view.scroll(100)
    app.update()
    combo = tab.link_combos["upstream"]
    combo.tk.call("ttk::combobox::Post", combo)
    app.update()
    popdown = combo.tk.call("ttk::combobox::PopdownWindow", combo)
    assert int(app.tk.call("winfo", "rooty", popdown)) + int(app.tk.call("winfo", "height", popdown)) \
        <= combo.winfo_rooty()
    screenshot(app, "TV_0280_liste_des_liens")
    combo.tk.call("ttk::combobox::Unpost", combo)
    # 5. attribut dupliqué puis modifié sans « Appliquer » ; OK enregistre la modification
    editor = tab.type_editor("SPEC", modal=False)
    editor.pages.select(editor.page_views["attributes"])
    editor.update()
    attributes = editor.attributes
    attributes.view.tree.selection_set("0")
    editor.update()
    attributes.on_duplicate()                                       # bouton « Dupliquer »
    assert [a.name for a in attributes.items] == ["prio", "prio_copie"] and attributes.selected() == 1
    attributes.name.set("prio_haute")
    attributes.pattern.set(r"^\[P\]\s*(?P<value>haute)\b", ["MULTILINE"])
    editor.update()
    screenshot(editor, "TV_0280_attribut_duplique")
    assert editor.ok() is True                                      # sans « Appliquer »
    tab.replace_type("SPEC", editor.result)
    assert app.save_project()
    data = yaml_load(read_text(d / "projet.rqtk.yaml"))
    assert data["doc_types"]["SPEC"]["attributes"] == [
        {"name": "prio", "pattern": r"^\[P\]\s*(?P<value>\w+)"},
        {"name": "prio_haute", "pattern": r"^\[P\]\s*(?P<value>haute)\b"}]


# --------------------------------------------------------------------------- TV_0290
def test_TV_REQTRACK_0290_a_analysis_views(make_app, docs_copy, tmp_path, monkeypatch, screenshot):
    opened = []
    monkeypatch.setattr(system, "open_file", opened.append)
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    snapshot = app.take_snapshot(tmp_path / "v1.yaml")
    # 1. filtre _NFR_ et détail
    app.select_tab("elements")
    elements = app.tab("elements")
    elements.set_filter("_NFR_")
    srs = elements.rows("SRS")
    assert srs and all("_NFR_" in i for i in srs)
    assert elements.select(("SRS", srs[0]))
    detail = elements.detail_text()
    assert detail.startswith(f"SRS:{srs[0]} — ") and tr("gui.detail.upstream") in detail
    screenshot(app, "TV_0290_elements_filtres")
    # 3. ouverture du document source (application du système, jamais d'écriture)
    elements.open_selected_document()
    assert opened == [docs_copy.parent / "SRS_REQTRACK.docx"]
    elements.set_filter("")
    # 2. couverture, matrice SDS → SRS, cycle en V, anomalies, impact, comparaison
    app.select_tab("coverage")
    coverage = app.tab("coverage")
    nodes = coverage.children_of("SDS>SRS")
    assert nodes and all(tags in (("covered",), ("uncovered",), ("derived",)) for _, tags in nodes)
    app.select_tab("matrix")
    matrix = app.tab("matrix")
    matrix.show_link("SDS>SRS")
    app.update()
    assert matrix.drawn_cells > 0
    row, col = next((r, c) for r in range(len(matrix.model.rows)) for c in range(len(matrix.model.cols))
                    if matrix.model.has(r, c))
    tip = matrix.tooltip(row, col)
    assert matrix.model.rows[row].id in tip and matrix.model.cols[col].id in tip
    screenshot(app, "TV_0290_matrice")
    app.select_tab("vcycle")
    vcycle = app.tab("vcycle")
    assert {"BU", "SRS", "SDS", "SDD", "PTU", "RTU"} <= set(vcycle.boxes)
    screenshot(app, "TV_0290_cycle_en_v")
    app.select_tab("issues")
    issues = app.tab("issues")
    issues.set_filters(severities=["info"])        # les avertissements de conformité dépendent de la campagne
    issues.activate(issues.view.tree.get_children("")[0])
    assert app.current_tab() == "elements" and elements.selected_key() == ("SRS", "SP_REQTRACK_NFR_0150_a")
    app.show_impact(("SRS", "SP_REQTRACK_FR_0301_a"))
    impact = app.tab("impact")
    assert app.current_tab() == "impact" and impact.items("down") and impact.items("up")
    # comparaison avec un instantané après modification d'une exigence de la copie
    srs_file = docs_copy.parent / "SRS_REQTRACK.md"
    srs_file.write_text(read_text(srs_file).replace("[Exigence] SP_REQTRACK_FR_0301_a : ",
                                                    "[Exigence] SP_REQTRACK_FR_0301_a : Titre révisé — ", 1),
                        encoding="utf-8")
    rebuild_docx(srs_file)                                  # la SRS est lue en DOCX
    open_and_analyse(app, docs_copy, use_cache=True)
    app.compare_snapshot(snapshot)
    assert app.current_tab() == "impact"
    assert impact.diff_rows("modified") == [("SRS:SP_REQTRACK_FR_0301_a", "title, text_hash")]
    assert impact.diff_rows("impacted")
    screenshot(app, "TV_0290_comparaison")
    # 4. Ctrl-clic sur le « + » d'un lien, puis sur le « − » d'une exigence amont, puis sur celui du lien
    app.select_tab("coverage")
    app.update()
    tree = coverage.view.tree
    links = list(tree.get_children(""))
    assert not any(tree_open_state(tree).values())
    tree_ctrl_click(tree, links[0])
    state = tree_open_state(tree)
    assert all(state.values()) and coverage.populated == set(app.result.coverage)
    sds = coverage.link_iid["SDS>SRS"]
    ups = [i for i in tree.get_children(sds) if tree.get_children(i)]
    tree_ctrl_click(tree, ups[0])
    state = tree_open_state(tree)
    assert not any(state[i] for i in ups) and all(state[i] for i in links)
    screenshot(app, "TV_0290_couverture_ctrl_clic")
    tree_ctrl_click(tree, sds)
    assert not any(tree_open_state(tree).values())
    # 5. copie des identifiants : Éléments (Ctrl+C), Couverture (menu contextuel), cellule de la matrice
    popups = []
    monkeypatch.setattr("tkinter.Menu.tk_popup", lambda menu, x, y, entry="": popups.append(menu))
    app.select_tab("elements")
    wanted = [("SRS", i) for i in ("SP_REQTRACK_FR_0301_a", "SP_REQTRACK_FR_0901_a", "SP_REQTRACK_NFR_0040_a")]
    elements.select_keys(wanted)
    assert elements.copier._on_key() == "break"
    assert app.clipboard_get() == "\n".join(i for _d, i in wanted)
    assert app.status_var.get() == tr("gui.copy.done_many", n=3)
    app.select_tab("coverage")
    tree_ctrl_click(tree, sds)                               # le lien et ses exigences dépliés
    first = tree.get_children(sds)[0]
    coverage.copier.popup(At(*tree_point(tree, first)))
    assert popups[-1] is coverage.copier.menu
    coverage.copier.menu.invoke(0)
    assert app.clipboard_get() == coverage.key_of[first][1]
    app.select_tab("matrix")
    matrix.show_link("SDS>SRS")
    matrix._xview("moveto", 0)
    matrix._yview("moveto", 0)
    app.update()
    seen_cols = (matrix.canvas.winfo_width() - ROW_HEADER) // CELL
    seen_rows = (matrix.canvas.winfo_height() - COL_HEADER) // CELL
    row, col = next((r, c) for r in range(min(seen_rows, len(matrix.model.rows)))
                    for c in range(min(seen_cols, len(matrix.model.cols))) if matrix.model.has(r, c))
    cell = (ROW_HEADER + col * CELL + 2, COL_HEADER + row * CELL + 2)
    assert matrix.ids_at(*cell) == (matrix.model.rows[row].id, matrix.model.cols[col].id)
    matrix._context_menu(At(*cell))
    matrix.menu.invoke(1)                                    # identifiant aval
    assert app.clipboard_get() == matrix.model.cols[col].id
    # 6. Anomalies : plage par Maj-clic, copie des lignes complètes, puis avec les en-têtes
    app.project.checks.append(CheckSpec("attribute_required", "warning", ["SDS"], {"attribute": "priorite"},
                                        "priorité"))           # un avertissement par exigence de la SDS
    assert app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)
    app.select_tab("issues")
    issues.set_filters(severities=["error", "warning", "info"])
    itree = issues.view.tree
    rows = itree.get_children("")
    assert len(rows) > 3
    tree_click(itree, rows[0])
    tree_click(itree, rows[2], "Shift")
    assert itree.selection() == rows[:3]
    assert issues.copier._on_key() == "break"
    lines = ["\t".join(row) for row in issues.rows()[:3]]
    assert app.clipboard_get() == "\n".join(lines) and app.status_var.get() == tr("gui.copy.rows_done", n=3)
    issues.copier.popup(At(*tree_point(itree, rows[1])))
    assert popups[-1] is issues.copier.menu and itree.selection() == rows[:3]
    screenshot(app, "TV_0290_anomalies_plage")
    issues.copier.menu.invoke(1)                             # avec les en-têtes
    headers = "\t".join(tr(f"report.col.{c}") for c in ISSUE_COLUMNS)
    assert app.clipboard_get() == "\n".join([headers] + lines)


# --------------------------------------------------------------------------- TV_0300
def test_TV_REQTRACK_0300_a_regex_tester(make_app, docs_copy, screenshot, expected_docs):
    pytest.importorskip("docx")
    app = make_app()
    assert app.open_project(docs_copy)
    srs = app.project.document("SRS")
    source = app.project.resolve_path(srs)
    before = fingerprints([source])
    pattern = libs.document_type(app.project, srs).element.start
    app.select_tab("regex")
    tab = app.tab("regex")
    # 1. SRS chargée depuis le menu, parmi les documents déclarés du projet
    menu = tab.load_menu
    menu.tk.eval(menu.cget("postcommand"))
    labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) != "separator"]
    assert labels == [e[1] for e in tab.document_entries()] + [tr("gui.regex.other_file")]
    assert len(labels) == len(app.project.documents) + 1
    menu.invoke(labels.index(next(e[1] for e in tab.document_entries() if e[0] == "SRS")))
    pump_until(app, lambda: not app.tasks)
    assert tab.as_type.get() == srs.type
    tab.set_pattern(pattern.pattern, list(pattern.flags))
    tab.update_matches()
    expected = expected_docs["elements"]["SRS"]                   # une correspondance par exigence
    assert len(tab.matches) == expected == len(tab.view.rows())
    ids, titles = tab.tagged("g_id"), tab.tagged("g_title")
    assert len(ids) == len(titles) == expected and all(i.startswith("SP_REQTRACK_") for i in ids)
    colors = {t: tab.text.tag_cget(t, "background") for t in ("match", "g_id", "g_title")}
    assert len(set(colors.values())) == 3, colors                  # couleurs différentes
    first = tab.view.rows()[0]
    assert ids[0] in " ".join(map(str, first)) and titles[0] in " ".join(map(str, first))
    from_project = tab.get_text()
    # 2. même fichier choisi par « Autre fichier… », extrait comme le type de la SRS
    app.dialogs.open_files = [str(source)]
    menu.invoke(menu.index("end"))
    pump_until(app, lambda: not app.tasks)
    tab.update_matches()
    assert tab.get_text() == from_project and len(tab.matches) == expected
    assert fingerprints([source]) == before
    screenshot(app, "TV_0300_testeur_regex")


# --------------------------------------------------------------------------- TV_0320
def test_TV_REQTRACK_0320_a_report_wizard(make_app, docs_copy, tmp_path, monkeypatch, screenshot):
    import tempfile
    import webbrowser
    docx = pytest.importorskip("docx")
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: True)
    monkeypatch.setattr(tempfile, "mkdtemp", lambda prefix="": str(tmp_path / "apercu"))
    (tmp_path / "apercu").mkdir()
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    reports = app.tab("reports")
    wiz = reports.wizard(modal=False)
    wiz.set_header(name="nfr_et_anomalies", title="Exigences NFR et anomalies SDD", author="Validation",
                   format="docx", output="../sorties/nfr.docx")
    wiz.next_step()
    wiz.add_section("issues", documents=["SDD"], title="Anomalies SDD")
    wiz.add_section("elements", documents=["SRS"], columns=["id", "title", "vstatus", "attr:justification"],
                    sort=["-id"], filters={"id_regex": "_NFR_", "attributes": {"justification": "T"},
                                           "vstatus": ["VERIFIED", "NOT_RUN", "FAILED", "NOT_TESTED"]},
                    title="Exigences NFR testées")
    assert wiz.move_section(1, -1) == 0                            # éléments en premier
    wiz.next_step()
    wiz.next_step()
    screenshot(wiz, "TV_0320_assistant_recapitulatif")
    assert wiz.errors() == [] and wiz.preview() is not None
    assert wiz.finish() is True
    reports.add_report(wiz.result)
    out = tmp_path / "nfr.docx"
    worker = reports.generate("nfr_et_anomalies", out, open_after=False)
    pump_until(app, lambda: not app.tasks)
    assert worker is not None and out.is_file()
    doc = docx.Document(str(out))
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings == ["Exigences NFR testées", "Anomalies SDD"]
    table = doc.tables[1]
    header = [c.text for c in table.rows[0].cells]
    assert header == ["Identifiant", "Titre", "Statut V&V", "justification"]
    ids = [r.cells[0].text for r in table.rows[1:]]
    expected = sorted((e.id for e in app.result.graph.elements("SRS")
                       if "_NFR_" in e.id and any(re.search("T", v) for v in e.values("justification"))),
                      reverse=True)
    assert ids == expected and ids                                   # filtres et tri respectés
    issues = doc.tables[2]
    assert [c.text for c in issues.rows[0].cells][2] == tr("report.col.doc")
    assert len(issues.rows) > 1 and {r.cells[2].text for r in issues.rows[1:]} == {"SDD"}


# --------------------------------------------------------------------------- TV_0380
def test_TV_REQTRACK_0380_a_derived_in_interface(make_app, tmp_path, screenshot):
    app = make_app()
    open_and_analyse(app, derived_project(tmp_path / "derivees"), use_cache=False)
    app.select_tab("elements")
    elements = app.tab("elements")
    deriv_col = list(elements.view.tree.cget("columns")).index("derivation")
    assert len(elements.rows("DN")) == len(DERIVED_CLASSES)
    for iid in elements.view.tree.get_children(elements.doc_iid["DN"]):
        ident = elements.view.tree.item(iid, "text")
        assert elements.view.tree.item(iid, "values")[deriv_col] == DERIVED_CLASSES[ident].value
    for cls in set(DERIVED_CLASSES.values()):
        elements.set_filter(derivation=cls.value)
        assert set(elements.rows("DN")) == {i for i, c in DERIVED_CLASSES.items() if c == cls}
    elements.set_filter(derivation="")
    assert elements.select(("DN", "DN_02"))
    assert "Besoin interne de journalisation" in elements.detail_text()
    screenshot(app, "TV_0380_elements_derives")
    app.select_tab("coverage")
    coverage = app.tab("coverage")
    nodes = coverage.children_of("DN>UP")
    derived = [(text, tags) for text, tags in nodes if tags == ("derived",)]
    assert len(derived) == 1 and "5" in derived[0][0]
    assert str(coverage.view.tree.tag_configure("derived", "foreground")) == DERIVED_COLOR
    screenshot(app, "TV_0380_couverture")
    app.select_tab("vcycle")
    canvas = app.tab("vcycle").canvas
    texts = [canvas.itemcget(i, "text") for i in canvas.find_withtag("derived")]
    from reqtrack.core.model import Derivation as D
    counts = Counter(DERIVED_CLASSES.values())
    justified, unjustified = counts[D.DERIVED_JUSTIFIED], counts[D.DERIVED_UNJUSTIFIED] + counts[D.DERIVED_UNDECLARED]
    assert texts == [tr("gui.vcycle.derived", justified=justified, unjustified=unjustified)]   # 1 / 3
    assert "box:DN" in canvas.gettags(canvas.find_withtag("derived")[0])
    screenshot(app, "TV_0380_cycle_en_v")


# --------------------------------------------------------------------------- TV_0480
CLIENT_DOC = """
# Recette client

### CLI-01 : Démarrage à distance
Vérifie : CPT_010
Méthode de vérification : T

### CLI-02 : Arrêt d'urgence
Vérifie : CPT_040
Méthode : D
"""


def test_TV_REQTRACK_0480_a_libraries_in_interface(make_app, demo_copy, tmp_path, screenshot):
    """Bibliothèques, paramètres de document, vérification de bibliothèque, copie et exportation,
    entièrement par l'interface (aucune édition du YAML)."""
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    from vtools import ESSAIS_LIBRARY, RECETTE_DOC, declared_documents
    base = demo_copy.parent
    write(base / "bibliotheque.yaml", ESSAIS_LIBRARY)
    write(base / "recette.md", RECETTE_DOC)
    documents = declared_documents(demo_copy) + [base / "recette.md"]
    before = fingerprints(documents)
    app = make_app(demo_copy)
    tab = app.tab("project")

    # 1. la bibliothèque est ajoutée par « Bibliothèques… » ; l'origine des types est affichée
    dialog = tab.libraries_dialog(modal=False)
    assert dialog.add_library(base / "bibliotheque.yaml") == "bibliotheque.yaml"
    screenshot(dialog, "TV_0480_bibliotheques")
    assert dialog.ok() is True
    tab.set_libraries(dialog.result)
    origins = {row[0]: str(row[1]) for row in tab.types.rows()}
    assert origins["SPECIFICATION_WORD"] == tr("gui.library.origin_project")
    assert origins["ESSAIS_GENERIQUE"] == "Essais partagés" and origins["PLAN_TEST_BALISE"] == "Standard"

    # 2. document d'un type générique, avec ses paramètres ; essai du type depuis l'éditeur
    form = tab.document_dialog(path=str(base / "recette.md"), modal=False)
    form.set("type", "ESSAIS_GENERIQUE")
    assert form.ok() is True
    params = tab.params_dialog("ESSAIS_GENERIQUE", modal=False)
    params.form.set_value("prefixe", "REC")
    params.form.set_value("niveau", "###")
    screenshot(params, "TV_0480_parametres_document")
    assert params.ok() is True
    values = {k: v for k, v in params.result.items() if v != libs.find_type(app.project, "ESSAIS_GENERIQUE").params[k].default}
    tab.add_document(form.result["path"], form.result["alias"], form.result["type"], params=values)
    tab.add_link("RECETTE", "CONC", "vérifie")
    assert tab.documents.rows()[-1][6] == "prefixe=REC, niveau=###"

    # 3. vérification de la bibliothèque, sévérité redéfinie ; l'analyse applique les valeurs saisies
    checks = app.tab("checks")
    checks.set_documents(["RECETTE"])
    checks.add_from_library("METHODE_OBLIGATOIRE")
    checks.severity.set("warning")
    checks.on_apply()
    assert app.project.checks[-1] == CheckSpec("", "warning", ["RECETTE"], {}, "", "METHODE_OBLIGATOIRE")
    app.select_tab("checks")
    screenshot(app, "TV_0480_verification_bibliotheque")
    assert app.save_project_as(demo_copy)
    open_and_analyse(app, demo_copy, use_cache=False)
    assert [e.id for e in app.result.graph.elements("RECETTE")] == ["REC-01", "REC-02"]
    assert [(i.element, i.severity) for i in app.result.issues if i.check == "Méthode d'essai renseignée"] == \
        [("REC-02", "warning")]

    # 4. type de bibliothèque copié dans le projet puis adapté ; essai avec des valeurs ; exportation
    app.select_tab("project")
    tab.copy_type_to_project("ESSAIS_GENERIQUE")
    editor = tab.type_editor("ESSAIS_GENERIQUE", modal=False)
    assert editor.trial_params.get() == "{prefixe: REC, niveau: '###'}"   # valeurs du 1er document du type
    assert editor.try_document(base / "recette.md") is True
    pump_until(editor, lambda: editor.trial_worker.finished)
    assert [e.id for e in editor.trial_elements] == ["REC-01", "REC-02"]
    editor.role.set("exigence")
    screenshot(editor, "TV_0480_type_copie")
    assert editor.ok() is True
    tab.replace_type("ESSAIS_GENERIQUE", editor.result)
    assert libs.type_origin(app.project, "ESSAIS_GENERIQUE") is None
    assert libs.load_library(base / "bibliotheque.yaml").doc_types["ESSAIS_GENERIQUE"].role == "test"
    exported = app.export_types(tmp_path / "exportee.yaml", checks=True)
    again = libs.load_library(exported)
    assert again.doc_types["ESSAIS_GENERIQUE"].role == "exigence" and "METHODE_OBLIGATOIRE" in again.checks

    # 5. « Adapter le type… » d'un document qui partage son type : pour ce document seul
    write(base / "client.md", CLIENT_DOC)
    documents.append(base / "client.md")
    before.update(fingerprints([base / "client.md"]))
    tab.add_document(base / "client.md", "CLIENT", "ESSAIS_GENERIQUE", params={"prefixe": "CLI", "niveau": "###"})
    tab.add_link("CLIENT", "CONC", "vérifie")
    tab.documents.tree.selection_set("CLIENT")
    assert tab.type_users("ESSAIS_GENERIQUE") == ["RECETTE", "CLIENT"]
    editor = tab.adapt_type_editor("CLIENT", only_this=True, modal=False)
    assert editor.name.get() == "ESSAIS_GENERIQUE_CLIENT" and editor.pages.index("current") == 2
    attributes = editor.attributes                        # la recette client écrit « Méthode de vérification »
    attributes.view.tree.selection_set("0")
    attributes._on_select()
    attributes.pattern.set(r"^Méthode de vérification\s*:\s*(?P<value>[IADT])\s*$")
    assert attributes.update(0) is True
    screenshot(editor, "TV_0480_adapter_type")
    assert editor.try_own_document() is True              # essai sur le document lui-même
    pump_until(editor, lambda: editor.trial_worker.finished)
    assert [(e.id, e.attr("methode")) for e in editor.trial_elements] == [("CLI-01", "T"), ("CLI-02", "")]
    assert editor.ok() is True
    assert tab.adapt_document_type("CLIENT", editor.result, only_this=True) == "ESSAIS_GENERIQUE_CLIENT"
    assert app.save_project_as(demo_copy)
    open_and_analyse(app, demo_copy, use_cache=False)
    methods = {e.id: e.attr("methode") for alias in ("RECETTE", "CLIENT") for e in app.result.graph.elements(alias)}
    assert methods == {"REC-01": "D", "REC-02": "", "CLI-01": "T", "CLI-02": ""}   # recette inchangée
    assert app.project.document("RECETTE").type == "ESSAIS_GENERIQUE"
    assert fingerprints(documents) == before
