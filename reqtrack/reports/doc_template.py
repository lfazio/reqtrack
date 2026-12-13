"""Modèle de document Word des rapports (SDD_REQTRACK_FR_0840_a), sans tkinter.

Un modèle (``.docx`` ou ``.dotx``) donne aux rapports sa première page, qui devient leur page de
garde (champs ``{report.title}``, ``{project.name}``… remplacés), ses styles, ses polices, ses
couleurs, ses en-têtes et ses pieds de page. Il est lu une fois, en lecture seule, puis copié en
mémoire : REQTRACK ne le modifie jamais. ``create_template`` écrit un modèle de départ, par la
garde d'écriture.
"""
from __future__ import annotations

import base64
import io
import re
import zipfile
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from .. import guard
from ..compat import require
from ..errors import ReportError
from ..i18n import tr

WORD_MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
TEMPLATE_MAINS = ("application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml",)
FIELD_RE = re.compile(r"\{([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\}")
TEMPLATE_FIELDS = ("report.title", "report.author", "report.name", "project.name", "project.version",
                   "project.description", "date", "documents")
TEMPLATE_NONE = "none"
TEMPLATE_PROJECT = "project"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
V_NS = "urn:schemas-microsoft-com:vml"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
EMU_PER_PX = 9525

# styles candidats par type de bloc, dans l'ordre de préférence (noms comparés sans la casse)
CANDIDATES: dict[str, tuple[str, ...]] = {
    **{f"heading{n}": (f"Heading {n}", f"Titre {n}") for n in range(1, 10)},
    "title": ("Title", "Titre"),
    "paragraph": ("Normal",),
    "note": ("Encadré note", "Note"),
    "alert": ("Encadré alerte", "Alerte"),
    "quote": ("Quote", "Citation"),
    "bullet": ("List Bullet", "Liste à puces"),
    "caption": ("Caption", "Légende"),
    "toc": ("TOC Heading", "En-tête de table des matières"),
    "table": ("Tableau REQTRACK", "Table Grid", "Grille du tableau"),
    "fields": ("Fiche", "Tableau REQTRACK", "Table Grid", "Grille du tableau"),
}
TABLE_KEYS = ("table", "fields")
STYLE_KEYS = ("heading1", "heading2", "heading3", "heading4", "paragraph", "note", "alert", "quote", "bullet",
              "caption", "table", "fields")
# couleurs de thème : valeur de w:themeColor -> élément de a:clrScheme
THEME_COLORS = {"dark1": "dk1", "light1": "lt1", "dark2": "dk2", "light2": "lt2", "text1": "dk1",
                "background1": "lt1", "text2": "dk2", "background2": "lt2", "hyperlink": "hlink",
                "followedHyperlink": "folHlink", **{f"accent{n}": f"accent{n}" for n in range(1, 7)}}


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


@dataclass(frozen=True)
class StyleInfo:
    name: str
    type: str                     # paragraph | character | table | numbering
    builtin: bool = False


@dataclass(frozen=True)
class CoverCell:
    """Cellule de la feuille « Page de garde » d'un classeur."""
    text: str
    bold: bool = False
    italic: bool = False
    size: float = 0
    color: str = ""


@dataclass
class DocTemplate:
    """Modèle lu : contenu en mémoire et caractéristiques utiles aux rendus et à l'interface."""
    path: Path
    data: bytes
    cover_size: int = 0                     # éléments du corps formant la page de garde
    cover_section: bool = False             # la page de garde finit par un saut de section
    cover_break: bool = False               # elle finit par un saut de page dans son dernier paragraphe
    fields: list[str] = field(default_factory=list)
    styles: dict[str, StyleInfo] = field(default_factory=dict)
    fonts: dict[str, str] = field(default_factory=dict)          # body, heading
    font_size: float = 0
    heading_colors: dict[int, str] = field(default_factory=dict)  # #RRGGBB par niveau
    table_header_fill: str = ""             # #RRGGBB de la première ligne du style de tableau
    accent: str = ""
    page: dict = field(default_factory=dict)
    has_header: bool = False
    has_footer: bool = False
    has_logo: bool = False

    def style_name(self, name: str, kinds: tuple[str, ...]) -> str | None:
        info = self.styles.get(name.casefold())
        return info.name if info is not None and info.type in kinds else None

    def style_names(self, kind: str) -> list[str]:
        return sorted((s.name for s in self.styles.values() if s.type == kind), key=str.casefold)

    def summary(self) -> str:
        cover = tr("template.cover_first") if self.cover_size else tr("template.cover_none")
        fonts = " / ".join(dict.fromkeys(f for f in (self.fonts.get("heading"), self.fonts.get("body")) if f))
        return tr("template.summary", cover=cover, fields=len(self.fields),
                  logo=tr("template.logo") if self.has_logo else "", fonts=fonts or "—",
                  accent=self.accent or "—", styles=len(self.styles))


