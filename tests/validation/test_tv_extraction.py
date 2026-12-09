"""Validation — extraction des documents (PTV §3.2, méthode T).

TV_REQTRACK_0100_a, TV_REQTRACK_0110_a, TV_REQTRACK_0120_a, TV_REQTRACK_0130_a,
TV_REQTRACK_0140_a, TV_REQTRACK_0150_a.
"""
from __future__ import annotations

import sys
import zipfile

import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core import checks as checks_mod
from reqtrack.core.capture import capture
from reqtrack.core.model import DocType
from reqtrack.core.project_io import load_project, save_project
from reqtrack.extractors import base as ext_base
from reqtrack.extractors import extract
from reqtrack import reports
from reqtrack.reports import builders

from vtools import analyse_file, cli, codes, make_project, write


def _dt(name: str, data: dict) -> DocType:
    return DocType.from_dict(name, data, f"doc_types.{name}")


# --------------------------------------------------------------------------- TV_0100
def test_TV_REQTRACK_0100_a_docx_extraction(make_docx):
    path = make_docx("spec.docx", [
        ("p", "Spécification", "Title"),
        ("p", "1. Généralités", "Heading 1"),
        ("p", "EX_001 : Exigence en titre", "Heading 2"),
        ("p", "Texte de l'exigence un."),
        ("table", [["Identifiant", "Exigence"], ["EX_002 : En tableau", "Texte en cellule."]]),
        ("nested", "Cellule externe", [["EX_003 : Imbriquée", "Texte imbriqué."]]),
        ("p", "EX_004 : Seconde exigence en titre", "Heading 2"),
        ("p", "Fin du document."),
    ], header="En-tête confidentiel", footer="Pied de page 1")
    # 1. sans puis avec en-têtes et pieds de page ; ordre du document, une cellule par ligne
    plain = extract(path, {}, "docx")
    assert plain.text.rstrip("\n").split("\n") == [
        "Spécification", "1. Généralités", "EX_001 : Exigence en titre", "Texte de l'exigence un.",
        "Identifiant", "Exigence", "EX_002 : En tableau", "Texte en cellule.",
        "Cellule externe", "EX_003 : Imbriquée", "Texte imbriqué.", "",     # paragraphe final de la cellule
        "EX_004 : Seconde exigence en titre", "Fin du document."]
    with_hf = extract(path, {"headers_footers": True}, "docx").text.rstrip("\n").split("\n")
    assert with_hf[0] == "En-tête confidentiel" and with_hf[-1] == "Pied de page 1"
    assert "En-tête confidentiel" not in plain.text and "Pied de page" not in plain.text
    # 2. préfixe de style et capture par une règle fondée sur [[Heading 2]]
    source = extract(path, {"style_prefix": True}, "docx")
    dt = _dt("W", {"extractor": "docx", "extractor_options": {"style_prefix": True},
                   "element": {"start": r"^\[\[Heading 2\]\]\s*(?P<id>EX_\d{3})\s*:\s*(?P<title>.+)$",
                               "end": r"^(?=\[\[Heading)"}})
    elements = capture(source, "W", dt)
    assert [(e.id, e.title) for e in elements] == [("EX_001", "Exigence en titre"),
                                                   ("EX_004", "Seconde exigence en titre")]
    first = elements[0]
    assert (first.location.paragraph, first.location.style) == (3, "Heading 2")
    assert "[[Normal]] Texte de l'exigence un." in first.text and "EX_002" in first.text
    assert (elements[1].location.paragraph, elements[1].location.style) == (13, "Heading 2")


# --------------------------------------------------------------------------- TV_0110
def test_TV_REQTRACK_0110_a_pdf_extraction_both_engines(make_pdf):
    pages = [[f"Page {n} ligne {i}" for i in range(1, 4)] for n in range(1, 4)]
    path = make_pdf("trois.pdf", pages)
    results = {}
    for engine in ("pdfplumber", "pypdf"):
        source = extract(path, {"engine": engine}, "pdf")
        lines = [ln for ln in source.text.split("\n") if ln.strip()]
        assert lines == [line for page in pages for line in page], engine
        located = {}
        for line in lines:
            loc = source.locate(source.text.index(line))
            located[line] = (loc.page, loc.line)
        assert located["Page 1 ligne 1"] == (1, 1) and located["Page 2 ligne 3"] == (2, 3)
        assert located["Page 3 ligne 2"] == (3, 2)
        results[engine] = located
    assert results["pdfplumber"] == results["pypdf"]


