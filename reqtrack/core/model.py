"""Modèle de données de REQTRACK (SDD_REQTRACK_FR_0010_a à SDD_REQTRACK_FR_0040_a).

Classes de données sans entrée-sortie. Chaque classe configurable possède ``to_dict`` et
``from_dict`` ; ``from_dict`` reçoit le chemin de clé YAML courant pour produire des
messages d'erreur localisés (``ProjectError.key_path``).
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any

from .. import SCHEMA_VERSION
from ..errors import ProjectError
from ..i18n import tr

ROLES = ("exigence", "test", "résultat")
LINK_KINDS = ("couvre", "vérifie", "résultat")
SEVERITIES = ("error", "warning", "info")
FLAG_NAMES = ("IGNORECASE", "MULTILINE", "DOTALL", "VERBOSE", "ASCII")
DEFAULT_FLAGS = ("MULTILINE",)


# --------------------------------------------------------------------------- utilitaires
def _get(data: dict, key: str, path: str, expected: type | tuple = str, required: bool = True,
         default: Any = None) -> Any:
    """Lit ``data[key]`` en contrôlant présence et type ; lève ProjectError localisée."""
    kp = f"{path}.{key}" if path else key
    if key not in data or data[key] is None:
        if required:
            raise ProjectError(tr("project.required"), kp)
        return default
    value = data[key]
    if expected is not None and not isinstance(value, expected):
        names = expected.__name__ if isinstance(expected, type) else "/".join(t.__name__ for t in expected)
        raise ProjectError(tr("project.type", expected=names), kp)
    return value


def _mapping(data: Any, path: str) -> dict:
    if not isinstance(data, dict):
        raise ProjectError(tr("project.not_mapping"), path)
    return data


# --------------------------------------------------------------------------- texte source
@dataclass(frozen=True)
class Location:
    """Position d'un élément dans son document source."""

    page: int | None = None
    paragraph: int | None = None
    line: int | None = None
    style: str | None = None

    def label(self) -> str:
        parts = []
        if self.page is not None:
            parts.append(tr("loc.page", page=self.page))
        if self.paragraph is not None:
            parts.append(tr("loc.paragraph", paragraph=self.paragraph))
        if self.line is not None:
            parts.append(tr("loc.line", line=self.line))
        if self.style:
            parts.append(f"[{self.style}]")
        return ", ".join(parts)

    def to_dict(self) -> dict:
        return {k: v for k, v in (("page", self.page), ("paragraph", self.paragraph),
                                  ("line", self.line), ("style", self.style)) if v is not None}

    @classmethod
    def from_dict(cls, data: dict | None) -> "Location":
        data = data or {}
        return cls(data.get("page"), data.get("paragraph"), data.get("line"), data.get("style"))


REVISION_KINDS = ("insertion", "suppression", "déplacement")
SECTION_SEPARATOR = " › "


@dataclass(frozen=True)
class Heading:
    """Titre reconnu dans le texte analysé (SDD_REQTRACK_FR_0580_a) : position, niveau (1 = plus
    haut), numéro et intitulé."""

    offset: int
    level: int
    number: str = ""
    title: str = ""

    def label(self) -> str:
        return " ".join(p for p in (self.number, self.title) if p)


DEFAULT_HEADING_STYLES = r"^(?:Heading|Titre)\s*(?P<level>\d)$"
MARKDOWN_HEADING = re.compile(r"^ {0,3}(?P<hashes>#{1,6})[ \t]+(?P<title>.+?)[ \t]*#*[ \t]*$")
MARKDOWN_FENCE = re.compile(r"^ {0,3}(```|~~~)")
NUMBERED_HEADING = re.compile(r"^(?P<number>\d+(?:\.\d+)*)\.?[ \t]+(?P<title>\S.*)$")


def split_number(text: str) -> tuple[str, str]:
    """« 3.2 Modèle » → (« 3.2 », « Modèle ») ; sans numéro : (« », texte aux blancs réduits)."""
    text = " ".join(text.split())
    m = NUMBERED_HEADING.match(text)
    return (m.group("number"), m.group("title")) if m else ("", text)


def markdown_headings(lines) -> list[tuple[int, Heading]]:
    """(indice de ligne, titre de position relative nulle) pour chaque titre ``#`` Markdown, hors
    blocs de code délimités par ``` ou ~~~."""
    found: list[tuple[int, Heading]] = []
    fence = ""
    for i, line in enumerate(lines):
        m = MARKDOWN_FENCE.match(line)
        if m:
            if not fence:
                fence = m.group(1)
            elif m.group(1) == fence:
                fence = ""
            continue
        if fence:
            continue
        m = MARKDOWN_HEADING.match(line)
        if m:
            number, title = split_number(m.group("title"))
            found.append((i, Heading(0, len(m.group("hashes")), number, title)))
    return found


@dataclass(frozen=True)
class Revision:
    """Modification suivie non acceptée (SDD_REQTRACK_FR_0570_a) : nature, auteur, date et étendue
    dans le texte analysé ; l'étendue est nulle pour un passage exclu de la version analysée."""

    kind: str
    author: str = ""
    date: str = ""
    start: int = 0
    end: int = 0

    def shifted(self, delta: int) -> "Revision":
        return Revision(self.kind, self.author, self.date, self.start + delta, self.end + delta)


