"""Vue d'ensemble d'un projet analysé (SDD_REQTRACK_FR_0600_a).

Fonctions pures du résultat d'analyse, sans dépendance à tkinter : données du tableau de bord,
disposition en couches du graphe des documents et image SVG de ce graphe. L'IHM et les rapports
les partagent.
"""
from __future__ import annotations

import html
import math
from dataclasses import dataclass, field
from datetime import datetime

from ..i18n import tr
from .library import find_type
from .model import Derivation
from .vv import VStatus

# Palette d'état (fixe) : chaque couleur est toujours accompagnée d'un libellé.
STATUS_COLORS = {"ok": "#0aac23", "warn": "#fbb315", "serious": "#f18a59", "ko": "#dc3c3d", "none": "#c2c2c2"}
# Teintes de fond des nœuds du graphe (mêmes états, en clair, pour un texte lisible).
NODE_FILLS = {"ok": "#c8e6c9", "warn": "#fff3c4", "ko": "#ffcdd2", "none": "#eeeeee", "error": "#ffcdd2"}
SERIES_COLOR = "#257de0"
INK, INK_SECONDARY, HAIRLINE, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
VSTATUS_ORDER = (VStatus.VERIFIED, VStatus.FAILED, VStatus.NOT_RUN, VStatus.NOT_TESTED, VStatus.NOT_APPLICABLE)
VSTATUS_COLORS = {VStatus.VERIFIED: STATUS_COLORS["ok"], VStatus.FAILED: STATUS_COLORS["ko"],
                  VStatus.NOT_RUN: STATUS_COLORS["warn"], VStatus.NOT_TESTED: STATUS_COLORS["serious"],
                  VStatus.NOT_APPLICABLE: STATUS_COLORS["none"]}
MODIFIER_KIND = "modifie"

NODE_W, NODE_H = 168, 62
GAP_X, GAP_Y, MARGIN = 44, 74, 24


# --------------------------------------------------------------------------- tableau de bord
@dataclass(frozen=True)
class LinkStat:
    label: str
    downstream: str
    upstream: str
    kind: str
    covered: int
    total: int
    combined: bool = False      # couverture d'un groupe de liens (même amont, même nature), ensemble

    @property
    def percent(self) -> float:
        return 100.0 if self.total == 0 else round(100.0 * self.covered / self.total, 1)


@dataclass(frozen=True)
class DocVV:
    alias: str
    counts: dict            # VStatus → nombre d'exigences
    total: int


@dataclass(frozen=True)
class ModifierStat:
    alias: str
    target: str
    blocks: int
    completed: int
    total: int


@dataclass(frozen=True)
class RevisedDoc:
    alias: str
    revisions: int
    authors: tuple[str, ...]


@dataclass(frozen=True)
class ConformityStat:
    """Synthèse de conformité d'un document (SDD_REQTRACK_FR_0600_a)."""

    alias: str
    total: int
    compliant: int          # exigences convenues au niveau le plus conforme
    applicable: int         # exigences dont le niveau convenu n'est pas « non applicable »
    gaps: int
    missing: int            # exigences sans accord
    rate: float | None      # taux de conformité (%)
    best: str = "C"         # niveau le plus conforme de l'échelle


@dataclass(frozen=True)
class Dashboard:
    project: str
    version: str
    documents: int
    elements: int
    links: tuple[LinkStat, ...]
    vv: tuple[DocVV, ...]
    modifiers: tuple[ModifierStat, ...]
    issues: dict            # sévérité → nombre
    derived_justified: int
    derived_unjustified: int
    revised: tuple[RevisedDoc, ...]
    doc_errors: tuple[str, ...]
    started: datetime | None
    duration: float
    conformity: tuple[ConformityStat, ...] = ()
    view: str = ""          # vue filtrée du résultat ("" : tout le projet)

    @property
    def coverage_percent(self) -> float | None:
        """Couverture globale : éléments amont couverts sur l'ensemble des groupes de liens (un
        groupe de plusieurs documents aval compte par sa couverture combinée)."""
        grouped = {(l.upstream, l.kind) for l in self.links if l.combined}
        rows = [l for l in self.links if l.combined or (l.upstream, l.kind) not in grouped]
        total = sum(l.total for l in rows)
        return None if not rows else 100.0 if total == 0 else round(
            100.0 * sum(l.covered for l in rows) / total, 1)

    @property
    def verified_percent(self) -> float | None:
        total = sum(d.total for d in self.vv)
        if not total:
            return None
        return round(100.0 * sum(d.counts.get(VStatus.VERIFIED, 0) for d in self.vv) / total, 1)


