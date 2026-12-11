"""Matrice de conformité (SDD_REQTRACK_FR_0740_a, SDD_REQTRACK_FR_0750_a, SDD_REQTRACK_FR_0760_a).

* niveau attendu : attribut capturé dans le document (le document n'est jamais modifié) ;
* niveau convenu avec le client : saisi dans REQTRACK et rangé, avec un commentaire et une date,
  dans le fichier des accords déclaré par le projet (``conformity.file``). Ce fichier n'est jamais
  un document : il n'est écrit que par la garde, après la protection des documents du projet ;
* justification construite à partir de la traçabilité (chaîne aval) et de la V&V (verdicts) ;
* synthèse par document et anomalies de conformité.

Fonctions pures du graphe et de la V&V, sans dépendance à l'IHM.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .. import SCHEMA_VERSION, guard
from ..compat import read_text, yaml_dump, yaml_error_types, yaml_load
from ..errors import ProjectError
from ..i18n import tr
from .checks import Issue, issue_for
from .graph import TraceGraph
from .impact import downstream
from .model import ConformityConfig, Element, Project, _mapping
from .vv import Verdict, VStatus, VVResult

AGREEMENTS_HEADER = ("# Niveaux de conformité convenus avec le client (REQTRACK).\n"
                     "# Fichier écrit par REQTRACK : il n'est pas un document du projet.\n")
UNVERIFIED = (VStatus.FAILED, VStatus.NOT_RUN, VStatus.NOT_TESTED)


# --------------------------------------------------------------------------- accords
@dataclass
class Agreement:
    level: str
    comment: str = ""
    date: str = ""

    def to_dict(self) -> dict:
        out = {"level": self.level}
        if self.comment:
            out["comment"] = self.comment
        if self.date:
            out["date"] = self.date
        return out


@dataclass
class Agreements:
    """Niveaux convenus, par document puis par identifiant ; ``dirty`` : modifiés depuis la lecture."""

    entries: dict[str, dict[str, Agreement]] = field(default_factory=dict)
    dirty: bool = False

    def get(self, key: tuple[str, str]) -> Agreement | None:
        return self.entries.get(key[0], {}).get(key[1])

    def items(self):
        for alias, recs in self.entries.items():
            for ident, agreement in recs.items():
                yield alias, ident, agreement

    def __len__(self) -> int:
        return sum(len(recs) for recs in self.entries.values())

    def to_dict(self) -> dict:
        return {alias: {ident: a.to_dict() for ident, a in sorted(recs.items())}
                for alias, recs in sorted(self.entries.items()) if recs}


def agreements_path(project: Project) -> Path | None:
    """Chemin du fichier des accords (relatif au répertoire du projet), None sans configuration."""
    if project.conformity is None or not project.conformity.file:
        return None
    p = Path(project.conformity.file).expanduser()
    return p if p.is_absolute() else Path(project.base_dir) / p


def _text(value, path: str) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        raise ProjectError(tr("project.type", expected="str"), path)
    return str(value)


def agreements_from_dict(data) -> Agreements:
    data = _mapping(data or {}, "")
    entries: dict[str, dict[str, Agreement]] = {}
    for alias, recs in _mapping(data.get("agreements") or {}, "agreements").items():
        kp = f"agreements.{alias}"
        out = entries[str(alias)] = {}
        for ident, rec in _mapping(recs or {}, kp).items():
            rp = f"{kp}.{ident}"
            if isinstance(rec, str):            # forme courte : « ID: C »
                rec = {"level": rec}
            rec = _mapping(rec, rp)
            level = _text(rec.get("level"), f"{rp}.level").strip()
            if not level:
                raise ProjectError(tr("conformity.level_missing"), f"{rp}.level")
            out[str(ident)] = Agreement(level, _text(rec.get("comment"), f"{rp}.comment").strip(),
                                        _text(rec.get("date"), f"{rp}.date").strip())
    return Agreements(entries)


def load_agreements(path: str | Path) -> Agreements:
    """Accords lus d'un fichier ; fichier absent : aucun accord ; fichier invalide : ``ProjectError``."""
    path = Path(path)
    if not path.is_file():
        return Agreements()
    try:
        data = yaml_load(read_text(path))
    except yaml_error_types() as exc:
        raise ProjectError(tr("project.yaml_error", error=exc), str(path)) from exc
    try:
        return agreements_from_dict(data)
    except ProjectError as exc:
        raise ProjectError(exc.message, f"{path.name} : {exc.key_path}" if exc.key_path else path.name) from exc