# Formats d'image affichés par l'IHM et intégrés aux rapports ; les autres (EMF, WMF, SVG…) sont
# remplacés par un cadre portant leur nom et leur format.
DISPLAYABLE_IMAGES = ("image/png", "image/jpeg", "image/gif", "image/bmp", "image/tiff")
IMAGE_EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/bmp": ".bmp",
                    "image/tiff": ".tif", "image/x-emf": ".emf", "image/x-wmf": ".wmf",
                    "image/svg+xml": ".svg", "image/webp": ".webp"}


@dataclass(frozen=True)
class ImageRef:
    """Image d'un document (SDD_REQTRACK_FR_0680_a) : position dans le texte, empreinte SHA-256 du
    contenu, type MIME, dimensions en pixels à 96 ppp, texte de remplacement et nom."""

    offset: int
    sha256: str
    content_type: str = ""
    width: int = 0
    height: int = 0
    alt: str = ""
    name: str = ""

    @property
    def extension(self) -> str:
        ext = IMAGE_EXTENSIONS.get(self.content_type.lower())
        if ext:
            return ext
        suffix = Path(self.name).suffix.lower()
        return suffix if re.fullmatch(r"\.[a-z0-9]{1,5}", suffix) else ".bin"

    @property
    def displayable(self) -> bool:
        return self.content_type.lower() in DISPLAYABLE_IMAGES

    @property
    def format(self) -> str:
        """Format lisible (« PNG », « EMF »…)."""
        return self.extension.lstrip(".").upper().replace("JPG", "JPEG").replace("TIF", "TIFF")

    @property
    def label(self) -> str:
        """Texte de remplacement, à défaut nom de l'image."""
        return self.alt or self.name or self.sha256[:12]

    def shifted(self, delta: int) -> "ImageRef":
        return replace(self, offset=self.offset + delta)

    def to_dict(self) -> dict:
        out: dict = {"offset": self.offset, "sha256": self.sha256, "content_type": self.content_type,
                     "width": self.width, "height": self.height}
        if self.alt:
            out["alt"] = self.alt
        if self.name:
            out["name"] = self.name
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "ImageRef":
        return cls(int(data.get("offset", 0)), str(data["sha256"]), str(data.get("content_type") or ""),
                   int(data.get("width") or 0), int(data.get("height") or 0), str(data.get("alt") or ""),
                   str(data.get("name") or ""))


@dataclass(frozen=True)
class TableCell:
    """Cellule d'un tableau Word : texte, fusions et images (positions relatives au texte de la cellule)."""

    text: str = ""
    colspan: int = 1
    rowspan: int = 1
    images: tuple[ImageRef, ...] = ()

    def to_dict(self) -> dict:
        out: dict = {"text": self.text}
        if self.colspan != 1:
            out["colspan"] = self.colspan
        if self.rowspan != 1:
            out["rowspan"] = self.rowspan
        if self.images:
            out["images"] = [i.to_dict() for i in self.images]
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "TableCell":
        return cls(str(data.get("text") or ""), int(data.get("colspan") or 1), int(data.get("rowspan") or 1),
                   tuple(ImageRef.from_dict(i) for i in data.get("images") or []))


