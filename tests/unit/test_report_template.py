"""TU_REQTRACK_0590_a — modèle et moteur des rapports conçus (SDD_REQTRACK_FR_0790_a, FR_0800_a)."""
from __future__ import annotations

import copy
import re
from datetime import datetime

import pytest

from vtools import MINI_DOCS, MINI_LINKS, analyse_file, conformity_project

from reqtrack.compat import yaml_dump, yaml_load
from reqtrack.errors import ReportError
from reqtrack.i18n import tr
from reqtrack.reports import template as tpl
from reqtrack.reports.builders import build_report, spec_errors
from reqtrack.reports.model import (NODE_TYPES, ColumnsBlock, EmbeddedBlock, FieldsBlock, HeadingBlock, LayoutBlock,
                                    Node, PageBreakBlock, PageLayout, ParagraphBlock, ReportSpec, RichBlock,
                                    TableBlock, TocBlock, iter_blocks)
from reqtrack.reports.template import (Engine, field_choices, scope_at, spec_from_sections, template_errors)

NOW = datetime(2026, 12, 8, 10, 30)
UP_WITH_HEADINGS = """
    # 1 Fonctions
    [R] A_1_a : Alpha
    Le système doit faire alpha.
    [J] T
    [R] A_2_a : Beta
    [J] I
    # 2 Performances
    [R] A_3_a : Gamma
    [J] T
    """


@pytest.fixture
def result(analysed):
    docs = dict(MINI_DOCS)
    docs["UP"] = ("REQ", UP_WITH_HEADINGS)
    return analysed(docs, MINI_LINKS)


def spec_of(body, page=None, **kw) -> ReportSpec:
    data = {"name": "t", "title": "Essai", "body": body, **kw}
    if page is not None:
        data["page"] = page
    return ReportSpec.from_dict(data)


def run(result, body, page=None, preview_limit=None, context=None) -> list:
    return Engine(result, spec_of(body, page), context, preview_limit, NOW).run()


def lines(blocks) -> list[str]:
    """Texte des blocs produits, dans l'ordre de lecture."""
    out = []
    for b in iter_blocks(blocks):
        if isinstance(b, HeadingBlock):
            out.append(f"H{b.level} {b.label}")
        elif isinstance(b, ParagraphBlock):
            out.append(f"P[{b.style}] {b.text}")
        elif isinstance(b, FieldsBlock):
            out += [f"F {label}={value}|{status}" for label, value, status in b.rows]
        elif isinstance(b, TableBlock):
            out.append(f"T {b.table.title}: " + " / ".join(" ".join(map(str, r)) for r in b.table.rows))
        elif isinstance(b, RichBlock):
            out.append(f"R {b.text}")
        elif isinstance(b, PageBreakBlock):
            out.append("BR")
        elif isinstance(b, TocBlock):
            out.append("TOC " + ", ".join(e.label for e in b.entries))
        elif isinstance(b, EmbeddedBlock):
            out.append(f"S {b.section.kind}")
    return out


def loop(over, children, **props) -> dict:
    return {"type": "loop", "over": over, **props, "children": children}


def par(text, style="normal") -> dict:
    return {"type": "paragraph", "text": text, **({"style": style} if style != "normal" else {})}