# --------------------------------------------------------------------------- TV_0120
UNICODE_TYPE = r"""
  ESSAI:
    role: test
    element: {start: '^\[Test\]\s+(?P<id>ÉSSAI_\d{3})\s*:\s*(?P<title>.+?)\s*$'}
    attributes:
      - {name: méthode, pattern: '^\[Méthode\]\s*(?P<value>[IADT])\s*$'}
      - {name: résultat, pattern: '^\[Résultat attendu\]\s*(?P<value>.+?)\s*$'}
"""


def test_TV_REQTRACK_0120_a_markdown_text_unicode(tmp_path):
    d = tmp_path / "unicode"
    md = "[Test] ÉSSAI_001 : Vérifier l'élément « été »\n[Méthode] T\n[Résultat attendu] Œuvre déjà reçue — ½ €\n"
    txt = "[Test] ÉSSAI_002 : Fichier cp1252 — très accentué\n[Méthode] I\n[Résultat attendu] Ça marche à 100 %\n"
    d.mkdir()
    (d / "bom.md").write_bytes("﻿".encode("utf-8") + md.encode("utf-8"))
    (d / "ancien.txt").write_bytes(txt.encode("cp1252"))
    yaml = ("schema_version: 1\nproject: {name: Accentué « ÉÈ »}\ndoc_types:" + UNICODE_TYPE
            + "documents:\n  - {alias: MD, path: bom.md, type: ESSAI}\n  - {alias: TXT, path: ancien.txt, type: ESSAI}\n")
    path = write(d / "unicode.rqtk.yaml", yaml)
    # 1. analyse : texte identique à l'original, lignes exactes, accents préservés
    r = analyse_file(path)
    (e1,), (e2,) = r.graph.elements("MD"), r.graph.elements("TXT")
    assert e1.text == md.rstrip("\n") and e2.text == txt.rstrip("\n")
    assert (e1.title, e1.attr("méthode"), e1.attr("résultat")) == ("Vérifier l'élément « été »", "T",
                                                                    "Œuvre déjà reçue — ½ €")
    assert (e2.title, e2.location.line) == ("Fichier cp1252 — très accentué", 1)
    assert extract(d / "bom.md").text.split("\n")[2] == "[Résultat attendu] Œuvre déjà reçue — ½ €"
    # rapports HTML, DOCX, XLSX et enregistrement du projet : accents préservés
    spec = reports.ReportSpec.from_dict({"name": "accents", "title": "Rapport « accentué »", "sections": [
        {"kind": "elements", "title": "Éléments", "columns": ["doc", "id", "title", "attr:résultat"]}]})
    out = {fmt: reports.generate_report(r, spec, tmp_path / f"rapport.{fmt}") for fmt in ("html", "docx", "xlsx")}
    assert "Œuvre déjà reçue — ½ €" in out["html"].read_text(encoding="utf-8")
    with zipfile.ZipFile(out["docx"]) as z:
        assert "Fichier cp1252 — très accentué" in z.read("word/document.xml").decode("utf-8")
    import openpyxl
    sheet = openpyxl.load_workbook(out["xlsx"]).worksheets[1]
    assert "Ça marche à 100 %" in [c.value for row in sheet.iter_rows() for c in row]
    saved = save_project(load_project(path), tmp_path / "copie.rqtk.yaml")
    data = yaml_load(read_text(saved))
    assert data["project"]["name"] == "Accentué « ÉÈ »" and "méthode" in str(data["doc_types"])
    assert "Accentué « ÉÈ »" in saved.read_text(encoding="utf-8")        # UTF-8 lisible, non échappé


# --------------------------------------------------------------------------- TV_0130
JUNIT_SUITES = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="unitaires">
    <testcase classname="t.a" name="test_ok" time="0.5">
      <properties><property name="test_id" value="TC_01"/></properties>
    </testcase>
    <testcase classname="t.a" name="test_ko" time="0.25"><failure message="valeur fausse">trace</failure></testcase>
  </testsuite>
  <testsuite name="integration">
    <testcase classname="t.b" name="test_err" time="1"><error message="exception levée"/></testcase>
    <testcase classname="t.b" name="test_skip" time="0"><skipped message="hors périmètre"/></testcase>
  </testsuite>
