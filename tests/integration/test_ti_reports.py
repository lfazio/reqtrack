"""TI_REQTRACK_0070_a — chaîne de génération des rapports sur la documentation REQTRACK."""
import re
from datetime import datetime

import pytest

from reqtrack.core.analysis import analyse
from reqtrack.core.impact import save_snapshot
from reqtrack.core.project_io import load_project
from reqtrack.reports import (PRESETS, RENDERERS, ReportSpec, build_report, find_spec, generate_report,
                              load_spec, preset, save_spec)

from reqtrack.core.richtext import TableBlock

from _docs import DOCS, DOCS_PROJECT, sha256_tree

NOW = datetime(2026, 12, 8, 12, 0)


@pytest.fixture
def docs_result():
    return analyse(load_project(DOCS_PROJECT), use_cache=False)


def _expected(data):
    """Sections et lignes des tableaux attendus : HTML (tableaux du rapport), DOCX (tableaux du
    rapport puis tableaux des éléments d'une section ``document``, au premier niveau) et XLSX
    (une feuille de plus par section ``document``, une ligne par titre ou élément)."""
    html, docx_rows, xlsx = [], [], []
    for s in data.sections:
        html += [len(t.rows) for t in s.tables]
        docx_rows += [len(t.rows) for t in s.tables]
        xlsx += [len(t.rows) for t in s.tables]
        for item in s.flow:
            blocks = getattr(item, "text", None)
            docx_rows += [len(b.table.rows) - 1 for b in getattr(blocks, "blocks", ()) if isinstance(b, TableBlock)]
        if s.flow:
            xlsx.append(len(s.flow))
    return len(data.sections), html, docx_rows, xlsx


def _read_html(path):
    text = path.read_text(encoding="utf-8")
    bodies = re.findall(r"<tbody>(.*?)</tbody>", text, re.S)
    return len(re.findall(r'<section id="s\d+"', text)), [b.count("<tr class=") for b in bodies], text


def _read_docx(path):
    import docx
    doc = docx.Document(str(path))
    n = sum(1 for p in doc.paragraphs if p.style.name == "Heading 1")
    return n, [len(t.rows) - 1 for t in doc.tables[1:]], doc


def _read_xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    sections = [c.value for c in wb.worksheets[0]["A"] if c.font and c.font.bold and c.value]
    return sections, [ws.max_row - 1 for ws in wb.worksheets[1:]], wb


def test_TI_REQTRACK_0070_a_every_preset_every_format(docs_result, tmp_path, logo_png, expected_docs):
    before = sha256_tree(DOCS, "*")
    snap = save_snapshot(docs_result, tmp_path / "instantane.yaml")
    params = {"impact": {"element": "SRS:SP_REQTRACK_FR_0301_a"}, "comparaison": {"snapshot": str(snap)}}
    produced = []
    for name in PRESETS:
        if PRESETS[name].designed:          # rapports conçus : TI_REQTRACK_0210_a
            continue
        spec = preset(name, **params.get(name, {}))
        spec.author, spec.logo = "Équipe REQTRACK", str(logo_png)
        data = build_report(docs_result, spec, now=NOW)
        n_sections, rows, docx_rows, xlsx_rows = _expected(data)
        assert n_sections and data.header["project"] == "REQTRACK — documentation d'ingénierie"
        html = generate_report(docs_result, spec, tmp_path / f"{name}.html")
        n, got, text = _read_html(html)
        assert (n, got) == (n_sections, rows), name
        assert "data:image/png;base64," in text and "Équipe REQTRACK" in text
        n, got, doc = _read_docx(generate_report(docs_result, spec, tmp_path / f"{name}.docx"))
        assert (n, got) == (n_sections, docx_rows), name
        assert doc.paragraphs[1].style.name == "Title" and len(doc.inline_shapes) == 1
        titles, got, wb = _read_xlsx(generate_report(docs_result, spec, tmp_path / f"{name}.xlsx"))
        assert got == xlsx_rows and all(s.title in titles for s in data.sections), name
        assert all(ws.freeze_panes == "A2" and ws.auto_filter.ref for ws in wb.worksheets[1:])
        produced += [f"{name}.{fmt}" for fmt in ("html", "docx", "xlsx")]
    assert len(produced) == 39 and all((tmp_path / f).stat().st_size > 0 for f in produced)
    # contenu attendu de quelques rapports sur la documentation
    synth = build_report(docs_result, PRESETS["synthese_couverture"], now=NOW)
    coverage = synth.sections[1].tables[0]
    assert len(coverage.rows) == len(docs_result.project.links) == 7 and {r[-1] for r in coverage.rows} == {"100.0"}
    counts = {r[0]: r[1:] for r in next(s for s in synth.sections if s.kind == "derived").tables[0].rows}
    sdd = expected_docs["elements"]["SDD"]                      # une exigence dérivée justifiée
    srs = expected_docs["elements"]["SRS"]                      # une exigence dérivée justifiée
    assert "BU" not in counts and counts["SDD"] == [str(sdd - 1), "1", "0", "0", "0", str(sdd)]
    assert counts["SRS"] == [str(srs - 1), "1", "0", "0", "0", str(srs)]
    derived = build_report(docs_result, PRESETS["derivees"], now=NOW).sections[0].tables[1]
    assert [r[1] for r in derived.rows] == ["SP_REQTRACK_NFR_0150_a", "SDD_REQTRACK_NFR_0080_a"]
    assert sha256_tree(DOCS, "*") == before


def test_TI_REQTRACK_0070_a_custom_report_from_yaml(docs_result, tmp_path):
    spec = find_spec(docs_result.project, "exigences_nfr")
    assert spec.format == "xlsx" and spec.sections[0].filters.id_regex == "_NFR_"
    nfr = sorted(e.id for e in docs_result.graph.elements("SRS") if "_NFR_" in e.id)
    data = build_report(docs_result, spec, now=NOW)
    table = data.sections[0].tables[0]
    assert [r[0] for r in table.rows] == nfr
    assert table.headers == ["Identifiant", "Titre", "justification", "Couvert par", "Statut V&V"]
    _, rows, wb = _read_xlsx(generate_report(docs_result, spec, tmp_path / "nfr.xlsx"))
    assert rows == [len(nfr)] and wb.worksheets[1]["A2"].value == nfr[0]
    # même rapport relu depuis un fichier séparé
    other = load_spec(save_spec(spec, tmp_path / "rapports.yaml"))
    assert other == spec and build_report(docs_result, other, now=NOW) == data


def test_TI_REQTRACK_0070_a_extension_renderer(docs_result, tmp_path, monkeypatch):
    received = []

    def fake(data, path):
        received.append(data)
        return path
    monkeypatch.setitem(RENDERERS, "fake", fake)
    spec = ReportSpec.from_dict({"name": "f", "format": "fake", "sections": [{"kind": "vv_summary"}]})
    assert generate_report(docs_result, spec, tmp_path / "x.fake") == tmp_path / "x.fake"
    assert received[0].sections == build_report(docs_result, spec, formats=RENDERERS).sections
    assert [r[0] for r in received[0].sections[0].tables[0].rows] == ["BU", "SRS", "SDS", "SDD"]
