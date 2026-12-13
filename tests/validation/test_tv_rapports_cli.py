"""Validation — rapports et ligne de commande (PTV §3.7, méthode T).

TV_REQTRACK_0310_a, TV_REQTRACK_0370_a, TV_REQTRACK_0330_a, TV_REQTRACK_0340_a, TV_REQTRACK_0390_a.
"""
from __future__ import annotations

import html as html_lib
import re
import shutil

import pytest

from reqtrack.core.analysis import analyse
from reqtrack.core.impact import save_snapshot
from reqtrack.core.project_io import load_project, save_project
from reqtrack.errors import ProtectedPathError
from reqtrack.reports import PRESETS, build_report, find_spec, generate_report, preset, save_spec

from vtools import (analyse_file, cli, declared_documents, derived_project, fingerprints, read_docx, read_html,
                    read_xlsx, tree_listing, write)

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

AUTHOR = "Équipe de validation"
PARAMS = {"impact": ["--param", "element=SRS:SP_REQTRACK_FR_0301_a"]}
DATE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")


# --------------------------------------------------------------------------- TV_0310
def test_TV_REQTRACK_0310_a_presets_in_every_format(docs_copy, tmp_path, logo_png, expected_docs):
    work = tmp_path / "rapports"
    work.mkdir()
    code, _, err = cli("snapshot", docs_copy, "-o", work / "instantane.yaml", cwd=work)
    assert code == 0, err
    PARAMS["comparaison"] = ["--param", f"snapshot={work / 'instantane.yaml'}"]
    project = load_project(docs_copy)
    produced = []
    for name in PRESETS:
        spec = preset(name)
        spec.author, spec.logo = AUTHOR, str(logo_png)
        spec_file = save_spec(spec, work / f"{name}.yaml")
        for fmt in ("html", "docx", "xlsx"):
            out = work / f"{name}.{fmt}"
            code, _, err = cli("report", docs_copy, "--spec", spec_file, "--format", fmt, "-o", out,
                               *PARAMS.get(name, []), cwd=work)
            assert code == 0, (name, fmt, err)
            produced.append(out)
        html, docx_, xlsx = read_html(work / f"{name}.html"), read_docx(work / f"{name}.docx"), \
            read_xlsx(work / f"{name}.xlsx")
        # HTML autonome : aucune ressource externe, sommaire vers chaque section, logo intégré
        text = html["text"]
        assert not re.search(r'(?:src|href)="(?:https?:)?//', text) and "<link" not in text and "<script" not in text
        assert "data:image/png;base64," in text
        for value in (AUTHOR, project.name, project.version):
            assert html_lib.escape(value) in text, (name, value)
        assert DATE.search(text)
        # DOCX : titre, en-tête (auteur, date, projet, version), titres, tableaux, logo
        assert docx_["title"] and docx_["headings"], name
        assert AUTHOR in docx_["header"] and project.name in docx_["header"] and project.version in docx_["header"]
        assert docx_["images"] == 1, name
        # XLSX : première feuille avec en-tête et logo, une feuille par tableau
        assert AUTHOR in xlsx["header"] and project.name in xlsx["header"], name
        assert xlsx["images"] == 1, name
        if spec.body:
            # rapport conçu (détaillé par TI_0210 et TV_0580) : un titre 1 numéroté par document,
            # identique en HTML et en DOCX ; tableaux ; feuille « Rapport » puis feuilles des tableaux
            headings = re.findall(r'<h1 id="h\d+"', text)
            assert headings and len(docx_["headings"]) == len(headings), name
            assert html["rows"] and docx_["rows"] and xlsx["rows"] and xlsx["summary"] == "Rapport", name
            continue
        assert html["sections"], name                       # sommaire dès que le rapport a plusieurs sections
        assert html["toc"] == (html["sections"] if len(html["sections"]) > 1 else []), name
        assert len(docx_["headings"]) == len(html["sections"]), name     # un titre par section
        assert xlsx["summary"] == "Synthèse", name
        if any(s.kind == "document" for s in spec.sections):
            # présentation des documents : titres et éléments ; tableaux des exigences de la SDD en
            # DOCX, une ligne par titre ou élément en XLSX
            assert html["rows"] == [] and 'class="flow-el' in text and len(docx_["rows"]) >= 2, name
            assert len(xlsx["rows"]) == 1 and xlsx["rows"][0] > expected_docs["elements"]["SRS"], name
        else:
            assert docx_["rows"] == html["rows"] and xlsx["rows"] == html["rows"], name
        for ws in xlsx["wb"].worksheets[1:]:
            assert ws.freeze_panes == "A2" and ws.auto_filter.ref, (name, ws.title)
    assert len(produced) == 3 * len(PRESETS) == 45 and all(p.stat().st_size for p in produced)
    # statuts : classes HTML et remplissages XLSX présents dans les rapports de couverture et de V&V
    text = read_html(work / "synthese_couverture.html")["text"]
    assert 'class="st-ok"' in text
    wb = read_xlsx(work / "matrice_verification.xlsx")["wb"]
    fills = {c.fill.fgColor.rgb for ws in wb.worksheets[1:] for row in ws.iter_rows(min_row=2) for c in row
             if c.fill and c.fill.fill_type == "solid"}
    assert fills, "aucun remplissage de statut"


