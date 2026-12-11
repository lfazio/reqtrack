"""Validation — types et vérifications génériques, bibliothèques (PTV §3.1, méthode T).

TV_REQTRACK_0460_a, TV_REQTRACK_0470_a. Les essais portent sur des copies : les documents
d'origine ne sont jamais modifiés.
"""
from __future__ import annotations

import copy

import pytest

from reqtrack.compat import read_text, yaml_dump, yaml_load
from reqtrack.core import library as libs
from reqtrack.core.analysis import analyse
from reqtrack.core.checks import CHECKS
from reqtrack.core.model import CheckSpec
from reqtrack.core.project_io import load_project, save_project, validate_project
from reqtrack.errors import ProjectError
from reqtrack.i18n import tr

from vtools import ESSAIS_LIBRARY as LIBRARY
from vtools import RECETTE_DOC as RECETTE
from vtools import cli, declared_documents, fingerprints, write

def demo_with_library(demo_copy):
    """Copie de la démonstration : ESSAIS et un second plan Markdown utilisent le type générique."""
    base = demo_copy.parent
    write(base / "bibliotheque.yaml", LIBRARY)
    write(base / "recette.md", RECETTE)
    data = yaml_load(read_text(demo_copy))
    data["libraries"] = ["bibliotheque.yaml"]
    for doc in data["documents"]:
        if doc["alias"] == "ESSAIS":
            doc.update(type="ESSAIS_GENERIQUE", params={"prefixe": "ESSAI"})
    data["documents"].append({"alias": "RECETTE", "path": "recette.md", "type": "ESSAIS_GENERIQUE",
                              "params": {"prefixe": "REC", "niveau": "###"}})
    data["links"].append({"downstream": "RECETTE", "upstream": "CONC", "kind": "vérifie"})
    data["checks"].append({"use": "METHODE_OBLIGATOIRE", "documents": ["RECETTE"]})
    demo_copy.write_text(yaml_dump(data), encoding="utf-8")
    return demo_copy


# --------------------------------------------------------------------------- TV_0460
def test_TV_REQTRACK_0460_a_generic_types_and_libraries(demo_copy):
    pytest.importorskip("docx")
    pytest.importorskip("pdfplumber")
    reference = analyse(load_project(demo_copy), use_cache=False)        # types propres à la démonstration
    path = demo_with_library(demo_copy)
    documents = declared_documents(path)
    before = fingerprints(documents)

    # 1. un type générique, deux documents, des valeurs différentes
    result = analyse(load_project(path), use_cache=False)
    g = result.graph
    assert [e.id for e in g.elements("ESSAIS")] == [e.id for e in reference.graph.elements("ESSAIS")]
    assert [e.attr("methode") for e in g.elements("ESSAIS")] == \
        [e.attr("methode") for e in reference.graph.elements("ESSAIS")]
    assert [(e.id, [r.target for r in e.references]) for e in g.elements("RECETTE")] == \
        [("REC-01", ["CPT_010"]), ("REC-02", ["CPT_040"])]
    missing = [(i.doc, i.element, i.check) for i in result.issues if i.code == "attribute_required"]
    assert ("RECETTE", "REC-02", "Méthode d'essai renseignée") in missing

    # 2. défauts : chacun signalé par son chemin de clé, et bloquant pour l'analyse
    def defect(change):
        project = load_project(path)
        change(project)
        return {(i.key_path, i.severity) for i in validate_project(project, CHECKS.keys())}

    assert ("documents[2].params.prefixe", "error") in defect(lambda p: p.documents[2].params.clear())
    assert ("documents[4].params.inconnu", "error") in defect(lambda p: p.documents[4].params.update(inconnu="x"))
    write(path.parent / "cassee.yaml", LIBRARY.replace(r"(?P<id>{{prefixe}}", r"(?P<id>{{prefixe}}{{suffixe}}"))
    assert ("libraries[1]", "error") in defect(lambda p: p.libraries.append("absente.yaml"))
    broken = load_project(path)
    broken.libraries = ["cassee.yaml"]
    libs.load_libraries(broken)
    issues = validate_project(broken, CHECKS.keys())
    assert any(i.key_path == "libraries[0]" and "suffixe" in i.message for i in issues)
    with pytest.raises(ProjectError):
        analyse(broken, use_cache=False)

    # 3. un type du projet de même nom l'emporte
    project = load_project(path)
    own = copy.deepcopy(libs.find_type(project, "ESSAIS_GENERIQUE"))
    own.element.start.pattern = own.element.start.pattern.replace(r"-\d{2}", r"-0[12]")
    project.doc_types["ESSAIS_GENERIQUE"] = own
    save_project(project, path)
    result = analyse(load_project(path), use_cache=False)
    assert [e.id for e in result.graph.elements("ESSAIS")] == ["ESSAI-01", "ESSAI-02"]
    assert [e.id for e in result.graph.elements("RECETTE")] == ["REC-01", "REC-02"]

    # 4. ligne de commande : types, paramètres, vérifications et noms masqués
    code, out, err = cli("library", path)
    assert code == 0 and err == ""
    assert "Bibliothèque « Essais partagés » 1.2" in out and "« Standard »" in out
    assert "prefixe (obligatoire)" in out and "niveau = ##" in out
    assert "METHODE_OBLIGATOIRE" in out and tr("cli.library_masked_project", name="ESSAIS_GENERIQUE") in out
    assert fingerprints(documents) == before


