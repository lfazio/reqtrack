"""Persistance YAML du projet, validation, bibliothèque de types et préférences
(SDD_REQTRACK_FR_0050_a à SDD_REQTRACK_FR_0100_a).
"""
from __future__ import annotations

import copy
import importlib
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .. import SCHEMA_VERSION, guard, system
from ..compat import read_text, yaml_dump, yaml_error_types, yaml_load
from ..errors import ProjectError
from ..i18n import tr
from ..log import logger
from . import library as libs
from .capture import rule_errors
from .model import (DEFAULT_SETTINGS, LINK_KINDS, ROLES, SEVERITIES, CheckSpec, ConformityConfig, DocType,
                    DocumentRef, Link, Project, ViewSpec, _get, _mapping)

PROJECT_HEADER = "# Projet REQTRACK — fichier de configuration (YAML).\n"


# --------------------------------------------------------------------------- chargement
def migrate(data: dict) -> dict:
    """Met à niveau un projet d'une version de schéma antérieure (version courante : 1)."""
    version = data.get("schema_version", 1)
    if not isinstance(version, int):
        raise ProjectError(tr("project.type", expected="int"), "schema_version")
    if version > SCHEMA_VERSION:
        raise ProjectError(tr("project.schema_newer", version=version, supported=SCHEMA_VERSION),
                           "schema_version")
    data["schema_version"] = SCHEMA_VERSION
    return data


def project_from_dict(data: dict, base_dir: Path) -> Project:
    data = migrate(_mapping(data, ""))
    head = _mapping(data.get("project") or {}, "project")
    settings = dict(DEFAULT_SETTINGS)
    settings.update(_get(data, "settings", "", dict, required=False, default={}))
    types = _get(data, "doc_types", "", dict, required=False, default={})
    docs = _get(data, "documents", "", list, required=False, default=[])
    links = _get(data, "links", "", list, required=False, default=[])
    checks = _get(data, "checks", "", list, required=False, default=[])
    reports = _get(data, "reports", "", list, required=False, default=[])
    views = _get(data, "views", "", list, required=False, default=[])
    conformity = data.get("conformity")
    return Project(
        name=str(head.get("name") or "Projet"),
        version=str(head.get("version") or ""),
        description=str(head.get("description") or ""),
        base_dir=Path(base_dir),
        schema_version=SCHEMA_VERSION,
        settings=settings,
        plugins=[str(p) for p in _get(data, "plugins", "", list, required=False, default=[])],
        libraries=[str(p) for p in _get(data, "libraries", "", list, required=False, default=[])],
        doc_types={str(n): DocType.from_dict(str(n), v, f"doc_types.{n}") for n, v in types.items()},
        documents=[DocumentRef.from_dict(v, f"documents[{i}]") for i, v in enumerate(docs)],
        links=[Link.from_dict(v, f"links[{i}]") for i, v in enumerate(links)],
        checks=[CheckSpec.from_dict(v, f"checks[{i}]") for i, v in enumerate(checks)],
        reports=[_mapping(r, f"reports[{i}]") for i, r in enumerate(reports)],
        conformity=None if conformity is None else ConformityConfig.from_dict(conformity, "conformity"),
        views=[ViewSpec.from_dict(v, f"views[{i}]") for i, v in enumerate(views)],
    )


def load_plugins(project: Project) -> None:
    """Importe les modules d'extension déclarés (le répertoire du projet est consultable)."""
    if not project.plugins:
        return
    base = str(Path(project.base_dir).resolve())
    added = base not in sys.path
    if added:
        sys.path.insert(0, base)
    try:
        for i, module in enumerate(project.plugins):
            try:
                importlib.import_module(module)
            except Exception as exc:
                raise ProjectError(tr("project.plugin", module=module, error=exc), f"plugins[{i}]") from exc
    finally:
        if added:
            sys.path.remove(base)


