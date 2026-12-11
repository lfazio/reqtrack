"""Validation — matrice de conformité (PTV §3.8).

TV_REQTRACK_0520_a (méthode T) et TV_REQTRACK_0530_a (méthode D, captures d'écran). Les essais
portent sur un projet d'essai créé dans un répertoire temporaire et sur une copie de la
documentation : les documents d'origine ne sont jamais modifiés.
"""
from __future__ import annotations

import pytest

pytest.importorskip("docx")

from reqtrack.compat import read_text, yaml_dump, yaml_load         # noqa: E402
from reqtrack.core.analysis import analyse                          # noqa: E402
from reqtrack.core.conformity import agreements_path, set_agreement  # noqa: E402
from reqtrack.core.project_io import load_project, save_project, validate_project  # noqa: E402
from reqtrack.errors import ProjectError                            # noqa: E402
from reqtrack.reports import generate_report, preset                # noqa: E402
from reqtrack.reports.model import ReportSpec, SectionSpec          # noqa: E402

from vtools import (CONFORMITY_NEEDS, cli, conformity_project, declared_documents,  # noqa: E402
                    fingerprints, needs_docx, read_docx, read_html, read_xlsx)

AGREED = {          # identifiant → (niveau, commentaire) convenus avec le client par l'API
    "BES_001_a": ("C", ""), "BES_002_a": ("C", ""), "BES_003_a": ("PC", ""),
    "BES_004_a": ("N/A", "Sans objet pour ce client"), "BES_008_a": ("PC", "Statistiques limitées à la moyenne"),
    "BES_009_a": ("NC", "Alarmes hors fourniture"), "BES_099_a": ("NC", "Besoin retiré"),
}


def conformity_codes(result) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for issue in result.issues:
        if issue.code.startswith("conformity_"):
            out.setdefault(issue.element, []).append((issue.severity, issue.code))
    return {k: sorted(v) for k, v in out.items()}


