"""TU_REQTRACK_0450_a : données de la vue d'ensemble (SDD_REQTRACK_FR_0600_a)."""
import dataclasses
import itertools
import xml.etree.ElementTree as ET

import pytest
from vtools import MINI_DOCS, MINI_LINKS

from reqtrack.core.analysis import DocStat
from reqtrack.core.model import Derivation, DocumentRef, Link, Project
from reqtrack.core.overview import (MARGIN, NODE_H, NODE_W, GraphEdge, GraphNode, border_point, dashboard_data,
                                    edge_points, graph_layout, graph_svg)
from reqtrack.core.vv import VStatus

SVG = "{http://www.w3.org/2000/svg}"


def modifier_docs():
    docs = dict(MINI_DOCS)
    docs["RES"] = (*docs["RES"], "TST")
    return docs, MINI_LINKS[:2]


# --------------------------------------------------------------------------- tableau de bord
@pytest.mark.parametrize("mode", ["lien", "modificateur"])
def test_TU_REQTRACK_0450_a_dashboard_counts(analysed, mode):
    r = analysed(MINI_DOCS, MINI_LINKS) if mode == "lien" else analysed(*modifier_docs())
    d = dashboard_data(r)
    g = r.graph
    assert (d.project, d.version, d.documents) == ("Mini", "1", 4)
    assert d.elements == sum(len(g.elements(a)) for a in g.doc_order) == (10 if mode == "lien" else 8)
    assert {l.label: (l.covered, l.total, l.percent) for l in d.links} == {
        k: (c.covered, c.total, c.percent) for k, c in r.coverage.items()}
    assert d.coverage_percent == round(100 * sum(c.covered for c in r.coverage.values())
                                       / sum(c.total for c in r.coverage.values()), 1)
    for doc in d.vv:                                                  # documents d'exigences seulement
        statuses = [r.vv.req_status[e.key] for e in g.elements(doc.alias)]
        assert doc.counts == {s: statuses.count(s) for s in VStatus if s in doc.counts}
        assert doc.total == len(statuses)
    assert [v.alias for v in d.vv] == ["UP", "DOWN"]
    verified = sum(v.counts[VStatus.VERIFIED] for v in d.vv)
    assert d.verified_percent == round(100 * verified / 6, 1)
    assert d.issues == {s: r.count(s) for s in ("error", "warning", "info")}
    counts = g.derivation_counts["DOWN"]
    assert (d.derived_justified, d.derived_unjustified) == (counts.get(Derivation.DERIVED_JUSTIFIED, 0), 0) == (1, 0)
    assert (d.started, d.duration, d.doc_errors, d.revised) == (r.started, r.duration, (), ())
    if mode == "lien":
        assert d.modifiers == ()
    else:
        assert [(m.alias, m.target, m.blocks, m.completed, m.total) for m in d.modifiers] == [("RES", "TST", 2, 2, 2)]


def test_TU_REQTRACK_0450_a_dashboard_edge_cases(analysed, make_project):
    r = analysed({"UP": ("REQ", "[R] A_1_a : Un\n"), "T": ("TEST", "rien\n")})
    d = dashboard_data(r)
    assert d.links == () and d.coverage_percent is None and d.verified_percent == 0.0
    r = analysed({"T": ("TEST", "[T] T_1_a : t\n"), "X": ("TEST", "")}, links=[("T", "X", "vérifie")])
    d = dashboard_data(r)
    assert d.coverage_percent == 100.0 and d.vv == () and d.verified_percent is None
    # documents révisés et en erreur
    r = dataclasses.replace(r, doc_stats=(DocStat("T", 1, 0.1, False, revisions=3, revision_authors=("A", "B")),
                                          DocStat("X", 0, 0.1, False)),
                            doc_errors={"X": "fichier absent"})
    d = dashboard_data(r)
    assert [(v.alias, v.revisions, v.authors) for v in d.revised] == [("T", 3, ("A", "B"))]
    assert d.doc_errors == ("X",)
    assert graph_layout(r.project, r).nodes["X"].state == "error"


