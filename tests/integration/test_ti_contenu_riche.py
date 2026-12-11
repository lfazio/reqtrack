"""TI_REQTRACK_0180_a — documentation lue en DOCX et contenu riche de bout en bout."""
from __future__ import annotations

import re

import pytest

pytest.importorskip("docx")

from reqtrack.core import library as libs                     # noqa: E402
from reqtrack.core.analysis import analyse                    # noqa: E402
from reqtrack.core.capture import capture_document            # noqa: E402
from reqtrack.core.project_io import load_project             # noqa: E402
from reqtrack.core.richtext import ImageStore, document_outline  # noqa: E402
from reqtrack.extractors import extract                       # noqa: E402
from reqtrack.reports import generate_report, preset          # noqa: E402

from _docs import DOCS, DOCS_PROJECT, sha256_tree             # noqa: E402

READ_AS_DOCX = ("BU", "SRS", "SDS", "SDD")


def norm(text: str) -> str:
    """Balisage en ligne du Markdown (code, gras) retiré, blancs réduits."""
    return re.sub(r"[`*]", "", " ".join(text.split()))


def _line_end(text: str, pos: int) -> int:
    end = text.find("\n", pos)
    return len(text) if end < 0 else end


def test_TI_REQTRACK_0180_a_docx_in_sync_with_markdown():
    """Chaque DOCX déclaré capture les mêmes éléments que sa source Markdown : un DOCX oublié lors
    d'une modification de la documentation est détecté."""
    project = load_project(DOCS_PROJECT, plugins=False)
    before = sha256_tree(DOCS, "*")
    for alias in READ_AS_DOCX:
        doc = project.document(alias)
        docx_path = project.resolve_path(doc)
        assert docx_path.suffix == ".docx", alias
        dt = libs.document_type(project, doc)
        assert dt.element.stop_at_heading, alias
        md = capture_document(extract(docx_path.with_suffix(".md"), dt.extractor_options, dt.extractor), alias, dt)
        dx = capture_document(extract(docx_path, dt.extractor_options, dt.extractor), alias, dt)
        assert [e.id for e in dx.elements] == [e.id for e in md.elements], alias
        for a, b in zip(md.elements, dx.elements):
            assert norm(a.title) == norm(b.title), (alias, a.id)
            assert [r.target for r in a.references] == [r.target for r in b.references], (alias, a.id)
            assert {k: [norm(v) for v in vs] for k, vs in a.attributes.items()} == \
                {k: [norm(v) for v in vs] for k, vs in b.attributes.items()}, (alias, a.id)
            # même section, au titre du document près (titre de niveau 1 du Markdown)
            assert a.section.split(" › ")[1:] == b.section.split(" › "), (alias, a.id)
        # aucun élément ne déborde sur le titre suivant
        offsets = [h.offset for h in dx.headings]
        for e in dx.elements:
            first = _line_end(dx_text := e.text, 0)
            assert not any(e.start + first < off < e.end for off in offsets), (alias, e.id, dx_text[-80:])
    assert sha256_tree(DOCS, "*") == before


def test_TI_REQTRACK_0180_a_docs_analysis_and_outline(docs_copy, expected_docs):
    p = load_project(docs_copy)
    r = analyse(p, use_cache=False)
    assert {k: c.percent for k, c in r.coverage.items()} == {l.label: 100.0 for l in p.links}
    assert r.count("error") == 0 and not r.doc_errors
    # plan de la SRS : ses titres Markdown, hors titre du document (style Titre en DOCX), dans
    # l'ordre ; numéros sans point final
    srs_md = (docs_copy.parent / "SRS_REQTRACK.md").read_text(encoding="utf-8")
    expected = [norm(re.sub(r"^(\d+(?:\.\d+)*)\.(?=\s)", r"\1", h))
                for h in re.findall(r"^#{2,6}\s+(.+?)\s*$", srs_md, re.M)]
    outline = document_outline(r, "SRS")
    assert [norm(n.label) for n in outline.walk() if n.kind == "heading"] == expected
    assert [e.id for e in outline.elements()] == [e.id for e in r.graph.elements("SRS")]
    assert len(outline.elements()) == expected_docs["elements"]["SRS"]
    # chaque élément sous le titre de sa section
    for node in outline.walk():
        for child in node.children:
            if child.kind == "element" and node.kind == "heading":
                assert child.element.section.endswith(node.label), child.element.id
    # tableaux de la SDD rattachés à leurs exigences, texte du tableau compris dans l'élément
    with_tables = [e for e in r.graph.elements("SDD") if e.tables]
    assert len(with_tables) >= 2
    for e in with_tables:
        for t in e.tables:
            assert 0 <= t.start < t.end <= len(e.text) + 1 and t.rows
            assert all(c.text in e.text for row in t.rows for c in row if c.text)
    # le cache relit titres et tableaux à l'identique
    p2 = load_project(docs_copy)
    first = analyse(p2)
    again = analyse(p2)
    assert all(s.from_cache for s in again.doc_stats)
    assert again.doc_headings == first.doc_headings
    assert [e.tables for e in again.graph.elements("SDD")] == [e.tables for e in first.graph.elements("SDD")]


def test_TI_REQTRACK_0180_a_demo_images_from_cache(demo_copy, tmp_path):
    d = demo_copy.parent
    before = sha256_tree(d, "*")
    p = load_project(demo_copy)
    fresh = analyse(p)                                          # relit les documents, remplit le cache
    exf1 = fresh.graph.element(("SPEC", "EXF-001"))
    (image,) = exf1.image_refs()
    data = fresh.images.data(image)
    assert data and data[:8] == b"\x89PNG\r\n\x1a\n" and image.alt == "Schéma de la chaîne d'acquisition"
    cached = analyse(load_project(demo_copy))
    assert all(s.from_cache for s in cached.doc_stats)
    again = cached.graph.element(("SPEC", "EXF-001"))
    assert again.image_refs() == [image] and again.tables == exf1.tables
    # images servies par le répertoire du cache, identiques
    store = ImageStore({}, d / ".reqtrack_cache" / "images")
    assert store.data(image) == data == cached.images.data(image)
    # présentation de la spécification générée depuis le cache
    spec = preset("presentation_documents")
    spec.sections[0].options["documents"] = ["SPEC"]
    out = generate_report(cached, spec, tmp_path / "presentation.html").read_text(encoding="utf-8")
    assert 'alt="Schéma de la chaîne d&#x27;acquisition"' in out and "data:image/png;base64," in out
    assert "Démarrage d&#x27;une pompe" in out and "[[Normal]]" not in out
    # documents inchangés : seul le cache a été créé
    after = sha256_tree(d, "*")
    assert after == before