@dataclass(frozen=True)
class RichTable:
    """Structure d'un tableau Word (SDD_REQTRACK_FR_0680_a) : étendue du tableau et de chaque ligne
    dans le texte, lignes de cellules (cellules de continuation d'une fusion verticale omises) et
    nombre de lignes d'en-tête en tête du tableau."""

    start: int
    end: int
    rows: tuple[tuple[TableCell, ...], ...] = ()
    row_spans: tuple[tuple[int, int], ...] = ()
    header_rows: int = 0

    @property
    def columns(self) -> int:
        """Nombre de colonnes de la grille (fusions verticales comprises)."""
        widths = [0] * len(self.rows)
        for r, row in enumerate(self.rows):
            for cell in row:
                for k in range(r, min(r + cell.rowspan, len(self.rows))):
                    widths[k] += cell.colspan
        return max(widths, default=0)

    def grid_columns(self) -> list[list[int]]:
        """Colonne de grille de chaque cellule, ligne par ligne (cellules fusionnées verticalement
        au-dessus comprises)."""
        taken: dict[int, set[int]] = {}
        out: list[list[int]] = []
        for r, row in enumerate(self.rows):
            col, cols = 0, []
            for cell in row:
                while col in taken.get(r, ()):
                    col += 1
                cols.append(col)
                for k in range(r, r + max(cell.rowspan, 1)):
                    taken.setdefault(k, set()).update(range(col, col + max(cell.colspan, 1)))
                col += max(cell.colspan, 1)
            out.append(cols)
        return out

    def select(self, keep) -> "RichTable":
        """Tableau réduit aux lignes ``keep`` (indices) : une cellule fusionnée verticalement est
        placée dans la première ligne gardée qu'elle couvre, et sa fusion ramenée aux lignes gardées."""
        kept = sorted({k for k in keep if 0 <= k < len(self.rows)})
        index = {k: i for i, k in enumerate(kept)}
        new_rows: list[list[tuple[int, TableCell]]] = [[] for _ in kept]
        for r, (row, cols) in enumerate(zip(self.rows, self.grid_columns())):
            for cell, col in zip(row, cols):
                covered = [k for k in range(r, r + max(cell.rowspan, 1)) if k in index]
                if covered:
                    new_rows[index[covered[0]]].append((col, replace(cell, rowspan=len(covered))))
        spans = tuple(self.row_spans[k] for k in kept if k < len(self.row_spans))
        return replace(self, rows=tuple(tuple(c for _col, c in sorted(row, key=lambda x: x[0]))
                                        for row in new_rows),
                       row_spans=spans, header_rows=sum(1 for k in kept if k < self.header_rows))

    def shifted(self, delta: int) -> "RichTable":
        return replace(self, start=self.start + delta, end=self.end + delta,
                       row_spans=tuple((a + delta, b + delta) for a, b in self.row_spans))

    def mapped(self, mapper) -> "RichTable":
        return replace(self, start=mapper(self.start), end=mapper(self.end),
                       row_spans=tuple((mapper(a), mapper(b)) for a, b in self.row_spans))

    def to_dict(self) -> dict:
        out: dict = {"start": self.start, "end": self.end,
                     "rows": [[c.to_dict() for c in row] for row in self.rows],
                     "row_spans": [[a, b] for a, b in self.row_spans]}
        if self.header_rows:
            out["header_rows"] = self.header_rows
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "RichTable":
        return cls(int(data.get("start", 0)), int(data.get("end", 0)),
                   tuple(tuple(TableCell.from_dict(c) for c in row) for row in data.get("rows") or []),
                   tuple((int(a), int(b)) for a, b in data.get("row_spans") or []),
                   int(data.get("header_rows") or 0))


@dataclass
class TextSource:
    """Texte extrait d'un document et table des segments (position de début → localisation),
    avec les titres et les révisions qu'a reconnus l'extracteur, ordonnés par position, et le
    contenu riche des documents Word : tableaux, images hors tableaux et contenu des images."""

    text: str
    offsets: list[int] = field(default_factory=list)
    locations: list[Location] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    headings: list[Heading] = field(default_factory=list)
    revisions: list[Revision] = field(default_factory=list)
    tables: list[RichTable] = field(default_factory=list)
    images: list[ImageRef] = field(default_factory=list)
    image_data: dict[str, bytes] = field(default_factory=dict, repr=False)

    def locate(self, pos: int) -> Location:
        if not self.offsets:
            return Location()
        idx = bisect.bisect_right(self.offsets, pos) - 1
        return self.locations[max(idx, 0)]