# --------------------------------------------------------------------------- disposition
def crossings(layout, edges) -> int:
    """Croisements entre arêtes reliant les mêmes couches."""
    n = layout.nodes
    total = 0
    for (a, b), (c, d) in itertools.combinations(edges, 2):
        if {n[a].level, n[b].level} != {n[c].level, n[d].level} or len({a, b, c, d}) < 4:
            continue
        top = lambda x, y: (x, y) if n[x].level < n[y].level else (y, x)     # noqa: E731
        (a, b), (c, d) = top(a, b), top(c, d)
        total += (n[a].x - n[c].x) * (n[b].x - n[d].x) < 0
    return total


def project(aliases, links, modifies=None):
    modifies = modifies or {}
    return Project(documents=[DocumentRef(a, f"{a}.md", "T", modifies=modifies.get(a, "")) for a in aliases],
                   links=[Link(d, u) for d, u in links])


def test_TU_REQTRACK_0450_a_layout_levels_and_modifier(mini_result, analysed):
    lay = graph_layout(mini_result.project)                           # sans résultat d'analyse
    assert {a: n.level for a, n in lay.nodes.items()} == {"UP": 0, "DOWN": 1, "TST": 2, "RES": 3}
    assert all(n.elements is None and n.coverage is None and n.state == "none" for n in lay.nodes.values())
    assert [e.label for e in lay.edges] == ["couvre", "vérifie", "résultat"]
    assert lay.nodes["UP"].y == MARGIN and lay.nodes["DOWN"].y > lay.nodes["UP"].y + NODE_H
    lay = graph_layout(mini_result.project, mini_result)
    assert lay.nodes["UP"].elements == 3 and lay.nodes["UP"].coverage == 66.7 and lay.nodes["UP"].state == "ko"
    assert lay.nodes["UP"].lines() == ["UP", "REQ", "3 élém. · 67 %"]
    assert [e.label for e in lay.edges] == ["couvre · 67 %", "vérifie · 67 %", "résultat · 100 %"]
    # plus long chemin : un raccourci ne remonte pas un document
    lay = graph_layout(project("ABCD", [("B", "A"), ("C", "B"), ("D", "C"), ("D", "A")]))
    assert {a: n.level for a, n in lay.nodes.items()} == {"A": 0, "B": 1, "C": 2, "D": 3}
    # document modificateur : un niveau sous le document qu'il modifie, arête pointillée
    r = analysed(*modifier_docs())
    lay = graph_layout(r.project, r)
    assert lay.nodes["RES"].level == lay.nodes["TST"].level + 1
    dashed = [e for e in lay.edges if e.dashed]
    assert [(e.downstream, e.upstream, e.kind, e.label, e.link) for e in dashed] == [
        ("RES", "TST", "modifie", "modifie · 100 %", "")]
    assert lay.nodes["RES"].lines()[2] == "2 élém. · complète TST"
    assert lay.width == max(n.x + NODE_W for n in lay.nodes.values()) + MARGIN


def test_TU_REQTRACK_0450_a_layout_crossings_and_cycle():
    # losange A → (B, C) → F, plus D sous B et E sous C, déclarés dans un ordre qui croise
    links = [("B", "A"), ("C", "A"), ("E", "C"), ("D", "B"), ("F", "B"), ("F", "C")]
    lay = graph_layout(project("ABCEDF", links))
    layer = sorted((a for a, n in lay.nodes.items() if n.level == 2), key=lambda a: lay.nodes[a].x)
    assert layer == ["D", "F", "E"] and crossings(lay, links) == 0
    lay = graph_layout(project("PQXY", [("X", "Q"), ("Y", "P")]))
    assert lay.nodes["Y"].x < lay.nodes["X"].x and crossings(lay, [("X", "Q"), ("Y", "P")]) == 0
    # cycle et lien vers un document inconnu : disposition sans erreur
    lay = graph_layout(project("ABCZ", [("A", "B"), ("B", "C"), ("C", "A"), ("Z", "Q")], {"Z": "Z"}))
    assert sorted(n.level for n in lay.nodes.values()) == [0, 0, 1, 2]
    assert len({(n.x, n.y) for n in lay.nodes.values()}) == 4 and len(lay.edges) == 3
    assert graph_layout(Project()).nodes == {}