# --------------------------------------------------------------------------- TV_0370
COUNTS = {"Tracés": "1", "Dérivés justifiés": "1", "Dérivés non justifiés": "2", "Dérivés non déclarés": "1",
          "Incohérents": "1"}


def test_TV_REQTRACK_0370_a_derived_report(tmp_path):
    path = derived_project(tmp_path / "proj")
    result = analyse_file(path)
    for name in ("derivees", "synthese_couverture"):
        data = build_report(result, PRESETS[name])
        counts = next(t for s in data.sections for t in s.tables if "Tracés" in t.headers)
        row = dict(zip(counts.headers, next(r for r in counts.rows if r[0] == "DN")))
        assert {k: row[k] for k in COUNTS} == COUNTS and row["Total"] == "6", name
        for fmt in ("html", "docx", "xlsx"):
            out = generate_report(result, PRESETS[name], tmp_path / f"{name}.{fmt}")
            assert out.stat().st_size > 0
        html = read_html(tmp_path / f"{name}.html")["text"]
        assert all(f"<td>{v}</td>" in html for v in ("1", "2"))
        xlsx = read_xlsx(tmp_path / f"{name}.xlsx")["wb"]
        assert any(ws.cell(2, 1).value == "DN" for ws in xlsx.worksheets[1:])
    # liste détaillée : les cinq éléments dérivés ou incohérents avec dérivation, justification, localisation
    data = build_report(result, PRESETS["derivees"])
    listing = data.sections[0].tables[1]
    by_id = {r[1]: dict(zip(listing.headers, r)) for r in listing.rows}
    assert set(by_id) == {"DN_02", "DN_03", "DN_04", "DN_05", "DN_06"}
    assert by_id["DN_02"]["Justification de la dérivation"] == "Besoin interne de journalisation"
    assert by_id["DN_06"]["Dérivation"] == "incohérent" and by_id["DN_05"]["Dérivation"] == "dérivé non déclaré"
    assert all(row["Localisation"].startswith("l. ") for row in by_id.values())
    docx_ = read_docx(tmp_path / "derivees.docx")
    assert docx_["rows"][-1] == 5


# --------------------------------------------------------------------------- TV_0330
def _normalise(text: str) -> str:
    return DATE.sub("DATE", text)


