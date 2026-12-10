"""Rendu HTML autonome (SDD_REQTRACK_FR_0370_a).

Un seul fichier : feuille de style dans ``<style>``, logo intégré en ``data:`` base64, aucune
ressource externe ni script. Tout texte issu des documents est échappé.
"""
from __future__ import annotations

import base64
import mimetypes
from html import escape
from pathlib import Path

from .. import __version__, guard
from ..i18n import tr
from .model import ReportData, clean_text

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
@media print { nav.toc { display: none; } th { position: static; } }
"""


def _logo_tag(path: str) -> str:
    if not path:
        return ""
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    data = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return f'<img src="data:{mime};base64,{data}" alt="logo">'


def html_string(data: ReportData) -> str:
    h = data.header
    def e(value) -> str:
        return escape(clean_text(value))
    out = ["<!DOCTYPE html>", '<html lang="fr">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           f"<title>{e(h.get('title', ''))}</title>", f"<style>{CSS}</style>", "</head>", "<body>", "<header>",
           _logo_tag(h.get("logo", "")), "<div>", f"<h1>{e(h.get('title', ''))}</h1>", '<dl class="meta">']
    for key in ("author", "date", "project", "version"):
        if h.get(key):
            out.append(f"<dt>{e(tr('report.header.' + key))}</dt><dd>{e(str(h[key]))}</dd>")
    out += ["</dl>", "</div>", "</header>"]
    if len(data.sections) > 1:
        out.append(f'<nav class="toc"><strong>{e(tr("report.header.toc"))}</strong><ol>')
        out += [f'<li><a href="#s{i}">{e(s.title)}</a></li>' for i, s in enumerate(data.sections, 1)]
        out.append("</ol></nav>")
    for i, section in enumerate(data.sections, 1):
        cls = f"section-{e(section.kind)}" + (" landscape" if section.landscape else "")
        out.append(f'<section id="s{i}" class="{cls}">')
        out.append(f"<h2>{e(section.title)}</h2>")
        out += [f"<p>{e(p)}</p>" for p in section.paragraphs]
        if section.figure:
            # image produite par core.overview.graph_svg : textes déjà échappés, aucune ressource externe
            # (en HTML5, un SVG en ligne n'a pas besoin de déclarer son espace de noms)
            figure = section.figure.replace(f' xmlns="{SVG_NS}"', "", 1)
            out.append(f'<figure class="graph">{figure}</figure>')
        for j, table in enumerate(section.tables, 1):
            if table.title:
                out.append(f'<h3 id="s{i}t{j}">{e(table.title)}</h3>')
            out.append('<div class="table-wrap"><table>')
            out.append("<thead><tr>" + "".join(f"<th>{e(c)}</th>" for c in table.headers) + "</tr></thead>")
            out.append("<tbody>")
            for k, row in enumerate(table.rows):
                out.append(f'<tr class="{STATUS_CLASS.get(table.status(k), "st-none")}">'
                           + "".join(f"<td>{e(str(v))}</td>" for v in row) + "</tr>")
            out.append("</tbody></table></div>")
        out.append("</section>")
    out += [f"<footer>REQTRACK {e(__version__)}</footer>", "</body>", "</html>"]
    return "\n".join(out) + "\n"


def render_html(data: ReportData, path) -> Path:
    return guard.atomic_write_text(path, html_string(data))
