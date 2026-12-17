"""TU_REQTRACK_0640_a — couverture d'un document amont par plusieurs documents aval de même nature."""
from reqtrack import cli
from reqtrack.core.analysis import analyse
from reqtrack.core.graph import link_groups
from reqtrack.core.model import Link
from reqtrack.core.overview import dashboard_data
from reqtrack.core.project_io import save_project
from reqtrack.i18n import tr
from reqtrack.reports.builders import build_report
from reqtrack.reports.model import ReportSpec

# Architecture verifiée par deux plans (PTA : A_1, PTB : A_2), raffinée par une conception (A_1) ;
# A_3 n'est vérifiée par aucun plan.
DOCS = {
    "AL": ("REQ", """
        [R] A_1_a : Composant un
        [R] A_2_a : Composant deux
        [R] A_3_a : Composant trois
        """),
    "PTA": ("TEST", """
        [T] T_1_a : essai un
        [S] A_1_a
        """),
    "PTB": ("TEST", """
        [T] T_2_a : essai deux
        [S] A_2_a
        """),
    "SDD": ("REQ", """
        [R] D_1_a : détail
        [S] A_1_a
        """),
}
LINKS = [("PTA", "AL", "vérifie"), ("SDD", "AL", "couvre"), ("PTB", "AL", "vérifie")]


def test_TU_REQTRACK_0640_a_groups_and_combined_coverage(analysed):
    r = analysed(DOCS, LINKS)
    g = r.graph
    links = r.project.links
    assert [[l.label for l in group] for group in link_groups(links)] == [["PTA>AL", "PTB>AL"], ["SDD>AL"]]
    # un lien déclaré deux fois ne compte qu'une fois dans son groupe
    assert [[l.label for l in group] for group in link_groups(links + [Link("PTA", "AL", "vérifie")])][0] == [
        "PTA>AL", "PTB>AL"]
    (plans, combined), (single, alone) = g.coverage_groups()
    assert (combined.link.label, combined.link.kind) == ("PTA + PTB>AL", "vérifie")
    assert (combined.total, combined.covered, [e.id for e in combined.uncovered]) == (3, 2, ["A_3_a"])
    assert [e.id for e in combined.covered_elements] == ["A_1_a", "A_2_a"]
    assert [(r.coverage[l.label].covered, r.coverage[l.label].total) for l in plans] == [(1, 3), (1, 3)]
    # groupe d'un seul lien : couverture du lien, inchangée
    assert alone.link is single[0] and (alone.covered, alone.total) == (1, 3)
    # seulement les liens choisis ; même résultat que la couverture du document par nature
    assert [[l.label for l in grp] for grp, _ in g.coverage_groups([links[0]])] == [["PTA>AL"]]
    doc = g.doc_coverage("AL", "vérifie")
    assert (doc.covered, doc.total) == (combined.covered, combined.total)


def test_TU_REQTRACK_0640_a_uncovered_issues(analysed):
    r = analysed(DOCS, LINKS)
    uncovered = [(i.element, i.message) for i in r.issues if i.code == "uncovered"]
    assert uncovered == [
        ("A_2_a", tr("issue.uncovered", downstream="SDD", kind="couvre")),
        ("A_3_a", tr("issue.uncovered_group", downstream="PTA, PTB", kind="vérifie")),
        ("A_3_a", tr("issue.uncovered", downstream="SDD", kind="couvre")),
    ]
    # un seul plan : chaque élément qu'il ne vérifie pas est signalé, comme avant
    r = analysed(DOCS, LINKS[:2])
    assert sorted((i.element, i.message) for i in r.issues if i.code == "uncovered") == [
        ("A_2_a", tr("issue.uncovered", downstream="PTA", kind="vérifie")),
        ("A_2_a", tr("issue.uncovered", downstream="SDD", kind="couvre")),
        ("A_3_a", tr("issue.uncovered", downstream="PTA", kind="vérifie")),
        ("A_3_a", tr("issue.uncovered", downstream="SDD", kind="couvre")),
    ]