def test_TV_REQTRACK_0330_a_report_definitions_in_yaml(docs_copy, tmp_path):
    p = load_project(docs_copy)
    spec = find_spec(p, "exigences_nfr")              # rapport personnalisé déclaré dans le projet
    spec.format = "html"
    separate = save_spec(spec, tmp_path / "rapport_nfr.yaml")
    p2 = load_project(docs_copy)
    gui_spec = find_spec(p2, "exigences_nfr")             # l'onglet Rapports génère par generate_report
    gui_spec.format = "html"
    gui_like = generate_report(analyse(p2), gui_spec, tmp_path / "ihm.html")
    code, _, err = cli("report", docs_copy, "--name", "exigences_nfr", "--format", "html", "-o", "nom.html",
                       cwd=tmp_path)
    assert code == 0, err
    code, _, err = cli("report", docs_copy, "--spec", separate, "-o", "spec.html", cwd=tmp_path)
    assert code == 0, err
    texts = [_normalise(f.read_text(encoding="utf-8")) for f in (gui_like, tmp_path / "nom.html", tmp_path / "spec.html")]
    assert texts[0] == texts[1] == texts[2]
    assert "SP_REQTRACK_NFR_0010_a" in texts[0]


# --------------------------------------------------------------------------- TV_0340
def _template_documents(directory):
    import docx
    doc = docx.Document()
    doc.styles.add_style("Exigence", 1)
    doc.add_paragraph("BESOIN_0001 : Premier besoin", style="Exigence")
    doc.add_paragraph("Commentaire hors besoin.")
    doc.add_paragraph("BESOIN_0002 : Second besoin", style="Exigence")
    doc.save(directory / "besoins.docx")
    write(directory / "specification.md", """
        # Spécification

        [Exigence] SPEC_0010_a : Première exigence
        Le système doit faire A.
        [Source] BESOIN_0001
        [Justification] T

        [Exigence] SPEC_0020_a : Seconde exigence
        [Source] BESOIN_0002
        [Justification] T, D
        """)
    write(directory / "conception.md", """
        # Conception

        [Exigence] CONC_0001 : Module principal
        Le module réalise A et B.
        [Source] SPEC_0010_a, SPEC_0020_a
        """)
    write(directory / "plan_tests.md", """
        # Plan

        [Test] TEST_0010_a : Essai de A
        [Source] SPEC_0010_a
        [Méthode] T

        [Test] TEST_0020_a : Essai de B
        [Source] SPEC_0020_a
        [Méthode] D
        """)
    write(directory / "rapport_tests.md", """
        # Rapport

        [Test] TEST_0010_a : Essai de A

        [Resultat] PASS

        [Test] TEST_0020_a

        [Resultat] FAIL

        [Justification] Échec : écart constaté.
        """)


def test_TV_REQTRACK_0340_a_command_line(tmp_path):
    work = tmp_path / "modele"
    work.mkdir()
    # 1. projet modèle commenté, analysable, rapport généré
    code, out, err = cli("init", "projet.rqtk.yaml", cwd=work)
    assert code == 0, err
    text = (work / "projet.rqtk.yaml").read_text(encoding="utf-8")
    assert text.count("\n#") + text.count(" # ") > 20
    _template_documents(work)
    code, out, err = cli("analyse", "projet.rqtk.yaml", cwd=work)
    assert code == 0, (out, err)
    assert "5 documents, 7 éléments" in out and "Couverture" in out and "RESULTATS → TESTS" in out
    assert "Anomalies : 0 erreur(s)" in out
    code, out, err = cli("report", "projet.rqtk.yaml", "--preset", "synthese_vv", "-o", "vv.html", cwd=work)
    assert code == 0 and (work / "vv.html").stat().st_size > 0, err

    # 2. projet avec avertissements : --fail-on error puis warning
    (work / "specification.md").write_text((work / "specification.md").read_text(encoding="utf-8")
                                           + "\n[Exigence] SPEC_0030_a : Non vérifiée\n[Source] BESOIN_0001\n"
                                             "[Justification] T\n", encoding="utf-8")
    code, out, _ = cli("analyse", "projet.rqtk.yaml", "--fail-on", "error", cwd=work)
    assert code == 0 and "avertissement" in out
    code, out, _ = cli("analyse", "projet.rqtk.yaml", "--fail-on", "warning", cwd=work)
    assert code == 1 and "uncovered" in out

    # 3. projet invalide
    write(work / "invalide.rqtk.yaml", "schema_version: 1\nproject: {name: X}\ndocuments:\n"
                                        "  - {alias: A, path: a.md, type: INCONNU}\n")
    code, _, err = cli("analyse", "invalide.rqtk.yaml", cwd=work)
    assert code == 2 and "INCONNU" in err