# --------------------------------------------------------------------------- 1. modèle et YAML
FULL_BODY = [
    {"type": "toc", "title": "Sommaire"},
    loop("documents", [
        {"type": "heading", "level": 1, "text": "{d.alias} — {d.title}"},
        loop("elements", [
            {"type": "heading", "level": 2, "text": "{g.key}"},
            loop("items", [
                {"type": "heading", "level": 3, "text": "{e.id} : {e.title}"},
                {"type": "fields", "rows": [{"label": "Statut", "value": "{e.vstatus}", "status": "e"}]},
                {"type": "element_text", "of": "e", "title_line": True},
                {"type": "if", "match": "any", "conditions": [{"field": "e.vstatus", "op": "is", "value": "FAILED"}],
                 "children": [par("À corriger", "alert")], "else": [par("Correct", "note")]},
                {"type": "table", "title": "Aval", "rows": {"over": "downstream", "of": "e", "var": "a",
                                                           "max_depth": 2},
                 "columns": [{"label": "Id", "value": "{a.id}", "width": 30}, {"label": "Titre", "value": "{a.title}"}],
                 "empty": "Non couverte", "total": True},
            ], of="g", var="e"),
        ], of="d", var="g", group_by="section", sort=["-id"], limit=10,
            filters={"id_regex": "^A", "vstatus": ["FAILED", "NOT_TESTED"]}, empty="Aucun élément"),
        {"type": "page_break"},
    ], of=["UP", "DOWN"], var="d"),
    {"type": "section", "orientation": "landscape", "break_before": False, "children": [
        {"type": "columns", "children": [
            {"type": "column", "width": 40, "children": [par("Gauche")]},
            {"type": "column", "children": [par("Droite", "quote")]}]}]},
    {"type": "image", "path": "logo.png", "width_mm": 30, "caption": "Logo"},
    {"type": "predefined", "level": 2, "section": {"kind": "coverage", "title": "Couverture"}},
]
FULL_PAGE = {"size": "A3", "orientation": "landscape", "margins_mm": 15, "cover": False, "toc": True, "toc_depth": 2,
             "numbering": True, "font": "Calibri", "font_size": 10.5, "accent": "#00539B", "table_style": "bands",
             "header": "{report.title} — {project.name}", "footer": "Page {page}/{pages}",
             "template": "modeles/m.docx", "styles": {"heading1": "Titre 1", "table": "Tableau"}}


def test_TU_REQTRACK_0590_a_yaml_round_trip():
    spec = spec_of(FULL_BODY, FULL_PAGE)
    assert spec.designed and not spec.sections
    assert {n.type for _p, n in spec.nodes()} == set(NODE_TYPES)       # chaque type de nœud
    data = spec.to_dict()
    assert data["page"] == FULL_PAGE and len(data["body"]) == len(FULL_BODY)
    assert data["body"][1]["children"][0] == {"type": "heading", "text": "{d.alias} — {d.title}"}   # niveau 1 omis
    assert data["body"][2]["children"][0]["children"][1] == {"type": "column", "children": [par("Droite", "quote")]}
    assert ReportSpec.from_dict({"name": "t", "body": [{"type": "toc"}]}).to_dict()["body"] == [{"type": "toc"}]
    again = ReportSpec.from_dict(yaml_load(yaml_dump(data)))
    assert again.to_dict() == data and ReportSpec.from_dict(again.to_dict()) == again
    paths = [p for p, _n in spec.nodes()]
    assert "body[1].children[1].children[1].children[3].else[0]" in paths
    assert PageLayout.from_dict(None, "page") == PageLayout() and PageLayout().to_dict() == {}
    assert PageLayout(orientation="landscape", size="A3").page_mm() == (420.0, 297.0)


@pytest.mark.parametrize("data, key", [
    ({"type": "bloc"}, "body[0].type"),                                     # type inconnu
    ({"type": "heading", "level": "deux"}, "body[0].level"),                # propriété de mauvais type
    ({"type": "heading", "couleur": "rouge"}, "body[0].couleur"),           # propriété inconnue
    ({"type": "paragraph", "style": "gras"}, "body[0].style"),              # choix hors liste
    ({"type": "paragraph", "children": [{"type": "toc"}]}, "body[0]"),     # enfant d'un bloc simple
    ({"type": "loop", "else": [{"type": "toc"}]}, "body[0]"),              # « sinon » hors condition
    ({"type": "table", "rows": {"over": "elements", "children": []}}, "body[0].rows"),
    ({"type": "table", "columns": [{"label": "a", "couleur": "b"}]}, "body[0].columns[0]"),
    ({"type": "fields", "rows": "x"}, "body[0].rows"),
    ({"type": "loop", "filters": {"coverage": 3}}, "body[0].filters.coverage"),
])
def test_TU_REQTRACK_0590_a_yaml_errors(data, key):
    with pytest.raises(ReportError, match="^" + re.escape(f"report.{key}") + " :"):
        ReportSpec.from_dict({"name": "t", "body": [data]})


