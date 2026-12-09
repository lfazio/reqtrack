"""Validation — projet et règles de capture (PTV §3.1, méthode T).

TV_REQTRACK_0010_a, TV_REQTRACK_0030_a, TV_REQTRACK_0040_a, TV_REQTRACK_0050_a,
TV_REQTRACK_0060_a, TV_REQTRACK_0070_a, TV_REQTRACK_0080_a.
"""
from __future__ import annotations

import re
import shutil

import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core.capture import capture, capture_text, rule_errors
from reqtrack.core.model import CheckSpec, DocType, DocumentRef, Link, Project
from reqtrack.core.project_io import load_project, save_project, validate_project
from reqtrack.extractors import extract

from vtools import analyse_file, cli, codes, make_project, write

REQ_TYPE = {
    "role": "exigence",
    "element": {"start": r"^\[R\]\s+(?P<id>[A-Z]+_\d{3})\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "item_pattern": r"[A-Z]+_\d{3}",
                    "kind": "couvre"}],
    "attributes": [{"name": "prio", "pattern": r"^\[P\]\s*(?P<value>\w+)"}],
}
TEST_TYPE = {
    "role": "test",
    "element": {"start": r"^\[T\]\s+(?P<id>T_\d{3})\s*:\s*(?P<title>.+?)\s*$"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$", "kind": "vérifie"}],
}


def _dt(name: str, data: dict) -> DocType:
    return DocType.from_dict(name, data, f"doc_types.{name}")


# --------------------------------------------------------------------------- TV_0010
def test_TV_REQTRACK_0010_a_project_lifecycle(tmp_path):
    d = tmp_path / "projet"
    write(d / "besoins.md", "[R] BES_001 : Besoin un\n[P] haute\n[R] BES_002 : Besoin deux\n[P] basse\n")
    write(d / "doc" / "spec.md", "[R] SPEC_001 : Spéc un\n[S] BES_001\n[P] haute\n[R] SPEC_002 : Spéc deux\n"
                                 "[S] BES_002\n")
    write(d / "doc" / "tests.md", "[T] T_001 : Essai un\n[S] SPEC_001\n[T] T_002 : Essai deux\n[S] SPEC_002\n")
    # 1. création par l'API et enregistrement
    p = Project(name="Validation", version="1.2", description="Projet créé par l'API", base_dir=d,
                doc_types={"REQ": _dt("REQ", REQ_TYPE), "TEST": _dt("TEST", TEST_TYPE)},
                documents=[DocumentRef("BES", str(d / "besoins.md"), "REQ"),
                           DocumentRef("SPEC", str(d / "doc" / "spec.md"), "REQ"),
                           DocumentRef("TST", str(d / "doc" / "tests.md"), "TEST")],
                links=[Link("SPEC", "BES", "couvre"), Link("TST", "SPEC", "vérifie")],
                checks=[CheckSpec("attribute_required", "warning", ["SPEC"], {"attribute": "prio"})],
                reports=[{"name": "perso", "title": "Couverture", "sections": [{"kind": "coverage"}]}])
    saved = save_project(p, d / "validation.rqtk.yaml")
    # 2. relecture du YAML et rechargement
    data = yaml_load(read_text(saved))
    assert {"schema_version", "project", "settings", "doc_types", "documents", "links", "checks",
            "reports"} <= set(data)
    assert [doc["path"] for doc in data["documents"]] == ["besoins.md", "doc/spec.md", "doc/tests.md"]
    reloaded = load_project(saved)

    def state(project):
        return (project.name, project.version, project.description, project.doc_types,
                [(x.alias, x.path, x.type) for x in project.documents], project.links, project.checks,
                project.reports)
    assert state(reloaded) == state(load_project(save_project(reloaded, d / "copie.rqtk.yaml")))
    assert reloaded.doc_types == p.doc_types and reloaded.links == p.links and reloaded.checks == p.checks
    r = analyse_file(saved)
    assert len(r.graph.elements()) == 6 and r.coverage["SPEC>BES"].ratio == 1.0
    assert codes(r, "attribute_required") == [("attribute_required", "SPEC", "SPEC_002", "warning")]
    # 3. déplacement du répertoire complet : les chemins relatifs suivent
    moved = tmp_path / "ailleurs" / "projet"
    shutil.move(str(d), str(moved))
    after = load_project(moved / "validation.rqtk.yaml")
    assert state(after)[:4] == state(reloaded)[:4]
    assert all(after.resolve_path(x).is_file() and moved in after.resolve_path(x).parents for x in after.documents)
    assert len(analyse_file(moved / "validation.rqtk.yaml").graph.elements()) == 6


@pytest.mark.parametrize("mutation, key_path", [
    (lambda y: y.replace("alias: TST,", "alias: SPEC,"), "documents[2].alias"),                 # alias dupliqué
    (lambda y: y.replace("type: TEST}", "type: INCONNU}"), "documents[2].type"),                # type inconnu
    (lambda y: y.replace("upstream: BES", "upstream: ABSENT"), "links[0].upstream"),            # alias inexistant
    (lambda y: y.replace(r"(?P<title>", r"((?P<title>"), "doc_types.REQ.element.start"),        # expression invalide
    (lambda y: y.replace(r"(?P<id>T_", r"(?P<ident>T_"), "doc_types.TEST.element.start"),       # groupe id absent
])
def test_TV_REQTRACK_0010_a_project_errors_key_path(tmp_path, mutation, key_path):
    good = make_project(tmp_path / "ok", PROJECT_YAML, besoins__md="[R] BES_001 : B\n",
                        spec__md="[R] SPEC_001 : S\n[S] BES_001\n", tests__md="[T] T_001 : T\n[S] SPEC_001\n")
    assert validate_project(load_project(good)) == []
    bad = make_project(tmp_path / "ko", mutation(PROJECT_YAML))
    issues = validate_project(load_project(bad))
    assert key_path in {i.key_path for i in issues}, issues
    code, _, err = cli("analyse", bad)                          # l'utilisateur voit le chemin de clé
    assert code == 2 and key_path in err


PROJECT_YAML = r"""
schema_version: 1
project: {name: Erreurs, version: '1.0'}
doc_types:
  REQ:
    role: exigence
    element: {start: '^\[R\]\s+(?P<id>[A-Z]+_\d{3})\s*:\s*(?P<title>.+?)\s*$'}
    references:
      - {name: source, pattern: '^\[S\]\s*(?P<refs>.+)$', kind: couvre}
  TEST:
    role: test
    element: {start: '^\[T\]\s+(?P<id>T_\d{3})\s*:\s*(?P<title>.+?)\s*$'}
    references:
      - {name: source, pattern: '^\[S\]\s*(?P<refs>.+)$', kind: vérifie}
documents:
  - {alias: BES, path: besoins.md, type: REQ}
  - {alias: SPEC, path: spec.md, type: REQ}
  - {alias: TST, path: tests.md, type: TEST}
links:
  - {downstream: SPEC, upstream: BES, kind: couvre}
  - {downstream: TST, upstream: SPEC, kind: vérifie}
"""


# --------------------------------------------------------------------------- TV_0030
THREE = """
# Exigences

[R] REQ_001 : Première exigence
Le système doit faire A.

[R] REQ_002 : Deuxième exigence
Le système doit faire B.

Paragraphe libre de commentaire.

[R] REQ_003 : Troisième exigence
Le système doit faire C.
"""


def test_TV_REQTRACK_0030_a_element_start_and_end(tmp_path):
    def run(element):
        d = tmp_path / str(len(list(tmp_path.iterdir())))
        dt = {"role": "exigence", "element": element}
        yaml = ("schema_version: 1\nproject: {name: P}\ndoc_types:\n  R: " + repr_yaml(dt)
                + "\ndocuments:\n  - {alias: D, path: d.md, type: R}\n")
        return analyse_file(make_project(d, yaml, d__md=THREE)).graph.elements("D")

    start = r"^\[R\]\s+(?P<id>REQ_\d{3})\s*:\s*(?P<title>.+?)\s*$"
    # 1. sans règle de fin : le paragraphe libre appartient à l'élément qui précède
    elements = run({"start": start})
    assert [(e.id, e.title) for e in elements] == [("REQ_001", "Première exigence"),
                                                   ("REQ_002", "Deuxième exigence"),
                                                   ("REQ_003", "Troisième exigence")]
    assert "Paragraphe libre" in elements[1].text
    # 2. avec une règle de fin correspondant au paragraphe libre : il est exclu
    elements = run({"start": start, "end": r"^(?=Paragraphe libre)"})
    assert "Paragraphe libre" not in elements[1].text and elements[1].text.endswith("faire B.")
    assert all("Paragraphe libre" not in e.text for e in elements)
    # 3. sans groupe title : titres vides
    elements = run({"start": r"^\[R\]\s+(?P<id>REQ_\d{3})"})
    assert [e.id for e in elements] == ["REQ_001", "REQ_002", "REQ_003"] and {e.title for e in elements} == {""}


def repr_yaml(data) -> str:
    """Représentation YAML en flux (une ligne) d'un dictionnaire."""
    import json
    return json.dumps(data, ensure_ascii=False)


# --------------------------------------------------------------------------- TV_0040
REFS = """
[R] B_001 : Liste séparée
[Source] A_001, A_002; A_003, A_001
[Vérifie] T_009
[R] B_002 : Mention en ligne de début (voir A_002)
[Source] A_003
"""


def test_TV_REQTRACK_0040_a_reference_rules():
    base = {"role": "exigence", "element": {"start": r"^\[R\]\s+(?P<id>B_\d{3})\s*:\s*(?P<title>.+?)\s*$"}}
    # 1. règle refs avec expression d'élément de liste, puis sans
    with_item = dict(base, references=[
        {"name": "source", "pattern": r"^\[Source\]\s*(?P<refs>.+)$", "item_pattern": r"A_\d{3}", "kind": "couvre"},
        {"name": "verif", "pattern": r"^\[Vérifie\]\s*(?P<refs>.+)$", "kind": "vérifie"}])
    e1, e2 = capture_text(REFS, _dt("B", with_item), "B")
    assert [r.target for r in e1.references] == ["A_001", "A_002", "A_003", "T_009"]   # ordre, sans doublon
    assert [(r.rule, r.kind) for r in e1.references] == [("source", "couvre")] * 3 + [("verif", "vérifie")]
    without_item = dict(base, references=[{"name": "source", "pattern": r"^\[Source\]\s*(?P<refs>.+)$"}])
    e1, _ = capture_text(REFS, _dt("B", without_item), "B")
    assert [r.target for r in e1.references] == ["A_001", "A_002", "A_003"]
    # 2. règle ref appliquée à la ligne de début
    inline = dict(base, references=[{"name": "mention", "pattern": r"^\[R\].*\(voir (?P<ref>A_\d{3})\)",
                                     "kind": "couvre"}])
    e1, e2 = capture_text(REFS, _dt("B", inline), "B")
    assert e1.references == [] and [(r.target, r.rule) for r in e2.references] == [("A_002", "mention")]


# --------------------------------------------------------------------------- TV_0050
ATTRS = """
[R] B_001 : Attributs
Priorité : HAUTE
Étiquette : interface
Étiquette : sécurité
Composants : ihm, cli; noyau
Note : première ligne
suite de la note.
[R] B_002 : Sans attribut
"""


def test_TV_REQTRACK_0050_a_attributes_and_flags():
    def capture_with(attributes):
        dt = _dt("B", {"element": {"start": r"^\[R\]\s+(?P<id>B_\d{3})\s*:\s*(?P<title>.+?)\s*$"},
                       "attributes": attributes})
        return capture_text(ATTRS, dt, "B")

    # 1. attribut simple, multiple et découpé
    e1, e2 = capture_with([
        {"name": "prio", "pattern": r"^Priorité\s*:\s*(?P<value>\w+)"},
        {"name": "tags", "pattern": r"^Étiquette\s*:\s*(?P<value>.+)$", "multiple": True},
        {"name": "composants", "pattern": r"^Composants\s*:\s*(?P<value>.+)$", "split": r"[,;]\s*"}])
    assert e1.attributes == {"prio": ["HAUTE"], "tags": ["interface", "sécurité"],
                             "composants": ["ihm", "cli", "noyau"]}
    assert e2.attributes.get("prio", []) == [] and e2.attr("prio") == ""
    # 2. options : MULTILINE par défaut, puis IGNORECASE, DOTALL, VERBOSE, ASCII et aucune option
    (e1, _) = capture_with([{"name": "p", "pattern": r"^priorité\s*:\s*(?P<value>\w+)"}])
    assert e1.attr("p") == ""                                                   # casse respectée
    (e1, _) = capture_with([{"name": "p", "pattern": r"^priorité\s*:\s*(?P<value>\w+)", "flags": ["MULTILINE", "IGNORECASE"]}])
    assert e1.attr("p") == "HAUTE"
    (e1, _) = capture_with([{"name": "note", "pattern": r"^Note\s*:\s*(?P<value>.+?note\.)", "flags": ["MULTILINE", "DOTALL"]}])
    assert e1.attr("note") == "première ligne\nsuite de la note."
    (e1, _) = capture_with([{"name": "p", "pattern": r"""^Priorité \s* : \s*  # libellé
                                                                    (?P<value> \w+ )     # valeur""", "flags": ["MULTILINE", "VERBOSE"]}])
    assert e1.attr("p") == "HAUTE"
    (e1, _) = capture_with([{"name": "t", "pattern": r"^Étiquette\s*:\s*(?P<value>\w+)", "flags": ["MULTILINE", "ASCII"]}])
    assert e1.attr("t") == "interface"                                          # \w ASCII : « sé » exclu
    (e1, _) = capture_with([{"name": "t", "pattern": r"^Étiquette\s*:\s*(?P<value>\w+)$", "flags": ["MULTILINE", "ASCII"], "multiple": True}])
    assert e1.attributes["t"] == ["interface"]
    (e1, _) = capture_with([{"name": "p", "pattern": r"^Priorité\s*:\s*(?P<value>\w+)", "flags": []}])
    assert e1.attr("p") == ""                                       # sans MULTILINE, ^ = début du corps seul


# --------------------------------------------------------------------------- TV_0060
def test_TV_REQTRACK_0060_a_ignored_lines_on_pdf(make_pdf):
    header, pages = "SOCIÉTÉ — Spécification — Confidentiel", [
        ["[R] B_001 : Première", "Texte de la première exigence."],
        ["[R] B_002 : À cheval", "Début du texte de l'exigence à cheval"],
        ["qui se poursuit sur la page suivante.", "[R] B_003 : Dernière", "Texte final."]]
    pdf = make_pdf("spec.pdf", pages, header=header, footer=True)
    source = extract(pdf, {}, "pdf")
    base = {"element": {"start": r"^\[R\]\s+(?P<id>B_\d{3})\s*:\s*(?P<title>.+?)\s*$"}}
    straddling = [e for e in capture(source, "S", _dt("S", base)) if e.id == "B_002"][0]
    assert header in straddling.text and re.search(r"Page \d+/\d+", straddling.text)
    ignored = dict(base, ignore_lines=[re.escape(header), r"Page \d+/\d+"])
    elements = capture(source, "S", _dt("S", ignored))
    straddling = [e for e in elements if e.id == "B_002"][0]
    assert straddling.text == ("[R] B_002 : À cheval\nDébut du texte de l'exigence à cheval\n"
                               "qui se poursuit sur la page suivante.")
    assert all(header not in e.text and "Page " not in e.text for e in elements)
    assert straddling.location.page == 2


SCOPED = """
# Sommaire
- B_001 : Première (p. 3)
- B_002 : Seconde (p. 4)

# Exigences
B_001 : Première
Texte un.
B_002 : Seconde
Texte deux.

# Annexe
B_009 : Exemple de format d'identifiant cité en annexe.
"""


def test_TV_REQTRACK_0060_a_analysis_scope():
    base = {"element": {"start": r"^(?:- )?(?P<id>B_\d{3})\s*:\s*(?P<title>.+?)\s*$"}}
    unscoped = capture_text(SCOPED, _dt("S", base), "S")
    assert [e.id for e in unscoped] == ["B_001", "B_002", "B_001", "B_002", "B_009"]
    scoped = capture_text(SCOPED, _dt("S", dict(base, scope_start=r"^# Exigences", scope_end=r"^# Annexe")), "S")
    assert [(e.id, e.text) for e in scoped] == [("B_001", "B_001 : Première\nTexte un."),
                                               ("B_002", "B_002 : Seconde\nTexte deux.")]


# --------------------------------------------------------------------------- TV_0070
def test_TV_REQTRACK_0070_a_rule_validation():
    dt = _dt("MAUVAIS", {
        "element": {"start": r"^\[R\]\s+(?P<ident>\w+)", "end": r"^(fin"},
        "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<cible>.+)$"}],
        "attributes": [{"name": "prio", "pattern": r"^\[P\]\s*(\w+)"}],
        "revision": r"^(?P<base>.+)_(?P<indice>[a-z])$"})
    errors = {(e.rule, e.message) for e in rule_errors(dt)}
    rules = {rule for rule, _ in errors}
    assert {"element.start", "element.end", "references[0] (source)", "attributes[0] (prio)", "revision"} <= rules, errors
    end = next(e for e in rule_errors(dt) if e.rule == "element.end")
    assert end.position == 1 and str(end).endswith("(position 1)")         # parenthèse ouvrante non fermée and "MAUVAIS.element.end" in str(end)
    assert any("id" in m for r, m in errors if r == "element.start")
    assert any("ref" in m for r, m in errors if r == "references[0] (source)")
    assert any("value" in m for r, m in errors if r == "attributes[0] (prio)")
    assert any("rev" in m for r, m in errors if r == "revision")