# --------------------------------------------------------------------------- TV_0390
def test_TV_REQTRACK_0390_a_source_documents_integrity(demo_copy, tmp_path):
    d = demo_copy.parent
    stray = write(d / "notes_existantes.md", "Fichier existant, non déclaré.\n")
    documents = declared_documents(demo_copy)
    assert {p.suffix for p in documents} == {".docx", ".pdf", ".md", ".xml"}
    before, listing = fingerprints(documents), tree_listing(d)
    out = tmp_path / "sorties"
    out.mkdir()

    # 2. toutes les opérations, en ligne de commande et par l'API
    assert cli("analyse", demo_copy, "--no-cache", cwd=out)[0] in (0, 1)
    assert cli("analyse", demo_copy, cwd=out)[0] in (0, 1)
    p = load_project(demo_copy)
    save_project(p, out / "projet_enregistre.rqtk.yaml")
    assert cli("snapshot", demo_copy, "-o", out / "v1.yaml", cwd=out)[0] == 0
    assert cli("diff", demo_copy, out / "v1.yaml", cwd=out)[0] == 0
    result = analyse(p)
    snap = save_snapshot(result, out / "v2.yaml")
    params = {"impact": {"element": "SPEC:EXF-001"}, "comparaison": {"snapshot": str(snap)}}
    for name in PRESETS:
        for fmt in ("html", "docx", "xlsx"):
            generate_report(result, preset(name, **params.get(name, {})), out / f"{name}.{fmt}")
    assert cli("junit2md", d / "essais_junit.xml", "-o", out / "rt.md", "--id-pattern", r"ESSAI-\d{2}",
               "--project", demo_copy, cwd=out)[0] == 0

    # 3. destinations visant un document déclaré : toutes refusées
    target = d / "essais.md"
    code, _, err = cli("report", demo_copy, "--preset", "anomalies", "--format", "html", "-o", target, cwd=out)
    assert code == 2 and "document source" in err
    code, _, err = cli("snapshot", demo_copy, "-o", target, cwd=out)
    assert code == 2 and "document source" in err
    code, _, err = cli("junit2md", d / "essais_junit.xml", "-o", target, "--id-pattern", "ESSAI", "--force",
                       "--project", demo_copy, cwd=out)
    assert code == 2 and "document source" in err
    with pytest.raises(ProtectedPathError):
        save_project(p, target)
    with pytest.raises(ProtectedPathError):
        generate_report(result, PRESETS["anomalies"], d / "specification.docx")
    with pytest.raises(ProtectedPathError):
        save_snapshot(result, d / "conception.pdf")

    # 4. fichier existant non déclaré : refusé sans --force, remplacé avec
    code, _, err = cli("junit2md", d / "essais_junit.xml", "-o", stray, "--id-pattern", r"ESSAI-\d{2}", cwd=out)
    assert code == 2 and "existe déjà" in err
    assert stray.read_text(encoding="utf-8") == "Fichier existant, non déclaré.\n"
    code, _, err = cli("junit2md", d / "essais_junit.xml", "-o", stray, "--id-pattern", r"ESSAI-\d{2}", "--force",
                       cwd=out)
    assert code == 0, err
    assert "[Test] ESSAI-01" in stray.read_text(encoding="utf-8")

    # documents inchangés ; à côté d'eux, seuls le cache et le fichier remplacé ont pu apparaître
    assert fingerprints(documents) == before
    assert {f for f in tree_listing(d) - listing if not f.startswith(".reqtrack_cache")} == set()
    shutil.rmtree(out)
