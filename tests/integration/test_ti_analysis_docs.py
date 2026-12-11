"""Analyse de la documentation REQTRACK (quatre niveaux, plans et rapports de test).

TI_REQTRACK_0040_a — cache de capture dans l'analyse.
TI_REQTRACK_0050_a — analyse complète de bout en bout, invariants attendus.
"""
import builtins
import dataclasses
import threading
from collections import Counter

import pytest

from reqtrack import guard
from reqtrack.core import library as libs
from reqtrack.core.analysis import analyse
from reqtrack.core.model import Derivation, DocType
from reqtrack.core.project_io import load_project
from reqtrack.core.vv import Verdict, VStatus
from reqtrack.errors import AnalysisCancelled
from reqtrack.extractors import base

from _docs import DOCS, DOCS_PROJECT, sha256_tree
from vtools import campaign_warnings, spy_open

WRITE_MODES = set("wax+")


def _elements(result):
    return {alias: [e.to_dict() for e in els] for alias, els in result.elements_by_doc.items()}


# --------------------------------------------------------------------------- TI_0040
@pytest.fixture
def counting_extractor(monkeypatch):
    """Noms des documents relus ; BU, SRS, SDS et SDD sont lus en DOCX, les plans et rapports en Markdown."""
    calls = []
    for name in ("text", "docx"):
        info = base._BY_NAME[name]

        def counting(path, options, original=info.func):
            calls.append(path.name)
            return original(path, options)
        monkeypatch.setattr(info, "func", counting)
    return calls


def test_TI_REQTRACK_0040_a_cache_in_analysis(docs_copy, counting_extractor):
    calls = counting_extractor
    p = load_project(docs_copy)
    r1 = analyse(p)
    assert len(calls) == 12 and not any(s.from_cache for s in r1.doc_stats)
    assert len(list((docs_copy.parent / ".reqtrack_cache").glob("*.yaml"))) == 12

    calls.clear()
    r2 = analyse(p)
    assert calls == [] and all(s.from_cache for s in r2.doc_stats)
    assert _elements(r2) == _elements(r1)

    calls.clear()
    pti = docs_copy.parent / "PTI_REQTRACK.md"
    pti.write_text(pti.read_text(encoding="utf-8") + "\nParagraphe ajouté.\n", encoding="utf-8")
    analyse(p)
    assert calls == ["PTI_REQTRACK.md"]

    calls.clear()
    name = p.document("PTV").type                 # type de bibliothèque : copié dans le projet, qui le masque
    data = libs.find_type(p, name).to_dict()
    data["attributes"].append({"name": "prerequis", "pattern": r"^\[Prérequis\]\s*(?P<value>.+?)\s*$"})
    p.doc_types[name] = DocType.from_dict(name, data, f"doc_types.{name}")
    r4 = analyse(p)
    assert sorted(calls) == ["PTA_REQTRACK.md", "PTI_REQTRACK.md", "PTU_REQTRACK.md", "PTV_REQTRACK.md"]
    assert all(e.attr("prerequis") for e in r4.elements_by_doc["PTV"])

    assert _elements(analyse(p, use_cache=False)) == _elements(analyse(p))


# --------------------------------------------------------------------------- TI_0050
@pytest.fixture
def open_log(monkeypatch):
    """Enregistre (phase de progression, chemin, mode) de chaque ouverture de fichier."""
    log, phase = [], [0.0]
    real_open = builtins.open

    def spy(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, bytes)) or hasattr(file, "__fspath__"):
            log.append((phase[0], guard._norm(file), mode))
        return real_open(file, mode, *args, **kwargs)
    spy_open(monkeypatch, spy)
    return log, phase


