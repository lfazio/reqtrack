"""Spécification et données des rapports (SDD_REQTRACK_FR_0340_a, SDD_REQTRACK_FR_0350_a).

* ``ReportSpec`` / ``SectionSpec`` / ``Filters`` : définition sérialisable en YAML (dans le
  projet, clé ``reports``, ou dans un fichier séparé) ;
* ``PageLayout`` / ``Node`` : mise en page et arbre de blocs d'un rapport conçu
  (SDD_REQTRACK_FR_0790_a), interprété par ``reports.template`` ;
* ``ReportData`` / ``Section`` / ``Table`` et les blocs (``HeadingBlock``…) : données produites
  par les constructeurs de section ou par le moteur, consommées par les rendus, sans aucune
  logique d'analyse.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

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


# --------------------------------------------------------------------------- rapports conçus
PAGE_SIZES = {"A4": (210.0, 297.0), "A3": (297.0, 420.0), "Letter": (215.9, 279.4)}
ORIENTATIONS = ("portrait", "landscape")
TABLE_STYLES = ("grid", "bands", "plain")
STYLE_KEYS = ("heading1", "heading2", "heading3", "heading4", "paragraph", "note", "alert", "quote", "bullet",
              "caption", "table", "fields")
TEMPLATE_PROJECT, TEMPLATE_NONE = "project", "none"


@dataclass
class PageLayout:
    """Mise en page d'un rapport conçu ; ``template`` : ``project``, ``none`` ou chemin d'un modèle Word."""

    size: str = "A4"
    orientation: str = "portrait"
    margins_mm: float = 20
    cover: bool = True
    toc: bool = False
    toc_depth: int = 3
    numbering: bool = False
    font: str = ""
    font_size: float = 0
    accent: str = ""
    table_style: str = "grid"
    header: str = ""
    footer: str = ""
    template: str = TEMPLATE_PROJECT
    styles: dict[str, str] = field(default_factory=dict)

    @property
    def landscape(self) -> bool:
        return self.orientation == "landscape"

    def page_mm(self, landscape: bool | None = None) -> tuple[float, float]:
        """Largeur et hauteur de la page en millimètres, selon l'orientation."""
        width, height = PAGE_SIZES.get(self.size, PAGE_SIZES["A4"])
        landscape = self.landscape if landscape is None else landscape
        return (height, width) if landscape else (width, height)

    def to_dict(self) -> dict:
        default = PageLayout()
        out: dict[str, Any] = {}
        for name in ("size", "orientation", "margins_mm", "cover", "toc", "toc_depth", "numbering", "font",
                     "font_size", "accent", "table_style", "header", "footer", "template"):
            value = getattr(self, name)
            if value != getattr(default, name):
                out[name] = value
        if self.styles:
            out["styles"] = dict(self.styles)
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "PageLayout":
        if data is None:
            return cls()
        data = _mapping(data, path)
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ProjectError(tr("report.error.unknown_prop", prop=sorted(unknown)[0]), path)
        page = cls()
        for name, value in data.items():
            if value is None:
                continue
            default = getattr(page, name)
            if name == "styles":
                styles = _get(data, "styles", path, dict)
                page.styles = {str(k): str(v) for k, v in styles.items()}
            elif isinstance(default, bool):
                page.__dict__[name] = bool(_get(data, name, path, bool))
            elif isinstance(default, (int, float)):
                page.__dict__[name] = _get(data, name, path, (int, float))
            else:
                page.__dict__[name] = str(_get(data, name, path, (str, int, float)))
        for name, allowed in (("size", tuple(PAGE_SIZES)), ("orientation", ORIENTATIONS),
                              ("table_style", TABLE_STYLES)):
            if getattr(page, name) not in allowed:
                raise ProjectError(tr("report.error.choice", choices=", ".join(allowed)), f"{path}.{name}")
        if not 1 <= int(page.toc_depth) <= 6 or page.toc_depth != int(page.toc_depth):
            raise ProjectError(tr("report.error.choice", choices="1–6"), f"{path}.toc_depth")
        page.toc_depth = int(page.toc_depth)
        return page


@dataclass(frozen=True)
class PropSpec:
    """Propriété d'un type de bloc : nature (``str``, ``text``, ``int``, ``bool``, ``choice``,
    ``list``, ``filters``, ``rows``, ``columns``, ``conditions``, ``loop``, ``section``, ``of``),
    valeur par défaut et choix."""

    name: str
    kind: str = "str"
    default: Any = ""
    choices: tuple = ()