# --------------------------------------------------------------------------- résolution
def effective_template(project, spec=None, override=None) -> Path | None:
    """Modèle qui s'applique : ``override`` (CLI : chemin ou ``none``), puis ``page.template`` du
    rapport (``none`` ou chemin relatif au projet), puis ``settings.report_template`` du projet."""
    base = Path(getattr(project, "base_dir", ".") or ".")
    if override is not None:
        value = str(override).strip()
        if not value or value.lower() == TEMPLATE_NONE:
            return None
        if value.lower() != TEMPLATE_PROJECT:
            return Path(value).expanduser()
    page = getattr(spec, "page", None)
    value = str(page.template).strip() if page is not None and page.template else TEMPLATE_PROJECT
    if value.lower() == TEMPLATE_NONE:
        return None
    if value.lower() != TEMPLATE_PROJECT:
        return _resolve(base, value)
    value = str(project.setting("report_template") or "").strip()
    return _resolve(base, value) if value and value.lower() != TEMPLATE_NONE else None


def _resolve(base: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else base / path


# --------------------------------------------------------------------------- lecture
def _as_docx(raw: bytes) -> bytes:
    """Contenu d'un ``.docx`` ; un ``.dotx`` voit le type de son document principal corrigé en mémoire."""
    with zipfile.ZipFile(io.BytesIO(raw)) as src:
        types = src.read("[Content_Types].xml").decode("utf-8")
        if not any(t in types for t in TEMPLATE_MAINS):
            return raw
        for kind in TEMPLATE_MAINS:
            types = types.replace(kind, WORD_MAIN)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            for item in src.infolist():
                data = types.encode("utf-8") if item.filename == "[Content_Types].xml" else src.read(item)
                dst.writestr(item, data)
    return out.getvalue()


def _open(data: bytes):
    docx = require("docx", "python-docx")
    return docx.Document(io.BytesIO(data))


def load_template(path) -> DocTemplate:
    """Lit un modèle Word (lecture seule) ; ``ReportError`` s'il est absent, illisible ou non Word."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ReportError(tr("report.error.template_missing", path=path, error=exc.strerror or exc)) from exc
    try:
        data = _as_docx(raw)
        doc = _open(data)
    except ReportError:
        raise
    except Exception as exc:                 # zip invalide, XML invalide, type de contenu inattendu
        raise ReportError(tr("report.error.template_invalid", path=path, error=exc)) from exc
    tpl = DocTemplate(path, data)
    body = doc.element.body
    tpl.cover_size, tpl.cover_section, tpl.cover_break = cover_end(doc)
    cover = _body_children(body)[:tpl.cover_size]
    tpl.styles = {s.name.casefold(): StyleInfo(s.name, _style_type(s), bool(s.builtin))
                  for s in doc.styles if s.name}
    theme = _theme(doc)
    tpl.fonts = {"body": _style_font(doc, "Normal", theme), "heading": _style_font(doc, "Heading 1", theme)}
    tpl.fonts = {k: v for k, v in tpl.fonts.items() if v}
    tpl.font_size = _style_size(doc, "Normal")
    for level in range(1, 5):
        color = _style_color(doc, f"Heading {level}", theme)
        if color:
            tpl.heading_colors[level] = color
    accent = theme.get("colors", {}).get("accent1", "")
    tpl.accent = tpl.heading_colors.get(1) or (f"#{accent}" if accent else "")
    table_style = style_for(tpl, None, "table")
    tpl.table_header_fill = _first_row_fill(doc, table_style, theme) if table_style else ""
    tpl.page = _page(doc.sections[-1]) if len(doc.sections) else {}
    tpl.has_header = _hf_has_content(doc, "header")
    tpl.has_footer = _hf_has_content(doc, "footer")
    tpl.has_logo = any(_images(el) for el in cover) or bool(_first_page_header_images(doc))
    found: list[str] = []
    for paragraph in _field_paragraphs(doc, cover):
        for match in FIELD_RE.finditer(_paragraph_text(paragraph)):
            if match.group(1) not in found:
                found.append(match.group(1))
    tpl.fields = found
    return tpl


def _style_type(style) -> str:
    from docx.enum.style import WD_STYLE_TYPE
    return {WD_STYLE_TYPE.PARAGRAPH: "paragraph", WD_STYLE_TYPE.CHARACTER: "character",
            WD_STYLE_TYPE.TABLE: "table"}.get(style.type, "numbering")


def _body_children(body) -> list:
    """Éléments de contenu du corps (paragraphes, tableaux, contrôles), sans le ``sectPr`` final."""
    return [child for child in body if child.tag != _w("sectPr")]


def _style_chain(doc, style_id: str | None):
    """Style de paragraphe et ses styles de base, du plus proche au plus lointain."""
    seen = set()
    styles = doc.styles.element
    while style_id and style_id not in seen:
        seen.add(style_id)
        element = styles.find(f"{_w('style')}[@{_w('styleId')}='{style_id}']")
        if element is None:
            return
        yield element
        based = element.find(_w("basedOn"))
        style_id = based.get(_w("val")) if based is not None else None


def _has_page_break_before(doc, p) -> bool:
    def on(element) -> bool:
        flag = element.find(f"{_w('pPr')}/{_w('pageBreakBefore')}")
        return flag is not None and flag.get(_w("val"), "true") not in ("0", "false", "off")
    if on(p):
        return True
    p_pr = p.find(_w("pPr"))
    if p_pr is not None and p_pr.find(_w("pageBreakBefore")) is not None:
        return False               # désactivé explicitement sur le paragraphe
    style = p.find(f"{_w('pPr')}/{_w('pStyle')}")
    return any(on(element) for element in _style_chain(doc, style.get(_w("val")) if style is not None else None))


def _outside_textbox(element, stop) -> bool:
    node = element.getparent()
    while node is not None and node is not stop:
        if node.tag == _w("txbxContent"):
            return False
        node = node.getparent()
    return True


def _page_break(p):
    """Premier saut de page explicite d'un paragraphe, hors zones de texte."""
    for br in p.iter(_w("br")):
        if br.get(_w("type")) == "page" and _outside_textbox(br, p):
            return br
    return None


def cover_end(doc) -> tuple[int, bool, bool]:
    """Page de garde : (nombre d'éléments du corps, fin par saut de section, fin par saut de page
    dans le dernier paragraphe). Sans rupture, tout le corps ; corps vide : aucune page de garde."""
    children = _body_children(doc.element.body)
    for i, child in enumerate(children):
        if child.tag != _w("p"):
            continue
        if i and _has_page_break_before(doc, child):
            return i, False, False
        if _page_break(child) is not None:
            return i + 1, False, True
        if child.find(f"{_w('pPr')}/{_w('sectPr')}") is not None:
            return i + 1, True, False
    return len(children), False, False


def _theme(doc) -> dict:
    """Polices (``major``, ``minor``) et couleurs (``accent1``…) du thème du document."""
    import xml.etree.ElementTree as ET
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    try:
        part = doc.part.part_related_by(RT.THEME)
    except KeyError:
        return {}
    try:
        root = ET.fromstring(part.blob)
    except ET.ParseError:
        return {}
    ns = {"a": A_NS}
    fonts = {}
    for kind in ("major", "minor"):
        latin = root.find(f".//a:fontScheme/a:{kind}Font/a:latin", ns)
        if latin is not None and latin.get("typeface"):
            fonts[kind] = latin.get("typeface")
    colors = {}
    scheme = root.find(".//a:clrScheme", ns)
    if scheme is not None:
        for child in scheme:
            name = child.tag.rsplit("}", 1)[-1]
            srgb = child.find("a:srgbClr", ns)
            sys_clr = child.find("a:sysClr", ns)
            value = srgb.get("val") if srgb is not None else (sys_clr.get("lastClr") if sys_clr is not None else "")
            if value:
                colors[name] = value.upper()
    return {"fonts": fonts, "colors": colors}


def _style_id(doc, name: str) -> str | None:
    try:
        return doc.styles[name].style_id
    except KeyError:
        return None


def _rpr_values(doc, name: str, tag: str):
    """Élément ``w:rPr/<tag>`` d'un style, de ses styles de base, puis des valeurs par défaut du document."""
    for element in _style_chain(doc, _style_id(doc, name)):
        found = element.find(f"{_w('rPr')}/{_w(tag)}")
        if found is not None:
            yield found
    defaults = doc.styles.element.find(f"{_w('docDefaults')}/{_w('rPrDefault')}/{_w('rPr')}/{_w(tag)}")
    if defaults is not None:
        yield defaults


def _style_font(doc, name: str, theme: dict) -> str:
    for fonts in _rpr_values(doc, name, "rFonts"):
        if fonts.get(_w("ascii")):
            return fonts.get(_w("ascii"))
        ref = fonts.get(_w("asciiTheme")) or ""
        if ref:
            kind = "major" if ref.startswith("major") else "minor"
            return theme.get("fonts", {}).get(kind, "")
    return ""


def _style_size(doc, name: str) -> float:
    for size in _rpr_values(doc, name, "sz"):
        try:
            return int(size.get(_w("val"))) / 2
        except (TypeError, ValueError):
            continue
    return 0


def _color(element, theme: dict, attr: str = "val", theme_attr: str = "themeColor") -> str:
    value = (element.get(_w(attr)) or "").strip()
    if value and value.lower() != "auto" and re.fullmatch(r"[0-9A-Fa-f]{6}", value):
        return f"#{value.upper()}"
    ref = element.get(_w(theme_attr))
    resolved = theme.get("colors", {}).get(THEME_COLORS.get(ref or "", ""), "")
    return f"#{resolved}" if resolved else ""


def _style_color(doc, name: str, theme: dict) -> str:
    for color in _rpr_values(doc, name, "color"):
        value = _color(color, theme)
        if value:
            return value
    return ""


def _first_row_fill(doc, name: str, theme: dict) -> str:
    for element in _style_chain(doc, _style_id(doc, name)):
        for part in element.findall(_w("tblStylePr")):
            if part.get(_w("type")) == "firstRow":
                shd = part.find(f"{_w('tcPr')}/{_w('shd')}")
                if shd is not None:
                    value = _color(shd, theme, "fill", "themeFill")
                    if value:
                        return value
    return ""


def _page(section) -> dict:
    def mm(value) -> float:
        return round(value / 36000, 1) if value is not None else 0
    out = {"width_mm": mm(section.page_width), "height_mm": mm(section.page_height),
           "margins_mm": mm(section.left_margin)}
    out["orientation"] = "landscape" if out["width_mm"] > out["height_mm"] else "portrait"
    return out


def _hf_parts(doc, kind: str) -> list:
    """Parties d'en-tête (``header``) ou de pied (``footer``) du paquet."""
    marker = f"wordprocessingml.{kind}+xml"
    return [part for part in doc.part.package.iter_parts() if part.content_type.endswith(marker)]


def _hf_has_content(doc, kind: str) -> bool:
    """La dernière section a-t-elle un en-tête (ou pied) par défaut non vide, éventuellement hérité ?"""
    for section in reversed(doc.sections):
        hf = getattr(section, kind)
        if not hf.is_linked_to_previous:
            element = hf._element
            return bool("".join(t.text or "" for t in element.iter(_w("t"))).strip()) or bool(_images(element)) \
                or element.find(f".//{_w('fldSimple')}") is not None \
                or element.find(f".//{_w('instrText')}") is not None
    return False


def _images(element) -> list[str]:
    """Identifiants de relation des images d'un élément (DrawingML et VML), hors repli ``mc:Fallback``."""
    return [rid for rid, _width in _image_refs(element)]


def _image_refs(element) -> list[tuple[str, int | None]]:
    """Images d'un élément : identifiant de relation et largeur affichée dans Word, en pixels à
    96 ppp (``wp:extent`` d'un dessin, ``width`` du style d'une forme VML), ``None`` si inconnue."""
    out = []
    for node in element.iter(f"{{{A_NS}}}blip", f"{{{V_NS}}}imagedata"):
        ancestors = list(node.iterancestors())
        if any(a.tag == f"{{{MC_NS}}}Fallback" for a in ancestors):
            continue
        rid = node.get(f"{{{R_NS}}}embed") or node.get(f"{{{R_NS}}}id")
        if rid:
            out.append((rid, _display_width(ancestors)))
    return out


def _display_width(ancestors) -> int | None:
    for a in ancestors:
        if a.tag in (f"{{{WP_NS}}}inline", f"{{{WP_NS}}}anchor"):
            extent = a.find(f"{{{WP_NS}}}extent")
            try:
                return round(int(extent.get("cx")) / 9525) if extent is not None else None
            except (TypeError, ValueError):
                return None
        if a.tag == f"{{{V_NS}}}shape":
            match = re.search(r"width:\s*([\d.]+)\s*(pt|in|cm|mm|px)?", a.get("style") or "")
            if match:
                factor = {"pt": 96 / 72, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4}.get(match.group(2) or "px", 1)
                return round(float(match.group(1)) * factor)
            return None
    return None


def _first_page_header_images(doc) -> list[tuple[object, str]]:
    """Images de l'en-tête de première page de la première section (logo d'une page de garde)."""
    if not len(doc.sections):
        return []
    section = doc.sections[0]
    if not section.different_first_page_header_footer:
        header = section.header
    else:
        header = section.first_page_header
    if header.is_linked_to_previous:
        return []
    part = header.part
    return [(part, rid) for rid in _images(header._element)]


def _first_page_header_refs(doc) -> list[tuple[object, str, int | None]]:
    """Comme ``_first_page_header_images``, avec la largeur affichée de chaque image."""
    found = _first_page_header_images(doc)
    if not found:
        return []
    part = found[0][0]
    header = doc.sections[0].first_page_header if doc.sections[0].different_first_page_header_footer \
        else doc.sections[0].header
    return [(part, rid, width) for rid, width in _image_refs(header._element)]


def _paragraph_text(p) -> str:
    return "".join(t.text or "" for t in _own_texts(p))


def _own_texts(p) -> list:
    """Textes (``w:t``) d'un paragraphe, sans ceux des paragraphes imbriqués (zones de texte)."""
    out = []
    for t in p.iter(_w("t")):
        node = t.getparent()
        while node is not None and node.tag != _w("p"):
            node = node.getparent()
        if node is p:
            out.append(t)
    return out


def _field_paragraphs(doc, cover) -> list:
    """Paragraphes où les champs sont cherchés : page de garde (tableaux et zones de texte compris),
    en-têtes et pieds de page de toutes les sections."""
    out = [p for element in cover for p in element.iter(_w("p"))]
    for kind in ("header", "footer"):
        for part in _hf_parts(doc, kind):
            out.extend(part.element.iter(_w("p")))
    return out


# --------------------------------------------------------------------------- champs
def template_values(result, spec, header: dict | None = None) -> dict[str, str]:
    """Valeurs des champs d'un modèle : les champs globaux du moteur de rapports conçus."""
    from datetime import datetime
    from .template import global_values
    return global_values(result, spec, datetime.now())


def replace_fields(document, values: dict[str, str], cover=None) -> list[str]:
    """Remplace les champs de la page de garde (``cover`` : éléments du corps, tout le corps par
    défaut) et des en-têtes et pieds ; rend les champs inconnus, laissés tels quels."""
    body = document.element.body
    elements = _body_children(body) if cover is None else cover
    unknown: list[str] = []
    for p in _field_paragraphs(document, elements):
        for name in _replace_in_paragraph(p, values):
            if name not in unknown:
                unknown.append(name)
    return unknown


def _replace_in_paragraph(p, values: dict[str, str]) -> list[str]:
    """Champs d'un paragraphe, même découpés sur plusieurs runs : le remplacement va dans le premier
    run touché (sa mise en forme est gardée), le reste du champ est retiré des suivants."""
    texts = _own_texts(p)
    full = "".join(t.text or "" for t in texts)
    if "{" not in full:
        return []
    spans, pos = [], 0
    for t in texts:
        spans.append((pos, pos + len(t.text or "")))
        pos += len(t.text or "")
    unknown = []
    for match in reversed(list(FIELD_RE.finditer(full))):
        name = match.group(1)
        if name not in values:
            unknown.append(name)
            continue
        start, end = match.span()
        first = True
        for t, (a, b) in zip(texts, spans):
            if b <= start or a >= end or (a == b):
                continue
            text = t.text or ""
            lo, hi = max(start, a) - a, min(end, b) - a
            t.text = text[:lo] + (str(values[name]) if first else "") + text[hi:]
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            first = False
    return list(reversed(unknown))


# --------------------------------------------------------------------------- styles
def style_for(tpl: DocTemplate, page, key: str, level: int = 0) -> str | None:
    """Style du modèle associé à un type de bloc : correspondance ``page.styles``, sinon premier
    candidat présent ; ``None`` : mise en forme REQTRACK."""
    mkey = f"heading{min(max(level, 1), 9)}" if key == "heading" else key
    kinds = ("table",) if mkey in TABLE_KEYS else ("paragraph",)
    mapping = getattr(page, "styles", None) or {}
    if mapping.get(mkey):
        name = tpl.style_name(str(mapping[mkey]), kinds)
        if name:
            return name
    for candidate in CANDIDATES.get(mkey, ()):
        name = tpl.style_name(candidate, kinds)
        if name:
            return name
    return None


# --------------------------------------------------------------------------- DOCX
def open_document(tpl: DocTemplate, values: dict[str, str] | None = None, warnings: list | None = None):
    """Document python-docx tiré du modèle : page de garde seule (champs remplacés), styles, page,
    en-têtes et pieds gardés ; saut de page ajouté après la page de garde sauf saut de section."""
    doc = _open(tpl.data)
    body = doc.element.body
    children = _body_children(body)
    for element in children[tpl.cover_size:]:
        body.remove(element)
    cover = children[:tpl.cover_size]
    if tpl.cover_break and cover:
        _truncate_after_break(cover[-1])
    unknown = replace_fields(doc, dict(values or {}), cover)
    if warnings is not None:
        for name in unknown:
            warnings.append(tr("report.warning.template_field", field="{" + name + "}", path=tpl.path.name))
    if cover and not tpl.cover_section:
        last = cover[-1]
        if last.tag == _w("p"):
            run = _make(_w("r"))
            run.append(_make(_w("br"), {_w("type"): "page"}))
            last.append(run)
        else:
            doc.add_page_break()
    return doc


def _make(tag: str, attrs: dict | None = None):
    from docx.oxml import OxmlElement
    element = OxmlElement(tag.replace(f"{{{W_NS}}}", "w:"))
    for key, value in (attrs or {}).items():
        element.set(key, value)
    return element


def _truncate_after_break(p) -> None:
    """Retire du paragraphe le premier saut de page et tout ce qui le suit."""
    br = _page_break(p)
    if br is None:
        return
    node = br
    while node is not p:
        parent = node.getparent()
        for sibling in list(node.itersiblings()):
            parent.remove(sibling)
        node = parent
    br.getparent().remove(br)


# --------------------------------------------------------------------------- HTML
def css_vars(tpl: DocTemplate) -> str:
    """Feuille de style tirée du modèle : polices, taille, couleurs des titres, accent, en-tête de tableau."""
    body = tpl.fonts.get("body", "")
    heading = tpl.fonts.get("heading", "") or body
    fallback = '"Segoe UI", "DejaVu Sans", Arial, sans-serif'
    th = tpl.table_header_fill or "#D9D9D9"
    th_text = "#FFFFFF" if _dark(th) else "#1B1B1B"
    accent = tpl.accent or "#1F3864"
    out = [f":root {{ --accent:{accent}; --head:{accent}; --th:{th}; --th-text:{th_text}; "
           f"--font:{_font(body, fallback)}; }}"]
    if body:
        out.append(f"body, body.designed {{ font-family: {_font(body, fallback)}; }}")
    if tpl.font_size:
        out.append(f"body.designed {{ font-size: {tpl.font_size:g}pt; }}")
    if heading:
        out.append(f"h1, h2, h3, h4, h5, h6 {{ font-family: {_font(heading, fallback)}; }}")
    for level, color in sorted(tpl.heading_colors.items()):
        out.append(f"h{level}, body.designed h{level} {{ color: {color}; }}")
    out.append("th, body.designed th, dl.fields dt { background: var(--th); color: var(--th-text); }")
    out.append("div.cover p { margin: 4px 0; } div.cover table { width: auto; } "
               "div.cover .logo { float: right; max-height: 90px; }")
    return "\n" + "\n".join(out) + "\n"


def _font(name: str, fallback: str) -> str:
    return f'"{name}", {fallback}' if name else fallback


def _dark(color: str) -> bool:
    value = color.lstrip("#")
    try:
        r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return False
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255 < 0.5


def _cover_doc(tpl: DocTemplate, values: dict[str, str]):
    doc = _open(tpl.data)
    children = _body_children(doc.element.body)[:tpl.cover_size]
    if tpl.cover_break and children:
        _truncate_after_break(children[-1])
    replace_fields(doc, values, children)
    return doc, children


def cover_html(tpl: DocTemplate, values: dict[str, str]) -> str:
    """Page de garde en HTML : paragraphes (styles de titre, gras, italique, couleur, taille),
    tableaux, images en ``data:`` ; logo de l'en-tête de première page."""
    if not tpl.cover_size:
        return ""
    from docx.table import Table as DocxTable
    from docx.text.paragraph import Paragraph
    doc, children = _cover_doc(tpl, values)
    out = []
    for part, rid, width in _first_page_header_refs(doc)[:1]:
        out.append(_img_tag(part, rid, "logo", width))
    for element in children:
        if element.tag == _w("p"):
            out.append(_paragraph_html(Paragraph(element, doc._body), doc.part))
        elif element.tag == _w("tbl"):
            table = DocxTable(element, doc._body)
            rows = []
            for row in table.rows:
                cells = "".join(f"<td>{'<br>'.join(_paragraph_inner(p, doc.part) for p in cell.paragraphs)}</td>"
                                for cell in _unique_cells(row))
                rows.append(f"<tr>{cells}</tr>")
            out.append(f'<table class="cover-table">{"".join(rows)}</table>')
    return "\n".join(o for o in out if o)


def _unique_cells(row):
    seen = []
    for cell in row.cells:
        if not any(cell._tc is s._tc for s in seen):
            seen.append(cell)
    return seen


def _paragraph_html(paragraph, part) -> str:
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    tag = "p"
    css = []
    if style.casefold() in ("title", "titre"):
        tag = "h1"
    elif style.casefold() in ("subtitle", "sous-titre"):
        css.append("font-size:1.3em; color:#555")         # remplacés par ceux du style s'il les définit
    else:
        match = re.fullmatch(r"(?:heading|titre) (\d)", style.casefold())
        if match:
            tag = f"h{min(int(match.group(1)) + 1, 6)}"
    font = paragraph.style.font if paragraph.style is not None else None
    if font is not None and font.size:                            # taille et couleur du style Word
        css.append(f"font-size:{font.size.pt:g}pt")
    if font is not None and font.color is not None and font.color.type is not None and font.color.rgb:
        css.append(f"color:#{font.color.rgb}")
    alignment = paragraph.alignment if paragraph.alignment is not None else \
        (paragraph.style.paragraph_format.alignment if paragraph.style is not None else None)
    if alignment is not None:
        css.append("text-align:" + {1: "center", 2: "right", 3: "justify"}.get(int(alignment), "left"))
    inner = _paragraph_inner(paragraph, part)
    for box in paragraph._p.iter(_w("txbxContent")):
        if any(a.tag == f"{{{MC_NS}}}Fallback" for a in box.iterancestors()):
            continue
        texts = [escape(_paragraph_text(p)) for p in box.iter(_w("p"))]
        inner += '<span class="textbox">' + "<br>".join(t for t in texts if t) + "</span>"
    style_attr = f' style="{"; ".join(css)}"' if css else ""
    return f"<{tag}{style_attr}>{inner or '&nbsp;'}</{tag}>"


def _paragraph_inner(paragraph, part) -> str:
    out = []
    for run in paragraph.runs:
        for rid, width in _image_refs(run._r):
            out.append(_img_tag(part, rid, width=width))
        text = escape(run.text or "")
        if not text:
            continue
        css = []
        if run.font.color is not None and run.font.color.type is not None and run.font.color.rgb is not None:
            css.append(f"color:#{run.font.color.rgb}")
        if run.font.size:
            css.append(f"font-size:{run.font.size.pt:g}pt")
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        out.append(f'<span style="{"; ".join(css)}">{text}</span>' if css else text)
    return "".join(out)


def _img_tag(part, rid: str, css: str = "", width: int | None = None) -> str:
    """Image en ``data:`` ; ``width`` : largeur affichée dans Word (pixels), reprise dans la page."""
    try:
        target = part.related_parts[rid]
    except KeyError:
        return ""
    data = base64.b64encode(target.blob).decode("ascii")
    klass = f' class="{css}"' if css else ""
    size = f' style="width:{width}px; max-width:100%; height:auto"' if width else ""
    return f'<img{klass}{size} src="data:{escape(target.content_type)};base64,{data}" alt="">'


# --------------------------------------------------------------------------- XLSX
def cover_rows(tpl: DocTemplate, values: dict[str, str]) -> list[list[CoverCell]]:
    """Lignes de la feuille « Page de garde » : une par paragraphe, une par ligne de tableau."""
    if not tpl.cover_size:
        return []
    from docx.table import Table as DocxTable
    from docx.text.paragraph import Paragraph
    doc, children = _cover_doc(tpl, values)
    rows: list[list[CoverCell]] = []
    for element in children:
        if element.tag == _w("p"):
            paragraph = Paragraph(element, doc._body)
            text = paragraph.text
            for box in element.iter(_w("txbxContent")):
                if not any(a.tag == f"{{{MC_NS}}}Fallback" for a in box.iterancestors()):
                    text += " ".join(_paragraph_text(p) for p in box.iter(_w("p")))
            style = (paragraph.style.name if paragraph.style is not None else "").casefold()
            sizes = [r.font.size.pt for r in paragraph.runs if r.font.size]
            colors = [str(r.font.color.rgb) for r in paragraph.runs
                      if r.font.color is not None and r.font.color.type is not None and r.font.color.rgb]
            title = style in ("title", "titre") or style.startswith(("heading", "titre "))
            size = max(sizes) if sizes else (20 if style in ("title", "titre") else (14 if title else 0))
            rows.append([CoverCell(text, bold=title or any(r.bold for r in paragraph.runs),
                                   italic=any(r.italic for r in paragraph.runs), size=size,
                                   color=colors[0] if colors else "")] if text.strip() else [])
        elif element.tag == _w("tbl"):
            for row in DocxTable(element, doc._body).rows:
                cells = _unique_cells(row)
                rows.append([CoverCell(cell.text, bold=k == 0) for k, cell in enumerate(cells)])
    return rows


def cover_image(tpl: DocTemplate) -> bytes | None:
    """Première image de la page de garde (ou de l'en-tête de première page) : le logo."""
    doc = _open(tpl.data)
    for element in _body_children(doc.element.body)[:tpl.cover_size]:
        for rid in _images(element):
            try:
                return doc.part.related_parts[rid].blob
            except KeyError:
                continue
    for part, rid in _first_page_header_images(doc):
        try:
            return part.related_parts[rid].blob
        except KeyError:
            continue
    return None


# --------------------------------------------------------------------------- création
STARTER_ACCENT = "1F3864"
STARTER_HEADINGS = {1: "1F3864", 2: "2E75B6", 3: "2E75B6", 4: "404040"}


def create_template(path, project=None) -> Path:
    """Écrit un modèle de départ (garde d'écriture) : page de garde à champs, styles nommés, en-tête
    et pied absents de la première page, seconde page d'explications non reprise dans les rapports."""
    if project is not None:
        guard.protect_project(project)
    return guard.atomic_write_bytes(path, starter_template_bytes())


def starter_template_bytes() -> bytes:
    docx = require("docx", "python-docx")
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.shared import Cm, Pt, RGBColor
    from docx.shared import Mm
    doc = docx.Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(20))
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    for level, color in STARTER_HEADINGS.items():
        style = styles[f"Heading {level}"]
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.name = "Calibri"
    styles["Title"].font.color.rgb = RGBColor.from_string(STARTER_ACCENT)
    for name, fill, border in (("Encadré note", "EEF4FB", "2F75B5"), ("Encadré alerte", "FDECEA", "C00000")):
        style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = normal
        p_pr = style.element.get_or_add_pPr()
        borders = _make("w:pBdr")
        borders.append(_make("w:left", {_w("val"): "single", _w("sz"): "24", _w("space"): "6", _w("color"): border}))
        p_pr.append(borders)
        p_pr.append(_make("w:shd", {_w("val"): "clear", _w("color"): "auto", _w("fill"): fill}))
    _table_style(doc, "Tableau REQTRACK", "firstRow", STARTER_ACCENT, "FFFFFF")
    _table_style(doc, "Fiche", "firstCol", "D9E2F3", "1F3864")

    section.different_first_page_header_footer = True
    section.header.paragraphs[0].text = "{report.title}"
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("Page ")
    footer._p.append(_simple_field("PAGE"))
    footer.add_run(" / ")
    footer._p.append(_simple_field("NUMPAGES"))

    logo = doc.add_paragraph()
    logo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    logo.add_run(tr("template.starter.logo")).italic = True
    for _ in range(4):
        doc.add_paragraph()
    doc.add_paragraph("{report.title}", "Title")
    doc.add_paragraph("{project.name} — version {project.version}", "Subtitle")
    doc.add_paragraph()
    table = doc.add_table(rows=3, cols=2)
    table.style = styles["Fiche"]
    for row, (label, value) in zip(table.rows, (("Auteur", "{report.author}"), ("Date", "{date}"),
                                                ("Documents", "{documents}"))):
        row.cells[0].text, row.cells[1].text = label, value
        row.cells[0].width, row.cells[1].width = Cm(4), Cm(12)
    end = doc.add_paragraph()
    end.add_run().add_break(WD_BREAK.PAGE)
    doc.add_heading(tr("template.starter.help_title"), 1)
    for key in ("help_cover", "help_fields", "help_styles", "help_header", "help_page"):
        doc.add_paragraph(tr(f"template.starter.{key}"))
    doc.add_paragraph(tr("template.starter.help_note"), "Encadré note")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _simple_field(instr: str):
    fld = _make("w:fldSimple", {_w("instr"): instr})
    run = _make("w:r")
    text = _make("w:t")
    text.text = "1"
    run.append(text)
    fld.append(run)
    return fld


def _table_style(doc, name: str, part: str, fill: str, color: str) -> None:
    """Style de tableau : grille fine, ``part`` (``firstRow`` ou ``firstCol``) ombré et en gras."""
    from docx.enum.style import WD_STYLE_TYPE
    style = doc.styles.add_style(name, WD_STYLE_TYPE.TABLE)
    style.base_style = doc.styles["Table Grid"]
    element = style.element
    tbl_pr = _make("w:tblPr")
    borders = _make("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(_make(f"w:{side}", {_w("val"): "single", _w("sz"): "4", _w("space"): "0",
                                           _w("color"): "A6A6A6"}))
    tbl_pr.append(borders)
    element.append(tbl_pr)
    conditional = _make("w:tblStylePr", {_w("type"): part})
    r_pr = _make("w:rPr")
    r_pr.append(_make("w:b"))
    r_pr.append(_make("w:color", {_w("val"): color}))
    conditional.append(r_pr)
    tc_pr = _make("w:tcPr")
    tc_pr.append(_make("w:shd", {_w("val"): "clear", _w("color"): "auto", _w("fill"): fill}))
    conditional.append(tc_pr)
    element.append(conditional)
