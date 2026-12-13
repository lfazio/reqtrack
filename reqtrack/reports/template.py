"""Moteur des rapports conçus (SDD_REQTRACK_FR_0800_a).

Un rapport conçu est un arbre de blocs (``reports.model.Node``) : boucles, conditions, contenus,
mise en page et sections prédéfinies. ``Engine`` le parcourt sur un résultat d'analyse et produit
une liste de blocs (``HeadingBlock``, ``TableBlock``…) consommée par les rendus. Les textes citent
des champs ``{variable.champ}`` résolus par table, sans jamais évaluer d'expression ; les
conditions comparent un champ à une valeur par un opérateur choisi dans une liste.

``template_errors`` contrôle un arbre sans l'exécuter : portée des variables, champs, sources,
expressions, documents ; chaque erreur porte le chemin du bloc (``body[0].children[2]``).
Ce module ne dépend pas de tkinter.
"""
from __future__ import annotations

import mimetypes
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from ..core.checks import issues_by_element, worst_severity
from ..core.richtext import TextBlock
from ..core.model import LINK_KINDS, ROLES, SEVERITIES, Element
from ..errors import ReportError, ReqtrackError
from ..i18n import MESSAGES, tr
from .builders import (DERIVATION_NAMES, ELEMENT_COLUMNS, SECTION_BUILDERS, SEVERITY_ROW, STATUS_NAMES,
                       BuildContext, _row_for_status, apply_filters, conformity_row_status, element_value,
                       natural_key, report_title, rich_text, section_options, spec_errors)
from .model import (NODE_TYPES, CONDITION_OPS, ColumnsBlock, EmbeddedBlock, FieldsBlock, Filters,
                    HeadingBlock, ImageData, LayoutBlock, Node, PageBreakBlock, PageLayout, ParagraphBlock,
                    ReportSpec, RichBlock, RichText, SectionSpec, Table, TableBlock, TocBlock, iter_blocks)

MAX_DEPTH = 8                 # conteneurs imbriqués au plus
MAX_BLOCKS = 200_000          # blocs produits au plus
PREVIEW_LIMIT = 3             # itérations par boucle dans l'aperçu
GLOBALS = ("project", "report", "date", "documents")

FIELD_RE = re.compile(r"\{\{|\}\}|\{([A-Za-z_]\w*)(?:\.([^{}\s]+))?\}")
VAR_RE = re.compile(r"^[A-Za-z_]\w*$")


# --------------------------------------------------------------------------- variables
@dataclass
class Group:
    key: str
    items: list["Var"]
    item_kind: str


@dataclass
class Var:
    """Variable en portée : nature, objet et compléments (profondeur et nature du lien)."""

    kind: str                     # document | element | group | heading | issue | link | conformity | value
    obj: Any
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SourceInfo:
    of: tuple[str, ...]           # natures acceptées pour « of » (alias : nom de document ; none : rien)
    kind: str                     # nature de la variable produite
    var: str                      # nom de variable par défaut
    elements: bool = False        # filtres d'éléments applicables


SOURCES: dict[str, SourceInfo] = {
    "documents": SourceInfo(("aliases",), "document", "d"),
    "elements": SourceInfo(("document", "alias"), "element", "e", True),
    "downstream": SourceInfo(("element",), "element", "a", True),
    "upstream": SourceInfo(("element",), "element", "u", True),
    "tests": SourceInfo(("element",), "element", "t", True),
    "results": SourceInfo(("element",), "element", "r", True),
    "headings": SourceInfo(("document", "alias"), "heading", "h"),
    "issues": SourceInfo(("none", "document", "alias", "element"), "issue", "i"),
    "links": SourceInfo(("none",), "link", "l"),
    "conformity": SourceInfo(("document", "alias"), "conformity", "c"),
    "values": SourceInfo(("element",), "value", "v"),
    "items": SourceInfo(("group",), "", "x"),
}


# --------------------------------------------------------------------------- catalogue des champs
ELEMENT_FIELDS = ELEMENT_COLUMNS + ("body", "key", "verdict", "depth", "link_kind", "count_down", "count_up",
                                    "issue_count", "worst_issue")
FIELDS: dict[str, tuple[str, ...]] = {
    "element": ELEMENT_FIELDS,
    "document": ("alias", "title", "description", "path", "type", "role", "count", "issue_count"),
    "group": ("key", "count"),
    "heading": ("label", "number", "title", "level"),
    "issue": ("severity", "code", "message", "doc", "element", "location", "check"),
    "link": ("label", "downstream", "upstream", "kind", "covered", "total", "percent"),
    "conformity": ("id", "title", "doc", "expected", "agreed", "gap", "comment", "date", "vstatus",
                   "justification"),
    "value": ("value",),
    "project": ("name", "version", "description"),
    "report": ("title", "author", "name"),
}
DEFAULT_FIELD = {"element": "id", "document": "alias", "group": "key", "heading": "label", "issue": "message",
                 "link": "label", "conformity": "id", "value": "value"}
CODED_FIELDS = {"vstatus", "verdict", "derivation", "worst_issue", "severity"}


