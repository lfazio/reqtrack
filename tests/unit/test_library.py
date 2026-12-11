"""TU_REQTRACK_0480_a : types génériques, bibliothèques et vérifications génériques."""
import textwrap

import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core import library as libs
from reqtrack.core import project_io as pio
from reqtrack.core.analysis import analyse
from reqtrack.core.cache import CaptureCache
from reqtrack.core.capture import capture, capture_text, rule_errors
from reqtrack.core.checks import CHECKS
from reqtrack.core.model import CheckSpec, DocType, DocumentRef, ElementRule, RegexSpec, TypeParam
from reqtrack.errors import ProjectError
from reqtrack.extractors import extract
from reqtrack.i18n import tr

LIB_EQUIPE = r"""
schema_version: 1
library: {name: Equipe, version: '2', description: Types de l'équipe}
doc_types:
  BALISE:
    params:
      prefixe: {description: Préfixe des identifiants}
      balise: {default: R}
    element:
      start: '^\[{{balise}}\]\s+(?P<id>{{prefixe}}\d+)\s*:\s*(?P<title>.+)$'
    references:
      - {name: source, pattern: '^\[S\]\s*(?P<refs>.+)$', item_pattern: 'B\d+', kind: couvre}
    attributes:
      - {name: prio, pattern: '^\[P\]\s*(?P<value>\w+)'}
  COMMUN:
    element: {start: '^(?P<id>C\d+)'}
checks:
  PRIO:
    description: Priorité présente
    kind: attribute_required
    severity: warning
    params: {attribute: prio}
"""

LIB_AUTRE = r"""
library: {name: Autre}
doc_types:
  COMMUN:
    role: test
    element: {start: '^(?P<id>K\d+)'}
checks:
  PRIO:
    kind: attribute_required
    params: {attribute: autre}
"""


def write(path, text):
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return path


def project_with(tmp_path, libraries=(), documents=(), checks=(), doc_types=None):
    data = {"schema_version": 1, "project": {"name": "P", "version": "1"},
            "libraries": list(libraries), "doc_types": doc_types or {}, "documents": list(documents),
            "links": [], "checks": list(checks)}
    project = pio.project_from_dict(data, tmp_path)
    libs.load_libraries(project)
    return project


# --------------------------------------------------------------------------- 1. persistance
def test_TU_REQTRACK_0480_a_yaml_round_trip(tmp_path):
    write(tmp_path / "equipe.yaml", LIB_EQUIPE)
    text = r"""
    schema_version: 1
    project: {name: P, version: '1', description: ''}
    doc_types:
      LOCAL:
        params:
          motif: {description: Motif, default: 'L\d+'}
        element: {start: '^(?P<id>{{motif}})'}
    documents:
      - {alias: A, path: a.md, type: BALISE, params: {prefixe: A_}}
      - {alias: B, path: b.md, type: LOCAL}
    links: []
    checks:
      - {use: PRIO, documents: [A]}
      - {use: PRIO, name: Priorité de B, severity: info, documents: [B], params: {attribute: p}}
    libraries: [equipe.yaml]
    """
    path = write(tmp_path / "p.rqtk.yaml", text)
    project = pio.load_project(path)
    assert project.libraries == ["equipe.yaml"] and project.loaded_libraries[0].label == "Equipe"
    assert project.doc_types["LOCAL"].params == {"motif": TypeParam("motif", "Motif", r"L\d+")}
    assert project.documents[0].params == {"prefixe": "A_"} and project.documents[1].params == {}
    assert project.checks[0] == CheckSpec("", "", ["A"], {}, "", "PRIO")
    data = pio.project_to_dict(project)
    assert data["libraries"] == ["equipe.yaml"]
    assert data["documents"][0]["params"] == {"prefixe": "A_"} and "params" not in data["documents"][1]
    assert data["checks"][0] == {"use": "PRIO", "documents": ["A"], "params": {}}
    assert data["checks"][1]["severity"] == "info" and "kind" not in data["checks"][1]
    assert data["doc_types"]["LOCAL"]["params"] == {"motif": {"description": "Motif", "default": r"L\d+"}}
    # enregistré ailleurs : le chemin de la bibliothèque est réécrit comme celui des documents
    (tmp_path / "sous").mkdir()
    pio.save_project(project, tmp_path / "sous" / "p.rqtk.yaml")
    moved = pio.load_project(tmp_path / "sous" / "p.rqtk.yaml")
    assert moved.libraries == [str((tmp_path / "equipe.yaml").resolve())] and moved.library_errors == {}
    pio.save_project(moved, tmp_path / "p2.rqtk.yaml")
    assert yaml_load(read_text(tmp_path / "p2.rqtk.yaml"))["libraries"] == ["equipe.yaml"]
    # un projet sans ces clés n'en reçoit aucune
    plain = project_with(tmp_path, doc_types={"T": {"element": {"start": "^(?P<id>X)"}}},
                         documents=[{"alias": "X", "path": "x.md", "type": "T"}],
                         checks=[{"kind": "attribute_required", "params": {"attribute": "a"}}])
    data = pio.project_to_dict(plain)
    assert "libraries" not in data and "params" not in data["documents"][0]
    assert "params" not in data["doc_types"]["T"] and "use" not in data["checks"][0]
    assert TypeParam.from_dict("p", None, "") == TypeParam("p") and TypeParam("p").required
    assert TypeParam.from_dict("p", "Texte", "") == TypeParam("p", "Texte")