</testsuites>
"""
JUNIT_SUITE = """<?xml version="1.0"?>
<testsuite name="seule"><testcase classname="t.c" name="test_seul" time="2"/></testsuite>
"""


def test_TV_REQTRACK_0130_a_junit_extraction(tmp_path):
    a = write(tmp_path / "suites.xml", JUNIT_SUITES)
    b = write(tmp_path / "suite.xml", JUNIT_SUITE)
    dt = _dt("J", {"role": "résultat", "extractor": "junit",
                   "element": {"start": r"^\[testcase\]\s+(?P<id>\S+)"},
                   "attributes": [{"name": "verdict", "pattern": r"^\[verdict\]\s*(?P<value>\w+)"},
                                  {"name": "time", "pattern": r"^\[time\]\s*(?P<value>\S+)"},
                                  {"name": "message", "pattern": r"^\[message\]\s*(?P<value>.+?)\s*$"},
                                  {"name": "test_id", "pattern": r"^\[property\]\s*test_id\s*=\s*(?P<value>\S+)"}]})
    elements = capture(extract(a), "J", dt)
    assert [(e.id, e.attr("verdict"), e.attr("time"), e.attr("message"), e.attr("test_id")) for e in elements] == [
        ("t.a::test_ok", "passed", "0.5", "", "TC_01"),
        ("t.a::test_ko", "failed", "0.25", "valeur fausse", ""),
        ("t.b::test_err", "error", "1", "exception levée", ""),
        ("t.b::test_skip", "skipped", "0", "hors périmètre", "")]
    assert [e.location.line for e in elements] == [1, 2, 3, 4]
    block = elements[0].text.split("\n")
    assert block[0] == "[testcase] t.a::test_ok" and "[property] test_id = TC_01" in block
    assert extract(a).text.split("\n")[0] == "[testsuite] unitaires"
    (single,) = capture(extract(b), "J", dt)
    assert (single.id, single.attr("verdict"), single.attr("time")) == ("t.c::test_seul", "passed", "2")


# --------------------------------------------------------------------------- TV_0140
PLUGIN = '''
"""Extension de validation : extracteur .foo, format de rapport, section et vérification."""
from pathlib import Path
from reqtrack.core.checks import ParamSpec, issue_for, register_check
from reqtrack.core.model import Location, TextBuilder
from reqtrack.extractors import register_extractor
from reqtrack.reports import register_renderer
from reqtrack.reports.builders import register_section
from reqtrack.reports.model import Section, Table


def extract_foo(path, options):
    builder = TextBuilder()
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        ident, _, title = line.partition("|")
        builder.add(f"[R] {ident.strip()} : {title.strip()}", Location(line=n))
    return builder.build()


def render_csv(data, path):
    lines = [data.header["title"]]
    for section in data.sections:
        lines.append(section.title)
        for table in section.tables:
            lines += [";".join(table.headers)] + [";".join(row) for row in table.rows]
    Path(path).write_text("\\n".join(lines) + "\\n", encoding="utf-8")
    return Path(path)


def build_counts(ctx, sec, options):
    rows = [[alias, str(len(ctx.graph.elements(alias)))] for alias in ctx.graph.doc_order]
    return Section(sec.title or "Décompte", sec.kind, [], [Table(["document", "éléments"], rows)])


def check_short_title(ctx, spec):
    for e in ctx.scope(spec):
        if len(e.title) < int(spec.params.get("min", 5)):
            yield issue_for(e, spec.severity, "short_title", f"titre trop court : {e.title}", spec.name)


register_extractor("foo", [".foo"], extract_foo)
register_renderer("csv", render_csv, (".csv",))
register_section("decompte", build_counts, description="Décompte des éléments par document")
register_check("short_title", check_short_title, [ParamSpec("min", "str", False)], "Titre trop court")
'''


@pytest.fixture
def registries():
    """Sauvegarde et restaure les registres d'extension (l'extension ne pollue pas les autres essais)."""
    saved = [(reg, dict(reg)) for reg in (ext_base._BY_NAME, ext_base._BY_EXT, reports.RENDERERS,
                                           reports.EXTENSIONS, builders.SECTION_BUILDERS, checks_mod.CHECKS)]
    yield
    for reg, content in saved:
        reg.clear()
        reg.update(content)
    sys.modules.pop("extension_validation_tv0140", None)


def test_TV_REQTRACK_0140_a_extension_points(tmp_path, registries):
    d = tmp_path / "ext"
    write(d / "extension_validation_tv0140.py", PLUGIN)
    write(d / "exigences.foo", "FOO_001 | Titre suffisant\nFOO_002 | Court\n")
    write(d / "notes.inconnue", "[R] TXT_001 : Lu par l'extracteur texte forcé\n")
    yaml = r"""
