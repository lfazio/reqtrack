"""Validation — documents Word révisés, structure des documents, graphe dans les rapports (méthode T).

TV_REQTRACK_0410_a, TV_REQTRACK_0420_a, TV_REQTRACK_0450_a.
"""
from __future__ import annotations

import re

import pytest
from vtools import (bookmarked_pdf, docx_revision_count, fingerprints, read_docx, read_html, read_xlsx,
                    revised_docx, yaml_project)

from reqtrack.core.analysis import analyse
from reqtrack.core.model import DocType
from reqtrack.core.overview import modifier_stats
from reqtrack.core.project_io import load_project
from reqtrack.i18n import tr
from reqtrack.reports import ReportSpec, SectionSpec, generate_report
from reqtrack.reports.model import Filters

REQ_TYPE = {"element": {"start": r"^(?P<id>REQ-\d{3})\s*:\s*(?P<title>.+?)\s*$",
                        "end": r"^(?=REQ-|\d+(?:\.\d+)*\s)"}}


def elements(result, alias):
    return {e.id: e for e in result.graph.elements(alias)}


# --------------------------------------------------------------------------- TV_0410
def test_TV_REQTRACK_0410_a_tracked_changes(tmp_path):
    docx = pytest.importorskip("docx")
    spec = revised_docx(tmp_path / "spec.docx", [
        ("Heading 1", "1 Exigences"),
        (None, ["REQ-00", ("ins", "1", "Alice"), " : Seuil ", ("del", "bas", "Bob"), ("ins", "haut", "Alice")]),
        (None, ["Le capteur est lu ", ("moveTo", "toutes les secondes", "Bob"), "."]),
        (None, "REQ-002 : Archivage"),
        (None, ["Les mesures sont archivées", ("moveFrom", " toutes les secondes", "Bob"), "."]),
        (None, "REQ-003 : Export"),
        (None, "Les mesures sont exportées en CSV."),
    ])
    before = fingerprints([spec])                                                 # 1.
    project = yaml_project(tmp_path, {"doc_types": {"SPEC": REQ_TYPE},
                                      "documents": [{"alias": "SPEC", "path": "spec.docx", "type": "SPEC"}]})
    final = analyse(load_project(project), use_cache=False)                       # 2. version révisée (défaut)
    got = elements(final, "SPEC")
    assert list(got) == ["REQ-001", "REQ-002", "REQ-003"]
    assert got["REQ-001"].title == "Seuil haut" and "toutes les secondes" in got["REQ-001"].text
    assert "secondes" not in got["REQ-002"].text and "bas" not in got["REQ-001"].text
    assert {k: (e.revisions, e.revision_authors) for k, e in got.items()} == {         # 3.
        "REQ-001": (4, ["Alice", "Bob"]), "REQ-002": (1, ["Bob"]), "REQ-003": (0, [])}
    issues = [(i.severity, i.code, i.doc, i.message) for i in final.issues if i.code == "doc_revisions"]
    assert issues == [("info", "doc_revisions", "SPEC", tr("issue.doc_revisions", count=5, authors="Alice, Bob",
                                                           version=tr("revisions.final")))]
    data = load_project(project)                                                  # version d'origine
    data.doc_types["SPEC"].extractor_options = {"revisions": "original"}
    original = analyse(data, use_cache=False)
    got = elements(original, "SPEC")
    assert list(got) == ["REQ-002", "REQ-003"]                                    # identifiant inséré absent
    assert "archivées toutes les secondes." in " ".join(got["REQ-002"].text.split())
    assert got["REQ-002"].revisions == 1
    assert next(i.message for i in original.issues if i.code == "doc_revisions").endswith(tr("revisions.original"))
    # 4. le DOCX reste tel quel : mêmes octets, révisions toujours en attente
    assert fingerprints([spec]) == before and docx_revision_count(spec) == 5
    document = docx.Document(str(spec))
    revisions = document.element.body.xpath(".//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo")
    from docx.oxml.ns import qn
    assert len(revisions) == 5 and {r.get(qn("w:author")) for r in revisions} == {"Alice", "Bob"}


