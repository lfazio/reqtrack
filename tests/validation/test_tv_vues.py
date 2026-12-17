"""Validation — vues filtrées d'un projet (PTV §3.3, méthode T ; démonstration sous affichage virtuel).

TV_REQTRACK_0610_a.
"""
from __future__ import annotations

import pytest

from reqtrack.compat import read_text
from reqtrack.core.vv import VStatus
from reqtrack.i18n import tr

from vtools import analyse_file, cli, pump_until, yaml_project

REQ = {
    "role": "exigence",
    "element": {"start": r"^\[R\]\s+(?P<id>[A-Z]+_\d{2})\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "item_pattern": r"[A-Z]+_\d{2}",
                    "kind": "couvre"}],
    "attributes": [{"name": "impact", "pattern": r"^\[Impact\]\s*(?P<value>HW|SW)\s*$"},
                   {"name": "derivee", "pattern": r"^\[D\][ \t]*(?P<value>.*?)\s*$"}],
    "derived": {"marker": r"^\[S\]\s*Dérivée\s*$", "justification_attribute": "derivee"},
}
TEST = {
    "role": "test",
    "element": {"start": r"^\[T\]\s+(?P<id>T_\d{2})\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "item_pattern": r"[A-Z]+_\d{2}",
                    "kind": "vérifie"}],
}
RES = {
    "role": "résultat",
    "element": {"start": r"^\[X\]\s+(?P<id>T_\d{2})\s*:\s*\w+\s*$", "end": r"^(?=#)"},
    "references": [{"name": "cas", "pattern": r"^\[X\]\s+(?P<ref>T_\d{2})", "kind": "résultat"}],
    "attributes": [{"name": "verdict", "pattern": r"^\[X\]\s+\S+\s*:\s*(?P<value>\w+)"}],
    "verdict_attribute": "verdict",
    "verdict_map": {"OK": "PASSED", "KO": "FAILED"},
}

# SRS de six exigences : trois logicielles (SW_*), deux matérielles (HW_*), une sans impact. SDS : un
# composant par exigence, un composant mixte (SW_03 et HW_02), un dérivé logiciel et un dérivé sans impact.
# Plan : les exigences logicielles sont vérifiées (une en échec), une seule exigence matérielle.
BU = "".join(f"[R] BU_{n:02d} : Besoin {n}\n" for n in range(1, 4))
SRS = """[R] SW_01 : Acquisition
[S] BU_01
[Impact] SW
[R] SW_02 : Filtrage
[S] BU_01
[Impact] SW
[R] SW_03 : Journal
[S] BU_02
[Impact] SW
[R] HW_01 : Alimentation
[S] BU_02
[Impact] HW
[R] HW_02 : Boîtier
[S] BU_03
[Impact] HW
[R] NX_01 : Documentation
[S] BU_03
"""
SDS = """[R] AL_01 : Pilote
[S] SW_01
[R] AL_02 : Filtre
[S] SW_02
[R] AL_03 : Carte
[S] HW_01
[R] AL_04 : Journal et boîtier
[S] SW_03, HW_02
[R] AL_05 : Chien de garde
[S] Dérivée
[D] Surveillance logicielle
[Impact] SW
[R] AL_06 : Gabarit
[S] Dérivée
[D] Outillage
"""
PTV = """[T] T_01 : Acquisition
[S] SW_01
[T] T_02 : Filtrage
[S] SW_02
[T] T_03 : Journal
[S] SW_03
[T] T_04 : Alimentation
[S] HW_01
"""
RTV = "[X] T_01 : OK\n[X] T_02 : KO\n[X] T_03 : OK\n[X] T_04 : OK\n"
VIEWS = [{"name": "SW", "description": "Exigences logicielles",
          "conditions": [{"document": "SRS", "attribute": "impact", "pattern": "^SW$"}]},
         {"name": "HW", "conditions": [{"document": "SRS", "attribute": "impact", "pattern": "^HW$"}]}]


@pytest.fixture
def hw_sw(tmp_path):
    docs = [{"alias": a, "path": f"{a.lower()}.md", "type": t}
            for a, t in (("BU", "REQ"), ("SRS", "REQ"), ("SDS", "REQ"), ("PTV", "TEST"), ("RTV", "RES"))]
    links = [{"downstream": d, "upstream": u, "kind": k} for d, u, k in (
        ("SRS", "BU", "couvre"), ("SDS", "SRS", "couvre"), ("PTV", "SRS", "vérifie"), ("RTV", "PTV", "résultat"))]
    reports = [{"name": "logiciel", "title": "Couverture du logiciel", "view": "SW", "format": "html",
                "sections": [{"kind": "coverage"}, {"kind": "elements", "documents": ["SRS", "SDS"],
                                                     "columns": ["id", "title", "vstatus"]}]}]
    return yaml_project(tmp_path, {"doc_types": {"REQ": REQ, "TEST": TEST, "RES": RES}, "documents": docs,
                                   "links": links, "views": VIEWS, "reports": reports},
                        bu__md=BU, srs__md=SRS, sds__md=SDS, ptv__md=PTV, rtv__md=RTV)


def ids(result, alias):
    return [e.id for e in result.graph.elements(alias)]


