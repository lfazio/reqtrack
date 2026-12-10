"""TI_REQTRACK_0150_a et TI_REQTRACK_0160_a : révisions, structure et vue d'ensemble dans la chaîne
complète (extraction → capture → cache → analyse → IHM → rapports)."""
from __future__ import annotations

import ast
import re

import pytest
from _docs import ROOT
from vtools import declared_documents, fingerprints, open_and_analyse, read_docx, read_html, read_xlsx

from reqtrack.core.analysis import analyse
from reqtrack.core.overview import dashboard_data, graph_layout
from reqtrack.core.project_io import load_project
from reqtrack.i18n import tr
from reqtrack.reports import ReportSpec, SectionSpec, generate_report

DEMO_SECTIONS = {
    "SPEC": {"EXF-001": "1 Exigences fonctionnelles", "EXF-002": "1 Exigences fonctionnelles",
             "EXF-003": "1 Exigences fonctionnelles", "EXF-004": "1 Exigences fonctionnelles",
             "EXF-005": "1 Exigences fonctionnelles",
             "ENF-001": "2 Exigences non fonctionnelles › 2.1 Performances",
             "ENF-002": "2 Exigences non fonctionnelles › 2.1 Performances",
             "ENF-003": "2 Exigences non fonctionnelles › 2.2 Sécurité"},
    "CONC": {"CPT_010": "1 Acquisition et alarmes", "CPT_020": "1 Acquisition et alarmes",
             "CPT_030": "2 Données et commande", "CPT_040": "2 Données et commande",
             "CPT_050": "3 Sûreté de fonctionnement", "CPT_060": "3 Sûreté de fonctionnement"},
    "ESSAIS": {f"ESSAI-0{i}": "Plan d'essais de la supervision" for i in range(1, 7)},
}
DEMO_REVISIONS = {("SPEC", "EXF-002"): (1, ["A. Martin"]), ("SPEC", "ENF-003"): (2, ["B. Leroy"])}


def snapshot(result) -> dict:
    return {e.key: (e.section, e.revisions, list(e.revision_authors), e.text)
            for alias in result.graph.doc_order for e in result.graph.elements(alias)}


def text(result, alias: str, ident: str) -> str:
    return " ".join(result.graph.index[alias][ident].text.split())


# --------------------------------------------------------------------------- TI_0150
def test_TI_REQTRACK_0150_a_revisions_and_structure(demo_copy, tmp_path):
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    documents = declared_documents(demo_copy)
    before = fingerprints(documents)
    # 1. analyse sans cache, puis avec cache (écriture puis relecture)
    fresh = analyse(load_project(demo_copy), use_cache=False)
    analyse(load_project(demo_copy), use_cache=True)
    cached = analyse(load_project(demo_copy), use_cache=True)
    assert all(s.from_cache for s in cached.doc_stats)
    assert snapshot(cached) == snapshot(fresh)
    for alias, sections in DEMO_SECTIONS.items():                     # DOCX, PDF à signets, Markdown
        assert {e.id: e.section for e in fresh.graph.elements(alias)} == sections, alias
    touched = {e.key: (e.revisions, e.revision_authors) for a in fresh.graph.doc_order
               for e in fresh.graph.elements(a) if e.revisions}
    assert touched == DEMO_REVISIONS
    assert "seuils haut et bas configurés par l'opérateur" in text(fresh, "SPEC", "EXF-002")
    assert "avec son auteur, sa date et le poste utilisé" in text(fresh, "SPEC", "ENF-003")
    assert "et sa date" not in text(fresh, "SPEC", "ENF-003")
    info = [i for i in fresh.issues if i.code == "doc_revisions"]
    assert [(i.severity, i.doc, i.message) for i in info] == [("info", "SPEC", tr(
        "issue.doc_revisions", count=3, authors="A. Martin, B. Leroy", version=tr("revisions.final")))]
    assert [i.code for i in cached.issues if i.code == "doc_revisions"] == ["doc_revisions"]
    # 2. version d'origine (le projet de la copie change, jamais le document)
    yaml_text = demo_copy.read_text(encoding="utf-8")
    option = "{style_prefix: true, revisions: final}"
    assert option in yaml_text
    demo_copy.write_text(yaml_text.replace(option, "{style_prefix: true, revisions: original}"), encoding="utf-8")
    original = analyse(load_project(demo_copy), use_cache=True)
    assert not any(s.from_cache for s in original.doc_stats if s.alias == "SPEC")
    assert "par l'opérateur" not in text(original, "SPEC", "EXF-002")
    assert "avec son auteur et sa date" in text(original, "SPEC", "ENF-003")
    assert "poste utilisé" not in text(original, "SPEC", "ENF-003")
    assert {e.id: e.section for e in original.graph.elements("SPEC")} == DEMO_SECTIONS["SPEC"]
    assert next(i.message for i in original.issues if i.code == "doc_revisions").endswith(tr("revisions.original"))
    # 3. rapport d'éléments avec les colonnes section et révisions, dans les trois formats
    spec = ReportSpec("structure", title="Structure", sections=[
        SectionSpec("elements", documents=["SPEC", "CONC"], columns=["doc", "id", "section", "revisions"])])
    expected_rows = len(DEMO_SECTIONS["SPEC"]) + len(DEMO_SECTIONS["CONC"])
    html = read_html(generate_report(fresh, spec, tmp_path / "structure.html"))
    assert html["rows"] == [expected_rows]
    assert "1 (A. Martin)" in html["text"] and "2 (B. Leroy)" in html["text"]
    assert "2 Exigences non fonctionnelles › 2.2 Sécurité" in html["text"]
    docx_report = read_docx(generate_report(fresh, spec, tmp_path / "structure.docx"))
    table = docx_report["doc"].tables[1]
    cells = {row.cells[1].text: (row.cells[2].text, row.cells[3].text) for row in table.rows[1:]}
    assert cells["ENF-003"] == ("2 Exigences non fonctionnelles › 2.2 Sécurité", "2 (B. Leroy)")
    assert cells["CPT_040"] == ("2 Données et commande", "")
    xlsx = read_xlsx(generate_report(fresh, spec, tmp_path / "structure.xlsx"))
    sheet = xlsx["wb"].worksheets[1]
    rows = {r[1]: r[2:] for r in sheet.iter_rows(min_row=2, values_only=True)}
    assert len(rows) == expected_rows and rows["EXF-002"] == ("1 Exigences fonctionnelles", "1 (A. Martin)")
    # documents jamais modifiés
    assert fingerprints(documents) == before


