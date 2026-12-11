"""TU_REQTRACK_0550_a — onglet Conformité (SDD_REQTRACK_FR_0770_a) et zone Conformité du tableau de
bord (SDD_REQTRACK_FR_0610_a)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

pytest.importorskip("tkinter")

from vtools import confirm_form, conformity_project                 # noqa: E402

from reqtrack.core.analysis import analyse                          # noqa: E402
from reqtrack.core.conformity import load_agreements                # noqa: E402
from reqtrack.core.overview import dashboard_data                   # noqa: E402
from reqtrack.core.project_io import load_project                   # noqa: E402
from reqtrack.gui.conformity_tab import ALL_LEVELS, filter_rows     # noqa: E402
from reqtrack.i18n import tr                                        # noqa: E402

BES = "BES"


def key(ident: str) -> tuple[str, str]:
    return (BES, ident)


@pytest.fixture
def conf_app(make_app, tmp_path):
    path = conformity_project(tmp_path / "p")
    app = make_app(path)
    app.on_result(analyse(app.project, use_cache=False))
    app.update()
    return app


def timed(app, action):
    """Exécute une action de l'IHM puis traite les événements ; retourne (valeur, durée)."""
    t0 = time.perf_counter()
    value = action()
    app.update()
    return value, time.perf_counter() - t0


def ids(tab) -> list[str]:
    return [r[0] for r in tab.rows()]


def test_TU_REQTRACK_0550_a_matrix_and_filters(conf_app):
    app, tab = conf_app, conf_app.tab("conformity")
    assert app.show_conformity(BES) is True and app.current_tab() == "conformity"
    assert tab.show("ZZ") is False and app.show_conformity() is True
    rows = tab.rows()
    assert len(rows) == 9
    assert rows[0] == ("BES_001_a", "Saisie des mesures", "C", "C", "", tr("vstatus.VERIFIED"), "",
                       "Couverte par SRS : SP_001_a, SP_008_a — vérifiée par PTV : TV_001_a (Réussi)")
    assert rows[5][2:4] == ("TOTAL", tr("conformity.none_level")) and rows[4][2] == tr("report.value.unset")
    assert rows[7][4] == tr("gui.yes")
    tags = [tab.view.tree.item(i, "tags")[0] for i in tab.view.tree.get_children("")]
    assert tags == ["best", "best", "mid", "na", "best", "none", "best", "mid", "none"]
    assert tab.view.tree.tag_configure("best", "foreground") != tab.view.tree.tag_configure("none", "foreground")
    text = tab.summary_text()
    assert "9 exigence(s)" in text and "C 4 · PC 2 · NC 0 · N/A 1" in text and "sans accord 2" in text
    assert "taux 50.0 %" in text and "1 écart(s)" in text and "9/9" in text
    for level, gaps, issues, expected in (("PC", None, None, ["BES_003_a", "BES_008_a"]),
                                          ("", None, None, ["BES_006_a", "BES_009_a"]),
                                          (ALL_LEVELS, True, None, ["BES_008_a"]),
                                          (ALL_LEVELS, False, True, ["BES_002_a", "BES_003_a", "BES_005_a",
                                                                     "BES_006_a", "BES_007_b", "BES_008_a",
                                                                     "BES_009_a"]),
                                          ("C", None, True, ["BES_002_a", "BES_005_a", "BES_007_b"])):
        _value, duration = timed(app, lambda: tab.set_filters(level, gaps, issues))
        assert ids(tab) == expected and duration < 0.2, (level, gaps, issues)
    tab.set_filters(ALL_LEVELS, False, False)
    assert len(tab.rows()) == 9 and tab.level_var.get() == tr("gui.all")
    tab.view.sort_by("agreed")                      # le tri est conservé au recalcul
    tab.fill()
    assert [r[3] for r in tab.rows()][:4] == ["C"] * 4
    report = app.result.conformity[BES]
    assert len(filter_rows(report.rows, "N/A")) == 1


