"""Anomalies et vérifications (SDD_REQTRACK_FR_0250_a, SDD_REQTRACK_FR_0260_a).

Les vérifications intégrées s'exécutent toujours ; les vérifications déclaratives sont
décrites dans le projet (``checks``) et enregistrées dans le registre ``CHECKS`` avec le
descripteur de leurs paramètres (utilisé par l'IHM pour construire le formulaire).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Iterable

from ..errors import ReqtrackError
from ..i18n import tr
from ..log import logger
from .graph import OBSOLETE, UNKNOWN, TraceGraph
from .model import CheckSpec, Derivation, Element, Location

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    doc: str
    element: str
    message: str
    location: Location | None = None
    check: str = ""

    def sort_key(self, doc_order: list[str]) -> tuple:
        pos = doc_order.index(self.doc) if self.doc in doc_order else len(doc_order)
        loc = self.location or Location()
        return (SEVERITY_ORDER.get(self.severity, 9), pos, loc.page or 0, loc.paragraph or 0,
                loc.line or 0, self.element, self.code)


def issue_for(element: Element, severity: str, code: str, message: str, check: str = "") -> Issue:
    return Issue(severity, code, element.doc, element.id, message, element.location, check)


# --------------------------------------------------------------------------- registre
@dataclass
class ParamSpec:
    name: str
    kind: str = "str"           # str | regex | list | bool | choice
    required: bool = True
    default: object = None
    choices: tuple = ()
    label: str = ""


@dataclass
class CheckType:
    kind: str
    func: Callable[["CheckContext", CheckSpec], Iterable[Issue]]
    params: list[ParamSpec] = field(default_factory=list)
    description: str = ""


CHECKS: dict[str, CheckType] = {}


def register_check(kind: str, func, params: Iterable[ParamSpec] = (), description: str = "") -> None:
    CHECKS[kind] = CheckType(kind, func, list(params), description)


@dataclass
class CheckContext:
    graph: TraceGraph
    vv: object = None

    @property
    def project(self):
        return self.graph.project

    def scope(self, spec: CheckSpec) -> list[Element]:
        """Éléments uniques des documents visés (tous si la liste est vide)."""
        docs = spec.documents or self.graph.doc_order
        return [e for alias in docs for e in self.graph.document_elements(alias)]


# --------------------------------------------------------------------------- intégrées
def builtin_issues(ctx: CheckContext) -> list[Issue]:
    g = ctx.graph
    issues: list[Issue] = []
    for alias, ids in g.duplicates.items():
        for ident in ids:
            for e in g.elements_by_doc[alias]:
                if e.id == ident:
                    issues.append(issue_for(e, "error", "duplicate_id", tr("issue.duplicate_id", id=ident)))
    for cycle in g.cycles:
        issues.append(Issue("error", "document_cycle", cycle[0], "",
                            tr("issue.document_cycle", cycle=" → ".join(cycle))))
    for e in g.elements():
        for ref in e.references:
            if ref.status == UNKNOWN:
                issues.append(issue_for(e, "error", "unknown_reference",
                                        tr("issue.unknown_reference", ref=ref.target, kind=ref.kind)))
            elif ref.status == OBSOLETE:
                issues.append(issue_for(e, "warning", "obsolete_reference",
                                        tr("issue.obsolete_reference", ref=ref.target, current=ref.current)))
    for m in g.modifier_elements():
        status, current = g.modification_status.get(m.key, (None, None))
        target = g.modifier_targets[m.doc]
        if status == UNKNOWN:
            issues.append(issue_for(m, "warning", "modifier_unknown",
                                    tr("issue.modifier_unknown", id=m.id, target=target)))
        elif status == OBSOLETE:
            issues.append(issue_for(m, "warning", "modifier_obsolete",
                                    tr("issue.modifier_obsolete", id=m.id, current=current, target=target)))
    # Un élément amont n'est non couvert que si aucun document aval du groupe (même amont, même
    # nature) ne le couvre ; un résultat manquant est signalé par test_without_result.
    links = [l for l in ctx.project.links if not (l.kind == "résultat" and g.role(l.upstream) == "test")]
    for group, cov in g.coverage_groups(links):
        if len(group) == 1:
            message = tr("issue.uncovered", downstream=group[0].downstream, kind=group[0].kind)
        else:
            message = tr("issue.uncovered_group", downstream=", ".join(l.downstream for l in group),
                         kind=group[0].kind)
        for e in cov.uncovered:
            issues.append(issue_for(e, "warning", "uncovered", message))
    scoped_derived = {a for c in _resolved_checks(ctx.project) if c.kind == "derived_justified"
                      for a in (c.documents or g.doc_order)}
    for alias in g.derivation_counts:
        for e in g.derived(alias):
            if e.derivation == Derivation.DERIVED_JUSTIFIED:
                issues.append(issue_for(e, "info", "derived", tr("issue.derived_justified")))
            elif e.derivation != Derivation.INCONSISTENT and alias not in scoped_derived:
                issues.append(issue_for(e, "info", "derived", tr("issue.derived_other", derivation=e.derivation.value)))
    for alias in g.doc_order:
        if g.role(alias) != "test" or not g.has_result_source(alias):
            continue
        for e in g.elements(alias):
            if not g.results(e.key):
                issues.append(issue_for(e, "warning", "test_without_result", tr("issue.test_without_result")))
    return issues


# --------------------------------------------------------------------------- déclaratives
def _split(values: list[str], pattern: str) -> set[str]:
    return {v.strip() for value in values for v in re.split(pattern, value) if v.strip()}


def check_id_pattern(ctx, spec):
    pat = re.compile(spec.params["pattern"])
    for e in ctx.scope(spec):
        if not pat.fullmatch(e.id):
            yield issue_for(e, spec.severity, "id_pattern", tr("issue.id_pattern", pattern=pat.pattern), spec.name)


def element_verdict(ctx, element: Element):
    """Verdict d'un élément d'après la table des verdicts du type de son document (None sans table)."""
    from .vv import match_verdict
    dt = ctx.graph.doc_type(element.doc)
    if dt is None or not dt.verdict_attribute:
        return None
    return match_verdict(dt, element.attr(dt.verdict_attribute))


def _names(value) -> list[str]:
    items = value if isinstance(value, (list, tuple, set)) else re.split(r"[,;\s]+", str(value or ""))
    return [str(v).strip().upper() for v in items if str(v).strip()]


def check_attribute_required(ctx, spec):
    """Attribut obligatoire ; avec ``when_attribute``, seulement pour les éléments dont une valeur de
    cet attribut correspond entièrement à ``when_pattern`` (par défaut : une valeur non vide) ; avec
    ``when_verdict``, seulement pour les éléments dont le verdict lu par la table des verdicts de leur
    type est l'un de ceux cités (par exemple FAILED : justification d'un échec, quelle qu'en soit la
    réponse)."""
    attr = spec.params["attribute"]
    when_attr = spec.params.get("when_attribute")
    when = re.compile(spec.params.get("when_pattern") or ".+")
    when_verdict = _names(spec.params.get("when_verdict"))
    for e in ctx.scope(spec):
        if when_attr and not any(when.fullmatch(v) for v in e.values(when_attr)):
            continue
        if when_verdict:
            verdict = element_verdict(ctx, e)
            if verdict is None or verdict.name not in when_verdict:
                continue
        if not e.attr(attr).strip():
            if when_verdict:
                message = tr("issue.attribute_required_verdict", attribute=attr, verdict=verdict.label)
            elif when_attr:
                message = tr("issue.attribute_required_when", attribute=attr, condition=when_attr, pattern=when.pattern)
            else:
                message = tr("issue.attribute_required", attribute=attr)
            yield issue_for(e, spec.severity, "attribute_required", message, spec.name)


def check_verdict_known(ctx, spec):
    """Verdict lisible : tout élément d'un document dont le type désigne un attribut verdict porte une
    réponse reconnue par la table des verdicts de ce type (réponses admises choisies par document)."""
    from .vv import admitted_answers
    for e in ctx.scope(spec):
        dt = ctx.graph.doc_type(e.doc)
        if dt is None or not dt.verdict_attribute:
            continue
        value = " ".join(e.attr(dt.verdict_attribute).split())
        if not value:
            yield issue_for(e, spec.severity, "verdict_missing",
                            tr("issue.verdict_missing", attribute=dt.verdict_attribute), spec.name)
        elif element_verdict(ctx, e) is None:
            yield issue_for(e, spec.severity, "verdict_unknown",
                            tr("issue.verdict_unknown", value=value, answers=admitted_answers(dt)), spec.name)


def check_attribute_pattern(ctx, spec):
    attr, pat = spec.params["attribute"], re.compile(spec.params["pattern"])
    for e in ctx.scope(spec):
        for value in e.values(attr):
            if not pat.fullmatch(value):
                yield issue_for(e, spec.severity, "attribute_pattern",
                                tr("issue.attribute_pattern", attribute=attr, value=value, pattern=pat.pattern), spec.name)


def check_attribute_values(ctx, spec):
    attr = spec.params["attribute"]
    allowed = [str(v) for v in spec.params["values"]]
    split = spec.params.get("split")
    for e in ctx.scope(spec):
        values = e.values(attr)
        values = sorted(_split(values, split)) if split else values
        for value in values:
            if value not in allowed:
                yield issue_for(e, spec.severity, "attribute_values",
                                tr("issue.attribute_values", attribute=attr, value=value, allowed=", ".join(allowed)), spec.name)


def check_reference_required(ctx, spec):
    kind = spec.params.get("kind")
    allow_derived = bool(spec.params.get("allow_derived", False))
    for e in ctx.scope(spec):
        if any(kind is None or r.kind == kind for r in e.references):
            continue
        if allow_derived and e.derivation == Derivation.DERIVED_JUSTIFIED:
            continue
        yield issue_for(e, spec.severity, "reference_required", tr("issue.reference_required"), spec.name)


def check_derived_justified(ctx, spec):
    for e in ctx.scope(spec):
        if e.derivation == Derivation.DERIVED_UNDECLARED:
            yield issue_for(e, spec.severity, "derived_undeclared", tr("issue.derived_undeclared"), spec.name)
        elif e.derivation == Derivation.DERIVED_UNJUSTIFIED:
            yield issue_for(e, spec.severity, "derived_unjustified", tr("issue.derived_unjustified"), spec.name)


def check_derived_consistency(ctx, spec):
    for e in ctx.scope(spec):
        if e.derivation == Derivation.INCONSISTENT:
            yield issue_for(e, spec.severity, "derived_inconsistent", tr("issue.derived_inconsistent"), spec.name)


def check_attribute_consistency(ctx, spec):
    p = spec.params
    attr, up_attr = p["attribute"], p["upstream_attribute"]
    split = p.get("split") or r"[,;\s]+"
    mode = p.get("mode", "subset")
    kind = p.get("kind")
    for e in ctx.scope(spec):
        values = _split(e.values(attr), split)
        if not values:
            continue
        for parent in ctx.graph.parents(e.key, kind):
            allowed = _split(parent.values(up_attr), split)
            if not allowed:
                continue
            ok = values <= allowed if mode == "subset" else bool(values & allowed)
            if not ok:
                yield issue_for(e, spec.severity, "attribute_consistency",
                                tr("issue.attribute_consistency", attribute=attr, values=", ".join(sorted(values)),
                                   parent=parent.id, upstream_attribute=up_attr,
                                   allowed=", ".join(sorted(allowed))), spec.name)


register_check("id_pattern", check_id_pattern, [ParamSpec("pattern", "regex")],
               "L'identifiant doit correspondre entièrement à l'expression.")
register_check("attribute_required", check_attribute_required,
               [ParamSpec("attribute"), ParamSpec("when_attribute", "str", False),
                ParamSpec("when_pattern", "regex", False), ParamSpec("when_verdict", "list", False)],
               "L'attribut doit être présent et non vide ; avec une condition, seulement pour les éléments "
               "dont l'attribut de condition correspond à l'expression, ou dont le verdict est l'un de ceux "
               "cités (PASSED, FAILED, NOT_RUN, NOT_APPLICABLE ; par exemple justification exigée si FAILED).")
register_check("attribute_pattern", check_attribute_pattern,
               [ParamSpec("attribute"), ParamSpec("pattern", "regex")],
               "Chaque valeur de l'attribut doit correspondre entièrement à l'expression.")
register_check("attribute_values", check_attribute_values,
               [ParamSpec("attribute"), ParamSpec("values", "list"), ParamSpec("split", "regex", False)],
               "Chaque valeur de l'attribut doit appartenir à la liste.")
register_check("verdict_known", check_verdict_known, [],
               "Le verdict de chaque résultat doit être présent et figurer parmi les réponses admises par "
               "la table des verdicts de son type.")
register_check("reference_required", check_reference_required,
               [ParamSpec("kind", "choice", False, None, ("couvre", "vérifie", "résultat")),
                ParamSpec("allow_derived", "bool", False, False)],
               "L'élément doit référencer au moins un élément amont.")
register_check("derived_justified", check_derived_justified, [],
               "Tout élément sans référence doit être déclaré dérivé et justifié.")
register_check("derived_consistency", check_derived_consistency, [],
               "Un élément déclaré dérivé ne doit pas référencer d'élément amont.")
register_check("attribute_consistency", check_attribute_consistency,
               [ParamSpec("attribute"), ParamSpec("upstream_attribute"),
                ParamSpec("split", "regex", False, r"[,;\s]+"),
                ParamSpec("mode", "choice", False, "subset", ("subset", "intersect")),
                ParamSpec("kind", "choice", False, None, ("couvre", "vérifie", "résultat"))],
               "Les valeurs de l'attribut doivent être cohérentes avec celles de l'élément amont.")


# --------------------------------------------------------------------------- exécution
def _resolved_checks(project) -> list[CheckSpec]:
    """Vérifications actives du projet, génériques résolues ; celles qui ne se résolvent pas sont
    omises (``run_checks`` les signale)."""
    from .library import resolve_check
    out = []
    for spec in project.checks:
        if not spec.enabled:
            continue
        try:
            out.append(resolve_check(project, spec))
        except ReqtrackError:
            continue
    return out


def check_label(spec: CheckSpec) -> str:
    """Nom affiché d'une vérification déclarée : son nom, à défaut la générique ou la nature."""
    return spec.name or spec.use or spec.kind


