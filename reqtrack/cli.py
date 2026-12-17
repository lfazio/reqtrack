"""Interface en ligne de commande (SDD_REQTRACK_FR_0420_a).

Codes de sortie : 0 succès ; 1 anomalie de sévérité au moins égale au seuil (``analyse``) ;
2 erreur d'utilisation, de projet, d'entrée-sortie ou de rapport (message sur la sortie
d'erreur). Aucune sous-commande n'écrit un document déclaré : toutes les écritures passent
par la garde (``guard``).
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__, guard
from .compat import yaml_error_types
from .core.analysis import AnalysisResult, analyse
from .core.checks import SEVERITY_ORDER, enabled_summary
from .core.project_io import load_project
from .errors import ReportError, ReqtrackError
from .i18n import tr
from .log import logger, setup_logging

FAIL_ON = ("error", "warning", "info", "never")
EXIT_OK, EXIT_ISSUES, EXIT_ERROR = 0, 1, 2


class _UsageError(ReqtrackError):
    """Combinaison d'arguments invalide détectée après l'analyse syntaxique."""


# --------------------------------------------------------------------------- analyseur
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reqtrack", description=tr("cli.description"))
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help=tr("cli.help.verbose"))
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMANDE")

    p = sub.add_parser("analyse", help=tr("cli.help.analyse"))
    p.add_argument("project", metavar="PROJET", help=tr("cli.help.project"))
    p.add_argument("--no-cache", action="store_true", help=tr("cli.help.no_cache"))
    p.add_argument("--fail-on", choices=FAIL_ON, help=tr("cli.help.fail_on"))
    p.add_argument("-q", "--quiet", action="store_true", help=tr("cli.help.quiet"))
    p.add_argument("--view", metavar="VUE", help=tr("cli.help.view"))
    p.set_defaults(func=cmd_analyse)

    p = sub.add_parser("report", help=tr("cli.help.report"))
    p.add_argument("project", metavar="PROJET", help=tr("cli.help.project"))
    p.add_argument("--preset", metavar="NOM", help=tr("cli.help.preset"))
    p.add_argument("--spec", metavar="FICHIER", help=tr("cli.help.spec"))
    p.add_argument("--name", metavar="NOM", help=tr("cli.help.name"))
    p.add_argument("--format", metavar="FORMAT", help=tr("cli.help.format"))
    p.add_argument("-o", "--output", metavar="SORTIE", help=tr("cli.help.output"))
    p.add_argument("--param", action="append", default=[], metavar="CLÉ=VALEUR", help=tr("cli.help.param"))
    p.add_argument("--no-cache", action="store_true", help=tr("cli.help.no_cache"))
    p.add_argument("--view", metavar="VUE", help=tr("cli.help.report_view"))
    group = p.add_mutually_exclusive_group()
    group.add_argument("--template", metavar="MODÈLE", help=tr("cli.help.template"))
    group.add_argument("--no-template", action="store_true", help=tr("cli.help.no_template"))
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("presets", help=tr("cli.help.presets"))
    p.set_defaults(func=cmd_presets)

    p = sub.add_parser("init", help=tr("cli.help.init"))
    p.add_argument("file", metavar="FICHIER", help=tr("cli.help.init_file"))
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("junit2md", help=tr("cli.help.junit2md"))
    p.add_argument("xml", metavar="XML", help=tr("cli.help.xml"))
    p.add_argument("-o", "--output", required=True, metavar="SORTIE", help=tr("cli.help.md_output"))
    p.add_argument("--id-pattern", required=True, metavar="REGEX", help=tr("cli.help.id_pattern"))
    p.add_argument("--title", metavar="TITRE", help=tr("cli.help.title"))
    p.add_argument("--version", dest="test_version", default="", metavar="V", help=tr("cli.help.version"))
    p.add_argument("--date", metavar="D", help=tr("cli.help.date"))
    p.add_argument("--force", action="store_true", help=tr("cli.help.force"))
    p.add_argument("--project", metavar="PROJET", help=tr("cli.help.junit_project"))
    p.add_argument("--template", metavar="FICHIER", help=tr("cli.help.junit_template"))
    p.set_defaults(func=cmd_junit2md)

    p = sub.add_parser("snapshot", help=tr("cli.help.snapshot"))
    p.add_argument("project", metavar="PROJET", help=tr("cli.help.project"))
    p.add_argument("-o", "--output", required=True, metavar="FICHIER", help=tr("cli.help.snapshot_file"))
    p.add_argument("--no-cache", action="store_true", help=tr("cli.help.no_cache"))
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("diff", help=tr("cli.help.diff"))
    p.add_argument("project", metavar="PROJET", help=tr("cli.help.project"))
    p.add_argument("snapshot", metavar="INSTANTANÉ", help=tr("cli.help.snapshot_file"))
    p.add_argument("--no-cache", action="store_true", help=tr("cli.help.no_cache"))
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("library", help=tr("cli.help.library"))
    p.add_argument("project", metavar="PROJET", nargs="?", help=tr("cli.help.library_project"))
    p.set_defaults(func=cmd_library)

    p = sub.add_parser("gui", help=tr("cli.help.gui"))
    p.add_argument("project", metavar="PROJET", nargs="?", help=tr("cli.help.gui_project"))
    p.set_defaults(func=cmd_gui)
    return parser


# --------------------------------------------------------------------------- utilitaires
def _out(text: str = "") -> None:
    print(text, file=sys.stdout)


def _analyse(path: str, use_cache: bool = True) -> AnalysisResult:
    project = load_project(path)
    return analyse(project, use_cache=use_cache)


def _where(doc: str, element: str) -> str:
    return f"{doc}:{element}" if element else doc


def _key(key: tuple) -> str:
    return _where(*key)


def parse_params(values: list[str]) -> dict[str, str]:
    """``["clé=valeur", ...]`` → dictionnaire ; une entrée sans « = » est une erreur d'usage."""
    params: dict[str, str] = {}
    for item in values:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise _UsageError(tr("cli.param_syntax", param=item))
        params[key.strip()] = value
    return params


