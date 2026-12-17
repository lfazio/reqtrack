"""Validation — capture et traçabilité (PTV §3.3, méthode T).

TV_REQTRACK_0160_a, TV_REQTRACK_0170_a, TV_REQTRACK_0180_a, TV_REQTRACK_0190_a,
TV_REQTRACK_0200_a, TV_REQTRACK_0210_a, TV_REQTRACK_0360_a.
"""
from __future__ import annotations

import copy
import shutil
import time

import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core.analysis import analyse
from reqtrack.core.model import Derivation as D
from reqtrack.core.model import DocType
from reqtrack.core.project_io import load_project
from reqtrack.extractors import base

from vtools import DERIVED_CLASSES, analyse_file, cli, codes, derived_project, yaml_project

REQ = {
    "role": "exigence",
    "element": {"start": r"^\[R\]\s+(?P<id>[A-Z]+_\d{2})\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "item_pattern": r"[A-Z]+_\d{2}",
                    "kind": "couvre"}],
    "attributes": [{"name": "prio", "pattern": r"^\[P\]\s*(?P<value>\w+)\s*$"},
                   {"name": "justification", "pattern": r"^\[J\]\s*(?P<value>.+?)\s*$"},
                   {"name": "derivee", "pattern": r"^\[D\][ \t]*(?P<value>.*?)\s*$"}],
    "derived": {"marker": r"^\[S\]\s*Dérivée\s*$", "justification_attribute": "derivee"},
}
TEST = {
    "role": "test",
    "element": {"start": r"^\[T\]\s+(?P<id>T_\d{2})\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "item_pattern": r"[A-Z]+_\d{2}",
                    "kind": "vérifie"}],
    "attributes": [{"name": "methode", "pattern": r"^\[M\]\s*(?P<value>.+?)\s*$"}],
}
RES = {
    "role": "résultat",
    "element": {"start": r"^\[X\]\s+(?P<id>T_\d{2})\s*:\s*\w+\s*$", "end": r"^(?=#)"},
    "references": [{"name": "cas", "pattern": r"^\[X\]\s+(?P<ref>T_\d{2})", "kind": "résultat"}],
    "attributes": [{"name": "verdict", "pattern": r"^\[X\]\s+\S+\s*:\s*(?P<value>\w+)"}],
    "verdict_attribute": "verdict",
    "verdict_map": {"OK": "PASSED", "KO": "FAILED"},
}


def docs(*entries):
    return [{"alias": a, "path": f"{a.lower()}.md", "type": t} for a, t in entries]


def links(*entries):
    return [{"downstream": d, "upstream": u, "kind": k} for d, u, k in entries]


# --------------------------------------------------------------------------- TV_0160
def test_TV_REQTRACK_0160_a_element_split_and_content(tmp_path):
    path = yaml_project(tmp_path, {"doc_types": {"REQ": REQ}, "documents": docs(("SYS", "REQ"), ("SPEC", "REQ")),
                                   "links": links(("SPEC", "SYS", "couvre"))},
                        sys__md="[R] SYS_01 : Système un\n[R] SYS_02 : Système deux\n",
                        spec__md="""
                        # Spécification

                        Introduction ignorée.

                        [R] SPEC_01 : Première exigence
                        Le système doit faire A,
                        sur deux lignes.
                        [S] SYS_01, SYS_02
                        [P] haute

                        [R] SPEC_02 : Seconde exigence
                        Texte B.
                        [S] SYS_02, SYS_09

                        ## Annexe

                        Hors élément.
                        """)
    r = analyse_file(path)
    got = [(e.doc, e.id, e.title, e.text, e.location.to_dict(),
            [(x.target, x.kind, x.status, x.resolved_doc) for x in e.references], e.attributes)
           for e in r.graph.elements("SPEC")]
    assert got == [
        ("SPEC", "SPEC_01", "Première exigence",
         "[R] SPEC_01 : Première exigence\nLe système doit faire A,\nsur deux lignes.\n[S] SYS_01, SYS_02\n[P] haute",
         {"line": 5}, [("SYS_01", "couvre", "resolved", "SYS"), ("SYS_02", "couvre", "resolved", "SYS")],
         {"prio": ["haute"]}),
        ("SPEC", "SPEC_02", "Seconde exigence", "[R] SPEC_02 : Seconde exigence\nTexte B.\n[S] SYS_02, SYS_09",
         {"line": 11}, [("SYS_02", "couvre", "resolved", "SYS"), ("SYS_09", "couvre", "unknown", None)], {}),
    ]
    assert r.graph.element(("SPEC", "SPEC_01")).location.label() == "l. 5"


