"""Rapports types (SDD_REQTRACK_FR_0360_a).

Chaque rapport type est une ``ReportSpec`` ordinaire : il peut être copié, paramétré,
modifié dans l'assistant puis enregistré dans le projet comme rapport personnalisé.
"""
from __future__ import annotations

import copy

from ..compat import yaml_load
from ..errors import ReportError
from ..i18n import tr
from .builders import SECTION_BUILDERS
from .model import ReportSpec

_DEFINITIONS: dict[str, list[dict]] = {
    "synthese_couverture": [{"kind": "summary"}, {"kind": "coverage"}, {"kind": "documents_graph"},
                            {"kind": "derived", "options": {"counts_only": True}}],
    "matrice_tracabilite": [{"kind": "matrix"}],
    "non_couverts": [{"kind": "uncovered"}],
    "anomalies": [{"kind": "issues"}],
    "liste_elements": [{"kind": "elements"}],
    "matrice_verification": [{"kind": "verification_matrix"}],
    "synthese_vv": [{"kind": "vv_summary"}, {"kind": "coverage"}],
    "tests_ko": [{"kind": "failed_tests"}],
    "derivees": [{"kind": "derived"}],
    "impact": [{"kind": "impact", "options": {"direction": "both"}}],
    "comparaison": [{"kind": "diff"}],
    "presentation_documents": [{"kind": "document"}],
    "matrice_conformite": [{"kind": "conformity"}],
}

# Rapports types conçus (arbre de blocs, SDD_REQTRACK_FR_0790_a) : ils servent aussi d'exemples.
_DESIGNED = """
fiches_exigences:
  page: {toc: true, toc_depth: 2, numbering: true}
  body:
  - type: loop
    over: documents
    role: exigence
    var: d
    children:
    - {type: heading, level: 1, text: "{d.alias} — {d.title}"}
    - type: loop
      over: elements
      of: d
      var: g
      group_by: section
      children:
      - type: if
        conditions: [{field: g.key, op: not_empty}]
        children: [{type: heading, level: 2, text: "{g.key}"}]
      - type: loop
        over: items
        of: g
        var: e
        children:
        - {type: heading, level: 3, text: "{e.id} : {e.title}"}
        - type: fields
          rows:
          - {label: Sources, value: "{e.references}"}
          - {label: Couvert par, value: "{e.covered_by}"}
          - {label: Statut V&V, value: "{e.vstatus}", status: e}
        - {type: element_text, of: e}
        - type: if
          conditions: [{field: e.vstatus, op: is, value: FAILED}]
          children:
          - {type: paragraph, style: alert, text: "Vérification en échec : voir les cas de test de {e.id}."}
        - type: table
          title: Couverture aval
          rows: {over: downstream, of: e, var: a, max_depth: 1}
          columns:
          - {label: Identifiant, value: "{a.id}", width: 30}
          - {label: Titre, value: "{a.title}", width: 50}
          - {label: Statut V&V, value: "{a.vstatus}", width: 20}
          empty: Aucun élément aval.
dossier_verification:
  page: {toc: true, toc_depth: 1, numbering: true}
  body:
  - type: loop
    over: documents
    role: exigence
    var: d
    children:
    - {type: heading, level: 1, text: "{d.alias} — {d.title}"}
    - type: loop
      over: elements
      of: d
      var: e
      children:
      - {type: heading, level: 2, text: "{e.id} : {e.title}"}
      - type: fields
        rows:
        - {label: Statut V&V, value: "{e.vstatus}", status: e}
        - {label: Couvert par, value: "{e.covered_by}"}
      - type: loop
        over: tests
        of: e
        var: t
        empty: Aucun cas de test ne vérifie cette exigence.
        children:
        - {type: heading, level: 3, text: "{t.id} : {t.title}"}
        - type: fields
          rows:
          - {label: Plan de test, value: "{t.doc}"}
          - {label: Verdict, value: "{t.verdict}", status: t}
        - type: if
          match: any
          conditions: [{field: t.verdict, op: is, value: FAILED}, {field: t.verdict, op: is, value: NOT_RUN}]
          children:
          - {type: paragraph, style: alert, text: "Cas {t.id} : {t.verdict}."}
        - type: table
          title: Résultats
          rows: {over: results, of: t, var: r}
          columns:
          - {label: Rapport, value: "{r.doc}", width: 20}
          - {label: Résultat, value: "{r.id}", width: 50}
          - {label: Verdict, value: "{r.verdict}", width: 30}
          empty: Aucun résultat.
"""

PRESETS: dict[str, ReportSpec] = {
    name: ReportSpec.from_dict({"name": name, "sections": sections}, f"presets.{name}")
    for name, sections in _DEFINITIONS.items()
}
PRESETS.update({name: ReportSpec.from_dict({"name": name, **data}, f"presets.{name}")
                for name, data in yaml_load(_DESIGNED).items()})


def preset_names() -> list[str]:
    return list(PRESETS)


def preset(name: str, **params) -> ReportSpec:
    """Copie d'un rapport type ; chaque paramètre est porté par les sections qui le déclarent."""
    if name not in PRESETS:
        raise ReportError(tr("report.error.unknown", name=name, presets=", ".join(PRESETS)))
    spec = copy.deepcopy(PRESETS[name])
    for key, value in params.items():
        if spec.designed:
            raise ReportError(tr("report.error.preset_param", name=name, param=key))
        targets = [s for s in spec.sections if SECTION_BUILDERS[s.kind].option(key) is not None]
        if not targets:
            raise ReportError(tr("report.error.preset_param", name=name, param=key))
        for section in targets:
            section.options[key] = value
    return spec


def project_specs(project) -> dict[str, ReportSpec]:
    """Rapports personnalisés enregistrés dans le projet, par nom."""
    specs = {}
    for i, data in enumerate(project.reports):
        spec = ReportSpec.from_dict(data, f"reports[{i}]")
        specs[spec.name] = spec
    return specs


def find_spec(project, name: str) -> ReportSpec:
    """Rapport personnalisé du projet de ce nom, sinon rapport type."""
    specs = project_specs(project)
    if name in specs:
        return specs[name]
    if name in PRESETS:
        return copy.deepcopy(PRESETS[name])
    names = ", ".join(list(specs) + list(PRESETS))
    raise ReportError(tr("report.error.unknown", name=name, presets=names))