def load_project(path: str | Path, plugins: bool = True) -> Project:
    """Charge un projet YAML, charge ses extensions et protège ses documents en écriture."""
    path = Path(path)
    try:
        data = yaml_load(read_text(path))
    except yaml_error_types() as exc:
        raise ProjectError(tr("project.yaml_error", error=exc), str(path)) from exc
    if data is None:
        data = {}
    project = project_from_dict(data, path.resolve().parent)
    libs.load_libraries(project)
    from .conformity import load_project_agreements
    load_project_agreements(project)
    if plugins:
        load_plugins(project)
    guard.protect_project(project)
    logger.info("projet chargé : %s (%d documents)", path, len(project.documents))
    return project


# --------------------------------------------------------------------------- enregistrement
def project_to_dict(project: Project) -> dict:
    out = {
        "schema_version": SCHEMA_VERSION,
        "project": {"name": project.name, "version": project.version, "description": project.description},
        "settings": dict(project.settings),
        "plugins": list(project.plugins),
    }
    if project.libraries:
        out["libraries"] = list(project.libraries)
    out.update({
        "doc_types": {n: t.to_dict() for n, t in project.doc_types.items()},
        "documents": [d.to_dict() for d in project.documents],
        "links": [l.to_dict() for l in project.links],
        "checks": [c.to_dict() for c in project.checks],
    })
    if project.views:                                  # écrites seulement si le projet en déclare
        out["views"] = [v.to_dict() for v in project.views]
    if project.conformity is not None:                 # avant les rapports, comme dans le modèle de projet
        out["conformity"] = project.conformity.to_dict()
    out["reports"] = [dict(r) for r in project.reports]
    return out


def _portable_path(target: Path, base: Path) -> str:
    try:
        return target.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(target.resolve())


def save_project(project: Project, path: str | Path) -> Path:
    """Enregistre le projet ; met à jour ``base_dir`` et les chemins des documents.

    Les chemins des documents situés sous le répertoire du fichier projet deviennent relatifs.
    L'écriture passe par la garde : un document déclaré ne peut jamais être écrasé.
    """
    path = Path(path)
    new_base = path.resolve().parent
    moved = Path(project.base_dir).resolve() != new_base
    for doc in project.documents:
        doc.path = _portable_path(project.resolve_path(doc), new_base)
    project.libraries = [_portable_path(libs.library_path(project, entry), new_base) for entry in project.libraries]
    project.base_dir = new_base
    guard.protect_project(project)
    guard.atomic_write_text(path, PROJECT_HEADER + yaml_dump(project_to_dict(project)))
    logger.info("projet enregistré : %s", path)
    agreements = project.agreements
    if project.conformity is not None and agreements is not None and (agreements.dirty or (moved and len(agreements))):
        from .conformity import save_agreements
        logger.info("accords de conformité enregistrés : %s", save_agreements(project, agreements))
    return path


# --------------------------------------------------------------------------- validation
@dataclass
class ValidationIssue:
    key_path: str
    message: str
    severity: str = "error"

    def __str__(self) -> str:
        return f"{self.key_path} : {self.message}"