# --------------------------------------------------------------------------- TV_0170
def test_TV_REQTRACK_0170_a_duplicate_ids(tmp_path):
    path = yaml_project(tmp_path, {"doc_types": {"REQ": REQ}, "documents": docs(("SPEC", "REQ"))},
                        spec__md="[R] SPEC_01 : Un\n[R] SPEC_02 : Deux\n[R] SPEC_01 : Un, encore\n")
    r = analyse_file(path)
    dup = [i for i in r.issues if i.code == "duplicate_id"]
    assert [(i.severity, i.doc, i.element) for i in dup] == [("error", "SPEC", "SPEC_01")] * len(dup) and dup
    assert r.graph.duplicates == {"SPEC": ["SPEC_01"]}
    assert r.graph.element(("SPEC", "SPEC_01")).title == "Un"         # seul le premier est indexé
    assert r.max_severity_reached("error")


# --------------------------------------------------------------------------- TV_0180
@pytest.fixture
def reads(monkeypatch):
    """Noms des fichiers lus par les extracteurs."""
    calls = []
    for name in ("docx", "pdf", "text"):
        info = base._BY_NAME[name]

        def counting(path, options, _original=info.func):
            calls.append(path.name)
            return _original(path, options)
        monkeypatch.setattr(info, "func", counting)
    return calls


def test_TV_REQTRACK_0180_a_cache_and_performance(large_project, tmp_path, reads):
    work = tmp_path / "large"
    shutil.copytree(large_project.parent, work, ignore=shutil.ignore_patterns(".reqtrack_cache"))
    project_file = work / large_project.name
    p = load_project(project_file)

    t0 = time.perf_counter()
    r1 = analyse(p, use_cache=True)
    first = time.perf_counter() - t0
    assert sum(len(r1.graph.elements(a)) for a in r1.graph.doc_order) == 5000 and not r1.doc_errors
    assert sorted(reads) == ["conception.pdf", "specification.docx", "tests.md"]
    assert first < 30, f"première analyse : {first:.1f} s"

    reads.clear()
    t0 = time.perf_counter()
    r2 = analyse(p, use_cache=True)
    second = time.perf_counter() - t0
    assert reads == [] and all(s.from_cache for s in r2.doc_stats)
    assert second < 3, f"réanalyse : {second:.2f} s"
    assert [e.to_dict() for e in r2.graph.elements()] == [e.to_dict() for e in r1.graph.elements()]

    # modification d'un document : lui seul est relu
    reads.clear()
    md = work / "tests.md"
    md.write_text(md.read_text(encoding="utf-8") + "\nParagraphe ajouté.\n", encoding="utf-8")
    r3 = analyse(p, use_cache=True)
    assert reads == ["tests.md"] and {s.alias for s in r3.doc_stats if not s.from_cache} == {"TESTS"}

    # modification d'un type : seuls les documents de ce type sont relus
    reads.clear()
    alias = next(d.type for d in p.documents if d.alias == "CONC")
    data = copy.deepcopy(p.doc_types[alias].to_dict())
    data.setdefault("attributes", []).append({"name": "note", "pattern": r"^Note\s*:\s*(?P<value>.+)$"})
    p.doc_types[alias] = DocType.from_dict(alias, data, f"doc_types.{alias}")
    analyse(p, use_cache=True)
    assert reads == ["conception.pdf"]

    # le cache est écrit en YAML, un fichier par document
    cache = sorted((work / ".reqtrack_cache").glob("*"))
    assert len(cache) == 3 and all(f.suffix == ".yaml" for f in cache)
    assert all(isinstance(yaml_load(read_text(f)), dict) for f in cache)


