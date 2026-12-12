"""Acceptation — parcours sur la documentation d'ingénierie de REQTRACK, pilotés dans l'IHM (méthode D).

TA_REQTRACK_0001_a, TA_REQTRACK_0003_a, TA_REQTRACK_0004_a, TA_REQTRACK_0012_a, TA_REQTRACK_0014_a.

Chaque parcours travaille sur une copie de ``docs/`` : les documents d'origine ne sont jamais modifiés.
"""
from __future__ import annotations

import re
from collections import Counter

import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core.model import Derivation
from reqtrack.core.vv import Verdict, VStatus
from reqtrack.i18n import tr
from reqtrack.reports import build_report, preset

from vtools import (ROOT, campaign_warnings, cli, edit_element, fingerprints, open_and_analyse, pump_until,
                    replace_source)

DOCS_FILES = sorted((ROOT / "docs").glob("*.md"))


@pytest.fixture(autouse=True)
def _originals_untouched():
    """Les documents d'origine sont identiques avant et après chaque parcours."""
    before = fingerprints(DOCS_FILES)
    yield
    assert fingerprints(DOCS_FILES) == before


def junit(ids, failed, message="assertion échouée"):
    cases = "".join(
        f'<testcase classname="tests.campagne" name="test_{i}_cas">'
        + (f'<failure message="{message}">trace</failure>' if i == failed else "") + "</testcase>" for i in ids)
    return f'<?xml version="1.0" encoding="utf-8"?>\n<testsuites><testsuite name="pytest">{cases}</testsuite></testsuites>\n'


def campaign(docs_copy, tmp_path, plan, level, failed):
    """JUnit d'une campagne (un cas échoué) converti par ``reqtrack junit2md`` ; retourne (rapport, ids)."""
    d = docs_copy.parent
    pattern = rf"{level}_REQTRACK_\d{{4}}_[a-z]"
    ids = re.findall(rf"^\[Test\]\s+({pattern})", read_text(d / plan), re.M)
    assert failed in ids
    xml = tmp_path / "build" / f"junit_{level}.xml"
    xml.parent.mkdir(exist_ok=True)
    xml.write_text(junit(ids, failed), encoding="utf-8")
    out = d / f"R{level[1]}_campagne.md"
    code, _, err = cli("junit2md", xml, "-o", out, "--id-pattern", pattern, "--project", docs_copy,
                       "--title", f"Rapport de la campagne {level}", "--version", "0.1.0", "--date", "2026-12-09")
    assert code == 0 and out.is_file(), err
    return out, ids


def box_texts(canvas, alias):
    return " ".join(canvas.itemcget(i, "text") for i in canvas.find_withtag(f"box:{alias}") if canvas.type(i) == "text")