def validate_project(project: Project, check_kinds: Iterable[str] | None = None) -> list[ValidationIssue]:
    """Contrôle la cohérence du projet ; ``check_kinds`` = types de vérification connus."""
    issues: list[ValidationIssue] = []
    aliases: set[str] = set()
    for i, doc in enumerate(project.documents):
        kp = f"documents[{i}]"
        if not doc.alias.strip():
            issues.append(ValidationIssue(f"{kp}.alias", tr("val.alias_empty")))
        elif doc.alias in aliases:
            issues.append(ValidationIssue(f"{kp}.alias", tr("val.alias_dup", alias=doc.alias)))
        aliases.add(doc.alias)
        issues += _document_type_issues(project, i, doc)
    modifiers = {d.alias for d in project.documents if d.modifies}
    for i, doc in enumerate(project.documents):
        if not doc.modifies:
            continue
        kp = f"documents[{i}].modifies"
        if doc.modifies == doc.alias:
            issues.append(ValidationIssue(kp, tr("val.modifies_self")))
        elif doc.modifies not in aliases:
            issues.append(ValidationIssue(kp, tr("val.modifies_unknown", alias=doc.modifies)))
        elif doc.modifies in modifiers:
            issues.append(ValidationIssue(kp, tr("val.modifies_chain", alias=doc.modifies)))
    issues += _library_issues(project)
    for name, dt in project.doc_types.items():
        undeclared = libs.undeclared_params(dt)
        if undeclared:
            issues.append(ValidationIssue(f"doc_types.{name}.params", tr(
                "val.param_undeclared", params=", ".join(undeclared), type=name)))
        if dt.role not in ROLES:
            issues.append(ValidationIssue(f"doc_types.{name}.role",
                                          tr("val.role", role=dt.role, expected=", ".join(ROLES))))
        for err in rule_errors(dt):
            pos = f" (position {err.position})" if err.position is not None else ""
            issues.append(ValidationIssue(f"doc_types.{name}.{err.rule}", f"{err.message}{pos}"))
    for i, link in enumerate(project.links):
        kp = f"links[{i}]"
        for end in ("downstream", "upstream"):
            alias = getattr(link, end)
            if alias not in aliases:
                issues.append(ValidationIssue(f"{kp}.{end}", tr("val.link_doc_unknown", alias=alias)))
            elif alias in modifiers:
                issues.append(ValidationIssue(f"{kp}.{end}", tr("val.modifier_linked", alias=alias)))
        if link.kind not in LINK_KINDS:
            issues.append(ValidationIssue(f"{kp}.kind", tr("val.link_kind", kind=link.kind,
                                                            expected=", ".join(LINK_KINDS))))
    issues += _conformity_issues(project, aliases, modifiers)
    issues += view_issues(project)
    issues += _template_issues(project)
    known = set(check_kinds) if check_kinds is not None else None
    for i, check in enumerate(project.checks):
        found = _check_issues(project, check, f"checks[{i}]", known, aliases)
        if not check.enabled:           # désactivée : signalée sans bloquer l'analyse
            found = [ValidationIssue(v.key_path, v.message, "warning") for v in found]
        issues += found
    return issues


def _check_issues(project: Project, check, kp: str, known, aliases: set[str]) -> list[ValidationIssue]:
    issues = []
    if check.use:
        try:
            check = libs.resolve_check(project, check, kp)
        except ProjectError as exc:
            return [ValidationIssue(exc.key_path, exc.message)]
        issues += _check_param_issues(check, kp)
    if known is not None and check.kind not in known:
        issues.append(ValidationIssue(f"{kp}.kind", tr("val.check_unknown", kind=check.kind)))
    if check.severity not in SEVERITIES:
        issues.append(ValidationIssue(f"{kp}.severity", tr("val.severity", severity=check.severity,
                                                            expected=", ".join(SEVERITIES))))
    for j, alias in enumerate(check.documents):
        if alias not in aliases:
            issues.append(ValidationIssue(f"{kp}.documents[{j}]", tr("val.link_doc_unknown", alias=alias)))
    return issues


def _template_issues(project: Project) -> list[ValidationIssue]:
    """Modèle de document des rapports (SDD_REQTRACK_FR_0840_a) : absent, ou qui n'est pas un document
    Word, signalé en avertissement sans bloquer l'analyse ; la génération d'un rapport échouera."""
    import zipfile
    value = str(project.setting("report_template") or "").strip()
    if not value or value.lower() in ("none", "project"):
        return []
    path = Path(value).expanduser()
    path = path if path.is_absolute() else Path(project.base_dir) / path
    key = "settings.report_template"
    if not path.is_file():
        return [ValidationIssue(key, tr("val.template_missing", path=value), "warning")]
    try:
        with zipfile.ZipFile(path) as package:
            package.getinfo("word/document.xml")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        return [ValidationIssue(key, tr("val.template_invalid", path=value, error=exc), "warning")]
    return []