# --------------------------------------------------------------------------- TV_0190
SYS = "[R] SYS_01 : Système\n"
SPEC = "[R] SPEC_01 : Spécification\n[S] SYS_01\n"
ARCH = "[R] ARCH_01 : Architecture\n[S] SPEC_01\n[R] ARCH_02 : Architecture citant le système\n[S] SYS_01\n"
DET = "[R] DET_01 : Détail à deux amont\n[S] ARCH_01, SPEC_01\n"
TST = "[T] T_01 : Essai\n[S] DET_01\n[T] T_02 : Essai citant la spécification\n[S] SPEC_01\n"
RT = "[X] T_01 : OK\n[X] T_02 : KO\n"


def _six(tmp_path, extra_links=()):
    data = {"doc_types": {"REQ": REQ, "TEST": TEST, "RES": RES},
            "documents": docs(("SYS", "REQ"), ("SPEC", "REQ"), ("ARCH", "REQ"), ("DET", "REQ"), ("TST", "TEST"),
                              ("RT", "RES")),
            "links": links(("SPEC", "SYS", "couvre"), ("ARCH", "SPEC", "couvre"), ("DET", "ARCH", "couvre"),
                           ("DET", "SPEC", "couvre"), ("TST", "DET", "vérifie"), ("RT", "TST", "résultat"),
                           *extra_links)}
    return yaml_project(tmp_path, data, sys__md=SYS, spec__md=SPEC, arch__md=ARCH, det__md=DET, tst__md=TST,
                        rt__md=RT)


def test_TV_REQTRACK_0190_a_links_levels_and_cycles(tmp_path):
    r = analyse_file(_six(tmp_path / "v1"))
    g = r.graph
    status = {(e.id, x.target): (x.status, x.resolved_doc) for a in g.doc_order for e in g.elements(a)
              for x in e.references}
    # résolution limitée aux documents amont de la nature du lien
    assert status[("ARCH_01", "SPEC_01")] == ("resolved", "SPEC")
    assert status[("ARCH_02", "SYS_01")] == ("unknown", None)          # SYS n'est pas amont d'ARCH
    assert status[("T_02", "SPEC_01")] == ("unknown", None)            # TST ne vérifie que DET
    assert status[("T_01", "T_01")] == ("resolved", "TST")             # lien « résultat »
    # document à deux amont : il référence les deux
    assert {(p.doc, p.id) for p in g.parents(("DET", "DET_01"), "couvre")} == {("ARCH", "ARCH_01"), ("SPEC", "SPEC_01")}
    assert {k: c.percent for k, c in r.coverage.items()}["DET>SPEC"] == 100.0
    assert not g.cycles and not codes(r, "document_cycle")
    assert {i.element for i in r.issues if i.code == "unknown_reference"} == {"ARCH_02", "T_02"}

    # variante : un lien « couvre » de SYS vers DET ferme un cycle
    r = analyse_file(_six(tmp_path / "v2", [("SYS", "DET", "couvre")]))
    assert r.graph.cycles and codes(r, "document_cycle")
    cycle = r.graph.cycles[0]
    assert cycle[0] == cycle[-1] and {"SYS", "SPEC", "DET"} <= set(cycle)
    assert [i.severity for i in r.issues if i.code == "document_cycle"] == ["error"]


# --------------------------------------------------------------------------- TV_0200
def test_TV_REQTRACK_0200_a_coverage_and_traceability_issues(tmp_path):
    up = "".join(f"[R] UP_{n:02d} : Amont {n}\n" for n in range(1, 11))
    down = ("[R] DN_01 : Aval un\n[S] UP_01, UP_02, UP_03\n[R] DN_02 : Aval deux\n[S] UP_04, UP_05\n"
            "[R] DN_03 : Aval trois\n[S] UP_06, UP_07, UP_99\n[R] DN_04 : Aval sans référence\n")
    path = yaml_project(tmp_path, {"doc_types": {"REQ": REQ}, "documents": docs(("UP", "REQ"), ("DN", "REQ")),
                                   "links": links(("DN", "UP", "couvre"))}, up__md=up, dn__md=down)
    r = analyse_file(path)
    cov = r.coverage["DN>UP"]
    assert (cov.covered, cov.total, cov.percent) == (7, 10, 70.0)
    assert [e.id for e in cov.uncovered] == ["UP_08", "UP_09", "UP_10"]
    assert sorted(i.element for i in r.issues if i.code == "uncovered") == ["UP_08", "UP_09", "UP_10"]
    assert codes(r, "unknown_reference") == [("unknown_reference", "DN", "DN_03", "error")]
    assert [(e.id, e.derivation) for e in r.graph.derived("DN")] == [("DN_04", D.DERIVED_UNDECLARED)]
    assert codes(r, "derived") == [("derived", "DN", "DN_04", "info")]