def test_TU_REQTRACK_0590_a_page_errors():
    for page, key in (({"size": "A5"}, "page.size"), ({"orientation": "oblique"}, "page.orientation"),
                      ({"toc_depth": 9}, "page.toc_depth"), ({"marges": 1}, "page"), ({"cover": "oui"}, "page.cover")):
        with pytest.raises(ReportError, match="^" + re.escape(f"report.{key}") + " :"):
            ReportSpec.from_dict({"name": "t", "body": [], "page": page})


def test_TU_REQTRACK_0590_a_sections_unchanged_and_converted(result):
    sectioned = {"name": "s", "title": "Sections", "sections": [
        {"kind": "coverage"}, {"kind": "elements", "documents": ["UP"], "columns": ["id", "title"]}]}
    spec = ReportSpec.from_dict(sectioned)
    assert not spec.designed and spec.page is None and spec.to_dict() == sectioned
    assert yaml_dump(spec.to_dict()) == yaml_dump(sectioned)              # rapport à sections identique
    designed = spec_from_sections(spec)
    assert designed.designed and designed.title == "Sections"
    assert [n.type for n in designed.body] == ["predefined", "predefined"]
    assert [n.get("section") for n in designed.body] == [s.to_dict() for s in spec.sections]   # sans perte
    old = build_report(result, spec, now=NOW)
    new = build_report(result, designed, now=NOW)
    embedded = [b.section for b in new.blocks if isinstance(b, EmbeddedBlock)]
    assert [(s.title, [t.rows for t in s.tables]) for s in embedded] == \
        [(s.title, [t.rows for t in s.tables]) for s in old.sections]


# --------------------------------------------------------------------------- 2. boucles
def test_TU_REQTRACK_0590_a_loop_sources(result):
    out = lines(run(result, [
        loop("documents", [par("doc {d.alias} {d.role} {d.count}")], role="exigence"),
        loop("elements", [par("el {e.id}")], of="DOWN"),
        loop("elements", [loop("downstream", [par("{e.id} > {a.id} p{a.depth} {a.link_kind}")], of="e", max_depth=0),
                          loop("upstream", [par("{e.id} < {u.id}")], of="e", kind="couvre")], of="UP", limit=1),
        loop("elements", [loop("tests", [loop("results", [par("{e.id} t {t.id} r {r.verdict}")], of="t")], of="e")],
             of="DOWN"),
        loop("headings", [par("titre {h.label} n{h.level}")], of="UP"),
        loop("issues", [par("an {i.severity} {i.code} {i.element}")], severities=["warning"]),
        loop("issues", [par("an B3 {i.code}")], of="DOWN"),
        loop("links", [par("lien {l.label} {l.percent}")]),
        loop("elements", [loop("values", [par("val {v.value}")], of="e", attribute="justification")], of="UP"),
    ]))
    assert out[:2] == ["P[normal] doc UP exigence 3", "P[normal] doc DOWN exigence 3"]
    assert out[2:5] == ["P[normal] el B_1_a", "P[normal] el B_2_a", "P[normal] el B_3_a"]
    assert "P[normal] A_1_a > B_1_a p1 couvre" in out and "P[normal] A_1_a > T_1_a p2 vérifie" in out
    assert not any(line.startswith("P[normal] A_1_a <") for line in out)          # pas d'amont
    assert "P[normal] B_1_a t T_1_a r Réussi" in out and "P[normal] B_2_a t T_2_a r Échoué" in out
    assert "P[normal] titre 1 Fonctions n1" in out and "P[normal] titre 2 Performances n1" in out
    assert [line for line in out if line.startswith("P[normal] an ") and "B3" not in line] == \
        ["P[normal] an Avertissement uncovered A_3_a", "P[normal] an Avertissement uncovered B_3_a"]
    assert [line for line in out if "an B3" in line] == ["P[normal] an B3 uncovered", "P[normal] an B3 derived"]
    assert "P[normal] lien DOWN>UP 66.7" in out
    assert [line for line in out if line.startswith("P[normal] val")] == ["P[normal] val T", "P[normal] val I",
                                                                          "P[normal] val T"]