def enabled_summary(project) -> tuple[int, list[str]]:
    """Nombre de vérifications actives et noms des vérifications désactivées."""
    return (sum(1 for c in project.checks if c.enabled),
            [check_label(c) for c in project.checks if not c.enabled])


def run_checks(ctx: CheckContext) -> list[Issue]:
    """Vérifications intégrées puis déclaratives actives ; une vérification en échec devient une
    anomalie, une vérification désactivée n'est pas exécutée."""
    from .library import resolve_check
    issues = builtin_issues(ctx)
    for i, spec in enumerate(ctx.project.checks):
        if not spec.enabled:
            continue
        label = spec.name or spec.kind or spec.use
        try:
            spec = resolve_check(ctx.project, spec, f"checks[{i}]")
        except ReqtrackError as exc:
            issues.append(Issue("error", "check_failure", "", "", tr("issue.check_failure", check=label, error=exc),
                                check=label))
            continue
        label = spec.name or spec.kind
        check = CHECKS.get(spec.kind)
        if check is None:
            issues.append(Issue("error", "check_failure", "", "", tr("issue.check_unknown", check=label)))
            continue
        try:
            issues.extend(check.func(ctx, spec))
        except Exception as exc:
            logger.exception("vérification « %s » en échec", label)
            issues.append(Issue("error", "check_failure", "", "",
                                tr("issue.check_failure", check=label, error=f"{type(exc).__name__}: {exc}"),
                                check=label))
    order = ctx.graph.doc_order
    return sorted(issues, key=lambda x: x.sort_key(order))


