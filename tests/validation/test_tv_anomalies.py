"""Validation — vérifications activables, anomalies dans l'onglet Éléments, version (PTV §3.1).

TV_REQTRACK_0550_a (T), TV_REQTRACK_0560_a (D, captures), TV_REQTRACK_0570_a (T). Les essais
portent sur des copies : les documents d'origine ne sont jamais modifiés.
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from reqtrack import __version__
from reqtrack.core.checks import issues_by_element, worst_severity
from reqtrack.core.model import CheckSpec

from vtools import cli, declared_documents, fingerprints, open_and_analyse, pump_until

ROOT = Path(__file__).resolve().parents[2]
# trop stricte : aucune exigence de la SDS ne porte de justification
STRICT = CheckSpec("attribute_required", "warning", ["SDS"], {"attribute": "justification"}, "JUSTIFICATION_SDS")
# TV_0560 : erreurs sur les exigences non fonctionnelles, avertissements sur les essais non automatisés
DEMO_CHECKS = (CheckSpec("id_pattern", "error", ["SPEC"], {"pattern": r"EXF-\d{3}"}, "FONCTIONNELLES_SEULEMENT"),
               CheckSpec("attribute_values", "warning", ["ESSAIS"], {"attribute": "methode", "values": ["T"]},
                         "ESSAIS_AUTOMATISES"))


def _reanalyse(app) -> None:
    assert app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)


def _strict(result) -> list:
    return [i for i in result.issues if i.check == "JUSTIFICATION_SDS"]


# --------------------------------------------------------------------------- TV_0550
def test_TV_REQTRACK_0550_a_enable_disable_checks(make_app, docs_copy):
    pytest.importorskip("tkinter")
    documents = declared_documents(docs_copy)
    before = fingerprints(documents)
    app = make_app(docs_copy)
    open_and_analyse(app, docs_copy, use_cache=False)
    tab = app.tab("checks")
    baseline = len(app.result.issues)
    # 1. vérification ajoutée : une anomalie par exigence de la SDS
    tab.add_check(CheckSpec(**{**vars(STRICT), 'params': dict(STRICT.params)}))
    _reanalyse(app)
    sds = app.result.graph.elements("SDS")
    assert {(i.doc, i.element) for i in _strict(app.result)} == {("SDS", e.id) for e in sds}
    # 2. désactivée avec une vérification de bibliothèque ; enregistrée, rouverte, analysée
    library = next(i for i, c in enumerate(app.project.checks) if c.use == "SOURCE_OBLIGATOIRE")
    strict = len(app.project.checks) - 1
    tab.set_enabled([strict, library], False)
    assert [tab.view.tree.set(str(i), "enabled") for i in (strict, library)] == ["—", "—"]
    app.save_project()
    text = docs_copy.read_text(encoding="utf-8")
    assert text.count("enabled: false") == 2 and "attribute: justification" in text
    again = make_app(docs_copy)
    open_and_analyse(again, docs_copy, use_cache=False)
    assert not _strict(again.result) and len(again.result.issues) == baseline
    assert [c.enabled for c in again.project.checks].count(False) == 2
    # 3. paramètre modifié, réactivée : anomalies retrouvées pour le nouvel attribut
    spec = again.project.checks[strict]
    spec.params["attribute"] = "conformite"
    again.tab("checks").set_enabled([strict], True)
    _reanalyse(again)
    found = _strict(again.result)
    assert len(found) == len(sds) and all("conformite" in i.message for i in found)
    # 4. ligne de commande sur le projet enregistré (deux désactivées)
    code, out, _err = cli("analyse", str(docs_copy), "--no-cache", "--fail-on", "never")
    assert code == 0
    assert re.search(r"Vérifications : \d+ active\(s\), 2 désactivée\(s\) : SOURCE_OBLIGATOIRE, JUSTIFICATION_SDS", out)
    assert fingerprints(documents) == before


# --------------------------------------------------------------------------- TV_0560
def test_TV_REQTRACK_0560_a_issues_in_elements_tab(make_app, demo_copy, screenshot):
    pytest.importorskip("tkinter")
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    app = make_app()
    app.geometry("1280x800")
    open_and_analyse(app, demo_copy, use_cache=False)
    for spec in DEMO_CHECKS:
        app.tab("checks").add_check(CheckSpec(**{**vars(spec), "params": dict(spec.params)}))
    _reanalyse(app)
    app.select_tab("elements")
    tab, tree = app.tab("elements"), app.tab("elements").view.tree
    index = issues_by_element(app.result.graph, app.result.issues)
    # 1. documents dépliés : lignes et documents colorés selon leur plus grave anomalie
    for alias in tab.doc_iid:
        tab.rows(alias)
        tree.item(tab.doc_iid[alias], open=True)
        worst = worst_severity(tab.doc_issues.get(alias, []))
        assert (f"issue_{worst}" in tree.item(tab.doc_iid[alias], "tags")) == (worst in ("error", "warning"))
    flagged = [k for k, issues in index.items() if k[1] and k in tab.iid_of and worst_severity(issues) == "warning"]
    errors = [k for k, issues in index.items() if k[1] and k in tab.iid_of and worst_severity(issues) == "error"]
    assert len(flagged) >= 2 and {k[0] for k in errors} == {"SPEC"}
    for key in flagged + errors:
        assert f"issue_{worst_severity(index[key])}" in tree.item(tab.iid_of[key], "tags")
        assert tree.set(tab.iid_of[key], "issues") == tab.counts_label(index[key])
    # 2. un élément, plusieurs éléments, un document
    tab.select(flagged[0])
    app.update()
    assert [r[1] for r in tab.issue_rows()] == [i.code for i in index[flagged[0]]]
    screenshot(app, "TV_0560_element_avertissement")
    several = flagged[:2] + errors[:1]
    tab.select_keys(several)
    app.update()
    assert len(tab.issue_rows()) == sum(len(index[k]) for k in several)
    assert {r[0] for r in tab.issue_rows()} >= {"error", "warning"}
    screenshot(app, "TV_0560_selection_multiple")
    alias = flagged[0][0]
    tab.select_document(alias)
    app.update()
    assert len(tab.issue_rows()) == len(tab.doc_issues[alias])
    screenshot(app, "TV_0560_document")
    # 3. filtre « Avec anomalie », puis double clic dans le panneau
    tab.set_filter(issues_only=True)
    for doc in tab.doc_iid:
        assert all(index.get((doc, ident)) for ident in tab.rows(doc)), doc
    screenshot(app, "TV_0560_filtre_anomalies")
    tab.select_keys([flagged[-1]])
    row = next(iter(tab.issue_of))
    tab.activate_issue(row)
    app.update()
    assert tab.selected_key() == flagged[-1]


# --------------------------------------------------------------------------- TV_0570
def test_TV_REQTRACK_0570_a_version(make_app):
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert declared == __version__
    code, out, _err = cli("--version")
    assert code == 0 and out.strip() == f"reqtrack {__version__}"
    pytest.importorskip("tkinter")
    app = make_app()
    app.about()
    assert f"REQTRACK {__version__}" in app.dialogs.infos[-1]
    for level in ("RTA", "RTV", "RTI", "RTU"):
        text = (ROOT / "docs" / f"{level}_REQTRACK.md").read_text(encoding="utf-8")
        assert re.findall(r"Version testée : (\S+?)\.\s", text) == [__version__], level
