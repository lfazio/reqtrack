"""TU_REQTRACK_0070_a, TU_REQTRACK_0080_a, TU_REQTRACK_0090_a."""
import re
from pathlib import Path

import pytest

from reqtrack import extractors
from reqtrack.core.capture import compile_doc_type, rule_errors
from reqtrack.core.model import (AttributeRule, DerivedRule, DocType, DocumentRef, Element,
                                 ElementRule, Link, Location, Project, Reference, ReferenceRule,
                                 RegexSpec, TextBuilder)
from reqtrack.errors import ExtractionError, ProjectError, RuleError


# --------------------------------------------------------------------------- TU_0070
def test_TU_REQTRACK_0070_a_text_builder_locate():
    b = TextBuilder()
    b.add("ligne un", Location(line=1))
    b.add("deux", Location(page=2, line=1))
    b.add("trois", Location(line=3))
    src = b.build()
    assert src.text == "ligne un\ndeux\ntrois\n"
    assert src.locate(0).line == 1
    assert src.locate(8).line == 1            # saut de ligne du premier segment
    assert src.locate(9) == Location(page=2, line=1)
    assert src.locate(len(src.text) - 1).line == 3
    assert Location(page=2, line=4, style="Normal").label() == "p. 2, l. 4, [Normal]"


def test_TU_REQTRACK_0070_a_extractor_registry(tmp_path):
    fake = tmp_path / "doc.fake"
    fake.write_text("x", encoding="utf-8")
    calls = []

    def extractor(path, options):
        calls.append((path, options))
        b = TextBuilder()
        b.add("contenu", Location(line=1))
        return b.build()

    extractors.register_extractor("fake", [".FAKE"], extractor)
    assert extractors.get_extractor(fake) is extractor
    assert extractors.get_extractor(tmp_path / "autre.txt", name="fake") is extractor
    assert extractors.extract(fake, {"a": 1}).text == "contenu\n"
    assert calls[-1][1] == {"a": 1}
    unknown = tmp_path / "doc.inconnue"
    unknown.write_text("x", encoding="utf-8")
    with pytest.raises(ExtractionError, match="aucun extracteur"):
        extractors.extract(unknown)
    with pytest.raises(ExtractionError, match="introuvable"):
        extractors.extract(tmp_path / "absent.md")
    with pytest.raises(ExtractionError, match="inconnu"):
        extractors.get_extractor(fake, name="nexistepas")


def test_TU_REQTRACK_0070_a_extractor_failure_wrapped(tmp_path):
    bad = tmp_path / "casse.docx"
    bad.write_bytes(b"ceci n'est pas un docx")
    with pytest.raises(ExtractionError, match="lecture impossible"):
        extractors.extract(bad)


# --------------------------------------------------------------------------- TU_0080
def full_doc_type() -> DocType:
    return DocType(
        name="T", role="test",
        element=ElementRule(RegexSpec(r"^\[T\] (?P<id>\S+) : (?P<title>.*)$"), RegexSpec(r"^(?=##)")),
        extractor="text", extractor_options={"style_prefix": True},
        ignore_lines=[RegexSpec(r"Page \d+", [])],
        scope_start=RegexSpec(r"^# Début"), scope_end=RegexSpec(r"^# Fin", ["MULTILINE", "IGNORECASE"]),
        references=[ReferenceRule("src", RegexSpec(r"^\[S\] (?P<refs>.+)$"), r"R\d+", "vérifie")],
        attributes=[AttributeRule("m", RegexSpec(r"^\[M\] (?P<value>.+)$"), True, r"[,\s]+")],
        revision=RegexSpec(r"^(?P<base>.+)_(?P<rev>[a-z])$"),
        verdict_attribute="m", verdict_map={"OK": "PASSED"}, date_attribute="d",
        derived=DerivedRule(RegexSpec(r"^\[S\] Dérivée"), "just"),
    )


def test_TU_REQTRACK_0080_a_doc_type_round_trip():
    dt = full_doc_type()
    data = dt.to_dict()
    assert data["element"]["start"] == r"^\[T\] (?P<id>\S+) : (?P<title>.*)$"   # forme abrégée
    assert data["scope_end"] == {"pattern": "^# Fin", "flags": ["MULTILINE", "IGNORECASE"]}
    assert DocType.from_dict("T", data, "doc_types.T") == dt


def test_TU_REQTRACK_0080_a_flags_combined():
    spec = RegexSpec("a", ["IGNORECASE", "DOTALL", "VERBOSE", "ASCII", "MULTILINE"])
    assert spec.compile().flags & (re.I | re.S | re.X | re.A | re.M) == re.I | re.S | re.X | re.A | re.M
    assert RegexSpec("a").flag_value() == re.MULTILINE
    with pytest.raises(ProjectError, match=r"flags\[0\]"):
        RegexSpec.from_value({"pattern": "a", "flags": ["GLOBAL"]}, "x")


def test_TU_REQTRACK_0080_a_compile_valid_and_invalid():
    compiled = compile_doc_type(full_doc_type())
    assert compiled.start.groupindex.keys() >= {"id", "title"}
    assert len(compiled.references) == 1 and compiled.revision is not None
    bad = DocType("B", ElementRule(RegexSpec(r"^(?P<idx>\w+")),
                  references=[ReferenceRule("r", RegexSpec(r"(?P<cible>\w+)"))],
                  attributes=[AttributeRule("a", RegexSpec(r"(?P<val>\w+)"))],
                  revision=RegexSpec(r"(?P<base>.+)"))
    errs = rule_errors(bad)
    assert [e.rule for e in errs] == ["element.start", "references[0] (r)", "attributes[0] (a)", "revision"]
    assert errs[0].position is not None and errs[0].doc_type == "B"
    assert "rev" in errs[3].message
    with pytest.raises(RuleError):
        compile_doc_type(bad)
    missing_id = DocType("C", ElementRule(RegexSpec(r"^(?P<ident>\w+)")))
    with pytest.raises(RuleError, match="« id »"):
        compile_doc_type(missing_id)


# --------------------------------------------------------------------------- TU_0090
def test_TU_REQTRACK_0090_a_project_helpers(tmp_path):
    p = Project(base_dir=tmp_path,
                documents=[DocumentRef("A", "a.md", "T"), DocumentRef("B", str(tmp_path / "b.md"), "T")],
                links=[Link("B", "A", "couvre"), Link("C", "B", "vérifie")])
    assert p.document("B").path.endswith("b.md") and p.document("Z") is None
    assert p.upstream_links("B") == [Link("B", "A", "couvre")]
    assert p.downstream_links("B") == [Link("C", "B", "vérifie")]
    assert p.resolve_path(p.document("A")) == tmp_path / "a.md"
    assert p.resolve_path(p.document("B")) == tmp_path / "b.md"
    assert p.setting("cache_dir") == ".reqtrack_cache"
    assert Link("B", "A").label == "B>A"


def test_TU_REQTRACK_0090_a_element():
    e = Element("SRS", "SP_1", "Titre", attributes={"j": ["T", "D"]},
                references=[Reference("[S] X", "X", "src", "couvre")], location=Location(line=3))
    assert e.key == ("SRS", "SP_1")
    assert e.attr("j") == "T" and e.attr("absent", "-") == "-"
    assert Element.from_dict("SRS", e.to_dict()) == e