# --------------------------------------------------------------------------- TI_0160
def test_TI_REQTRACK_0160_a_dashboard_graph_report(make_app, docs_copy, expected_docs, tmp_path):
    app = make_app()
    open_and_analyse(app, docs_copy, use_cache=False)                 # 1.
    r = app.result
    links, modifiers = expected_docs["links"], expected_docs["modifiers"]
    # 2. tableau de bord
    app.select_tab("dashboard")
    app.update()
    board = app.tab("dashboard")
    d = board.data
    assert d == dashboard_data(r)
    assert d.documents == len(r.project.documents) == len(expected_docs["elements"]) + len(modifiers)
    assert d.elements == sum(expected_docs["elements"].values())
    assert sorted(l.label for l in d.links) == sorted(links)
    assert all(l.percent == expected_docs["coverage_percent"] for l in d.links)
    assert {m.alias: (m.target, m.blocks) for m in d.modifiers} == {a: (m["target"], m["blocks"])
                                                                    for a, m in modifiers.items()}
    assert {z.arg for z in board.zones if z.action == "link"} == set(links)
    #    graphe des documents
    app.select_tab("graph")
    app.update()
    graph = app.tab("graph")
    assert set(graph.layout.nodes) == {d.alias for d in r.project.documents}
    plain = [e for e in graph.layout.edges if not e.dashed]
    dashed = [e for e in graph.layout.edges if e.dashed]
    assert sorted(e.link for e in plain) == sorted(links)
    assert all(e.percent == r.coverage[e.link].percent for e in plain)
    assert {(e.downstream, e.upstream) for e in dashed} == {(a, m["target"]) for a, m in modifiers.items()}
    assert len(graph.canvas.find_withtag("node")) > 0 and graph.layout == graph_layout(r.project, r,
                                                                                         graph.positions())
    # 3. rapport du graphe des documents dans les trois formats
    spec = ReportSpec("graphe", title="Graphe", sections=[SectionSpec("documents_graph")])
    html = read_html(generate_report(r, spec, tmp_path / "graphe.html"))
    figure = re.search(r'<figure class="graph">(.*?)</figure>', html["text"], re.S).group(1)
    assert all(f">{doc.alias}<" in figure for doc in r.project.documents)
    assert html["rows"] == [len(links), len(modifiers)]
    assert read_docx(generate_report(r, spec, tmp_path / "graphe.docx"))["rows"] == [len(links), len(modifiers)]
    assert read_xlsx(generate_report(r, spec, tmp_path / "graphe.xlsx"))["rows"] == [len(links), len(modifiers)]
    # 4. la vue d'ensemble ne dépend ni de tkinter ni de l'IHM
    tree = ast.parse((ROOT / "reqtrack" / "core" / "overview.py").read_text(encoding="utf-8"))
    imported = {(n.module or "") if isinstance(n, ast.ImportFrom) else a.name
                for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                for a in (n.names if isinstance(n, ast.Import) else [n])}
    assert not any(m.split(".")[0] in ("tkinter", "gui") or ".gui" in m or m.startswith("gui") for m in imported)
