"""TU_REQTRACK_0530_a : numérotation des titres et page Structure de l'éditeur de type
(SDD_REQTRACK_FR_0590_a, SDD_REQTRACK_FR_0450_a)."""
from __future__ import annotations

import re

import pytest

from reqtrack import extractors
from reqtrack.core import structure
from reqtrack.core.capture import capture_document, rule_errors
from reqtrack.core.model import DocType, ElementRule, Heading, RegexSpec, StructureRule
from reqtrack.errors import ProjectError

START = r"^(?P<id>EX_\d{4})\s*:\s*(?P<title>.+)$"
NUMBERING = r"^(?:Annexe\s+)?(?P<number>[A-Z](?:\.\d+)*|[IVX]+(?:-\d+)*)\.?\s+(?P<title>\S.*)$"
WORD = [("p", "A Généralités", "Heading 1"), ("p", "EX_0001 : Portée générale"),
        ("p", "A.1 Portée", "Heading 2"), ("p", "EX_0002 : Portée détaillée"),
        ("p", "Introduction", "Heading 1"), ("p", "EX_0003 : Sans numéro"),
        ("p", "Annexe B Glossaire", "Heading 1"), ("p", "EX_0004 : Terme")]


def doc_type(**structure_kw) -> DocType:
    rule = StructureRule(**structure_kw) if structure_kw else None
    return DocType("EX", ElementRule(RegexSpec(START)), structure=rule)


# --------------------------------------------------------------------------- 1. découpage et profondeur
def test_TU_REQTRACK_0530_a_split_and_depth():
    custom = re.compile(NUMBERING)
    assert structure.split_heading("1.2  Seuils") == ("1.2", "Seuils")
    assert structure.split_heading("A.2 Essais") is None                     # défaut : nombres seulement
    assert structure.split_heading("A.2 Essais", custom) == ("A.2", "Essais")
    assert structure.split_heading("II-3 Essais", custom) == ("II-3", "Essais")
    assert structure.split_heading("Annexe B Glossaire", custom) == ("B", "Glossaire")
    assert structure.split_heading("Introduction", custom) is None
    no_title = re.compile(r"^Chapitre (?P<number>\d+)\s*:\s*")                # intitulé : texte qui suit
    assert structure.split_heading("Chapitre 4 :  Essais  finaux", no_title) == ("4", "Essais finaux")
    assert structure.number_depth("II-3", ".-") == 2 and structure.number_depth("II-3") == 1
    assert structure.number_depth("A.1.2.") == 3 and structure.number_depth("") == 1
    assert structure.number_depth("1-2.3", "-.") == 3


# --------------------------------------------------------------------------- 2. application aux titres
def test_TU_REQTRACK_0530_a_numbering_applied(make_docx, tmp_path):
    custom = re.compile(NUMBERING)
    text = "== A Généralités\n== II-3 Essais\n== Annexe B Glossaire\n== Divers\n"
    titles = re.compile(r"^== (?P<title>.+)$", re.M)
    found = structure.headings_from_regex(text, titles, custom, ".-")
    assert [(h.level, h.number, h.title) for h in found] == [
        (1, "A", "Généralités"), (2, "II-3", "Essais"), (1, "B", "Glossaire"), (1, "", "Divers")]
    numbered = re.compile(r"^== (?P<number>\S+) (?P<title>.+)$", re.M)    # groupe number : conservé
    assert [h.number for h in structure.headings_from_regex(text, numbered, custom)] == ["A", "II-3", "Annexe"]
    # titres de l'extracteur DOCX : numéro et intitulé découpés de nouveau, niveau du style conservé
    path = make_docx("lettres.docx", WORD)
    source = extractors.extract(path)
    default = capture_document(source, "W", doc_type())
    assert [(h.level, h.number, h.title) for h in default.headings] == [
        (1, "", "A Généralités"), (2, "", "A.1 Portée"), (1, "", "Introduction"), (1, "", "Annexe B Glossaire")]
    result = capture_document(extractors.extract(path), "W", doc_type(numbering=RegexSpec(NUMBERING)))
    assert [(h.level, h.number, h.title) for h in result.headings] == [
        (1, "A", "Généralités"), (2, "A.1", "Portée"), (1, "", "Introduction"), (1, "B", "Glossaire")]
    assert [e.section for e in result.elements] == [
        "A Généralités", "A Généralités › A.1 Portée", "Introduction", "B Glossaire"]
    # Markdown : un titre décimal non reconnu par la numérotation est gardé tel quel
    md = tmp_path / "plan.md"
    md.write_text("# 1 Objet\n\nEX_0001 : Un\n\n## A.1 Détail\n\nEX_0002 : Deux\n", encoding="utf-8")
    renumbered = structure.renumber(extractors.extract(md).headings, custom)
    assert [(h.level, h.number, h.title) for h in renumbered] == [(1, "1", "Objet"), (2, "A.1", "Détail")]
    assert structure.renumber([Heading(0, 3, "", "Annexe C Index")], custom) == [Heading(0, 3, "C", "Index")]


