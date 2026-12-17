"""Graphe de traçabilité (SDD_REQTRACK_FR_0220_a, 0230_a, 0240_a, 0540_a).

* index des éléments par document, doublons, graphe des documents et cycles ;
* résolution des références selon la nature des liens (résolue, obsolète, inconnue) ;
* couverture par lien, par groupe de liens (même amont, même nature) et par document, éléments
  dérivés ;
* classification de dérivation de chaque élément.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .model import Derivation, Element, Link, Project, Reference

RESOLVED = "resolved"
OBSOLETE = "obsolete"
UNKNOWN = "unknown"
UNLINKED = "unlinked"          # nature de référence sans lien amont correspondant


@dataclass
class Edge:
    """Arête élément aval → élément amont."""

    down: Element
    up: Element
    kind: str
    reference: Reference


@dataclass
class LinkCoverage:
    link: Link
    total: int
    covered: int
    uncovered: list[Element] = field(default_factory=list)
    covered_elements: list[Element] = field(default_factory=list)

    @property
    def ratio(self) -> float:
        return 1.0 if self.total == 0 else self.covered / self.total

    @property
    def percent(self) -> float:
        return round(100.0 * self.ratio, 1)


def link_groups(links) -> list[list[Link]]:
    """Liens regroupés par document amont et nature, dans l'ordre de leur première apparition
    (SDD_REQTRACK_FR_0240_a) : les documents aval d'un groupe couvrent ensemble le document amont.
    Un lien déclaré plusieurs fois ne compte qu'une fois dans son groupe."""
    groups: dict[tuple[str, str], dict[str, Link]] = {}
    for link in links:
        groups.setdefault((link.upstream, link.kind), {}).setdefault(link.downstream, link)
    return [list(group.values()) for group in groups.values()]