def test_TV_REQTRACK_0610_a_views(hw_sw, tmp_path):
    """Vue SW : SRS logicielle, aval et amont de ses exigences seulement ; vue HW symétrique."""
    from reqtrack.core.views import apply_view
    full = analyse_file(hw_sw)                                                   # 1. projet complet
    assert full.coverage["PTV>SRS"].covered == 4 and full.coverage["PTV>SRS"].total == 6
    assert sorted(i.element for i in full.issues if i.code == "uncovered") == ["HW_02", "NX_01", "NX_01"]
    sw = apply_view(full, "SW")                                                   # 2. vue SW
    assert (ids(sw, "BU"), ids(sw, "SRS")) == (["BU_01", "BU_02"], ["SW_01", "SW_02", "SW_03"])
    assert ids(sw, "SDS") == ["AL_01", "AL_02", "AL_04", "AL_05"]                 # mixte et dérivé SW gardés
    assert ids(sw, "PTV") == ["T_01", "T_02", "T_03"] and ids(sw, "RTV") == ["T_01", "T_02", "T_03"]
    assert {label: (c.covered, c.total) for label, c in sw.coverage.items()} == {
        "SRS>BU": (2, 2), "SDS>SRS": (3, 3), "PTV>SRS": (3, 3), "RTV>PTV": (3, 3)}
    assert [r.target for r in sw.graph.index["SDS"]["AL_04"].references] == ["SW_03"]
    assert not [i for i in sw.issues if i.code in ("uncovered", "unknown_reference")]
    assert [sw.vv.req_status[("SRS", e)] for e in ("SW_01", "SW_02", "SW_03")] == [
        VStatus.VERIFIED, VStatus.FAILED, VStatus.VERIFIED]
    hw = apply_view(full, "HW")                                                   # 3. vue HW
    assert (ids(hw, "SRS"), ids(hw, "SDS"), ids(hw, "PTV")) == (["HW_01", "HW_02"], ["AL_03", "AL_04"], ["T_04"])
    assert [i.element for i in hw.issues if i.code == "uncovered"] == ["HW_02"]
    assert [r.target for r in hw.graph.index["SDS"]["AL_04"].references] == ["HW_02"]
    # 4. ligne de commande et rapport
    code, out, _err = cli("analyse", hw_sw, "--view", "SW", "--fail-on", "warning", "--no-cache")
    assert code == 0 and "Vue : SW (SRS.impact ~ ^SW$) — Exigences logicielles" in out
    assert ["PTV>SRS", "vérifie", "3/3", "100.0", "%"] in [line.split() for line in out.splitlines()]
    assert cli("analyse", hw_sw, "--fail-on", "warning", "--no-cache")[0] == 1
    code, _out, err = cli("analyse", hw_sw, "--view", "XX", "--no-cache")
    assert code != 0 and "« XX »" in err and "SW, HW" in err
    html = tmp_path / "logiciel.html"
    assert cli("report", hw_sw, "--name", "logiciel", "-o", html, "--no-cache")[0] == 0
    text = read_text(html)
    assert "<dt>Vue</dt><dd>SW — Exigences logicielles</dd>" in text
    assert "SW_02" in text and "HW_01" not in text and "AL_03" not in text
    html_hw = tmp_path / "materiel.html"
    assert cli("report", hw_sw, "--name", "logiciel", "--view", "HW", "-o", html_hw, "--no-cache")[0] == 0
    assert "HW_01" in read_text(html_hw) and "SW_02" not in read_text(html_hw)


@pytest.mark.usefixtures("gui_required")
def test_TV_REQTRACK_0610_a_views_gui(make_app, hw_sw, screenshot):
    """Choix de la vue dans la barre d'outils : onglets rafraîchis sans nouvelle analyse."""
    app = make_app()
    assert app.open_project(hw_sw) is True and app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)
    full = app.full_result
    assert app.result is full and list(app.view_combo.cget("values")) == [tr("gui.view.all"), "SW", "HW"]
    app.select_tab("coverage")
    app.view_var.set("SW")
    app.view_combo.event_generate("<<ComboboxSelected>>")
    app.update()
    assert app.full_result is full and app.result.view.name == "SW" and app.tab("coverage").result is app.result
    assert app.summary_var.get().startswith(tr("gui.summary_view", name="SW") + "15 éléments")
    screenshot(app, "TV_0610_couverture_vue_SW")
    app.select_tab("elements")
    app.update()
    screenshot(app, "TV_0610_elements_vue_SW")
    app.select_tab("dashboard")
    app.update()
    assert app.tab("dashboard").data.view == "SW"
    screenshot(app, "TV_0610_tableau_de_bord_vue_SW")
    app.view_var.set(tr("gui.view.all"))
    app.view_combo.event_generate("<<ComboboxSelected>>")
    app.update()
    assert app.result is full and app.tab("dashboard").data.view == ""
    app.select_tab("project")
    app.update()
    tab = app.tab("project")
    assert [tab.views.tree.item(i, "values") for i in tab.views.tree.get_children()] == [
        ("SW", "SRS.impact ~ ^SW$", "15"), ("HW", "SRS.impact ~ ^HW$", "8")]
    screenshot(app, "TV_0610_vues_du_projet")