# --------------------------------------------------------------------------- TA_0001
def test_TA_REQTRACK_0001_a_documentation_traceability(make_app, docs_copy, expected_docs, screenshot):
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)               # 1-2. ouverture et analyse (F5)
    r, g = app.result, app.result.graph
    assert dict(r.doc_errors) == {}
    assert {a: len(g.elements(a)) for a in expected_docs["elements"]} == expected_docs["elements"]
    assert {a: len(g.modifier_elements(a)) for a in expected_docs["modifiers"]} == \
        {a: m["blocks"] for a, m in expected_docs["modifiers"].items()}
    prefixes = {"BU": "BU_", "SRS": "SP_", "SDS": "AL_", "SDD": "SDD_", "PTA": "TA_", "PTV": "TV_", "PTI": "TI_",
                "PTU": "TU_"}
    for alias, prefix in prefixes.items():
        assert all(e.id.startswith(prefix + "REQTRACK_") and e.title and e.location.label()
                   for e in g.elements(alias)), alias
    assert all(b.location.label() for b in g.modifier_elements())
    # 3. onglets Éléments, Couverture, Matrice, Anomalies
    app.select_tab("elements")
    elements = app.tab("elements")
    assert {a: len(elements.rows(a)) for a in expected_docs["elements"]} == expected_docs["elements"]
    screenshot(app, "TA_0001_elements")
    app.select_tab("coverage")
    coverage = app.tab("coverage")
    for label in expected_docs["links"]:
        nodes = coverage.children_of(label)
        assert nodes and all("uncovered" not in tags for _, tags in nodes), label
        assert r.coverage[label].percent == expected_docs["coverage_percent"]
    screenshot(app, "TA_0001_couverture")
    app.select_tab("matrix")
    matrix = app.tab("matrix")
    for label in expected_docs["links"]:
        matrix.show_link(label)
        app.update()
        assert matrix.drawn_cells > 0, label
    screenshot(app, "TA_0001_matrice")
    app.select_tab("issues")
    unverified = campaign_warnings(r)                 # besoins convenus « C » mais pas encore vérifiés
    assert len(app.tab("issues").rows()) == len(r.issues) == len(expected_docs["issues"]["info"]) + len(unverified)

    # 4. une [Source] de la SDS vers un identifiant inexistant
    covering = Counter(ref.target for e in g.elements("SDS") for ref in e.references if ref.resolved_doc == "SRS")
    victim = next(e for e in g.elements("SDS")
                  if any(covering[ref.target] == 1 for ref in e.references if ref.resolved_doc == "SRS"))
    orphans = {ref.target for ref in victim.references if ref.resolved_doc == "SRS" and covering[ref.target] == 1}
    edit_element(docs_copy.parent / "SDS_REQTRACK.md", victim.id,
                 lambda b: replace_source(b, "[Source] SP_REQTRACK_FR_9999_a"))
    open_and_analyse(app, docs_copy, use_cache=True)
    r2 = app.result
    unknown = [(i.doc, i.element, i.severity) for i in r2.issues if i.code == "unknown_reference"]
    assert unknown == [("SDS", victim.id, "error")]
    assert {e.id for e in r2.coverage["SDS>SRS"].uncovered} == orphans
    app.select_tab("coverage")
    shown = [text for text, tags in app.tab("coverage").children_of("SDS>SRS") if "uncovered" in tags]
    assert len(shown) == len(orphans) and all(any(o in t for o in orphans) for t in shown)
    app.select_tab("issues")
    assert any(victim.id in row and "unknown_reference" in row for row in app.tab("issues").rows())
    screenshot(app, "TA_0001_reference_inconnue")

    # 5. le projet est un fichier YAML lisible
    text = read_text(docs_copy)
    data = yaml_load(text)
    assert "!!python" not in text and "\t" not in text
    assert [d["alias"] for d in data["documents"]][:4] == ["BU", "SRS", "SDS", "SDD"]
    assert all(isinstance(t["element"]["start"], str) for t in data["doc_types"].values())


# --------------------------------------------------------------------------- TA_0003
def test_TA_REQTRACK_0003_a_v_cycle_with_results(make_app, docs_copy, tmp_path, screenshot):
    failed = "TU_REQTRACK_0130_a"
    report, ids = campaign(docs_copy, tmp_path, "PTU_REQTRACK.md", "TU", failed)   # 1. junit2md
    app = make_app()
    assert app.open_project(docs_copy)
    app.tab("project").update_document("RTU", path=report)
    app.no_cache.set(True)
    assert app.run_analysis()
    pump_until(app, lambda: not app.analysing)
    r, g, vv = app.result, app.result.graph, app.result.vv
    assert {b.id for b in g.modifier_elements("RTU")} == set(ids)
    # 2. cycle en V : exigences à gauche, plans à droite, rapports à côté de leur plan
    app.select_tab("vcycle")
    vcycle = app.tab("vcycle")
    sides = {alias: box.side for alias, box in vcycle.boxes.items()}
    assert {a: sides[a] for a in ("BU", "SRS", "SDS", "SDD")} == dict.fromkeys(("BU", "SRS", "SDS", "SDD"), "left")
    assert {a: sides[a] for a in ("PTA", "PTV", "PTI", "PTU")} == dict.fromkeys(("PTA", "PTV", "PTI", "PTU"), "right")
    assert {sides[a] for a in ("RTA", "RTV", "RTI", "RTU")} == {"result"}
    for alias in ("SRS", "SDS", "SDD"):
        text = box_texts(vcycle.canvas, alias)
        assert tr("gui.vcycle.coverage", value="").strip() in text and tr("gui.vcycle.verified", value="").strip() in text
    screenshot(app, "TA_0003_cycle_en_v")
    # 3. statut de chaque exigence de la SDD cohérent avec les verdicts de ses cas
    assert vv.test_status[("PTU", failed)] == Verdict.FAILED
    for e in g.elements("SDD"):
        verdicts = {vv.test_status.get(c.key) for c in g.children(e.key) if c.doc == "PTU"}
        if not verdicts:
            continue
        expected = VStatus.FAILED if Verdict.FAILED in verdicts else \
            VStatus.VERIFIED if verdicts == {Verdict.PASSED} else vv.req_status[e.key]
        assert vv.req_status[e.key] == expected, e.id
    broken = [e for e in g.parents(("PTU", failed)) if e.doc == "SDD"]
    assert broken and all(vv.req_status[e.key] == VStatus.FAILED for e in broken)
    app.select_element(broken[0].key)
    assert tr("gui.detail.vstatus", status=VStatus.FAILED.label) in app.tab("elements").detail_text()
    screenshot(app, "TA_0003_statut_exigence")
    # 4. matrice de vérification : exigence → test → verdict
    out = tmp_path / "matrice_verification.html"
    assert app.tab("reports").generate("matrice_verification", out, open_after=False) is not None
    pump_until(app, lambda: not app.tasks)
    assert out.is_file() and failed in read_text(out)
    table = build_report(r, preset("matrice_verification")).sections[0].tables[0]
    test_col = table.headers.index(tr("report.col.test"))
    rows = [(row, status) for row, status in zip(table.rows, table.row_status) if row[test_col] == failed]
    assert rows and all(status == "ko" and Verdict.FAILED.label in row for row, status in rows)