def load_project_agreements(project: Project) -> Agreements | None:
    """Charge les accords du projet sans l'empêcher de s'ouvrir : une erreur est conservée dans
    ``project.agreements_error`` et rend la validation bloquante."""
    project.agreements_error = ""
    path = agreements_path(project)
    if path is None:
        project.agreements = None
        return None
    try:
        project.agreements = load_agreements(path)
    except (ProjectError, OSError) as exc:
        project.agreements = Agreements()
        project.agreements_error = str(exc)
    return project.agreements


def project_agreements(project: Project) -> Agreements:
    """Accords en mémoire du projet, lus au besoin."""
    if project.agreements is None:
        load_project_agreements(project)
    return project.agreements if project.agreements is not None else Agreements()


def save_agreements(project: Project, agreements: Agreements | None = None) -> Path:
    """Écrit le fichier des accords par la garde : un document déclaré ne peut jamais être écrit."""
    path = agreements_path(project)
    if path is None:
        raise ProjectError(tr("conformity.not_configured"), "conformity")
    agreements = agreements if agreements is not None else project_agreements(project)
    guard.protect_project(project)
    data = {"schema_version": SCHEMA_VERSION, "project": project.name, "agreements": agreements.to_dict()}
    guard.atomic_write_text(path, AGREEMENTS_HEADER + yaml_dump(data))
    agreements.dirty = False
    return path


def set_agreement(agreements: Agreements, key: tuple[str, str], level: str, comment: str = "",
                  today: str | None = None, graph: TraceGraph | None = None) -> Agreement | None:
    """Convient d'un niveau (``level`` vide : supprime l'accord). Avec ``graph``, les accords des
    indices antérieurs du même élément sont retirés : l'accord porte désormais sur l'indice courant."""
    alias, ident = key
    recs = agreements.entries.setdefault(alias, {})
    if graph is not None:
        base = graph.revision_base(alias, ident)
        if base is not None:
            for old in [i for i in recs if i != ident and graph.revision_base(alias, i) == base]:
                del recs[old]
    level = (level or "").strip()
    agreements.dirty = True
    if not level:
        recs.pop(ident, None)
        if not recs:
            agreements.entries.pop(alias, None)
        return None
    recs[ident] = Agreement(level, (comment or "").strip(), today or date.today().isoformat())
    return recs[ident]


# --------------------------------------------------------------------------- justification
@dataclass(frozen=True)
class TestEvidence:
    element: Element
    verdict: Verdict


@dataclass(frozen=True)
class Justification:
    """Chaîne aval d'une exigence : éléments qui la couvrent, par document, et cas de test avec leur verdict."""

    covered_by: tuple[tuple[str, tuple[Element, ...]], ...] = ()
    tests: tuple[tuple[str, tuple[TestEvidence, ...]], ...] = ()

    @property
    def empty(self) -> bool:
        return not self.covered_by and not self.tests

    def text(self) -> str:
        if self.empty:
            return tr("conformity.not_covered")
        parts = []
        if self.covered_by:
            parts.append(tr("conformity.covered_by", items=" ; ".join(
                f"{alias} : {', '.join(e.id for e in elements)}" for alias, elements in self.covered_by)))
        if self.tests:
            items = " ; ".join(f"{alias} : {', '.join(f'{t.element.id} ({t.verdict.label})' for t in tests)}"
                               for alias, tests in self.tests)
            parts.append(tr("conformity.verified_by" if parts else "conformity.verified_by_first", items=items))
        return " — ".join(parts)


def justification(graph: TraceGraph, vv: VVResult, key: tuple[str, str]) -> Justification:
    """Éléments aval (récursivement) groupés par document dans l'ordre du projet, puis dans l'ordre
    du document ; les cas de test portent le verdict de leur résultat (blocs des documents
    modificateurs compris). Les éléments de rôle « résultat » ne sont pas cités : leur verdict est
    celui du cas de test qu'ils complètent."""
    if graph.element(key) is None:
        return Justification()
    _root, flat = downstream(graph, key)
    covered: dict[str, list[Element]] = {}
    tests: dict[str, list[TestEvidence]] = {}
    for e in flat:
        role = graph.role(e.doc)
        if role == "test":
            tests.setdefault(e.doc, []).append(TestEvidence(e, vv.test_status.get(e.key, Verdict.NOT_RUN)))
        elif role != "résultat":
            covered.setdefault(e.doc, []).append(e)
    order = {alias: i for i, alias in enumerate(graph.doc_order)}

    def grouped(groups, position):
        return tuple((alias, tuple(sorted(items, key=position)))
                     for alias, items in sorted(groups.items(), key=lambda kv: order.get(kv[0], 0)))
    return Justification(grouped(covered, lambda e: e.start), grouped(tests, lambda t: t.element.start))


