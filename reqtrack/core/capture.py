"""Moteur de capture par expressions régulières (SDD_REQTRACK_FR_0160_a à SDD_REQTRACK_FR_0200_a,
SDD_REQTRACK_FR_0690_a).

Chaîne : TextSource --titres du type--> --preprocess--> TextSource filtré --split_elements-->
blocs --references / attributes / section / révisions / tableaux et images--> list[Element].
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field, replace
from typing import Callable

from ..errors import RuleError
from ..i18n import tr
from . import structure
from .model import DocType, Element, Heading, ImageRef, Location, Reference, RegexSpec, RichTable, TextBuilder, TextSource

REVISION_VERSIONS = ("final", "original")

DEFAULT_REF_SPLIT = re.compile(r"[,;\s]+")


@dataclass
class CompiledDocType:
    doc_type: DocType
    start: re.Pattern
    end: re.Pattern | None = None
    ignore_lines: list[re.Pattern] = field(default_factory=list)
    scope_start: re.Pattern | None = None
    scope_end: re.Pattern | None = None
    references: list[tuple] = field(default_factory=list)   # (ReferenceRule, pattern, item_re | None)
    attributes: list[tuple] = field(default_factory=list)   # (AttributeRule, pattern, split_re | None)
    revision: re.Pattern | None = None
    derived_marker: re.Pattern | None = None
    heading: re.Pattern | None = None
    numbering: re.Pattern | None = None


# --------------------------------------------------------------------------- compilation
def _compile(spec: RegexSpec | str, dt: str, rule: str, flags: int = 0) -> re.Pattern:
    try:
        return spec.compile() if isinstance(spec, RegexSpec) else re.compile(spec, flags)
    except re.error as exc:
        raise RuleError(tr("rule.syntax", error=exc.msg), dt, rule, exc.pos) from exc


def _require(pattern: re.Pattern, groups: tuple[str, ...], dt: str, rule: str,
             any_of: bool = False) -> re.Pattern:
    if any_of:
        if not any(g in pattern.groupindex for g in groups):
            raise RuleError(tr("rule.groups_missing", groups=" / ".join(groups)), dt, rule)
    else:
        for g in groups:
            if g not in pattern.groupindex:
                raise RuleError(tr("rule.group_missing", group=g), dt, rule)
    return pattern


def _steps(dt: DocType) -> list[tuple[str, Callable]]:
    """Étapes de compilation indépendantes : (clé, fonction sans argument)."""
    n = dt.name
    steps: list[tuple[str, Callable]] = [
        ("start", lambda: _require(_compile(dt.element.start, n, "element.start"), ("id",), n, "element.start"))
    ]
    if dt.element.end:
        steps.append(("end", lambda: _compile(dt.element.end, n, "element.end")))
    for i, spec in enumerate(dt.ignore_lines):
        steps.append(("ignore", lambda i=i, spec=spec: _compile(spec, n, f"ignore_lines[{i}]")))
    if dt.scope_start:
        steps.append(("scope_start", lambda: _compile(dt.scope_start, n, "scope_start")))
    if dt.scope_end:
        steps.append(("scope_end", lambda: _compile(dt.scope_end, n, "scope_end")))
    for i, rule in enumerate(dt.references):
        def ref_step(i=i, rule=rule):
            label = f"references[{i}] ({rule.name})"
            pat = _require(_compile(rule.pattern, n, label), ("ref", "refs"), n, label, any_of=True)
            item = None
            if rule.item_pattern:
                item = _compile(rule.item_pattern, n, f"{label}.item_pattern",
                                rule.pattern.flag_value() & ~re.MULTILINE)
            return (rule, pat, item)
        steps.append(("reference", ref_step))
    for i, rule in enumerate(dt.attributes):
        def attr_step(i=i, rule=rule):
            label = f"attributes[{i}] ({rule.name})"
            pat = _require(_compile(rule.pattern, n, label), ("value",), n, label)
            split = _compile(rule.split, n, f"{label}.split") if rule.split else None
            return (rule, pat, split)
        steps.append(("attribute", attr_step))
    if dt.revision:
        steps.append(("revision", lambda: _require(_compile(dt.revision, n, "revision"),
                                                   ("base", "rev"), n, "revision")))
    if dt.derived:
        steps.append(("derived", lambda: _compile(dt.derived.marker, n, "derived.marker")))
    if dt.structure and dt.structure.heading:
        steps.append(("heading", lambda: _require(_compile(dt.structure.heading, n, "structure.heading"),
                                                  ("title", "number"), n, "structure.heading", any_of=True)))
    if dt.structure and dt.structure.numbering:
        steps.append(("numbering", lambda: _require(_compile(dt.structure.numbering, n, "structure.numbering"),
                                                    ("number",), n, "structure.numbering")))
    if dt.structure and not dt.structure.level_separators:
        def separators_step():
            raise RuleError(tr("rule.separators"), n, "structure.level_separators")
        steps.append(("options", separators_step))
    options = dt.extractor_options or {}
    if "revisions" in options:
        def revisions_step():
            if options["revisions"] not in REVISION_VERSIONS:
                raise RuleError(tr("rule.revisions", values=" | ".join(REVISION_VERSIONS)), n,
                                "extractor_options.revisions")
        steps.append(("options", revisions_step))
    if options.get("heading_styles"):
        steps.append(("options", lambda: _compile(str(options["heading_styles"]), n,
                                                  "extractor_options.heading_styles", re.IGNORECASE)))
    return steps


def rule_errors(dt: DocType) -> list[RuleError]:
    """Toutes les erreurs de règles d'un type (validation du projet, éditeur de type)."""
    errors: list[RuleError] = []
    for _key, step in _steps(dt):
        try:
            step()
        except RuleError as exc:
            errors.append(exc)
    return errors


