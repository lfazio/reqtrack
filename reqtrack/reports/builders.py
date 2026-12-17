"""Constructeurs de section et construction des rapports (SDD_REQTRACK_FR_0350_a).

Chaque type de section est enregistré dans ``SECTION_BUILDERS`` avec ses colonnes, ses
options (descripteurs ``ParamSpec`` utilisés par l'assistant de l'IHM) et une fonction
``func(ctx, section_spec, options) -> Section``. Les constructeurs ne lisent que le résultat
d'analyse (et, pour ``diff``, l'instantané désigné) : ils n'accèdent jamais aux documents.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable

from ..compat import yaml_error_types
from ..core.checks import ParamSpec
from ..core.conformity import level_class
from ..core.graph import OBSOLETE, UNKNOWN
from ..core.impact import diff_snapshot, downstream, load_snapshot, upstream
from ..core.model import Derivation, Element, Link
from ..core.overview import graph_layout, graph_svg
from ..core.richtext import document_outline, element_blocks, flat_text, strip_style, uses_style_prefix
from ..core.vv import Verdict, VStatus
from ..errors import ReportError, ReqtrackError
from ..i18n import MESSAGES, tr
from .model import (COVERAGE_FILTERS, FORMATS, FlowElement, FlowHeading, PageLayout, ReportData, ReportSpec, RichText,
                    Section, SectionSpec, Table)

OK, KO, WARN = "ok", "ko", "warn"
VSTATUS_ROW = {VStatus.VERIFIED: OK, VStatus.FAILED: KO, VStatus.NOT_TESTED: KO,
               VStatus.NOT_RUN: WARN, VStatus.NOT_APPLICABLE: None}
VERDICT_ROW = {Verdict.PASSED: OK, Verdict.FAILED: KO, Verdict.NOT_RUN: WARN, Verdict.NOT_APPLICABLE: None}
SEVERITY_ROW = {"error": KO, "warning": WARN, "info": None}
DERIVATION_ROW = {Derivation.TRACED: OK, Derivation.DERIVED_JUSTIFIED: OK, Derivation.INCONSISTENT: WARN,
                  Derivation.DERIVED_UNJUSTIFIED: KO, Derivation.DERIVED_UNDECLARED: KO}

ELEMENT_COLUMNS = ("doc", "id", "title", "text", "location", "references", "covered_by", "vstatus",
                   "derivation", "derived_justification", "section", "revisions")
ATTR = "attr:"
TEST_ATTR = "test_attr:"
RESULT_ATTR = "result_attr:"
STATUS_NAMES = tuple(VStatus.__members__) + tuple(n for n in Verdict.__members__ if n not in VStatus.__members__)
DERIVATION_NAMES = tuple(Derivation.__members__)


# --------------------------------------------------------------------------- registre
@dataclass
class SectionType:
    kind: str
    func: Callable[["BuildContext", SectionSpec, dict], Section]
    columns: tuple[str, ...] = ()
    default_columns: tuple[str, ...] = ()
    prefixes: tuple[str, ...] = ()
    options: list[ParamSpec] = field(default_factory=list)
    description: str = ""
    filters: bool = False

    def accepts(self, column: str) -> bool:
        return column in self.columns or any(column.startswith(p) and len(column) > len(p) for p in self.prefixes)

    def option(self, name: str) -> ParamSpec | None:
        return next((o for o in self.options if o.name == name), None)


SECTION_BUILDERS: dict[str, SectionType] = {}


def register_section(kind: str, func, columns: Iterable[str] = (), default_columns: Iterable[str] | None = None,
                     prefixes: Iterable[str] = (), options: Iterable[ParamSpec] = (), description: str = "",
                     filters: bool = False) -> None:
    columns = tuple(columns)
    SECTION_BUILDERS[kind] = SectionType(kind, func, columns, tuple(default_columns or columns), tuple(prefixes),
                                         list(options), description, filters)


# --------------------------------------------------------------------------- contexte
class BuildContext:
    def __init__(self, result, now: datetime | None = None) -> None:
        self.result = result
        self.graph = result.graph
        self.vv = result.vv
        self.project = result.project
        self.now = now or datetime.now()

    def documents(self, sec: SectionSpec, role: str | None = None) -> list[str]:
        aliases = sec.documents or self.graph.doc_order
        return [a for a in aliases if role is None or self.graph.role(a) == role]

    def elements(self, sec: SectionSpec, role: str | None = None) -> list[Element]:
        return [e for a in self.documents(sec, role) for e in self.graph.elements(a)]

    def links(self, sec: SectionSpec) -> list[Link]:
        links = self.project.links
        if sec.links:
            return [l for l in links if l.label in sec.links]
        if sec.documents:
            return [l for l in links if l.upstream in sec.documents]
        return list(links)

    def coverage_state(self, e: Element, links: list[Link] | None = None) -> str | None:
        """``covered`` / ``uncovered`` selon les liens aval du document, None sans lien aval."""
        targets = {(l.downstream, l.kind) for l in (links if links is not None else self.project.links)
                   if l.upstream == e.doc}
        if not targets:
            return None
        hit = any((edge.down.doc, edge.kind) in targets for edge in self.graph.down_edges.get(e.key, []))
        return "covered" if hit else "uncovered"

    def status(self, key: tuple):
        return self.vv.status(key)


# --------------------------------------------------------------------------- utilitaires
def _title(sec: SectionSpec) -> str:
    return sec.title or tr(f"report.section.{sec.kind}")


def header_label(column: str) -> str:
    for prefix in (ATTR, TEST_ATTR, RESULT_ATTR):
        if column.startswith(prefix):
            return column[len(prefix):]
    return tr(f"report.col.{column}")


def natural_key(value: Any) -> list:
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.casefold()) for t in re.split(r"(\d+)", str(value))]


def sort_records(records: list[dict], keys: Iterable[str]) -> list[dict]:
    """Tri stable multi-clés ; préfixe ``-`` = ordre décroissant ; tri naturel."""
    for key in reversed(list(keys)):
        name = key[1:] if key.startswith("-") else key
        records.sort(key=lambda r: natural_key(r.get(name, "")), reverse=key.startswith("-"))
    return records


def _cell(value: Any) -> str:
    """Valeur de cellule : texte, contenu riche conservé (``RichText``)."""
    return value if isinstance(value, RichText) else str(value)


def make_table(records: list[dict], columns: Iterable[str], title: str = "") -> Table:
    columns = list(columns)
    return Table([header_label(c) for c in columns], [[_cell(r.get(c, "")) for c in columns] for r in records],
                 [r.get("_status") for r in records], title=title)


def _status_label(status) -> str:
    return status.label if status is not None else ""


def _row_for_status(status) -> str | None:
    if isinstance(status, VStatus):
        return VSTATUS_ROW[status]
    if isinstance(status, Verdict):
        return VERDICT_ROW[status]
    return None


def _ref_label(ref) -> str:
    if ref.status == OBSOLETE and ref.current:
        return f"{ref.target} → {ref.current}"
    if ref.status == UNKNOWN:
        return f"{ref.target} (?)"
    return ref.target


def element_value(ctx: BuildContext, e: Element, column: str) -> str:
    if column.startswith(ATTR):
        return "; ".join(e.values(column[len(ATTR):]))
    if column == "doc":
        return e.doc
    if column == "id":
        return e.id
    if column == "title":
        return e.title
    if column == "text":
        return rich_text(ctx, e)
    if column == "location":
        return e.location.label()
    if column == "references":
        return ", ".join(_ref_label(r) for r in e.references)
    if column == "covered_by":
        return ", ".join(dict.fromkeys(c.id for c in ctx.graph.children(e.key)))
    if column == "vstatus":
        return _status_label(ctx.status(e.key))
    if column == "derivation":
        return e.derivation.value if e.derivation else ""
    if column == "section":
        return e.section
    if column == "revisions":
        if not e.revisions:
            return ""
        return f"{e.revisions} ({', '.join(e.revision_authors)})" if e.revision_authors else str(e.revisions)
    if column == "derived_justification":
        dt = ctx.graph.doc_type(e.doc)
        attr = dt.derived.justification_attribute if dt and dt.derived else None
        return e.attr(attr) if attr else ""
    return ""


def rich_text(ctx: BuildContext, e: Element, plain_style: bool = False) -> str:
    """Texte d'un élément : ``RichText`` (texte à plat, blocs et images) s'il a un contenu riche,
    sinon son texte, comme avant le contenu riche (SDD_REQTRACK_FR_0730_a). ``plain_style`` retire
    les préfixes de style (présentation des documents)."""
    if not e.rich:
        return strip_style(e.text).strip() if plain_style else e.text.strip()
    flat = flat_text(e).strip()
    return RichText(strip_style(flat) if plain_style else flat, element_blocks(e, plain_style),
                    getattr(ctx.result, "images", None))


def _element_columns(names: Iterable[str]) -> list[str]:
    return [n for n in names if n in ELEMENT_COLUMNS or n.startswith(ATTR)]


def element_record(ctx: BuildContext, e: Element, names: Iterable[str]) -> dict:
    return {n: element_value(ctx, e, n) for n in _element_columns(names)}


def _columns(sec: SectionSpec, stype: SectionType) -> list[str]:
    return list(sec.columns) or list(stype.default_columns)


def _needed(sec: SectionSpec, stype: SectionType) -> list[str]:
    """Colonnes affichées et clés de tri (les secondes peuvent ne pas être affichées)."""
    names = _columns(sec, stype)
    return names + [s.lstrip("-") for s in sec.sort if s.lstrip("-") not in names]


def apply_filters(ctx: BuildContext, elements: Iterable[Element], sec: SectionSpec) -> list[Element]:
    f = sec.filters
    id_re = re.compile(f.id_regex) if f.id_regex else None
    title_re = re.compile(f.title_regex) if f.title_regex else None
    text_re = re.compile(f.text_regex) if f.text_regex else None
    section_re = re.compile(f.section_regex) if f.section_regex else None
    attr_re = {name: re.compile(p) for name, p in f.attributes.items()}
    links = ctx.links(sec) if sec.links else None
    out = []
    for e in elements:
        if id_re and not id_re.search(e.id):
            continue
        if title_re and not title_re.search(e.title):
            continue
        if text_re and not text_re.search(e.text):
            continue
        if section_re and not section_re.search(e.section):
            continue
        if any(not any(p.search(v) for v in e.values(name)) for name, p in attr_re.items()):
            continue
        if f.coverage != "all" and ctx.coverage_state(e, links) != f.coverage:
            continue
        if f.vstatus:
            status = ctx.status(e.key)
            if status is None or status.name not in f.vstatus:
                continue
        if f.derivation and (e.derivation is None or e.derivation.name not in f.derivation):
            continue
        out.append(e)
    return out


def _empty(section: Section, records: list) -> Section:
    if not records:
        section.paragraphs.append(tr("report.para.empty"))
    return section


# --------------------------------------------------------------------------- constructeurs
def build_summary(ctx: BuildContext, sec: SectionSpec, opts: dict) -> Section:
    r, g, stype = ctx.result, ctx.graph, SECTION_BUILDERS[sec.kind]
    paragraphs = [
        tr("report.para.summary", date=r.started.strftime("%Y-%m-%d %H:%M"),
           elements=sum(len(g.elements(a)) for a in g.doc_order), documents=len(ctx.project.documents),
           links=len(ctx.project.links), duration=f"{r.duration:.2f}"),
        tr("report.para.issues", error=r.count("error"), warning=r.count("warning"), info=r.count("info")),
    ]
    stats = {s.alias: s for s in r.doc_stats}
    records = []
    for alias in ctx.documents(sec):
        doc, dt, st = ctx.project.document(alias), g.doc_type(alias), stats.get(alias)
        error = r.doc_errors.get(alias, "")
        records.append({"doc": alias, "path": doc.path if doc else "", "type": doc.type if doc else "",
                        "role": dt.role if dt else "", "elements": str(len(g.document_elements(alias))),
                        "duration": f"{st.duration:.3f}" if st else "",
                        "cache": tr("report.value.yes" if st and st.from_cache else "report.value.no"),
                        "error": error, "_status": KO if error else None})
    sort_records(records, sec.sort)
    return Section(_title(sec), sec.kind, paragraphs,
                   [make_table(records, _columns(sec, stype), tr("report.table.documents"))])


def build_coverage(ctx, sec, opts):
    stype = SECTION_BUILDERS[sec.kind]
    records = []
    for group, combined in ctx.graph.coverage_groups(ctx.links(sec)):
        rows = [ctx.result.coverage.get(link.label) or ctx.graph.coverage(link) for link in group]
        if len(group) > 1:              # documents aval d'un même amont et d'une même nature, ensemble
            rows.append(combined)
        for cov in rows:
            link = cov.link
            status = OK if cov.ratio == 1.0 else (KO if cov.covered == 0 else WARN)
            records.append({"link": f"{link.downstream} → {link.upstream}", "downstream": link.downstream,
                            "upstream": link.upstream, "kind": link.kind, "total": str(cov.total),
                            "covered": str(cov.covered), "uncovered": str(cov.total - cov.covered),
                            "percent": f"{cov.percent:.1f}", "_status": status})
    sort_records(records, sec.sort)
    return _empty(Section(_title(sec), sec.kind, [], [make_table(records, _columns(sec, stype))]), records)


def build_matrix(ctx, sec, opts):
    stype, g = SECTION_BUILDERS[sec.kind], ctx.graph
    section = Section(_title(sec), sec.kind, landscape=bool(opts.get("landscape")))
    for link in ctx.links(sec):
        title = f"{link.downstream} → {link.upstream} ({link.kind})"
        ups = apply_filters(ctx, g.elements(link.upstream), sec)

        def downs_of(e):
            return [edge.down for edge in g.down_edges.get(e.key, [])
                    if edge.down.doc == link.downstream and edge.kind == link.kind]
        if opts.get("layout") == "grid":
            cols = [d for d in g.elements(link.downstream)
                    if any(edge.up.doc == link.upstream and edge.kind == link.kind
                           for edge in g.up_edges.get(d.key, []))]
            mark = tr("report.value.mark")
            rows, status = [], []
            for e in ups:
                linked = {d.key for d in downs_of(e)}
                rows.append([e.id] + [mark if d.key in linked else "" for d in cols])
                status.append(OK if linked else KO)
            section.tables.append(Table([tr("report.col.upstream")] + [d.id for d in cols], rows, status,
                                        title=title))
            continue
        records = []
        for e in ups:
            downs = downs_of(e)
            records.append({"upstream": e.id, "title": e.title,
                            "downstream": ", ".join(dict.fromkeys(d.id for d in downs)),
                            "status": tr("report.value.covered" if downs else "report.value.uncovered"),
                            "_status": OK if downs else KO})
        sort_records(records, sec.sort)
        section.tables.append(make_table(records, _columns(sec, stype), title))
    return _empty(section, section.tables)


def build_uncovered(ctx, sec, opts):
    stype = SECTION_BUILDERS[sec.kind]
    names = _needed(sec, stype)
    records = []
    for _group, cov in ctx.graph.coverage_groups(ctx.links(sec)):   # couverts par aucun document du groupe
        link = cov.link
        for e in apply_filters(ctx, cov.uncovered, sec):
            records.append({"link": f"{link.downstream} → {link.upstream}", "kind": link.kind,
                            **element_record(ctx, e, names), "_status": KO})
    sort_records(records, sec.sort)
    return _empty(Section(_title(sec), sec.kind, [], [make_table(records, _columns(sec, stype))]), records)


def build_elements(ctx, sec, opts):
    stype = SECTION_BUILDERS[sec.kind]
    names = _needed(sec, stype)
    mode = opts.get("row_status") or "vstatus"
    records = []
    for e in apply_filters(ctx, ctx.elements(sec), sec):
        rec = element_record(ctx, e, names)
        if mode == "vstatus":
            rec["_status"] = _row_for_status(ctx.status(e.key))
        elif mode == "coverage":
            state = ctx.coverage_state(e)
            rec["_status"] = None if state is None else (OK if state == "covered" else KO)
        elif mode == "derivation":
            rec["_status"] = DERIVATION_ROW.get(e.derivation) if e.derivation else None
        records.append(rec)
    sort_records(records, sec.sort)
    return _empty(Section(_title(sec), sec.kind, [], [make_table(records, _columns(sec, stype))]), records)


def build_issues(ctx, sec, opts):
    stype, f = SECTION_BUILDERS[sec.kind], sec.filters
    severities = opts.get("severities") or []
    id_re = re.compile(f.id_regex) if f.id_regex else None
    text_re = re.compile(f.text_regex) if f.text_regex else None
    records = []
    for issue in ctx.result.issues:
        if severities and issue.severity not in severities:
            continue
        if sec.documents and issue.doc not in sec.documents:
            continue
        if id_re and not id_re.search(issue.element):
            continue
        if text_re and not text_re.search(issue.message):
            continue
        records.append({"severity": tr(f"report.sev.{issue.severity}"), "code": issue.code, "doc": issue.doc,
                        "element": issue.element, "location": issue.location.label() if issue.location else "",
                        "message": issue.message, "check": issue.check,
                        "_status": SEVERITY_ROW.get(issue.severity)})
    sort_records(records, sec.sort)
    return _empty(Section(_title(sec), sec.kind, [], [make_table(records, _columns(sec, stype))]), records)


def _attrs_of(e: Element | None, prefix: str, names: Iterable[str]) -> dict:
    return {n: "; ".join(e.values(n[len(prefix):])) if e else "" for n in names if n.startswith(prefix)}


def build_verification_matrix(ctx, sec, opts):
    stype, g, vv = SECTION_BUILDERS[sec.kind], ctx.graph, ctx.vv
    names = _needed(sec, stype)
    docs = [a for a in ctx.documents(sec, "exigence") if any(l.kind == "vérifie" for l in g.downstreams.get(a, []))]
    records = []
    for e in apply_filters(ctx, [e for a in docs for e in g.elements(a)], sec):
        base = element_record(ctx, e, names)
        tests = g.children(e.key, "vérifie")
        if not tests:
            records.append({**base, **_attrs_of(None, TEST_ATTR, names), **_attrs_of(None, RESULT_ATTR, names),
                            "_status": KO})
        for t in tests:
            res, verdict = vv.selected_result.get(t.key), vv.test_status.get(t.key)
            records.append({**base, "test": t.id, "test_title": t.title,
                            "result": f"{res.doc}:{res.id}" if res else "", "verdict": _status_label(verdict),
                            **_attrs_of(t, TEST_ATTR, names), **_attrs_of(res, RESULT_ATTR, names),
                            "_status": VERDICT_ROW.get(verdict, WARN)})
    sort_records(records, sec.sort)
    return _empty(Section(_title(sec), sec.kind, [], [make_table(records, _columns(sec, stype))]), records)


def _percent(part: int, total: int) -> str:
    return f"{(100.0 * part / total) if total else 100.0:.1f}"


def build_vv_summary(ctx, sec, opts):
    g, vv = ctx.graph, ctx.vv
    req, tests = [], []
    for alias in ctx.documents(sec, "exigence"):
        c = Counter(vv.req_status.get(e.key, VStatus.NOT_TESTED) for e in g.elements(alias))
        total = sum(c.values())
        bad = c[VStatus.FAILED] + c[VStatus.NOT_TESTED]
        good = c[VStatus.VERIFIED] + c[VStatus.NOT_APPLICABLE]
        req.append({"doc": alias, "total": str(total), "verified": str(c[VStatus.VERIFIED]),
                    "failed": str(c[VStatus.FAILED]), "not_run": str(c[VStatus.NOT_RUN]),
                    "not_applicable": str(c[VStatus.NOT_APPLICABLE]), "not_tested": str(c[VStatus.NOT_TESTED]),
                    "percent": _percent(c[VStatus.VERIFIED], total),
                    "_status": KO if bad else (OK if good == total else WARN)})
    for alias in ctx.documents(sec, "test"):
        c = Counter(vv.test_status.get(e.key, Verdict.NOT_RUN) for e in g.elements(alias))
        total = sum(c.values())
        tests.append({"doc": alias, "total": str(total), "passed": str(c[Verdict.PASSED]),
                      "failed": str(c[Verdict.FAILED]), "not_run": str(c[Verdict.NOT_RUN]),
                      "not_applicable": str(c[Verdict.NOT_APPLICABLE]), "percent": _percent(c[Verdict.PASSED], total),
                      "_status": KO if c[Verdict.FAILED] else
                      (OK if c[Verdict.PASSED] + c[Verdict.NOT_APPLICABLE] == total else WARN)})
    propagate = tr("report.value.yes" if ctx.project.setting("propagate_status") else "report.value.no")
    tables = [make_table(req, ("doc", "total", "verified", "failed", "not_run", "not_applicable", "not_tested",
                               "percent"), tr("report.table.requirements")),
              make_table(tests, ("doc", "total", "passed", "failed", "not_run", "not_applicable", "percent"),
                         tr("report.table.tests"))]
    return Section(_title(sec), sec.kind, [tr("report.para.vv", propagate=propagate)], tables)


def build_failed_tests(ctx, sec, opts):
    stype, g, vv = SECTION_BUILDERS[sec.kind], ctx.graph, ctx.vv
    names = _needed(sec, stype)
    statuses = opts.get("statuses") or ["FAILED", "NOT_RUN"]
    records = []
    for t in apply_filters(ctx, ctx.elements(sec, "test"), sec):
        verdict = vv.test_status.get(t.key, Verdict.NOT_RUN)
        if verdict.name not in statuses:
            continue
        res = vv.selected_result.get(t.key)
        dt = g.doc_type(res.doc) if res else None
        skip = dt.verdict_attribute if dt else None
        attrs = "; ".join(f"{k} : {', '.join(v)}" for k, v in (res.attributes.items() if res else []) if k != skip)
        records.append({**element_record(ctx, t, names), "verdict": verdict.label,
                        "result": f"{res.doc}:{res.id}" if res else "", "result_attributes": attrs,
                        **_attrs_of(res, RESULT_ATTR, names), "_status": VERDICT_ROW[verdict]})
    sort_records(records, sec.sort)
    return _empty(Section(_title(sec), sec.kind, [], [make_table(records, _columns(sec, stype))]), records)


def resolve_element(ctx: BuildContext, value: str) -> tuple[str, str]:
    """``DOC:ID`` ou ``ID`` (s'il est unique dans le projet)."""
    value = str(value).strip()
    if ":" in value:
        key = tuple(value.split(":", 1))
        if ctx.graph.element(key) is not None:
            return key
    matches = [e.key for e in ctx.graph.elements() if e.id == value]
    if len(matches) == 1:
        return matches[0]
    raise ReportError(tr("report.error.element", element=value))


def build_impact(ctx, sec, opts):
    stype = SECTION_BUILDERS[sec.kind]
    key = resolve_element(ctx, opts["element"])
    root_el = ctx.graph.element(key)
    direction = opts.get("direction") or "down"
    depth = opts.get("max_depth")
    records = []

    def walk(node, label):
        for child in node.children:
            e = child.element
            status = ctx.status(e.key)
            records.append({"direction": label, "depth": str(child.depth), "kind": child.kind or "",
                            "doc": e.doc, "id": e.id, "title": e.title, "location": e.location.label(),
                            "vstatus": _status_label(status), "_status": _row_for_status(status)})
            walk(child, label)
    for name, func in (("down", downstream), ("up", upstream)):
        if direction in (name, "both"):
            walk(func(ctx.graph, key, depth)[0], tr(f"report.value.{name}"))
    para = tr("report.para.impact", element=f"{key[0]}:{key[1]}", title=root_el.title)
    return _empty(Section(_title(sec), sec.kind, [para], [make_table(records, _columns(sec, stype))]), records)


def resolve_input(ctx: BuildContext, value: str) -> Path:
    """Chemin absolu, relatif au répertoire courant s'il existe, sinon relatif au projet."""
    path = Path(str(value)).expanduser()
    if path.is_absolute() or path.exists():
        return path
    return Path(ctx.project.base_dir) / path


def build_diff(ctx, sec, opts):
    stype = SECTION_BUILDERS[sec.kind]
    path = resolve_input(ctx, opts["snapshot"])
    try:
        snapshot = load_snapshot(path)
    except (OSError, ReqtrackError, *yaml_error_types()) as exc:
        raise ReportError(tr("report.error.snapshot", path=path, error=exc)) from exc
    d = diff_snapshot(ctx.result, snapshot)
    old = snapshot.get("elements") or {}

    def title_of(key):
        e = ctx.graph.element(key)
        return e.title if e else str(((old.get(key[0]) or {}).get(key[1]) or {}).get("title", ""))
    records = []
    for change, keys, status in (("added", d.added, OK), ("removed", d.removed, KO),
                                 ("modified", [k for k, _ in d.modified], WARN), ("impacted", d.impacted, WARN)):
        fields = dict(d.modified) if change == "modified" else {}
        for key in keys:
            records.append({"change": tr(f"report.value.{change}"), "doc": key[0], "id": key[1],
                            "title": title_of(key), "fields": ", ".join(fields.get(key, [])), "_status": status})
    sort_records(records, sec.sort)
    para = tr("report.para.diff", created=snapshot.get("created", ""), added=len(d.added), removed=len(d.removed),
              modified=len(d.modified), impacted=len(d.impacted))
    return Section(_title(sec), sec.kind, [para], [make_table(records, _columns(sec, stype))])


DERIVATION_COLUMNS = {Derivation.TRACED: "traced", Derivation.DERIVED_JUSTIFIED: "justified",
                      Derivation.DERIVED_UNJUSTIFIED: "unjustified", Derivation.DERIVED_UNDECLARED: "undeclared",
                      Derivation.INCONSISTENT: "inconsistent"}


def build_derived(ctx, sec, opts):
    stype, g = SECTION_BUILDERS[sec.kind], ctx.graph
    # par défaut : documents d'exigences ayant un amont (la dérivation d'un cas de test n'a pas de sens)
    docs = [a for a in ctx.documents(sec, None if sec.documents else "exigence") if a in g.derivation_counts]
    counts = []
    for alias in docs:
        c = g.derivation_counts[alias]
        rec = {"doc": alias, **{col: str(c.get(d, 0)) for d, col in DERIVATION_COLUMNS.items()},
               "total": str(sum(c.values()))}
        bad = c.get(Derivation.DERIVED_UNJUSTIFIED, 0) + c.get(Derivation.DERIVED_UNDECLARED, 0)
        rec["_status"] = KO if bad else (WARN if c.get(Derivation.INCONSISTENT, 0) else OK)
        counts.append(rec)
    section = Section(_title(sec), sec.kind, [], [make_table(
        counts, ("doc", "traced", "justified", "unjustified", "undeclared", "inconsistent", "total"),
        tr("report.table.derived_counts"))])
    if opts.get("counts_only"):
        return section
    names = _needed(sec, stype)
    records = [{**element_record(ctx, e, names), "_status": DERIVATION_ROW.get(e.derivation)}
               for e in apply_filters(ctx, [e for a in docs for e in g.derived(a)], sec)]
    sort_records(records, sec.sort)
    section.tables.append(make_table(records, _columns(sec, stype), tr("report.table.derived_list")))
    return _empty(section, records)


def build_documents_graph(ctx, sec, opts):
    """Graphe des documents : liens et modificateurs en tableaux, image SVG pour le HTML."""
    layout = graph_layout(ctx.project, ctx.result)
    links, modifiers = [], []
    for edge in layout.edges:
        percent = edge.percent or 0.0
        status = OK if percent >= 100 else KO if not edge.covered else WARN
        if edge.dashed:
            modifiers.append({"doc": edge.downstream, "target": edge.upstream,
                              "blocks": str(len(ctx.graph.modifier_elements(edge.downstream))),
                              "completed": str(edge.covered), "total": str(edge.total),
                              "percent": f"{percent:.1f}", "_status": status})
        else:
            links.append({"downstream": edge.downstream, "upstream": edge.upstream, "kind": edge.kind,
                          "covered": str(edge.covered), "total": str(edge.total), "percent": f"{percent:.1f}",
                          "_status": status})
    tables = [make_table(links, ("downstream", "upstream", "kind", "covered", "total", "percent"),
                         tr("report.table.graph_links"))]
    if modifiers:
        tables.append(make_table(modifiers, ("doc", "target", "blocks", "completed", "total", "percent"),
                                 tr("report.table.graph_modifiers")))
    return Section(_title(sec), sec.kind, [tr("report.para.graph")], tables, figure=graph_svg(layout))


def build_document(ctx, sec, opts):
    """Présentation des documents (SDD_REQTRACK_FR_0730_a) : pour chaque document, ses titres et ses
    éléments dans l'ordre du document, avec leur contenu riche et, au choix, attributs et statuts."""
    aliases = [a for a in (list(opts.get("documents") or []) or ctx.documents(sec)) if a in ctx.graph.doc_order]
    show_attributes = _flag(opts.get("attributes", True))
    show_status = _flag(opts.get("status", True))
    flow: list = []
    for alias in aliases:
        outline = document_outline(ctx.result, alias)
        plain = uses_style_prefix(ctx.result, alias)
        kept = {e.key for e in apply_filters(ctx, outline.elements(), sec)}
        doc = ctx.project.document(alias)
        title = outline.label + (f" : {doc.description}" if doc is not None and doc.description else "")
        flow.append(FlowHeading(0, title))
        for node in outline.walk():
            if node.kind == "heading":
                flow.append(FlowHeading(node.level, node.label))
            elif node.kind == "element" and node.element.key in kept:
                e = node.element
                details: list[tuple[str, str]] = []
                if show_attributes:
                    details += [(name, "; ".join(values)) for name, values in e.all_attributes().items() if values]
                status = None
                if show_status:
                    st = ctx.status(e.key)
                    if st is not None:
                        details.append((tr("report.col.vstatus"), st.label))
                        status = _row_for_status(st)
                    if e.derivation and e.derivation is not Derivation.TRACED:
                        details.append((tr("report.col.derivation"), e.derivation.value))
                flow.append(FlowElement(e.id, e.title, rich_text(ctx, e, plain), details, status))
    section = Section(_title(sec), sec.kind, flow=flow)
    if not any(isinstance(item, FlowElement) for item in flow):
        section.paragraphs.append(tr("report.para.empty"))
    return section


CONFORMITY_COLUMNS = ("doc", "id", "title", "expected", "agreed", "gap", "comment", "date", "vstatus", "justification")
NO_AGREEMENT = "none"


def conformity_row_status(config, level: str) -> str | None:
    """Statut de ligne selon le niveau convenu : premier niveau ok, dernier niveau applicable (ou
    absence d'accord) ko, niveau intermédiaire warn, niveau non applicable sans statut."""
    return {"best": OK, "mid": WARN, "worst": KO, "none": KO, "na": None}[level_class(config, level)]


def build_conformity(ctx, sec, opts):
    """Matrice de conformité (SDD_REQTRACK_FR_0780_a) : synthèse et une ligne par exigence."""
    stype = SECTION_BUILDERS[sec.kind]
    config = ctx.project.conformity
    reports = getattr(ctx.result, "conformity", None) or {}
    section = Section(_title(sec), sec.kind, landscape=_flag(opts.get("landscape", True)))
    if config is None:
        section.paragraphs.append(tr("report.para.no_conformity"))
        return section
    aliases = [a for a in (sec.documents or config.documents) if a in reports]
    levels = [str(l) for l in (opts.get("levels") or [])]
    gaps_only = _flag(opts.get("gaps_only", False))
    names = _needed(sec, stype)
    summary_rows, records = [], []
    for alias in aliases:
        report = reports[alias]
        s = report.summary
        rate = "—" if s.rate is None else f"{s.rate:.1f} %"
        section.paragraphs.append(tr("report.para.conformity", doc=alias, total=s.total, rate=rate, gaps=s.gaps,
                                     missing=s.missing, compliant=s.compliant, verified=s.verified))
        for level in list(config.levels) + [""]:
            summary_rows.append({"doc": alias, "level": level or tr("report.value.unset"),
                                 "expected": str(s.expected.get(level, 0)), "agreed": str(s.agreed.get(level, 0)),
                                 "_status": conformity_row_status(config, level) if level else None})
        kept = {e.key for e in apply_filters(ctx, [r.element for r in report.rows], sec)}
        for row in report.rows:
            if row.key not in kept or (gaps_only and not row.gap):
                continue
            if levels and (row.agreed or NO_AGREEMENT) not in levels:
                continue
            records.append({**element_record(ctx, row.element, names), "expected": row.expected,
                            "agreed": row.agreed, "gap": tr("report.value.yes") if row.gap else "",
                            "comment": row.comment, "date": row.date, "justification": row.justification.text(),
                            "_status": conformity_row_status(config, row.agreed)})
    sort_records(records, sec.sort)
    section.tables.append(make_table(summary_rows, ("doc", "level", "expected", "agreed"),
                                     tr("report.table.conformity_summary")))
    section.tables.append(make_table(records, _columns(sec, stype), tr("report.table.conformity_matrix")))
    return _empty(section, records)


def _flag(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "non", "no", "off", "")
    return bool(value)


# --------------------------------------------------------------------------- enregistrement
_EL = ELEMENT_COLUMNS
register_section("summary", build_summary,
                 ("doc", "path", "type", "role", "elements", "duration", "cache", "error"),
                 description="Synthèse de l'analyse : documents, éléments et anomalies.")
register_section("coverage", build_coverage,
                 ("link", "downstream", "upstream", "kind", "total", "covered", "uncovered", "percent"),
                 ("link", "kind", "total", "covered", "uncovered", "percent"),
                 description="Couverture de chaque lien.")
register_section("matrix", build_matrix, ("upstream", "title", "downstream", "status"),
                 options=[ParamSpec("layout", "choice", False, "list", ("list", "grid")),
                          ParamSpec("landscape", "bool", False, True)],
                 description="Matrice de traçabilité amont → aval par lien.", filters=True)
register_section("uncovered", build_uncovered, ("link", "kind") + _EL, ("link", "doc", "id", "title", "location"),
                 (ATTR,), description="Éléments amont non couverts, par lien.", filters=True)
register_section("elements", build_elements, _EL,
                 ("doc", "id", "title", "location", "references", "covered_by", "vstatus", "derivation"), (ATTR,),
                 [ParamSpec("row_status", "choice", False, "vstatus", ("vstatus", "coverage", "derivation", "none"))],
                 "Liste d'éléments : colonnes, filtres et tri au choix.", filters=True)
register_section("issues", build_issues, ("severity", "code", "doc", "element", "location", "message", "check"),
                 ("severity", "code", "doc", "element", "location", "message"),
                 options=[ParamSpec("severities", "list", False, [])],
                 description="Anomalies de l'analyse.")
register_section("verification_matrix", build_verification_matrix,
                 _EL + ("test", "test_title", "result", "verdict"),
                 ("doc", "id", "title", "test", "verdict", "result", "vstatus"), (ATTR, TEST_ATTR, RESULT_ATTR),
                 description="Exigence → cas de test → résultat → verdict.", filters=True)
register_section("vv_summary", build_vv_summary, description="Statuts de vérification par document.")
register_section("failed_tests", build_failed_tests, _EL + ("verdict", "result", "result_attributes"),
                 ("doc", "id", "title", "verdict", "result", "result_attributes"), (ATTR, RESULT_ATTR),
                 [ParamSpec("statuses", "list", False, ["FAILED", "NOT_RUN"])],
                 "Cas de test en échec ou non exécutés.", filters=True)
register_section("impact", build_impact,
                 ("direction", "depth", "kind", "doc", "id", "title", "location", "vstatus"),
                 ("direction", "depth", "kind", "doc", "id", "title", "vstatus"),
                 options=[ParamSpec("element", "element"),
                          ParamSpec("direction", "choice", False, "down", ("down", "up", "both")),
                          ParamSpec("max_depth", "int", False, None)],
                 description="Éléments impactés par un élément (aval et/ou amont).")
register_section("diff", build_diff, ("change", "doc", "id", "title", "fields"),
                 options=[ParamSpec("snapshot", "path")],
                 description="Différences avec un instantané et éléments impactés.")
register_section("documents_graph", build_documents_graph,
                 description="Graphe des documents : liens, couverture et documents modificateurs.")
register_section("document", build_document,
                 options=[ParamSpec("documents", "list", False, []),
                          ParamSpec("attributes", "bool", False, True),
                          ParamSpec("status", "bool", False, True)],
                 description="Présentation des documents : titres et éléments dans l'ordre du document.",
                 filters=True)
register_section("conformity", build_conformity, CONFORMITY_COLUMNS,
                 ("id", "title", "expected", "agreed", "gap", "vstatus", "comment", "justification"), (ATTR,),
                 [ParamSpec("levels", "list", False, []), ParamSpec("gaps_only", "bool", False, False),
                  ParamSpec("landscape", "bool", False, True)],
                 "Matrice de conformité : niveaux attendu et convenu, écarts et justification.", filters=True)
register_section("derived", build_derived, _EL, ("doc", "id", "title", "derivation", "derived_justification", "location"),
                 (ATTR,), [ParamSpec("counts_only", "bool", False, False)],
                 "Décomptes de dérivation par document et liste des éléments dérivés.", filters=True)


# --------------------------------------------------------------------------- validation et construction
def _check_regex(pattern: str, field_name: str, ctx_kw: dict, errors: list[str]) -> None:
    try:
        re.compile(pattern)
    except re.error as exc:
        errors.append(tr("report.error.regex", field=field_name, error=exc, **ctx_kw))


def _coerce(option: ParamSpec, value: Any) -> Any:
    if value is None:
        return None
    if option.kind == "int":
        return int(value)
    if option.kind == "bool":
        if isinstance(value, bool):
            return value
        if str(value).strip().lower() in ("1", "true", "oui", "yes", "vrai", "on"):
            return True
        if str(value).strip().lower() in ("0", "false", "non", "no", "faux", "off", ""):
            return False
        raise ValueError(tr("report.error.bool", value=repr(value)))
    if option.kind == "list":
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return [str(v) for v in value]
    if option.kind == "choice" and option.choices and value not in option.choices:
        raise ValueError(tr("report.error.choice", choices=", ".join(map(str, option.choices))))
    return str(value)


def spec_errors(spec: ReportSpec, project, formats: Iterable[str] = FORMATS) -> list[str]:
    """Erreurs de cohérence d'une spécification avec le projet (vide si valide)."""
    formats = list(formats)
    errors: list[str] = []
    if spec.format and spec.format not in formats:
        errors.append(tr("report.error.format", format=spec.format, expected=", ".join(formats)))
    if spec.view and project.view(spec.view) is None:
        errors.append(tr("view.unknown", name=spec.view, names=", ".join(v.name for v in project.views) or "—"))
    if spec.designed:
        from .template import template_errors   # import différé : le moteur s'appuie sur ce module
        errors += [str(e) for e in template_errors(spec, project)]
        return errors
    aliases = {d.alias for d in project.documents}
    labels = {l.label for l in project.links}
    for index, sec in enumerate(spec.sections, start=1):
        kw = {"index": index, "kind": sec.kind}
        stype = SECTION_BUILDERS.get(sec.kind)
        if stype is None:
            errors.append(tr("report.error.kind", **kw))
            continue
        errors += [tr("report.error.column", column=c, **kw) for c in sec.columns if not stype.accepts(c)]
        errors += [tr("report.error.sort", column=s, **kw) for s in sec.sort if not stype.accepts(s.lstrip("-"))]
        errors += [tr("report.error.document", alias=a, **kw) for a in sec.documents if a not in aliases]
        errors += [tr("report.error.link", link=l, **kw) for l in sec.links if l not in labels]
        f = sec.filters
        for name in ("id_regex", "title_regex", "text_regex", "section_regex"):
            if getattr(f, name):
                _check_regex(getattr(f, name), name, kw, errors)
        for attr, pattern in f.attributes.items():
            _check_regex(pattern, f"attributes.{attr}", kw, errors)
        if f.coverage not in COVERAGE_FILTERS:
            errors.append(tr("report.error.filter", field="coverage", value=f.coverage,
                             expected=", ".join(COVERAGE_FILTERS), **kw))
        for value in f.vstatus:
            if value not in STATUS_NAMES:
                errors.append(tr("report.error.filter", field="vstatus", value=value,
                                 expected=", ".join(STATUS_NAMES), **kw))
        for value in f.derivation:
            if value not in DERIVATION_NAMES:
                errors.append(tr("report.error.filter", field="derivation", value=value,
                                 expected=", ".join(DERIVATION_NAMES), **kw))
        for name, value in sec.options.items():
            option = stype.option(name)
            if option is None:
                continue
            try:
                _coerce(option, value)
            except (TypeError, ValueError) as exc:
                errors.append(tr("report.error.option", option=name, error=exc, **kw))
    return errors


def section_options(stype: SectionType, sec: SectionSpec, params: dict, index: int) -> dict:
    """Valeurs par défaut, puis options de la section, puis paramètres du contexte (déclarés)."""
    opts = {o.name: o.default for o in stype.options}
    opts.update(sec.options)
    opts.update({k: v for k, v in params.items() if stype.option(k) is not None})
    kw = {"index": index, "kind": sec.kind}
    for option in stype.options:
        try:
            opts[option.name] = _coerce(option, opts.get(option.name))
        except (TypeError, ValueError) as exc:
            raise ReportError(tr("report.error.option", option=option.name, error=exc, **kw)) from exc
        if option.required and opts[option.name] in (None, ""):
            raise ReportError(tr("report.error.param", param=option.name, **kw))
    return opts


def report_title(spec: ReportSpec) -> str:
    if spec.title:
        return spec.title
    key = f"report.preset.{spec.name}"
    return MESSAGES[key] if key in MESSAGES else (spec.name or tr("report.header.untitled"))


def build_report(result, spec: ReportSpec, context: dict | None = None, formats: Iterable[str] = FORMATS,
                 now: datetime | None = None, template=None) -> ReportData:
    """Construit les données d'un rapport ; ``context`` : paramètres des sections (ex. ``element``) ;
    ``template`` : modèle de document (``DocTemplate``) appliqué par les rendus."""
    project = result.project
    errors = spec_errors(spec, project, formats)
    if errors:
        raise ReportError("; ".join(errors))
    if spec.view:                       # rapport d'une vue filtrée : projection du résultat complet
        from ..core.views import apply_view
        try:
            result = apply_view(result, spec.view)
        except ReqtrackError as exc:
            raise ReportError(str(exc)) from exc
    ctx = BuildContext(result, now)
    params = dict(context or {})
    if spec.designed:
        from .template import Engine, global_values
        engine = Engine(result, spec, params, now=ctx.now)
        blocks = engine.run()
        return ReportData(report_header(spec, project, ctx.now, result.view), [], spec.page or PageLayout(), blocks,
                          template,
                          fields=global_values(result, spec, ctx.now))
    sections = []
    for index, sec in enumerate(spec.sections, start=1):
        stype = SECTION_BUILDERS[sec.kind]
        opts = section_options(stype, sec, params, index)
        try:
            sections.append(stype.func(ctx, sec, opts))
        except ReportError:
            raise
        except ReqtrackError as exc:
            raise ReportError(str(exc)) from exc
    data = ReportData(report_header(spec, project, ctx.now, result.view), sections, spec.page, template=template)
    if template is not None:
        from .template import global_values
        data.fields = global_values(result, spec, ctx.now)
    return data


def report_header(spec: ReportSpec, project, now: datetime, view=None) -> dict:
    """En-tête d'un rapport : titre, auteur, date, projet, version, logo et, pour un rapport d'une vue
    filtrée, nom de la vue (écrit seulement dans ce cas)."""
    logo = ""
    if spec.logo:
        path = Path(spec.logo).expanduser()
        path = path if path.is_absolute() else Path(project.base_dir) / path
        if not path.is_file():
            raise ReportError(tr("report.error.logo", path=path))
        logo = str(path)
    header = {"title": report_title(spec), "author": spec.author, "date": now.strftime("%Y-%m-%d %H:%M"),
              "project": project.name, "version": project.version, "logo": logo}
    if view is not None:
        header["view"] = view.name + (f" — {view.description}" if view.description else "")
    return header