def field_label(name: str) -> str:
    """Libellé d'un champ (``attr.<nom>`` : nom de l'attribut)."""
    if name.startswith("attr."):
        return tr("report.field.attr", name=name[5:])
    for key in (f"report.field.{name}", f"report.col.{name}"):
        if key in MESSAGES:
            return tr(key)
    return name


def project_attributes(project) -> list[str]:
    """Noms des attributs déclarés par les types de documents utilisés par le projet."""
    from ..core.library import document_type
    names: list[str] = []
    for doc in project.documents:
        try:
            dt = document_type(project, doc)
        except ReqtrackError:
            continue
        for rule in dt.attributes:
            if rule.name not in names:
                names.append(rule.name)
    return names


def kind_fields(kind: str, project=None) -> list[str]:
    """Champs d'une nature de variable ; pour un élément, attributs du projet compris."""
    names = list(FIELDS.get(kind, ()))
    if kind == "element" and project is not None:
        names += [f"attr.{a}" for a in project_attributes(project)]
    return names


def global_values(result, spec: ReportSpec, now: datetime) -> dict[str, str]:
    """Champs globaux : projet, rapport, date et documents."""
    project = result.project
    return {"project.name": project.name, "project.version": project.version,
            "project.description": project.description, "report.title": report_title(spec),
            "report.author": spec.author, "report.name": spec.name, "date": now.strftime("%Y-%m-%d"),
            "documents": ", ".join(d.alias for d in project.documents)}