def test_TU_REQTRACK_0590_a_conformity_source(tmp_path):
    result = analyse_file(conformity_project(tmp_path / "p"))
    body = [loop("conformity", [par("{c.id}|{c.expected}|{c.agreed}|{c.gap}|{c.vstatus}")], of="BES",
                 sort=["-agreed", "id"], limit=4),
            {"type": "table", "rows": {"over": "conformity", "of": "BES", "limit": 1},
             "columns": [{"value": "{c.justification}"}]}]
    blocks = run(result, body)
    assert lines(blocks)[:4] == ["P[normal] BES_003_a|PC|PC||Vérifiée", "P[normal] BES_008_a|C|PC|oui|Vérifiée",
                                 "P[normal] BES_004_a|N/A|N/A||Non testée", "P[normal] BES_001_a|C|C||Vérifiée"]
    assert blocks[-1].table.rows == [["Couverte par SRS : SP_001_a, SP_008_a — vérifiée par PTV : TV_001_a (Réussi)"]]
    assert blocks[-1].table.row_status == ["ok"]                       # C convenu
    engine = Engine(result, spec_of([]), now=NOW)
    statuses = {v.obj.element.id: engine.status_of(v)
                for v in engine.iterate(Node("loop", {"over": "conformity", "of": "BES"}), {})}
    assert (statuses["BES_003_a"], statuses["BES_004_a"], statuses["BES_009_a"]) == ("warn", None, "ko")

def test_TU_REQTRACK_0590_a_loop_filters_sort_group_limit(result):
    def ids(**props):
        return [line.split()[-1] for line in lines(run(result, [loop("elements", [par("{e.id}")], of="UP", **props)]))]
    assert ids() == ["A_1_a", "A_2_a", "A_3_a"]
    assert ids(sort=["-id"]) == ["A_3_a", "A_2_a", "A_1_a"]
    assert ids(sort=["justification" if False else "attr.justification", "-id"]) == ["A_2_a", "A_3_a", "A_1_a"]
    assert ids(filters={"title_regex": "^(Alpha|Gamma)$"}) == ["A_1_a", "A_3_a"]
    assert ids(filters={"vstatus": ["NOT_TESTED"]}) == ["A_3_a"]
    assert ids(filters={"attributes": {"justification": "^I$"}}) == ["A_2_a"]
    assert ids(limit=2, sort=["-id"]) == ["A_3_a", "A_2_a"]
    empty = lines(run(result, [loop("elements", [par("{e.id}")], of="UP", filters={"id_regex": "^Z"},
                                    empty="Aucun élément dans {project.name}")]))
    assert empty == ["P[note] Aucun élément dans Mini"]
    assert lines(run(result, [loop("elements", [par("{e.id}")], of="UP", filters={"id_regex": "^Z"})])) == []
    grouped = lines(run(result, [loop("elements", [
        par("groupe {g.key} ({g.count})"), loop("items", [par("- {x.id} {x.vstatus}")], of="g")],
        of="UP", var="g", group_by="section")]))
    assert grouped == ["P[normal] groupe 1 Fonctions (2)", "P[normal] - A_1_a Échec", "P[normal] - A_2_a Échec",
                       "P[normal] groupe 2 Performances (1)", "P[normal] - A_3_a Non testée"]
    by_status = lines(run(result, [loop("elements", [par("{g.key}")], of="DOWN", var="g", group_by="vstatus")]))
    assert by_status == ["P[normal] Vérifiée", "P[normal] Échec", "P[normal] Non testée"]