def test_TU_REQTRACK_0640_a_report_sections(analysed):
    r = analysed(DOCS, LINKS)

    def table(sec):
        spec = ReportSpec.from_dict({"name": "t", "sections": [sec]})
        return build_report(r, spec).sections[0].tables[0]
    cov = table({"kind": "coverage", "columns": ["link", "kind", "covered", "total", "percent"]})
    assert [list(row) for row in cov.rows] == [
        ["PTA → AL", "vérifie", "1", "3", "33.3"],
        ["PTB → AL", "vérifie", "1", "3", "33.3"],
        ["PTA + PTB → AL", "vérifie", "2", "3", "66.7"],
        ["SDD → AL", "couvre", "1", "3", "33.3"],
    ]
    assert cov.row_status == ["warn", "warn", "warn", "warn"]
    unc = table({"kind": "uncovered", "columns": ["link", "id"]})
    assert [list(row) for row in unc.rows] == [["PTA + PTB → AL", "A_3_a"], ["SDD → AL", "A_2_a"],
                                               ["SDD → AL", "A_3_a"]]
    # section restreinte à un plan : la couverture de ce seul plan
    one = table({"kind": "uncovered", "columns": ["link", "id"], "links": ["PTA>AL"]})
    assert [list(row) for row in one.rows] == [["PTA → AL", "A_2_a"], ["PTA → AL", "A_3_a"]]


def test_TU_REQTRACK_0640_a_cli_and_dashboard(analysed, make_project, capsys):
    project = make_project(DOCS, LINKS)
    path = save_project(project, project.base_dir / "plans.rqtk.yaml")
    assert cli.main(["analyse", str(path), "--fail-on", "never", "--no-cache"]) == 0
    out = capsys.readouterr().out
    lines = [line.split()[:-2] for line in out.splitlines() if line.startswith("  ") and line.rstrip().endswith("%")]
    assert lines == [["PTA>AL", "vérifie", "1/3"], ["PTB>AL", "vérifie", "1/3"],
                     ["PTA", "+", "PTB>AL", "vérifie", "2/3"], ["SDD>AL", "couvre", "1/3"]]
    d = dashboard_data(analysed(DOCS, LINKS))
    assert [(l.label, l.combined, l.covered, l.total) for l in d.links] == [
        ("PTA>AL", False, 1, 3), ("PTB>AL", False, 1, 3), ("PTA + PTB>AL", True, 2, 3), ("SDD>AL", False, 1, 3)]
    assert d.coverage_percent == round(100 * (2 + 1) / (3 + 3), 1)      # les plans comptent ensemble


def test_TU_REQTRACK_0640_a_coverage_tab(make_app, make_project):
    from reqtrack.gui.coverage_tab import link_label
    project = make_project(DOCS, LINKS)
    app = make_app()
    app.set_project(project)
    app.on_result(analyse(project, use_cache=False))
    app.select_tab("coverage")
    tab = app.tab("coverage")
    tree = tab.view.tree
    combined = app.result.graph.coverage_groups()[0][1]
    assert [tree.item(i, "text") for i in tree.get_children("")] == [
        link_label(app.result.coverage["PTA>AL"]), link_label(app.result.coverage["PTB>AL"]),
        link_label(combined), link_label(app.result.coverage["SDD>AL"])]
    assert tab.children_of("PTA + PTB>AL") == [("A_1_a", ("covered",)), ("A_2_a", ("covered",)),
                                               ("A_3_a", ("uncovered",))]
    first, second, _ = tree.get_children(tab.link_iid["PTA + PTB>AL"])
    assert [tree.item(i, "text") for i in tree.get_children(first)] == ["PTA:T_1_a"]
    assert [tree.item(i, "text") for i in tree.get_children(second)] == ["PTB:T_2_a"]
    assert tab.children_of("PTA>AL")[1] == ("A_2_a", ("uncovered",))
    # le tableau de bord ouvre le nœud combiné
    app.tab("dashboard").activate("link", "PTA + PTB>AL")
    assert app.current_tab() == "coverage" and tree.selection() == (tab.link_iid["PTA + PTB>AL"],)
    tab.only_uncovered.set(True)
    tab.refresh(app.result)
    assert tab.children_of("PTA + PTB>AL") == [("A_3_a", ("uncovered",))]