# --------------------------------------------------------------------------- TV_0470
def concrete_checks(project) -> list[CheckSpec]:
    """Vérifications propres au projet équivalentes à ses vérifications génériques."""
    return [libs.resolve_check(project, c) for c in project.checks]


def issue_set(result) -> set[tuple]:
    return {(i.severity, i.code, i.doc, i.element, i.message) for i in result.issues}


def test_TV_REQTRACK_0470_a_generic_checks(docs_copy, expected_docs):
    documents = declared_documents(docs_copy)
    before = fingerprints(documents)
    project = load_project(docs_copy)
    assert {libs.check_origin(project, c).label for c in project.checks} == {"Standard"}

    # 1 et 4. anomalies identiques à celles des vérifications propres au projet équivalentes
    generic = analyse(project, use_cache=False)
    assert not [i for i in generic.issues if i.code == "check_failure" or i.severity == "error"]
    concrete = load_project(docs_copy)
    concrete.checks = concrete_checks(concrete)
    assert not any(c.use for c in concrete.checks)
    assert issue_set(analyse(concrete, use_cache=False)) == issue_set(generic)

    # 2. sévérité et paramètre redéfinis : seule la méthode T est admise, en avertissement
    redefined = load_project(docs_copy)
    index = next(i for i, c in enumerate(redefined.checks) if c.use == "JUSTIFICATION_IADT")
    redefined.checks[index].severity = "warning"
    redefined.checks[index].params = {"pattern": "T"}
    result = analyse(redefined, use_cache=False)
    found = [i for i in result.issues if i.check == "Justification de la forme [IADT](, [IADT])"]
    srs = [e for e in result.graph.elements("SRS") if e.attr("justification") != "T"]
    assert found and len(found) == len(srs) and {i.severity for i in found} == {"warning"}

    # 3. défauts signalés avec leur chemin de clé
    broken = load_project(docs_copy)
    broken.checks.append(CheckSpec("", "", [], {}, "", "INCONNUE"))
    broken.checks[0].params = {"attribute": ""}
    keys = {i.key_path for i in validate_project(broken, CHECKS.keys())}
    assert keys == {f"checks[{len(broken.checks) - 1}].use", "checks[0].params.attribute"}
    with pytest.raises(ProjectError):
        analyse(broken, use_cache=False)
    assert fingerprints(documents) == before
