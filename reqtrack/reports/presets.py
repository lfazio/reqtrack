"""Rapports types (SDD_REQTRACK_FR_0360_a).

Chaque rapport type est une ``ReportSpec`` ordinaire : il peut être copié, paramétré,
modifié dans l'assistant puis enregistré dans le projet comme rapport personnalisé.
"""
from __future__ import annotations

import copy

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

PRESETS: dict[str, ReportSpec] = {
    name: ReportSpec.from_dict({"name": name, "sections": sections}, f"presets.{name}")
    for name, sections in _DEFINITIONS.items()
}


def preset_names() -> list[str]:
    return list(PRESETS)


def preset(name: str, **params) -> ReportSpec:
    """Copie d'un rapport type ; chaque paramètre est porté par les sections qui le déclarent."""
    if name not in PRESETS:
        raise ReportError(tr("report.error.unknown", name=name, presets=", ".join(PRESETS)))
    spec = copy.deepcopy(PRESETS[name])
    for key, value in params.items():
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
