"""TI_REQTRACK_0170_a : bibliothèque partagée par deux projets (AL_REQTRACK_FR_0280_a,
AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a) — chargement, résolution, instanciation, cache,
vérifications génériques et priorité des types du projet, de bout en bout."""
from __future__ import annotations

import copy

from vtools import codes, declared_documents, fingerprints, make_project, write

from reqtrack.core import library as libs
from reqtrack.core.analysis import analyse
from reqtrack.core.project_io import load_project, save_project

LIBRARY = r"""
library: {name: Equipe, version: '1'}
doc_types:
  EXIGENCE_EQUIPE:
    params:
      prefixe: {description: Préfixe des identifiants}
      amont: {description: 'Identifiants cités par [Source]', default: '(?!)'}
    role: exigence
    element:
      start: '^\[E\]\s+(?P<id>{{prefixe}}\d{3})\s*:\s*(?P<title>.+?)\s*$'
      end: '^(?=\[[EX]\])'
    references:
      - {name: source, pattern: '^\[Source\]\s*(?P<refs>.+)$', item_pattern: '{{amont}}', kind: couvre}
    attributes:
      - {name: prio, pattern: '^\[Prio\]\s*(?P<value>\w+)'}
checks:
  PRIO_PRESENTE:
    description: Priorité présente
    kind: attribute_required
    severity: warning
    params: {attribute: prio}
"""


def project_yaml(name: str, up: str, down: str, severity: str = "") -> str:
    check = f"{{use: PRIO_PRESENTE, documents: [{down}]" + (f", severity: {severity}" if severity else "") + "}"
    return f"""
    schema_version: 1
    project: {{name: {name}, version: '1'}}
    libraries: [../commun/equipe.yaml]
    documents:
      - {{alias: {up}, path: {up.lower()}.md, type: EXIGENCE_EQUIPE, params: {{prefixe: {up}_}}}}
      - {{alias: {down}, path: {down.lower()}.md, type: EXIGENCE_EQUIPE,
         params: {{prefixe: {down}_, amont: '{up}_\\d{{3}}'}}}}
    links:
      - {{downstream: {down}, upstream: {up}, kind: couvre}}
    checks:
      - {check}
    """


def documents(up: str, down: str) -> dict[str, str]:
    return {f"{up.lower()}__md": f"""
            [E] {up}_001 : Premier besoin
            [Prio] haute
            [E] {up}_002 : Second besoin
            [Prio] basse
            """,
            f"{down.lower()}__md": f"""
            [E] {down}_001 : Couvre le premier
            [Source] {up}_001
            [Prio] haute
            [E] {down}_002 : Couvre le second, sans priorité
            [Source] {up}_002
            [X] {down}_003 : Élément balisé X
            [Source] {up}_001
            """}


def summary(result) -> dict:
    g = result.graph
    return {"elements": {a: [e.id for e in g.elements(a)] for a in g.doc_order},
            "issues": sorted(codes(result, "attribute_required")),
            "coverage": {label: 100.0 * c.ratio for label, c in result.coverage.items()}}


def test_TI_REQTRACK_0170_a_shared_library(tmp_path, docs_copy, expected_docs):
    lib_path = write(tmp_path / "commun" / "equipe.yaml", LIBRARY)
    a = make_project(tmp_path / "a", project_yaml("A", "BES", "SPE"), **documents("BES", "SPE"))
    b = make_project(tmp_path / "b", project_yaml("B", "CLI", "LOG", "error"), **documents("CLI", "LOG"))
    docs = declared_documents(a) + declared_documents(b)
    before = fingerprints(docs)

    # 1. un même type générique, deux projets, des paramètres différents ; vérification de bibliothèque
    first_a = analyse(load_project(a), use_cache=True)
    first_b = analyse(load_project(b), use_cache=True)
    assert summary(first_a)["elements"] == {"BES": ["BES_001", "BES_002"], "SPE": ["SPE_001", "SPE_002"]}
    assert summary(first_b)["elements"] == {"CLI": ["CLI_001", "CLI_002"], "LOG": ["LOG_001", "LOG_002"]}
    assert summary(first_a)["issues"] == [("attribute_required", "SPE", "SPE_002", "warning")]
    assert summary(first_b)["issues"] == [("attribute_required", "LOG", "LOG_002", "error")]   # sévérité redéfinie
    assert summary(first_a)["coverage"] == {"SPE>BES": 100.0}
    assert [i.check for i in first_a.issues if i.code == "attribute_required"] == ["Priorité présente"]
    cached = analyse(load_project(a), use_cache=True)
    assert all(s.from_cache for s in cached.doc_stats) and summary(cached) == summary(first_a)

    # 2. bibliothèque modifiée : le cache des deux projets est invalidé et leurs résultats changent
    lib_path.write_text(LIBRARY.replace(r"'^\[E\]\s+", r"'^\[[EX]\]\s+").replace("severity: warning",
                                                                                 "severity: info"),
                        encoding="utf-8")
    second_a = analyse(load_project(a), use_cache=True)
    second_b = analyse(load_project(b), use_cache=True)
    assert not any(s.from_cache for s in second_a.doc_stats + second_b.doc_stats)
    assert summary(second_a)["elements"]["SPE"] == ["SPE_001", "SPE_002", "SPE_003"]
    assert summary(second_b)["elements"]["LOG"] == ["LOG_001", "LOG_002", "LOG_003"]
    assert ("attribute_required", "SPE", "SPE_003", "info") in summary(second_a)["issues"]
    assert ("attribute_required", "LOG", "LOG_003", "error") in summary(second_b)["issues"]   # redéfinition gardée

    # 3. un type du projet de même nom l'emporte, pour ce seul projet
    project_b = load_project(b)
    own = copy.deepcopy(libs.find_type(project_b, "EXIGENCE_EQUIPE"))
    own.element.start.pattern = own.element.start.pattern.replace(r"\[[EX]\]", r"\[E\]")
    project_b.doc_types["EXIGENCE_EQUIPE"] = own
    save_project(project_b, b)
    third_b = analyse(load_project(b), use_cache=True)
    assert libs.type_origin(load_project(b), "EXIGENCE_EQUIPE") is None
    assert summary(third_b)["elements"]["LOG"] == ["LOG_001", "LOG_002"]
    assert summary(analyse(load_project(a), use_cache=True))["elements"]["SPE"][-1] == "SPE_003"

    # 4. la documentation REQTRACK n'utilise que la bibliothèque standard
    project = load_project(docs_copy)
    assert project.doc_types == {} and project.libraries == []
    assert {libs.type_origin(project, d.type).label for d in project.documents} == {"Standard"}
    assert all(c.use for c in project.checks)
    result = analyse(project, use_cache=False)
    g = result.graph
    assert {a: len(g.elements(a)) for a in g.doc_order if not g.is_modifier(a)} == expected_docs["elements"]
    assert not [i for i in result.issues if i.severity == "error"]
    assert all(100.0 * c.ratio == expected_docs["coverage_percent"] for c in result.coverage.values())

    assert fingerprints(docs) == before                   # documents jamais modifiés
