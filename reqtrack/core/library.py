"""Bibliothèques de types et de vérifications génériques (SDD_REQTRACK_FR_0630_a à SDD_REQTRACK_FR_0660_a).

Une bibliothèque est un fichier YAML distinct du projet :

    schema_version: 1
    library: {name: …, version: …, description: …}
    doc_types: {NOM: DocType}                       # types, éventuellement paramétrés
    checks: {NOM: {description, kind, severity, params}}

Un type générique déclare des paramètres (``params``) cités ``{{nom}}`` dans ses textes ; chaque
document donne ses valeurs (``DocumentRef.params``) et la capture porte sur le type concret
obtenu par ``instantiate``. Les noms sont recherchés dans le projet, puis dans les bibliothèques
dans l'ordre de leur déclaration, puis dans la bibliothèque standard (``core.stdlib``).
Ce module ne dépend ni de l'IHM ni des extracteurs.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .. import SCHEMA_VERSION, guard
from ..compat import read_text, yaml_dump, yaml_error_types, yaml_load
from ..errors import ProjectError
from ..i18n import tr
from ..log import logger
from .model import CheckSpec, DocType, DocumentRef, Project, _get, _mapping

PARAM_RE = re.compile(r"\{\{\s*([A-Za-z_]\w*)\s*\}\}")


# --------------------------------------------------------------------------- modèle
@dataclass
class GenericCheck:
    """Vérification générique : nature, sévérité et paramètres, sans documents."""

    name: str
    kind: str
    severity: str = "error"
    params: dict = field(default_factory=dict)
    description: str = ""

    def to_dict(self) -> dict:
        out: dict = {}
        if self.description:
            out["description"] = self.description
        out.update({"kind": self.kind, "severity": self.severity, "params": dict(self.params)})
        return out

    @classmethod
    def from_dict(cls, name: str, data: Any, path: str) -> "GenericCheck":
        data = _mapping(data, path)
        return cls(name, _get(data, "kind", path),
                   _get(data, "severity", path, required=False, default="error"),
                   dict(_get(data, "params", path, dict, required=False, default={})),
                   str(_get(data, "description", path, required=False, default="")))


@dataclass
class Library:
    name: str = ""
    version: str = ""
    description: str = ""
    path: Path | None = None
    doc_types: dict[str, DocType] = field(default_factory=dict)
    checks: dict[str, GenericCheck] = field(default_factory=dict)
    standard: bool = False

    @property
    def label(self) -> str:
        """Nom affiché : nom déclaré, sinon nom du fichier."""
        if self.name:
            return self.name
        return self.path.stem if self.path else ""

    def to_dict(self) -> dict:
        head = {k: v for k, v in (("name", self.name), ("version", self.version),
                                  ("description", self.description)) if v}
        out: dict = {"schema_version": SCHEMA_VERSION}
        if head:
            out["library"] = head
        out["doc_types"] = {n: t.to_dict() for n, t in self.doc_types.items()}
        out["checks"] = {n: c.to_dict() for n, c in self.checks.items()}
        return out


@dataclass
class Entry:
    """Type ou vérification disponible ; ``library`` vaut None pour un élément du projet."""

    item: Any
    library: Library | None = None


# --------------------------------------------------------------------------- chargement
def library_from_dict(data: Any, path: Path | None = None, standard: bool = False) -> Library:
    data = _mapping(data if data is not None else {}, "")
    version = data.get("schema_version", 1)
    if not isinstance(version, int):
        raise ProjectError(tr("project.type", expected="int"), "schema_version")
    if version > SCHEMA_VERSION:
        raise ProjectError(tr("project.schema_newer", version=version, supported=SCHEMA_VERSION),
                           "schema_version")
    head = _mapping(data.get("library") or {}, "library")
    types = _get(data, "doc_types", "", dict, required=False, default={})
    checks = _get(data, "checks", "", dict, required=False, default={})
    return Library(
        name=str(head.get("name") or ""), version=str(head.get("version") or ""),
        description=str(head.get("description") or ""), path=path, standard=standard,
        doc_types={str(n): DocType.from_dict(str(n), v, f"doc_types.{n}") for n, v in types.items()},
        checks={str(n): GenericCheck.from_dict(str(n), v, f"checks.{n}") for n, v in checks.items()})


def load_library(path: str | Path) -> Library:
    """Lit une bibliothèque ; ``ProjectError`` localisée par son chemin de clé en cas de défaut."""
    path = Path(path)
    try:
        data = yaml_load(read_text(path))
    except OSError as exc:
        raise ProjectError(tr("library.unreadable", path=path, error=exc.strerror or exc)) from exc
    except yaml_error_types() as exc:
        raise ProjectError(tr("project.yaml_error", error=exc)) from exc
    return library_from_dict(data, path)


_STANDARD: Library | None = None


def standard_library() -> Library:
    """Bibliothèque standard, lue une fois ; ne pas la modifier (copier avant d'adapter)."""
    global _STANDARD
    if _STANDARD is None:
        from .stdlib import STANDARD_LIBRARY
        _STANDARD = library_from_dict(yaml_load(STANDARD_LIBRARY), None, standard=True)
    return _STANDARD


def library_path(project: Project, entry: str) -> Path:
    p = Path(entry).expanduser()
    return p if p.is_absolute() else Path(project.base_dir) / p


def load_libraries(project: Project) -> None:
    """Charge les bibliothèques déclarées ; une erreur est rangée sans interrompre le chargement."""
    project.loaded_libraries = []
    project.library_errors = {}
    for i, entry in enumerate(project.libraries):
        try:
            project.loaded_libraries.append(load_library(library_path(project, entry)))
        except ProjectError as exc:
            project.loaded_libraries.append(None)
            project.library_errors[i] = str(exc)
            logger.warning("bibliothèque %s non chargée : %s", entry, exc)


def libraries(project: Project) -> list[Library]:
    """Bibliothèques consultées, dans l'ordre de résolution, standard comprise."""
    loaded = project.loaded_libraries
    if len(loaded) != len(project.libraries):      # projet construit sans load_project
        load_libraries(project)
        loaded = project.loaded_libraries
    return [lib for lib in loaded if lib is not None] + [standard_library()]


# --------------------------------------------------------------------------- résolution
def available_types(project: Project) -> dict[str, Entry]:
    out = {name: Entry(dt) for name, dt in project.doc_types.items()}
    for lib in libraries(project):
        for name, dt in lib.doc_types.items():
            out.setdefault(name, Entry(dt, lib))
    return out


def available_checks(project: Project) -> dict[str, Entry]:
    out: dict[str, Entry] = {}
    for lib in libraries(project):
        for name, check in lib.checks.items():
            out.setdefault(name, Entry(check, lib))
    return out


def masked(project: Project) -> list[tuple[int, str, str]]:
    """Noms d'une bibliothèque déclarée déjà fournis par une bibliothèque précédente :
    (indice de la bibliothèque, nom, bibliothèque qui l'emporte)."""
    seen: dict[str, Library] = {}
    out = []
    for i, lib in enumerate(project.loaded_libraries):
        if lib is None:
            continue
        for name in [*lib.doc_types, *lib.checks]:
            if name in seen:
                out.append((i, name, seen[name].label))
            else:
                seen[name] = lib
    return out


def find_type(project: Project, name: str) -> DocType | None:
    entry = available_types(project).get(name)
    return entry.item if entry else None


def type_origin(project: Project, name: str) -> Library | None:
    entry = available_types(project).get(name)
    return entry.library if entry else None


def _walk(value: Any, func) -> Any:
    if isinstance(value, str):
        return func(value)
    if isinstance(value, list):
        return [_walk(v, func) for v in value]
    if isinstance(value, dict):
        return {_walk(k, func): _walk(v, func) for k, v in value.items()}
    return value


def type_placeholders(dt: DocType) -> set[str]:
    """Paramètres cités ``{{nom}}`` dans les textes du type (déclarations exclues)."""
    found: set[str] = set()
    data = dt.to_dict()
    data.pop("params", None)
    _walk(data, lambda text: found.update(PARAM_RE.findall(text)) or text)
    return found


def undeclared_params(dt: DocType) -> list[str]:
    return sorted(type_placeholders(dt) - set(dt.params))


def instantiate(dt: DocType, values: dict | None = None, path: str = "") -> DocType:
    """Type concret : chaque ``{{nom}}`` remplacé par sa valeur (document, sinon défaut)."""
    values = {str(k): str(v) for k, v in (values or {}).items()}
    prefix = f"{path}.params" if path else "params"
    for name in values:
        if name not in dt.params:
            raise ProjectError(tr("val.param_unknown", param=name, type=dt.name), f"{prefix}.{name}")
    final = {}
    for name, param in dt.params.items():
        if name in values:
            final[name] = values[name]
        elif param.default is not None:
            final[name] = param.default
        else:
            raise ProjectError(tr("val.param_missing", param=name, type=dt.name), f"{prefix}.{name}")
    missing = undeclared_params(dt)
    if missing:
        raise ProjectError(tr("val.param_undeclared", params=", ".join(missing), type=dt.name), prefix)
    if not dt.params:
        return dt
    data = dt.to_dict()
    data.pop("params", None)
    data = _walk(data, lambda text: PARAM_RE.sub(lambda m: final[m.group(1)], text))
    return DocType.from_dict(dt.name, data, f"doc_types.{dt.name}")


def document_type(project: Project, doc: DocumentRef, path: str = "") -> DocType:
    """Type concret d'un document ; ``ProjectError`` si son type est inconnu ou mal paramétré."""
    if not path:
        index = next((i for i, d in enumerate(project.documents) if d is doc), None)
        path = f"documents[{index}]" if index is not None else doc.alias
    dt = find_type(project, doc.type)
    if dt is None:
        raise ProjectError(tr("val.type_unknown", type=doc.type), f"{path}.type")
    return instantiate(dt, doc.params, path)


def document_types(project: Project) -> dict[str, DocType]:
    """Types concrets par alias ; les documents en erreur sont omis."""
    out: dict[str, DocType] = {}
    for i, doc in enumerate(project.documents):
        try:
            out[doc.alias] = document_type(project, doc, f"documents[{i}]")
        except ProjectError:
            continue
    return out


def resolve_check(project: Project, spec: CheckSpec, path: str = "") -> CheckSpec:
    """Vérification concrète : une vérification ``use`` hérite de la générique citée."""
    if not spec.use:
        return spec
    entry = available_checks(project).get(spec.use)
    if entry is None:
        raise ProjectError(tr("val.check_generic_unknown", name=spec.use), f"{path}.use" if path else "use")
    generic: GenericCheck = entry.item
    params = dict(generic.params)
    params.update(spec.params)
    return CheckSpec(kind=generic.kind, severity=spec.severity or generic.severity,
                     documents=list(spec.documents), params=params,
                     name=spec.name or generic.description or generic.name, enabled=spec.enabled)


def check_origin(project: Project, spec: CheckSpec) -> Library | None:
    if not spec.use:
        return None
    entry = available_checks(project).get(spec.use)
    return entry.library if entry else None


# --------------------------------------------------------------------------- exportation
def generic_from_spec(spec: CheckSpec, name: str = "") -> GenericCheck:
    return GenericCheck(name or spec.name or spec.kind, spec.kind, spec.severity or "error",
                        dict(spec.params), spec.name)


def unique_check_names(specs: Iterable[CheckSpec]) -> dict[str, GenericCheck]:
    """Vérifications d'un projet devenues génériques : documents retirés, noms uniques. Une
    vérification résolue qui garde son ``use`` reprend le nom de sa générique."""
    out: dict[str, GenericCheck] = {}
    for spec in specs:
        base = re.sub(r"\W+", "_", (spec.use or spec.name or spec.kind).upper()).strip("_") or "VERIFICATION"
        name, n = base, 2
        while name in out:
            name, n = f"{base}_{n}", n + 1
        out[name] = generic_from_spec(spec, name)
    return out


def export_library(path: str | Path, types: dict[str, DocType], checks: dict[str, GenericCheck] | None = None,
                   name: str = "", version: str = "", description: str = "") -> Path:
    """Écrit une bibliothèque (par la garde : un document déclaré n'est jamais écrasé)."""
    lib = Library(name, version, description, Path(path), copy.deepcopy(dict(types)),
                  copy.deepcopy(dict(checks or {})))
    return guard.atomic_write_text(path, "# Bibliothèque REQTRACK (types et vérifications génériques).\n"
                                   + yaml_dump(lib.to_dict()))