# --------------------------------------------------------------------------- moteur
class Engine:
    """Parcourt l'arbre d'un rapport conçu ; ``preview_limit`` limite les itérations (aperçu)."""

    def __init__(self, result, spec: ReportSpec, context: dict | None = None,
                 preview_limit: int | None = None, now: datetime | None = None) -> None:
        self.result = result
        self.spec = spec
        self.page = spec.page or PageLayout()
        self.ctx = BuildContext(result, now)
        self.graph = result.graph
        self.project = result.project
        self.params = dict(context or {})
        self.preview_limit = preview_limit
        self.globals = global_values(result, spec, self.ctx.now)
        self.count = 0
        self._issues: dict | None = None
        self._images: dict[str, bytes] = {}
        self._section_index = 0

    # ------------------------------------------------------------------ parcours
    def run(self) -> list:
        blocks = self._nodes(self.spec.body or [], {}, "body", 0)
        if self.page.toc and not any(isinstance(b, TocBlock) for b in iter_blocks(blocks)):
            blocks.insert(0, TocBlock(tr("report.header.toc")))
        self._finish(blocks)
        return blocks

    def _finish(self, blocks: list) -> None:
        """Numéros et ancres des titres, entrées des sommaires."""
        counters = [0] * 10
        headings = []
        for i, block in enumerate(b for b in iter_blocks(blocks) if isinstance(b, HeadingBlock)):
            block.anchor = f"h{i + 1}"
            if self.page.numbering:
                level = min(max(block.level, 1), 9)
                counters[level - 1] += 1
                for j in range(level, len(counters)):
                    counters[j] = 0
                block.number = ".".join(str(n) for n in counters[:level] if n) or str(counters[level - 1])
            headings.append(block)
        for block in iter_blocks(blocks):
            if isinstance(block, TocBlock):
                block.entries = [h for h in headings if h.level <= self.page.toc_depth]

    def _emit(self, block, out: list) -> None:
        self.count += 1
        if self.count > MAX_BLOCKS:
            raise ReportError(tr("report.error.too_many", max=MAX_BLOCKS))
        out.append(block)

    def _nodes(self, nodes: Iterable[Node], scope: dict, prefix: str, depth: int, key: str = "") -> list:
        out: list = []
        for i, node in enumerate(nodes):
            path = f"{prefix}[{i}]" if not key else f"{prefix}.{key}[{i}]"
            self._node(node, scope, path, depth, out)
        return out

    def _node(self, node: Node, scope: dict, path: str, depth: int, out: list) -> None:
        if depth > MAX_DEPTH:
            raise ReportError(tr("report.error.depth", path=path, max=MAX_DEPTH))
        t = node.type
        if t == "loop":
            self._loop(node, scope, path, depth, out)
        elif t == "if":
            branch, key = (node.children, "children") if self.test(node, scope) else (node.orelse, "else")
            out += self._nodes(branch, scope, path, depth + 1, key)
        elif t == "section":
            orientation = node.get("orientation") or self.page.orientation
            self._emit(LayoutBlock(orientation == "landscape", bool(node.get("break_before")),
                                   self._nodes(node.children, scope, path, depth + 1, "children"), path=path), out)
        elif t == "columns":
            columns = []
            for j, child in enumerate(node.children):
                cpath, inner = f"{path}.children[{j}]", []
                if child.type == "column":
                    inner = self._nodes(child.children, scope, cpath, depth + 2, "children")
                else:
                    self._node(child, scope, cpath, depth + 1, inner)
                columns.append((int(child.get("width") or 0) if child.type == "column" else 0, inner))
            self._emit(ColumnsBlock(columns, path=path), out)
        elif t == "column":
            out += self._nodes(node.children, scope, path, depth + 1, "children")
        elif t == "heading":
            level = min(max(int(node.get("level") or 1), 1), 6)
            self._emit(HeadingBlock(level, str(self.format(node.get("text"), scope)), path=path), out)
        elif t == "paragraph":
            text = self.format(node.get("text"), scope)
            self._emit(ParagraphBlock(text, node.get("style") or "normal", path=path), out)
        elif t == "fields":
            rows = []
            for row in node.get("rows") or []:
                status = self.status_of(scope.get(row.get("status", ""))) if row.get("status") else None
                rows.append((str(self.format(row.get("label", ""), scope)), self.format(row.get("value", ""), scope),
                             status))
            self._emit(FieldsBlock(rows, path=path), out)
        elif t == "table":
            self._table(node, scope, path, out)
        elif t == "element_text":
            var = scope.get(node.get("of") or "")
            if var is not None and var.kind == "element":
                text = rich_text(self.ctx, var.obj) if node.get("title_line") else body_text(self.ctx, var.obj)
                self._emit(RichBlock(text, path=path), out)
        elif t == "image":
            self._image(node, scope, path, out)
        elif t == "page_break":
            self._emit(PageBreakBlock(path=path), out)
        elif t == "toc":
            self._emit(TocBlock(str(self.format(node.get("title"), scope)) or tr("report.header.toc"), path=path),
                       out)
        elif t == "predefined":
            self._predefined(node, path, out)
        else:
            raise ReportError(tr("report.error.node_type", type=t))

    # ------------------------------------------------------------------ boucles
    def _loop(self, node: Node, scope: dict, path: str, depth: int, out: list) -> None:
        items = self.iterate(node, scope)
        name = loop_var(node)
        if not items:
            empty = node.get("empty")
            if empty:
                self._emit(ParagraphBlock(self.format(empty, scope), "note", path=path), out)
            return
        for i, var in enumerate(items):
            if self.preview_limit is not None and i >= self.preview_limit:
                self._emit(ParagraphBlock(tr("report.designed.more", count=len(items) - i), "more", path=path), out)
                break
            out += self._nodes(node.children, {**scope, name: var}, path, depth + 1, "children")

    def iterate(self, node: Node, scope: dict) -> list[Var]:
        """Variables d'une boucle : source, filtres, tri, limite puis regroupement."""
        over = node.get("over")
        info = SOURCES.get(over)
        if info is None:
            raise ReportError(tr("report.error.source", source=over or "—"))
        items = self._source(over, node, scope)
        filters = node.get("filters") or {}
        if filters and items and all(v.kind == "element" for v in items):
            sec = SectionSpec("elements", filters=Filters.from_dict(filters, "filters"))
            by_id = {id(v.obj): v for v in items}
            items = [by_id[id(e)] for e in apply_filters(self.ctx, [v.obj for v in items], sec)]
        for key in reversed(list(node.get("sort") or [])):
            name = key.lstrip("-")
            items.sort(key=lambda v: natural_key(self.value(v, name)), reverse=key.startswith("-"))
        limit = int(node.get("limit") or 0)
        if limit > 0:
            items = items[:limit]
        group_by = node.get("group_by")
        if group_by:
            groups: dict[str, Group] = {}
            for v in items:
                key = str(self.value(v, group_by))
                groups.setdefault(key, Group(key, [], v.kind)).items.append(v)
            items = [Var("group", g) for g in groups.values()]
        return items

    def _doc_alias(self, of, scope: dict) -> str | None:
        if isinstance(of, str) and of in scope and scope[of].kind == "document":
            return scope[of].obj
        if isinstance(of, str) and of in self.graph.doc_order:
            return of
        return None

    def _element(self, of, scope: dict) -> Element | None:
        var = scope.get(of) if isinstance(of, str) else None
        return var.obj if var is not None and var.kind == "element" else None

    def _source(self, over: str, node: Node, scope: dict) -> list[Var]:
        g, of = self.graph, node.get("of")
        if over == "documents":
            aliases = of if isinstance(of, list) else ([of] if of else [])
            aliases = [a for a in (aliases or g.doc_order) if a in g.doc_order]
            role = node.get("role")
            return [Var("document", a) for a in aliases if not role or g.role(a) == role]
        if over in ("elements", "headings", "conformity"):
            alias = self._doc_alias(of, scope)
            if alias is None:
                return []
            if over == "elements":
                return [Var("element", e) for e in g.document_elements(alias)]
            if over == "headings":
                headings = sorted(getattr(self.result, "doc_headings", {}).get(alias, ()), key=lambda h: h.offset)
                return [Var("heading", h) for h in headings]
            report = (getattr(self.result, "conformity", None) or {}).get(alias)
            return [Var("conformity", row) for row in (report.rows if report else [])]
        if over == "items":
            var = scope.get(of) if isinstance(of, str) else None
            return list(var.obj.items) if var is not None and var.kind == "group" else []
        if over == "links":
            return [Var("link", link) for link in self.project.links]
        if over == "issues":
            severities = set(node.get("severities") or [])
            issues = self._issues_of(of, scope)
            return [Var("issue", i) for i in issues if not severities or i.severity in severities]
        e = self._element(of, scope)
        if e is None:
            return []
        if over in ("downstream", "upstream"):
            return self._walk(e, over == "downstream", node.get("kind") or "", int(node.get("max_depth") or 0))
        if over == "tests":
            return [Var("element", t) for t in g.children(e.key, "vérifie")]
        if over == "results":
            return [Var("element", r) for r in g.results(e.key)]
        if over == "values":
            return [Var("value", v) for v in e.values(node.get("attribute") or "")]
        return []

    def _walk(self, start: Element, down: bool, kind: str, max_depth: int) -> list[Var]:
        """Éléments aval ou amont, en largeur ; ``max_depth`` 0 : toute la chaîne."""
        edges = self.graph.down_edges if down else self.graph.up_edges
        seen, out, frontier, depth = {start.key}, [], [start], 0
        while frontier and (max_depth <= 0 or depth < max_depth):
            depth += 1
            nxt = []
            for e in frontier:
                for edge in edges.get(e.key, []):
                    other = edge.down if down else edge.up
                    if (kind and edge.kind != kind) or other.key in seen:
                        continue
                    seen.add(other.key)
                    out.append(Var("element", other, {"depth": depth, "link_kind": edge.kind}))
                    nxt.append(other)
            frontier = nxt
        return out

    def _issue_index(self) -> dict:
        if self._issues is None:
            self._issues = issues_by_element(self.graph, self.result.issues)
        return self._issues

    def _issues_of(self, of, scope: dict) -> list:
        if not of:
            return list(self.result.issues)
        e = self._element(of, scope)
        if e is not None:
            return list(self._issue_index().get(e.key, []))
        alias = self._doc_alias(of, scope)
        if alias is None:
            return []
        return [i for (doc, _id), issues in self._issue_index().items() if doc == alias for i in issues]

    # ------------------------------------------------------------------ champs
    def value(self, var: Var | None, name: str, code: bool = False) -> Any:
        """Valeur d'un champ d'une variable ; ``code`` : code plutôt que libellé (statuts)."""
        if var is None:
            return ""
        kind, obj = var.kind, var.obj
        if kind == "element":
            return self._element_value(var, name, code)
        if kind == "document":
            doc = self.project.document(obj)
            if name == "alias":
                return obj
            if name == "title":
                return (doc.description if doc and doc.description else obj)
            if name == "description":
                return doc.description if doc else ""
            if name == "path":
                return doc.path if doc else ""
            if name == "type":
                return doc.type if doc else ""
            if name == "role":
                return self.graph.role(obj) or ""
            if name == "count":
                return str(len(self.graph.elements(obj)))
            if name == "issue_count":
                return str(sum(len(v) for (d, _i), v in self._issue_index().items() if d == obj))
            return ""
        if kind == "group":
            return {"key": obj.key, "count": str(len(obj.items))}.get(name, "")
        if kind == "heading":
            return {"label": obj.label(), "number": obj.number, "title": obj.title,
                    "level": str(obj.level)}.get(name, "")
        if kind == "issue":
            if name == "severity":
                return obj.severity if code else tr(f"report.sev.{obj.severity}")
            if name == "location":
                return obj.location.label() if obj.location else ""
            return str(getattr(obj, name, "") or "") if name in FIELDS["issue"] else ""
        if kind == "link":
            cov = self.result.coverage.get(obj.label) or self.graph.coverage(obj)
            return {"label": obj.label, "downstream": obj.downstream, "upstream": obj.upstream, "kind": obj.kind,
                    "covered": str(cov.covered), "total": str(cov.total),
                    "percent": f"{cov.percent:.1f}"}.get(name, "")
        if kind == "conformity":
            if name in ("id", "title", "doc"):
                return {"id": obj.element.id, "title": obj.element.title, "doc": obj.element.doc}[name]
            if name == "gap":
                return tr("report.value.yes") if obj.gap else ""
            if name == "vstatus":
                return "" if obj.vstatus is None else (obj.vstatus.name if code else obj.vstatus.label)
            if name == "justification":
                return obj.justification.text()
            return str(getattr(obj, name, "") or "") if name in FIELDS["conformity"] else ""
        if kind == "value":
            return str(obj) if name == "value" else ""
        return ""

    def _element_value(self, var: Var, name: str, code: bool) -> Any:
        e, g = var.obj, self.graph
        if name.startswith("attr."):
            return "; ".join(e.values(name[5:]))
        if name == "vstatus":
            status = self.ctx.status(e.key)
            return "" if status is None else (status.name if code else status.label)
        if name == "verdict":
            verdict = self.result.vv.test_status.get(e.key) or self.result.vv.result_verdict.get(e.key)
            return "" if verdict is None else (verdict.name if code else verdict.label)
        if name == "derivation":
            return "" if e.derivation is None else (e.derivation.name if code else e.derivation.value)
        if name in ELEMENT_COLUMNS:
            return element_value(self.ctx, e, name)
        if name == "body":
            return body_text(self.ctx, e)
        if name == "key":
            return f"{e.doc}:{e.id}"
        if name in ("depth", "link_kind"):
            return str(var.extra.get(name, ""))
        if name == "count_down":
            return str(len(g.children(e.key)))
        if name == "count_up":
            return str(len(g.parents(e.key)))
        issues = self._issue_index().get(e.key, [])
        if name == "issue_count":
            return str(len(issues))
        if name == "worst_issue":
            worst = worst_severity(issues)
            return worst if code or not worst else tr(f"report.sev.{worst}")
        return ""

    def field(self, ref: str, scope: dict, code: bool = False) -> Any:
        """Valeur d'une référence ``var.champ`` (ou d'un champ global)."""
        if ref in self.globals:
            return self.globals[ref]
        name, _, fld = ref.partition(".")
        var = scope.get(name)
        if var is None:
            return None
        return self.value(var, fld or DEFAULT_FIELD.get(var.kind, ""), code)

    def format(self, text: Any, scope: dict) -> Any:
        """Texte aux champs remplacés ; un champ ``text`` seul d'un élément garde son contenu riche."""
        text = "" if text is None else str(text)
        single = FIELD_RE.fullmatch(text.strip())
        if single and single.group(1) and single.group(2) in ("text", "body"):
            var = scope.get(single.group(1))
            if var is not None and var.kind == "element":
                return self.value(var, single.group(2))

        def repl(m: re.Match) -> str:
            if m.group(0) == "{{":
                return "{"
            if m.group(0) == "}}":
                return "}"
            ref = m.group(1) + (f".{m.group(2)}" if m.group(2) else "")
            value = self.field(ref, scope)
            return m.group(0) if value is None else str(value)
        return FIELD_RE.sub(repl, text)

    def status_of(self, var: Var | None) -> str | None:
        """Statut de ligne d'une variable : ok, ko, warn ou None."""
        if var is None:
            return None
        if var.kind == "element":
            return _row_for_status(self.ctx.status(var.obj.key))
        if var.kind == "issue":
            return SEVERITY_ROW.get(var.obj.severity)
        if var.kind == "conformity" and self.project.conformity is not None:
            return conformity_row_status(self.project.conformity, var.obj.agreed)
        if var.kind == "link":
            cov = self.result.coverage.get(var.obj.label) or self.graph.coverage(var.obj)
            return "ok" if cov.ratio == 1.0 else ("ko" if cov.covered == 0 else "warn")
        return None

    # ------------------------------------------------------------------ conditions
    def test(self, node: Node, scope: dict) -> bool:
        conditions = node.get("conditions") or []
        if not conditions:
            return True
        results = [self._compare(c, scope) for c in conditions]
        return any(results) if node.get("match") == "any" else all(results)

    def _compare(self, cond: dict, scope: dict) -> bool:
        ref, op, expected = cond.get("field", ""), cond.get("op", "is"), str(cond.get("value", ""))
        value = self.field(ref, scope)
        value = "" if value is None else str(value)
        values = {value}
        if ref.partition(".")[2] in CODED_FIELDS:
            values.add(str(self.field(ref, scope, code=True) or ""))
        return compare(values, op, expected)

    # ------------------------------------------------------------------ tableaux, images, sections
    def _table(self, node: Node, scope: dict, path: str, out: list) -> None:
        rows_spec = node.get("rows") or {}
        loop = Node("loop", dict(rows_spec))
        name = loop_var(loop)
        columns = node.get("columns") or []
        items = self.iterate(loop, scope) if rows_spec.get("over") else []
        table = Table([str(self.format(c.get("label", ""), scope)) for c in columns],
                      title=str(self.format(node.get("title"), scope)))
        table.col_widths = [int(c.get("width") or 0) for c in columns]
        for i, var in enumerate(items):
            if self.preview_limit is not None and i >= self.preview_limit:
                table.rows.append([tr("report.designed.more", count=len(items) - i)] + [""] * (len(columns) - 1))
                table.row_status.append(None)
                break
            inner = {**scope, name: var}
            self.count += 1
            if self.count > MAX_BLOCKS:
                raise ReportError(tr("report.error.too_many", max=MAX_BLOCKS))
            table.rows.append([self.format(c.get("value", ""), inner) for c in columns])
            table.row_status.append(self.status_of(var) if node.get("row_status") else None)
        if node.get("total") and items:
            table.rows.append([tr("report.designed.total", count=len(items))] + [""] * (len(columns) - 1))
            table.row_status.append(None)
        if not items:
            empty = node.get("empty")
            if empty:
                if table.title:
                    self._emit(ParagraphBlock(table.title, "caption", path=path), out)
                self._emit(ParagraphBlock(self.format(empty, scope), "note", path=path), out)
            return
        self._emit(TableBlock(table, str(self.format(node.get("empty"), scope)), path=path), out)

    def _image(self, node: Node, scope: dict, path: str, out: list) -> None:
        target = image_path(self.project, node.get("path") or "")
        if target is None:
            raise ReportError(tr("report.error.image", path=node.get("path") or "—"))
        data = self._images.get(str(target))
        if data is None:
            data = self._images[str(target)] = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "image/png"
        self._emit(ImageData(data, ctype, float(node.get("width_mm") or 0), str(self.format(node.get("caption"),
                                                                                            scope)),
                             target.name, path=path), out)

    def _predefined(self, node: Node, path: str, out: list) -> None:
        data = node.get("section") or {}
        if not data:
            return
        sec = SectionSpec.from_dict(data, f"{path}.section")
        stype = SECTION_BUILDERS.get(sec.kind)
        if stype is None:
            raise ReportError(tr("report.error.kind", index=path, kind=sec.kind))
        self._section_index += 1
        opts = section_options(stype, sec, self.params, self._section_index)
        try:
            section = stype.func(self.ctx, sec, opts)
        except ReportError:
            raise
        except ReqtrackError as exc:
            raise ReportError(str(exc)) from exc
        level = min(max(int(node.get("level") or 1), 1), 6)
        self._emit(HeadingBlock(level, section.title, path=path), out)
        self._emit(EmbeddedBlock(section, level, path=path), out)


