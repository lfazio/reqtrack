"""Acceptation — rapports et intégration continue (méthode D).

TA_REQTRACK_0005_a, TA_REQTRACK_0006_a, TA_REQTRACK_0007_a.
"""
from __future__ import annotations

import re

import pytest

from reqtrack import system
from reqtrack.reports import PRESETS, preset

from vtools import cli, edit_element, open_and_analyse, pump_until, read_docx, read_html, read_xlsx, replace_source

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

FORMATS = ("html", "docx", "xlsx")
WITH_STATUS = ("synthese_couverture", "matrice_verification", "synthese_vv", "liste_elements")


def _solid_fills(wb) -> set:
    return {c.fill.fgColor.rgb for ws in wb.worksheets[1:] for row in ws.iter_rows(min_row=2) for c in row
            if c.fill and c.fill.fill_type == "solid"}


# --------------------------------------------------------------------------- TA_0005
def test_TA_REQTRACK_0005_a_presets_from_reports_tab(make_app, docs_copy, tmp_path, monkeypatch, screenshot):
    opened = []
    monkeypatch.setattr(system, "open_file", opened.append)          # application associée du système
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    snapshot = app.take_snapshot(tmp_path / "instantane.yaml")
    params = {"impact": {"element": "SRS:SP_REQTRACK_FR_0301_a"}, "comparaison": {"snapshot": str(snapshot)}}
    app.select_tab("reports")
    reports = app.tab("reports")
    out_dir = tmp_path / "rapports"
    out_dir.mkdir()
    produced = []
    for name in PRESETS:                                                 # 1. chaque rapport type, trois formats
        for fmt in FORMATS:
            out = out_dir / f"{name}.{fmt}"
            assert reports.generate(name, out, params.get(name), open_after=True) is not None, (name, fmt)
            pump_until(app, lambda: not app.tasks)
            assert app.dialogs.errors == [], app.dialogs.errors
            produced.append(out)
    assert opened == produced and len(produced) == 3 * len(PRESETS)    # 2. ouverts dans l'application associée
    screenshot(app, "TA_0005_onglet_rapports")
    project = app.project
    for name in PRESETS:
        html = read_html(out_dir / f"{name}.html")
        docx_ = read_docx(out_dir / f"{name}.docx")
        xlsx = read_xlsx(out_dir / f"{name}.xlsx")
        # en-tête et sections attendues, identiques dans les trois formats
        assert project.name in html["text"].replace("&#x27;", "'") and project.name in docx_["header"], name
        assert project.name in xlsx["header"], name
        if preset(name).body:                                            # rapport conçu : titres 1 numérotés
            headings = re.findall(r'<h1 id="h\d+"', html["text"])
            assert headings and len(docx_["headings"]) == len(headings) and xlsx["summary"] == "Rapport", name
            assert html["rows"] and docx_["rows"] and xlsx["rows"], name
            continue
        assert len(docx_["headings"]) == len(html["sections"]), name
        if name == "presentation_documents":                            # titres et éléments, sans tableau de rapport
            assert html["rows"] == [] and 'class="flow-el' in html["text"] and len(xlsx["rows"]) == 1, name
        else:
            assert docx_["rows"] == html["rows"] == xlsx["rows"], name
        if name in WITH_STATUS:                                         # code couleur des statuts
            assert re.search(r'class="st-(ok|ko|warn)"', html["text"]), name
            assert "w:shd" in docx_["doc"].element.xml, name
            assert _solid_fills(xlsx["wb"]), name


# --------------------------------------------------------------------------- TA_0006
def test_TA_REQTRACK_0006_a_custom_report_with_wizard(make_app, docs_copy, tmp_path, monkeypatch, screenshot):
    import tempfile
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: True)
    monkeypatch.setattr(tempfile, "mkdtemp", lambda prefix="": str(tmp_path))
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    reports = app.tab("reports")
    wizard = reports.wizard(modal=False)                                 # 1. assistant
    wizard.set_header(name="recette_nfr", title="Exigences non fonctionnelles", author="Recette", format="xlsx",
                      output="../sorties/recette_nfr.xlsx")
    wizard.next_step()
    wizard.add_section("elements", documents=["SRS"], columns=["id", "title", "vstatus", "attr:justification"],
                       sort=["id"], filters={"id_regex": "_NFR_"}, title="Exigences NFR")
    wizard.next_step()
    wizard.next_step()
    assert wizard.errors() == [] and wizard.preview() is not None
    screenshot(wizard, "TA_0006_assistant")
    assert wizard.finish() is True
    reports.add_report(wizard.result)
    assert app.save_project()                                           # 2. enregistrement, réouverture
    again = make_app()
    open_and_analyse(again, docs_copy, use_cache=True)
    assert "recette_nfr" in again.tab("reports").project_names()
    out = tmp_path / "recette_nfr.xlsx"
    assert again.tab("reports").generate("recette_nfr", out, open_after=False) is not None
    pump_until(again, lambda: not again.tasks)
    wb = read_xlsx(out)["wb"]
    sheet = wb.worksheets[1]
    rows = [[c.value for c in row] for row in sheet.iter_rows()]
    assert rows[0] == ["Identifiant", "Titre", "Statut V&V", "justification"]
    expected = sorted(e.id for e in again.result.graph.elements("SRS") if "_NFR_" in e.id)
    assert [r[0] for r in rows[1:]] == expected and expected
    assert all(r[3] for r in rows[1:])                                   # justification renseignée


# --------------------------------------------------------------------------- TA_0007
def test_TA_REQTRACK_0007_a_continuous_integration(docs_copy, tmp_path):
    build = tmp_path / "build"
    code, out, err = cli("analyse", docs_copy, "--fail-on", "error", cwd=tmp_path)     # 1.
    assert code == 0, err
    code, _, err = cli("report", docs_copy, "--preset", "synthese_couverture", "-o", build / "couverture.html",
                       cwd=tmp_path)
    assert code == 0 and (build / "couverture.html").is_file(), err
    edit_element(docs_copy.parent / "SDS_REQTRACK.md", "AL_REQTRACK_FR_0040_a",          # 2.
                 lambda b: replace_source(b, "[Source] SP_REQTRACK_FR_9999_a"))
    code, out, err = cli("analyse", docs_copy, "--fail-on", "error", cwd=tmp_path)
    assert code == 1 and "SP_REQTRACK_FR_9999_a" in out
