"""TI_REQTRACK_0210_a — rapports conçus et modèle de document de bout en bout, sur une copie de la
documentation REQTRACK et de son modèle ``modeles/modele_reqtrack.docx``."""
from __future__ import annotations

import html as html_lib
import re

import pytest

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

import docx                                                     # noqa: E402
import openpyxl                                                 # noqa: E402

import vtools                                                   # noqa: E402

from reqtrack.core.analysis import analyse                      # noqa: E402
from reqtrack.core.impact import downstream                     # noqa: E402
from reqtrack.core.project_io import load_project, save_project  # noqa: E402
from reqtrack.reports import generate_report, preset            # noqa: E402
from reqtrack.reports.builders import report_title              # noqa: E402
from reqtrack.reports.doc_template import load_template         # noqa: E402

from _docs import DOCS, sha256_tree                             # noqa: E402

TEMPLATE = "modeles/modele_reqtrack.docx"
NUMBER = re.compile(r"^\d+(?:\.\d+)* ")


def _label(result, element) -> str:
    status = result.vv.status(element.key)
    return status.label if status is not None else ""


def _requirement_docs(graph) -> list[str]:
    return [a for a in graph.doc_order if graph.role(a) == "exigence"]


def _grouped(graph, alias) -> list:
    """Éléments d'un document regroupés par section, dans l'ordre de première apparition."""
    groups: dict = {}
    for e in graph.document_elements(alias):
        groups.setdefault(e.section or "", []).append(e)
    return [e for items in groups.values() for e in items]


def _headings(doc, style: str) -> list[str]:
    return [NUMBER.sub("", p.text) for p in doc.paragraphs if p.style.name == style]


def _context_rows(path, sheet) -> list[tuple]:
    """Lignes d'une feuille de tableaux conçus : identifiant du bloc de contexte puis cellules."""
    ws = openpyxl.load_workbook(path)[sheet]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][0] == "Contexte"
    return [(NUMBER.sub("", r[0]).split(" : ")[0], *r[1:]) for r in rows[1:]]


def _cover_texts(doc) -> list[str]:
    """Textes des paragraphes situés avant le premier saut de page (page de garde)."""
    out = []
    for p in doc.paragraphs:
        out.append(p.text)
        if 'w:type="page"' in p._p.xml or "<w:sectPr" in p._p.xml:
            break
    return out