_COMPILED: dict[tuple[str, str], CompiledDocType] = {}


def _fingerprint(dt: DocType) -> str:
    return repr(dt.to_dict())


def compile_doc_type(dt: DocType) -> CompiledDocType:
    """Compile toutes les règles d'un type (résultat mémorisé) ; lève la première RuleError."""
    key = (dt.name, _fingerprint(dt))
    cached = _COMPILED.get(key)
    if cached is not None:
        return cached
    values: dict = {"reference": [], "attribute": [], "ignore": [], "options": []}
    for name, step in _steps(dt):
        result = step()
        if name in ("reference", "attribute", "ignore", "options"):
            values[name].append(result)
        else:
            values[name] = result
    compiled = CompiledDocType(dt, values["start"], values.get("end"), values["ignore"],
                               values.get("scope_start"), values.get("scope_end"),
                               values["reference"], values["attribute"], values.get("revision"),
                               values.get("derived"), values.get("heading"), values.get("numbering"))
    if len(_COMPILED) > 256:
        _COMPILED.clear()
    _COMPILED[key] = compiled
    return compiled


# --------------------------------------------------------------------------- prétraitement
def _segment_texts(source: TextSource):
    """(texte du segment sans saut de ligne final, localisation) pour chaque segment."""
    offsets, text = source.offsets, source.text
    for i, off in enumerate(offsets):
        end = offsets[i + 1] if i + 1 < len(offsets) else len(text)
        seg = text[off:end]
        if seg.endswith("\n"):
            seg = seg[:-1]
        yield seg, source.locations[i]


def _remap(source: TextSource, target: TextSource, mapper: Callable[[int], int],
           inside: Callable[[int, int], bool] | None = None) -> TextSource:
    """Reporte titres, révisions, tableaux et images de ``source`` sur ``target`` (positions
    converties, ordre conservé) ; ``inside(début, fin)`` retient les tableaux et images de la zone
    conservée, et un tableau réduit à une étendue nulle est retiré."""
    target.headings = [replace(h, offset=mapper(h.offset)) for h in source.headings]
    target.revisions = [replace(r, start=mapper(r.start), end=mapper(r.end)) for r in source.revisions]
    tables = (t.mapped(mapper) for t in source.tables if inside is None or inside(t.start, t.end))
    target.tables = [t for t in tables if t.end > t.start]
    target.images = [replace(i, offset=mapper(i.offset)) for i in source.images
                     if inside is None or inside(i.offset, i.offset)]
    target.image_data = source.image_data
    return target


def slice_source(source: TextSource, start: int, end: int) -> TextSource:
    """Sous-texte [start:end] avec table de localisation, titres et révisions recalés ; un titre
    antérieur au début est ramené en tête (il englobe toujours le sous-texte)."""
    start = max(0, min(start, len(source.text)))
    end = max(start, min(end, len(source.text)))

    def mapper(pos: int) -> int:
        return max(0, min(pos, end) - start)

    def inside(a: int, b: int) -> bool:
        return b >= start and a <= end if a == b else b > start and a < end

    if not source.offsets:
        return _remap(source, TextSource(source.text[start:end], [], [], list(source.warnings)), mapper, inside)
    first = max(bisect.bisect_right(source.offsets, start) - 1, 0)
    offsets = [0]
    locations = [source.locations[first]]
    for off, loc in zip(source.offsets[first + 1:], source.locations[first + 1:]):
        if off >= end:
            break
        offsets.append(off - start)
        locations.append(loc)
    return _remap(source, TextSource(source.text[start:end], offsets, locations, list(source.warnings)),
                  mapper, inside)