# --------------------------------------------------------------------------- index pour les vues
def issues_by_element(graph, issues) -> dict[tuple[str, str], list[Issue]]:
    """Anomalies rangées par élément affiché (SDD_REQTRACK_FR_0250_a). Une anomalie d'un bloc de
    document modificateur est rangée sous le cas qu'il complète ; une anomalie sans élément, ou
    d'un élément introuvable, sous la clé ``(alias, "")`` de son document (le document modifié
    pour un modificateur). Chaque anomalie est rangée une fois, dans l'ordre reçu."""
    out: dict[tuple[str, str], list[Issue]] = {}
    for issue in issues:
        doc, element = issue.doc, issue.element
        target = graph.modifier_targets.get(doc)
        if target is not None:
            status = graph.modification_status.get((doc, element)) if element else None
            doc, element = target, (status[1] or "") if status else ""
        elif element and graph.element((doc, element)) is None:
            element = ""
        out.setdefault((doc, element), []).append(issue)
    return out


def worst_severity(issues) -> str:
    """Plus grave des sévérités des anomalies (``""`` s'il n'y en a aucune)."""
    return min((i.severity for i in issues), key=lambda s: SEVERITY_ORDER.get(s, 9), default="")


def severity_counts(issues) -> dict[str, int]:
    """Nombre d'anomalies par sévérité, de la plus grave à la moins grave, sévérités absentes omises."""
    counts: dict[str, int] = {}
    for issue in issues:
        counts[issue.severity] = counts.get(issue.severity, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: SEVERITY_ORDER.get(kv[0], 9)))
