"""TU_REQTRACK_0430_a : texte des paragraphes DOCX et révisions (SDD_REQTRACK_FR_0570_a)."""
from pathlib import Path

import pytest

docx = pytest.importorskip("docx")

from docx.oxml import parse_xml                                  # noqa: E402
from docx.oxml.ns import nsdecls                                 # noqa: E402
from vtools import ROOT, docx_revision_count, revised_docx       # noqa: E402

from reqtrack import extractors                                  # noqa: E402
from reqtrack.core.capture import rule_errors                    # noqa: E402
from reqtrack.core.model import DocType, ElementRule, RegexSpec, Revision  # noqa: E402
from reqtrack.extractors.docx_ext import paragraph_text          # noqa: E402

AUTHOR = 'w:author="Alice" w:date="2026-12-01T10:00:00Z"'


def para(inner: str):
    return parse_xml(f'<w:p {nsdecls("w")}>{inner}</w:p>')


def run(text: str, tag: str = "t") -> str:
    return f'<w:r><w:{tag} xml:space="preserve">{text}</w:{tag}></w:r>'


def test_TU_REQTRACK_0430_a_inline_content():
    """Passages, tabulations, sauts, tirets insécables, liens, balises, contrôles et champs."""
    p = para(run("A") + '<w:r><w:tab/><w:t>B</w:t><w:br/><w:t>C</w:t><w:br w:type="page"/><w:cr/>'
             '<w:noBreakHyphen/><w:ptab w:relativeTo="margin" w:alignment="left" w:leader="none"/></w:r>'
             f'<w:hyperlink w:anchor="x">{run("lien")}</w:hyperlink>'
             f'<w:smartTag w:uri="u" w:element="e">{run("balise")}</w:smartTag>'
             f'<w:sdt><w:sdtPr/><w:sdtContent>{run("contrôle")}</w:sdtContent></w:sdt>'
             f'<w:fldSimple w:instr="PAGE">{run("7")}</w:fldSimple>'
             '<w:proofErr w:type="spellStart"/><w:bookmarkStart w:id="0" w:name="b"/>')
    for version in ("final", "original"):
        assert paragraph_text(p, version) == ("A\tB\nC\n-\tlienbalisecontrôle7", [])


def test_TU_REQTRACK_0430_a_revisions_final_and_original():
    p = para(run("Seuil ") + f'<w:ins w:id="1" {AUTHOR}>{run("haut")}</w:ins>'
             f'<w:del w:id="2" w:author="Bob">{run("bas", "delText")}</w:del>' + run(" ; ")
             + f'<w:moveFrom w:id="3" {AUTHOR}>{run("avant")}</w:moveFrom>' + run("milieu")
             + f'<w:moveTo w:id="4" {AUTHOR}>{run("après")}</w:moveTo>'
             + f'<w:hyperlink w:anchor="x"><w:ins w:id="5" w:author="Carla">{run("!")}</w:ins></w:hyperlink>')
    text, revs = paragraph_text(p, "final")
    assert text == "Seuil haut ; milieuaprès!"
    assert revs == [Revision("insertion", "Alice", "2026-12-01T10:00:00Z", 6, 10),
                    Revision("suppression", "Bob", "", 10, 10),
                    Revision("déplacement", "Alice", "2026-12-01T10:00:00Z", 13, 13),
                    Revision("déplacement", "Alice", "2026-12-01T10:00:00Z", 19, 24),
                    Revision("insertion", "Carla", "", 24, 25)]
    text, revs = paragraph_text(p, "original")
    assert text == "Seuil bas ; avantmilieu"
    assert [(r.kind, r.start, r.end) for r in revs] == [
        ("insertion", 6, 6), ("suppression", 6, 9), ("déplacement", 12, 17), ("déplacement", 23, 23),
        ("insertion", 23, 23)]
    assert text[6:9] == "bas" and text[12:17] == "avant"


def _all_docx() -> list[Path]:
    return sorted((ROOT / "docs").glob("*.docx")) + sorted((ROOT / "examples" / "demo").glob("*.docx"))


def test_TU_REQTRACK_0430_a_same_text_as_python_docx(make_docx):
    """Sans révision, le texte calculé est celui de python-docx (documents ouverts en lecture seule)."""
    sample = make_docx("s.docx", [("p", "Titre", "Title"), ("table", [["a", "b"], ["c", "d"]]), ("p", "Fin")])
    compared = 0
    for path in [sample, *_all_docx()]:
        with open(path, "rb") as fh:
            document = docx.Document(fh)
        paragraphs = list(document.paragraphs)
        for table in document.tables:
            paragraphs += [p for row in table.rows for cell in row.cells for p in cell.paragraphs]
        for p in paragraphs:
            if p._p.xpath(".//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo"):
                continue
            assert paragraph_text(p._p)[0] == p.text, (path.name, p.text)
            compared += 1
    assert compared > 500


def test_TU_REQTRACK_0430_a_extraction_versions(tmp_path):
    path = revised_docx(tmp_path / "r.docx", [
        ("Heading 1", "Exigences"),
        (None, ["REQ-1 : Seuil ", ("ins", "haut", "Alice"), ("del", "bas", "Bob"), "."]),
        (None, "REQ-2 : Stable."),
    ])
    before = path.read_bytes()
    final = extractors.extract(path)
    assert "REQ-1 : Seuil haut." in final.text and "bas" not in final.text
    assert extractors.extract(path, {"revisions": "final"}).text == final.text
    original = extractors.extract(path, {"revisions": "original"})
    assert "REQ-1 : Seuil bas." in original.text and "haut" not in original.text
    start = final.text.index("haut")
    assert [(r.kind, r.author, r.start, r.end) for r in final.revisions] == [
        ("insertion", "Alice", start, start + 4), ("suppression", "Bob", start + 4, start + 4)]
    # préfixe de style : positions décalées d'autant
    prefixed = extractors.extract(path, {"style_prefix": True})
    start = prefixed.text.index("haut")
    assert prefixed.revisions[0].start == start and prefixed.revisions[0].end == start + 4
    # le document n'est ni modifié ni accepté
    assert path.read_bytes() == before and docx_revision_count(path) == 2


def test_TU_REQTRACK_0430_a_invalid_option_refused():
    def dt(options):
        return DocType("T", ElementRule(RegexSpec(r"^(?P<id>X)")), extractor_options=options)
    assert rule_errors(dt({"revisions": "original"})) == []
    errors = rule_errors(dt({"revisions": "acceptées", "heading_styles": "(("}))
    assert [e.rule for e in errors] == ["extractor_options.revisions", "extractor_options.heading_styles"]
    assert "final | original" in str(errors[0])