LOOP_SOURCES = ("documents", "elements", "downstream", "upstream", "tests", "results", "headings", "issues",
                "links", "conformity", "values", "items")
PARAGRAPH_STYLES = ("normal", "note", "alert", "quote", "bullet", "caption")
CONDITION_OPS = ("is", "is_not", "contains", "matches", "empty", "not_empty", "gt", "lt", "ge", "le", "in")
_LOOP_PROPS = (PropSpec("over", "choice", "", ("",) + LOOP_SOURCES), PropSpec("of", "of", ""),
               PropSpec("var", "str", ""), PropSpec("kind", "str", ""), PropSpec("max_depth", "int", 1),
               PropSpec("role", "str", ""), PropSpec("severities", "list", []), PropSpec("attribute", "str", ""),
               PropSpec("filters", "filters", None), PropSpec("sort", "list", []), PropSpec("group_by", "str", ""),
               PropSpec("limit", "int", 0), PropSpec("empty", "text", ""))


@dataclass(frozen=True)
class NodeType:
    type: str
    category: str                     # loop | condition | content | layout | predefined
    container: bool = False
    props: tuple[PropSpec, ...] = ()

    def prop(self, name: str) -> PropSpec | None:
        return next((p for p in self.props if p.name == name), None)


NODE_TYPES: dict[str, NodeType] = {t.type: t for t in (
    NodeType("loop", "loop", True, _LOOP_PROPS),
    NodeType("if", "condition", True, (PropSpec("match", "choice", "all", ("all", "any")),
                                       PropSpec("conditions", "conditions", []))),
    NodeType("section", "layout", True, (PropSpec("orientation", "choice", "", ("",) + ORIENTATIONS),
                                         PropSpec("break_before", "bool", True))),
    NodeType("columns", "layout", True),
    NodeType("column", "layout", True, (PropSpec("width", "int", 50),)),
    NodeType("heading", "content", False, (PropSpec("level", "int", 1), PropSpec("text", "text", ""))),
    NodeType("paragraph", "content", False, (PropSpec("text", "text", ""),
                                             PropSpec("style", "choice", "normal", PARAGRAPH_STYLES))),
    NodeType("fields", "content", False, (PropSpec("rows", "rows", []),)),
    NodeType("table", "content", False, (PropSpec("title", "text", ""), PropSpec("rows", "loop", None),
                                         PropSpec("columns", "columns", []), PropSpec("row_status", "bool", True),
                                         PropSpec("empty", "text", ""), PropSpec("total", "bool", False))),
    NodeType("element_text", "content", False, (PropSpec("of", "str", ""), PropSpec("title_line", "bool", False))),
    NodeType("image", "content", False, (PropSpec("path", "str", ""), PropSpec("width_mm", "int", 0),
                                         PropSpec("caption", "text", ""))),
    NodeType("page_break", "layout"),
    NodeType("toc", "layout", False, (PropSpec("title", "text", ""),)),
    NodeType("predefined", "predefined", False, (PropSpec("section", "section", None), PropSpec("level", "int", 1))),
)}

_ROW_KEYS = {"rows": ("label", "value", "status"), "columns": ("label", "value", "width"),
             "conditions": ("field", "op", "value")}


def _copy(value):
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_copy(v) for v in value]
    return value