def element_count(result: AnalysisResult) -> int:
    return sum(len(result.graph.elements(alias)) for alias in result.graph.doc_order)


# --------------------------------------------------------------------------- sous-commandes
def cmd_analyse(args) -> int:
    result = _analyse(args.project, not args.no_cache)
    if args.view:
        from .core.views import apply_view
        result = apply_view(result, args.view)
    project = result.project
    _out(tr("cli.project_line", name=project.name, version=project.version, documents=len(project.documents),
            elements=element_count(result), duration=result.duration))
    if result.view is not None:
        _out(tr("cli.view_line", name=result.view.name, conditions=" ; ".join(
            c.label() for c in result.view.conditions)) + (f" — {result.view.description}" if result.view.description
                                                          else ""))
    if project.checks:
        active, disabled = enabled_summary(project)
        _out(tr("cli.checks_line", active=active, disabled=len(disabled))
             + (tr("cli.checks_disabled", names=", ".join(disabled)) if disabled else ""))
    if not args.quiet:
        _out(tr("cli.coverage"))
        for group, combined in result.graph.coverage_groups():
            rows = [result.coverage[link.label] for link in group] + ([combined] if len(group) > 1 else [])
            for cov in rows:
                _out(f"  {cov.link.label:<24} {cov.link.kind:<10} {cov.covered:>5}/{cov.total:<5} {cov.percent:>6.1f} %")
        g = result.graph
        if g.modifier_targets:
            _out(tr("cli.modifiers"))
            for alias, target in g.modifier_targets.items():
                total = len(g.elements(target))
                done = sum(1 for e in g.elements(target) if any(m.doc == alias for m in g.modifications.get(e.key, [])))
                pct = 100.0 * done / total if total else 0.0
                _out(f"  {alias + ' → ' + target:<24} {tr('cli.modifier_blocks', n=len(g.modifier_elements(alias))):<10} "
                     f"{done:>5}/{total:<5} {pct:>6.1f} %")
        if result.conformity:
            _out(tr("cli.conformity"))
            for alias, report in result.conformity.items():
                s = report.summary
                levels = "  ".join(f"{level} {s.agreed.get(level, 0)}" for level in s.levels)
                rate = "—" if s.rate is None else f"{s.rate:.1f} %"
                _out(f"  {alias:<24} " + tr("cli.conformity_line", total=s.total, levels=levels, missing=s.missing,
                                             rate=rate, gaps=s.gaps))
    _out(tr("cli.issues", error=result.count("error"), warning=result.count("warning"), info=result.count("info")))
    if not args.quiet:
        for issue in result.issues:
            loc = issue.location.label() if issue.location else ""
            _out(f"  [{issue.severity}] {_where(issue.doc, issue.element)} {issue.code} — {issue.message}"
                 + (f" ({loc})" if loc else ""))
    threshold = args.fail_on or str(project.setting("fail_on") or "error")
    if threshold != "never" and threshold in SEVERITY_ORDER and result.max_severity_reached(threshold):
        _out(tr("cli.threshold", threshold=threshold))
        return EXIT_ISSUES
    return EXIT_OK


