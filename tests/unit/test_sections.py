"""TU_REQTRACK_0440_a : titres et sections (SDD_REQTRACK_FR_0580_a, SDD_REQTRACK_FR_0590_a)."""
import importlib.util
import re

import pytest
from vtools import bookmarked_pdf, revised_docx

from reqtrack import extractors
from reqtrack.core import structure
from reqtrack.core.analysis import analyse
from reqtrack.core.capture import capture, rule_errors
from reqtrack.core.model import (DocType, Element, ElementRule, Heading, Location, RegexSpec, Revision,
                                 StructureRule, TextBuilder, markdown_headings)
from reqtrack.core.project_io import project_from_dict
from reqtrack.errors import ProjectError
from reqtrack.i18n import tr

H = Heading


def labels(source):
    return [(h.level, h.label()) for h in source.headings]


def line_of(source, heading):
    return source.text[heading.offset:source.text.index("\n", heading.offset)]


# --------------------------------------------------------------------------- positions
def test_TU_REQTRACK_0440_a_text_builder_positions():
    b = TextBuilder()
    b.add("Préambule", Location(line=1))
    assert b.pos == 10
    b.add("[[Titre 1]] 2 Exigences", Location(line=2), heading=H(12, 1, "2", "Exigences"))
    b.add("Seuil haut", Location(line=3), revisions=[Revision("insertion", "A", "", 6, 10)])
    b.add("Avant", Location(line=4), revisions=[Revision("suppression", "B", "", 0, 0)],
          heading=H(0, 2, "", "Avant"))
    source = b.build()
    assert [(h.offset, h.level, h.label()) for h in source.headings] == [(22, 1, "2 Exigences"), (45, 2, "Avant")]
    assert source.text[22:33] == "2 Exigences"
    assert [(r.start, r.end) for r in source.revisions] == [(40, 44), (45, 45)]
    assert source.text[40:44] == "haut"


# --------------------------------------------------------------------------- DOCX
def _ppr(xml_body: str):
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    return parse_xml(f'<w:pPr {nsdecls("w")}>{xml_body}</w:pPr>')