# --------------------------------------------------------------------------- TA_0004
def test_TA_REQTRACK_0004_a_requirement_evolution(make_app, docs_copy, tmp_path, screenshot):
    old, new = "SP_REQTRACK_FR_0301_a", "SP_REQTRACK_FR_0301_b"
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    citing = {e.key for e in app.result.graph.elements() if any(r.target == old for r in e.references)}
    assert citing
    snapshot = app.take_snapshot(tmp_path / "avant_evolution.yaml")                 # 1. instantané
    edit_element(docs_copy.parent / "SRS_REQTRACK.md", old,                         # 2. texte et indice
                 lambda b: b.replace(old, new, 1).replace("[Source]", "Exigence précisée par l'évolution.\n\n[Source]", 1))
    open_and_analyse(app, docs_copy, use_cache=True)                                # 3. réanalyse
    app.show_impact(("SRS", new))
    impact = app.tab("impact")
    down, up = impact.items("down"), impact.items("up")
    assert up and any("BU_REQTRACK_" in t for t in up)
    assert all(any(ident in t for t in down) for _, ident in citing)
    screenshot(app, "TA_0004_impact")
    app.compare_snapshot(snapshot)
    assert impact.diff_rows("modified") == [(f"SRS:{new}", "revision, text_hash")]
    assert impact.diff_rows("added") == [] and impact.diff_rows("removed") == []
    impacted = {row[0] for row in impact.diff_rows("impacted")}
    assert {f"{a}:{i}" for a, i in citing} <= impacted
    obsolete = {(i.doc, i.element) for i in app.result.issues if i.code == "obsolete_reference"}
    assert obsolete == citing
    screenshot(app, "TA_0004_comparaison")