def _report_spec(args, project):
    from .reports import find_spec, load_spec, preset
    if args.preset and (args.spec or args.name):
        raise _UsageError(tr("cli.report_conflict"))
    if args.spec:
        return load_spec(args.spec, args.name)
    if args.preset:
        return preset(args.preset)
    if args.name:
        return find_spec(project, args.name)
    raise _UsageError(tr("cli.report_source"))


def cmd_report(args) -> int:
    from .reports import SECTION_BUILDERS, generate_report
    params = parse_params(args.param)
    project = load_project(args.project)
    spec = _report_spec(args, project)
    for key in params:
        if not any(SECTION_BUILDERS[s.kind].option(key) is not None
                   for s in spec.sections if s.kind in SECTION_BUILDERS):
            raise ReportError(tr("report.error.preset_param", name=spec.name, param=key))
    if args.format:
        spec.format = args.format.lower()
    if args.view:
        spec.view = args.view
    result = analyse(project, use_cache=not args.no_cache)
    template = "none" if args.no_template else args.template
    warnings: list[str] = []
    path = generate_report(result, spec, args.output, context=params, template=template, warnings=warnings)
    for message in warnings:
        print(tr("cli.warning", message=message), file=sys.stderr)
    _out(tr("cli.report_done", path=path))
    return EXIT_OK


def cmd_presets(args) -> int:
    from .reports import PRESETS, SECTION_BUILDERS
    from .reports.builders import report_title
    for name, spec in PRESETS.items():
        _out(f"{name:<22} {report_title(spec)}")
        if spec.designed:
            _out("    " + tr("cli.presets_designed", blocks=len(list(spec.nodes()))))
            continue
        _out("    " + tr("cli.presets_sections", sections=", ".join(s.kind for s in spec.sections)))
        required = [o.name for s in spec.sections for o in SECTION_BUILDERS[s.kind].options if o.required]
        if required:
            _out("    " + tr("cli.presets_params", params=", ".join(dict.fromkeys(required))))
    return EXIT_OK


def _param_text(param) -> str:
    if param.default is None:
        return f"{param.name} ({tr('cli.library_required')})"
    return f"{param.name} = {param.default}"


def _print_library(lib, project=None) -> None:
    where = tr("cli.library_standard") if lib.standard else str(lib.path)
    _out(tr("cli.library_head", name=lib.label, version=lib.version, where=where).replace("  ", " "))
    if lib.doc_types:
        _out(tr("cli.library_types"))
        for name, dt in lib.doc_types.items():
            _out(f"    {name:<24} {dt.role}")
            if dt.params:
                _out("      " + tr("cli.library_params", params=", ".join(_param_text(p) for p in dt.params.values())))
            if project is not None and name in project.doc_types:
                _out("      " + tr("cli.library_masked_project", name=name))
    if lib.checks:
        _out(tr("cli.library_checks"))
        for name, check in lib.checks.items():
            _out(f"    {name:<28} {check.kind} ({check.severity})" + (f" — {check.description}" if check.description else ""))


def cmd_library(args) -> int:
    """Bibliothèques d'un projet puis bibliothèque standard ; la standard seule sans projet."""
    from .core import library as libs
    if not args.project:
        _print_library(libs.standard_library())
        return EXIT_OK
    project = load_project(args.project)
    status = EXIT_OK
    for i, entry in enumerate(project.libraries):
        lib = project.loaded_libraries[i] if i < len(project.loaded_libraries) else None
        if lib is None:
            print(tr("cli.library_error", path=entry, error=project.library_errors.get(i, "")), file=sys.stderr)
            status = EXIT_ERROR
            continue
        _print_library(lib, project)
        for j, name, by in libs.masked(project):
            if j == i:
                _out(tr("cli.library_masked", name=name, by=by))
        _out()
    _print_library(libs.standard_library(), project)
    return status


def cmd_init(args) -> int:
    from .core.templates import project_template
    path = guard.atomic_write_text(Path(args.file), project_template(), overwrite=False)
    _out(tr("cli.init_done", path=path))
    return EXIT_OK


def cmd_junit2md(args) -> int:
    from .core.junit import junit_to_markdown, titles_from_project
    titles = None
    if args.project:                # documents déclarés protégés, même avec --force ; titres des cas
        project = load_project(args.project)
        guard.protect_project(project)
        titles = titles_from_project(project)
    template = None
    if args.template:               # gabarit d'entrée lu dans un fichier (champs {id}, {verdict}…)
        from .compat import read_text
        try:
            template = read_text(args.template)
        except OSError as exc:
            raise ReportError(tr("cli.template_unreadable", path=args.template, error=exc)) from exc
    path = junit_to_markdown(args.xml, args.output, args.id_pattern, template=template, title=args.title,
                             version=args.test_version, date=args.date, force=args.force, titles=titles)
    _out(tr("cli.junit_done", path=path))
    return EXIT_OK