def test_TI_REQTRACK_0210_a_designed_reports_and_template(docs_copy, tmp_path):
    originals = sha256_tree(DOCS, "*") | sha256_tree(DOCS / "modeles", "*")
    directory = docs_copy.parent
    template = directory / TEMPLATE
    watched = [*vtools.declared_documents(docs_copy), template]
    before = vtools.fingerprints(watched)
    out = tmp_path / "sorties"
    result = analyse(load_project(docs_copy), use_cache=False)
    graph = result.graph
    requirements = _requirement_docs(graph)
    assert requirements and requirements[0] == "BU"

    # 1. rapports types conçus, trois formats, confrontés au graphe et à la V&V
    for name in ("fiches_exigences", "dossier_verification"):
        for fmt in ("html", "docx", "xlsx"):
            assert generate_report(result, preset(name), out / f"{name}.{fmt}").stat().st_size > 0
    fiches = docx.Document(str(out / "fiches_exigences.docx"))
    elements = [e for a in requirements for e in _grouped(graph, a)]
    assert [h.split(" — ")[0] for h in _headings(fiches, "Heading 1")] == requirements
    assert _headings(fiches, "Heading 3") == [f"{e.id} : {e.title}" for e in elements]
    expected_down = [(e.id, a.id, a.title, _label(result, a))
                     for e in elements for a in downstream(graph, e.key, 1)[1]]
    assert _context_rows(out / "fiches_exigences.xlsx", "Couverture aval") == expected_down
    html = (out / "fiches_exigences.html").read_text(encoding="utf-8")
    h3 = [NUMBER.sub("", re.sub(r"<[^>]+>", "", t)) for t in re.findall(r"<h3[^>]*>(.*?)</h3>", html, re.S)]
    assert [html_lib.unescape(t) for t in h3] == [f"{e.id} : {e.title}" for e in elements]
    failed = [e for e in elements if result.vv.status(e.key) is not None and result.vv.status(e.key).name == "FAILED"]
    alerts = [p.text for p in fiches.paragraphs if p.text.startswith("Vérification en échec")]
    assert len(alerts) == len(failed)

    dossier = docx.Document(str(out / "dossier_verification.docx"))
    plain = [e for a in requirements for e in graph.document_elements(a)]
    assert _headings(dossier, "Heading 2") == [f"{e.id} : {e.title}" for e in plain]
    tests = [(e, t) for e in plain for t in graph.children(e.key, "vérifie")]
    assert tests, "des cas de test vérifient les exigences"
    assert _headings(dossier, "Heading 3") == [f"{t.id} : {t.title}" for _e, t in tests]
    expected_results = [(t.id, r.doc, r.id) for _e, t in tests for r in graph.results(t.key)]
    assert [row[:3] for row in _context_rows(out / "dossier_verification.xlsx", "Résultats")] == expected_results
    untested = sum(1 for e in plain if not graph.children(e.key, "vérifie"))
    texts = [p.text for p in dossier.paragraphs]
    assert texts.count("Aucun cas de test ne vérifie cette exigence.") == untested

    # 2. rapport conçu du projet, avec son modèle de document, en ligne de commande
    tpl = load_template(template)
    title = "Fiches des exigences logicielles"
    for fmt in ("html", "docx", "xlsx"):
        code, _stdout, stderr = vtools.cli("report", docs_copy, "--name", "fiches_srs", "--format", fmt,
                                           "-o", out / f"fiches_srs.{fmt}")
        assert code == 0, stderr
    srs = docx.Document(str(out / "fiches_srs.docx"))
    cover = _cover_texts(srs)
    assert title in cover and f"{result.project.name} — version {result.project.version}" in cover
    assert not any("{" in t for t in cover) and not any("Mode d'emploi" in p.text for p in srs.paragraphs)
    assert srs.styles["Heading 1"].font.color.rgb is not None
    assert f"#{srs.styles['Heading 1'].font.color.rgb}" == tpl.heading_colors[1]       # couleurs du modèle
    srs_elements = _grouped(graph, "SRS")
    assert _headings(srs, "Heading 2") == [f"{e.id} : {e.title}" for e in srs_elements]
    section = srs.sections[-1]
    assert section.different_first_page_header_footer                                # en-tête absent de la garde
    assert title in "".join(p.text for p in section.header.paragraphs)
    assert "PAGE" in section.footer._element.xml
    page = (out / "fiches_srs.html").read_text(encoding="utf-8")
    assert '<div class="cover">' in page and title in page and "data:image/png;base64," in page
    wb = openpyxl.load_workbook(out / "fiches_srs.xlsx")
    assert wb.sheetnames[0] == "Page de garde"
    assert title in [c for row in wb.worksheets[0].iter_rows(values_only=True) for c in row if c]

    # 3. modèle par défaut du projet : rapports types avec la page de garde, puis sans (--no-template)
    project = load_project(docs_copy)
    project.settings["report_template"] = TEMPLATE
    save_project(project, docs_copy)
    synthese = report_title(preset("synthese_couverture"))
    code, _o, stderr = vtools.cli("report", docs_copy, "--preset", "synthese_couverture", "-o", out / "synthese.docx")
    assert code == 0, stderr
    with_cover = docx.Document(str(out / "synthese.docx"))
    assert synthese in _cover_texts(with_cover) and with_cover.paragraphs[0].style.name != "Title"
    code, _o, stderr = vtools.cli("report", docs_copy, "--preset", "synthese_couverture", "--no-template",
                                  "-o", out / "synthese_sans.docx")
    assert code == 0, stderr
    plain_doc = docx.Document(str(out / "synthese_sans.docx"))
    assert plain_doc.paragraphs[0].style.name == "Title" and plain_doc.paragraphs[0].text == synthese
    assert not any(t.startswith(result.project.name + " — version") for t in (p.text for p in plain_doc.paragraphs))

    # documents et modèle jamais modifiés (copie et originaux)
    assert vtools.fingerprints(watched) == before
    assert sha256_tree(DOCS, "*") | sha256_tree(DOCS / "modeles", "*") == originals
