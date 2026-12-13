"""Validation — rapports conçus et modèle de document (PTV, méthode T).

TV_REQTRACK_0580_a : rapport conçu défini en YAML (boucles, regroupement, condition, tableau aval,
mise en page), relu dans les trois formats ; erreurs de conception signalées avec la position du
bloc ; modèle de document de l'entreprise ; volumétrie.
"""
from __future__ import annotations

import copy
import hashlib
import re
import shutil
import time

import pytest

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

import docx                                                     # noqa: E402
import openpyxl                                                 # noqa: E402

from reqtrack.core.analysis import analyse                      # noqa: E402
from reqtrack.core.impact import downstream                     # noqa: E402
from reqtrack.core.project_io import load_project, save_project  # noqa: E402
from reqtrack.i18n import tr                                    # noqa: E402
from reqtrack.reports import generate_report, preset            # noqa: E402
from reqtrack.reports.builders import report_title              # noqa: E402
from reqtrack.reports.doc_template import load_template         # noqa: E402
from reqtrack.reports.model import ReportSpec                   # noqa: E402
from reqtrack.reports.template import template_errors          # noqa: E402

from vtools import ROOT, cli, declared_documents, fingerprints  # noqa: E402

TITLE = "Fiches de la démonstration"
DESIGN = {
    "name": "fiches_demo", "title": TITLE, "author": "Équipe de validation", "format": "docx",
    "page": {"size": "A4", "orientation": "portrait", "margins_mm": 20, "toc": True, "numbering": True,
             "header": "{report.title} — {project.name}", "footer": "Page {page}/{pages}"},
    "body": [{"type": "loop", "over": "documents", "role": "exigence", "var": "d", "children": [
        {"type": "heading", "level": 1, "text": "{d.alias}"},
        {"type": "loop", "over": "elements", "of": "d", "var": "g", "group_by": "section", "children": [
            {"type": "heading", "level": 2, "text": "{g.key}"},
            {"type": "loop", "over": "items", "of": "g", "var": "e", "children": [
                {"type": "heading", "level": 3, "text": "{e.id} : {e.title}"},
                {"type": "fields", "rows": [{"label": "Sources", "value": "{e.references}"},
                                            {"label": "Statut V&V", "value": "{e.vstatus}", "status": "e"}]},
                {"type": "element_text", "of": "e"},
                {"type": "if", "conditions": [{"field": "e.vstatus", "op": "is", "value": "FAILED"}],
                 "children": [{"type": "paragraph", "style": "alert", "text": "À corriger : {e.id}"}]},
                {"type": "table", "title": "Couverture aval",
                 "rows": {"over": "downstream", "of": "e", "var": "a", "max_depth": 1},
                 "columns": [{"label": "Identifiant", "value": "{a.id}", "width": 25},
                             {"label": "Titre", "value": "{a.title}"},
                             {"label": "Statut", "value": "{a.vstatus}", "width": 20}],
                 "empty": "Non couverte"}]}]},
        {"type": "page_break"}]}]}
TEMPLATE = ROOT / "docs" / "modeles" / "modele_reqtrack.docx"
PAGE_BREAK = re.compile(r'<w:br [^>]*w:type="page"')


def _expected_headings(result) -> tuple[list[str], list[str], list[str], list]:
    """Titres numérotés attendus (niveaux 1, 2, 3) et éléments, d'après le graphe."""
    g = result.graph
    h1, h2, h3, elements = [], [], [], []
    docs = [a for a in g.doc_order if g.role(a) == "exigence"]
    for i, alias in enumerate(docs, 1):
        h1.append(f"{i} {alias}")
        groups: dict = {}
        for e in g.document_elements(alias):
            groups.setdefault(e.section or "", []).append(e)
        for j, (section, items) in enumerate(groups.items(), 1):
            h2.append(f"{i}.{j} {section}")
            for k, e in enumerate(items, 1):
                h3.append(f"{i}.{j}.{k} {e.id} : {e.title}")
                elements.append(e)
    return h1, h2, h3, elements


def _styled(doc, style: str) -> list[str]:
    return [p.text for p in doc.paragraphs if p.style.name == style]