def test_TU_REQTRACK_0550_a_selection_and_justification(conf_app):
    app, tab = conf_app, conf_app.tab("conformity")
    app.show_conformity(BES)
    assert tab.form_title.cget("text") == tr("gui.conformity.no_selection")
    assert str(tab.apply_button.cget("state")) == "disabled"
    assert tab.select(key("BES_002_a")) == 1
    assert tab.form_title.cget("text") == "BES_002_a : Export des mesures"
    assert tab.expected_label.cget("text") == "C" and tab.agreed_var.get() == "C"
    assert tab.date_label.cget("text") == "2026-12-01"
    assert "Échec" in tab.issues_label.cget("text")
    assert tab.justification_items() == [("SRS", "SP_002_a : Export CSV", tr("vstatus.FAILED")),
                                         ("PTV", "TV_002_a : Export", tr("verdict.FAILED"))]
    tab.select(key("BES_007_b"))
    assert "BES_007_a" in tab.date_label.cget("text")             # accord d'un indice antérieur
    tab.select(key("BES_004_a"))
    assert tab.justification_items() == [] and tab.just_view.tree.item(
        tab.just_view.tree.get_children("")[0], "text") == tr("conformity.not_covered")
    # sélection multiple : synthèse du volet
    assert tab.select([key("BES_006_a"), key("BES_009_a"), key("BES_005_a")]) == 3
    assert tab.form_title.cget("text") == tr("gui.conformity.selection", count=3)
    assert str(tab.adopt_button.cget("state")) == "normal"
    # double clic sur un élément de la justification : onglet Éléments
    tab.select(key("BES_001_a"))
    tree = tab.just_view.tree
    first = tree.get_children(tree.get_children("")[0])[0]
    tree.see(first)
    app.update()
    tab._on_double_just(SimpleNamespace(y=tree.bbox(first)[1] + 2))
    assert app.current_tab() == "elements" and app.tab("elements").selected_key() == ("SRS", "SP_001_a")
    assert tab.open_justification("absent") is False
    # double clic sur une ligne de la matrice
    app.show_conformity(BES)
    iid = next(i for i, r in tab.row_of.items() if r.element.id == "BES_003_a")
    tab.view.tree.see(iid)
    app.update()
    tab._on_double_row(SimpleNamespace(y=tab.view.tree.bbox(iid)[1] + 2))
    assert app.tab("elements").selected_key() == key("BES_003_a")


def test_TU_REQTRACK_0550_a_agreements_editing(conf_app):
    app, tab = conf_app, conf_app.tab("conformity")
    app.show_conformity(BES)
    analysed = app.result
    assert not app.modified
    count, duration = timed(app, lambda: tab.set_level(key("BES_009_a"), "N/A", "Hors périmètre",
                                                         today="2026-12-11"))
    assert count == 1 and duration < 0.2 and app.modified
    row = next(r for r in tab.rows() if r[0] == "BES_009_a")
    assert row[3:5] == ("N/A", tr("gui.yes")) and row[6] == "Hors périmètre"
    assert tab.selected_keys() == [key("BES_009_a")] and tab.date_label.cget("text") == "2026-12-11"
    assert "sans accord 1" in tab.summary_text() and "2 écart(s)" in tab.summary_text()
    # le résultat courant reçoit la matrice et les anomalies recalculées, sans nouvelle analyse
    assert app.result is not analysed and app.result.graph is analysed.graph
    codes = [(i.element, i.code) for i in app.result.issues if i.code.startswith("conformity_")]
    assert ("BES_009_a", "conformity_missing") not in codes and ("BES_009_a", "conformity_gap") in codes
    assert dashboard_data(app.result).conformity[0].missing == 1
    assert "dashboard" in app._stale and "conformity" not in app._stale
    # plusieurs lignes, puis suppression d'un accord
    count, duration = timed(app, lambda: tab.set_level([key("BES_001_a"), key("BES_002_a")], "PC", "Partiel"))
    assert count == 2 and duration < 0.2 and set(tab.selected_keys()) == {key("BES_001_a"), key("BES_002_a")}
    assert app.project.agreements.get(key("BES_002_a")).comment == "Partiel"
    count, _ = timed(app, lambda: tab.set_level(key("BES_009_a"), ""))
    assert count == 1 and app.project.agreements.get(key("BES_009_a")) is None
    assert tab.set_level(key("ABSENT"), "C") == 0
    with pytest.raises(ValueError):
        tab.set_level(key("BES_001_a"), "X")
    # reprendre l'attendu : lignes sans accord dont l'attendu est un niveau valide
    tab.select([key("BES_006_a"), key("BES_009_a"), key("BES_005_a")])
    count, duration = timed(app, tab.on_adopt)
    assert count == 1 and duration < 0.2
    assert app.project.agreements.get(key("BES_009_a")).level == "NC"
    assert app.project.agreements.get(key("BES_006_a")) is None
    assert tab.adopt_expected([key("BES_006_a")]) == 0
    # volet : niveau et commentaire saisis, puis « non convenu »
    tab.select(key("BES_006_a"))
    tab.agreed_var.set("N/A")
    tab.comment.insert("1.0", "Sauvegarde assurée par le client")
    count, _ = timed(app, tab.on_apply)
    assert count == 1 and app.project.agreements.get(key("BES_006_a")).level == "N/A"
    tab.select(key("BES_006_a"))
    tab.agreed_var.set(tr("conformity.none_level"))
    assert tab.on_apply() == 1 and app.project.agreements.get(key("BES_006_a")) is None
    tab.select(key("BES_006_a"))
    tab.agreed_var.set("")
    assert tab.on_apply() == 0