schema_version: 1
project: {name: Extensions}
plugins: [extension_validation_tv0140]
doc_types:
  FOO:
    element: {start: '^\[R\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+)$'}
  NOTES:
    extractor: text
    element: {start: '^\[R\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+)$'}
documents:
  - {alias: FOO, path: exigences.foo, type: FOO}
  - {alias: NOTES, path: notes.inconnue, type: NOTES}
checks:
  - {name: Titres, kind: short_title, severity: warning, documents: [FOO], params: {min: '6'}}
reports:
  - name: decompte
    title: Décompte par extension
    format: csv
    sections: [{kind: decompte, title: Éléments par document}, {kind: coverage}]
"""
    path = write(d / "ext.rqtk.yaml", yaml)
    # 1. extension déclarée dans plugins : extracteur .foo, vérification, section et format de rapport
    r = analyse_file(path)
    assert [e.id for e in r.graph.elements("FOO")] == ["FOO_001", "FOO_002"]
    assert codes(r, "short_title") == [("short_title", "FOO", "FOO_002", "warning")]
    # 2. l'option d'extracteur du type prévaut sur l'extension de fichier (inconnue ici)
    assert [e.title for e in r.graph.elements("NOTES")] == ["Lu par l'extracteur texte forcé"]
    out = tmp_path / "decompte.csv"
    code, _, err = cli("report", path, "--name", "decompte", "-o", out)
    assert code == 0, err
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[:5] == ["Décompte par extension", "Éléments par document", "document;éléments", "FOO;2", "NOTES;1"]
    # sans extracteur forcé, l'extension inconnue est refusée explicitement
    broken = write(d / "sans_option.rqtk.yaml", yaml.replace("    extractor: text\n", ""))
    r = analyse_file(broken)
    assert "NOTES" in r.doc_errors and codes(r, "document_error") == [("document_error", "NOTES", "", "error")]


# --------------------------------------------------------------------------- TV_0150
def test_TV_REQTRACK_0150_a_robustness(tmp_path):
    d = tmp_path / "robuste"
    write(d / "valide.md", "[R] A_001 : Valide\n")
    write(d / "casse.md", "[R] C_001 : Document dont la vérification échoue\n")
    (d / "corrompu.docx").write_bytes(b"PK\x03\x04 ceci n'est pas un DOCX")
    yaml = r"""
schema_version: 1
project: {name: Robustesse}
doc_types:
  MD: {element: {start: '^\[R\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+)$'}}
  WORD: {extractor: docx, element: {start: '^\[R\]\s+(?P<id>\S+)'}}
documents:
  - {alias: VALIDE, path: valide.md, type: MD}
  - {alias: ABSENT, path: absent.md, type: MD}
  - {alias: CORROMPU, path: corrompu.docx, type: WORD}
  - {alias: CASSE, path: casse.md, type: MD}
checks:
  - {name: Motif défaillant, kind: attribute_pattern, severity: warning, documents: [CASSE],
     params: {attribute: titre, pattern: '('}}
"""
    r = analyse_file(write(d / "robuste.rqtk.yaml", yaml))
    assert [e.id for e in r.graph.elements("VALIDE")] == ["A_001"]
    errors = {i.doc or i.check: i for i in r.issues if i.severity == "error"}
    assert set(errors) == {"ABSENT", "CORROMPU", "Motif défaillant"}, errors
    assert errors["ABSENT"].code == "document_error" and "absent.md" in errors["ABSENT"].message
    assert errors["CORROMPU"].code == "document_error" and "corrompu.docx" in errors["CORROMPU"].message
    failure = errors["Motif défaillant"]
    assert failure.code == "check_failure" and "Motif défaillant" in failure.message
    code, out, err = cli("analyse", d / "robuste.rqtk.yaml")
    assert code == 1 and out.count("[error]") == 3                  # l'analyse se termine, anomalies listées