def test_TU_REQTRACK_0450_a_positions_and_hit_tests(mini_result):
    lay = graph_layout(mini_result.project, mini_result, positions={"TST": [400, 30], "ABSENT": [1, 1]})
    tst = lay.nodes["TST"]
    assert (tst.x, tst.y) == (400.0, 30.0) and lay.width == 400 + NODE_W + MARGIN
    cx, cy = tst.center
    assert lay.node_at(cx, cy) == "TST" and lay.node_at(-5, -5) is None
    edge = lay.edges[1]                                               # TST → DOWN
    x1, y1, x2, y2 = edge_points(lay, edge)
    assert lay.edge_at((x1 + x2) / 2, (y1 + y2) / 2 + 3) is edge
    assert lay.edge_at((x1 + x2) / 2 + 40, (y1 + y2) / 2 + 40) is None
    # extrémités sur le bord des nœuds
    assert border_point(tst, cx + 1000, cy) == (tst.x + NODE_W, cy)
    assert border_point(tst, cx, cy - 1000) == (cx, tst.y)
    assert border_point(tst, cx, cy) == (cx, cy)


def test_TU_REQTRACK_0450_a_states_and_labels():
    node = GraphNode("A", "T", "exigence", 0)
    states = []
    for coverage in (None, 100.0, 85.0, 79.9):
        node.coverage = coverage
        states.append(node.state)
    node.error = True
    assert states + [node.state] == ["none", "ok", "warn", "ko", "error"]
    assert GraphEdge("A", "B", "couvre", 0, 0).percent == 100.0
    assert GraphEdge("A", "B", "couvre").label == "couvre"
    assert GraphEdge("A", "B", "couvre", 1, 3).label == "couvre · 33 %"


# --------------------------------------------------------------------------- SVG
def test_TU_REQTRACK_0450_a_svg(analysed):
    weird = 'A<&>"'
    p = project([weird, "B"], [("B", weird)], {"B": ""})
    p.documents.append(DocumentRef("M", "M.md", "T&\"", modifies="B"))
    svg = graph_svg(graph_layout(p), title="Graphe <x> & \"y\"")
    root = ET.fromstring(svg)                                         # XML bien formé
    assert root.tag == SVG + "svg" and root.get("aria-label") == 'Graphe <x> & "y"'
    texts = [t.text for t in root.iter(SVG + "text")]
    assert weird in texts and 'T&"' in texts
    assert "http" not in svg.replace('xmlns="http://www.w3.org/2000/svg"', "")
    assert all(not v.startswith(("http", "data:", "file:")) for el in root.iter() for v in el.attrib.values())
    lines = list(root.iter(SVG + "line"))
    assert len(lines) == 2 and [l.get("stroke-dasharray") for l in lines] == [None, "6 4"]
    assert len(list(root.iter(SVG + "rect"))) == 3
    # avec résultat : un nœud par document, couleur selon l'état
    r = analysed(MINI_DOCS, MINI_LINKS)
    root = ET.fromstring(graph_svg(graph_layout(r.project, r)))
    fills = [rect.get("fill") for rect in root.iter(SVG + "rect")]
    assert len(fills) == 4 and fills[0] == "#ffcdd2" and fills[-1] == "#eeeeee"
    assert ET.fromstring(graph_svg(graph_layout(Project()))).get("width") == str(MARGIN)