def cmd_snapshot(args) -> int:
    from .core.impact import save_snapshot
    result = _analyse(args.project, not args.no_cache)
    guard.protect_project(result.project)
    path = save_snapshot(result, args.output)
    _out(tr("cli.snapshot_done", path=path, elements=element_count(result)))
    return EXIT_OK


def cmd_diff(args) -> int:
    from .core.impact import diff_snapshot, load_snapshot
    try:
        snapshot = load_snapshot(args.snapshot)
    except (OSError, *yaml_error_types()) as exc:
        raise ReportError(tr("report.error.snapshot", path=args.snapshot, error=exc)) from exc
    result = _analyse(args.project, not args.no_cache)
    diff = diff_snapshot(result, snapshot)
    _out(tr("cli.diff_title", path=args.snapshot, created=snapshot.get("created", "?")))
    if diff.empty and not diff.impacted:
        _out(tr("cli.diff_none"))
        return EXIT_OK
    groups = (("cli.diff_added", [_key(k) for k in diff.added]),
              ("cli.diff_removed", [_key(k) for k in diff.removed]),
              ("cli.diff_modified", [f"{_key(k)} ({', '.join(fields)})" for k, fields in diff.modified]),
              ("cli.diff_impacted", [_key(k) for k in diff.impacted]))
    for label, items in groups:
        _out(tr(label, count=len(items)))
        for item in items:
            _out(f"  {item}")
    return EXIT_OK


def cmd_gui(args) -> int:
    try:
        from .gui.app import main as gui_main
    except ImportError as exc:      # tkinter absent de l'interpréteur
        raise ReqtrackError(tr("cli.gui_unavailable", error=exc)) from exc
    return gui_main([args.project] if args.project else [])


# --------------------------------------------------------------------------- point d'entrée
def _configure_logging(verbose: bool) -> None:
    try:
        setup_logging(verbose)
    except (OSError, ReqtrackError):
        pass                        # journal indisponible : la commande s'exécute quand même
    for handler in list(logger.handlers):
        if getattr(handler, "_reqtrack_cli", False):
            logger.removeHandler(handler)
    if verbose:
        handler = logging.StreamHandler(sys.stderr)
        handler._reqtrack_cli = True  # type: ignore[attr-defined]
        handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(handler)


def robust_output() -> None:
    """Rend les sorties standard indépendantes de la page de code du système.

    Redirigées vers un fichier ou un tube, elles sont écrites en UTF-8. Sans cela, sous Windows,
    Python écrit en cp1252, et un titre ou un identifiant venu d'un document (« ≥ », « → »,
    idéogrammes) lève ``UnicodeEncodeError``. L'exécutable PyInstaller ignore en outre
    ``PYTHONIOENCODING``. Sur un terminal, l'encodage du terminal est conservé et les caractères
    non représentables sont remplacés. Un flux absent (exécutable fenêtré) ou remplacé sans
    ``reconfigure`` est laissé tel quel."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            if stream.isatty():
                reconfigure(errors="replace")
            else:
                reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):      # flux fermé, ou encodage déjà figé
            logger.debug("flux %r non reconfiguré", stream, exc_info=True)


def main(argv: list[str] | None = None) -> int:
    robust_output()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:       # --help, --version (0) ou erreur de syntaxe (2)
        return int(exc.code or 0) if isinstance(exc.code, int) else EXIT_ERROR
    _configure_logging(args.verbose)
    try:
        return args.func(args)
    except ReqtrackError as exc:
        logger.debug("commande %s en échec", args.command, exc_info=True)
        print(tr("cli.error", error=exc), file=sys.stderr)
        return EXIT_ERROR
    except OSError as exc:
        logger.debug("commande %s en échec", args.command, exc_info=True)
        name = getattr(exc, "filename", None) or ""
        message = tr("cli.io_error", path=name, error=exc.strerror or exc) if name else str(exc)
        print(tr("cli.error", error=message), file=sys.stderr)
        return EXIT_ERROR


def gui_entry() -> int:
    """Point d'entrée du script ``reqtrack-gui``."""
    return main(["gui", *sys.argv[1:2]])


if __name__ == "__main__":      # pragma: no cover
    sys.exit(main())