# --------------------------------------------------------------------------- 2. instanciation
def test_TU_REQTRACK_0480_a_instantiate():
    dt = DocType("G", ElementRule(RegexSpec(r"^\[{{balise}}\]\s+(?P<id>{{id}})"), RegexSpec("{{ fin }}")),
                 params={"balise": TypeParam("balise", default="R"), "id": TypeParam("id"),
                         "fin": TypeParam("fin", default="^$")},
                 verdict_map={"{{balise}}": "PASSED"})
    assert libs.type_placeholders(dt) == {"balise", "id", "fin"} and libs.undeclared_params(dt) == []
    concrete = libs.instantiate(dt, {"id": r"REQ_\d+"}, "documents[0]")
    assert concrete.element.start.pattern == r"^\[R\]\s+(?P<id>REQ_\d+)" and concrete.element.end.pattern == "^$"
    assert concrete.params == {} and concrete.verdict_map == {"R": "PASSED"}
    assert dt.element.start.pattern.startswith(r"^\[{{balise}}")        # le type générique est intact
    assert libs.instantiate(dt, {"id": "X", "balise": "E"}).element.start.pattern == r"^\[E\]\s+(?P<id>X)"
    with pytest.raises(ProjectError) as err:
        libs.instantiate(dt, {}, "documents[3]")
    assert err.value.key_path == "documents[3].params.id" and err.value.message == tr(
        "val.param_missing", param="id", type="G")
    with pytest.raises(ProjectError) as err:
        libs.instantiate(dt, {"id": "X", "autre": "Y"}, "documents[3]")
    assert err.value.key_path == "documents[3].params.autre"
    undeclared = DocType("U", ElementRule(RegexSpec(r"^(?P<id>{{a}}{{b}})")), params={"a": TypeParam("a", default="x")})
    assert libs.undeclared_params(undeclared) == ["b"]
    with pytest.raises(ProjectError, match="b"):
        libs.instantiate(undeclared)
    plain = DocType("P", ElementRule(RegexSpec(r"^(?P<id>X)")))
    assert libs.instantiate(plain) is plain


