"""Conversion d'un rapport JUnit XML en rapport de test Markdown (SDD_REQTRACK_FR_0410_a).

Les identifiants de cas de test sont cherchés par expression régulière dans
``classname::name`` et dans les valeurs des propriétés de chaque ``testcase``. Chaque
identifiant reçoit un verdict ``PASS`` ou ``FAIL`` : il est ``PASS`` seulement si tous les cas
JUnit qui le citent ont réussi ; un échec, une erreur ou un cas ignoré (non exécuté) le rend
``FAIL``, et la justification réunit les messages de ces cas. Chaque entrée du rapport suit le
gabarit ::

    [Test] <identifiant> : <titre>        (titre facultatif)
    [Resultat] PASS|FAIL
    [Justification] <texte>               (seulement si FAIL)

Le fichier produit est un nouveau document : il n'écrase un fichier existant qu'avec ``force``,
et jamais un document déclaré dans un projet (garde).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path

from .. import guard
from ..errors import ReqtrackError, ReportError
from ..extractors.junit_ext import case_properties, case_verdict, iter_cases, parse_junit
from ..i18n import tr
from ..log import logger

PASS, FAIL = "PASS", "FAIL"
VERDICTS = {"passed": PASS, "failed": FAIL, "error": FAIL, "skipped": FAIL}
DEFAULT_TEMPLATE = "[Test] {id}{title_suffix}\n\n[Resultat] {verdict}\n{justification_block}"


MAX_MESSAGE = 240


def _one_line(text: str, limit: int = 0) -> str:
    text = " ".join(text.split())
    return text[: limit - 1].rstrip() + "…" if limit and len(text) > limit else text


@dataclass
class CaseResult:
    id: str
    verdict: str = PASS
    cases: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def add(self, name: str, outcome: str, message: str) -> None:
        self.cases.append(name)
        message = _one_line(message, MAX_MESSAGE)
        if message:
            self.messages.append(message)
        if VERDICTS[outcome] == FAIL:
            self.verdict = FAIL
            label = tr(f"junit.outcome.{outcome}")
            prefix = re.match(rf"{re.escape(label)}\s*(?::\s*|$)", message, re.IGNORECASE)
            if prefix:                                            # libellé déjà en tête du message
                message = message[prefix.end():]
            self.reasons.append(f"{label} : {message} ({name})" if message else f"{label} ({name})")

    @property
    def justification(self) -> str:
        """Texte d'une ligne justifiant un ``FAIL`` (vide pour ``PASS``)."""
        return "; ".join(self.reasons)


def _natural(value: str) -> list:
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", value)]


def collect_results(xml_path: str | Path, id_pattern: str) -> dict[str, CaseResult]:
    """Verdict agrégé par identifiant (lecture seule du fichier JUnit)."""
    try:
        pattern = re.compile(id_pattern)
    except re.error as exc:
        raise ReportError(tr("junit.regex", error=exc)) from exc
    results: dict[str, CaseResult] = {}
    for _suite, case in iter_cases(parse_junit(Path(xml_path))):
        name = f"{case.get('classname', '')}::{case.get('name', '')}"
        texts = [name] + [value for _, value in case_properties(case)]
        ids = list(dict.fromkeys(m.group("id") if "id" in pattern.groupindex else m.group(0)
                                 for text in texts for m in pattern.finditer(text)))
        outcome, message = case_verdict(case)
        for ident in ids:
            results.setdefault(ident, CaseResult(ident)).add(name, outcome, message)
    return results


def titles_from_project(project) -> dict[str, str]:
    """Titres des cas de test (documents de rôle ``test``) d'un projet, lus sans cache ni écriture."""
    from ..extractors import extract
    from .capture import capture
    titles: dict[str, str] = {}
    from .library import document_types
    types = document_types(project)
    for doc in project.documents:
        dt = types.get(doc.alias)
        if dt is None or dt.role != "test":
            continue
        try:
            source = extract(project.resolve_path(doc), dt.extractor_options, dt.extractor)
            elements = capture(source, doc.alias, dt)
        except ReqtrackError as exc:
            logger.warning("titres non lus dans %s : %s", doc.alias, exc)
            continue
        titles.update({k: v for k, v in titles_of(elements).items() if k not in titles})
    return titles


def titles_of(elements) -> dict[str, str]:
    """Titre de chaque élément (premier rencontré), sur une ligne."""
    titles: dict[str, str] = {}
    for e in elements:
        if e.title:
            titles.setdefault(e.id, _one_line(e.title))
    return titles


def render_markdown(results: dict[str, CaseResult], template: str | None = None, title: str | None = None,
                    version: str = "", date: str | None = None, source: str = "",
                    titles: dict[str, str] | None = None) -> str:
    template = template or DEFAULT_TEMPLATE
    date = date or _date.today().isoformat()
    titles = titles or {}
    ids = sorted(results, key=_natural)
    counts = {v: sum(1 for i in ids if results[i].verdict == v) for v in (PASS, FAIL)}
    lines = [f"# {title or tr('junit.title')}", "", tr("junit.intro", source=source, date=date), ""]
    if version:
        lines += [tr("junit.version", version=version), ""]
    lines += [f"## {tr('junit.summary')}", "", f"| Cas | {PASS} | {FAIL} |", "|---|---|---|",
              f"| {len(ids)} | {counts[PASS]} | {counts[FAIL]} |", "", f"## {tr('junit.results')}", ""]
    out = "\n".join(lines)
    for ident in ids:
        r = results[ident]
        case_title = _one_line(titles.get(ident, ""))
        justification = r.justification
        try:
            block = template.format(
                id=ident, title=case_title, title_suffix=f" : {case_title}" if case_title else "",
                verdict=r.verdict, version=version, date=date, cases=", ".join(r.cases),
                message="; ".join(r.messages), justification=justification,
                justification_block=f"\n[Justification] {justification}\n" if r.verdict == FAIL else "")
        except (KeyError, IndexError, ValueError) as exc:
            raise ReportError(tr("junit.template", error=exc)) from exc
        out += "\n" + block.rstrip("\n") + "\n"
    return out


def junit_to_markdown(xml_path: str | Path, out_path: str | Path, id_pattern: str, template: str | None = None,
                      title: str | None = None, version: str = "", date: str | None = None,
                      force: bool = False, titles: dict[str, str] | None = None) -> Path:
    """Convertit ``xml_path`` en rapport Markdown ``out_path`` ; retourne le chemin produit."""
    results = collect_results(xml_path, id_pattern)
    text = render_markdown(results, template, title, version, date, Path(xml_path).name, titles)
    with guard.open_output(out_path, "w", overwrite=force, encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    logger.info("rapport JUnit converti : %s → %s (%d identifiants)", xml_path, out_path, len(results))
    return Path(out_path)
