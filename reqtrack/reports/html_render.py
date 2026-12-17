"""Rendu HTML autonome (SDD_REQTRACK_FR_0370_a, SDD_REQTRACK_FR_0730_a).

Un seul fichier : feuille de style dans ``<style>``, logo et images des éléments intégrés en
``data:`` base64, aucune ressource externe ni script. Tout texte issu des documents est échappé.
"""
from __future__ import annotations

import base64
import mimetypes
import re
from html import escape
from pathlib import Path

from .. import __version__, guard
from ..core.richtext import ImageBlock, TableBlock, TextBlock, cell_blocks, unavailable_label
from ..i18n import tr
from .model import (ColumnsBlock, EmbeddedBlock, FieldsBlock, FlowElement, FlowHeading, HeadingBlock, ImageData,
                    LayoutBlock, PageBreakBlock, ParagraphBlock, ReportData, RichBlock, RichText, TocBlock, clean_text)
from .model import TableBlock as TableBlk

STATUS_CLASS = {"ok": "st-ok", "ko": "st-ko", "warn": "st-warn", None: "st-none"}

SVG_NS = "http://www.w3.org/2000/svg"
CSS = """
:root { --ok:#c6efce; --ko:#ffc7ce; --warn:#ffeb9c; --head:#1f3864; --line:#c9ced6; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", "DejaVu Sans", Arial, sans-serif; font-size: 14px; color: #1b1b1b;
       margin: 0 auto; max-width: 1400px; padding: 24px 32px; line-height: 1.45; }
header { display: flex; align-items: center; gap: 24px; border-bottom: 3px solid var(--head);
         padding-bottom: 12px; margin-bottom: 16px; }
header img { max-height: 72px; max-width: 220px; }
figure.graph { margin: 12px 0 20px; overflow-x: auto; }
figure.graph svg { max-width: 100%; height: auto; }
h1 { color: var(--head); margin: 0 0 6px 0; font-size: 26px; }
h2 { color: var(--head); border-bottom: 1px solid var(--line); padding-bottom: 4px; margin-top: 32px; }
h3 { color: #2f5496; font-size: 16px; margin: 20px 0 8px 0; }
dl.meta { display: grid; grid-template-columns: max-content auto; gap: 2px 12px; margin: 0; }
dl.meta dt { font-weight: 600; color: #555; }
dl.meta dd { margin: 0; }
nav.toc { background: #f4f6f9; border: 1px solid var(--line); padding: 8px 20px; border-radius: 4px; }
nav.toc ol { margin: 6px 0; }
nav.toc a { color: #2f5496; text-decoration: none; }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 16px 0; font-size: 13px; }
th, td { border: 1px solid var(--line); padding: 4px 8px; text-align: left; vertical-align: top;
         white-space: pre-wrap; }
th { background: #d9d9d9; position: sticky; top: 0; }
tr.st-ok td { background: var(--ok); }
tr.st-ko td { background: var(--ko); }
tr.st-warn td { background: var(--warn); }
section.landscape table { font-size: 12px; }
footer { margin-top: 40px; color: #777; font-size: 12px; border-top: 1px solid var(--line); padding-top: 8px; }
table.rich { width: auto; margin: 4px 0; font-size: 12px; }
table.rich th, table.rich td { background: #fff; position: static; }
table.rich th { background: #eef1f5; }
img.rich { display: block; max-width: 100%; height: auto; margin: 4px 0; }
img.inline { vertical-align: middle; max-width: 100%; height: auto; }
span.img-missing { display: inline-block; border: 1px dashed #999; padding: 6px 10px; color: #555;
                   margin: 4px 0; }
div.rich-text { white-space: pre-wrap; }
div.flow-el { border-left: 4px solid var(--line); padding: 4px 10px; margin: 8px 0 12px 0; }
div.flow-el.st-ok { border-left-color: #6aa84f; } div.flow-el.st-ko { border-left-color: #cc4125; }
div.flow-el.st-warn { border-left-color: #f1c232; }
p.flow-title { margin: 0 0 4px 0; }
dl.flow-details { display: grid; grid-template-columns: max-content auto; gap: 0 10px; margin: 4px 0 0 0;
                  font-size: 12px; color: #444; }
dl.flow-details dt { font-weight: 600; } dl.flow-details dd { margin: 0; }
h4, h5, h6 { color: #2f5496; margin: 14px 0 6px 0; }
h4 { font-size: 15px; } h5 { font-size: 14px; } h6 { font-size: 13px; font-style: italic; }
@media print { nav.toc { display: none; } th { position: static; } }
"""