# --------------------------------------------------------------------------- 3. YAML et contrôles
def test_TU_REQTRACK_0530_a_yaml_and_errors():
    rule = StructureRule(RegexSpec(r"^== (?P<title>.+)$"), 3, RegexSpec(NUMBERING), ".-")
    data = rule.to_dict()
    assert set(data) == {"heading", "max_level", "numbering", "level_separators"}
    assert data["level_separators"] == ".-" and StructureRule.from_dict(data, "s") == rule
    assert StructureRule().to_dict() == {} and StructureRule().is_default() and not rule.is_default()
    assert StructureRule(numbering=RegexSpec(NUMBERING)).to_dict() == {"numbering": RegexSpec(NUMBERING).to_dict()}
    with pytest.raises(ProjectError) as exc:
        StructureRule.from_dict({"level_separators": ""}, "doc_types.EX.structure")
    assert exc.value.key_path == "doc_types.EX.structure.level_separators"
    with pytest.raises(ProjectError) as exc:
        StructureRule.from_dict({"max_level": 10}, "s")
    assert exc.value.key_path == "s.max_level"
    errors = rule_errors(doc_type(numbering=RegexSpec(r"^(?P<num>\d+) ")))
    assert [e.rule for e in errors] == ["structure.numbering"]
    assert [e.rule for e in rule_errors(doc_type(level_separators=""))] == ["structure.level_separators"]
    assert rule_errors(doc_type(numbering=RegexSpec(NUMBERING), level_separators=".-")) == []


# --------------------------------------------------------------------------- 4. éditeur de type
def test_TU_REQTRACK_0530_a_editor_structure_page(mini_app, make_docx, pump):
    from reqtrack.i18n import tr
    editor = mini_app.tab("project").type_editor("REQ", modal=False)
    assert editor.structure_rule() is None and editor.build().structure is None     # défaut : rien d'écrit
    assert editor.stop_at_heading.get() is False
    editor.stop_at_heading.set(True)
    editor.numbering_field.set_spec(RegexSpec(r"^(?P<num>\d+)"))
    editor.update()
    assert any(tr("gui.type.numbering") in e for e in editor.errors())               # groupe number exigé
    editor.numbering_field.set_spec(RegexSpec(NUMBERING))
    editor.level_separators.set("")
    assert any(tr("gui.type.level_separators") in e for e in editor.errors())
    editor.level_separators.set(".-")
    editor.max_level.set("2")
    built = editor.build()
    assert built.element.stop_at_heading is True
    assert built.structure == StructureRule(None, 2, RegexSpec(NUMBERING), ".-")
    assert editor.errors() == []
    # essai : plan obtenu, hiérarchisé, avec la numérotation saisie
    editor.regex["start"].set_spec(RegexSpec(START))
    path = make_docx("essai.docx", WORD)
    assert editor.try_document(path) is True
    pump(editor, lambda: editor.trial_worker.finished)
    assert [(h.number, h.title) for h in editor.trial_headings] == [
        ("A", "Généralités"), ("A.1", "Portée"), ("", "Introduction"), ("B", "Glossaire")]
    tree = editor.trial_outline.tree
    roots = tree.get_children("")
    assert [tree.item(i, "text") for i in roots] == ["A Généralités", "Introduction", "B Glossaire"]
    assert [tree.item(i, "text") for i in tree.get_children(roots[0])] == ["A.1 Portée"]
    assert editor.trial_status.cget("text") == tr("gui.type.trial_done", count=4, headings=4)
    editor.cancel()
    # un type qui a déjà une structure la retrouve dans la page Structure
    mini_app.project.doc_types["REQ"].structure = built.structure
    reopened = mini_app.tab("project").type_editor("REQ", modal=False)
    assert reopened.numbering_field.get_spec() == RegexSpec(NUMBERING)
    assert (reopened.level_separators.get(), reopened.max_level.get()) == (".-", "2")
    assert reopened.build().structure == built.structure
    reopened.cancel()
