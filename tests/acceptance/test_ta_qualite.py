"""Acceptation — portabilité, revue de qualité, documents initiaux jamais modifiés.

TA_REQTRACK_0008_a (D), TA_REQTRACK_0011_a (I), TA_REQTRACK_0013_a (T).
"""
from __future__ import annotations

import re
import subprocess
import sys

import pytest

from reqtrack import system
from reqtrack.compat import read_text
from reqtrack.core.analysis import analyse
from reqtrack.core.project_io import load_project
from reqtrack.i18n import tr
from reqtrack.reports import PRESETS, generate_report, preset

from vtools import ROOT, check_notice, cli, declared_documents, fingerprints, open_and_analyse, pump_until, read_html, tree_listing

PLATFORMS = {"linux": "Linux", "win32": "Windows"}
PYTHONS = ("3.12",)
PARAMS = {"impact": {"element": "SRS:SP_REQTRACK_FR_0301_a"}}


# --------------------------------------------------------------------------- TA_0008
@pytest.mark.parametrize("python", PYTHONS)
@pytest.mark.parametrize("platform", list(PLATFORMS))
def test_TA_REQTRACK_0008_a_portability(platform, python, docs_copy, tmp_path, expected_docs, monkeypatch):
    current = f"{sys.version_info.major}.{sys.version_info.minor}"
    if not sys.platform.startswith(platform) or current != python:
        pytest.skip(f"poste {PLATFORMS[platform]} avec Python {python} indisponible "
                    f"(campagne sous {sys.platform}, Python {current})")
    # 1. installation : le paquet et ses dépendances sont importables
    for module in ("reqtrack", "docx", "pdfplumber", "openpyxl", "yaml"):
        __import__(module)
    # 2. TA_REQTRACK_0001_a : mêmes résultats d'analyse ; chemins du projet portables
    assert "\\" not in "".join(d.path for d in load_project(docs_copy).documents)
    r = analyse(load_project(docs_copy), use_cache=False)
    assert {a: len(r.graph.elements(a)) for a in expected_docs["elements"]} == expected_docs["elements"]
    assert {k: c.percent for k, c in r.coverage.items()} == dict.fromkeys(expected_docs["links"], 100.0)
    # TA_REQTRACK_0005_a : rapports types dans les trois formats
    for name in PRESETS:
        if name == "comparaison":
            continue
        for fmt in ("html", "docx", "xlsx"):
            spec = preset(name, **PARAMS.get(name, {}))
            out = generate_report(r, spec, tmp_path / f"{name}.{fmt}")
            assert out.stat().st_size > 0
    # ouverture d'un document source par l'application du système
    launched = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: launched.append(args))
    if hasattr(system.os, "startfile"):
        monkeypatch.setattr(system.os, "startfile", lambda path: launched.append(["startfile", path]))
    srs = docs_copy.parent / "SRS_REQTRACK.docx"
    system.open_file(srs)
    command = {"linux": "xdg-open", "win32": "startfile"}[platform]
    assert launched == [[command, str(srs)]]


# --------------------------------------------------------------------------- TA_0011
def test_TA_REQTRACK_0011_a_quality_review(unit_campaign, docs_copy):
    # 1. README et guide des règles
    readme = read_text(ROOT / "README.md")
    headings = re.findall(r"^## (.+)$", readme, re.M)
    for wanted in ("Installation", "Démarrage rapide", "Concepts", "Guide des expressions régulières",
                   "Interface graphique", "Ligne de commande", "Rapports", "Boucle de tests JUnit",
                   "Documents modificateurs", "Matrice de conformité", "Développement et tests"):
        assert wanted in headings, wanted
    guide = readme.split("## Guide des expressions régulières", 1)[1].split("\n## ", 1)[0]
    assert len(guide.splitlines()) > 40 and "(?P<id>" in guide and "(?P<refs>" in guide
    # notice d'utilisation illustrée, citée par le README
    assert "docs/notice/NOTICE_REQTRACK.md" in readme
    assert len(check_notice()) >= 20
    # 2. campagne pytest réussie, couverture du cœur ≥ 80 %
    assert unit_campaign["returncode"] == 0, unit_campaign["output"]
    assert unit_campaign["core_percent"] >= 80.0
    # 3. documentation d'ingénierie traçable sans anomalie d'erreur
    r = analyse(load_project(docs_copy), use_cache=False)
    assert r.count("error") == 0 and dict(r.doc_errors) == {}