def test_TU_REQTRACK_0590_a_nested_loops_and_layout(result):
    blocks = run(result, FULL_BODY[:3], page={"numbering": True, "toc": True})
    out = lines(blocks)
    # les groupes suivent le tri décroissant : « 2 Performances » (A_3_a) vient d'abord ; sommaire sur 2 niveaux
    assert out[0] == "TOC 1 UP — UP, 1.1 2 Performances, 1.1.1 A_3_a : Gamma, 1.2 1 Fonctions, " \
        "1.2.1 A_2_a : Beta, 1.2.2 A_1_a : Alpha, 2 DOWN — DOWN"
    assert "H1 1 UP — UP" in out and "H2 1.1 2 Performances" in out and "H3 1.2.1 A_2_a : Beta" in out
    assert out.index("H3 1.2.1 A_2_a : Beta") < out.index("H3 1.2.2 A_1_a : Alpha") and "H1 2 DOWN — DOWN" in out
    assert out.count("P[alert] À corriger") == 2 and out.count("P[note] Correct") == 1   # A_3_a non testée
    assert "T Aval: B_1_a Un / B_2_a Deux / T_1_a Test un / T_2_a Test deux / Total : 4 " in out
    assert "T Aval: B_2_a Deux / T_2_a Test deux / Total : 2 " in out                   # profondeur 2
    assert "P[caption] Aval" in out and "P[note] Non couverte" in out                  # A_3_a sans aval
    down = out[out.index("H1 2 DOWN — DOWN"):]
    assert down[1] == "P[note] Aucun élément" and down[2] == "BR"                      # filtre « ^A »
    fields = [b for b in iter_blocks(blocks) if isinstance(b, FieldsBlock)]
    assert fields[0].rows == [("Statut", "Non testée", "ko")] and fields[0].path == \
        "body[1].children[1].children[1].children[1]"
    layout = run(result, FULL_BODY[2:3])[0]
    assert isinstance(layout, LayoutBlock) and layout.landscape and not layout.break_before
    cols = layout.blocks[0]
    assert isinstance(cols, ColumnsBlock) and [w for w, _b in cols.columns] == [40, 50]
    assert [lines(b) for _w, b in cols.columns] == [["P[normal] Gauche"], ["P[quote] Droite"]]


# --------------------------------------------------------------------------- 3. champs
def test_TU_REQTRACK_0590_a_fields(result, analysed):
    out = lines(run(result, [
        par("{project.name} v{project.version} | {report.title} | {report.name} | {date} | {documents}"),
        par("{{littéral}} {inconnu.champ} {{e.id}}"),
        loop("elements", [
            par("{e} | {e.key} | {e.doc} | {e.references} | {e.covered_by} | {e.derivation} | {e.attr.derivee}"),
            par("{e.count_down}/{e.count_up} an {e.issue_count} {e.worst_issue} [{e.section}]"),
        ], of="DOWN", filters={"id_regex": "B_3"}),
        loop("documents", [par("{d} {d.path} {d.type} {d.issue_count}")], of=["DOWN"]),
        loop("links", [par("{l} {l.downstream} {l.upstream} {l.kind} {l.covered}/{l.total}")], limit=1),
        loop("issues", [par("{i} | {i.doc} | {i.location}")], of="DOWN", limit=1),
    ]))
    assert out[0] == "P[normal] Mini v1 | Essai | t | 2026-12-08 | UP, DOWN, TST, RES"
    assert out[1] == "P[normal] {littéral} {inconnu.champ} {e.id}"
    assert out[2] == "P[normal] B_3_a | DOWN:B_3_a | DOWN |  |  | dérivé justifié | Raison de la dérivation"
    assert out[3] == "P[normal] 0/0 an 2 Avertissement []"
    assert out[4] == "P[normal] DOWN DOWN.md REQ 2"
    assert out[5] == "P[normal] DOWN>UP DOWN UP couvre 2/3"
    assert out[6] == "P[normal] élément non couvert par TST (nature vérifie) | DOWN | l. 5"
    blocks = run(result, [loop("elements", [par("{e.text}"), par("Texte : {e.body}"), {"type": "element_text", "of": "e"}],
                               of="UP", limit=1)])
    assert [str(b.text) for b in blocks] == ["[R] A_1_a : Alpha\nLe système doit faire alpha.\n[J] T",
                                             "Texte : Le système doit faire alpha.\n[J] T",
                                             "Le système doit faire alpha.\n[J] T"]


