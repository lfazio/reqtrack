"""Vérification et validation (SDD_REQTRACK_FR_0270_a, 0280_a, 0290_a).

* verdict de chaque résultat (table de correspondance du type de rôle « résultat ») ;
* statut de chaque cas de test (résultat le plus récent, sinon le dernier) ;
* statut de vérification de chaque exigence, avec propagation optionnelle vers l'amont.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum

from ..i18n import tr
from .graph import TraceGraph
from .model import Element


class Verdict(str, Enum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    NOT_RUN = "NOT_RUN"
    NOT_APPLICABLE = "NOT_APPLICABLE"

    @property
    def label(self) -> str:
        return tr(f"verdict.{self.value}")


class VStatus(str, Enum):
    """Statut de vérification d'une exigence, par priorité décroissante."""

    FAILED = "FAILED"
    NOT_RUN = "NOT_RUN"
    VERIFIED = "VERIFIED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_TESTED = "NOT_TESTED"

    @property
    def priority(self) -> int:
        return _PRIORITY[self]

    @property
    def label(self) -> str:
        return tr(f"vstatus.{self.value}")


_PRIORITY = {VStatus.FAILED: 4, VStatus.NOT_RUN: 3, VStatus.VERIFIED: 2,
             VStatus.NOT_APPLICABLE: 1, VStatus.NOT_TESTED: 0}
_FROM_VERDICT = {Verdict.PASSED: VStatus.VERIFIED, Verdict.FAILED: VStatus.FAILED,
                 Verdict.NOT_RUN: VStatus.NOT_RUN, Verdict.NOT_APPLICABLE: VStatus.NOT_APPLICABLE}


def aggregate(statuses) -> VStatus:
    """Statut de priorité maximale ; NOT_TESTED si l'ensemble est vide."""
    best = VStatus.NOT_TESTED
    for s in statuses:
        if s.priority > best.priority:
            best = s
    return best


def parse_date(value: str) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        try:
            d = date.fromisoformat(value[:10])
            return datetime(d.year, d.month, d.day)
        except ValueError:
            return None


@dataclass
class VVResult:
    result_verdict: dict[tuple, Verdict] = field(default_factory=dict)
    test_status: dict[tuple, Verdict] = field(default_factory=dict)
    selected_result: dict[tuple, Element] = field(default_factory=dict)
    req_status: dict[tuple, VStatus] = field(default_factory=dict)
    tests_without_result: list[Element] = field(default_factory=list)

    def status(self, key: tuple) -> VStatus | Verdict | None:
        return self.req_status.get(key) or self.test_status.get(key) or self.result_verdict.get(key)


class VVAnalyzer:
    def __init__(self, graph: TraceGraph, propagate: bool = True) -> None:
        self.graph = graph
        self.project = graph.project
        self.propagate = propagate
        self.result = VVResult()

    # ------------------------------------------------------------------ résultats
    def verdict_of(self, element: Element) -> Verdict:
        dt = self.graph.doc_type(element.doc)
        if dt is None or not dt.verdict_attribute:
            return Verdict.NOT_RUN
        value = element.attr(dt.verdict_attribute).strip()
        for pattern, name in dt.verdict_map.items():
            try:
                if re.fullmatch(pattern, value, re.IGNORECASE):
                    return Verdict[name]
            except (re.error, KeyError):
                continue
        return Verdict.NOT_RUN

    def _order(self, element: Element) -> tuple[int, int]:
        order = self.graph.doc_order
        return (order.index(element.doc) if element.doc in order else len(order), element.start)

    def select_result(self, results: list[Element]) -> Element:
        """Résultat le plus récent (attribut de date), sinon le dernier dans l'ordre des documents."""
        dated = []
        for r in results:
            dt = self.graph.doc_type(r.doc)
            when = parse_date(r.attr(dt.date_attribute)) if dt and dt.date_attribute else None
            if when is not None:
                dated.append((when, self._order(r), r))
        if dated:
            return max(dated, key=lambda t: (t[0], t[1]))[2]
        return max(results, key=self._order)

    # ------------------------------------------------------------------ analyse
    def run(self) -> VVResult:
        g, res = self.graph, self.result
        for alias in g.doc_order:
            if g.role(alias) == "résultat":
                for e in g.document_elements(alias):           # blocs des modificateurs compris
                    res.result_verdict[e.key] = self.verdict_of(e)
        for alias in g.doc_order:
            if g.role(alias) != "test":
                continue
            for test in g.elements(alias):
                results = g.results(test.key)
                if not results:
                    res.test_status[test.key] = Verdict.NOT_RUN
                    res.tests_without_result.append(test)
                    continue
                chosen = self.select_result(results)
                res.selected_result[test.key] = chosen
                res.test_status[test.key] = res.result_verdict.get(chosen.key, Verdict.NOT_RUN)
        memo: dict[tuple, VStatus] = {}
        for alias in g.doc_order:
            if g.role(alias) == "exigence":
                for req in g.elements(alias):
                    res.req_status[req.key] = self._req_status(req, memo, set())
        return res

    def _req_status(self, req: Element, memo: dict, visiting: set) -> VStatus:
        if req.key in memo:
            return memo[req.key]
        if req.key in visiting:
            return VStatus.NOT_TESTED
        visiting.add(req.key)
        statuses = [_FROM_VERDICT[self.result.test_status.get(t.key, Verdict.NOT_RUN)]
                    for t in self.graph.children(req.key, "vérifie")]
        if self.propagate:
            statuses += [self._req_status(child, memo, visiting)
                         for child in self.graph.children(req.key, "couvre")
                         if self.graph.role(child.doc) == "exigence"]
        visiting.discard(req.key)
        status = aggregate(statuses)
        memo[req.key] = status
        return status


def analyse_vv(graph: TraceGraph, propagate: bool = True) -> VVResult:
    return VVAnalyzer(graph, propagate).run()
