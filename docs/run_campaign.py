"""Campagne de tests de REQTRACK, niveau par niveau.

Usage : python docs/run_campaign.py [--update-docs] [--levels unit,integration,validation,acceptance]

Pour chaque niveau : exécution de pytest (rapport JUnit ``build/campagne/junit_<niveau>.xml``,
captures d'écran des démonstrations dans ``build/campagne/captures``), puis conversion par
``reqtrack junit2md`` en rapport Markdown ``build/campagne/RT<x>.md`` (titres des cas repris des
plans). Avec ``--update-docs``, la partie résultats des rapports ``docs/RT<x>_REQTRACK.md`` est
remplacée par celle de la campagne ; l'en-tête d'identification est conservé (date, version du
logiciel et statut mis à jour) et leur version DOCX est régénérée. Le bilan de vérification et
de validation (``docs/bilan_vv.yaml``) est enfin produit en HTML, DOCX et XLSX dans ``build/``.

Script de développeur : c'est lui, et non REQTRACK, qui réécrit les rapports de ``docs/`` ;
REQTRACK ne modifie jamais un document déclaré. Les essais de l'interface graphique demandent un
affichage : sur un poste sans écran, lancer le script sous ``xvfb-run``.
"""
from __future__ import annotations

import argparse
import datetime
import os
import platform
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
OUT = ROOT / "build" / "campagne"
PROJECT = DOCS / "reqtrack_docs.rqtk.yaml"
LEVELS = {  # répertoire : (lettre du niveau, rapport, titre)
    "unit": ("U", "RTU", "Rapport de tests unitaires (RTU)"),
    "integration": ("I", "RTI", "Rapport de tests d'intégration (RTI)"),
    "validation": ("V", "RTV", "Rapport de tests de validation (RTV)"),
    "acceptance": ("A", "RTA", "Rapport de tests d'acceptation (RTA)"),
}
EXECUTION = {
    "unit": "automatisée (pytest).",
    "integration": "automatisée (pytest), interface graphique pilotée sous affichage virtuel.",
    "validation": "automatisée (pytest) ; démonstrations pilotées dans l'interface graphique sous affichage "
                  "virtuel, avec captures d'écran ; inspections automatisées du dépôt.",
    "acceptance": "automatisée (pytest) ; parcours de l'utilisateur pilotés dans l'interface graphique et la "
                  "ligne de commande sur des copies de la documentation et de l'exemple, avec captures d'écran.",
}


def run(cmd: list, env: dict) -> int:
    print("$", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(list(map(str, cmd)), cwd=ROOT, env=env).returncode


def junit_counts(xml: Path) -> dict[str, int]:
    root = ET.parse(xml).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    keys = ("tests", "failures", "errors", "skipped")
    return {k: sum(int(s.get(k, 0)) for s in suites) for k in keys}


def update_report(level: str, generated: Path, xml: Path, date: str, version: str) -> Path:
    """Remplace les sections résultats de ``docs/RT<x>_REQTRACK.md`` par celles de la campagne."""
    letter, report, _title = LEVELS[level]
    target = DOCS / f"{report}_REQTRACK.md"
    header = target.read_text(encoding="utf-8").split("\n## 2.", 1)[0].rstrip("\n")
    counts = junit_counts(xml)
    status = "Campagne exécutée"
    header = re.sub(r"^\| Date \|.*$", f"| Date | {date} |", header, flags=re.M)
    header = re.sub(r"^\| Version du logiciel \|.*$", f"| Version du logiciel | {version} |", header, flags=re.M)
    header = re.sub(r"^\| Statut \|.*$", f"| Statut | {status} |", header, flags=re.M)
    header = re.sub(r"Exécution : .*$", f"Exécution : {EXECUTION[level]}", header, flags=re.M)
    body = generated.read_text(encoding="utf-8")
    intro = body.split("\n## ", 1)[0].split("\n", 1)[1].strip()          # phrase d'origine du rapport
    results = "## " + body.split("\n## ", 1)[1]
    results = results.replace("## Synthèse", "## 2. Synthèse", 1).replace("\n## Résultats", "\n## 3. Résultats", 1)
    passed = counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"]
    context = (f"{intro} Campagne du {date} : {counts['tests']} essais pytest du répertoire `tests/{level}` "
               f"({passed} réussis, {counts['failures'] + counts['errors']} en échec, {counts['skipped']} non "
               f"exécutés), Python {platform.python_version()} sous {platform.system()}. Un cas est PASS si "
               f"tous ses essais réussissent, FAIL sinon (échec ou essai non exécuté), avec la justification.")
    results = results.replace("## 2. Synthèse\n", f"## 2. Synthèse\n\n{context}\n", 1)
    target.write_text(header + "\n\n" + results.rstrip("\n") + "\n", encoding="utf-8")
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update-docs", action="store_true", help="remplacer les résultats des rapports de docs/")
    parser.add_argument("--levels", default=",".join(LEVELS))
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from reqtrack import __version__
    date = datetime.date.today().isoformat()
    OUT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, REQTRACK_SHOTS=str(OUT / "captures"), PYTHONIOENCODING="utf-8",
               PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    summary = []
    for level in args.levels.split(","):
        letter, report, title = LEVELS[level]
        xml = OUT / f"junit_{level}.xml"
        code = run([sys.executable, "-m", "pytest", f"tests/{level}", "-q", "-p", "no:cacheprovider",
                    f"--junitxml={xml}", "-o", "junit_family=xunit2"], env)
        generated = OUT / f"{report}.md"
        convert = run([sys.executable, "-m", "reqtrack", "junit2md", xml, "-o", generated, "--id-pattern",
                       rf"T{letter}_REQTRACK_\d{{4}}_[a-z]", "--project", PROJECT, "--title", f"REQTRACK — {title}",
                       "--version", __version__, "--date", date, "--force"], env)
        if convert != 0:
            return convert
        text = generated.read_text(encoding="utf-8")
        verdicts = re.findall(r"^\[Resultat\] (PASS|FAIL)$", text, re.M)
        summary.append((level, code, verdicts.count("PASS"), verdicts.count("FAIL"), junit_counts(xml)))
        if args.update_docs:
            print("mis à jour :", update_report(level, generated, xml, date, __version__).relative_to(ROOT))
    if args.update_docs:
        run([sys.executable, DOCS / "build_docx.py",
             *[DOCS / f"{LEVELS[level][1]}_REQTRACK.md" for level in args.levels.split(",")]], env)
    for fmt in ("html", "docx", "xlsx"):                   # bilan V&V (lecture seule des documents)
        code = run([sys.executable, "-m", "reqtrack", "report", PROJECT, "--spec", DOCS / "bilan_vv.yaml",
                    "--format", fmt, "-o", ROOT / "build" / f"bilan_vv.{fmt}"], env)
        if code != 0:
            return code
    for level, code, ok, ko, counts in summary:
        print(f"{level:12} pytest={code}  essais={counts['tests']} échecs={counts['failures'] + counts['errors']} "
              f"non exécutés={counts['skipped']}  cas PASS={ok} FAIL={ko}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