def _prop_value(spec: PropSpec, value: Any, path: str) -> Any:
    """Valeur d'une propriété lue en YAML, contrôlée selon sa nature."""
    kind = spec.kind
    if kind in ("str", "text", "choice"):
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ProjectError(tr("project.type", expected="str"), path)
        value = str(value)
        if kind == "choice" and spec.choices and value not in spec.choices:
            raise ProjectError(tr("report.error.choice", choices=", ".join(c or "—" for c in spec.choices)), path)
        return value
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ProjectError(tr("project.type", expected="int"), path)
        return int(value)
    if kind == "bool":
        if not isinstance(value, bool):
            raise ProjectError(tr("project.type", expected="bool"), path)
        return value
    if kind == "list":
        if isinstance(value, str):
            return [value]
        if not isinstance(value, list):
            raise ProjectError(tr("project.type", expected="list"), path)
        return [str(v) for v in value]
    if kind == "of":
        if isinstance(value, list):
            return [str(v) for v in value]
        if not isinstance(value, (str, int)):
            raise ProjectError(tr("project.type", expected="str/list"), path)
        return str(value)
    if kind == "filters":
        return Filters.from_dict(value, path).to_dict()
    if kind in _ROW_KEYS:
        if not isinstance(value, list):
            raise ProjectError(tr("project.type", expected="list"), path)
        rows = []
        for i, row in enumerate(value):
            row = _mapping(row, f"{path}[{i}]")
            unknown = set(row) - set(_ROW_KEYS[kind])
            if unknown:
                raise ProjectError(tr("report.error.unknown_prop", prop=sorted(unknown)[0]), f"{path}[{i}]")
            rows.append({k: (v if isinstance(v, (int, float)) and not isinstance(v, bool) and k == "width"
                             else "" if v is None else str(v)) for k, v in row.items()})
        return rows
    if kind == "loop":
        data = _mapping(value, path)
        return Node.from_dict({"type": "loop", **data}, path, rows_only=True).props
    if kind == "section":
        return SectionSpec.from_dict(value, path).to_dict()
    return value


@dataclass
class Node:
    """Bloc d'un rapport conçu : type, propriétés, enfants et branche « sinon » d'une condition."""

    type: str
    props: dict[str, Any] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    orelse: list["Node"] = field(default_factory=list)

    @property
    def spec(self) -> NodeType | None:
        return NODE_TYPES.get(self.type)

    def get(self, name: str, default: Any = None) -> Any:
        """Valeur d'une propriété, sinon sa valeur par défaut."""
        if name in self.props:
            return self.props[name]
        spec = self.spec.prop(name) if self.spec else None
        if spec is None:
            return default
        return _copy(spec.default) if default is None else default

    def to_dict(self) -> dict:
        out: dict[str, Any] = {"type": self.type}
        spec = self.spec
        order = [p.name for p in spec.props] if spec else []
        for name in order + sorted(k for k in self.props if k not in order):
            if name not in self.props:
                continue
            value = self.props[name]
            prop = spec.prop(name) if spec else None
            if prop is not None and value == prop.default:
                continue
            if prop is not None and prop.kind == "filters" and not value:
                continue
            out[name] = _copy(value)
        if (spec is not None and spec.container) or self.children:
            out["children"] = [c.to_dict() for c in self.children]
        if self.orelse:
            out["else"] = [c.to_dict() for c in self.orelse]
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str, rows_only: bool = False) -> "Node":
        data = _mapping(data, path)
        kind = _get(data, "type", path)
        spec = NODE_TYPES.get(kind)
        if spec is None:
            raise ProjectError(tr("report.error.node_type", type=kind), f"{path}.type")
        props: dict[str, Any] = {}
        for key, value in data.items():
            if key in ("type", "children", "else"):
                continue
            prop = spec.prop(key)
            if prop is None:
                raise ProjectError(tr("report.error.unknown_prop", prop=key), f"{path}.{key}")
            if value is None:
                continue
            props[key] = _prop_value(prop, value, f"{path}.{key}")
        if rows_only:
            if "children" in data or "else" in data:
                raise ProjectError(tr("report.error.no_children", type=kind), path)
            return cls(kind, props)
        children = _get(data, "children", path, list, required=False, default=[])
        orelse = _get(data, "else", path, list, required=False, default=[])
        if (children and not spec.container) or (orelse and kind != "if"):
            raise ProjectError(tr("report.error.no_children", type=kind), path)
        return cls(kind, props,
                   [cls.from_dict(c, f"{path}.children[{i}]") for i, c in enumerate(children)],
                   [cls.from_dict(c, f"{path}.else[{i}]") for i, c in enumerate(orelse)])

    def walk(self, path: str = "") -> "Iterator[tuple[str, Node]]":
        """Le nœud puis ses descendants, avec leur chemin (``body[0].children[1]``)."""
        yield path, self
        for i, child in enumerate(self.children):
            yield from child.walk(f"{path}.children[{i}]")
        for i, child in enumerate(self.orelse):
            yield from child.walk(f"{path}.else[{i}]")


