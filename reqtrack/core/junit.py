"""Conversion d'un rapport JUnit XML en rapport de test Markdown (SDD_REQTRACK_FR_0410_a).

Les identifiants de cas de test sont cherchés par expression régulière dans
``classname::name`` et dans les valeurs des propriétés de chaque ``testcase``. Pour un
identifiant présent dans plusieurs cas, KO l'emporte sur NE qui l'emporte sur OK. Le fichier
produit est un nouveau document : il n'écrase un fichier existant qu'avec ``force``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path

from .. import guard
from ..errors import ReportError
from ..extractors.junit_ext import case_properties, case_verdict, iter_cases, parse_junit
from ..i18n import tr
from ..log import logger

VERDICTS = {"passed": "OK", "failed": "KO", "error": "KO", "skipped": "NE"}
PRIORITY = {"OK": 0, "NE": 1, "KO": 2}
DEFAULT_TEMPLATE = "[Résultat] {id} : {verdict}\n\n[Version] {version}\n\n[Date] {date}\n\n[Commentaire] {comment}\n"


@dataclass
class CaseResult:
    id: str
    verdict: str = "OK"
    cases: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    @property
    def comment(self) -> str:
        text = ", ".join(self.cases)
        return f"{text} ({'; '.join(self.messages)})" if self.messages else text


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
        verdict, message = case_verdict(case)
        mapped = VERDICTS[verdict]
        for ident in ids:
            res = results.setdefault(ident, CaseResult(ident))
            if not res.cases or PRIORITY[mapped] > PRIORITY[res.verdict]:
                res.verdict = mapped
            res.cases.append(name)
            if message:
                res.messages.append(message)
    return results


def render_markdown(results: dict[str, CaseResult], template: str | None = None, title: str | None = None,
                    version: str = "", date: str | None = None, source: str = "") -> str:
    template = template or DEFAULT_TEMPLATE
    date = date or _date.today().isoformat()
    ids = sorted(results, key=_natural)
    counts = {v: sum(1 for i in ids if results[i].verdict == v) for v in ("OK", "KO", "NE", "NA")}
    lines = [f"# {title or tr('junit.title')}", "", tr("junit.intro", source=source, date=date), "",
             f"## {tr('junit.summary')}", "", "| Cas | OK | KO | NE | NA |", "|---|---|---|---|---|",
             f"| {len(ids)} | {counts['OK']} | {counts['KO']} | {counts['NE']} | {counts['NA']} |", "",
             f"## {tr('junit.results')}", ""]
    out = "\n".join(lines)
    for ident in ids:
        r = results[ident]
        try:
            block = template.format(id=ident, verdict=r.verdict, version=version, date=date,
                                    cases=", ".join(r.cases), message="; ".join(r.messages), comment=r.comment)
        except (KeyError, IndexError, ValueError) as exc:
            raise ReportError(tr("junit.template", error=exc)) from exc
        out += "\n" + block.rstrip("\n") + "\n"
    return out


def junit_to_markdown(xml_path: str | Path, out_path: str | Path, id_pattern: str, template: str | None = None,
                      title: str | None = None, version: str = "", date: str | None = None,
                      force: bool = False) -> Path:
    """Convertit ``xml_path`` en rapport Markdown ``out_path`` ; retourne le chemin produit."""
    results = collect_results(xml_path, id_pattern)
    text = render_markdown(results, template, title, version, date, Path(xml_path).name)
    with guard.open_output(out_path, "w", overwrite=force, encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    logger.info("rapport JUnit converti : %s → %s (%d identifiants)", xml_path, out_path, len(results))
    return Path(out_path)