def test_TI_REQTRACK_0050_a_end_to_end(expected_docs, open_log):
    log, phase = open_log
    before = sha256_tree(DOCS, "*")
    calls = []

    def progress(pct, msg):
        phase[0] = pct
        calls.append(pct)
    p = load_project(DOCS_PROJECT)
    r = analyse(p, progress=progress, use_cache=False)

    # progression croissante de 0 à 100
    assert calls[0] == 0 and calls[-1] == 100 and calls == sorted(calls)
    # éléments et couverture
    g = r.graph
    assert [l.label for l in p.links] == expected_docs["links"]
    assert {a: len(g.elements(a)) for a in g.doc_order if not g.is_modifier(a)} == expected_docs["elements"]
    # documents modificateurs : aucun élément propre, un bloc par cas, tous rattachés à l'indice courant
    assert {a: {"target": t, "blocks": len(g.modifier_elements(a))} for a, t in g.modifier_targets.items()} \
        == expected_docs["modifiers"]
    assert all(not g.elements(a) for a in g.modifier_targets)
    assert {status for status, _ in g.modification_status.values()} == {"resolved"}
    assert not r.graph.duplicates and not r.graph.cycles and not r.doc_errors
    assert {k: c.percent for k, c in r.coverage.items()} == \
        {l.label: expected_docs["coverage_percent"] for l in p.links}
    # anomalies
    exp = expected_docs["issues"]
    unverified = campaign_warnings(r)                 # besoins convenus « C » mais pas encore vérifiés
    assert r.count("error") == exp["error"] and r.count("warning") - len(unverified) == exp["warning"]
    assert [{"code": i.code, "doc": i.doc, "element": i.element} for i in r.issues if i.severity == "info"] \
        == exp["info"]
    assert not r.max_severity_reached(p.setting("fail_on"))
    # dérivations
    derived = {a: {e.id: e.derivation.name for e in r.graph.derived(a)} for a in r.graph.doc_order}
    assert {a: d for a, d in derived.items() if d} == expected_docs["derived"]
    for alias, counts in r.graph.derivation_counts.items():
        n_derived = len(expected_docs["derived"].get(alias, {}))
        assert counts[Derivation.TRACED] == len(r.graph.elements(alias)) - n_derived
    # V&V : chaque cas de test est complété par un unique bloc de son rapport, dont le verdict
    # (attribut de la surcouche) donne le statut du cas
    for report, info in expected_docs["modifiers"].items():
        dt = g.doc_type(report)
        for test in g.elements(info["target"]):
            results = g.results(test.key)
            assert [x.doc for x in results] == [report] and results[0].id == test.id
            raw = test.attr(dt.verdict_attribute)
            assert raw == results[0].attr(dt.verdict_attribute)
            assert r.vv.test_status[test.key] == Verdict[dt.verdict_map[raw]]
    assert not r.vv.tests_without_result
    # matrice de conformité (SDD_REQTRACK_FR_0750_a) : niveaux attendus du BU, accords du fichier dédié
    assert {a: {"total": s.total, "expected": {lv: n for lv, n in s.expected.items() if n},
                "agreed": {lv: n for lv, n in s.agreed.items() if n}, "missing": s.missing, "gaps": s.gaps,
                "rate": s.rate}
            for a, s in ((a, rep.summary) for a, rep in r.conformity.items())} == expected_docs["conformity"]
    assert r.conformity["BU"].summary.verified == expected_docs["elements"]["BU"] - len(unverified)
    forbidden = {VStatus[s] for s in expected_docs["forbidden_requirement_status"]}
    statuses = Counter(r.vv.req_status[e.key] for a in ("BU", "SRS", "SDS", "SDD") for e in r.graph.elements(a))
    assert sum(statuses.values()) == sum(expected_docs["elements"][a] for a in ("BU", "SRS", "SDS", "SDD"))
    assert not forbidden & set(statuses)
    # résultat immuable
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.issues = ()
    with pytest.raises(TypeError):
        r.coverage["x"] = None
    # documents : lus en lecture seule, jamais après la capture, jamais modifiés
    docs = {guard._norm(p.resolve_path(d)) for d in p.documents}
    doc_opens = [(ph, path, mode) for ph, path, mode in log if path in docs]
    assert {path for _, path, _ in doc_opens} == docs
    assert all(ph < 85 and not WRITE_MODES & set(mode) for ph, _, mode in doc_opens)
    assert sha256_tree(DOCS, "*") == before


def test_TI_REQTRACK_0050_a_cancel_at_half(docs_copy):
    cancel = threading.Event()
    seen = []

    def progress(pct, msg):
        seen.append(pct)
        if pct >= 50:
            cancel.set()
    with pytest.raises(AnalysisCancelled):
        analyse(load_project(docs_copy), progress=progress, cancel=cancel, use_cache=False)
    assert max(seen) < 85