def preprocess(source: TextSource, compiled: CompiledDocType) -> TextSource:
    """Retire les lignes ignorées puis restreint le texte à la zone d'analyse."""
    if compiled.ignore_lines:
        builder = TextBuilder()
        builder.warnings = list(source.warnings)
        # Table de correspondance des positions : (début ancien, début nouveau, longueur conservée).
        old_starts: list[int] = []
        new_starts: list[int] = []
        kept: list[int] = []
        for (seg, loc), off in zip(_segment_texts(source), source.offsets):
            for line in seg.split("\n"):
                old_starts.append(off)
                new_starts.append(builder.pos)
                if any(p.fullmatch(line.strip()) for p in compiled.ignore_lines):
                    kept.append(0)
                else:
                    builder.add(line, loc)
                    kept.append(len(line) + 1)
                off += len(line) + 1

        def mapper(pos: int) -> int:
            i = bisect.bisect_right(old_starts, pos) - 1
            if i < 0:
                return 0
            return new_starts[i] + min(pos - old_starts[i], kept[i])

        source = _remap(source, builder.build(), mapper)
    if compiled.scope_start or compiled.scope_end:
        start, end = 0, len(source.text)
        if compiled.scope_start:
            m = compiled.scope_start.search(source.text)
            if m:
                start = m.end()
        if compiled.scope_end:
            m = compiled.scope_end.search(source.text, start)
            if m:
                end = m.start()
        source = slice_source(source, start, end)
    return source


# --------------------------------------------------------------------------- découpage
@dataclass
class Block:
    match: re.Match
    start: int
    end: int
    text: str
    extent: int = -1          # fin de l'élément avant retrait des blancs finaux (contenu riche)


def split_elements(text: str, compiled: CompiledDocType, headings: list[Heading] | tuple = ()) -> list[Block]:
    """Découpe le texte : un élément va de son début à sa fin, au début suivant ou à la fin.

    Avec ``stop_at_heading``, un élément s'arrête au premier titre de ``headings`` situé après sa
    ligne de début ; la règle de fin est cherchée jusque-là, la plus proche l'emporte."""
    starts = list(compiled.start.finditer(text))
    stop = compiled.doc_type.element.stop_at_heading and bool(headings)
    offsets = sorted(h.offset for h in headings) if stop else []
    blocks: list[Block] = []
    for i, m in enumerate(starts):
        begin = m.start()
        limit = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        if stop:
            k = bisect.bisect_right(offsets, _line_end(text, begin))
            if k < len(offsets) and offsets[k] < limit:
                limit = offsets[k]
        finish = limit
        if compiled.end is not None:
            # La fin est incluse dans l'élément ; une fin exclusive s'écrit avec une
            # assertion avant, par exemple ^(?=#{1,6}\s) pour s'arrêter avant un titre.
            e = compiled.end.search(text, m.end(), limit)
            if e:
                finish = e.end()
        body = text[begin:finish].rstrip()
        blocks.append(Block(m, begin, begin + len(body), body, finish))
    return blocks


# --------------------------------------------------------------------------- références et attributs
def extract_references(block: str, compiled: CompiledDocType) -> list[Reference]:
    refs: list[Reference] = []
    seen: set[tuple[str, str]] = set()
    for rule, pattern, item_re in compiled.references:
        for m in pattern.finditer(block):
            groups = m.groupdict()
            targets: list[str] = []
            if groups.get("ref"):
                targets.append(groups["ref"].strip())
            value = groups.get("refs")
            if value:
                if item_re is not None:
                    targets.extend(x.group(0) for x in item_re.finditer(value))
                else:
                    targets.extend(t for t in DEFAULT_REF_SPLIT.split(value) if t)
            for target in targets:
                key = (target, rule.kind)
                if target and key not in seen:
                    seen.add(key)
                    refs.append(Reference(m.group(0).strip(), target, rule.name, rule.kind))
    return refs


def extract_attributes(block: str, compiled: CompiledDocType) -> dict[str, list[str]]:
    attrs: dict[str, list[str]] = {}
    for rule, pattern, split_re in compiled.attributes:
        values = [(m.group("value") or "").strip() for m in pattern.finditer(block)]
        if not rule.multiple:
            values = values[:1]
        if split_re is not None:
            values = [part.strip() for v in values for part in split_re.split(v)]
        values = [v for v in values if v]
        if values:
            attrs[rule.name] = values
    return attrs