def element_count(result) -> int:
    """Éléments des documents (blocs des documents modificateurs exclus)."""
    return sum(len(result.graph.elements(alias)) for alias in result.graph.doc_order)


def modifier_stats(result) -> list[ModifierStat]:
    g = result.graph
    out = []
    for alias, target in g.modifier_targets.items():
        targets = g.elements(target)
        done = sum(1 for e in targets if any(m.doc == alias for m in g.modifications.get(e.key, [])))
        out.append(ModifierStat(alias, target, len(g.modifier_elements(alias)), done, len(targets)))
    return out


def dashboard_data(result) -> Dashboard:
    """Synthèse du résultat d'analyse affichée par le tableau de bord."""
    project, g, vv = result.project, result.graph, result.vv
    links = []
    for group, combined in g.coverage_groups():
        for link in group:
            cov = result.coverage.get(link.label) or g.coverage(link)
            links.append(LinkStat(link.label, link.downstream, link.upstream, link.kind, cov.covered, cov.total))
        if len(group) > 1:
            link = combined.link
            links.append(LinkStat(link.label, link.downstream, link.upstream, link.kind, combined.covered,
                                  combined.total, combined=True))
    links = tuple(links)
    docs_vv = []
    for alias in g.doc_order:
        if g.role(alias) != "exigence" or g.is_modifier(alias):
            continue
        elements = g.elements(alias)
        counts = {s: 0 for s in VSTATUS_ORDER}
        for e in elements:
            status = vv.req_status.get(e.key)
            if status is not None:
                counts[status] = counts.get(status, 0) + 1
        docs_vv.append(DocVV(alias, counts, len(elements)))
    justified = unjustified = 0
    for counts in g.derivation_counts.values():
        justified += counts.get(Derivation.DERIVED_JUSTIFIED, 0)
        unjustified += counts.get(Derivation.DERIVED_UNJUSTIFIED, 0) + counts.get(Derivation.DERIVED_UNDECLARED, 0)
    revised = tuple(RevisedDoc(s.alias, s.revisions, tuple(s.revision_authors))
                    for s in result.doc_stats if s.revisions)
    return Dashboard(
        project=project.name, version=project.version, documents=len(project.documents),
        elements=element_count(result), links=links, vv=tuple(docs_vv),
        modifiers=tuple(modifier_stats(result)),
        issues={sev: result.count(sev) for sev in ("error", "warning", "info")},
        derived_justified=justified, derived_unjustified=unjustified, revised=revised,
        doc_errors=tuple(sorted(result.doc_errors)), started=result.started, duration=result.duration,
        view=result.view.name if result.view is not None else "",
        conformity=tuple(ConformityStat(alias, r.summary.total, r.summary.compliant, r.summary.applicable,
                                        r.summary.gaps, r.summary.missing, r.summary.rate,
                                        r.summary.levels[0] if r.summary.levels else "")
                         for alias, r in (getattr(result, "conformity", None) or {}).items()))