def _numbering(doc, num_id: str = "77", abstract_id: str = "99"):
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    levels = [("decimal", "%1."), ("upperLetter", "%1.%2"), ("lowerRoman", "%1.%2.%3")]
    lvls = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/>'
                   f'<w:lvlText w:val="{text}"/></w:lvl>' for i, (fmt, text) in enumerate(levels))
    root = doc.part.numbering_part.element
    root.insert(0, parse_xml(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{abstract_id}">{lvls}</w:abstractNum>'))
    root.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{num_id}"><w:abstractNumId w:val="{abstract_id}"/></w:num>'))


def _numbered(par, ilvl: int, num_id: str = "77"):
    ppr = par._p.get_or_add_pPr()
    ppr.append(_ppr(f'<w:numPr><w:ilvl w:val="{ilvl}"/><w:numId w:val="{num_id}"/></w:numPr>')[0])


def test_TU_REQTRACK_0440_a_docx_headings(tmp_path):
    docx = pytest.importorskip("docx")
    from docx.enum.style import WD_STYLE_TYPE
    doc = docx.Document()
    styles = doc.styles
    titre = styles.add_style("Titre 2", WD_STYLE_TYPE.PARAGRAPH)          # style français
    base = styles.add_style("Base chapitre", WD_STYLE_TYPE.PARAGRAPH)   # niveau hérité du style de base
    base.element.append(_ppr('<w:outlineLvl w:val="2"/>'))
    styles.add_style("Chapitre", WD_STYLE_TYPE.PARAGRAPH).base_style = base
    body = styles.add_style("Corps", WD_STYLE_TYPE.PARAGRAPH)          # niveau 9 : corps de texte
    body.element.append(_ppr('<w:outlineLvl w:val="9"/>'))
    doc.sections[0].header.paragraphs[0].text = "1 En-tête"
    doc.sections[0].header.paragraphs[0].style = styles["Heading 1"]
    doc.add_paragraph("Préambule")
    doc.add_paragraph("3 Exigences", style="Heading 1")
    doc.add_paragraph("3.2  Modèle   de données", style=titre)
    doc.add_paragraph("Détails", style="Chapitre")
    doc.add_paragraph("Texte", style=body)
    doc.add_paragraph("", style="Heading 2")                           # titre vide ignoré
    direct = doc.add_paragraph("Annexe")                                # niveau porté par le paragraphe
    direct._p.get_or_add_pPr().append(_ppr('<w:outlineLvl w:val="0"/>')[0])
    path = tmp_path / "titres.docx"
    doc.save(path)
    before = path.read_bytes()

    source = extractors.extract(path, {"headers_footers": True})
    assert labels(source) == [(1, "3 Exigences"), (2, "3.2 Modèle de données"), (3, "Détails"), (1, "Annexe")]
    assert [line_of(source, h) for h in source.headings] == ["3 Exigences", "3.2  Modèle   de données",
                                                              "Détails", "Annexe"]
    # motif de style propre au type : « Titre 2 » n'est plus un titre, les niveaux hiérarchiques restent
    custom = extractors.extract(path, {"heading_styles": r"^heading (?P<level>\d)$"})
    assert labels(custom) == [(1, "3 Exigences"), (3, "Détails"), (1, "Annexe")]
    # motif sans groupe level : niveau hiérarchique du style, à défaut 1
    no_level = extractors.extract(path, {"heading_styles": r"^(Heading 1|Chapitre)$"})
    assert labels(no_level) == [(1, "3 Exigences"), (3, "Détails"), (1, "Annexe")]
    # préfixe de style : le titre suit le préfixe
    prefixed = extractors.extract(path, {"style_prefix": True})
    assert line_of(prefixed, prefixed.headings[0]) == "3 Exigences"
    assert path.read_bytes() == before


def test_TU_REQTRACK_0440_a_docx_automatic_numbering(tmp_path):
    docx = pytest.importorskip("docx")
    doc = docx.Document()
    _numbering(doc)
    for text, style, ilvl in [("Généralités", "Heading 1", 0), ("Objet", "Heading 2", 1),
                              ("Portée", "Heading 2", 1), ("Limites", "Heading 3", 2),
                              ("Exigences", "Heading 1", 0), ("Modèle", "Heading 2", 1)]:
        _numbered(doc.add_paragraph(text, style=style), ilvl)
    unknown = doc.add_paragraph("Sans liste", style="Heading 1")
    _numbered(unknown, 0, num_id="404")                                # liste inexistante : pas de numéro
    path = tmp_path / "numeros.docx"
    doc.save(path)
    source = extractors.extract(path)
    assert labels(source) == [(1, "1 Généralités"), (2, "1.A Objet"), (2, "1.B Portée"), (3, "1.B.i Limites"),
                              (1, "2 Exigences"), (2, "2.A Modèle"), (1, "Sans liste")]
    assert "1.A" not in source.text                                    # le texte capturé reste celui du document
    from reqtrack.extractors.docx_ext import _letters, _roman
    assert [_letters(n) for n in (1, 26, 27, 52)] == ["a", "z", "aa", "az"]
    assert [_roman(n) for n in (4, 9, 14, 40, 90, 400, 1994)] == ["IV", "IX", "XIV", "XL", "XC", "CD", "MCMXCIV"]


# --------------------------------------------------------------------------- PDF
def _bookmarked_pdf(path):
    pytest.importorskip("reportlab")
    return bookmarked_pdf(path, [(["Introduction", "1 Exigences", "REQ-1 : Un"], [("1 Exigences", 0)]),
                                 (["REQ-2 : Deux", "1.1 Détails", "REQ-3 : Trois"], [("1.1 Détails", 1)]),
                                 (["Fin du document"], [("Annexes", 0)])])


def test_TU_REQTRACK_0440_a_pdf_bookmarks(tmp_path, monkeypatch):
    pytest.importorskip("pdfplumber")
    from reqtrack.extractors import pdf_ext
    path = _bookmarked_pdf(tmp_path / "signets.pdf")
    before = path.read_bytes()
    expected = [(1, "1 Exigences"), (2, "1.1 Détails"), (1, "Annexes")]
    for engine in ("pdfplumber", "pypdf"):
        source = extractors.extract(path, {"engine": engine})
        assert labels(source) == expected, engine
        # rattachement à la ligne portant l'intitulé ; signet introuvable : première ligne de sa page
        assert [line_of(source, h) for h in source.headings] == ["1 Exigences", "1.1 Détails", "Fin du document"]
        assert source.locate(source.headings[1].offset).page == 2
    # repli pdfminer lorsque pypdf est absent
    real = importlib.util.find_spec
    monkeypatch.setattr(pdf_ext.importlib.util, "find_spec",
                        lambda name, *a: None if name == "pypdf" else real(name, *a))
    assert labels(extractors.extract(path, {"engine": "pdfplumber"})) == expected
    monkeypatch.undo()
    # plan illisible : texte conservé, aucun titre ; option désactivée : aucun titre
    def broken(_fh):
        raise ValueError("plan corrompu")
    monkeypatch.setattr(pdf_ext, "_bookmarks_pypdf", broken)
    source = extractors.extract(path, {"engine": "pdfplumber"})
    assert source.headings == [] and "REQ-3 : Trois" in source.text
    monkeypatch.undo()
    assert extractors.extract(path, {"bookmarks": False}).headings == []
    assert path.read_bytes() == before


def test_TU_REQTRACK_0440_a_pdf_without_outline(make_pdf):
    pytest.importorskip("pdfplumber")
    from reqtrack.extractors import pdf_ext
    path = make_pdf("plat.pdf", [["REQ-1 : Un"]])
    with open(path, "rb") as fh:
        assert pdf_ext.read_bookmarks(fh) == []
        fh.seek(0)
        assert pdf_ext._bookmarks_pdfminer(fh) == []


# --------------------------------------------------------------------------- Markdown et règles de type
MD = """\
# 1 Exigences
[R] R_1 : Un
```
# pas un titre
~~~
# toujours pas
```
## 1.1 Détails
[R] R_2 : Deux
~~~text
## code
~~~
### Note
[R] R_3 : Trois
"""


def _type(**structure):
    return DocType("REQ", ElementRule(RegexSpec(r"^\[R\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+)$"), RegexSpec(r"^(?=#)")),
                   structure=StructureRule(**structure) if structure else None)


def test_TU_REQTRACK_0440_a_markdown_and_type_rules(tmp_path):
    path = tmp_path / "doc.md"
    path.write_text(MD, encoding="utf-8")
    source = extractors.extract(path)
    assert labels(source) == [(1, "1 Exigences"), (2, "1.1 Détails"), (3, "Note")]
    assert markdown_headings(["   # Titre ##", "    # code indenté", "#sans espace"]) == [(0, H(0, 1, "", "Titre"))]
    assert extractors.extract(path, {"markdown_headings": False}).headings == []
    txt = tmp_path / "doc.txt"
    txt.write_text(MD, encoding="utf-8")
    assert extractors.extract(txt).headings == []
    assert len(extractors.extract(txt, {"markdown_headings": True}).headings) == 3

    def sections(dt):
        return {e.id: e.section for e in capture(source, "D", dt)}
    assert sections(_type()) == {"R_1": "1 Exigences", "R_2": "1 Exigences › 1.1 Détails",
                                 "R_3": "1 Exigences › 1.1 Détails › Note"}
    assert sections(_type(max_level=2)) == {"R_1": "1 Exigences", "R_2": "1 Exigences › 1.1 Détails",
                                            "R_3": "1 Exigences › 1.1 Détails"}
    # expression du type : niveau d'après « number », « hashes » ou « level »
    numbered = RegexSpec(r"^#+\s+(?P<number>\d+(?:\.\d+)*)\s+(?P<title>.+)$")
    assert sections(_type(heading=numbered)) == {"R_1": "1 Exigences", "R_2": "1 Exigences › 1.1 Détails",
                                                 "R_3": "1 Exigences › 1.1 Détails"}
    hashes = RegexSpec(r"^(?P<hashes>#+) (?P<title>.+)$")
    assert [(h.level, h.title) for h in structure.document_headings(source, _type(heading=hashes))] == [
        (1, "1 Exigences"), (1, "pas un titre"), (1, "toujours pas"), (2, "1.1 Détails"), (2, "code"), (3, "Note")]
    level = RegexSpec(r"^\[L(?P<level>\d)\] (?P<title>.+)$")
    text = "[L2] Deux\n[L1] Un\n"
    assert [(h.offset, h.level, h.title) for h in structure.headings_from_regex(text, level.compile())] == [
        (0, 2, "Deux"), (10, 1, "Un")]
    bare = re.compile(r"^Chapitre .+$", re.M)
    assert structure.headings_from_regex("Chapitre  un\nChapitre 2\n", bare) == [
        H(0, 1, "", "Chapitre un"), H(13, 1, "", "Chapitre 2")]
    assert structure.number_depth("1.2.3.") == 3 and structure.number_depth("") == 1
    # validation de la règle
    assert rule_errors(_type(heading=numbered)) == []
    errors = rule_errors(_type(heading=RegexSpec(r"^Chapitre (?P<n>\d+)$")))
    assert [e.rule for e in errors] == ["structure.heading"]


def test_TU_REQTRACK_0440_a_structure_rule_yaml():
    rule = StructureRule.from_dict({"heading": {"pattern": r"^(?P<title>.+)$", "flags": ["MULTILINE"]},
                                    "max_level": 3}, "t")
    assert rule.max_level == 3 and rule.heading.pattern == r"^(?P<title>.+)$"
    assert StructureRule.from_dict(rule.to_dict(), "t") == rule
    assert StructureRule().to_dict() == {} and StructureRule.from_dict({}, "t") == StructureRule()
    for bad in (0, 10, True, "deux"):
        with pytest.raises(ProjectError) as info:
            StructureRule.from_dict({"max_level": bad}, "doc_types.REQ.structure")
        assert "doc_types.REQ.structure" in str(info.value)
    dt = _type(max_level=2)
    data = dt.to_dict()
    assert data["structure"] == {"max_level": 2}
    assert DocType.from_dict("REQ", data, "doc_types.REQ").structure == StructureRule(max_level=2)
    assert "structure" not in _type().to_dict()


# --------------------------------------------------------------------------- section d'une position
def test_TU_REQTRACK_0440_a_section_index():
    heads = [H(10, 1, "1", "A"), H(20, 2, "1.1", "B"), H(30, 3, "", "C"), H(40, 2, "1.2", "D"),
             H(50, 1, "2", "E"), H(60, 3, "", "F"), H(70, 2, "", ""), H(80, 2, "2.1", "G")]
    index = structure.SectionIndex(list(reversed(heads)))              # ordre rétabli par position
    expected = {0: "", 9: "", 10: "", 11: "1 A", 15: "1 A", 25: "1 A › 1.1 B", 35: "1 A › 1.1 B › C",
                45: "1 A › 1.2 D", 55: "2 E", 65: "2 E › F", 75: "2 E", 85: "2 E › 2.1 G"}
    assert {p: index.at(p) for p in expected} == expected
    assert structure.section_at(heads, 35) == "1 A › 1.1 B › C"
    assert structure.SectionIndex([]).at(5) == ""
    # élément dont la première ligne est un titre (position du titre, ou titre avant la fin de cette
    # ligne) : il appartient à la section parente
    assert index.at(20, 28) == "1 A" and index.at(10, 18) == "" and index.at(18, 22) == "1 A"
    # élément qui suit un titre dans la même section
    assert index.at(22, 29) == "1 A › 1.1 B"


def test_TU_REQTRACK_0440_a_revision_index():
    revs = [Revision("insertion", "bob", "", 0, 100), Revision("suppression", "Alice", "", 50, 50),
            Revision("insertion", "", "", 60, 65), Revision("déplacement", "Alice", "", 120, 120)]
    index = structure.RevisionIndex(revs)
    assert index.within(40, 49) == [revs[0]]
    assert index.within(50, 55) == [revs[0], revs[1]]
    assert index.within(65, 119) == [revs[0]]                         # étendue touchée sans recouvrement
    assert index.within(101, 120) == [revs[3]]
    assert index.within(121, 200) == []
    assert structure.authors(revs) == ["Alice", "bob"]
    assert structure.RevisionIndex([]).within(0, 10) == []


# --------------------------------------------------------------------------- capture, lignes ignorées, zone
def test_TU_REQTRACK_0440_a_capture_remaps_positions():
    b = TextBuilder()
    rows = [("Couverture", None, ()), ("# 1 Exigences", H(0, 1, "1", "Exigences"), ()),
            ("Page 3/9", None, ()), ("[R] R_1 : Un", None, ()),
            ("texte modifié", None, (Revision("insertion", "Alice", "", 6, 13),)),
            ("Page 4/9", None, ()), ("## 1.1 Détails", H(0, 2, "1.1", "Détails"), ()),
            ("[R] R_2 : Deux", None, (Revision("suppression", "Bob", "", 4, 4),)), ("Fin", None, ())]
    for i, (line, heading, revs) in enumerate(rows, start=1):
        b.add(line, Location(line=i), revs, heading)
    source = b.build()
    dt = _type()
    dt.ignore_lines = [RegexSpec(r"Page \d+/\d+")]
    dt.scope_start = RegexSpec(r"^# 1 Exigences$")
    dt.scope_end = RegexSpec(r"^Fin$")
    elements = {e.id: e for e in capture(source, "D", dt)}
    assert {k: (e.section, e.revisions, e.revision_authors, e.location.line) for k, e in elements.items()} == {
        "R_1": ("1 Exigences", 1, ["Alice"], 4), "R_2": ("1 Exigences › 1.1 Détails", 1, ["Bob"], 8)}
    assert "Page" not in elements["R_1"].text
    # titres et révisions recalés : chacun désigne toujours le même texte
    from reqtrack.core.capture import compile_doc_type, preprocess
    src = preprocess(source, compile_doc_type(dt))
    assert src.headings[0].offset == 0                                 # titre antérieur à la zone : en tête
    assert src.text[src.headings[1].offset:].startswith("## 1.1 Détails")
    insertion = src.revisions[0]
    assert src.text[insertion.start:insertion.end] == "modifié"
    assert src.text[src.revisions[1].start:].startswith("R_2 : Deux")


# --------------------------------------------------------------------------- analyse, cache et anomalie
def _docx_project(tmp_path, options=None):
    tmp_path.mkdir(exist_ok=True)
    revised_docx(tmp_path / "spec.docx", [
        ("Heading 1", "2 Exigences fonctionnelles"),
        (None, ["EXF-001 : Le seuil est ", ("ins", "haut", "Alice"), ("del", "bas", "Bob"), "."]),
        ("Heading 2", "2.1 Sécurité"),
        (None, "EXF-002 : Journal."),
        (None, ["EXF-003 : Accès ", ("moveTo", "restreint", "carla"), "."]),
    ])
    return project_from_dict({
        "schema_version": 1, "project": {"name": "P", "version": "1"},
        "doc_types": {"SPEC": {"element": {"start": r"^(?P<id>EXF-\d+)\s*:\s*(?P<title>.+)$",
                                           "end": r"^(?=EXF-|\d+(\.\d+)*\s)"},
                               "extractor_options": options or {}}},
        "documents": [{"alias": "SPEC", "path": "spec.docx", "type": "SPEC"}]}, tmp_path)


def test_TU_REQTRACK_0440_a_analysis_cache_and_issue(tmp_path):
    pytest.importorskip("docx")
    project = _docx_project(tmp_path)
    first = analyse(project, use_cache=True)
    second = analyse(project, use_cache=True)
    for result in (first, second):
        elements = {e.id: e for e in result.graph.elements("SPEC")}
        assert {k: (e.section, e.revisions, e.revision_authors) for k, e in elements.items()} == {
            "EXF-001": ("2 Exigences fonctionnelles", 2, ["Alice", "Bob"]),
            "EXF-002": ("2 Exigences fonctionnelles › 2.1 Sécurité", 0, []),
            "EXF-003": ("2 Exigences fonctionnelles › 2.1 Sécurité", 1, ["carla"])}
        assert elements["EXF-001"].title == "Le seuil est haut."
        info = [i for i in result.issues if i.code == "doc_revisions"]
        assert len(info) == 1 and info[0].severity == "info" and info[0].doc == "SPEC"
        assert info[0].message == tr("issue.doc_revisions", count=3, authors="Alice, Bob, carla",
                                     version=tr("revisions.final"))
        stat = next(s for s in result.doc_stats if s.alias == "SPEC")
        assert stat.revisions == 3 and tuple(stat.revision_authors) == ("Alice", "Bob", "carla")
    assert [s.from_cache for s in first.doc_stats + second.doc_stats] == [False, True]
    original = analyse(_docx_project(tmp_path / "o", {"revisions": "original"}), use_cache=False)
    assert {e.id: e.title for e in original.graph.elements("SPEC")}["EXF-001"] == "Le seuil est bas."
    message = next(i.message for i in original.issues if i.code == "doc_revisions")
    assert message.endswith(tr("revisions.original"))


def test_TU_REQTRACK_0440_a_element_yaml():
    e = Element("D", "R_1", "Un", "texte", Location(line=3), 0, 5, section="1 A › 1.1 B", revisions=2,
                revision_authors=["Alice", "Bob"])
    data = e.to_dict()
    assert data["section"] == "1 A › 1.1 B" and data["revisions"] == 2 and data["revision_authors"] == ["Alice", "Bob"]
    back = Element.from_dict("D", data)
    assert (back.section, back.revisions, back.revision_authors) == ("1 A › 1.1 B", 2, ["Alice", "Bob"])
    plain = Element("D", "R_2", "Deux", "texte", Location(line=4), 0, 5).to_dict()
    assert not {"section", "revisions", "revision_authors"} & set(plain)