# --------------------------------------------------------------------------- utilitaires
def body_text(ctx: BuildContext, e: Element):
    """Contenu d'un élément sans sa première ligne (celle qui porte son identifiant et son titre)."""
    if not e.rich:
        return e.text.partition("\n")[2].strip()
    full = rich_text(ctx, e)
    flat = str(full).partition("\n")[2].strip()
    blocks = list(full.blocks)
    if blocks and isinstance(blocks[0], TextBlock):
        first = blocks[0]
        cut = first.text.find("\n")
        if cut < 0:
            blocks.pop(0)
        else:
            rest = first.text[cut + 1:]
            lead = len(rest) - len(rest.lstrip("\n"))
            images = tuple(i.shifted(-(cut + 1 + lead)) for i in first.images if i.offset > cut)
            rest = rest.strip("\n")
            if rest.strip() or images:
                blocks[0] = TextBlock(rest, images)
            else:
                blocks.pop(0)
    return RichText(flat, blocks, full.store)


def loop_var(node: Node) -> str:
    """Nom de la variable d'une boucle (ou des lignes d'un tableau)."""
    name = node.get("var") or ""
    if name:
        return name
    info = SOURCES.get(node.get("over") or "")
    return info.var if info else "x"


def image_path(project, value: str) -> Path | None:
    """Chemin d'une image, relatif au projet ; None si elle est introuvable."""
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = Path(project.base_dir) / path
    return path if path.is_file() else None


