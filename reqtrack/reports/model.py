"""Spécification et données des rapports (SDD_REQTRACK_FR_0340_a, SDD_REQTRACK_FR_0350_a).

* ``ReportSpec`` / ``SectionSpec`` / ``Filters`` : définition sérialisable en YAML (dans le
  projet, clé ``reports``, ou dans un fichier séparé) ;
* ``ReportData`` / ``Section`` / ``Table`` : données produites par les constructeurs de section
  et consommées par les rendus, sans aucune logique d'analyse.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import SCHEMA_VERSION, guard
from ..compat import read_text, yaml_dump, yaml_error_types, yaml_load
from ..core.model import _get, _mapping
from ..errors import ProjectError, ReportError
from ..i18n import tr

COVERAGE_FILTERS = ("all", "covered", "uncovered")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value) -> str:
    """Texte sans caractère de contrôle (incompatibles XML, DOCX et XLSX), tabulations et sauts conservés."""
    return _CONTROL.sub("", str(value))
FORMATS = ("html", "docx", "xlsx")


def _str_list(data: dict, key: str, path: str) -> list[str]:
    value = _get(data, key, path, (list, str), required=False, default=[])
    return [value] if isinstance(value, str) else [str(v) for v in value]


# --------------------------------------------------------------------------- spécification
@dataclass
class Filters:
    id_regex: str = ""
    title_regex: str = ""
    text_regex: str = ""
    attributes: dict[str, str] = field(default_factory=dict)
    coverage: str = "all"
    vstatus: list[str] = field(default_factory=list)
    derivation: list[str] = field(default_factory=list)
    section_regex: str = ""

    def empty(self) -> bool:
        return self == Filters()

    def to_dict(self) -> dict:
        out: dict[str, Any] = {}
        for key in ("id_regex", "title_regex", "text_regex", "section_regex"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        if self.attributes:
            out["attributes"] = dict(self.attributes)
        if self.coverage != "all":
            out["coverage"] = self.coverage
        if self.vstatus:
            out["vstatus"] = list(self.vstatus)
        if self.derivation:
            out["derivation"] = list(self.derivation)
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "Filters":
        if data is None:
            return cls()
        data = _mapping(data, path)
        attrs = _get(data, "attributes", path, dict, required=False, default={})
        return cls(
            id_regex=_get(data, "id_regex", path, required=False, default=""),
            title_regex=_get(data, "title_regex", path, required=False, default=""),
            text_regex=_get(data, "text_regex", path, required=False, default=""),
            attributes={str(k): str(v) for k, v in attrs.items()},
            coverage=_get(data, "coverage", path, required=False, default="all"),
            vstatus=_str_list(data, "vstatus", path),
            derivation=_str_list(data, "derivation", path),
            section_regex=_get(data, "section_regex", path, required=False, default=""),
        )


@dataclass
class SectionSpec:
    kind: str
    title: str = ""
    documents: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    filters: Filters = field(default_factory=Filters)
    sort: list[str] = field(default_factory=list)
    options: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        out: dict[str, Any] = {"kind": self.kind}
        if self.title:
            out["title"] = self.title
        for key in ("documents", "links", "columns"):
            if getattr(self, key):
                out[key] = list(getattr(self, key))
        if not self.filters.empty():
            out["filters"] = self.filters.to_dict()
        if self.sort:
            out["sort"] = list(self.sort)
        if self.options:
            out["options"] = dict(self.options)
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "SectionSpec":
        data = _mapping(data, path)
        return cls(
            kind=_get(data, "kind", path),
            title=_get(data, "title", path, required=False, default=""),
            documents=_str_list(data, "documents", path),
            links=_str_list(data, "links", path),
            columns=_str_list(data, "columns", path),
            filters=Filters.from_dict(data.get("filters"), f"{path}.filters"),
            sort=_str_list(data, "sort", path),
            options=dict(_get(data, "options", path, dict, required=False, default={})),
        )


@dataclass
class ReportSpec:
    name: str
    title: str = ""
    author: str = ""
    logo: str = ""
    format: str = ""            # vide : déduit de l'extension du fichier de sortie
    output: str = ""
    sections: list[SectionSpec] = field(default_factory=list)

    def to_dict(self) -> dict:
        out: dict[str, Any] = {"name": self.name}
        for key in ("title", "author", "logo", "format", "output"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        out["sections"] = [s.to_dict() for s in self.sections]
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str = "report") -> "ReportSpec":
        """Spécification depuis un dictionnaire YAML ; toute erreur devient une ReportError."""
        try:
            data = _mapping(data, path)
            sections = _get(data, "sections", path, list, required=False, default=[])
            return cls(
                name=str(_get(data, "name", path, (str, int))),
                title=_get(data, "title", path, required=False, default=""),
                author=_get(data, "author", path, required=False, default=""),
                logo=_get(data, "logo", path, required=False, default=""),
                format=str(_get(data, "format", path, required=False, default="")).lower(),
                output=_get(data, "output", path, required=False, default=""),
                sections=[SectionSpec.from_dict(s, f"{path}.sections[{i}]") for i, s in enumerate(sections)],
            )
        except ProjectError as exc:
            raise ReportError(str(exc)) from exc


# --------------------------------------------------------------------------- fichiers séparés
def load_specs(path: str | Path) -> list[ReportSpec]:
    """Définitions d'un fichier YAML : une spécification seule ou ``reports: [...]``."""
    try:
        data = yaml_load(read_text(path))
    except (OSError, *yaml_error_types()) as exc:
        raise ReportError(tr("report.error.spec_file", error=exc)) from exc
    if isinstance(data, dict) and "reports" in data:
        items = data.get("reports") or []
        if not isinstance(items, list):
            raise ReportError(tr("report.error.spec_file", error="reports : liste attendue"))
        return [ReportSpec.from_dict(d, f"reports[{i}]") for i, d in enumerate(items)]
    return [ReportSpec.from_dict(data, "report")]


