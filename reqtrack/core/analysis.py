"""Orchestrateur d'analyse (SDD_REQTRACK_FR_0330_a).

validation → (cache | extraction → prétraitement → capture) par document → graphe →
vérifications → V&V → matrice de conformité → AnalysisResult. Les documents ne sont lus qu'en lecture ; aucun
composant postérieur à la capture n'accède aux fichiers sources.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Callable, Mapping

from .. import guard
from ..errors import AnalysisCancelled, ExtractionError, ProjectError, ReqtrackError
from ..extractors import extract
from ..i18n import tr
from ..log import logger
from .cache import CaptureCache
from .capture import capture_document
from .structure import authors
from .checks import CHECKS, CheckContext, Issue, run_checks
from .conformity import conformity_reports, load_project_agreements
from .graph import LinkCoverage, TraceGraph
from .library import document_type
from .model import Element, Heading, Location, Project
from .richtext import ImageStore
from .project_io import validate_project
from .vv import VVResult, analyse_vv

Progress = Callable[[float, str], None]


@dataclass(frozen=True)
class DocStat:
    alias: str
    elements: int
    duration: float
    from_cache: bool
    error: str = ""
    revisions: int = 0                          # révisions non acceptées du document
    revision_authors: tuple[str, ...] = ()


@dataclass(frozen=True)
class AnalysisResult:
    project: Project
    elements_by_doc: Mapping[str, list[Element]]
    graph: TraceGraph
    coverage: Mapping[str, LinkCoverage]
    issues: tuple[Issue, ...]
    vv: VVResult
    doc_errors: Mapping[str, str]
    doc_stats: tuple[DocStat, ...] = ()
    started: datetime = field(default_factory=datetime.now)
    duration: float = 0.0
    # titres de chaque document (positions des éléments) et images des éléments (SDD_REQTRACK_FR_0700_a)
    doc_headings: Mapping[str, tuple[Heading, ...]] = field(default_factory=dict)
    images: ImageStore = field(default_factory=ImageStore)
    # matrice de conformité de chaque document concerné (SDD_REQTRACK_FR_0750_a) : alias → ConformityReport
    conformity: Mapping[str, object] = field(default_factory=dict)
    # vue filtrée appliquée (SDD_REQTRACK_FR_0860_a) et résultat complet dont celui-ci est la projection
    view: object = None
    base: "AnalysisResult | None" = field(default=None, compare=False, repr=False)

    def count(self, severity: str) -> int:
        return sum(1 for i in self.issues if i.severity == severity)

    def max_severity_reached(self, threshold: str) -> bool:
        """Vrai si une anomalie de sévérité au moins égale au seuil existe."""
        order = {"error": 0, "warning": 1, "info": 2}
        if threshold not in order:
            return False
        return any(order.get(i.severity, 9) <= order[threshold] for i in self.issues)


def _report(progress: Progress | None, pct: float, msg: str) -> None:
    if progress is not None:
        progress(round(pct, 1), msg)


def _check_cancel(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise AnalysisCancelled(tr("analysis.cancelled"))


def analyse(project: Project, progress: Progress | None = None,
            cancel: threading.Event | None = None, use_cache: bool = True) -> AnalysisResult:
    started = datetime.now()
    t0 = time.perf_counter()
    _report(progress, 0, tr("analysis.validate"))
    if project.conformity is not None and project.agreements is None:
        load_project_agreements(project)
    errors = [i for i in validate_project(project, CHECKS.keys()) if i.severity == "error"]
    if errors:
        raise ProjectError("; ".join(str(e) for e in errors))
    guard.protect_project(project)
    cache = CaptureCache(Path(project.base_dir) / str(project.setting("cache_dir")))
    elements_by_doc: dict[str, list[Element]] = {}
    doc_headings: dict[str, tuple[Heading, ...]] = {}
    image_data: dict[str, bytes] = {}
    doc_errors: dict[str, str] = {}
    stats: list[DocStat] = []
    extra_issues: list[Issue] = []
    n = max(len(project.documents), 1)
    for i, doc in enumerate(project.documents):
        _check_cancel(cancel)
        _report(progress, 5 + 75 * i / n, tr("analysis.document", alias=doc.alias))
        d0 = time.perf_counter()
        dt = document_type(project, doc, f"documents[{i}]")
        path = project.resolve_path(doc)
        from_cache = False
        info: dict = {}
        headings: tuple[Heading, ...] = ()
        try:
            if not path.is_file():
                raise ExtractionError(tr("ext.missing"), str(path))
            key = cache.key(path, dt) if use_cache else None
            entry = cache.load(doc.alias, key) if key else None
            if entry is not None:
                elements, info = entry
                headings = tuple(info.get("headings") or ())
                from_cache = True
            else:
                source = extract(path, dt.extractor_options, dt.extractor)
                for warning in source.warnings:
                    extra_issues.append(Issue("info", "extraction_warning", doc.alias, "", warning))
                captured = capture_document(source, doc.alias, dt)
                elements, headings = captured.elements, captured.headings
                image_data.update(captured.image_data)
                if source.revisions:
                    info = {"revisions": len(source.revisions), "revision_authors": authors(source.revisions)}
                if key:
                    try:
                        cache.put(doc.alias, key, elements, info, headings, captured.image_data)
                    except (OSError, ReqtrackError) as exc:
                        logger.warning("cache non écrit pour %s : %s", doc.alias, exc)
            if info.get("revisions"):
                version = str((dt.extractor_options or {}).get("revisions") or "final")
                extra_issues.append(Issue("info", "doc_revisions", doc.alias, "", tr(
                    "issue.doc_revisions", count=info["revisions"],
                    authors=", ".join(info.get("revision_authors") or []) or "?",
                    version=tr(f"revisions.{version}"))))
        except ReqtrackError as exc:
            logger.exception("document %s non analysé", doc.alias)
            elements = []
            doc_errors[doc.alias] = str(exc)
            extra_issues.append(Issue("error", "document_error", doc.alias, "",
                                      tr("issue.document_error", error=exc), Location()))
        elements_by_doc[doc.alias] = elements
        doc_headings[doc.alias] = headings
        duration = time.perf_counter() - d0
        stats.append(DocStat(doc.alias, len(elements), duration, from_cache, doc_errors.get(doc.alias, ""),
                             int(info.get("revisions") or 0), tuple(info.get("revision_authors") or ())))
        logger.info("document %s : %d éléments en %.3f s%s", doc.alias, len(elements), duration,
                    " (cache)" if from_cache else "")
    _check_cancel(cancel)
    _report(progress, 85, tr("analysis.graph"))
    graph = TraceGraph(project, elements_by_doc)
    _check_cancel(cancel)
    _report(progress, 90, tr("analysis.checks"))
    vv = analyse_vv(graph, bool(project.setting("propagate_status")))
    conformity, conformity_issues = conformity_reports(project, graph, vv)
    issues = run_checks(CheckContext(graph, vv)) + extra_issues + conformity_issues
    order = graph.doc_order
    issues.sort(key=lambda x: x.sort_key(order))
    _check_cancel(cancel)
    _report(progress, 95, tr("analysis.vv"))
    result = AnalysisResult(
        project=project,
        elements_by_doc=MappingProxyType(elements_by_doc),
        graph=graph,
        coverage=MappingProxyType(graph.all_coverage()),
        issues=tuple(issues),
        vv=vv,
        doc_errors=MappingProxyType(doc_errors),
        doc_stats=tuple(stats),
        started=started,
        duration=time.perf_counter() - t0,
        doc_headings=MappingProxyType(doc_headings),
        images=ImageStore(image_data, cache.image_dir if use_cache else None),
        conformity=MappingProxyType(conformity),
    )
    logger.info("analyse terminée en %.3f s : %d anomalies (%d erreurs)", result.duration,
                len(result.issues), result.count("error"))
    _report(progress, 100, tr("analysis.done"))
    return result