# --------------------------------------------------------------------------- capture complète
def _line_end(text: str, pos: int) -> int:
    end = text.find("\n", pos)
    return len(text) if end < 0 else end


class RichIndex:
    """Tableaux et images rencontrant une étendue ; les tableaux de premier niveau ne se recouvrent
    pas, leurs fins sont donc croissantes."""

    def __init__(self, tables, images) -> None:
        self.tables = sorted(tables, key=lambda t: t.start)
        self.ends = [t.end for t in self.tables]
        self.images = sorted(images, key=lambda i: i.offset)
        self.offsets = [i.offset for i in self.images]

    def tables_in(self, start: int, end: int) -> list[RichTable]:
        """Tableaux de [start, end), positions relatives à ``start`` ; d'un tableau qui dépasse
        l'étendue, seules les lignes d'en-tête et les lignes qui la rencontrent sont gardées."""
        out: list[RichTable] = []
        k = bisect.bisect_right(self.ends, start)
        while k < len(self.tables) and self.tables[k].start < end:
            t = self.tables[k]
            k += 1
            if t.start < start or t.end > end:
                rows = [r for r, (a, b) in enumerate(t.row_spans)
                        if r < t.header_rows or (a < end and b > start) or (a == b and start <= a < end)]
                if not any(r >= t.header_rows for r in rows):
                    continue
                t = replace(t.select(rows), start=max(t.start, start), end=min(t.end, end))
            out.append(t.shifted(-start))
        return out

    def images_in(self, start: int, end: int) -> list[ImageRef]:
        lo = bisect.bisect_left(self.offsets, start)
        hi = bisect.bisect_left(self.offsets, end)
        return [i.shifted(-start) for i in self.images[lo:hi]]


@dataclass
class Capture:
    """Résultat de la capture d'un document : éléments, titres du texte prétraité (positions des
    éléments) et contenu des images par empreinte."""

    elements: list[Element]
    headings: tuple[Heading, ...] = ()
    image_data: dict[str, bytes] = field(default_factory=dict, repr=False)


def capture(source: TextSource, doc_alias: str, doc_type: DocType) -> list[Element]:
    """Éléments d'un document à partir de son texte extrait."""
    return capture_document(source, doc_alias, doc_type).elements


def capture_document(source: TextSource, doc_alias: str, doc_type: DocType) -> Capture:
    """Éléments, titres et images d'un document à partir de son texte extrait."""
    compiled = compile_doc_type(doc_type)
    headings = structure.document_headings(source, doc_type, compiled.heading, compiled.numbering)
    if headings != source.headings:
        source = replace(source, headings=headings)
    src = preprocess(source, compiled)
    sections = structure.SectionIndex(src.headings)
    revisions = structure.RevisionIndex(src.revisions)
    rich = RichIndex(src.tables, src.images) if (src.tables or src.images) else None
    elements: list[Element] = []
    for block in split_elements(src.text, compiled, src.headings):
        groups = block.match.groupdict()
        touching = revisions.within(block.start, block.end) if src.revisions else []
        extent = max(block.extent, block.end)
        elements.append(Element(
            doc=doc_alias,
            id=(groups.get("id") or "").strip(),
            title=(groups.get("title") or "").strip(),
            text=block.text,
            location=src.locate(block.start),
            start=block.start,
            end=block.end,
            references=extract_references(block.text, compiled),
            attributes=extract_attributes(block.text, compiled),
            derived_marker=bool(compiled.derived_marker and compiled.derived_marker.search(block.text)),
            section=sections.at(block.start, _line_end(src.text, block.start)),
            revisions=len(touching),
            revision_authors=structure.authors(touching),
            tables=rich.tables_in(block.start, extent) if rich else [],
            images=rich.images_in(block.start, extent) if rich else [],
        ))
    used = {i.sha256 for e in elements for i in e.image_refs()}
    return Capture(elements, tuple(src.headings), {k: v for k, v in src.image_data.items() if k in used})


def capture_text(text: str, doc_type: DocType, doc_alias: str = "texte") -> list[Element]:
    """Capture sur un texte brut (testeur, essais) : une ligne = un segment."""
    builder = TextBuilder()
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    for i, line in enumerate(lines, start=1):
        builder.add(line, Location(line=i))
    return capture(builder.build(), doc_alias, doc_type)
