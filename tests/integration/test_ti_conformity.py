"""TI_REQTRACK_0190_a — matrice de conformité de bout en bout sur une copie de la documentation."""
from __future__ import annotations

import pytest

pytest.importorskip("docx")

import vtools                                                   # noqa: E402

from reqtrack import guard                                      # noqa: E402
from reqtrack.core import library as libs                       # noqa: E402
from reqtrack.core.analysis import analyse                      # noqa: E402
from reqtrack.core.capture import capture_document              # noqa: E402
from reqtrack.core.conformity import agreements_path, set_agreement  # noqa: E402
from reqtrack.core.project_io import load_project, save_project  # noqa: E402
from reqtrack.extractors import extract                         # noqa: E402
from reqtrack.reports import generate_report, preset            # noqa: E402

from _docs import DOCS, sha256_tree                             # noqa: E402


def test_TI_REQTRACK_0190_a_conformity_end_to_end(docs_copy, tmp_path):
    originals = sha256_tree(DOCS, "*")
    project = load_project(docs_copy)
    directory = docs_copy.parent
    accords = agreements_path(project)
    assert accords == directory / "reqtrack_docs.conformite.yaml" and accords.is_file()
    documents = sorted(p for p in directory.iterdir() if p.is_file() and p != accords and p != docs_copy)
    before = vtools.fingerprints(documents)

    # 1. niveau attendu capturé dans le DOCX du besoin et dans sa source Markdown
    doc = project.document("BU")
    dt = libs.document_type(project, doc)
    path = project.resolve_path(doc)
    assert path.suffix == ".docx"
    levels = {}
    for source in (path, path.with_suffix(".md")):
        captured = capture_document(extract(source, dt.extractor_options, dt.extractor), "BU", dt).elements
        levels[source.suffix] = {e.id: e.attr("conformite") for e in captured}
    assert levels[".docx"] == levels[".md"] and len(levels[".md"]) == 30
    assert set(levels[".md"].values()) == {"C"}

    # 2. matrice du besoin : attendue et convenue C, couverte et vérifiée
    result = analyse(project, use_cache=False)
    report = result.conformity["BU"]
    s = report.summary
    # un besoin convenu C mais pas encore vérifié par la dernière campagne est signalé (conformity_unverified)
    unverified = vtools.campaign_warnings(result)
    assert (s.total, s.compliant, s.applicable, s.gaps, s.missing, s.rate) == (30, 30, 30, 0, 0, 100.0)
    assert s.verified == 30 - len(unverified)
    for row in report.rows:
        assert (row.expected, row.agreed, row.gap) == ("C", "C", False), row.element.id
        assert row.vstatus == result.vv.req_status[row.element.key] and not row.justification.empty
        assert [i.code for i in row.issues] == (["conformity_unverified"] if row.element.id in unverified else [])
        assert row.justification.covered_by[0][0] == "SRS" and row.justification.tests, row.element.id
    assert not [i for i in result.issues if i.code.startswith("conformity_") and i.code != "conformity_unverified"]

    # 3. accord modifié par l'API, enregistré avec le projet, relu : seul le fichier des accords change
    accords_before = accords.read_bytes()
    set_agreement(project.agreements, ("BU", "BU_REQTRACK_0014"), "PC",
                  "Exécutable Windows hors fourniture", today="2026-12-11", graph=result.graph)
    save_project(project, docs_copy)
    assert accords.read_bytes() != accords_before
    assert vtools.fingerprints(documents) == before
    reloaded = load_project(docs_copy)
    agreement = reloaded.agreements.get(("BU", "BU_REQTRACK_0014"))
    assert (agreement.level, agreement.date) == ("PC", "2026-12-11")
    result = analyse(reloaded, use_cache=True)
    s = result.conformity["BU"].summary
    assert (s.compliant, s.gaps, s.rate, s.agreed["PC"]) == (29, 1, 96.7, 1)
    assert [(i.element, i.code) for i in result.issues
            if i.code.startswith("conformity_") and i.code != "conformity_unverified"] == \
        [("BU_REQTRACK_0014", "conformity_gap")]
    assert vtools.campaign_warnings(result) == unverified - {"BU_REQTRACK_0014"}

    # 4. rapport type dans les trois formats, conforme à la matrice
    out = tmp_path / "rapports"
    html = generate_report(result, preset("matrice_conformite"), out / "matrice.html")
    text = vtools.read_html(html)["text"]
    assert "BU_REQTRACK_0014" in text and "Exécutable Windows hors fourniture" in text and "96.7 %" in text
    docx = vtools.read_docx(generate_report(result, preset("matrice_conformite"), out / "matrice.docx"))
    assert docx["rows"] == [5, 30]
    xlsx = vtools.read_xlsx(generate_report(result, preset("matrice_conformite"), out / "matrice.xlsx"))
    assert xlsx["rows"] == [5, 30]
    sheet = xlsx["wb"].worksheets[2]
    values = {row[0].value: [c.value for c in row] for row in sheet.iter_rows(min_row=2)}
    assert values["BU_REQTRACK_0014"][2:5] == ["C", "PC", "oui"] and sheet.freeze_panes == "A2"
    assert vtools.fingerprints(documents) == before and sha256_tree(DOCS, "*") == originals
    guard.clear()