def _number(value: str) -> float | None:
    try:
        return float(str(value).replace(",", ".").replace("%", "").strip())
    except ValueError:
        return None


def compare(values: set[str], op: str, expected: str) -> bool:
    """Comparaison d'une valeur (libellé et, s'il y a lieu, code) à une valeur attendue."""
    first = next(iter(values)) if values else ""
    if op == "is":
        return expected in values
    if op == "is_not":
        return expected not in values
    if op == "contains":
        return any(expected.casefold() in v.casefold() for v in values)
    if op == "matches":
        try:
            pattern = re.compile(expected)
        except re.error:
            return False
        return any(pattern.search(v) for v in values)
    if op == "empty":
        return not first.strip()
    if op == "not_empty":
        return bool(first.strip())
    if op == "in":
        wanted = {w.strip() for w in expected.split(",") if w.strip()}
        return bool(values & wanted)
    if op in ("gt", "lt", "ge", "le"):
        left, right = _number(first), _number(expected)
        if left is None or right is None:
            return False
        return {"gt": left > right, "lt": left < right, "ge": left >= right, "le": left <= right}[op]
    return False


def build_blocks(result, spec: ReportSpec, context: dict | None = None, preview_limit: int | None = None,
                 now: datetime | None = None) -> list:
    """Blocs d'un rapport conçu."""
    return Engine(result, spec, context, preview_limit, now).run()