# --------------------------------------------------------------------------- graphe des documents
@dataclass
class GraphNode:
    alias: str
    doc_type: str
    role: str
    level: int
    x: float = 0.0
    y: float = 0.0
    width: float = NODE_W
    height: float = NODE_H
    elements: int | None = None
    coverage: float | None = None     # couverture du document par ses documents aval (%)
    modifies: str | None = None
    error: bool = False

    @property
    def center(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2

    @property
    def state(self) -> str:
        if self.error:
            return "error"
        if self.coverage is None:
            return "none"
        return "ok" if self.coverage >= 100 else "warn" if self.coverage >= 80 else "ko"

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x <= self.x + self.width and self.y <= y <= self.y + self.height

    def lines(self) -> list[str]:
        """Trois lignes de texte : alias, type, éléments et couverture."""
        third = []
        if self.elements is not None:
            third.append(tr("overview.node_elements", n=self.elements))
        if self.coverage is not None:
            third.append(f"{self.coverage:.0f} %")
        elif self.modifies:
            third.append(tr("overview.node_modifies", target=self.modifies))
        return [self.alias, self.doc_type, " · ".join(third)]


@dataclass
class GraphEdge:
    downstream: str
    upstream: str
    kind: str
    covered: int | None = None
    total: int | None = None
    dashed: bool = False
    link: str = ""                    # libellé du lien du projet (vide pour un modificateur)

    @property
    def percent(self) -> float | None:
        if self.total is None or self.covered is None:
            return None
        return 100.0 if self.total == 0 else round(100.0 * self.covered / self.total, 1)

    @property
    def label(self) -> str:
        pct = self.percent
        return self.kind if pct is None else f"{self.kind} · {pct:.0f} %"


@dataclass
class GraphLayout:
    nodes: dict[str, GraphNode] = field(default_factory=dict)
    edges: list[GraphEdge] = field(default_factory=list)
    width: float = 0.0
    height: float = 0.0

    def node_at(self, x: float, y: float) -> str | None:
        return next((a for a, n in self.nodes.items() if n.contains(x, y)), None)

    def edge_at(self, x: float, y: float, tolerance: float = 6.0) -> GraphEdge | None:
        """Arête la plus proche du point, à moins de ``tolerance`` pixels."""
        best, best_d = None, tolerance
        for edge in self.edges:
            x1, y1, x2, y2 = edge_points(self, edge)
            d = _segment_distance(x, y, x1, y1, x2, y2)
            if d <= best_d:
                best, best_d = edge, d
        return best


def _segment_distance(px, py, x1, y1, x2, y2) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == dy == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def border_point(node: GraphNode, tx: float, ty: float) -> tuple[float, float]:
    """Intersection du segment centre → (tx, ty) avec le bord du nœud."""
    cx, cy = node.center
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    scale = min((node.width / 2) / abs(dx) if dx else math.inf, (node.height / 2) / abs(dy) if dy else math.inf)
    return cx + dx * scale, cy + dy * scale


def edge_points(layout: GraphLayout, edge: GraphEdge) -> tuple[float, float, float, float]:
    """Segment de l'arête, du bord du nœud aval au bord du nœud amont."""
    down, up = layout.nodes[edge.downstream], layout.nodes[edge.upstream]
    (dx, dy), (ux, uy) = down.center, up.center
    x1, y1 = border_point(down, ux, uy)
    x2, y2 = border_point(up, dx, dy)
    return x1, y1, x2, y2


def _levels(aliases: list[str], ups: dict[str, list[str]]) -> dict[str, int]:
    """Niveau par plus long chemin depuis les documents sans amont ; un cycle est rompu à
    l'arête qui revient sur un document en cours de visite."""
    memo: dict[str, int] = {}

    def level(alias: str, visiting: frozenset) -> int:
        if alias in memo:
            return memo[alias]
        parents = [u for u in ups.get(alias, []) if u not in visiting]
        value = 1 + max(level(u, visiting | {alias}) for u in parents) if parents else 0
        memo[alias] = value
        return value

    return {a: level(a, frozenset()) for a in aliases}


def _order_layers(layers: list[list[str]], ups: dict[str, list[str]], downs: dict[str, list[str]]) -> None:
    """Ordre de chaque couche par barycentre : une passe descendante (amonts), une montante (avals)."""
    def sweep(indices, neighbours):
        for i in indices:
            pos = {a: j for layer in layers for j, a in enumerate(layer)}
            current = {a: j for j, a in enumerate(layers[i])}

            def key(alias):
                around = [pos[n] for n in neighbours.get(alias, []) if n in pos and n not in current]
                return (sum(around) / len(around) if around else current[alias], current[alias])

            layers[i].sort(key=key)

    sweep(range(1, len(layers)), ups)
    sweep(range(len(layers) - 2, -1, -1), downs)


def graph_layout(project, result=None, positions: dict | None = None) -> GraphLayout:
    """Disposition en couches des documents : amont en haut, aval en dessous ; un document
    modificateur un niveau sous le document qu'il modifie. ``positions`` (alias → (x, y))
    remplace la position calculée des nœuds déplacés par l'utilisateur."""
    aliases = [d.alias for d in project.documents]
    known = set(aliases)
    ups: dict[str, list[str]] = {}
    downs: dict[str, list[str]] = {}
    edges: list[GraphEdge] = []
    coverage = dict(result.coverage) if result is not None else {}
    for link in project.links:
        if link.downstream not in known or link.upstream not in known:
            continue
        ups.setdefault(link.downstream, []).append(link.upstream)
        downs.setdefault(link.upstream, []).append(link.downstream)
        cov = coverage.get(link.label)
        edges.append(GraphEdge(link.downstream, link.upstream, link.kind,
                               cov.covered if cov else None, cov.total if cov else None, link=link.label))
    stats = {m.alias: m for m in modifier_stats(result)} if result is not None else {}
    for doc in project.documents:
        if doc.modifies and doc.modifies in known and doc.modifies != doc.alias:
            ups.setdefault(doc.alias, []).append(doc.modifies)
            downs.setdefault(doc.modifies, []).append(doc.alias)
            m = stats.get(doc.alias)
            edges.append(GraphEdge(doc.alias, doc.modifies, MODIFIER_KIND, m.completed if m else None,
                                   m.total if m else None, dashed=True))
    levels = _levels(aliases, ups)
    layers: list[list[str]] = [[] for _ in range(max(levels.values(), default=-1) + 1)]
    for alias in aliases:
        layers[levels[alias]].append(alias)
    _order_layers(layers, ups, downs)

    out = GraphLayout(edges=edges)
    widest = max((len(layer) for layer in layers), default=0)
    full = widest * NODE_W + max(widest - 1, 0) * GAP_X
    for depth, layer in enumerate(layers):
        span = len(layer) * NODE_W + max(len(layer) - 1, 0) * GAP_X
        x0 = MARGIN + (full - span) / 2
        for i, alias in enumerate(layer):
            doc = project.document(alias)
            dt = find_type(project, doc.type)
            node = GraphNode(alias, doc.type, dt.role if dt else "", depth,
                             x0 + i * (NODE_W + GAP_X), MARGIN + depth * (NODE_H + GAP_Y), modifies=doc.modifies)
            if result is not None:
                g = result.graph
                node.elements = len(g.document_elements(alias))
                cov = g.doc_coverage(alias)
                node.coverage = cov.percent if cov is not None else None
                node.error = alias in result.doc_errors
            if positions and alias in positions:
                node.x, node.y = (float(v) for v in positions[alias])
            out.nodes[alias] = node
    out.width = max((n.x + n.width for n in out.nodes.values()), default=0) + MARGIN
    out.height = max((n.y + n.height for n in out.nodes.values()), default=0) + MARGIN
    return out


def _attr(value) -> str:
    return html.escape(str(value), quote=True)


def graph_svg(layout: GraphLayout, title: str = "") -> str:
    """Image SVG autonome du graphe (aucune ressource externe, textes échappés)."""
    w, h = max(layout.width, 1), max(layout.height, 1)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" '
           f'height="{h:.0f}" role="img" aria-label="{_attr(title or tr("overview.graph_title"))}" '
           'font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
           f'<title>{_attr(title or tr("overview.graph_title"))}</title>',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" '
           f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK_SECONDARY}"/></marker></defs>']
    for edge in layout.edges:
        x1, y1, x2, y2 = edge_points(layout, edge)
        dash = ' stroke-dasharray="6 4"' if edge.dashed else ""
        out.append(f'<g class="edge"><title>{_attr(edge.downstream)} → {_attr(edge.upstream)} : {_attr(edge.label)}</title>'
                   f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{INK_SECONDARY}" '
                   f'stroke-width="1.5"{dash} marker-end="url(#arrow)"/>')
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        out.append(f'<text x="{mx + 4:.1f}" y="{my:.1f}" font-size="11" fill="{INK_SECONDARY}" '
                   f'paint-order="stroke" stroke="#ffffff" stroke-width="3">{_attr(edge.label)}</text></g>')
    for node in layout.nodes.values():
        fill = NODE_FILLS.get(node.state, NODE_FILLS["none"])
        dash = ' stroke-dasharray="5 3"' if node.modifies else ""
        out.append(f'<g class="node"><title>{_attr(" — ".join(l for l in node.lines() if l))}</title>'
                   f'<rect x="{node.x:.1f}" y="{node.y:.1f}" width="{node.width:.0f}" height="{node.height:.0f}" '
                   f'rx="6" fill="{fill}" stroke="{INK_SECONDARY}" stroke-width="1"{dash}/>')
        cx = node.x + node.width / 2
        for i, (text, size, weight, colour) in enumerate(zip(node.lines(), (14, 11, 11), ("bold", "normal", "normal"),
                                                              (INK, INK_SECONDARY, INK))):
            if text:
                out.append(f'<text x="{cx:.1f}" y="{node.y + 19 + i * 16:.1f}" text-anchor="middle" '
                           f'font-size="{size}" font-weight="{weight}" fill="{colour}">{_attr(text)}</text>')
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)