def test_TU_REQTRACK_0550_a_save_and_reopen(conf_app, tmp_path):
    app, tab = conf_app, conf_app.tab("conformity")
    path = app.project_path
    accords = path.parent / "projet.conformite.yaml"
    documents = {p.name: p.read_bytes() for p in path.parent.glob("*.md")}
    app.show_conformity(BES)
    tab.set_level(key("BES_009_a"), "NC", "Hors périmètre", today="2026-12-11")
    tab.set_level(key("BES_003_a"), "PC", "Import limité au format CSV", today="2026-12-11")
    expected = app.project.agreements.to_dict()
    assert app._save_to(path) is True and not app.modified
    assert load_agreements(accords).to_dict() == expected
    assert {p.name: p.read_bytes() for p in path.parent.glob("*.md")} == documents     # documents intacts
    assert app.open_project(path) is True
    assert app.project.agreements.to_dict() == expected
    app.on_result(analyse(app.project, use_cache=False))
    app.update()
    app.show_conformity(BES)
    assert next(r for r in tab.rows() if r[0] == "BES_003_a")[6] == "Import limité au format CSV"


def test_TU_REQTRACK_0550_a_unconfigured_project(make_app, tmp_path):
    path = conformity_project(tmp_path / "sans", configured=False)
    app = make_app(path)
    tab = app.tab("conformity")
    app.select_tab("conformity")
    assert tab.message_label.cget("text") == tr("gui.need_analysis") and tab.reports == {}
    app.on_result(analyse(app.project, use_cache=False))
    app.update()
    app.select_tab("conformity")
    app.update()
    assert tab.message_label.cget("text") == tr("gui.conformity.not_configured")
    assert tab.config_button.winfo_ismapped() and not tab.panes.winfo_ismapped()
    # dialogue : valeurs proposées, puis saisie refusée
    dialog = tab.configure_dialog(modal=False)
    assert dialog.values() == {"file": "essai_de_validation.conformite.yaml", "documents": "BES",
                               "attribute": "conformite", "levels": "C, PC, NC, N/A", "not_applicable": "N/A"}
    dialog.set("documents", "ZZ")
    assert dialog.ok() is False and "conformity.documents[0]" in dialog.error_label.cget("text")
    dialog.set("documents", "BES")
    dialog.set("levels", "C, C")
    assert dialog.ok() is False and "conformity.levels" in dialog.error_label.cget("text")
    dialog.cancel()
    # configuration validée : projet modifié, matrice affichée, accords enregistrés avec le projet
    filled = confirm_form(tab, {"file": str(path.parent / "accords" / "client.yaml")})
    tab.on_configure()
    assert filled and app.modified
    config = app.project.conformity
    assert (config.file, config.documents) == ("accords/client.yaml", ["BES"])
    assert len(tab.rows()) == 9 and "sans accord 9" in tab.summary_text()
    tab.set_level(key("BES_001_a"), "C", today="2026-12-11")
    assert app._save_to(path) is True
    reopened = load_project(path)
    assert reopened.conformity == config
    assert reopened.agreements.get(key("BES_001_a")).level == "C"
    # documents concernés absents du résultat
    tab.apply_config(type(config)(file="x.yaml", documents=["XX"]))
    assert tab.message_label.cget("text") == tr("gui.conformity.no_document", documents="XX")


def test_TU_REQTRACK_0550_a_dashboard_zone(conf_app):
    app = conf_app
    app.select_tab("dashboard")
    app.update()
    dashboard = app.tab("dashboard")
    zones = [z for z in dashboard.zones if z.action == "conformity"]
    assert len(zones) == 1 and zones[0].arg == BES
    assert any("BES — 1 écart(s), 2 sans accord" in dashboard.canvas.itemcget(i, "text")
               for i in dashboard.canvas.find_all() if dashboard.canvas.type(i) == "text")
    dashboard.activate("conformity", BES)
    assert app.current_tab() == "conformity" and app.tab("conformity").alias == BES