def test_TU_REQTRACK_0590_a_rich_fields(rich_result):
    """Un champ « text » ou « body » seul garde le contenu riche (tableaux, images) ; sinon il devient texte."""
    body = [loop("elements", [par("{e.text}"), par("{e.body}"), par("Texte : {e.text}"),
                              {"type": "element_text", "of": "e"}, {"type": "element_text", "of": "e", "title_line": True}],
                 of="SPEC", filters={"id_regex": "^EX_0001$"})]
    text, body_, flat, element, full = [b.text for b in Engine(rich_result, spec_of(body), now=NOW).run()]
    for rich in (text, body_, element, full):
        assert any(type(b).__name__ == "TableBlock" for b in rich.blocks), rich
    assert str(text).startswith("[Exigence] EX_0001") and not str(body_).startswith("[Exigence]")
    assert str(element) == str(body_) and str(full) == str(text)
    assert isinstance(flat, str) and flat.startswith("Texte : [Exigence] EX_0001") and "Grandeur" in flat


def test_TU_REQTRACK_0590_a_field_choices(result):
    spec = spec_of(FULL_BODY)
    project = result.project
    names = lambda path: [n for n, _f in field_choices(spec, path, project)]   # noqa: E731
    assert names("body[0]") == ["project", "report"]
    assert names("body[1]") == ["d", "project", "report"]
    assert names("body[1].children[1].children[0]") == ["d", "g", "project", "report"]
    assert names("body[1].children[1].children[1]") == ["d", "g", "e", "project", "report"]
    assert names("body[1].children[1].children[1].children[4]") == ["d", "g", "e", "a", "project", "report"]
    choices = dict(field_choices(spec, "body[1].children[1].children[1].children[0]", project))
    refs = [r for r, _l in choices["e"]]
    assert {"e.id", "e.title", "e.vstatus", "e.count_down", "e.attr.justification", "e.attr.derivee"} <= set(refs)
    assert dict(choices["e"])["e.vstatus"] == "Statut V&V" and dict(choices["d"])["d.alias"]
    assert [r for r, _l in choices["g"]] == ["g.key", "g.count"]
    assert ("date", "Date") in choices["report"]
    assert {k: (v.kind, v.item_kind) for k, v in scope_at(spec, "body[1].children[1]").items()} == \
        {"d": ("document", ""), "g": ("group", "element")}
    # champ hors de portée : signalé à la position du bloc
    bad = copy.deepcopy(FULL_BODY[:3])
    bad[2]["children"][0]["children"][0]["children"][0]["text"] = "{e.id}"
    errors = template_errors(spec_of(bad), project)
    assert [(e.path, e.message) for e in errors] == \
        [("body[2].children[0].children[0].children[0]", tr("report.error.scope", var="e"))]