# --------------------------------------------------------------------------- TA_0012
def test_TA_REQTRACK_0012_a_derived_requirements(make_app, docs_copy, tmp_path, screenshot):
    justified = "SDD_REQTRACK_NFR_0080_a"
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)
    g = app.result.graph
    # 1. filtre « dérivé justifié » et détail
    app.select_tab("elements")
    elements = app.tab("elements")
    elements.set_filter(derivation=Derivation.DERIVED_JUSTIFIED.value)
    assert elements.rows("SDD") == [justified] and elements.rows("SDS") == []
    assert elements.rows("SRS") == ["SP_REQTRACK_NFR_0150_a"]                 # dérivée de la SRS
    assert elements.select(("SDD", justified))
    reason = g.element(("SDD", justified)).attr("derivee")
    assert reason and reason[:60] in elements.detail_text()
    assert tr("gui.detail.derivation", derivation=Derivation.DERIVED_JUSTIFIED.value) in elements.detail_text()
    screenshot(app, "TA_0012_derivee_justifiee")
    elements.set_filter(derivation="")
    # 2. trois modifications de la copie
    d = docs_copy.parent
    sds = next(e for e in g.elements("SDS") if e.references)
    srs = next(e for e in g.elements("SRS") if e.references)
    edit_element(d / "SDS_REQTRACK.md", sds.id, lambda b: replace_source(b, ""))
    edit_element(d / "SDD_REQTRACK.md", justified, lambda b: re.sub(r"^\[Dérivée\][^\n]*\n?", "", b, flags=re.M))
    edit_element(d / "SRS_REQTRACK.md", srs.id, lambda b: b.rstrip("\n") + "\n\n[Source] Dérivée\n\n")
    open_and_analyse(app, docs_copy, use_cache=True)
    found = {(i.code, i.doc, i.element, i.severity) for i in app.result.issues if i.code.startswith("derived_")}
    assert found == {("derived_undeclared", "SDS", sds.id, "warning"),
                     ("derived_unjustified", "SDD", justified, "warning"),
                     ("derived_inconsistent", "SRS", srs.id, "warning")}
    # 3. rapport « Exigences dérivées » et cycle en V
    out = tmp_path / "derivees.html"
    assert app.tab("reports").generate("derivees", out, open_after=False) is not None
    pump_until(app, lambda: not app.tasks)
    counts = build_report(app.result, preset("derivees")).sections[0].tables[0]
    by_doc = {row[0]: row for row in counts.rows}
    assert {"SRS", "SDS", "SDD"} <= set(by_doc) and out.is_file()
    app.select_tab("vcycle")
    canvas = app.tab("vcycle").canvas
    for alias, (j, u) in {"SRS": (1, 0), "SDS": (0, 1), "SDD": (0, 1)}.items():
        assert tr("gui.vcycle.derived", justified=j, unjustified=u) in box_texts(canvas, alias), alias
    screenshot(app, "TA_0012_cycle_en_v")


# --------------------------------------------------------------------------- TA_0014
def test_TA_REQTRACK_0014_a_test_reports_complete_plans(make_app, docs_copy, tmp_path, expected_docs, screenshot):
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)                               # 1.
    project = app.tab("project")
    rows = {row[0]: row for row in project.documents.rows()}
    for alias, m in expected_docs["modifiers"].items():                             # 2. colonne « Modifie »
        assert rows[alias][5] == m["target"] and rows[alias][3] == str(m["blocks"])
    with pytest.raises(ValueError, match=re.escape(tr("val.modifier_linked", alias="RTI"))):
        project.add_link("RTI", "SDS", "vérifie")
    screenshot(app, "TA_0014_projet")
    failed = "TI_REQTRACK_0030_a"                                                   # 3. campagne → RTI
    report, ids = campaign(docs_copy, tmp_path, "PTI_REQTRACK.md", "TI", failed)
    project.update_document("RTI", path=report)
    assert app.save_project()
    open_and_analyse(app, docs_copy, use_cache=True)
    r, g = app.result, app.result.graph
    passed = next(i for i in ids if i != failed)
    app.select_tab("elements")                                                      # 4.
    elements = app.tab("elements")
    assert elements.rows("RTI") == [] and len(elements.rows("PTI")) == len(ids)
    assert elements.select(("PTI", passed))
    detail = elements.detail_text()
    assert tr("gui.detail.modified_by") in detail and f"RTI:{passed}" in detail and "verdict : PASS" in detail
    assert elements.select(("PTI", failed))
    detail = elements.detail_text()
    assert "verdict : FAIL" in detail and "assertion échouée" in detail
    screenshot(app, "TA_0014_cas_complete")
    verified = [e for e in g.parents(("PTI", failed)) if e.doc == "SDS"]
    assert verified and all(r.vv.req_status[e.key] == VStatus.FAILED for e in verified)
    app.select_tab("vcycle")
    canvas = app.tab("vcycle").canvas
    arrows = canvas.find_withtag("modifier")
    assert len(arrows) == len(expected_docs["modifiers"]) and all(canvas.itemcget(a, "dash") for a in arrows)
    screenshot(app, "TA_0014_cycle_en_v")
    code, out, err = cli("analyse", docs_copy)                                       # 5.
    assert code == 0, err
    for alias, m in expected_docs["modifiers"].items():
        n = len(ids) if alias == "RTI" else m["blocks"]
        line = re.search(rf"^.*{alias}\s*→\s*{m['target']}.*$", out, re.M)
        assert line and re.search(rf"\b{n}\b.*\b{n}/{n}\b", line.group(0)), (alias, out)