class TraceGraph:
    def __init__(self, project: Project, elements_by_doc: dict[str, list[Element]]) -> None:
        self.project = project
        self.elements_by_doc = elements_by_doc
        self.doc_order = [d.alias for d in project.documents]
        self.index: dict[str, dict[str, Element]] = {}
        self.duplicates: dict[str, list[str]] = {}
        self.upstreams: dict[str, list[Link]] = defaultdict(list)
        self.downstreams: dict[str, list[Link]] = defaultdict(list)
        self.up_edges: dict[tuple, list[Edge]] = defaultdict(list)     # élément → ses amonts
        self.down_edges: dict[tuple, list[Edge]] = defaultdict(list)   # élément → ses avals
        self.derivation_counts: dict[str, Counter] = {}
        # Documents modificateurs : alias → document modifié ; leurs blocs ne sont pas des éléments
        # du graphe mais complètent l'élément de même identifiant du document modifié.
        self.modifier_targets: dict[str, str] = {d.alias: d.modifies for d in project.documents if d.modifies}
        self.modifier_index: dict[str, dict[str, Element]] = {}
        self.modifications: dict[tuple, list[Element]] = defaultdict(list)    # élément modifié → blocs
        self.modification_status: dict[tuple, tuple[str, str | None]] = {}    # bloc → (statut, id visé)
        self._build_index()
        for link in project.links:
            self.upstreams[link.downstream].append(link)
            self.downstreams[link.upstream].append(link)
        self.cycles = self.find_cycles()
        self.resolve()
        self.apply_modifiers()
        self.classify_derivation()

    # ------------------------------------------------------------------ index
    def _build_index(self) -> None:
        for alias, elements in self.elements_by_doc.items():
            idx: dict[str, Element] = {}
            dups: list[str] = []
            for e in elements:
                if e.id in idx:
                    if e.id not in dups:
                        dups.append(e.id)
                    continue
                idx[e.id] = e
            if alias in self.modifier_targets:
                self.modifier_index[alias] = idx
            else:
                self.index[alias] = idx
            if dups:
                self.duplicates[alias] = dups

    def element(self, key: tuple[str, str]) -> Element | None:
        return self.index.get(key[0], {}).get(key[1])

    def elements(self, alias: str | None = None) -> list[Element]:
        """Éléments uniques d'un document (ou de tous, dans l'ordre des documents)."""
        if alias is not None:
            return list(self.index.get(alias, {}).values())
        return [e for a in self.doc_order for e in self.index.get(a, {}).values()]

    def is_modifier(self, alias: str) -> bool:
        return alias in self.modifier_targets

    def modifier_elements(self, alias: str | None = None) -> list[Element]:
        """Blocs uniques d'un document modificateur (ou de tous, dans l'ordre des documents)."""
        if alias is not None:
            return list(self.modifier_index.get(alias, {}).values())
        return [e for a in self.doc_order for e in self.modifier_index.get(a, {}).values()]

    def document_elements(self, alias: str) -> list[Element]:
        """Éléments d'un document, ou blocs s'il s'agit d'un document modificateur."""
        return self.modifier_elements(alias) if self.is_modifier(alias) else self.elements(alias)

    def results(self, key: tuple) -> list[Element]:
        """Résultats d'un cas de test : éléments aval de nature ``résultat`` et blocs des documents
        modificateurs de rôle ``résultat`` qui le complètent."""
        return self.children(key, "résultat") + [m for m in self.modifications.get(key, [])
                                                  if self.role(m.doc) == "résultat"]

    def has_result_source(self, alias: str) -> bool:
        """Vrai si un lien ``résultat`` ou un document modificateur de rôle ``résultat`` vise ``alias``."""
        return (any(l.kind == "résultat" for l in self.downstreams.get(alias, []))
                or any(t == alias and self.role(m) == "résultat" for m, t in self.modifier_targets.items()))

    def role(self, alias: str) -> str | None:
        dt = self.doc_type(alias)
        return dt.role if dt else None

    def doc_type(self, alias: str):
        """Type concret du document (type générique instancié avec ses paramètres)."""
        types = self.__dict__.get("_doc_types")
        if types is None:
            from .library import document_types
            types = self.__dict__["_doc_types"] = document_types(self.project)
        return types.get(alias)

    # ------------------------------------------------------------------ cycles
    def find_cycles(self) -> list[list[str]]:
        """Cycles du graphe des documents (arcs aval → amont), parcours à trois couleurs."""
        WHITE, GREY, BLACK = 0, 1, 2
        color = defaultdict(int)
        stack: list[str] = []
        cycles: list[list[str]] = []
        seen: set[frozenset] = set()

        def visit(node: str) -> None:
            color[node] = GREY
            stack.append(node)
            for link in self.upstreams.get(node, []):
                nxt = link.upstream
                if color[nxt] == GREY:
                    cycle = stack[stack.index(nxt):] + [nxt]
                    sig = frozenset(cycle)
                    if sig not in seen:
                        seen.add(sig)
                        cycles.append(cycle)
                elif color[nxt] == WHITE:
                    visit(nxt)
            stack.pop()
            color[node] = BLACK

        nodes = list(dict.fromkeys(self.doc_order + [l.downstream for l in self.project.links]
                                   + [l.upstream for l in self.project.links]))
        for node in nodes:
            if color[node] == WHITE:
                visit(node)
        return cycles

    # ------------------------------------------------------------------ résolution
    def revision_base(self, alias: str, ident: str) -> str | None:
        dt = self.doc_type(alias)
        if dt is None or dt.revision is None:
            return None
        m = dt.revision.compile().fullmatch(ident)
        return m.group("base") if m else None

    def _revision_index(self, alias: str) -> dict[str, Element]:
        cache = getattr(self, "_rev_cache", None)
        if cache is None:
            cache = self._rev_cache = {}
        if alias not in cache:
            idx: dict[str, Element] = {}
            for e in self.index.get(alias, {}).values():
                base = self.revision_base(alias, e.id)
                if base is not None:
                    idx[base] = e
            cache[alias] = idx
        return cache[alias]

    def _add_edge(self, down: Element, up: Element, ref: Reference) -> None:
        edge = Edge(down, up, ref.kind, ref)
        self.up_edges[down.key].append(edge)
        self.down_edges[up.key].append(edge)

    def resolve(self) -> None:
        for alias, elements in self.elements_by_doc.items():
            links = self.upstreams.get(alias, [])
            for element in elements:
                if self.index.get(alias, {}).get(element.id) is not element:
                    continue  # doublon : seul le premier élément est relié
                for ref in element.references:
                    candidates = [l for l in links if l.kind == ref.kind]
                    if not candidates:
                        ref.status = UNLINKED
                        continue
                    found = False
                    for link in candidates:
                        target = self.index.get(link.upstream, {}).get(ref.target)
                        if target is not None:
                            ref.status, ref.resolved_doc, ref.current = RESOLVED, link.upstream, None
                            self._add_edge(element, target, ref)
                            found = True
                            break
                    if found:
                        continue
                    for link in candidates:
                        base = self.revision_base(link.upstream, ref.target)
                        current = self._revision_index(link.upstream).get(base) if base else None
                        if current is not None:
                            ref.status, ref.resolved_doc, ref.current = OBSOLETE, link.upstream, current.id
                            self._add_edge(element, current, ref)
                            found = True
                            break
                    if not found:
                        ref.status = UNKNOWN

    # ------------------------------------------------------------------ modificateurs
    def apply_modifiers(self) -> None:
        """Applique les documents modificateurs dans l'ordre de déclaration : chaque bloc complète
        l'élément de même identifiant du document modifié (indice courant si l'identifiant cite un
        indice antérieur) ; ses attributs masquent ceux de même nom, le dernier bloc l'emporte."""
        self.modifications.clear()
        self.modification_status.clear()
        for target_alias in set(self.modifier_targets.values()):
            for e in self.elements(target_alias):
                e.overlay = {}
        for alias in self.doc_order:
            target_alias = self.modifier_targets.get(alias)
            if target_alias is None:
                continue
            targets = self.index.get(target_alias, {})
            for m in self.modifier_index.get(alias, {}).values():
                target, status = targets.get(m.id), RESOLVED
                if target is None:
                    base = self.revision_base(target_alias, m.id)
                    target = self._revision_index(target_alias).get(base) if base else None
                    status = OBSOLETE if target is not None else UNKNOWN
                self.modification_status[m.key] = (status, target.id if target is not None else None)
                if target is not None:
                    target.overlay.update({k: list(v) for k, v in m.attributes.items()})
                    self.modifications[target.key].append(m)

    # ------------------------------------------------------------------ couverture
    def _coverage(self, link: Link, alias: str, sources: set[tuple[str, str]]) -> LinkCoverage:
        """Éléments de ``alias`` couverts par au moins une arête issue d'un couple (document aval,
        nature) de ``sources``."""
        covered, uncovered = [], []
        for up in self.elements(alias):
            if any((e.down.doc, e.kind) in sources for e in self.down_edges.get(up.key, [])):
                covered.append(up)
            else:
                uncovered.append(up)
        return LinkCoverage(link, len(covered) + len(uncovered), len(covered), uncovered, covered)

    def coverage(self, link: Link) -> LinkCoverage:
        return self._coverage(link, link.upstream, {(link.downstream, link.kind)})

    def all_coverage(self) -> dict[str, LinkCoverage]:
        return {link.label: self.coverage(link) for link in self.project.links}

    def group_coverage(self, links: list[Link]) -> LinkCoverage:
        """Couverture du document amont commun aux liens ``links`` (même nature) par l'ensemble de
        leurs documents aval : un élément est couvert dès que l'un d'eux le couvre. Pour un seul
        lien, c'est ``coverage(link)`` ; sinon le lien rendu est « A + B>amont »."""
        if len(links) == 1:
            return self.coverage(links[0])
        first = links[0]
        combined = Link(" + ".join(l.downstream for l in links), first.upstream, first.kind)
        return self._coverage(combined, first.upstream, {(l.downstream, first.kind) for l in links})

    def coverage_groups(self, links: list[Link] | None = None) -> list[tuple[list[Link], LinkCoverage]]:
        """Groupes de ``links`` (par défaut, les liens du projet) avec leur couverture combinée."""
        return [(group, self.group_coverage(group))
                for group in link_groups(self.project.links if links is None else links)]

    def doc_coverage(self, alias: str, kind: str | None = None) -> LinkCoverage | None:
        """Couverture d'un document amont par l'ensemble de ses documents aval (d'une nature)."""
        links = [l for l in self.downstreams.get(alias, []) if kind is None or l.kind == kind]
        if not links:
            return None
        return self._coverage(Link("*", alias, kind or "*"), alias, {(l.downstream, l.kind) for l in links})

    def derived(self, alias: str) -> list[Element]:
        return [e for e in self.elements(alias)
                if e.derivation is not None and e.derivation != Derivation.TRACED]

    # ------------------------------------------------------------------ dérivation
    def classify_derivation(self) -> None:
        for alias in self.index:
            has_upstream = bool(self.upstreams.get(alias))
            dt = self.doc_type(alias)
            just_attr = dt.derived.justification_attribute if dt and dt.derived else None
            counts: Counter = Counter()
            for e in self.elements(alias):
                if not has_upstream:
                    e.derivation = None
                    continue
                traced = any(r.status in (RESOLVED, OBSOLETE) for r in e.references)
                marker = bool(dt and dt.derived and e.derived_marker)
                justified = bool(just_attr and e.attr(just_attr).strip())
                if marker and traced:
                    e.derivation = Derivation.INCONSISTENT
                elif traced:
                    e.derivation = Derivation.TRACED
                elif marker and justified:
                    e.derivation = Derivation.DERIVED_JUSTIFIED
                elif marker:
                    e.derivation = Derivation.DERIVED_UNJUSTIFIED
                else:
                    e.derivation = Derivation.DERIVED_UNDECLARED
                counts[e.derivation] += 1
            if has_upstream:
                self.derivation_counts[alias] = counts

    # ------------------------------------------------------------------ voisinage
    def parents(self, key: tuple, kind: str | None = None) -> list[Element]:
        return [e.up for e in self.up_edges.get(key, []) if kind is None or e.kind == kind]

    def children(self, key: tuple, kind: str | None = None) -> list[Element]:
        return [e.down for e in self.down_edges.get(key, []) if kind is None or e.kind == kind]

