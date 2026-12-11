"""Impact et évolutions (SDD_REQTRACK_FR_0300_a, 0310_a, 0320_a)."""
from __future__ import annotations

import hashlib
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import SCHEMA_VERSION, guard
from ..compat import read_text, yaml_dump, yaml_load
from .graph import TraceGraph
from .model import Element


# --------------------------------------------------------------------------- parcours
@dataclass
class ImpactNode:
    element: Element
    kind: str | None = None
    depth: int = 0
    children: list["ImpactNode"] = field(default_factory=list)


def _walk(graph: TraceGraph, key: tuple, max_depth: int | None, edges: dict, attr: str):
    root_el = graph.element(key)
    if root_el is None:
        raise KeyError(key)
    root = ImpactNode(root_el)
    visited = {key}
    flat: list[Element] = []
    queue = deque([root])
    while queue:
        node = queue.popleft()
        if max_depth is not None and node.depth >= max_depth:
            continue
        for edge in edges.get(node.element.key, []):
            nxt = getattr(edge, attr)
            if nxt.key in visited:
                continue
            visited.add(nxt.key)
            child = ImpactNode(nxt, edge.kind, node.depth + 1)
            node.children.append(child)
            flat.append(nxt)
            queue.append(child)
    return root, flat


def downstream(graph: TraceGraph, key: tuple, max_depth: int | None = None):
    """Arbre et liste à plat des éléments aval (récursivement)."""
    return _walk(graph, key, max_depth, graph.down_edges, "down")


def upstream(graph: TraceGraph, key: tuple, max_depth: int | None = None):
    """Arbre et liste à plat des éléments amont (récursivement)."""
    return _walk(graph, key, max_depth, graph.up_edges, "up")


# --------------------------------------------------------------------------- instantanés
def text_hash(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).encode("utf-8")).hexdigest()


def element_record(e: Element) -> dict:
    """Champs comparés d'un élément ; le condensat du texte comprend les empreintes de ses images,
    s'il en a (SDD_REQTRACK_FR_0700_a), si bien qu'un élément sans image garde son condensat."""
    images = e.image_refs()
    text = e.text + "".join(f"\0{i.sha256}" for i in images) if images else e.text
    return {"title": e.title, "text_hash": text_hash(text),
            "attributes": {k: list(v) for k, v in e.attributes.items()},
            "references": [r.target for r in e.references]}


def make_snapshot(result) -> dict:
    g: TraceGraph = result.graph
    return {
        "schema_version": SCHEMA_VERSION,
        "created": datetime.now().isoformat(timespec="seconds"),
        "project": {"name": result.project.name, "version": result.project.version},
        # blocs des documents modificateurs compris : un résultat modifié apparaît dans la comparaison
        "elements": {alias: {e.id: element_record(e) for e in g.document_elements(alias)} for alias in g.doc_order},
    }


def save_snapshot(result, path: str | Path) -> Path:
    return guard.atomic_write_text(path, yaml_dump(make_snapshot(result)))


def load_snapshot(path: str | Path) -> dict:
    data = yaml_load(read_text(path)) or {}
    data.setdefault("elements", {})
    return data


@dataclass
class SnapshotDiff:
    added: list[tuple] = field(default_factory=list)
    removed: list[tuple] = field(default_factory=list)
    modified: list[tuple[tuple, list[str]]] = field(default_factory=list)
    impacted: list[tuple] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.modified)


FIELDS = ("title", "text_hash", "attributes", "references")
# champ supplémentaire d'une modification : « revision » (indice de révision changé, même base)


def diff_snapshot(result, snapshot: dict) -> SnapshotDiff:
    g: TraceGraph = result.graph
    old = snapshot.get("elements") or {}
    current = {(alias, e.id): element_record(e) for alias in g.doc_order for e in g.document_elements(alias)}
    previous = {(alias, ident): rec for alias, recs in old.items() for ident, rec in (recs or {}).items()}
    diff = SnapshotDiff()
    # changement d'indice de révision : l'élément supprimé de même base (motif de révision du type),
    # s'il est le seul, est l'ancienne révision de l'élément ajouté
    gone: dict[tuple, list[tuple]] = {}
    for key in previous:
        if key not in current:
            base = g.revision_base(key[0], key[1])
            if base is not None:
                gone.setdefault((key[0], base), []).append(key)
    renamed: dict[tuple, tuple] = {}
    for key in current:
        old = key
        if key not in previous:
            candidates = gone.get((key[0], g.revision_base(key[0], key[1])), [])
            if len(candidates) != 1 or candidates[0] in renamed.values():
                diff.added.append(key)
                continue
            old = renamed[key] = candidates[0]
        changed = [f for f in FIELDS if (previous[old] or {}).get(f) != current[key][f]]
        if old != key:
            changed.insert(0, "revision")
        if changed:
            diff.modified.append((key, changed))
    diff.removed = [k for k in previous if k not in current and k not in renamed.values()]
    impacted: dict[tuple, None] = {}
    sources = {k for k, _ in diff.modified}
    for key in sources:
        if g.is_modifier(key[0]):
            continue                    # un bloc modificateur n'a pas d'aval
        for e in downstream(g, key)[1]:
            impacted[e.key] = None
    for doc, ident in diff.removed:
        for link in g.downstreams.get(doc, []):
            for e in g.elements(link.downstream):
                if any(r.target == ident for r in e.references):
                    impacted[e.key] = None
                    for d in downstream(g, e.key)[1]:
                        impacted[d.key] = None
    diff.impacted = [k for k in impacted if k not in sources and k not in diff.added]
    return diff