def _cover(doc) -> list[str]:
    out = []
    for p in doc.paragraphs:
        out.append(p.text)
        if PAGE_BREAK.search(p._p.xml) or "<w:sectPr" in p._p.xml:
            break
    return out


def test_TV_REQTRACK_0580_a_designed_report(demo_copy, tmp_path):
    directory = demo_copy.parent
    documents = declared_documents(demo_copy)
    before = fingerprints(documents)
    out = tmp_path / "sorties"

    # 1. rapport conçu en YAML : enregistrer, recharger, réenregistrer ; rapports à sections inchangés
    project = load_project(demo_copy)
    sectioned = copy.deepcopy(project.reports)
    project.reports.append(copy.deepcopy(DESIGN))
    save_project(project, demo_copy)
    first = demo_copy.read_bytes()
    reloaded = load_project(demo_copy)
    save_project(reloaded, demo_copy)
    assert demo_copy.read_bytes() == first                                   # YAML stable
    assert reloaded.reports[:-1] == sectioned
    assert ReportSpec.from_dict(reloaded.reports[-1]).to_dict() == ReportSpec.from_dict(DESIGN).to_dict()

    # 2. trois formats, relus
    for fmt in ("html", "docx", "xlsx"):
        code, _o, err = cli("report", demo_copy, "--name", "fiches_demo", "--format", fmt, "-o", out / f"f.{fmt}")
        assert code == 0, err
    result = analyse(load_project(demo_copy), use_cache=False)
    h1, h2, h3, elements = _expected_headings(result)
    assert len(h1) == 2 and len(h2) >= 4 and len(elements) == 14
    doc = docx.Document(str(out / "f.docx"))
    assert (_styled(doc, "Heading 1"), _styled(doc, "Heading 2"), _styled(doc, "Heading 3")) == (h1, h2, h3)
    body = doc.element.body.xml
    assert 'TOC \\o "1-' in body and len(PAGE_BREAK.findall(body)) >= len(h1)       # sommaire, sauts de page
    section = doc.sections[0]
    assert round(section.page_width.mm) == 210 and round(section.page_height.mm) == 297
    assert round(section.left_margin.mm) == 20 and round(section.top_margin.mm) == 20
    assert section.header.paragraphs[0].text == f"{TITLE} — {result.project.name}"
    footer = section.footer._element.xml
    assert "PAGE" in footer and "NUMPAGES" in footer
    failed = [e.id for e in elements if result.vv.status(e.key).name == "FAILED"]
    assert failed and _styled(doc, "Encadré alerte") == [f"À corriger : {i}" for i in failed]
    page = (out / "f.html").read_text(encoding="utf-8")
    assert re.search(r"@page\s*\{\s*size:\s*210mm 297mm;\s*margin:\s*20mm;", page)
    assert '<nav class="toc' in page and f"{TITLE} — {result.project.name}" in page
    for text in h3:
        assert text.replace("'", "&#x27;") in page or text in page
    wb = openpyxl.load_workbook(out / "f.xlsx")
    sheet = wb.worksheets[0]
    assert sheet.page_setup.paperSize == 9 and sheet.page_setup.orientation == "portrait"     # A4
    assert TITLE in (sheet.oddHeader.left.text or "") + (sheet.oddHeader.center.text or "")
    rows = list(wb["Couverture aval"].iter_rows(values_only=True))[1:]
    assert [r[1] for r in rows] == [a.id for e in elements for a in downstream(result.graph, e.key, 1)[1]]

    # 3. erreurs de conception : position du bloc
    bad = ReportSpec.from_dict({"name": "incorrect", "body": [
        {"type": "heading", "text": "{e.id}"},
        {"type": "loop", "over": "documents", "var": "d", "children": [
            {"type": "loop", "over": "downstream", "of": "d", "var": "a"},
            {"type": "loop", "over": "elements", "of": "d", "var": "e", "filters": {"id_regex": "("}}]}]})
    errors = template_errors(bad, result.project)
    assert [e.path for e in errors] == ["body[0]", "body[1].children[0]", "body[1].children[1]"]
    assert errors[0].message == tr("report.error.scope", var="e")
    assert errors[1].message == tr("report.error.of_kind", of="d", source="downstream")
    assert errors[2].message.startswith(tr("report.error.node_regex", field="id_regex", error="").rstrip())
    project = load_project(demo_copy)
    project.reports.append(bad.to_dict())
    save_project(project, demo_copy)
    code, _o, err = cli("report", demo_copy, "--name", "incorrect", "-o", out / "incorrect.html")
    assert code == 2 and all(f"{e.path} : " in err for e in errors) and not (out / "incorrect.html").exists()

    # 4. modèle de document : trois formats, puis modèle du projet pour un rapport type
    (directory / "modeles").mkdir()
    template = shutil.copy2(TEMPLATE, directory / "modeles" / TEMPLATE.name)
    digest = hashlib.sha256(template.read_bytes()).hexdigest()
    tpl = load_template(template)
    styled = ReportSpec.from_dict(dict(DESIGN, page=dict(DESIGN["page"], template="modeles/modele_reqtrack.docx")))
    paths = {}
    for fmt in ("html", "docx", "xlsx"):                     # le format du rapport l'emporte sur l'extension
        styled.format = fmt
        paths[fmt] = generate_report(result, styled, out / f"modele.{fmt}")
    doc = docx.Document(str(paths["docx"]))
    cover = _cover(doc)
    assert TITLE in cover and f"{result.project.name} — version {result.project.version}" in cover
    assert not any("{" in t for t in cover)
    assert f"#{doc.styles['Heading 1'].font.color.rgb}" == tpl.heading_colors[1]
    assert _styled(doc, "Heading 3") == h3
    assert TITLE in "".join(p.text for p in doc.sections[-1].header.paragraphs)          # en-tête du modèle
    page = paths["html"].read_text(encoding="utf-8")
    assert '<div class="cover">' in page and "data:image/png;base64," in page
    assert tpl.heading_colors[1].lower() in page.lower()
    wb = openpyxl.load_workbook(paths["xlsx"])
    assert wb.sheetnames[0] == "Page de garde"
    assert TITLE in [c for row in wb.worksheets[0].iter_rows(values_only=True) for c in row if c]
    project = load_project(demo_copy)
    project.settings["report_template"] = "modeles/modele_reqtrack.docx"
    save_project(project, demo_copy)
    title = report_title(preset("liste_elements"))
    code, _o, err = cli("report", demo_copy, "--preset", "liste_elements", "-o", out / "liste.docx")
    assert code == 0, err
    assert title in _cover(docx.Document(str(out / "liste.docx")))
    code, _o, err = cli("report", demo_copy, "--preset", "liste_elements", "--no-template", "-o", out / "nu.docx")
    assert code == 0, err
    first_paragraph = docx.Document(str(out / "nu.docx")).paragraphs[0]
    assert (first_paragraph.style.name, first_paragraph.text) == ("Title", title)
    assert hashlib.sha256(template.read_bytes()).hexdigest() == digest                    # modèle inchangé
    assert fingerprints(documents) == before                                               # documents inchangés


def test_TV_REQTRACK_0580_a_large_project(large_project, tmp_path, record_property):
    """Rapport conçu sur le jeu volumineux (5 000 éléments) : chaque format en moins de 30 s."""
    result = analyse(load_project(large_project), use_cache=False)
    spec = ReportSpec.from_dict(DESIGN)
    fiches = sum(len(result.graph.document_elements(a)) for a in result.graph.doc_order
                 if result.graph.role(a) == "exigence")
    assert fiches > 3000
    for fmt in ("html", "xlsx", "docx"):
        spec.format = fmt
        start = time.perf_counter()
        path = generate_report(result, spec, tmp_path / f"volumineux.{fmt}")
        duration = time.perf_counter() - start
        record_property(f"TV_0580_{fmt}_s", round(duration, 1))
        assert path.stat().st_size > 0 and duration < 30, f"{fmt} : {duration:.1f} s"
    assert len(_styled(docx.Document(str(tmp_path / "volumineux.docx")), "Heading 3")) == fiches