def _logo_tag(path: str) -> str:
    if not path:
        return ""
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    data = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return f'<img src="data:{mime};base64,{data}" alt="logo">'


def _image_html(ref, store, inline: bool = False) -> str:
    data = store.data(ref) if store is not None else None
    if data and ref.displayable:
        width = f' width="{ref.width}"' if ref.width > 0 else ""
        b64 = base64.b64encode(data).decode("ascii")
        css = "inline" if inline else "rich"
        return (f'<img class="{css}" src="data:{escape(ref.content_type)};base64,{b64}"'
                f' alt="{escape(clean_text(ref.alt or ref.name))}"{width}>')
    return f'<span class="img-missing">{escape(clean_text(unavailable_label(ref)))}</span>'


def _table_html(table, store) -> str:
    rows = []
    for r, row in enumerate(table.rows):
        tag = "th" if r < table.header_rows else "td"
        cells = []
        for cell in row:
            span = (f' colspan="{cell.colspan}"' if cell.colspan > 1 else "") + \
                   (f' rowspan="{cell.rowspan}"' if cell.rowspan > 1 else "")
            if cell.images:
                content = "".join(_runs_html(b, store) if isinstance(b, TextBlock) else _image_html(b.image, store)
                                  for b in cell_blocks(cell))
            else:
                content = escape(clean_text(cell.text))
            cells.append(f"<{tag}{span}>{content}</{tag}>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return '<table class="rich">' + "".join(rows) + "</table>"


def _runs_html(block: TextBlock, store) -> str:
    """Texte d'un bloc, ses images en ligne à leur place."""
    return "".join(escape(clean_text(run)) if isinstance(run, str) else _image_html(run, store, inline=True)
                   for run in block.runs())


def rich_html(value) -> str:
    """Contenu d'une cellule ou d'un élément : blocs d'une ``RichText``, sinon texte échappé."""
    if not isinstance(value, RichText):
        return escape(clean_text(value))
    out = []
    for block in value.blocks:
        if isinstance(block, TextBlock):
            out.append(f'<div class="rich-text">{_runs_html(block, value.store)}</div>')
        elif isinstance(block, TableBlock):
            out.append(_table_html(block.table, value.store))
        elif isinstance(block, ImageBlock):
            out.append(_image_html(block.image, value.store))
    return "".join(out)


def _flow_html(flow) -> list[str]:
    out = []
    for item in flow:
        if isinstance(item, FlowHeading):
            level = min(3 + max(item.level, 0), 6)
            out.append(f'<h{level} class="flow-h{item.level}">{escape(clean_text(item.text))}</h{level}>')
        elif isinstance(item, FlowElement):
            title = f" {escape(clean_text(item.title))}" if item.title else ""
            body = rich_html(item.text) if isinstance(item.text, RichText) else \
                f'<div class="rich-text">{escape(clean_text(item.text))}</div>'
            out.append(f'<div class="flow-el {STATUS_CLASS.get(item.status, "st-none")}">'
                       f'<p class="flow-title"><strong>{escape(clean_text(item.element_id))}</strong>{title}</p>'
                       f"{body}")
            if item.details:
                out.append('<dl class="flow-details">' + "".join(
                    f"<dt>{escape(clean_text(k))}</dt><dd>{escape(clean_text(v))}</dd>" for k, v in item.details)
                    + "</dl>")
            out.append("</div>")
    return out


def _header_html(h: dict) -> list[str]:
    """En-tête REQTRACK : logo, titre et métadonnées."""
    out = ["<header>", _logo_tag(h.get("logo", "")), "<div>", f"<h1>{_esc(h.get('title', ''))}</h1>",
           '<dl class="meta">']
    for key in ("author", "date", "project", "version", "view"):
        if h.get(key):
            out.append(f"<dt>{_esc(tr('report.header.' + key))}</dt><dd>{_esc(str(h[key]))}</dd>")
    return out + ["</dl>", "</div>", "</header>"]


def _head(data: ReportData, extra_css: str = "") -> list[str]:
    title = data.header.get("title", "")
    css = CSS + extra_css
    if data.template is not None:
        from .doc_template import css_vars
        css += css_vars(data.template)
    return ["<!DOCTYPE html>", '<html lang="fr">', "<head>", '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{_esc(title)}</title>", f"<style>{css}</style>", "</head>"]


def _cover(data: ReportData) -> list[str]:
    """Page de garde : celle du modèle de document, sinon l'en-tête REQTRACK."""
    if data.template is not None:
        from .doc_template import cover_html
        html = cover_html(data.template, data.fields)
        if html:
            return [f'<div class="cover">{html}</div>']
        return []
    return _header_html(data.header)


def html_string(data: ReportData) -> str:
    if data.blocks is not None:
        return designed_html(data)

    def e(value) -> str:
        return escape(clean_text(value))
    out = _head(data) + ["<body>"] + _cover(data)
    if len(data.sections) > 1:
        out.append(f'<nav class="toc"><strong>{e(tr("report.header.toc"))}</strong><ol>')
        out += [f'<li><a href="#s{i}">{e(s.title)}</a></li>' for i, s in enumerate(data.sections, 1)]
        out.append("</ol></nav>")
    for i, section in enumerate(data.sections, 1):
        cls = f"section-{e(section.kind)}" + (" landscape" if section.landscape else "")
        out.append(f'<section id="s{i}" class="{cls}">')
        out.append(f"<h2>{e(section.title)}</h2>")
        out += _section_body(section, f"s{i}", 3)
        out.append("</section>")
    out += [f"<footer>REQTRACK {e(__version__)}</footer>", "</body>", "</html>"]
    return "\n".join(out) + "\n"


def _esc(value) -> str:
    return escape(clean_text(value))


def _table_tag(table, css: str = "", widths=()) -> list[str]:
    out = [f'<div class="table-wrap"><table{f' class="{css}"' if css else ""}>']
    total = sum(w for w in widths if w > 0)
    if total and len(widths) == len(table.headers):
        # largeurs en pourcentage de la page ; ramenées à 100 % seulement si elles le dépassent
        scale = 100 / total if total > 100 or all(w > 0 for w in widths) else 1
        out.append("<colgroup>" + "".join(f'<col style="width:{w * scale:.1f}%">' if w > 0 else "<col>"
                                          for w in widths) + "</colgroup>")
    out.append("<thead><tr>" + "".join(f"<th>{_esc(c)}</th>" for c in table.headers) + "</tr></thead>")
    out.append("<tbody>")
    for k, row in enumerate(table.rows):
        out.append(f'<tr class="{STATUS_CLASS.get(table.status(k), "st-none")}">'
                   + "".join(f"<td>{rich_html(v)}</td>" for v in row) + "</tr>")
    out.append("</tbody></table></div>")
    return out


def _section_body(section, anchor: str, level: int, css: str = "") -> list[str]:
    """Paragraphes, figure, présentation et tableaux d'une section ; titres de tableau au niveau ``level``."""
    out = [f"<p>{_esc(p)}</p>" for p in section.paragraphs]
    if section.figure:
        # image produite par core.overview.graph_svg : textes déjà échappés, aucune ressource externe
        # (en HTML5, un SVG en ligne n'a pas besoin de déclarer son espace de noms)
        figure = section.figure.replace(f' xmlns="{SVG_NS}"', "", 1)
        out.append(f'<figure class="graph">{figure}</figure>')
    out += _flow_html(section.flow)
    tag = f"h{min(max(level, 1), 6)}"
    for j, table in enumerate(section.tables, 1):
        if table.title:
            out.append(f'<{tag} id="{anchor}t{j}">{_esc(table.title)}</{tag}>')
        out += _table_tag(table, css)
    return out


# --------------------------------------------------------------------------- rapports conçus
DESIGNED_CSS = """
body.designed { font-family: var(--font); font-size: var(--font-size); max-width: 1100px; }
body.designed h1, body.designed h2, body.designed h3 { color: var(--accent); }
body.designed h1 { font-size: 24px; border-bottom: 2px solid var(--accent); padding-bottom: 4px; margin-top: 28px; }
body.designed h2 { font-size: 19px; border-bottom: none; margin-top: 22px; }
body.designed h3 { font-size: 16px; } body.designed h4, body.designed h5, body.designed h6 { color: var(--accent); }
body.designed th { background: var(--th); color: var(--th-text); }
div.page-header, div.page-footer { color: #666; font-size: 12px; border-bottom: 1px solid var(--line);
                                   padding: 2px 0 4px; margin-bottom: 12px; }
div.page-footer { border-top: 1px solid var(--line); border-bottom: none; margin-top: 24px; }
div.cover { min-height: 60vh; margin-bottom: 24px; } div.cover img { max-width: 100%; }
dl.fields { display: grid; grid-template-columns: minmax(120px, 22%) auto; border: 1px solid var(--line);
            margin: 6px 0 10px; }
dl.fields dt { background: var(--th); color: var(--th-text); font-weight: 600; padding: 3px 8px;
               border-bottom: 1px solid var(--line); }
dl.fields dd { margin: 0; padding: 3px 8px; border-bottom: 1px solid var(--line); white-space: pre-wrap; }
dl.fields dd.st-ok { background: var(--ok); } dl.fields dd.st-ko { background: var(--ko); }
dl.fields dd.st-warn { background: var(--warn); }
div.note { border-left: 4px solid #2f75b5; background: #eef4fb; padding: 6px 10px; margin: 6px 0; }
div.alert { border-left: 4px solid #c00000; background: #fdecea; padding: 6px 10px; margin: 6px 0; }
blockquote { border-left: 3px solid var(--line); margin: 6px 0; padding: 2px 12px; color: #444; }
p.caption { font-style: italic; font-size: 12px; color: #555; margin: 10px 0 2px; }
p.more { font-style: italic; color: #777; }
ul.bullet { margin: 2px 0; }
div.rich { white-space: pre-wrap; margin: 4px 0 8px; }
div.columns { display: grid; gap: 16px; }
div.page-break { break-before: page; border-top: 1px dashed var(--line); margin: 18px 0; }
section.layout.break { break-before: page; }
section.layout.landscape { page: landscape; }
nav.toc ul { list-style: none; padding-left: 0; margin: 6px 0; }
nav.toc li.l2 { padding-left: 18px; } nav.toc li.l3 { padding-left: 36px; } nav.toc li.l4 { padding-left: 54px; }
table.tstyle-bands tbody tr.st-none:nth-child(even) td { background: #f3f5f8; }
table.tstyle-plain th, table.tstyle-plain td { border-left: none; border-right: none; }
figure.image { margin: 8px 0; } figure.image img { max-width: 100%; height: auto; }
figure.image figcaption { font-style: italic; font-size: 12px; color: #555; }
"""


def _page_css(page) -> str:
    width, height = page.page_mm(False)
    size = f"{width:g}mm {height:g}mm"
    land = f"{height:g}mm {width:g}mm"
    first = land if page.landscape else size
    accent = page.accent or "#1f3864"
    font = (f'"{page.font}", ' if page.font else "") + '"Segoe UI", "DejaVu Sans", Arial, sans-serif'
    font_size = f"{page.font_size:g}pt" if page.font_size else "14px"
    return (f":root {{ --accent:{accent}; --font:{font}; --font-size:{font_size}; --th:#d9d9d9; --th-text:#1b1b1b; }}\n"
            f"@page {{ size: {first}; margin: {page.margins_mm:g}mm; }}\n@page landscape {{ size: {land}; }}\n")


def _plain_field_text(text: str, data: ReportData) -> str:
    """En-tête ou pied de page : champs globaux remplacés ; numéros de page sans objet en HTML."""
    text = re.sub(r"\s*\{pages?\}\s*/?\s*\{pages\}|\{pages?\}", "", text)
    for key, value in data.fields.items():
        text = text.replace("{" + key + "}", value)
    return text.strip(" -—/")


def designed_html(data: ReportData) -> str:
    page = data.page
    out = _head(data, DESIGNED_CSS + _page_css(page)) + ['<body class="designed">']
    if page.header and data.template is None:
        out.append(f'<div class="page-header">{_esc(_plain_field_text(page.header, data))}</div>')
    if page.cover or data.template is not None:
        out += _cover(data)
    out += _blocks_html(data.blocks, page)
    if page.footer and data.template is None:
        out.append(f'<div class="page-footer">{_esc(_plain_field_text(page.footer, data))}</div>')
    out += [f"<footer>REQTRACK {_esc(__version__)}</footer>", "</body>", "</html>"]
    return "\n".join(out) + "\n"


def _attr(block) -> str:
    return f' data-path="{escape(block.path)}"' if block.path else ""


def _text_html(value) -> str:
    return rich_html(value) if isinstance(value, RichText) else _esc(value)


def _blocks_html(blocks, page) -> list[str]:
    out: list[str] = []
    tstyle = f"tstyle-{page.table_style}"
    for b in blocks:
        a = _attr(b)
        if isinstance(b, HeadingBlock):
            level = min(max(b.level, 1), 6)
            anchor = f' id="{b.anchor}"' if b.anchor else ""
            number = f'<span class="num">{_esc(b.number)}</span> ' if b.number else ""
            out.append(f"<h{level}{anchor}{a}>{number}{_esc(b.text)}</h{level}>")
        elif isinstance(b, ParagraphBlock):
            body = _text_html(b.text)
            if b.style in ("note", "alert"):
                out.append(f'<div class="{b.style}"{a}>{body}</div>')
            elif b.style == "quote":
                out.append(f"<blockquote{a}>{body}</blockquote>")
            elif b.style == "bullet":
                out.append(f'<ul class="bullet"{a}><li>{body}</li></ul>')
            elif b.style in ("caption", "more"):
                out.append(f'<p class="{b.style}"{a}>{body}</p>')
            else:
                out.append(f'<p class="text"{a}>{body}</p>' if not isinstance(b.text, RichText)
                           else f'<div class="text"{a}>{body}</div>')
        elif isinstance(b, FieldsBlock):
            rows = "".join(f'<dt>{_esc(label)}</dt><dd class="{STATUS_CLASS.get(status, "st-none")}">'
                           f"{_text_html(value)}</dd>" for label, value, status in b.rows)
            out.append(f'<dl class="fields"{a}>{rows}</dl>')
        elif isinstance(b, TableBlk):
            out.append(f"<div{a}>")
            if b.table.title:
                out.append(f'<p class="caption">{_esc(b.table.title)}</p>')
            out += _table_tag(b.table, tstyle, b.table.col_widths)
            out.append("</div>")
        elif isinstance(b, RichBlock):
            out.append(f'<div class="rich"{a}>{_text_html(b.text)}</div>')
        elif isinstance(b, ImageData):
            b64 = base64.b64encode(b.data).decode("ascii")
            width = f' style="width:{b.width_mm:g}mm"' if b.width_mm else ""
            cap = f"<figcaption>{_esc(b.caption)}</figcaption>" if b.caption else ""
            out.append(f'<figure class="image"{a}><img src="data:{escape(b.content_type)};base64,{b64}"'
                       f' alt="{_esc(b.caption or b.name)}"{width}>{cap}</figure>')
        elif isinstance(b, PageBreakBlock):
            out.append(f'<div class="page-break"{a}></div>')
        elif isinstance(b, TocBlock):
            items = "".join(f'<li class="l{min(h.level, 4)}"><a href="#{h.anchor}">{_esc(h.label)}</a></li>'
                            for h in b.entries)
            out.append(f'<nav class="toc"{a}><strong>{_esc(b.title)}</strong><ul>{items}</ul></nav>')
        elif isinstance(b, ColumnsBlock):
            widths = " ".join(f"{w or 1}fr" for w, _blocks in b.columns) or "1fr"
            out.append(f'<div class="columns" style="grid-template-columns:{widths}"{a}>')
            for _w, inner in b.columns:
                out += ["<div>"] + _blocks_html(inner, page) + ["</div>"]
            out.append("</div>")
        elif isinstance(b, LayoutBlock):
            css = "layout " + ("landscape" if b.landscape else "portrait") + (" break" if b.break_before else "")
            out += [f'<section class="{css}"{a}>'] + _blocks_html(b.blocks, page) + ["</section>"]
        elif isinstance(b, EmbeddedBlock):
            anchor = "e" + re.sub(r"\W+", "_", b.path or str(len(out)))
            out += [f'<div class="embedded"{a}>'] + _section_body(b.section, anchor, b.level + 1, tstyle) \
                + ["</div>"]
    return out


def render_html(data: ReportData, path) -> Path:
    return guard.atomic_write_text(path, html_string(data))