# --------------------------------------------------------------------------- 3. chargement et résolution
def test_TU_REQTRACK_0480_a_load_and_resolve(tmp_path):
    lib = libs.load_library(write(tmp_path / "equipe.yaml", LIB_EQUIPE))
    assert (lib.name, lib.version, list(lib.doc_types), list(lib.checks)) == ("Equipe", "2", ["BALISE", "COMMUN"],
                                                                              ["PRIO"])
    assert lib.checks["PRIO"].description == "Priorité présente" and not lib.standard
    with pytest.raises(ProjectError, match="absente.yaml"):
        libs.load_library(tmp_path / "absente.yaml")
    with pytest.raises(ProjectError):
        libs.load_library(write(tmp_path / "yaml.yaml", "doc_types: [\n"))
    with pytest.raises(ProjectError) as err:
        libs.load_library(write(tmp_path / "sans_kind.yaml", "checks: {X: {severity: error}}\n"))
    assert err.value.key_path.startswith("checks.X")
    with pytest.raises(ProjectError) as err:
        libs.load_library(write(tmp_path / "futur.yaml", "schema_version: 99\n"))
    assert err.value.key_path == "schema_version"

    write(tmp_path / "autre.yaml", LIB_AUTRE)
    project = project_with(tmp_path, ["equipe.yaml", "autre.yaml", "absente.yaml"],
                           doc_types={"COMMUN": {"element": {"start": "^(?P<id>P\\d+)"}}})
    assert project.loaded_libraries[2] is None and "absente.yaml" in project.library_errors[2]
    found = libs.available_types(project)
    assert found["COMMUN"].library is None                          # le projet l'emporte
    assert found["BALISE"].library.label == "Equipe"
    assert found["EXIGENCE_BALISEE"].library.standard               # standard, en dernier
    assert list(found)[:3] == ["COMMUN", "BALISE", "EXIGENCE_BALISEE"]
    assert libs.available_checks(project)["PRIO"].item.params == {"attribute": "prio"}   # 1re bibliothèque
    assert libs.masked(project) == [(1, "COMMUN", "Equipe"), (1, "PRIO", "Equipe")]
    assert libs.type_origin(project, "BALISE").label == "Equipe" and libs.type_origin(project, "X") is None
    assert libs.find_type(project, "INCONNU") is None
    # projet construit sans chargement : les bibliothèques sont lues à la première résolution
    lazy = pio.project_from_dict({"libraries": ["equipe.yaml"]}, tmp_path)
    assert "BALISE" in libs.available_types(lazy)

    doc = DocumentRef("A", "a.md", "BALISE", params={"prefixe": "A_"})
    project.documents.append(doc)
    assert libs.document_type(project, doc).element.start.pattern.startswith(r"^\[R\]\s+(?P<id>A_\d+)")
    project.documents.append(DocumentRef("Z", "z.md", "INCONNU"))
    with pytest.raises(ProjectError) as err:
        libs.document_type(project, project.documents[-1])
    assert err.value.key_path == "documents[1].type"
    assert list(libs.document_types(project)) == ["A"]             # documents en erreur omis


# --------------------------------------------------------------------------- 4. vérifications génériques
def test_TU_REQTRACK_0480_a_resolve_check(tmp_path):
    write(tmp_path / "equipe.yaml", LIB_EQUIPE)
    project = project_with(tmp_path, ["equipe.yaml"])
    plain = CheckSpec("attribute_required", "error", [], {"attribute": "a"})
    assert libs.resolve_check(project, plain) is plain and libs.check_origin(project, plain) is None
    inherited = libs.resolve_check(project, CheckSpec("", "", ["A"], {}, "", "PRIO"))
    assert inherited == CheckSpec("attribute_required", "warning", ["A"], {"attribute": "prio"}, "Priorité présente")
    redefined = libs.resolve_check(project, CheckSpec("", "error", ["A"], {"attribute": "p"}, "Ma règle", "PRIO"))
    assert (redefined.severity, redefined.params, redefined.name) == ("error", {"attribute": "p"}, "Ma règle")
    std = libs.resolve_check(project, CheckSpec("", "", [], {}, "", "METHODE_IADT"))
    assert std.kind == "attribute_values" and std.params["values"] == ["I", "A", "D", "T"]
    assert libs.check_origin(project, CheckSpec("", "", use="METHODE_IADT")).standard
    with pytest.raises(ProjectError) as err:
        libs.resolve_check(project, CheckSpec("", "", use="INCONNUE"), "checks[4]")
    assert err.value.key_path == "checks[4].use"
    generics = libs.unique_check_names([CheckSpec("attribute_required", "warning", ["A"], {"attribute": "a"},
                                                  "Priorité présente"),
                                        CheckSpec("attribute_required", "error", [], {"attribute": "b"},
                                                  "Priorité présente"),
                                        CheckSpec("derived_justified")])
    assert list(generics) == ["PRIORITÉ_PRÉSENTE", "PRIORITÉ_PRÉSENTE_2", "DERIVED_JUSTIFIED"]
    assert generics["PRIORITÉ_PRÉSENTE"].to_dict() == {"description": "Priorité présente",
                                                       "kind": "attribute_required", "severity": "warning",
                                                       "params": {"attribute": "a"}}