def load_spec(path: str | Path, name: str | None = None) -> ReportSpec:
    specs = load_specs(path)
    if name is None and specs:
        return specs[0]
    for spec in specs:
        if spec.name == name:
            return spec
    raise ReportError(tr("report.error.unknown", name=name, presets="—"))


def save_spec(spec: ReportSpec | list[ReportSpec], path: str | Path) -> Path:
    specs = spec if isinstance(spec, list) else [spec]
    data = {"schema_version": SCHEMA_VERSION, "reports": [s.to_dict() for s in specs]}
    return guard.atomic_write_text(path, "# Définitions de rapports REQTRACK\n" + yaml_dump(data))


# --------------------------------------------------------------------------- données produites
@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]] = field(default_factory=list)
    row_status: list[str | None] = field(default_factory=list)   # "ok" | "ko" | "warn" | None
    col_widths: list[int] = field(default_factory=list)
    title: str = ""

    def status(self, i: int) -> str | None:
        return self.row_status[i] if i < len(self.row_status) else None


class RichText(str):
    """Texte d'un élément à contenu riche (SDD_REQTRACK_FR_0730_a) : la chaîne est le texte à plat
    (images mentionnées), utilisé tel quel par le rendu XLSX ; ``blocks`` (texte, tableaux, images)
    et ``store`` (magasin d'images du résultat) servent aux rendus HTML et DOCX."""

    def __new__(cls, text: str = "", blocks=(), store=None):
        obj = super().__new__(cls, text)
        obj.blocks = list(blocks)
        obj.store = store
        return obj

    def __reduce__(self):
        return (RichText, (str(self), self.blocks, self.store))


@dataclass
class FlowHeading:
    """Titre de la présentation d'un document : niveau 0 pour le document, puis niveaux des titres."""

    level: int
    text: str


@dataclass
class FlowElement:
    """Élément de la présentation d'un document, à sa place sous ses titres."""

    element_id: str
    title: str = ""
    text: str = ""                                       # str ou RichText
    details: list[tuple[str, str]] = field(default_factory=list)
    status: str | None = None                            # "ok" | "ko" | "warn" | None


@dataclass
class Section:
    title: str
    kind: str = ""
    paragraphs: list[str] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    landscape: bool = False
    figure: str = ""            # image SVG insérée par le rendu HTML (graphe des documents)
    flow: list = field(default_factory=list)             # FlowHeading | FlowElement (section « document »)


@dataclass
class ReportData:
    header: dict[str, str]
    sections: list[Section] = field(default_factory=list)