def test_TV_REQTRACK_0200_a_several_plans_for_one_document(tmp_path):
    """Deux plans de test vérifient la même architecture : couverture combinée, anomalie unique."""
    al = "".join(f"[R] AL_{n:02d} : Composant {n}\n" for n in range(1, 11))
    pta = "".join(f"[T] T_{n:02d} : Essai {n}\n[S] AL_{n:02d}\n" for n in range(1, 6))
    ptb = "".join(f"[T] T_{n:02d} : Essai {n}\n[S] AL_{n:02d}\n" for n in range(4, 9))
    path = yaml_project(tmp_path, {"doc_types": {"REQ": REQ, "TEST": TEST},
                                   "documents": docs(("AL", "REQ"), ("PTA", "TEST"), ("PTB", "TEST")),
                                   "links": links(("PTA", "AL", "vérifie"), ("PTB", "AL", "vérifie"))},
                        al__md=al, pta__md=pta, ptb__md=ptb)
    r = analyse_file(path)
    assert [(r.coverage[l].covered, r.coverage[l].total) for l in ("PTA>AL", "PTB>AL")] == [(5, 10), (5, 10)]
    [(_group, combined)] = r.graph.coverage_groups()
    assert (combined.link.label, combined.covered, combined.total, combined.percent) == ("PTA + PTB>AL", 8, 10, 80.0)
    issues = [(i.element, i.message) for i in r.issues if i.code == "uncovered"]
    assert [element for element, _ in issues] == ["AL_09", "AL_10"]
    assert all("PTA, PTB" in message for _, message in issues)
    code, out, _err = cli("analyse", path, "--fail-on", "never", "--no-cache")
    assert code == 0 and [line.split()[-2:] for line in out.splitlines() if "PTA + PTB>AL" in line] == [["80.0", "%"]]
    html = tmp_path / "couverture.html"
    assert cli("report", path, "--preset", "synthese_couverture", "-o", html)[0] == 0
    assert "PTA + PTB → AL" in read_text(html)