# --------------------------------------------------------------------------- TA_0013
def _everything(docs_copy):
    return [*declared_documents(docs_copy), *sorted((ROOT / "docs").glob("*.md")),
            *sorted((ROOT / "docs").glob("*.docx")), *sorted((ROOT / "examples" / "demo").iterdir())]


def test_TA_REQTRACK_0013_a_source_documents_never_modified(make_app, docs_copy, tmp_path, screenshot):
    d = docs_copy.parent
    before, listing = fingerprints(_everything(docs_copy)), tree_listing(d)
    out = tmp_path / "sorties"
    out.mkdir()
    # 1. IHM : analyse, tous les onglets, éditeurs et essais des types, enregistrement, instantané, rapports
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=True)
    for key in app.tabs:
        app.select_tab(key)
        app.update()
    from reqtrack.gui.doctype_editor import flow_mapping
    project = app.tab("project")
    for doc in app.project.documents:
        project.copy_type_to_project(doc.type)              # « Modifier » un type de bibliothèque le copie
        editor = project.type_editor(doc.type, modal=False)
        editor.trial_params.set(flow_mapping(doc.params))   # essai avec les paramètres du document
        assert editor.try_document(app.project.resolve_path(doc)) is True
        pump_until(editor, lambda: editor.trial_worker.finished)
        assert editor.trial_error == "" and editor.trial_elements, doc.alias
        editor.cancel()
    assert app.save_project()
    snapshot = app.take_snapshot(out / "instantane.yaml")
    reports = app.tab("reports")
    for name in PRESETS:
        params = dict(PARAMS.get(name, {}), **({"snapshot": str(snapshot)} if name == "comparaison" else {}))
        assert reports.generate(name, out / f"{name}.html", params, open_after=False) is not None
        pump_until(app, lambda: not app.tasks)
    assert app.dialogs.errors == []
    # 2. ligne de commande : toutes les sous-commandes
    xml = out / "junit.xml"
    xml.write_text('<testsuites><testsuite name="s"><testcase classname="c" name="test_TU_REQTRACK_0010_a_x"/>'
                   "</testsuite></testsuites>", encoding="utf-8")
    for args in (("analyse", docs_copy), ("presets",), ("init", out / "nouveau.rqtk.yaml"),
                 ("report", docs_copy, "--preset", "anomalies", "-o", out / "anomalies.xlsx"),
                 ("snapshot", docs_copy, "-o", out / "cli.snapshot.yaml"), ("diff", docs_copy, snapshot),
                 ("junit2md", xml, "-o", out / "rtu.md", "--id-pattern", r"TU_REQTRACK_\d{4}_[a-z]")):
        code, _, err = cli(*args, cwd=out)
        assert code == 0, (args, err)
    # 3. écritures vers un document déclaré : refusées avec un message explicite
    target = d / "SRS_REQTRACK.docx"
    refused = tr("guard.protected")
    for args in (("report", docs_copy, "--preset", "anomalies", "--format", "html", "-o", target),
                 ("snapshot", docs_copy, "-o", target),
                 ("junit2md", xml, "-o", target, "--id-pattern", r"TU_REQTRACK_\d{4}_[a-z]", "--force")):
        code, _, err = cli(*args, cwd=out)
        assert code == 2 and refused in err, (args, err)
    app.dialogs.errors.clear()
    assert reports.generate("anomalies", target, open_after=False) is not None
    pump_until(app, lambda: not app.tasks)
    assert app.take_snapshot(target) is None
    assert len(app.dialogs.errors) == 2 and all(refused in e for e in app.dialogs.errors), app.dialogs.errors
    screenshot(app, "TA_0013_ecriture_refusee")
    # 4. empreintes, tailles et dates inchangées ; aucun fichier créé, renommé ou supprimé hors cache
    assert fingerprints(_everything(docs_copy)) == before
    after = tree_listing(d)
    assert listing <= after and all(p.startswith(".reqtrack_cache") for p in after - listing), after - listing
    for path in (out / "anomalies.html", out / "anomalies.xlsx", out / "rtu.md"):
        assert path.is_file()
    assert read_html(out / "synthese_couverture.html")["sections"]
