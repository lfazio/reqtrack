"""Rapports types et personnalisés (SDD_REQTRACK_FR_0400_a).

``RENDERERS`` associe un format à une fonction ``func(ReportData, path) -> Path`` ; les rendus
HTML, DOCX et XLSX sont enregistrés ici, leurs bibliothèques n'étant importées qu'à l'appel.
``generate_report`` construit les données puis appelle le rendu ; il n'écrit que le fichier de
sortie, jamais un document déclaré (garde d'écriture).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from .. import guard
from ..errors import ReportError
from ..i18n import tr
from ..log import logger
from .builders import SECTION_BUILDERS, SectionType, build_report, register_section, spec_errors
from .model import (Filters, ReportData, ReportSpec, Section, SectionSpec, Table, load_spec, load_specs,
                    save_spec)
from .presets import PRESETS, find_spec, preset, preset_names, project_specs

Renderer = Callable[[ReportData, Path], Path]
RENDERERS: dict[str, Renderer] = {}
EXTENSIONS = {".html": "html", ".htm": "html", ".docx": "docx", ".xlsx": "xlsx"}


def register_renderer(fmt: str, func: Renderer, extensions: tuple[str, ...] = ()) -> None:
    RENDERERS[fmt.lower()] = func
    for ext in extensions:
        EXTENSIONS[ext.lower() if ext.startswith(".") else f".{ext.lower()}"] = fmt.lower()


def _html(data, path):
    from .html_render import render_html
    return render_html(data, path)


def _docx(data, path):
    from .docx_render import render_docx
    return render_docx(data, path)


def _xlsx(data, path):
    from .xlsx_render import render_xlsx
    return render_xlsx(data, path)


register_renderer("html", _html)
register_renderer("docx", _docx)
register_renderer("xlsx", _xlsx)


def output_path(result, spec: ReportSpec, path: str | Path | None = None) -> tuple[Path, str]:
    """Fichier de sortie et format : ``path`` (relatif au répertoire courant) sinon ``spec.output``
    (relatif au projet) ; format de la spécification sinon de l'extension, HTML par défaut."""
    if path is not None:
        target = Path(path).expanduser()
    elif spec.output:
        target = Path(spec.output).expanduser()
        if not target.is_absolute():
            target = Path(os.path.normpath(Path(result.project.base_dir) / target))
    else:
        raise ReportError(tr("report.error.output", name=spec.name))
    fmt = (spec.format or EXTENSIONS.get(target.suffix.lower()) or "html").lower()
    if fmt not in RENDERERS:
        raise ReportError(tr("report.error.format", format=fmt, expected=", ".join(RENDERERS)))
    if not target.suffix:
        target = target.with_suffix(f".{fmt}")
    return target, fmt


def generate_report(result, spec: ReportSpec, path: str | Path | None = None,
                    context: dict | None = None, template: str | Path | None = None,
                    warnings: list | None = None) -> Path:
    """Construit puis rend un rapport ; retourne le chemin du fichier produit.

    ``template`` remplace le modèle de document du rapport et du projet (chemin, ou ``"none"`` pour
    la présentation REQTRACK) ; le modèle n'est que lu, et une sortie qui le désigne est refusée.
    Les avertissements (champs inconnus du modèle) sont journalisés et ajoutés à ``warnings``."""
    from .doc_template import effective_template, load_template
    target, fmt = output_path(result, spec, path)
    guard.protect_project(result.project)
    template_path = effective_template(result.project, spec, template)
    if template_path is not None:
        guard.protect([template_path])
    guard.check_writable(target)           # refus immédiat, avant toute construction
    doc_template = load_template(template_path) if template_path is not None else None
    data = build_report(result, spec, context, formats=RENDERERS, template=doc_template)
    produced = RENDERERS[fmt](data, target)
    for message in data.warnings:
        logger.warning("rapport « %s » : %s", spec.name, message)
    if warnings is not None:
        warnings.extend(data.warnings)
    logger.info("rapport « %s » produit : %s (%s)", spec.name, produced, fmt)
    return Path(produced)


__all__ = [
    "EXTENSIONS", "Filters", "PRESETS", "RENDERERS", "ReportData", "ReportSpec", "SECTION_BUILDERS", "Section",
    "SectionSpec", "SectionType", "Table", "build_report", "find_spec", "generate_report", "load_spec",
    "load_specs", "output_path", "preset", "preset_names", "project_specs", "register_renderer",
    "register_section", "save_spec", "spec_errors",
]