# --------------------------------------------------------------------------- matrice
@dataclass
class ConformityRow:
    element: Element
    expected: str = ""
    agreed: str = ""
    comment: str = ""
    date: str = ""
    agreed_id: str = ""                 # identifiant de l'accord (indice antérieur si obsolète)
    gap: bool = False                   # convenu moins conforme que l'attendu
    vstatus: VStatus | Verdict | None = None
    justification: Justification = field(default_factory=Justification)
    issues: list[Issue] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str]:
        return self.element.key

    @property
    def obsolete(self) -> bool:
        return bool(self.agreed_id) and self.agreed_id != self.element.id


@dataclass
class ConformitySummary:
    alias: str
    levels: tuple[str, ...]
    total: int = 0
    expected: dict[str, int] = field(default_factory=dict)     # niveau → nombre ("" : non renseigné)
    agreed: dict[str, int] = field(default_factory=dict)       # niveau → nombre ("" : non convenu)
    applicable: int = 0                 # exigences dont le niveau convenu n'est pas « non applicable »
    compliant: int = 0                  # exigences convenues au niveau le plus conforme
    verified: int = 0                   # … dont la vérification est réussie
    gaps: int = 0
    missing: int = 0                    # exigences sans niveau convenu

    @property
    def rate(self) -> float | None:
        """Taux de conformité : exigences convenues au premier niveau sur les exigences applicables."""
        return None if not self.applicable else round(100.0 * self.compliant / self.applicable, 1)


@dataclass
class ConformityReport:
    alias: str
    rows: list[ConformityRow]
    summary: ConformitySummary


def level_class(config: ConformityConfig, level: str) -> str:
    """Classe d'un niveau convenu : ``best`` (premier niveau), ``mid`` (intermédiaire), ``worst``
    (dernier niveau applicable), ``na`` (non applicable), ``none`` (sans accord ou hors des niveaux)."""
    if not level or level not in config.levels:
        return "none"
    if level == config.not_applicable:
        return "na"
    applicable = [lv for lv in config.levels if lv != config.not_applicable]
    if level == applicable[0]:
        return "best"
    return "worst" if level == applicable[-1] else "mid"


def _rank(config: ConformityConfig, level: str) -> int | None:
    return config.levels.index(level) if level in config.levels else None


def conformity_rows(graph: TraceGraph, vv: VVResult, config: ConformityConfig, agreements: Agreements,
                    alias: str, justifications: dict | None = None) -> list[ConformityRow]:
    """Lignes de la matrice d'un document : niveaux, écart, statut V&V, justification et anomalies.

    ``justifications`` (clé → ``Justification``) mémorise les justifications déjà calculées : elles ne
    dépendent que du graphe et de la V&V, et l'IHM recalcule la matrice après chaque saisie."""
    recs = agreements.entries.get(alias, {})
    by_base: dict[str, str] = {}
    for ident in recs:
        base = graph.revision_base(alias, ident)
        if base is not None and graph.element((alias, ident)) is None:
            by_base.setdefault(base, ident)
    best = config.levels[0] if config.levels else ""
    rows = []
    for e in graph.document_elements(alias):
        just = justifications.get(e.key) if justifications is not None else None
        if just is None:
            just = justification(graph, vv, e.key)
            if justifications is not None:
                justifications[e.key] = just
        row = ConformityRow(e, e.attr(config.attribute).strip(), vstatus=vv.status(e.key), justification=just)
        ident = e.id if e.id in recs else by_base.get(graph.revision_base(alias, e.id) or "\0", "")
        agreement = recs.get(ident) if ident else None
        if agreement is not None:
            row.agreed, row.comment, row.date, row.agreed_id = (agreement.level, agreement.comment,
                                                                agreement.date, ident)
        expected_rank, agreed_rank = _rank(config, row.expected), _rank(config, row.agreed)
        row.gap = expected_rank is not None and agreed_rank is not None and agreed_rank > expected_rank
        allowed = ", ".join(config.levels)
        if not row.expected:
            row.issues.append(issue_for(e, "warning", "conformity_expected_missing",
                                        tr("issue.conformity_expected_missing", attribute=config.attribute)))
        elif expected_rank is None:
            row.issues.append(issue_for(e, "error", "conformity_invalid", tr(
                "issue.conformity_invalid_expected", value=row.expected, allowed=allowed)))
        if agreement is None:
            row.issues.append(issue_for(e, "warning", "conformity_missing", tr("issue.conformity_missing")))
        else:
            if row.obsolete:
                row.issues.append(issue_for(e, "warning", "conformity_obsolete", tr(
                    "issue.conformity_obsolete", agreed=ident, current=e.id)))
            if agreed_rank is None:
                row.issues.append(issue_for(e, "error", "conformity_invalid", tr(
                    "issue.conformity_invalid_agreed", value=row.agreed, allowed=allowed)))
            elif (row.agreed != best or row.gap) and not row.comment:
                row.issues.append(issue_for(e, "warning", "conformity_comment_missing", tr(
                    "issue.conformity_comment_missing", level=row.agreed)))
            elif row.gap:
                row.issues.append(issue_for(e, "info", "conformity_gap", tr(
                    "issue.conformity_gap", expected=row.expected, agreed=row.agreed)))
            if row.agreed == best and (row.justification.empty or row.vstatus in UNVERIFIED):
                reason = (tr("conformity.not_covered") if row.justification.empty
                          else row.vstatus.label if row.vstatus is not None else "")
                row.issues.append(issue_for(e, "warning", "conformity_unverified", tr(
                    "issue.conformity_unverified", level=row.agreed, reason=reason)))
        rows.append(row)
    return rows