def test_TV_REQTRACK_0520_a_conformity_matrix(tmp_path):
    project_file = conformity_project(tmp_path / "essai", agreements=False, word=True)
    base = project_file.parent
    documents = declared_documents(project_file)
    before = fingerprints(documents)
    data = yaml_load(read_text(project_file))

    # 1. configuration incohérente refusée avec le chemin de sa clé, puis valide
    data["conformity"] = {"file": "besoins.docx", "documents": ["BES", "ZZ"], "levels": ["C", "PC", "C"],
                          "not_applicable": "SO"}
    project_file.write_text(yaml_dump(data), encoding="utf-8")
    keys = {i.key_path for i in validate_project(load_project(project_file))}
    assert keys == {"conformity.documents[1]", "conformity.levels", "conformity.not_applicable", "conformity.file"}
    with pytest.raises(ProjectError):
        analyse(load_project(project_file), use_cache=False)
    code, _out, err = cli("analyse", str(project_file))
    assert code == 2 and "conformity.file" in err
    data["conformity"] = {"file": "accords_client.yaml", "documents": ["BES"]}
    project_file.write_text(yaml_dump(data), encoding="utf-8")
    project = load_project(project_file)
    assert validate_project(project) == [] and len(project.agreements) == 0

    # niveaux attendus lus dans le document Word ; justification de chaque exigence
    result = analyse(project, use_cache=False)
    rows = {r.element.id: r for r in result.conformity["BES"].rows}
    assert {i: r.expected for i, r in rows.items()} == {
        "BES_001_a": "C", "BES_002_a": "C", "BES_003_a": "PC", "BES_004_a": "N/A", "BES_005_a": "",
        "BES_006_a": "TOTAL", "BES_007_b": "C", "BES_008_a": "C", "BES_009_a": "NC"}
    assert rows["BES_001_a"].justification.text() == \
        "Couverte par SRS : SP_001_a, SP_008_a — vérifiée par PTV : TV_001_a (Réussi)"
    assert rows["BES_002_a"].justification.text().endswith("TV_002_a (Échoué)")
    assert rows["BES_009_a"].justification.text() == "Non couverte"
    assert all(code == "conformity_missing" for v in conformity_codes(result).values() for _s, code in v
               if code not in ("conformity_expected_missing", "conformity_invalid"))

    # 2. accords convenus par l'API, enregistrés avec le projet : seul le fichier des accords est écrit
    for ident, (level, comment) in AGREED.items():
        set_agreement(project.agreements, ("BES", ident), level, comment, today="2026-12-11", graph=result.graph)
    set_agreement(project.agreements, ("BES", "BES_007_a"), "C", today="2026-11-20")   # indice antérieur
    save_project(project, project_file)
    accords = agreements_path(project)
    assert accords == base / "accords_client.yaml" and accords.is_file()
    assert fingerprints(documents) == before
    result = analyse(load_project(project_file), use_cache=False)
    assert conformity_codes(result) == {
        "BES_003_a": [("warning", "conformity_comment_missing")],
        "BES_005_a": [("warning", "conformity_expected_missing"), ("warning", "conformity_missing")],
        "BES_006_a": [("error", "conformity_invalid"), ("warning", "conformity_missing")],
        "BES_007_b": [("warning", "conformity_obsolete")],
        "BES_008_a": [("info", "conformity_gap")],
        "BES_002_a": [("warning", "conformity_unverified")],
        "": [("warning", "conformity_unknown")]}
    s = result.conformity["BES"].summary
    assert (s.total, s.compliant, s.applicable, s.verified, s.gaps, s.missing, s.rate) == (9, 3, 8, 2, 1, 2, 37.5)
    assert s.agreed == {"C": 3, "PC": 2, "NC": 1, "N/A": 1, "": 2}

    # révision d'une exigence : l'accord de l'indice antérieur est signalé et appliqué à l'indice courant
    needs_docx(base / "besoins.docx", CONFORMITY_NEEDS.replace("BES_001_a", "BES_001_b"))
    spec = (base / "spec.md").read_text(encoding="utf-8").replace("BES_001_a", "BES_001_b")
    (base / "spec.md").write_text(spec, encoding="utf-8")
    result = analyse(load_project(project_file), use_cache=False)
    row = next(r for r in result.conformity["BES"].rows if r.element.id == "BES_001_b")
    assert (row.agreed, row.agreed_id, row.obsolete) == ("C", "BES_001_a", True)
    assert ("warning", "conformity_obsolete") in conformity_codes(result)["BES_001_b"]
    before = fingerprints(documents)

    # 3. rapport type dans les trois formats, puis section limitée aux écarts
    out = tmp_path / "rapports"
    html = read_html(generate_report(result, preset("matrice_conformite"), out / "m.html"))
    assert "Statistiques limitées à la moyenne" in html["text"] and "37.5 %" in html["text"]
    assert html["rows"] == [5, 9]
    assert read_docx(generate_report(result, preset("matrice_conformite"), out / "m.docx"))["rows"] == [5, 9]
    book = read_xlsx(generate_report(result, preset("matrice_conformite"), out / "m.xlsx"))
    assert book["rows"] == [5, 9]
    matrix = book["wb"].worksheets[2]
    assert [c.value for c in matrix[1]][:5] == ["Identifiant", "Titre", "Attendu", "Convenu", "Écart"]
    gaps = ReportSpec("ecarts", title="Écarts de conformité",
                      sections=[SectionSpec("conformity", columns=["id", "expected", "agreed", "comment"],
                                            options={"gaps_only": True})])
    book = read_xlsx(generate_report(result, gaps, out / "ecarts.xlsx"))
    assert [[c.value for c in r] for r in book["wb"].worksheets[2].iter_rows(min_row=2)] == \
        [["BES_008_a", "C", "PC", "Statistiques limitées à la moyenne"]]

    # 4. ligne de commande : bloc « Conformité »
    code, text, _err = cli("analyse", str(project_file), "--fail-on", "never")
    assert code == 0 and "Conformité (niveaux convenus) :" in text
    assert "9 exigences  C 3  PC 2  NC 1  N/A 1  sans accord 2  taux 37.5 %  écarts 1" in text
    assert fingerprints(documents) == before


def test_TV_REQTRACK_0520_a_cli_on_documentation(docs_copy):
    documents = declared_documents(docs_copy)
    before = fingerprints(documents)
    accords = docs_copy.parent / "reqtrack_docs.conformite.yaml"
    raw = accords.read_bytes()
    code, text, _err = cli("analyse", str(docs_copy), "--fail-on", "never")
    assert code == 0
    line = next(lv for lv in text.splitlines() if lv.strip().startswith("BU "))
    assert "30 exigences  C 30  PC 0  NC 0  N/A 0  sans accord 0  taux 100.0 %  écarts 0" in line
    assert fingerprints(documents) == before and accords.read_bytes() == raw


