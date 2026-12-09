"""TU_REQTRACK_0170_a, TU_REQTRACK_0180_a, TU_REQTRACK_0190_a."""
from reqtrack.core.capture import (capture, capture_text, compile_doc_type, preprocess,
                                   split_elements)
from reqtrack.core.model import (AttributeRule, DerivedRule, DocType, ElementRule, Location,
                                 ReferenceRule, RegexSpec, TextBuilder)

START = r"^\[R\]\s+(?P<id>R\d+)\s*(?::\s*(?P<title>.+?))?\s*$"


def dt(**kw):
    return DocType("T", ElementRule(RegexSpec(START), kw.pop("end", None)), **kw)


def source(lines, page=None):
    b = TextBuilder()
    for i, line in enumerate(lines, start=1):
        b.add(line, Location(page=page, line=i))
    return b.build()


# --------------------------------------------------------------------------- TU_0170
def test_TU_REQTRACK_0170_a_ignore_lines_keep_locations():
    src = source(["ACME Confidentiel", "[R] R1 : Un", "Page 1/2", "suite de R1", "ACME Confidentiel"])
    c = compile_doc_type(dt(ignore_lines=[RegexSpec(r"ACME.*"), RegexSpec(r"Page \d+/\d+")]))
    out = preprocess(src, c)
    assert out.text == "[R] R1 : Un\nsuite de R1\n"
    assert out.locate(out.text.index("suite")).line == 4


def test_TU_REQTRACK_0170_a_scope_bounds():
    src = source(["Sommaire R9", "# Exigences", "[R] R1", "texte", "# Annexe", "[R] R2"])
    out = preprocess(src, compile_doc_type(dt(scope_start=RegexSpec(r"^# Exigences$"),
                                               scope_end=RegexSpec(r"^# Annexe"))))
    assert out.text == "\n[R] R1\ntexte\n"
    assert out.locate(out.text.index("[R] R1")).line == 3
    # bornes absentes du texte : sans effet ; fin avant début : ignorée (recherche après le début)
    out2 = preprocess(src, compile_doc_type(dt(scope_start=RegexSpec("^# Introuvable"))))
    assert out2.text == src.text
    out3 = preprocess(src, compile_doc_type(dt(scope_start=RegexSpec(r"^# Annexe"),
                                                scope_end=RegexSpec(r"^# Exigences"))))
    assert out3.text == "\n[R] R2\n"


# --------------------------------------------------------------------------- TU_0180
TEXT = "intro\n[R] R1 : Premier\ncorps 1\n## Titre\nlibre\n[R] R2\ncorps 2\n"


def test_TU_REQTRACK_0180_a_split_until_next_start():
    blocks = split_elements(TEXT, compile_doc_type(dt()))
    assert [b.text for b in blocks] == ["[R] R1 : Premier\ncorps 1\n## Titre\nlibre", "[R] R2\ncorps 2"]
    assert blocks[0].match.group("id") == "R1" and blocks[1].match.group("title") is None


def test_TU_REQTRACK_0180_a_split_with_end_rules():
    exclusive = split_elements(TEXT, compile_doc_type(dt(end=RegexSpec(r"^(?=## )"))))
    assert exclusive[0].text == "[R] R1 : Premier\ncorps 1"
    inclusive = split_elements(TEXT, compile_doc_type(dt(end=RegexSpec(r"^## Titre$"))))
    assert inclusive[0].text == "[R] R1 : Premier\ncorps 1\n## Titre"
    assert inclusive[1].text == "[R] R2\ncorps 2"          # aucune fin : jusqu'à la fin du texte


def test_TU_REQTRACK_0180_a_capture_fields():
    els = capture_text(TEXT, dt(end=RegexSpec(r"^(?=## )")), "DOC")
    assert [(e.doc, e.id, e.title, e.location.line) for e in els] == [("DOC", "R1", "Premier", 2),
                                                                       ("DOC", "R2", "", 6)]
    assert els[0].start == TEXT.index("[R] R1") and els[0].end == els[0].start + len(els[0].text)


# --------------------------------------------------------------------------- TU_0190
def test_TU_REQTRACK_0190_a_references():
    t = dt(references=[
        ReferenceRule("src", RegexSpec(r"^\[S\]\s*(?P<refs>.+)$"), r"B\d+", "couvre"),
        ReferenceRule("libre", RegexSpec(r"^\[L\]\s*(?P<refs>.+)$"), None, "vérifie"),
        ReferenceRule("entete", RegexSpec(r"^\[R\]\s+R\d+\s*:\s*voir (?P<ref>B\d+)"), None, "couvre"),
    ])
    text = "[R] R1 : voir B7\n[S] B1, B2; B1 et texte B3\n[L] X1, X2;; X1\n[L]\n"
    e = capture_text(text, t)[0]
    assert [(r.target, r.rule, r.kind) for r in e.references] == [
        ("B1", "src", "couvre"), ("B2", "src", "couvre"), ("B3", "src", "couvre"),
        ("X1", "libre", "vérifie"), ("X2", "libre", "vérifie"), ("B7", "entete", "couvre")]
    assert e.references[0].raw == "[S] B1, B2; B1 et texte B3"


def test_TU_REQTRACK_0190_a_attributes():
    t = dt(attributes=[
        AttributeRule("simple", RegexSpec(r"^\[A\]\s*(?P<value>.*)$")),
        AttributeRule("multi", RegexSpec(r"^\[M\]\s*(?P<value>.*)$"), multiple=True),
        AttributeRule("liste", RegexSpec(r"^\[J\]\s*(?P<value>.*)$"), split=r"[,\s]+"),
        # [ \t]* et non \s* : \s* franchirait le saut de ligne et capturerait la ligne suivante
        AttributeRule("vide", RegexSpec(r"^\[V\][ \t]*(?P<value>.*)$")),
    ], derived=DerivedRule(RegexSpec(r"^\[S\] Dérivée\s*$"), "simple"))
    text = "[R] R1\n[A] premier \n[A] second\n[M] m1\n[M] m2\n[J] T, D  I\n[V]   \n[S] Dérivée\n"
    e = capture_text(text, t)[0]
    assert e.attributes == {"simple": ["premier"], "multi": ["m1", "m2"], "liste": ["T", "D", "I"]}
    assert e.derived_marker is True
    assert capture_text("[R] R2\n[S] B1\n", t)[0].derived_marker is False


def test_TU_REQTRACK_0190_a_ignorecase_dotall():
    t = dt(attributes=[AttributeRule("desc", RegexSpec(r"\[desc\](?P<value>.*?)\[/desc\]",
                                                        ["IGNORECASE", "DOTALL"]))])
    e = capture_text("[R] R1\n[DESC]sur\ndeux lignes[/Desc]\n", t)[0]
    assert e.attributes["desc"] == ["sur\ndeux lignes"]