def view_issues(project: Project, views: list[ViewSpec] | None = None) -> list[ValidationIssue]:
    """Vues filtrées (SDD_REQTRACK_FR_0850_a), signalées en avertissement : une vue invalide
    n'empêche pas l'analyse, seulement son application. Nom vide ou en double, vue sans condition,
    document inconnu ou modificateur, attribut vide ou non déclaré par le type, expression invalide."""
    import re
    aliases = {d.alias for d in project.documents}
    modifiers = {d.alias for d in project.documents if d.modifies}
    out, names = [], set()

    def issue(key: str, message: str) -> None:
        out.append(ValidationIssue(key, message, "warning"))
    for i, view in enumerate(project.views if views is None else views):
        kp = f"views[{i}]"
        if not view.name:
            issue(f"{kp}.name", tr("val.view_name_empty"))
        elif view.name in names:
            issue(f"{kp}.name", tr("val.view_dup", name=view.name))
        names.add(view.name)
        if not view.conditions:
            issue(f"{kp}.conditions", tr("val.view_no_condition"))
        for j, cond in enumerate(view.conditions):
            ck = f"{kp}.conditions[{j}]"
            if cond.document not in aliases:
                issue(f"{ck}.document", tr("val.link_doc_unknown", alias=cond.document))
            elif cond.document in modifiers:
                issue(f"{ck}.document", tr("val.view_modifier", alias=cond.document))
            else:
                doc = project.document(cond.document)
                dt = libs.find_type(project, doc.type)
                declared = {a.name for a in dt.attributes} if dt is not None else set()
                for other in project.documents:     # attributs apportés par ses documents modificateurs
                    mt = libs.find_type(project, other.type) if other.modifies == doc.alias else None
                    declared |= {a.name for a in mt.attributes} if mt is not None else set()
                if cond.attribute and dt is not None and cond.attribute not in declared:
                    issue(f"{ck}.attribute", tr("val.view_attribute", attribute=cond.attribute, type=doc.type))
            if not cond.attribute:
                issue(f"{ck}.attribute", tr("project.required"))
            try:
                re.compile(cond.pattern)
            except re.error as exc:
                issue(f"{ck}.pattern", tr("val.view_pattern", error=exc))
    return out


def _conformity_issues(project: Project, aliases: set[str], modifiers: set[str]) -> list[ValidationIssue]:
    """Matrice de conformité (SDD_REQTRACK_FR_0740_a) : documents, niveaux, fichier des accords."""
    config = project.conformity
    if config is None:
        return []
    out = []
    if not config.documents:
        out.append(ValidationIssue("conformity.documents", tr("val.conformity_no_document")))
    for j, alias in enumerate(config.documents):
        if alias not in aliases:
            out.append(ValidationIssue(f"conformity.documents[{j}]", tr("val.link_doc_unknown", alias=alias)))
        elif alias in modifiers:
            out.append(ValidationIssue(f"conformity.documents[{j}]", tr("val.conformity_modifier", alias=alias)))
    if not config.levels:
        out.append(ValidationIssue("conformity.levels", tr("val.conformity_no_level")))
    else:
        dups = sorted({l for l in config.levels if config.levels.count(l) > 1 or not l})
        if dups:
            out.append(ValidationIssue("conformity.levels", tr("val.conformity_level_dup", levels=", ".join(dups))))
        if config.not_applicable and config.not_applicable not in config.levels:
            out.append(ValidationIssue("conformity.not_applicable", tr(
                "val.conformity_na", level=config.not_applicable, levels=", ".join(config.levels))))
    if not config.attribute:
        out.append(ValidationIssue("conformity.attribute", tr("project.required")))
    if not config.file:
        out.append(ValidationIssue("conformity.file", tr("project.required")))
    else:
        from .conformity import agreements_path
        target = guard._norm(agreements_path(project))
        if any(guard._norm(project.resolve_path(d)) == target for d in project.documents):
            out.append(ValidationIssue("conformity.file", tr("val.conformity_file_document", file=config.file)))
        elif project.agreements_error:
            out.append(ValidationIssue("conformity.file", tr("val.conformity_file_error",
                                                              error=project.agreements_error)))
    return out