# --------------------------------------------------------------------------- démonstration IHM
def test_TV_REQTRACK_0530_a_conformity_tab(make_app, docs_copy, screenshot, tmp_path):
    import time

    from vtools import confirm_form, open_and_analyse

    from reqtrack.core.conformity import load_agreements
    from reqtrack.i18n import tr

    def timed(action):
        t0 = time.perf_counter()
        value = action()
        app.update()
        return value, time.perf_counter() - t0

    essai = conformity_project(tmp_path / "essai", configured=False, word=True)
    before = fingerprints([*declared_documents(docs_copy), *declared_documents(essai)])
    app = make_app()
    app.geometry("1280x800")
    open_and_analyse(app, docs_copy, use_cache=False)
    # 1. besoin de la documentation : synthèse, justification d'une exigence, ouverture d'un cas de test
    assert app.show_conformity("BU")
    tab = app.tab("conformity")
    assert len(tab.rows()) == 30 and all(r[2] == "C" and r[3] == "C" for r in tab.rows())
    assert "30 exigence(s) · convenus : C 30" in tab.summary_text() and "taux 100.0 %" in tab.summary_text()
    tab.select(("BU", "BU_REQTRACK_0030"))
    items = tab.justification_items()
    assert items[0][0] == "SRS" and any(doc == "PTA" for doc, _e, _s in items)
    screenshot(app, "TV_0530_matrice")
    tree = tab.just_view.tree
    case = next(iid for iid, k in tab.just_of.items() if k[0] == "PTA")
    tree.see(case)
    app.update()
    assert tab.open_justification(case) and app.current_tab() == "elements"
    assert app.tab("elements").selected_key()[0] == "PTA"
    # 2. accord PC commenté, reprise de l'attendu, filtre des écarts, tableau de bord
    app.show_conformity("BU")
    count, duration = timed(lambda: tab.set_level(("BU", "BU_REQTRACK_0014"), "PC",
                                                  "Exécutable Windows livré séparément", today="2026-12-11"))
    assert count == 1 and duration < 0.2 and app.modified
    assert "C 29 · PC 1" in tab.summary_text() and "1 écart(s)" in tab.summary_text()
    tab.set_level([("BU", "BU_REQTRACK_0002"), ("BU", "BU_REQTRACK_0003")], "")
    tab.select([("BU", "BU_REQTRACK_0002"), ("BU", "BU_REQTRACK_0003"), ("BU", "BU_REQTRACK_0014")])
    count, duration = timed(tab.on_adopt)
    assert count == 2 and duration < 0.2 and "sans accord 0" in tab.summary_text()
    tab.select(("BU", "BU_REQTRACK_0014"))
    screenshot(app, "TV_0530_saisie")
    tab.set_filters(gaps_only=True)
    assert [r[0] for r in tab.rows()] == ["BU_REQTRACK_0014"]
    app.select_tab("dashboard")
    app.update()
    canvas = app.tab("dashboard").canvas
    texts = [canvas.itemcget(i, "text") for i in canvas.find_all() if canvas.type(i) == "text"]
    assert "BU — 1 écart(s), 0 sans accord" in texts and "29/30 C · 97 %" in texts
    canvas.yview_moveto(1.0)                    # zone Conformité, en bas du tableau de bord
    app.update()
    screenshot(app, "TV_0530_tableau_de_bord")
    app.modified = False
    # 3. projet d'essai sans matrice : configuration, accords, enregistrement, réouverture
    open_and_analyse(app, essai, use_cache=False)
    app.select_tab("conformity")
    app.update()
    assert tab.message_label.cget("text") == tr("gui.conformity.not_configured")
    screenshot(app, "TV_0530_sans_matrice")
    filled = confirm_form(tab)
    tab.on_configure()
    assert filled and filled[0]["documents"] == "BES" and app.modified
    assert app.project.conformity.file == "essai_de_validation.conformite.yaml"     # relatif au projet
    tab.select([("BES", f"BES_00{i}_a") for i in (1, 2, 3, 4, 8, 9)])
    assert tab.adopt_expected() == 6
    tab.set_level(("BES", "BES_008_a"), "PC", "Statistiques limitées à la moyenne", today="2026-12-11")
    assert app._save_to(essai) is True
    accords = essai.parent / "essai_de_validation.conformite.yaml"
    assert len(load_agreements(accords)) == 6
    assert app.open_project(essai) is True and len(app.project.agreements) == 6
    open_and_analyse(app, essai, use_cache=False)
    app.show_conformity("BES")
    assert next(r for r in tab.rows() if r[0] == "BES_008_a")[3:5] == ("PC", tr("gui.yes"))
    tab.select(("BES", "BES_008_a"))
    screenshot(app, "TV_0530_projet_essai")
    assert fingerprints([*declared_documents(docs_copy), *declared_documents(essai)]) == before
