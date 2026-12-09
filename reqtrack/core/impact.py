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
    return {"title": e.title, "text_hash": text_hash(e.text),
            "attributes": {k: list(v) for k, v in e.attributes.items()},
            "references": [r.target for r in e.references]}


def make_snapshot(result) -> dict:
    g: TraceGraph = result.graph
    return {
        "schema_version": SCHEMA_VERSION,
        "created": datetime.now().isoformat(timespec="seconds"),
        "project": {"name": result.project.name, "version": result.project.version},
        "elements": {alias: {e.id: element_record(e) for e in g.elements(alias)} for alias in g.doc_order},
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


def diff_snapshot(result, snapshot: dict) -> SnapshotDiff:
    g: TraceGraph = result.graph
    old = snapshot.get("elements") or {}
    current = {(alias, e.id): element_record(e) for alias in g.doc_order for e in g.elements(alias)}
    previous = {(alias, ident): rec for alias, recs in old.items() for ident, rec in (recs or {}).items()}
    diff = SnapshotDiff()
    for key in current:
        if key not in previous:
            diff.added.append(key)
        else:
            changed = [f for f in FIELDS if (previous[key] or {}).get(f) != current[key][f]]
            if changed:
                diff.modified.append((key, changed))
    diff.removed = [k for k in previous if k not in current]
    impacted: dict[tuple, None] = {}
    sources = {k for k, _ in diff.modified}
    for key in sources:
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