# --------------------------------------------------------------------------- TV_0420
def test_TV_REQTRACK_0420_a_headings_and_sections(tmp_path):
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    pytest.importorskip("reportlab")
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    word = revised_docx(tmp_path / "spec.docx", [
        ("Heading 1", "1 Exigences fonctionnelles"), (None, "REQ-001 : Acquisition"),
        ("Titre 2", "1.1 Sécurité"), (None, "REQ-002 : Journal"),
        (None, "Annexes"), (None, "REQ-003 : Glossaire")])
    import docx
    document = docx.Document(str(word))                     # « Annexes » : niveau hiérarchique 1 sans style de titre
    annex = next(p for p in document.paragraphs if p.text == "Annexes")
    annex._p.get_or_add_pPr().append(parse_xml(f'<w:outlineLvl {nsdecls("w")} w:val="0"/>'))
    document.save(str(word))
    bookmarked_pdf(tmp_path / "conception.pdf", [
        (["1 Architecture", "REQ-101 : Module", "1.1 Interfaces", "REQ-102 : Bus"], [("1 Architecture", 0)]),
        (["2 Déploiement", "REQ-103 : Serveur"], [("2 Déploiement", 0)])])
    docs = [{"alias": "SPEC", "path": "spec.docx", "type": "REQ"}, {"alias": "CONC", "path": "conception.pdf", "type": "REQ"},
            {"alias": "NOTES", "path": "notes.md", "type": "REQ"}]
    project = yaml_project(tmp_path, {"doc_types": {"REQ": REQ_TYPE}, "documents": docs}, notes__md="""
        # 1 Contexte
        REQ-201 : Objet
        ```
        # commentaire dans un bloc de code
        ```
        ## 1.1 Hypothèses
        REQ-202 : Réseau
        """)
    documents = [tmp_path / d["path"] for d in docs]
    before = fingerprints(documents)
    r = analyse(load_project(project), use_cache=True)                            # 1. règles par défaut
    sections = {(e.doc, e.id): e.section for a in r.graph.doc_order for e in r.graph.elements(a)}
    assert sections == {
        ("SPEC", "REQ-001"): "1 Exigences fonctionnelles", ("SPEC", "REQ-002"): "1 Exigences fonctionnelles › 1.1 Sécurité",
        ("SPEC", "REQ-003"): "Annexes",
        ("CONC", "REQ-101"): "1 Architecture", ("CONC", "REQ-102"): "1 Architecture",     # signets seuls
        ("CONC", "REQ-103"): "2 Déploiement",
        ("NOTES", "REQ-201"): "1 Contexte", ("NOTES", "REQ-202"): "1 Contexte › 1.1 Hypothèses"}
    # 2. type personnalisé : titres numérotés reconnus par expression, puis niveau limité à 1
    custom = load_project(project)
    pdf_type = DocType.from_dict("PDF", {
        **REQ_TYPE, "structure": {"heading": {"pattern": r"^(?P<number>\d+(?:\.\d+)*)\s+(?P<title>\S.*)$"}}},
        "doc_types.PDF")
    custom.doc_types["PDF"] = pdf_type
    custom.document("CONC").type = "PDF"
    got = {e.id: e.section for e in analyse(custom, use_cache=False).graph.elements("CONC")}
    assert got == {"REQ-101": "1 Architecture", "REQ-102": "1 Architecture › 1.1 Interfaces",
                   "REQ-103": "2 Déploiement"}
    pdf_type.structure.max_level = 1
    got = {e.id: e.section for e in analyse(custom, use_cache=False).graph.elements("CONC")}
    assert got["REQ-102"] == "1 Architecture"
    # 3. sections identiques depuis le cache
    cached = analyse(load_project(project), use_cache=True)
    assert all(s.from_cache for s in cached.doc_stats)
    assert {(e.doc, e.id): e.section for a in cached.graph.doc_order for e in cached.graph.elements(a)} == sections
    # 4. rapport d'éléments filtré par section
    spec = ReportSpec("s", sections=[SectionSpec("elements", columns=["doc", "id", "section"],
                                                 filters=Filters(section_regex=r"›"))])
    html = read_html(generate_report(cached, spec, tmp_path / "sections.html"))
    assert html["rows"] == [2] and "REQ-002" in html["text"] and "REQ-202" in html["text"]
    assert "REQ-001" not in html["text"]
    assert fingerprints(documents) == before


# --------------------------------------------------------------------------- TV_0450
def test_TV_REQTRACK_0450_a_documents_graph_report(docs_copy, tmp_path, expected_docs):
    pytest.importorskip("docx")
    pytest.importorskip("openpyxl")
    r = analyse(load_project(docs_copy), use_cache=False)
    spec = ReportSpec("graphe", title="Graphe des documents", sections=[SectionSpec("documents_graph")])
    links = {label: c for label, c in r.coverage.items()}
    modifiers = expected_docs["modifiers"]
    expected_links = sorted((c.link.downstream, c.link.upstream, c.link.kind, f"{c.percent:.1f}") for c in links.values())
    expected_mods = sorted((m.alias, m.target, str(m.blocks), str(m.completed), str(m.total),
                            f"{100 * m.completed / m.total:.1f}") for m in modifier_stats(r))
    assert [m[:3] for m in expected_mods] == sorted((a, m["target"], str(m["blocks"])) for a, m in modifiers.items())
    # HTML : image SVG en ligne, sans ressource externe, nommant chaque document
    html = read_html(generate_report(r, spec, tmp_path / "graphe.html"))
    svg = re.search(r'<figure class="graph">(<svg.*?</svg>)</figure>', html["text"], re.S)
    assert svg and not re.search(r"(src|href)=|url\((?!#)|@import", svg.group(1))
    assert "http" not in html["text"]
    for doc in r.project.documents:
        assert f">{doc.alias}<" in svg.group(1)
    assert svg.group(1).count('stroke-dasharray="6 4"') == len(modifiers)
    # DOCX : tableaux des liens et des modificateurs
    docx_report = read_docx(generate_report(r, spec, tmp_path / "graphe.docx"))
    link_table, mod_table = docx_report["doc"].tables[1:3]
    assert [c.text for c in link_table.rows[0].cells][:3] == [tr("report.col.downstream"), tr("report.col.upstream"),
                                                               tr("report.col.kind")]
    rows = [[c.text for c in row.cells] for row in link_table.rows[1:]]
    assert sorted((d, u, k, p) for d, u, k, _c, _t, p in rows) == expected_links
    rows = [[c.text for c in row.cells] for row in mod_table.rows[1:]]
    assert sorted(tuple(row) for row in rows) == expected_mods
    # XLSX : mêmes tableaux, une feuille chacun
    wb = read_xlsx(generate_report(r, spec, tmp_path / "graphe.xlsx"))["wb"]
    links_ws, mods_ws = wb[tr("report.table.graph_links")], wb[tr("report.table.graph_modifiers")]
    rows = list(links_ws.iter_rows(min_row=2, values_only=True))
    assert sorted((d, u, k, p) for d, u, k, _c, _t, p in rows) == expected_links
    assert sorted(mods_ws.iter_rows(min_row=2, values_only=True)) == expected_mods