# --------------------------------------------------------------------------- portée et contrôle
@dataclass(frozen=True)
class StaticVar:
    kind: str
    item_kind: str = ""          # nature des éléments d'un groupe


@dataclass
class TemplateError:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path} : {self.message}"


def _children_scope(node: Node, scope: dict[str, StaticVar]) -> dict[str, StaticVar]:
    if node.type != "loop":
        return scope
    info = SOURCES.get(node.get("over") or "")
    if info is None:
        return scope
    kind = info.kind
    if node.get("over") == "items":
        group = scope.get(node.get("of") or "")
        kind = group.item_kind if group is not None else ""
    var = StaticVar("group", kind) if node.get("group_by") else StaticVar(kind)
    return {**scope, loop_var(node): var}


def scope_at(spec: ReportSpec, path: str) -> dict[str, StaticVar]:
    """Variables en portée à l'intérieur du nœud ``path`` (pour une boucle : sa variable comprise)."""
    scope: dict[str, StaticVar] = {}
    nodes = spec.body or []
    parts = re.findall(r"(body|children|else)\[(\d+)\]", path)
    node = None
    for i, (_key, index) in enumerate(parts):
        if node is not None:
            scope = _children_scope(node, scope)
            nodes = node.children if _key == "children" else node.orelse
        index = int(index)
        if index >= len(nodes):
            break
        node = nodes[index]
    if node is not None:
        scope = _children_scope(node, scope)
    return scope


def field_choices(spec: ReportSpec, path: str, project=None) -> list[tuple[str, list[tuple[str, str]]]]:
    """Champs insérables dans un bloc : par variable en portée (nom, [(référence, libellé)]), puis globaux."""
    out = []
    node = node_at(spec, path)
    scope = scope_at(spec, path)
    if node is not None and node.type == "table":
        rows = Node("loop", dict(node.get("rows") or {}))
        scope = _children_scope(rows, scope)
    for name, var in scope.items():
        out.append((name, [(f"{name}.{f}", field_label(f)) for f in kind_fields(var.kind, project)]))
    out.append(("project", [(f"project.{f}", field_label(f"project_{f}")) for f in FIELDS["project"]]))
    out.append(("report", [(f"report.{f}", field_label(f"report_{f}")) for f in FIELDS["report"]] +
                [("date", field_label("date")), ("documents", field_label("documents"))]))
    return out