def unknown_agreements(graph: TraceGraph, config: ConformityConfig, agreements: Agreements) -> list[Issue]:
    """Accords sans élément : document non concerné, identifiant absent (indice antérieur exclu)."""
    issues = []
    for alias, ident, _agreement in agreements.items():
        if alias not in config.documents or alias not in graph.doc_order:
            issues.append(Issue("warning", "conformity_unknown", alias, "",
                                tr("issue.conformity_unknown_doc", id=ident, doc=alias)))
            continue
        if graph.element((alias, ident)) is not None:
            continue
        base = graph.revision_base(alias, ident)
        current = graph._revision_index(alias).get(base) if base is not None else None
        if current is None:
            issues.append(Issue("warning", "conformity_unknown", alias, "",
                                tr("issue.conformity_unknown", id=ident, doc=alias)))
    return issues


def conformity_summary(alias: str, config: ConformityConfig, rows: list[ConformityRow]) -> ConformitySummary:
    s = ConformitySummary(alias, tuple(config.levels), total=len(rows))
    best = config.levels[0] if config.levels else ""
    for level in config.levels:
        s.expected[level] = s.agreed[level] = 0
    s.expected[""] = s.agreed[""] = 0
    for row in rows:
        s.expected[row.expected if row.expected in config.levels else ""] += 1
        s.agreed[row.agreed if row.agreed in config.levels else ""] += 1
        if not row.agreed:
            s.missing += 1
        if row.agreed != config.not_applicable:
            s.applicable += 1
        if row.agreed and row.agreed == best:
            s.compliant += 1
            if row.vstatus == VStatus.VERIFIED:
                s.verified += 1
        if row.gap:
            s.gaps += 1
    return s


def conformity_reports(project: Project, graph: TraceGraph, vv: VVResult,
                       agreements: Agreements | None = None, config: ConformityConfig | None = None,
                       justifications: dict | None = None) -> tuple[dict[str, ConformityReport], list[Issue]]:
    """Matrice de chaque document concerné et anomalies de conformité (aucune sans configuration)."""
    config = config if config is not None else project.conformity
    if config is None:
        return {}, []
    agreements = agreements if agreements is not None else project_agreements(project)
    reports: dict[str, ConformityReport] = {}
    issues: list[Issue] = []
    for alias in config.documents:
        if alias not in graph.doc_order:
            continue
        rows = conformity_rows(graph, vv, config, agreements, alias, justifications)
        reports[alias] = ConformityReport(alias, rows, conformity_summary(alias, config, rows))
        issues += [i for row in rows for i in row.issues]
    issues += unknown_agreements(graph, config, agreements)
    return reports, issues


def default_config(project: Project, graph: TraceGraph | None = None) -> ConformityConfig:
    """Configuration proposée : premier document d'exigences dont des éléments portent l'attribut
    (sinon le premier document d'exigences), fichier ``<projet>.conformite.yaml``."""
    from .library import document_type
    candidates = []
    for i, doc in enumerate(project.documents):
        try:
            dt = document_type(project, doc, f"documents[{i}]")
        except ProjectError:
            continue
        if dt is not None and dt.role == "exigence" and not doc.modifies:
            candidates.append((doc.alias, dt))
    chosen = next((a for a, dt in candidates if any(r.name == ConformityConfig.attribute for r in dt.attributes)
                   and (graph is None or any(e.attr(ConformityConfig.attribute) for e in graph.elements(a)))),
                  candidates[0][0] if candidates else "")
    stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in project.name.strip().lower()) or "projet"
    return ConformityConfig(file=f"{stem[:40]}.conformite.yaml", documents=[chosen] if chosen else [])