@dataclass
class ReportSpec:
    name: str
    title: str = ""
    author: str = ""
    logo: str = ""
    format: str = ""            # vide : déduit de l'extension du fichier de sortie
    output: str = ""
    sections: list[SectionSpec] = field(default_factory=list)
    page: PageLayout | None = None                  # mise en page (rapport conçu ou modèle de document)
    body: list[Node] | None = None                  # arbre de blocs d'un rapport conçu
    view: str = ""                                  # vue filtrée du projet sur laquelle porte le rapport

    @property
    def designed(self) -> bool:
        """Vrai pour un rapport conçu (arbre de blocs), faux pour un rapport à sections."""
        return self.body is not None

    def to_dict(self) -> dict:
        out: dict[str, Any] = {"name": self.name}
        for key in ("title", "author", "logo", "format", "output", "view"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        if self.page is not None:
            out["page"] = self.page.to_dict()
        if self.body is not None:
            out["body"] = [n.to_dict() for n in self.body]
            if self.sections:
                out["sections"] = [s.to_dict() for s in self.sections]
        else:
            out["sections"] = [s.to_dict() for s in self.sections]
        return out

    def nodes(self) -> "Iterator[tuple[str, Node]]":
        """Tous les nœuds de l'arbre, avec leur chemin."""
        for i, node in enumerate(self.body or []):
            yield from node.walk(f"body[{i}]")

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
                view=str(_get(data, "view", path, (str, int), required=False, default="") or ""),
                sections=[SectionSpec.from_dict(s, f"{path}.sections[{i}]") for i, s in enumerate(sections)],
                page=PageLayout.from_dict(data["page"], f"{path}.page") if "page" in data else None,
                body=([Node.from_dict(n, f"{path}.body[{i}]")
                       for i, n in enumerate(_get(data, "body", path, list, required=False, default=[]))]
                      if "body" in data else None),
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


# --------------------------------------------------------------------------- blocs d'un rapport conçu
@dataclass
class Block:
    """Bloc produit par le moteur des rapports conçus ; ``path`` : chemin du nœud producteur."""

    path: str = field(default="", kw_only=True)


@dataclass
class HeadingBlock(Block):
    level: int
    text: str
    number: str = ""
    anchor: str = ""

    @property
    def label(self) -> str:
        return f"{self.number} {self.text}" if self.number else self.text


@dataclass
class ParagraphBlock(Block):
    text: str                                   # str ou RichText
    style: str = "normal"                       # normal | note | alert | quote | bullet | caption | more


@dataclass
class FieldsBlock(Block):
    rows: list[tuple[str, str, str | None]] = field(default_factory=list)   # libellé, valeur, statut


@dataclass
class TableBlock(Block):
    table: Table
    empty: str = ""


@dataclass
class RichBlock(Block):
    text: str                                   # RichText (ou texte simple)


@dataclass
class ImageData(Block):
    data: bytes
    content_type: str = "image/png"
    width_mm: float = 0
    caption: str = ""
    name: str = ""


@dataclass
class PageBreakBlock(Block):
    pass


@dataclass
class TocBlock(Block):
    title: str = ""
    entries: list[HeadingBlock] = field(default_factory=list)


@dataclass
class ColumnsBlock(Block):
    columns: list[tuple[int, list[Block]]] = field(default_factory=list)


@dataclass
class LayoutBlock(Block):
    landscape: bool = False
    break_before: bool = True
    blocks: list[Block] = field(default_factory=list)


@dataclass
class EmbeddedBlock(Block):
    section: Section
    level: int = 1


def iter_blocks(blocks) -> "Iterator[Block]":
    """Blocs dans l'ordre de lecture, ceux des colonnes et des sections de mise en page compris."""
    for block in blocks:
        yield block
        if isinstance(block, ColumnsBlock):
            for _width, inner in block.columns:
                yield from iter_blocks(inner)
        elif isinstance(block, LayoutBlock):
            yield from iter_blocks(block.blocks)


@dataclass
class ReportData:
    header: dict[str, str]
    sections: list[Section] = field(default_factory=list)
    page: PageLayout | None = None              # mise en page (rapport conçu)
    blocks: list[Block] | None = None           # blocs d'un rapport conçu
    template: Any = None                        # DocTemplate du modèle de document, s'il s'applique
    warnings: list[str] = field(default_factory=list)
    fields: dict[str, str] = field(default_factory=dict)    # champs globaux (page de garde, en-tête)