# --------------------------------------------------------------------------- 5. bibliothèque standard
STD_SAMPLES = {
    "EXIGENCE_BALISEE": ({"identifiant": r"SP_\d{4}_[a-z]", "source": r"BU_\d{4}"}, """
        # Spécification
        [Exigence] SP_0001_a : Capture
        L'outil doit capturer.
        [Source] BU_0001, BU_0002
        [Justification] T, D
        ## Suite
        [Exigence] SP_0002_b : Dérivée
        [Source] Dérivée
        [Dérivée] besoin interne
        """),
    "PLAN_TEST_BALISE": ({"identifiant": r"TV_\d{4}_[a-z]", "source": r"SP_\d{4}_[a-z]"}, """
        [Test] TV_0001_a : Essai de capture
        [Source] SP_0001_a
        [Méthode] T, D
        """),
    "RAPPORT_TEST_BALISE": ({"identifiant": r"TV_\d{4}_[a-z]"}, """
        [Test] TV_0001_a : Essai de capture
        [Resultat] FAIL
        [Justification] écart constaté
        [Test] TV_0002_a
        [Résultat] PASS
        """),
}


def test_TU_REQTRACK_0480_a_standard_library(tmp_path, junit_file):
    std = libs.standard_library()
    assert std.standard and std is libs.standard_library()           # lue une seule fois
    assert set(std.doc_types) == {"EXIGENCE_BALISEE", "PLAN_TEST_BALISE", "RAPPORT_TEST_BALISE", "RESULTATS_JUNIT"}
    assert len(std.checks) == 10 and all(c.kind in CHECKS for c in std.checks.values())
    for dt in std.doc_types.values():
        assert rule_errors(dt) == [] and libs.undeclared_params(dt) == []
    req, test, res = (capture_text(textwrap.dedent(text), libs.instantiate(std.doc_types[n], values))
                      for n, (values, text) in STD_SAMPLES.items())
    assert [(e.id, e.title) for e in req] == [("SP_0001_a", "Capture"), ("SP_0002_b", "Dérivée")]
    assert [r.target for r in req[0].references] == ["BU_0001", "BU_0002"]
    assert req[0].attr("justification") == "T, D" and req[1].derived_marker
    assert test[0].attributes["methode"] == ["T", "D"] and [r.kind for r in test[0].references] == ["vérifie"]
    assert [(e.id, e.attr("verdict")) for e in res] == [("TV_0001_a", "FAIL"), ("TV_0002_a", "PASS")]
    junit = libs.instantiate(std.doc_types["RESULTATS_JUNIT"], {"reference": r"TU_X_\d{4}_[a-z]"})
    cases = capture(extract(junit_file, {}, "junit"), "J", junit)
    assert len(cases) == 4 and [r.target for r in cases[0].references] == ["TU_X_0009_a"]

    # les 9 vérifications standard s'exécutent sur un projet qui n'utilise que la bibliothèque standard
    for alias, (values, text) in zip(("SP", "TV", "RTV"), STD_SAMPLES.values()):
        write(tmp_path / f"{alias}.md", text)
    documents = [{"alias": a, "path": f"{a}.md", "type": n, "params": v}
                 for a, (n, (v, _t)) in zip(("SP", "TV", "RTV"), STD_SAMPLES.items())]
    documents[2]["modifies"] = "TV"
    checks = [{"use": name, "documents": [doc]} for name, doc in (
        ("SOURCE_OBLIGATOIRE", "SP"), ("DERIVEES_JUSTIFIEES", "SP"), ("DERIVEES_COHERENTES", "SP"),
        ("JUSTIFICATION_PRESENTE", "SP"), ("JUSTIFICATION_IADT", "SP"), ("METHODE_IADT", "TV"),
        ("METHODE_DANS_JUSTIFICATION", "TV"), ("VERDICT_PASS_FAIL", "RTV"), ("JUSTIFICATION_ECHEC", "RTV"))]
    project = pio.project_from_dict({"documents": documents, "checks": checks,
                                     "links": [{"downstream": "TV", "upstream": "SP", "kind": "vérifie"}]}, tmp_path)
    assert pio.validate_project(project, CHECKS.keys()) == []
    result = analyse(project, use_cache=False)
    assert [i for i in result.issues if i.code == "check_failure"] == []
    assert len(result.elements_by_doc["SP"]) == 2 and len(result.elements_by_doc["TV"]) == 1
    # SP_0002_b n'a pas de justification : l'exigence de JUSTIFICATION_PRESENTE est en défaut
    assert any(i.element == "SP_0002_b" and i.check == "Justification présente" for i in result.issues)


