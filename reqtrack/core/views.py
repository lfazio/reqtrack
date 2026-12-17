"""Vues filtrées d'un projet analysé (SDD_REQTRACK_FR_0860_a).

Une vue restreint le résultat d'une analyse à un périmètre :

* les éléments des documents filtrés qui satisfont ses conditions (graines) ; un élément dérivé d'un
  document aval de ces documents est aussi une graine s'il porte lui-même l'attribut et une valeur
  qui correspond ;
* les éléments aval qui citent une graine, récursivement (couverture, vérification, résultats) ;
* les éléments amont cités par une graine, récursivement (ses ancêtres seulement).

Les liens de la vue sont ceux de son cadre : liens dont le document aval est un document filtré ou
un document en aval de l'un d'eux. Les ancêtres sont ainsi un contexte : un lien qui les vérifie
par ailleurs (plan d'acceptation d'un besoin) n'est pas de la vue, et ne les signale pas comme
non couverts.

Les conditions d'un même document se combinent en ET ; quand des conditions portent sur plusieurs
documents, le périmètre est l'intersection de leurs périmètres. Le résultat projeté est recalculé
(graphe, couverture, V&V, anomalies, conformité) sur des copies des éléments retenus, sans relire
les documents ; une référence vers un élément hors de la vue est écartée, le résultat complet reste
intact.
"""
from __future__ import annotations

import dataclasses
import re
from types import MappingProxyType

from ..errors import ProjectError
from ..i18n import tr
from .checks import CheckContext, run_checks
from .conformity import conformity_reports
from .graph import OBSOLETE, RESOLVED, TraceGraph
from .model import Derivation, Element, Reference, ViewSpec
from .vv import analyse_vv

# anomalies produites à la lecture des documents (et non par les vérifications) : reprises telles quelles
READING_CODES = ("document_error", "extraction_warning", "doc_revisions")


def find_view(project, name: str) -> ViewSpec:
    """Vue du projet de ce nom ; ProjectError si elle n'existe pas ou est inapplicable."""
    view = project.view(name)
    if view is None:
        raise ProjectError(tr("view.unknown", name=name, names=", ".join(v.name for v in project.views) or "—"))
    return view


def _compiled(project, view: ViewSpec) -> dict[str, list[tuple[str, re.Pattern]]]:
    """Conditions regroupées par document, expressions compilées ; ProjectError si la vue est
    inapplicable, c'est-à-dire signalée par ``view_issues`` (son nom excepté)."""
    from .project_io import view_issues
    problems = [p for p in view_issues(project, [view]) if not p.key_path.endswith(".name")]
    if problems:
        raise ProjectError(tr("view.invalid", name=view.name, error=problems[0].message))
    by_doc: dict[str, list[tuple[str, re.Pattern]]] = {}
    for cond in view.conditions:
        by_doc.setdefault(cond.document, []).append((cond.attribute, re.compile(cond.pattern)))
    return by_doc


def _matches(element: Element, conditions, include_missing: bool) -> bool:
    for attribute, regex in conditions:
        values = element.values(attribute)
        if not values:
            if not include_missing:
                return False
        elif not any(regex.search(v) for v in values):
            return False
    return True


def _downstream_documents(graph: TraceGraph, alias: str) -> list[str]:
    """Documents aval de ``alias``, récursivement, sans lui."""
    seen, stack = set(), [alias]
    while stack:
        for link in graph.downstreams.get(stack.pop(), []):
            if link.downstream not in seen and link.downstream != alias:
                seen.add(link.downstream)
                stack.append(link.downstream)
    return [a for a in graph.doc_order if a in seen]