# --------------------------------------------------------------------------- TV_0080
def test_TV_REQTRACK_0080_a_revisions_and_obsolete_references(tmp_path):
    yaml = r"""
schema_version: 1
project: {name: Révisions}
doc_types:
  UP:
    element: {start: '^\[R\]\s+(?P<id>X_\d{4}_[a-z])'}
    revision: '^(?P<base>.+)_(?P<rev>[a-z])$'
  DOWN:
    element: {start: '^\[R\]\s+(?P<id>Y_\d{4}_[a-z])'}
    references: [{name: source, pattern: '^\[S\]\s*(?P<refs>.+)$', kind: couvre}]
documents:
  - {alias: AMONT, path: amont.md, type: UP}
  - {alias: AVAL, path: aval.md, type: DOWN}
links: [{downstream: AVAL, upstream: AMONT, kind: couvre}]
"""
    docs = {"amont__md": "[R] X_0001_b\n", "aval__md": "[R] Y_0001_a\n[S] X_0001_a\n[R] Y_0002_a\n[S] X_0001_b\n"}
    r = analyse_file(make_project(tmp_path / "avec", yaml, **docs))
    obsolete = [i for i in r.issues if i.code == "obsolete_reference"]
    assert [(i.element, i.severity) for i in obsolete] == [("Y_0001_a", "warning")]
    assert "X_0001_a" in obsolete[0].message and "X_0001_b" in obsolete[0].message
    ref = r.graph.element(("AVAL", "Y_0001_a")).references[0]
    assert (ref.status, ref.current) == ("obsolete", "X_0001_b")
    assert r.coverage["AVAL>AMONT"].ratio == 1.0
    r = analyse_file(make_project(tmp_path / "sans", yaml.replace("    revision: '^(?P<base>.+)_(?P<rev>[a-z])$'\n", ""),
                                  **docs))
    assert codes(r, "obsolete_reference") == []
    assert [i.element for i in r.issues if i.code == "unknown_reference"] == ["Y_0001_a"]