class TextBuilder:
    """Construit un TextSource segment par segment (un segment = une ligne logique)."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._offsets: list[int] = []
        self._locations: list[Location] = []
        self._pos = 0
        self.warnings: list[str] = []
        self.headings: list[Heading] = []
        self.revisions: list[Revision] = []
        self.tables: list[RichTable] = []
        self.images: list[ImageRef] = []
        self.image_data: dict[str, bytes] = {}

    @property
    def pos(self) -> int:
        """Position du prochain segment dans le texte construit."""
        return self._pos

    def add(self, text: str, location: Location, revisions=(), heading: Heading | None = None) -> None:
        """Ajoute un segment ; ``revisions`` et ``heading`` sont positionnés relativement au segment.

        Les positions sont calculées sur le texte reçu : un segment qui porte des révisions ne doit
        pas contenir de retour chariot (les extracteurs DOCX n'en produisent pas)."""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        self._offsets.append(self._pos)
        self._locations.append(location)
        self._parts.append(text + "\n")
        if heading is not None:
            self.headings.append(Heading(self._pos + heading.offset, heading.level, heading.number,
                                         heading.title))
        self.revisions.extend(r.shifted(self._pos) for r in revisions)
        self._pos += len(text) + 1

    def mark(self) -> int:
        """Marque du prochain segment, pour ``text_from``."""
        return len(self._parts)

    def text_from(self, mark: int) -> str:
        """Texte ajouté depuis une marque, sans le saut de ligne final."""
        text = "".join(self._parts[mark:])
        return text[:-1] if text.endswith("\n") else text

    def add_table(self, table: RichTable) -> None:
        self.tables.append(table)

    def add_image(self, image: ImageRef) -> None:
        self.images.append(image)

    def add_image_data(self, sha256: str, data: bytes) -> None:
        self.image_data.setdefault(sha256, data)

    def build(self) -> TextSource:
        return TextSource("".join(self._parts), self._offsets, self._locations, list(self.warnings),
                          sorted(self.headings, key=lambda h: h.offset),
                          sorted(self.revisions, key=lambda r: (r.start, r.end)),
                          sorted(self.tables, key=lambda t: t.start), sorted(self.images, key=lambda i: i.offset),
                          dict(self.image_data))


# --------------------------------------------------------------------------- règles
@dataclass
class RegexSpec:
    """Expression régulière et ses options (noms des drapeaux du module re)."""

    pattern: str
    flags: list[str] = field(default_factory=lambda: list(DEFAULT_FLAGS))

    def flag_value(self) -> int:
        value = 0
        for name in self.flags:
            value |= getattr(re, name)
        return value

    def compile(self) -> re.Pattern:
        return re.compile(self.pattern, self.flag_value())

    def to_dict(self) -> str | dict:
        if list(self.flags) == list(DEFAULT_FLAGS):
            return self.pattern
        return {"pattern": self.pattern, "flags": list(self.flags)}

    @classmethod
    def from_value(cls, value: Any, path: str) -> "RegexSpec":
        """Accepte la forme abrégée (chaîne) ou ``{pattern, flags}``."""
        if isinstance(value, str):
            return cls(value)
        data = _mapping(value, path)
        return cls(_get(data, "pattern", path), cls._flags(data, path))

    @staticmethod
    def _flags(data: dict, path: str) -> list[str]:
        flags = _get(data, "flags", path, list, required=False, default=list(DEFAULT_FLAGS))
        for i, name in enumerate(flags):
            if name not in FLAG_NAMES:
                raise ProjectError(tr("project.type", expected=" | ".join(FLAG_NAMES)),
                                   f"{path}.flags[{i}]")
        return list(flags)


def _spec_with_flags(spec: RegexSpec) -> dict:
    """Pour les règles nommées : pattern et flags au même niveau que les autres clés."""
    out: dict = {"pattern": spec.pattern}
    if list(spec.flags) != list(DEFAULT_FLAGS):
        out["flags"] = list(spec.flags)
    return out


def _spec_from_rule(data: dict, path: str) -> RegexSpec:
    return RegexSpec(_get(data, "pattern", path), RegexSpec._flags(data, path))


def _opt_spec(data: dict, key: str, path: str) -> RegexSpec | None:
    value = data.get(key)
    return None if value is None else RegexSpec.from_value(value, f"{path}.{key}")


@dataclass
class ElementRule:
    start: RegexSpec
    end: RegexSpec | None = None
    stop_at_heading: bool = False      # fin au premier titre de la structure (SDD_REQTRACK_FR_0690_a)

    def to_dict(self) -> dict:
        out: dict = {"start": self.start.to_dict()}
        if self.end:
            out["end"] = self.end.to_dict()
        if self.stop_at_heading:
            out["stop_at_heading"] = True
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "ElementRule":
        data = _mapping(data, path)
        if "start" not in data:
            raise ProjectError(tr("project.required"), f"{path}.start")
        return cls(RegexSpec.from_value(data["start"], f"{path}.start"), _opt_spec(data, "end", path),
                   bool(_get(data, "stop_at_heading", path, bool, required=False, default=False)))


@dataclass
class ReferenceRule:
    name: str
    pattern: RegexSpec
    item_pattern: str | None = None
    kind: str = "couvre"

    def to_dict(self) -> dict:
        out: dict = {"name": self.name, **_spec_with_flags(self.pattern)}
        if self.item_pattern:
            out["item_pattern"] = self.item_pattern
        out["kind"] = self.kind
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "ReferenceRule":
        data = _mapping(data, path)
        return cls(_get(data, "name", path), _spec_from_rule(data, path),
                   _get(data, "item_pattern", path, required=False),
                   _get(data, "kind", path, required=False, default="couvre"))


@dataclass
class AttributeRule:
    name: str
    pattern: RegexSpec
    multiple: bool = False
    split: str | None = None

    def to_dict(self) -> dict:
        out: dict = {"name": self.name, **_spec_with_flags(self.pattern)}
        if self.multiple:
            out["multiple"] = True
        if self.split:
            out["split"] = self.split
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "AttributeRule":
        data = _mapping(data, path)
        return cls(_get(data, "name", path), _spec_from_rule(data, path),
                   bool(_get(data, "multiple", path, bool, required=False, default=False)),
                   _get(data, "split", path, required=False))


@dataclass
class DerivedRule:
    """Déclaration des éléments dérivés : marqueur et attribut de justification."""

    marker: RegexSpec
    justification_attribute: str = ""

    def to_dict(self) -> dict:
        return {"marker": self.marker.to_dict(),
                "justification_attribute": self.justification_attribute}

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "DerivedRule":
        data = _mapping(data, path)
        if "marker" not in data:
            raise ProjectError(tr("project.required"), f"{path}.marker")
        return cls(RegexSpec.from_value(data["marker"], f"{path}.marker"),
                   _get(data, "justification_attribute", path, required=False, default=""))


@dataclass
class StructureRule:
    """Reconnaissance des titres propre à un type de document (SDD_REQTRACK_FR_0590_a).

    ``heading`` remplace les titres fournis par l'extracteur ; groupes facultatifs ``level``,
    ``number``, ``hashes`` et ``title``. Les titres de niveau supérieur à ``max_level`` sont ignorés.
    ``numbering`` sépare le numéro (groupe ``number``) de l'intitulé (groupe ``title`` facultatif)
    de chaque titre, à défaut ``split_number`` ; ``level_separators`` : caractères qui séparent les
    niveaux d'un numéro, dont la profondeur donne le niveau d'un titre qui n'en a pas d'autre."""

    heading: RegexSpec | None = None
    max_level: int = 6
    numbering: RegexSpec | None = None
    level_separators: str = "."

    def is_default(self) -> bool:
        return self == StructureRule()

    def to_dict(self) -> dict:
        out: dict = {}
        if self.heading:
            out["heading"] = self.heading.to_dict()
        if self.max_level != 6:
            out["max_level"] = self.max_level
        if self.numbering:
            out["numbering"] = self.numbering.to_dict()
        if self.level_separators != ".":
            out["level_separators"] = self.level_separators
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "StructureRule":
        data = _mapping(data, path)
        level = _get(data, "max_level", path, int, required=False, default=6)
        if isinstance(level, bool) or not 1 <= level <= 9:
            raise ProjectError(tr("project.type", expected="1..9"), f"{path}.max_level")
        separators = _get(data, "level_separators", path, str, required=False, default=".")
        if not separators:
            raise ProjectError(tr("project.empty"), f"{path}.level_separators")
        return cls(_opt_spec(data, "heading", path), level, _opt_spec(data, "numbering", path), separators)


def _scalar_text(value: Any, path: str) -> str:
    """Valeur de paramètre : texte, nombre ou booléen écrit en YAML, ramené à une chaîne."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    raise ProjectError(tr("project.type", expected="str"), path)


def _param_values(data: dict, path: str) -> dict[str, str]:
    values = _get(data, "params", path, dict, required=False, default={})
    return {str(k): _scalar_text(v, f"{path}.params.{k}") for k, v in values.items()}


@dataclass
class TypeParam:
    """Paramètre d'un type générique, cité ``{{nom}}`` dans ses textes (SDD_REQTRACK_FR_0630_a).

    Sans valeur par défaut (``default`` à None), le paramètre est obligatoire."""

    name: str
    description: str = ""
    default: str | None = None

    @property
    def required(self) -> bool:
        return self.default is None

    def to_dict(self) -> dict:
        out: dict = {}
        if self.description:
            out["description"] = self.description
        if self.default is not None:
            out["default"] = self.default
        return out

    @classmethod
    def from_dict(cls, name: str, data: Any, path: str) -> "TypeParam":
        if data is None:
            return cls(name)
        if isinstance(data, str):                       # forme abrégée : la description seule
            return cls(name, data)
        data = _mapping(data, path)
        default = data.get("default")
        return cls(name, str(_get(data, "description", path, required=False, default="")),
                   None if default is None else _scalar_text(default, f"{path}.default"))


@dataclass
class DocType:
    """Type de document : rôle, options d'extraction et règles de capture.

    ``params`` déclare les paramètres d'un type générique (SDD_REQTRACK_FR_0630_a)."""

    name: str
    element: ElementRule
    role: str = "exigence"
    extractor: str | None = None
    extractor_options: dict = field(default_factory=dict)
    ignore_lines: list[RegexSpec] = field(default_factory=list)
    scope_start: RegexSpec | None = None
    scope_end: RegexSpec | None = None
    references: list[ReferenceRule] = field(default_factory=list)
    attributes: list[AttributeRule] = field(default_factory=list)
    revision: RegexSpec | None = None
    verdict_attribute: str | None = None
    verdict_map: dict[str, str] = field(default_factory=dict)
    date_attribute: str | None = None
    derived: DerivedRule | None = None
    structure: StructureRule | None = None
    params: dict[str, TypeParam] = field(default_factory=dict)

    def to_dict(self) -> dict:
        out: dict = {}
        if self.params:
            out["params"] = {n: p.to_dict() for n, p in self.params.items()}
        out["role"] = self.role
        if self.extractor:
            out["extractor"] = self.extractor
        if self.extractor_options:
            out["extractor_options"] = dict(self.extractor_options)
        if self.ignore_lines:
            out["ignore_lines"] = [s.to_dict() for s in self.ignore_lines]
        if self.scope_start:
            out["scope_start"] = self.scope_start.to_dict()
        if self.scope_end:
            out["scope_end"] = self.scope_end.to_dict()
        out["element"] = self.element.to_dict()
        if self.references:
            out["references"] = [r.to_dict() for r in self.references]
        if self.attributes:
            out["attributes"] = [a.to_dict() for a in self.attributes]
        if self.revision:
            out["revision"] = self.revision.to_dict()
        if self.verdict_attribute:
            out["verdict_attribute"] = self.verdict_attribute
        if self.verdict_map:
            out["verdict_map"] = dict(self.verdict_map)
        if self.date_attribute:
            out["date_attribute"] = self.date_attribute
        if self.derived:
            out["derived"] = self.derived.to_dict()
        if self.structure:
            out["structure"] = self.structure.to_dict()
        return out

    @classmethod
    def from_dict(cls, name: str, data: Any, path: str) -> "DocType":
        data = _mapping(data, path)
        if "element" not in data:
            raise ProjectError(tr("project.required"), f"{path}.element")
        refs = _get(data, "references", path, list, required=False, default=[])
        attrs = _get(data, "attributes", path, list, required=False, default=[])
        ignores = _get(data, "ignore_lines", path, list, required=False, default=[])
        derived = data.get("derived")
        structure = data.get("structure")
        params = _get(data, "params", path, dict, required=False, default={})
        return cls(
            name=name,
            params={str(n): TypeParam.from_dict(str(n), v, f"{path}.params.{n}") for n, v in params.items()},
            role=_get(data, "role", path, required=False, default="exigence"),
            extractor=_get(data, "extractor", path, required=False),
            extractor_options=_get(data, "extractor_options", path, dict, required=False, default={}),
            ignore_lines=[RegexSpec.from_value(v, f"{path}.ignore_lines[{i}]") for i, v in enumerate(ignores)],
            scope_start=_opt_spec(data, "scope_start", path),
            scope_end=_opt_spec(data, "scope_end", path),
            element=ElementRule.from_dict(data["element"], f"{path}.element"),
            references=[ReferenceRule.from_dict(v, f"{path}.references[{i}]") for i, v in enumerate(refs)],
            attributes=[AttributeRule.from_dict(v, f"{path}.attributes[{i}]") for i, v in enumerate(attrs)],
            revision=_opt_spec(data, "revision", path),
            verdict_attribute=_get(data, "verdict_attribute", path, required=False),
            verdict_map={str(k): str(v) for k, v in
                         _get(data, "verdict_map", path, dict, required=False, default={}).items()},
            date_attribute=_get(data, "date_attribute", path, required=False),
            derived=None if derived is None else DerivedRule.from_dict(derived, f"{path}.derived"),
            structure=None if structure is None else StructureRule.from_dict(structure, f"{path}.structure"),
        )


# --------------------------------------------------------------------------- projet
@dataclass
class DocumentRef:
    alias: str
    path: str
    type: str
    description: str = ""
    modifies: str = ""          # alias du document modifié (document modificateur), vide sinon
    params: dict[str, str] = field(default_factory=dict)    # valeurs des paramètres de son type

    def to_dict(self) -> dict:
        out: dict = {"alias": self.alias, "path": self.path, "type": self.type}
        if self.modifies:
            out["modifies"] = self.modifies
        if self.description:
            out["description"] = self.description
        if self.params:
            out["params"] = dict(self.params)
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "DocumentRef":
        data = _mapping(data, path)
        return cls(str(_get(data, "alias", path, (str, int))), _get(data, "path", path),
                   _get(data, "type", path), _get(data, "description", path, required=False, default=""),
                   str(_get(data, "modifies", path, (str, int), required=False, default="") or ""),
                   _param_values(data, path))


@dataclass
class Link:
    """Lien orienté du document aval vers le document amont."""

    downstream: str
    upstream: str
    kind: str = "couvre"

    @property
    def label(self) -> str:
        return f"{self.downstream}>{self.upstream}"

    def to_dict(self) -> dict:
        return {"downstream": self.downstream, "upstream": self.upstream, "kind": self.kind}

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "Link":
        data = _mapping(data, path)
        return cls(_get(data, "downstream", path), _get(data, "upstream", path),
                   _get(data, "kind", path, required=False, default="couvre"))


@dataclass
class CheckSpec:
    """Vérification déclarée. Avec ``use``, elle applique une vérification générique
    (SDD_REQTRACK_FR_0660_a) : ``kind`` et ``severity`` vides sont alors ceux de la générique,
    et ``params`` ne contient que les redéfinitions. Une vérification désactivée (``enabled``
    faux) reste enregistrée avec ses réglages, mais n'est pas exécutée (SDD_REQTRACK_FR_0260_a)."""

    kind: str
    severity: str = "error"
    documents: list[str] = field(default_factory=list)
    params: dict = field(default_factory=dict)
    name: str = ""
    use: str = ""
    enabled: bool = True

    def to_dict(self) -> dict:
        out: dict = {}
        if self.name:
            out["name"] = self.name
        if self.use:
            out["use"] = self.use
        if self.kind or not self.use:
            out["kind"] = self.kind
        if self.severity or not self.use:
            out["severity"] = self.severity
        out.update({"documents": list(self.documents), "params": dict(self.params)})
        if not self.enabled:
            out["enabled"] = False
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "CheckSpec":
        data = _mapping(data, path)
        use = str(_get(data, "use", path, required=False, default="") or "")
        return cls(_get(data, "kind", path, required=not use, default=""),
                   _get(data, "severity", path, required=False, default="" if use else "error"),
                   [str(d) for d in _get(data, "documents", path, list, required=False, default=[])],
                   _get(data, "params", path, dict, required=False, default={}),
                   _get(data, "name", path, required=False, default=""), use,
                   _get(data, "enabled", path, bool, required=False, default=True))


DEFAULT_LEVELS = ("C", "PC", "NC", "N/A")


def _levels(value: Any, path: str) -> list[str]:
    """Niveaux de conformité : liste, ou chaîne séparée par des virgules."""
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    if not isinstance(value, list):
        raise ProjectError(tr("project.type", expected="list"), path)
    return [_scalar_text(v, f"{path}[{i}]").strip() for i, v in enumerate(value)]


@dataclass
class ConformityConfig:
    """Matrice de conformité (SDD_REQTRACK_FR_0740_a) : documents concernés, attribut du niveau
    attendu, niveaux ordonnés du plus au moins conforme, niveau « non applicable », fichier des
    accords (niveaux convenus, relatif au répertoire du projet)."""

    file: str = ""
    documents: list[str] = field(default_factory=list)
    attribute: str = "conformite"
    levels: list[str] = field(default_factory=lambda: list(DEFAULT_LEVELS))
    not_applicable: str = "N/A"

    def to_dict(self) -> dict:
        return {"file": self.file, "documents": list(self.documents), "attribute": self.attribute,
                "levels": list(self.levels), "not_applicable": self.not_applicable}

    @classmethod
    def from_dict(cls, data: Any, path: str = "conformity") -> "ConformityConfig":
        data = _mapping(data, path)
        docs = _get(data, "documents", path, (list, str), required=False, default=[])
        docs = [d.strip() for d in docs.split(",") if d.strip()] if isinstance(docs, str) else docs
        levels = data.get("levels")
        return cls(file=_scalar_text(data.get("file") or "", f"{path}.file").strip(),
                   documents=[_scalar_text(d, f"{path}.documents[{i}]") for i, d in enumerate(docs)],
                   attribute=_scalar_text(data.get("attribute") or "conformite", f"{path}.attribute").strip(),
                   levels=list(DEFAULT_LEVELS) if levels is None else _levels(levels, f"{path}.levels"),
                   not_applicable=_scalar_text(data.get("not_applicable", "N/A") or "", f"{path}.not_applicable"
                                               ).strip())


@dataclass
class ViewCondition:
    """Condition d'une vue filtrée (SDD_REQTRACK_FR_0850_a) : éléments du document ``document``
    dont une valeur de l'attribut ``attribute`` correspond à l'expression ``pattern``."""

    document: str
    attribute: str
    pattern: str

    def label(self) -> str:
        return f"{self.document}.{self.attribute} ~ {self.pattern}"

    def to_dict(self) -> dict:
        return {"document": self.document, "attribute": self.attribute, "pattern": self.pattern}

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "ViewCondition":
        data = _mapping(data, path)
        return cls(_scalar_text(_get(data, "document", path, (str, int)), f"{path}.document").strip(),
                   _scalar_text(_get(data, "attribute", path, (str, int)), f"{path}.attribute").strip(),
                   _scalar_text(_get(data, "pattern", path, (str, int, float)), f"{path}.pattern"))


@dataclass
class ViewSpec:
    """Vue filtrée nommée du projet (SDD_REQTRACK_FR_0850_a) : conditions combinées en ET ;
    ``include_missing`` retient aussi les éléments qui n'ont pas l'attribut d'une condition."""

    name: str
    conditions: list[ViewCondition] = field(default_factory=list)
    description: str = ""
    include_missing: bool = False

    def to_dict(self) -> dict:
        out: dict = {"name": self.name}
        if self.description:
            out["description"] = self.description
        out["conditions"] = [c.to_dict() for c in self.conditions]
        if self.include_missing:
            out["include_missing"] = True
        return out

    @classmethod
    def from_dict(cls, data: Any, path: str) -> "ViewSpec":
        data = _mapping(data, path)
        conditions = _get(data, "conditions", path, list, required=False, default=[])
        return cls(_scalar_text(_get(data, "name", path, (str, int)), f"{path}.name").strip(),
                   [ViewCondition.from_dict(c, f"{path}.conditions[{i}]") for i, c in enumerate(conditions)],
                   _get(data, "description", path, required=False, default="") or "",
                   _get(data, "include_missing", path, bool, required=False, default=False))


DEFAULT_SETTINGS = {"propagate_status": True, "cache_dir": ".reqtrack_cache", "fail_on": "error"}


@dataclass
class Project:
    name: str = "Nouveau projet"
    version: str = ""
    description: str = ""
    base_dir: Path = field(default_factory=Path.cwd)
    schema_version: int = SCHEMA_VERSION
    settings: dict = field(default_factory=lambda: dict(DEFAULT_SETTINGS))
    plugins: list[str] = field(default_factory=list)
    libraries: list[str] = field(default_factory=list)         # chemins des bibliothèques (SDD_REQTRACK_FR_0640_a)
    doc_types: dict[str, DocType] = field(default_factory=dict)
    documents: list[DocumentRef] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    checks: list[CheckSpec] = field(default_factory=list)
    reports: list[dict] = field(default_factory=list)
    conformity: ConformityConfig | None = None                 # matrice de conformité (SDD_REQTRACK_FR_0740_a)
    views: list[ViewSpec] = field(default_factory=list)       # vues filtrées (SDD_REQTRACK_FR_0850_a)
    # non enregistrés : bibliothèques chargées (None si en erreur) et erreurs de chargement par indice
    loaded_libraries: list = field(default_factory=list, compare=False, repr=False)
    library_errors: dict[int, str] = field(default_factory=dict, compare=False, repr=False)
    # non enregistrés : accords de conformité lus (core.conformity.Agreements) et erreur de lecture
    agreements: object = field(default=None, compare=False, repr=False)
    agreements_error: str = field(default="", compare=False, repr=False)

    def document(self, alias: str) -> DocumentRef | None:
        return next((d for d in self.documents if d.alias == alias), None)

    def view(self, name: str) -> ViewSpec | None:
        return next((v for v in self.views if v.name == name), None)

    def upstream_links(self, alias: str) -> list[Link]:
        return [l for l in self.links if l.downstream == alias]

    def downstream_links(self, alias: str) -> list[Link]:
        return [l for l in self.links if l.upstream == alias]

    def resolve_path(self, doc: DocumentRef) -> Path:
        p = Path(doc.path)
        return p if p.is_absolute() else (Path(self.base_dir) / p)

    def setting(self, key: str):
        return self.settings.get(key, DEFAULT_SETTINGS.get(key))


# --------------------------------------------------------------------------- éléments
class Derivation(str, Enum):
    TRACED = "tracé"
    DERIVED_JUSTIFIED = "dérivé justifié"
    DERIVED_UNJUSTIFIED = "dérivé non justifié"
    DERIVED_UNDECLARED = "dérivé non déclaré"
    INCONSISTENT = "incohérent"


@dataclass
class Reference:
    raw: str
    target: str
    rule: str
    kind: str
    status: str | None = None          # resolved | unknown | obsolete
    resolved_doc: str | None = None
    current: str | None = None

    def to_dict(self) -> dict:
        return {"raw": self.raw, "target": self.target, "rule": self.rule, "kind": self.kind}

    @classmethod
    def from_dict(cls, data: dict) -> "Reference":
        return cls(data["raw"], data["target"], data["rule"], data["kind"])


@dataclass
class Element:
    doc: str
    id: str
    title: str = ""
    text: str = ""
    location: Location = field(default_factory=Location)
    start: int = 0
    end: int = 0
    references: list[Reference] = field(default_factory=list)
    attributes: dict[str, list[str]] = field(default_factory=dict)
    derivation: Derivation | None = None
    derived_marker: bool = False
    section: str = ""                      # chemin des titres englobants (SDD_REQTRACK_FR_0590_a)
    revisions: int = 0                     # révisions non acceptées touchant l'élément
    revision_authors: list[str] = field(default_factory=list)
    # contenu riche (SDD_REQTRACK_FR_0690_a) : positions relatives au début de l'élément
    tables: list[RichTable] = field(default_factory=list)
    images: list[ImageRef] = field(default_factory=list)
    # Attributs apportés par les documents modificateurs (surcouche calculée à l'analyse, jamais
    # enregistrée dans le cache ni dans les instantanés) : ils masquent les attributs propres de même nom.
    overlay: dict[str, list[str]] = field(default_factory=dict, compare=False, repr=False)

    @property
    def key(self) -> tuple[str, str]:
        return (self.doc, self.id)

    def attr(self, name: str, default: str = "") -> str:
        values = self.overlay.get(name) or self.attributes.get(name)
        return values[0] if values else default

    def values(self, name: str) -> list[str]:
        """Valeurs d'un attribut, surcouche des documents modificateurs comprise."""
        return list(self.overlay.get(name) or self.attributes.get(name) or [])

    def all_attributes(self) -> dict[str, list[str]]:
        """Attributs propres complétés (et masqués) par la surcouche des documents modificateurs."""
        return {**self.attributes, **self.overlay}

    def to_dict(self) -> dict:
        """Forme sérialisable du résultat de capture (cache) ; statuts d'analyse exclus."""
        return {"id": self.id, "title": self.title, "text": self.text,
                "location": self.location.to_dict(), "start": self.start, "end": self.end,
                "references": [r.to_dict() for r in self.references],
                "attributes": {k: list(v) for k, v in self.attributes.items()},
                "derived_marker": self.derived_marker,
                **({"section": self.section} if self.section else {}),
                **({"revisions": self.revisions, "revision_authors": list(self.revision_authors)}
                   if self.revisions else {}),
                **({"tables": [t.to_dict() for t in self.tables]} if self.tables else {}),
                **({"images": [i.to_dict() for i in self.images]} if self.images else {})}

    @property
    def rich(self) -> bool:
        """Vrai si l'élément a un contenu riche (tableaux ou images)."""
        return bool(self.tables or self.images)

    def image_refs(self) -> list[ImageRef]:
        """Toutes les images de l'élément, celles des cellules de ses tableaux comprises."""
        refs = list(self.images)
        for table in self.tables:
            refs.extend(img for row in table.rows for cell in row for img in cell.images)
        return refs

    @classmethod
    def from_dict(cls, doc: str, data: dict) -> "Element":
        return cls(doc, data["id"], data.get("title", ""), data.get("text", ""),
                   Location.from_dict(data.get("location")), data.get("start", 0), data.get("end", 0),
                   [Reference.from_dict(r) for r in data.get("references", [])],
                   {k: list(v) for k, v in (data.get("attributes") or {}).items()},
                   None, bool(data.get("derived_marker", False)), str(data.get("section") or ""),
                   int(data.get("revisions") or 0), [str(a) for a in data.get("revision_authors") or []],
                   [RichTable.from_dict(t) for t in data.get("tables") or []],
                   [ImageRef.from_dict(i) for i in data.get("images") or []])