# --------------------------------------------------------------------------- 6. exportation et cache
def test_TU_REQTRACK_0480_a_export_and_cache(tmp_path):
    lib_path = write(tmp_path / "equipe.yaml", LIB_EQUIPE)
    write(tmp_path / "a.md", "[R] A_1 : titre\n")
    project = project_with(tmp_path, ["equipe.yaml"],
                           documents=[{"alias": "A", "path": "a.md", "type": "BALISE", "params": {"prefixe": "A_"}}])
    dt = libs.document_type(project, project.documents[0])
    key = CaptureCache.key(tmp_path / "a.md", dt)
    assert CaptureCache.key(tmp_path / "a.md", libs.document_type(project, project.documents[0])) == key
    project.documents[0].params["balise"] = "Q"                       # valeur d'un document modifiée
    assert CaptureCache.key(tmp_path / "a.md", libs.document_type(project, project.documents[0])) != key
    del project.documents[0].params["balise"]
    lib_path.write_text(LIB_EQUIPE.replace("default: R", "default: E"), encoding="utf-8")
    libs.load_libraries(project)                                      # bibliothèque modifiée
    assert CaptureCache.key(tmp_path / "a.md", libs.document_type(project, project.documents[0])) != key

    out = libs.export_library(tmp_path / "export.yaml", libs.load_library(lib_path).doc_types,
                              {"PRIO": libs.GenericCheck("PRIO", "attribute_required", "info", {"attribute": "p"})},
                              name="Export", version="3", description="essai")
    assert read_text(out).startswith("# Bibliothèque REQTRACK")
    again = libs.load_library(out)
    assert (again.name, again.version, again.description) == ("Export", "3", "essai")
    assert again.doc_types == libs.load_library(lib_path).doc_types and again.checks["PRIO"].severity == "info"
    assert set(pio.import_doc_types(out)) == {"BALISE", "COMMUN"}     # importable comme simple copie
    # la garde refuse d'écrire sur un document déclaré
    from reqtrack import guard
    guard.protect_project(project)
    with pytest.raises(Exception):
        libs.export_library(tmp_path / "a.md", {})
    assert read_text(tmp_path / "a.md") == "[R] A_1 : titre\n"


# --------------------------------------------------------------------------- 7. validation
def test_TU_REQTRACK_0480_a_validation(tmp_path):
    write(tmp_path / "equipe.yaml", LIB_EQUIPE)
    write(tmp_path / "autre.yaml", LIB_AUTRE)
    write(tmp_path / "regle.yaml", """
        doc_types:
          FAUX: {element: {start: '^(?P<ident>X)'}}
          NON_DECLARE: {element: {start: '^(?P<id>{{p}})'}}
        """)
    project = project_with(
        tmp_path, ["equipe.yaml", "autre.yaml", "absente.yaml", "regle.yaml"],
        doc_types={"LOCAL": {"element": {"start": "^(?P<id>{{motif}})"}}},
        documents=[{"alias": "A", "path": "a.md", "type": "INCONNU"},
                   {"alias": "B", "path": "b.md", "type": "BALISE"},
                   {"alias": "C", "path": "c.md", "type": "BALISE", "params": {"prefixe": "C_", "x": "1"}},
                   {"alias": "D", "path": "d.md", "type": "BALISE", "params": {"prefixe": "(?P<id>"}},
                   {"alias": "E", "path": "e.md", "type": "BALISE", "params": {"prefixe": "E_"}}],
        checks=[{"use": "INCONNUE"}, {"use": "PRIO", "params": {"attribute": ""}}, {"use": "PRIO", "documents": ["E"]}])
    issues = {(i.key_path, i.severity) for i in pio.validate_project(project, CHECKS.keys())}
    assert issues == {
        ("documents[0].type", "error"), ("documents[1].params.prefixe", "error"),
        ("documents[2].params.x", "error"), ("documents[3].type", "error"),
        ("libraries[1]", "warning"), ("libraries[2]", "error"), ("libraries[3]", "error"),
        ("doc_types.LOCAL.params", "error"), ("checks[0].use", "error"), ("checks[1].params.attribute", "error")}
    messages = [str(i) for i in pio.validate_project(project, CHECKS.keys())]
    assert any("FAUX" in m for m in messages) and any("NON_DECLARE" in m for m in messages)
    assert any(tr("val.library_masked", name="COMMUN", by="Equipe") in m for m in messages)