def node_at(spec: ReportSpec, path: str) -> Node | None:
    """Nœud désigné par son chemin, None s'il n'existe pas."""
    nodes = spec.body or []
    node = None
    for key, index in re.findall(r"(body|children|else)\[(\d+)\]", path):
        if node is not None:
            nodes = node.children if key == "children" else node.orelse
        index = int(index)
        if index >= len(nodes):
            return None
        node = nodes[index]
    return node


class _Checker:
    def __init__(self, spec: ReportSpec, project) -> None:
        self.spec = spec
        self.project = project
        self.errors: list[TemplateError] = []
        self.aliases = [d.alias for d in project.documents]
        self.attributes = set(project_attributes(project))

    def error(self, where: str, key: str, **kw) -> None:
        self.errors.append(TemplateError(where, tr(key, **kw)))

    def nodes(self, nodes: list[Node], scope: dict, prefix: str, depth: int, key: str = "") -> None:
        for i, node in enumerate(nodes):
            path = f"{prefix}[{i}]" if not key else f"{prefix}.{key}[{i}]"
            self.node(node, scope, path, depth)

    def text(self, text: Any, scope: dict, path: str) -> None:
        for m in FIELD_RE.finditer("" if text is None else str(text)):
            if not m.group(1):
                continue
            ref = m.group(1) + (f".{m.group(2)}" if m.group(2) else "")
            self.ref(ref, scope, path)

    def ref(self, ref: str, scope: dict, path: str) -> None:
        if ref in ("date", "documents"):
            return
        name, _, fld = ref.partition(".")
        if name in ("project", "report"):
            if fld not in FIELDS[name]:
                self.error(path, "report.error.field", field=ref)
            return
        var = scope.get(name)
        if var is None:
            self.error(path, "report.error.scope", var=name)
            return
        if not fld:
            return
        if var.kind == "element" and fld.startswith("attr."):
            if fld[5:] not in self.attributes:
                self.error(path, "report.error.attribute", attribute=fld[5:])
            return
        if fld not in FIELDS.get(var.kind, ()):
            self.error(path, "report.error.field", field=ref)

    def regex(self, pattern: str, path: str, name: str) -> None:
        try:
            re.compile(pattern)
        except re.error as exc:
            self.error(path, "report.error.node_regex", field=name, error=exc)

    def loop(self, node: Node, scope: dict, path: str) -> None:
        over = node.get("over") or ""
        info = SOURCES.get(over)
        if info is None:
            self.error(path, "report.error.source", source=over or "—")
            return
        of = node.get("of")
        if "aliases" in info.of:
            for alias in (of if isinstance(of, list) else ([of] if of else [])):
                if alias not in self.aliases:
                    self.error(path, "report.error.node_document", alias=alias)
            role = node.get("role")
            if role and role not in ROLES:
                self.error(path, "report.error.choice", choices=", ".join(ROLES))
        elif not of:
            if "none" not in info.of:
                self.error(path, "report.error.of_missing", source=over)
        elif isinstance(of, list):
            self.error(path, "report.error.of_kind", source=over, of=", ".join(of))
        elif of in scope:
            kind = scope[of].kind
            if kind not in info.of:
                self.error(path, "report.error.of_kind", source=over, of=of)
        elif "alias" in info.of and of in self.aliases:
            pass
        elif of in self.aliases:
            self.error(path, "report.error.of_kind", source=over, of=of)
        elif "alias" in info.of:
            self.error(path, "report.error.node_document", alias=of)
        else:
            self.error(path, "report.error.scope", var=of)
        name = loop_var(node)
        if not VAR_RE.match(name) or name in GLOBALS:
            self.error(path, "report.error.var_name", var=name)
        elif name in scope:
            self.error(path, "report.error.var_shadow", var=name)
        kind = node.get("kind")
        if kind and kind not in LINK_KINDS:
            self.error(path, "report.error.choice", choices=", ".join(LINK_KINDS))
        for sev in node.get("severities") or []:
            if sev not in SEVERITIES:
                self.error(path, "report.error.choice", choices=", ".join(SEVERITIES))
        if over == "values" and node.get("attribute") and node.get("attribute") not in self.attributes:
            self.error(path, "report.error.attribute", attribute=node.get("attribute"))
        filters = node.get("filters") or {}
        if filters:
            f = Filters.from_dict(filters, "filters")
            item_kind = info.kind
            if over == "items" and of in scope:
                item_kind = scope[of].item_kind
            if item_kind != "element":
                self.error(path, "report.error.filters", source=over)
            for key in ("id_regex", "title_regex", "text_regex", "section_regex"):
                if getattr(f, key):
                    self.regex(getattr(f, key), path, key)
            for attr, pattern in f.attributes.items():
                self.regex(pattern, path, f"attributes.{attr}")
            for value in f.vstatus:
                if value not in STATUS_NAMES:
                    self.error(path, "report.error.choice", choices=", ".join(STATUS_NAMES))
            for value in f.derivation:
                if value not in DERIVATION_NAMES:
                    self.error(path, "report.error.choice", choices=", ".join(DERIVATION_NAMES))
        item = info.kind
        if over == "items":
            group = scope.get(of) if isinstance(of, str) else None
            item = group.item_kind if group is not None else ""
        known = set(kind_fields(item, self.project)) if item else None
        for key in list(node.get("sort") or []) + ([node.get("group_by")] if node.get("group_by") else []):
            name_f = key.lstrip("-")
            if known is not None and name_f not in known and not (item == "element" and name_f.startswith("attr.")):
                self.error(path, "report.error.sort_field", field=name_f)

    def node(self, node: Node, scope: dict, path: str, depth: int) -> None:
        spec = NODE_TYPES.get(node.type)
        if spec is None:
            self.error(path, "report.error.node_type", type=node.type)
            return
        if depth >= MAX_DEPTH and spec.container:
            self.error(path, "report.error.depth", path=path, max=MAX_DEPTH)
            return
        for name in node.props:
            if spec.prop(name) is None:
                self.error(path, "report.error.unknown_prop", prop=name)
        if node.children and not spec.container:
            self.error(path, "report.error.no_children", type=node.type)
        t = node.type
        if t == "loop":
            self.loop(node, scope, path)
            self.text(node.get("empty"), scope, path)
        elif t == "if":
            ops = set(CONDITION_OPS)
            for cond in node.get("conditions") or []:
                ref = cond.get("field", "")
                if not ref:
                    self.error(path, "report.error.condition_field")
                else:
                    self.ref(ref, scope, path)
                if cond.get("op") not in ops:
                    self.error(path, "report.error.operator", op=cond.get("op") or "—")
                elif cond.get("op") == "matches":
                    self.regex(cond.get("value", ""), path, "value")
        elif t == "columns":
            for child in node.children:
                if child.type != "column":
                    self.error(path, "report.error.columns")
                    break
        elif t == "heading":
            level = node.get("level")
            if not isinstance(level, int) or not 1 <= level <= 6:
                self.error(path, "report.error.level", level=level)
            self.text(node.get("text"), scope, path)
        elif t == "paragraph":
            self.text(node.get("text"), scope, path)
        elif t == "fields":
            for row in node.get("rows") or []:
                self.text(row.get("label"), scope, path)
                self.text(row.get("value"), scope, path)
                if row.get("status") and row["status"] not in scope:
                    self.error(path, "report.error.scope", var=row["status"])
        elif t == "table":
            rows = node.get("rows") or {}
            if not rows.get("over"):
                self.error(path, "report.error.table_rows")
                inner = scope
            else:
                loop = Node("loop", dict(rows))
                self.loop(loop, scope, path)
                inner = _children_scope(loop, scope)
            self.text(node.get("title"), scope, path)
            self.text(node.get("empty"), scope, path)
            if not node.get("columns"):
                self.error(path, "report.error.table_columns")
            for col in node.get("columns") or []:
                self.text(col.get("label"), scope, path)
                self.text(col.get("value"), inner, path)
        elif t == "element_text":
            of = node.get("of")
            if not of or of not in scope:
                self.error(path, "report.error.scope", var=of or "—")
            elif scope[of].kind != "element":
                self.error(path, "report.error.of_kind", source="element_text", of=of)
        elif t == "image":
            if image_path(self.project, node.get("path") or "") is None:
                self.error(path, "report.error.image", path=node.get("path") or "—")
            self.text(node.get("caption"), scope, path)
        elif t == "toc":
            self.text(node.get("title"), scope, path)
        elif t == "predefined":
            data = node.get("section")
            if not data:
                self.error(path, "report.error.predefined")
            else:
                try:
                    sec = SectionSpec.from_dict(data, f"{path}.section")
                except ReqtrackError as exc:
                    self.errors.append(TemplateError(path, str(exc)))
                else:
                    tmp = ReportSpec("_", sections=[sec])
                    for message in spec_errors(tmp, self.project):
                        self.errors.append(TemplateError(path, message))
        inner = _children_scope(node, scope)
        self.nodes(node.children, inner, path, depth + (1 if spec.container else 0), "children")
        if node.orelse:
            self.nodes(node.orelse, scope, path, depth + 1, "else")


def template_errors(spec: ReportSpec, project) -> list[TemplateError]:
    """Erreurs d'un arbre de blocs, avec le chemin de chaque bloc (vide si l'arbre est valide)."""
    checker = _Checker(spec, project)
    checker.nodes(spec.body or [], {}, "body", 0)
    return checker.errors


def error_paths(errors: Iterable[TemplateError]) -> dict[str, list[str]]:
    """Messages d'erreur par chemin de bloc."""
    out: dict[str, list[str]] = {}
    for err in errors:
        out.setdefault(err.path, []).append(err.message)
    return out


def spec_from_sections(spec: ReportSpec) -> ReportSpec:
    """Rapport conçu équivalent à un rapport à sections : une section prédéfinie par section."""
    body = [Node("predefined", {"section": sec.to_dict()}) for sec in spec.sections]
    return ReportSpec(spec.name, spec.title, spec.author, spec.logo, spec.format, spec.output, [],
                      spec.page or PageLayout(), body)