def conformity_config_issues(project: Project, config) -> list[ValidationIssue]:
    """Défauts d'une configuration de conformité proposée pour le projet (dialogue « Configurer… »)."""
    trial = copy.copy(project)
    trial.conformity, trial.agreements, trial.agreements_error = config, None, ""
    aliases = {d.alias for d in project.documents}
    modifiers = {d.alias for d in project.documents if d.modifies}
    return _conformity_issues(trial, aliases, modifiers)


def _document_type_issues(project: Project, index: int, doc: DocumentRef) -> list[ValidationIssue]:
    """Type d'un document : connu, paramètres valides, règles du type instancié valides."""
    kp = f"documents[{index}]"
    dt = libs.find_type(project, doc.type)
    if dt is None:
        return [ValidationIssue(f"{kp}.type", tr("val.type_unknown", type=doc.type))]
    try:
        concrete = libs.instantiate(dt, doc.params, kp)
    except ProjectError as exc:
        return [ValidationIssue(exc.key_path, exc.message)]
    if not dt.params:                   # règles déjà contrôlées avec le type (projet ou bibliothèque)
        return []
    out = []
    for err in rule_errors(concrete):
        pos = f" (position {err.position})" if err.position is not None else ""
        out.append(ValidationIssue(f"{kp}.type", tr("val.type_instance", type=doc.type,
                                                       error=f"{err.rule} : {err.message}{pos}")))
    return out


def _library_issues(project: Project) -> list[ValidationIssue]:
    """Bibliothèques déclarées : chargement, règles et paramètres de leurs types, noms masqués."""
    if len(project.loaded_libraries) != len(project.libraries):
        libs.load_libraries(project)
    out = []
    for i, lib in enumerate(project.loaded_libraries):
        kp = f"libraries[{i}]"
        if lib is None:
            out.append(ValidationIssue(kp, tr("val.library_error", error=project.library_errors.get(i, ""))))
            continue
        for name, dt in lib.doc_types.items():
            undeclared = libs.undeclared_params(dt)
            if undeclared:
                out.append(ValidationIssue(kp, tr("val.library_rule", type=name, error=tr(
                    "val.param_undeclared", params=", ".join(undeclared), type=name))))
            for err in rule_errors(dt):
                pos = f" (position {err.position})" if err.position is not None else ""
                out.append(ValidationIssue(kp, tr("val.library_rule", type=name,
                                                  error=f"{err.rule} : {err.message}{pos}")))
    for i, name, by in libs.masked(project):
        out.append(ValidationIssue(f"libraries[{i}]", tr("val.library_masked", name=name, by=by), "warning"))
    return out


def _check_param_issues(check: CheckSpec, kp: str) -> list[ValidationIssue]:
    """Paramètres obligatoires d'une vérification générique après redéfinition."""
    from .checks import CHECKS
    kind = CHECKS.get(check.kind)
    if kind is None:
        return []
    return [ValidationIssue(f"{kp}.params.{p.name}", tr("val.check_param_missing", param=p.name))
            for p in kind.params if p.required and check.params.get(p.name) in (None, "", [])]


# --------------------------------------------------------------------------- bibliothèque de types
def export_doc_types(types: dict[str, DocType], path: str | Path) -> Path:
    data = {"schema_version": SCHEMA_VERSION, "doc_types": {n: t.to_dict() for n, t in types.items()}}
    return guard.atomic_write_text(path, yaml_dump(data))