def _closure(graph: TraceGraph, seeds: set[tuple]) -> set[tuple]:
    """Graines, leurs avals récursivement et leurs amonts récursivement."""
    scope = set(seeds)
    for edges in (graph.down_edges, graph.up_edges):
        side = "down" if edges is graph.down_edges else "up"
        seen, stack = set(seeds), list(seeds)
        while stack:
            for edge in edges.get(stack.pop(), []):
                key = getattr(edge, side).key
                if key not in seen:
                    seen.add(key)
                    stack.append(key)
        scope |= seen
    return scope


def view_scope(result, view: ViewSpec) -> set[tuple]:
    """Clés (document, identifiant) des éléments du périmètre de la vue, dans le résultat complet."""
    graph = result.graph
    perimeters = []
    for alias, conditions in _compiled(result.project, view).items():
        seeds = {e.key for e in graph.elements(alias) if _matches(e, conditions, view.include_missing)}
        for down in _downstream_documents(graph, alias):        # dérivés qui portent eux-mêmes l'attribut
            seeds |= {e.key for e in graph.elements(down)
                      if e.derivation not in (None, Derivation.TRACED) and _matches(e, conditions, False)}
        perimeters.append(_closure(graph, seeds))
    return set.intersection(*perimeters) if perimeters else set()


def frame_links(result, view: ViewSpec) -> list:
    """Liens du cadre de la vue : document aval filtré, ou en aval d'un document filtré."""
    graph = result.graph
    frame = set()
    for alias in _compiled(result.project, view):
        frame |= {alias, *_downstream_documents(graph, alias)}
    return [link for link in result.project.links if link.downstream in frame]


def _copy(element: Element, scope: set[tuple] | None) -> Element:
    """Copie neuve d'un élément pour le graphe de la vue ; une référence résolue (ou obsolète) vers un
    élément hors de la vue est écartée, une référence inconnue est gardée."""
    refs = []
    for r in element.references:
        if scope is not None and r.status in (RESOLVED, OBSOLETE) and \
                (r.resolved_doc, r.current if r.status == OBSOLETE else r.target) not in scope:
            continue
        refs.append(Reference(r.raw, r.target, r.rule, r.kind))
    return dataclasses.replace(element, references=refs, derivation=None, overlay={})


def project_view(result, view: ViewSpec):
    """Résultat d'analyse restreint au périmètre de ``view`` (``result`` : résultat complet)."""
    base = result.base if result.base is not None else result
    graph = base.graph
    scope = view_scope(base, view)
    project = dataclasses.replace(base.project, links=frame_links(base, view))     # copie : liens du cadre
    blocks = {m.key for key in scope for m in graph.modifications.get(key, [])}
    elements_by_doc: dict[str, list[Element]] = {}
    for alias, elements in base.elements_by_doc.items():
        if alias in graph.modifier_targets:            # blocs des modificateurs : ceux des éléments retenus
            elements_by_doc[alias] = [_copy(e, None) for e in elements if e.key in blocks]
        else:
            elements_by_doc[alias] = [_copy(e, scope) for e in elements if e.key in scope]
    view_graph = TraceGraph(project, elements_by_doc)
    vv = analyse_vv(view_graph, bool(project.setting("propagate_status")))
    conformity, conformity_issues = conformity_reports(project, view_graph, vv)
    issues = (run_checks(CheckContext(view_graph, vv))
              + [i for i in base.issues if i.code in READING_CODES]
              + [i for i in conformity_issues if i.code != "conformity_unknown"])   # accords hors de la vue
    issues.sort(key=lambda x: x.sort_key(view_graph.doc_order))
    return dataclasses.replace(
        base, project=project, elements_by_doc=MappingProxyType(elements_by_doc), graph=view_graph,
        coverage=MappingProxyType(view_graph.all_coverage()), issues=tuple(issues), vv=vv,
        conformity=MappingProxyType(conformity), view=view, base=base)


def apply_view(result, name: str = ""):
    """Résultat de la vue ``name`` du projet ; sans nom, le résultat complet."""
    base = result.base if result.base is not None else result
    if not name:
        return base
    return project_view(base, find_view(base.project, name))