# --------------------------------------------------------------------------- 4. conditions
@pytest.mark.parametrize("field, op, value, expected", [
    ("e.vstatus", "is", "FAILED", True), ("e.vstatus", "is", "Échec", True), ("e.vstatus", "is", "VERIFIED", False),
    ("e.vstatus", "is_not", "FAILED", False), ("e.title", "contains", "LPH", True),
    ("e.id", "matches", r"^A_\d_a$", True), ("e.id", "matches", "(", False),
    ("e.attr.derivee", "empty", "", True), ("e.title", "not_empty", "", True),
    ("e.count_down", "gt", "1", True), ("e.count_down", "lt", "2", False), ("e.count_down", "ge", "2", True),
    ("e.count_down", "le", "1,5", False), ("e.title", "gt", "1", False),
    ("e.attr.justification", "in", "I, T", True), ("e.attr.justification", "in", "A, D", False),
    ("e.vstatus", "in", "VERIFIED,FAILED", True), ("e.vstatus", "inconnu", "x", False),
])
def test_TU_REQTRACK_0590_a_conditions(result, field, op, value, expected):
    body = [loop("elements", [{"type": "if", "conditions": [{"field": field, "op": op, "value": value}],
                               "children": [par("oui")], "else": [par("non")]}], of="UP", limit=1)]
    assert lines(run(result, body)) == [f"P[normal] {'oui' if expected else 'non'}"]


def test_TU_REQTRACK_0590_a_condition_combinations(result):
    conds = [{"field": "e.vstatus", "op": "is", "value": "VERIFIED"}, {"field": "e.id", "op": "matches", "value": "_2"}]

    def run_with(match):
        node = {"type": "if", "match": match, "conditions": conds, "children": [par("{e.id} oui")],
                "else": [par("{e.id} non")]}
        return [line.split(" ", 1)[1] for line in lines(run(result, [loop("elements", [node], of="DOWN")]))]
    assert run_with("all") == ["B_1_a non", "B_2_a non", "B_3_a non"]
    assert run_with("any") == ["B_1_a oui", "B_2_a oui", "B_3_a non"]
    always = lines(run(result, [{"type": "if", "children": [par("toujours")], "else": [par("jamais")]}]))
    assert always == ["P[normal] toujours"]


# --------------------------------------------------------------------------- 5. erreurs d'arbre
def test_TU_REQTRACK_0590_a_template_errors(result):
    project = result.project
    body = [
        loop("elements", [par("{e.id} {e.inconnu} {project.nom} {x.id} {e.attr.absent}")], of="UP"),   # 0
        loop("downstream", [], of="UP"),                                   # 1 source incompatible : document
        loop("elements", [], of="XX"),                                     # 2 document inconnu
        loop("elements", [], of="UP", filters={"id_regex": "("}),         # 3 expression invalide
        loop("documents", [], of=["UP", "ZZ"], role="chef"),               # 4 document et rôle inconnus
        loop("elements", [loop("elements", [], of="UP", var="e")], of="UP", var="e"),   # 5 variable masquée
        loop("links", [], var="project"),                                  # 6 nom réservé
        loop("issues", [], severities=["grave"]),                          # 7 sévérité inconnue
        loop("links", [], filters={"id_regex": "A"}),                      # 8 filtres d'éléments sur des liens
        loop("elements", [], of="UP", sort=["couleur"]),                   # 9 clé de tri inconnue
        loop("tests", []),                                                 # 10 « de » manquant
        {"type": "if", "conditions": [{"field": "", "op": "is"}, {"field": "e.id", "op": "plus"},
                                      {"field": "project.name", "op": "matches", "value": "["}]},   # 11
        {"type": "heading", "level": 9, "text": "x"},                      # 12
        {"type": "table", "columns": []},                                  # 13
        {"type": "element_text", "of": "d"},                               # 14
        {"type": "image", "path": "absente.png"},                          # 15
        {"type": "predefined"},                                            # 16
        {"type": "predefined", "section": {"kind": "elements", "columns": ["couleur"]}},   # 17
        {"type": "columns", "children": [par("hors colonne")]},           # 18
        loop("documents", [{"type": "element_text", "of": "d"}]),          # 19 nature incompatible
    ]
    errors = template_errors(spec_of(body), project)
    by_path = tpl.error_paths(errors)
    expect = {
        "body[0].children[0]": [tr("report.error.field", field="e.inconnu"),
                                tr("report.error.field", field="project.nom"), tr("report.error.scope", var="x"),
                                tr("report.error.attribute", attribute="absent")],
        "body[1]": [tr("report.error.of_kind", source="downstream", of="UP")],
        "body[2]": [tr("report.error.node_document", alias="XX")],
        "body[3]": [m for m in by_path.get("body[3]", []) if "id_regex" in m],
        "body[5].children[0]": [tr("report.error.var_shadow", var="e")],
        "body[6]": [tr("report.error.var_name", var="project")],
        "body[8]": [tr("report.error.filters", source="links")],
        "body[9]": [tr("report.error.sort_field", field="couleur")],
        "body[10]": [tr("report.error.of_missing", source="tests")],
        "body[12]": [tr("report.error.level", level=9)],
        "body[14]": [tr("report.error.scope", var="d")],
        "body[19].children[0]": [tr("report.error.of_kind", source="element_text", of="d")],
        "body[15]": [tr("report.error.image", path="absente.png")],
        "body[16]": [tr("report.error.predefined")],
        "body[18]": [tr("report.error.columns")],
    }
    for path, messages in expect.items():
        assert by_path.get(path) == messages, (path, by_path.get(path))
    for path in ("body[3]", "body[4]", "body[7]", "body[11]", "body[13]", "body[17]", "body[19].children[0]"):
        assert by_path.get(path), path
    assert len(by_path["body[4]"]) == 2 and len(by_path["body[11]"]) == 4 and len(by_path["body[13]"]) == 2
    assert all(str(e).startswith(e.path + " : ") for e in errors)
    # les mêmes erreurs passent par spec_errors, et la génération les refuse
    assert spec_errors(spec_of(body), project) == [str(e) for e in errors]
    with pytest.raises(ReportError):
        build_report(result, spec_of(body), now=NOW)
    assert template_errors(spec_of(FULL_BODY[:3]), project) == []