def import_doc_types(path: str | Path) -> dict[str, DocType]:
    """Types d'un fichier d'exportation ou d'une bibliothèque, copiés pour un projet."""
    data = migrate(_mapping(yaml_load(read_text(path)) or {}, ""))
    types = _get(data, "doc_types", "", dict, required=False, default={})
    return {str(n): DocType.from_dict(str(n), v, f"doc_types.{n}") for n, v in types.items()}


def merge_doc_types(project: Project, types: dict[str, DocType], replace: bool = False) -> dict[str, str]:
    """Ajoute des types au projet ; retourne {nom importé: nom retenu}."""
    names: dict[str, str] = {}
    for name, dt in types.items():
        target = name
        if not replace:
            n = 2
            while target in project.doc_types:
                target = f"{name}_{n}"
                n += 1
        dt.name = target
        project.doc_types[target] = dt
        names[name] = target
    return names


# --------------------------------------------------------------------------- préférences
MAX_RECENT = 10


@dataclass
class Preferences:
    recent_projects: list[str] = field(default_factory=list)
    geometry: str = ""
    last_dir: str = ""
    verbose: bool = False
    theme: str = ""                 # thème de l'interface (gui.theme) ; vide : thème par défaut
    # graphe des documents : position des nœuds déplacés, par projet (chemin) puis alias → [x, y]
    graph_positions: dict[str, dict[str, list[float]]] = field(default_factory=dict)

    def add_recent(self, path: str | Path) -> None:
        p = str(Path(path).resolve())
        self.recent_projects = [p] + [r for r in self.recent_projects if r != p]
        del self.recent_projects[MAX_RECENT:]


def preferences_file(directory: Path | None = None) -> Path:
    return (Path(directory) if directory else system.config_dir()) / "settings.yaml"


def load_preferences(directory: Path | None = None) -> Preferences:
    path = preferences_file(directory)
    try:
        data = yaml_load(read_text(path)) or {}
        if not isinstance(data, dict):
            return Preferences()
        prefs = Preferences(
            recent_projects=[str(p) for p in data.get("recent_projects") or [] if isinstance(p, str)],
            geometry=str(data.get("geometry") or ""),
            last_dir=str(data.get("last_dir") or ""),
            verbose=bool(data.get("verbose", False)),
            theme=str(data.get("theme") or ""),
            graph_positions=_positions(data.get("graph_positions")),
        )
        del prefs.recent_projects[MAX_RECENT:]
        return prefs
    except (OSError, *yaml_error_types()):
        return Preferences()


def _positions(value) -> dict[str, dict[str, list[float]]]:
    """Positions du graphe relues des préférences ; toute entrée mal formée est ignorée."""
    out: dict[str, dict[str, list[float]]] = {}
    if not isinstance(value, dict):
        return out
    for project, nodes in value.items():
        if not isinstance(nodes, dict):
            continue
        kept = {str(a): [float(xy[0]), float(xy[1])] for a, xy in nodes.items()
                if isinstance(xy, (list, tuple)) and len(xy) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in xy)}
        if kept:
            out[str(project)] = kept
    return out


def save_preferences(prefs: Preferences, directory: Path | None = None) -> Path:
    data = {"schema_version": SCHEMA_VERSION, "recent_projects": prefs.recent_projects[:MAX_RECENT],
            "geometry": prefs.geometry, "last_dir": prefs.last_dir, "verbose": prefs.verbose}
    if prefs.theme:
        data["theme"] = prefs.theme
    if prefs.graph_positions:
        data["graph_positions"] = {k: {a: [round(xy[0], 1), round(xy[1], 1)] for a, xy in v.items()}
                                   for k, v in prefs.graph_positions.items() if v}
    return guard.atomic_write_text(preferences_file(directory), yaml_dump(data))