# --------------------------------------------------------------------------- TV_0210
def test_TV_REQTRACK_0210_a_declarative_checks(tmp_path):
    up = "[R] UP_01 : Amont un\n[J] T, I\n[R] UP_02 : Amont deux\n[J] I\n"
    spec = ("[R] SP_01 : Conforme\n[S] UP_01\n[P] haute\n[J] T\n"
            "[R] SP_02 : Priorité absente\n[S] UP_02\n[J] T\n"
            "[R] SP_03 : Priorité hors liste\n[S] UP_01\n[P] urgente\n[J] T, X\n"
            "[R] sp_04 : Identifiant mal formé\n[S] UP_01\n[P] basse\n[J] T\n"
            "[R] SP_05 : Dérivée non déclarée\n[P] basse\n[J] A\n"
            "[R] SP_06 : Incohérente\n[S] UP_01\n[S] Dérivée\n[D] Raison\n[P] basse\n[J] T\n")
    tests = "[T] T_01 : Méthode compatible\n[S] SP_01\n[M] T\n[T] T_02 : Méthode incompatible\n[S] SP_02\n[M] I\n"
    req = copy.deepcopy(REQ)
    req["element"]["start"] = r"^\[R\]\s+(?P<id>[A-Za-z]+_\d{2})\s*:\s*(?P<title>.+?)\s*$"
    req["attributes"][1]["split"] = r"[,\s]+"
    checks = [
        {"name": "forme", "kind": "id_pattern", "severity": "error", "documents": ["SPEC"],
         "params": {"pattern": r"SP_\d{2}"}},
        {"name": "prio", "kind": "attribute_required", "severity": "warning", "documents": ["SPEC"],
         "params": {"attribute": "prio"}},
        {"name": "liste", "kind": "attribute_values", "severity": "info", "documents": ["SPEC"],
         "params": {"attribute": "prio", "values": ["haute", "basse"]}},
        {"name": "justif", "kind": "attribute_pattern", "severity": "error", "documents": ["SPEC"],
         "params": {"attribute": "justification", "pattern": "[IADT]"}},
        {"name": "source", "kind": "reference_required", "severity": "warning", "documents": ["SPEC"], "params": {}},
        {"name": "dérivées", "kind": "derived_justified", "severity": "error", "documents": ["SPEC"]},
        {"name": "cohérence", "kind": "derived_consistency", "severity": "warning", "documents": ["SPEC"]},
        {"name": "méthode", "kind": "attribute_consistency", "severity": "error", "documents": ["TST"],
         "params": {"attribute": "methode", "upstream_attribute": "justification"}},
    ]
    path = yaml_project(tmp_path, {"doc_types": {"REQ": req, "TEST": TEST},
                                   "documents": docs(("UP", "REQ"), ("SPEC", "REQ"), ("TST", "TEST")),
                                   "links": links(("SPEC", "UP", "couvre"), ("TST", "SPEC", "vérifie")),
                                   "checks": checks}, up__md=up, spec__md=spec, tst__md=tests)
    r = analyse_file(path)
    declared = {c["kind"] for c in checks} | {"derived_undeclared", "derived_inconsistent"}
    found = sorted((i.code, i.element, i.severity, i.check) for i in r.issues if i.code in declared)
    assert found == sorted([
        ("id_pattern", "sp_04", "error", "forme"),
        ("attribute_required", "SP_02", "warning", "prio"),
        ("attribute_values", "SP_03", "info", "liste"),
        ("attribute_pattern", "SP_03", "error", "justif"),
        ("reference_required", "SP_05", "warning", "source"),
        ("derived_undeclared", "SP_05", "error", "dérivées"),
        ("derived_inconsistent", "SP_06", "warning", "cohérence"),
        ("attribute_consistency", "T_02", "error", "méthode"),
    ])
    assert not [i for i in r.issues if i.element == "SP_01"]                 # élément conforme
    for i in r.issues:                                                       # contenu de chaque anomalie
        assert i.severity in ("error", "warning", "info") and i.code and i.doc and i.message
        if i.element:
            assert i.location is not None and i.location.label().startswith("l. ")


# --------------------------------------------------------------------------- TV_0360
def test_TV_REQTRACK_0360_a_derived_requirements(tmp_path):
    r = analyse_file(derived_project(tmp_path / "a"))
    assert {e.id: e.derivation for e in r.graph.elements("DN")} == DERIVED_CLASSES
    flagged = {(i.code, i.element, i.severity) for i in r.issues if i.check == "justifiées"}
    assert flagged == {("derived_unjustified", "DN_03", "error"), ("derived_unjustified", "DN_04", "error"),
                       ("derived_undeclared", "DN_05", "error")}
    assert {(i.code, i.element, i.severity) for i in r.issues if i.check == "cohérence"} == \
        {("derived_inconsistent", "DN_06", "warning")}
    # reference_required : la dérivée justifiée n'est exemptée que si allow_derived est vrai
    assert {i.element for i in r.issues if i.check == "source"} == {"DN_03", "DN_04", "DN_05"}
    r = analyse_file(derived_project(tmp_path / "b", allow_derived=False))
    assert {i.element for i in r.issues if i.check == "source"} == {"DN_02", "DN_03", "DN_04", "DN_05"}

    # sévérité configurée
    r = analyse_file(derived_project(tmp_path / "c", severity="warning"))
    assert {i.severity for i in r.issues if i.check == "justifiées"} == {"warning"}

    # type aval sans option de dérivation : deux tracés, quatre dérivés non déclarés
    r = analyse_file(derived_project(tmp_path / "d", with_option=False))
    classes = {e.id: e.derivation for e in r.graph.elements("DN")}
    assert classes == {"DN_01": D.TRACED, "DN_06": D.TRACED, **{k: D.DERIVED_UNDECLARED
                                                                 for k in ("DN_02", "DN_03", "DN_04", "DN_05")}}