def test_TU_REQTRACK_0590_a_nesting_limit(result):
    body = par("fond")
    for _ in range(tpl.MAX_DEPTH + 1):
        body = {"type": "section", "break_before": False, "children": [body]}
    errors = template_errors(spec_of([body]), result.project)
    assert len(errors) == 1 and errors[0].message == tr("report.error.depth", path=errors[0].path, max=tpl.MAX_DEPTH)
    with pytest.raises(ReportError, match=f"{tpl.MAX_DEPTH} blocs imbriqués"):
        run(result, [body])
    shallow = copy.deepcopy(body)
    for _ in range(2):
        shallow = shallow["children"][0]
    assert template_errors(spec_of([shallow]), result.project) == []


# --------------------------------------------------------------------------- 6. limites
def test_TU_REQTRACK_0590_a_block_limit(result, monkeypatch):
    body = [loop("elements", [par("{e.id}"), par("{e.title}")], of="UP")]
    assert len(run(result, body)) == 6
    monkeypatch.setattr(tpl, "MAX_BLOCKS", 5)
    with pytest.raises(ReportError, match="5"):
        run(result, body)
    table = [{"type": "table", "rows": {"over": "elements", "of": "UP"}, "columns": [{"value": "{e.id}"}]},
             loop("elements", [par("x")], of="UP")]
    with pytest.raises(ReportError):
        run(result, table)


def test_TU_REQTRACK_0590_a_preview_limit(result):
    body = [loop("documents", [
        par("{d.alias}"),
        {"type": "table", "rows": {"over": "elements", "of": "d"}, "columns": [{"value": "{e.id}"}]},
    ], of=["UP", "DOWN", "TST", "RES"])]
    full = lines(run(result, body))
    assert len([line for line in full if line.startswith("P[normal]")]) == 4
    preview = lines(run(result, body, preview_limit=2))
    assert preview == ["P[normal] UP", "T : A_1_a / A_2_a / … et 1 autre(s)",
                       "P[normal] DOWN", "T : B_1_a / B_2_a / … et 1 autre(s)",
                       "P[more] … et 2 autre(s)"]
    assert tpl.PREVIEW_LIMIT == 3
    data = build_report(result, spec_of(body), now=NOW)
    assert data.blocks and not data.sections and data.header["title"] == "Essai"
