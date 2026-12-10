"""Campagne de tests de REQTRACK, niveau par niveau.

Usage : python docs/run_campaign.py [--update-docs] [--levels unit,integration,validation,acceptance]
                                   [--portabilite EXÉCUTION|RÉPERTOIRE]
       python docs/run_campaign.py --resume-junit build/junit.xml   (étape du workflow Portabilité)

Pour chaque niveau : exécution de pytest (rapport JUnit ``build/campagne/junit_<niveau>.xml``,
captures d'écran des démonstrations dans ``build/campagne/captures``), puis conversion par
``reqtrack junit2md`` en rapport Markdown ``build/campagne/RT<x>.md`` (titres des cas repris des
plans). Avec ``--update-docs``, la partie résultats des rapports ``docs/RT<x>_REQTRACK.md`` est
remplacée par celle de la campagne ; l'en-tête d'identification est conservé (date, version du
logiciel et statut mis à jour) et leur version DOCX est régénérée. Le bilan de vérification et
de validation (``docs/bilan_vv.yaml``) est enfin produit en HTML, DOCX et XLSX dans ``build/``.

Avec ``--portabilite``, les résultats du workflow « Portabilité » complètent le cas
TA_REQTRACK_0008_a. Chaque poste du workflow écrit dans son journal le résumé de son rapport JUnit
(``--resume-junit``, ligne ``REQTRACK-JUNIT {…}``). Le script lit ces résumés par
``gh run view <exécution> --log``, ou dans un répertoire d'artefacts
``junit-<système>-latest-<python>/junit.xml`` téléchargés par ``gh run download``. Chaque poste
fournit le verdict de son propre volet, et un poste dont un essai échoue rend son volet en échec.
Par volet, l'échec l'emporte sur la réussite, qui l'emporte sur la non-exécution.

Script de développeur : c'est lui, et non REQTRACK, qui réécrit les rapports de ``docs/`` ;
REQTRACK ne modifie jamais un document déclaré. Les essais de l'interface graphique demandent un
affichage : sur un poste sans écran, lancer le script sous ``xvfb-run``.
"""
from __future__ import annotations

import argparse
import datetime
import json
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


# --------------------------------------------------------------------------- portabilité (CI)
PORTABILITY = "test_TA_REQTRACK_0008_a_portability"
PLATFORM_LABELS = {"linux": "Linux", "win32": "Windows", "darwin": "macOS"}
CI_OS = {"ubuntu": "linux", "windows": "win32", "macos": "darwin"}
CI_ARTIFACT = re.compile(r"junit-(?P<os>ubuntu|windows|macos)-[\w.]+-(?P<python>3\.\d+)")
RANK = {"failed": 3, "passed": 2, "skipped": 1}
SUMMARY_TAG = "REQTRACK-JUNIT"
SUMMARY_LINE = re.compile(SUMMARY_TAG + r" (\{.*\})\s*$", re.M)


def case_state(case: ET.Element) -> str:
    if case.find("failure") is not None or case.find("error") is not None:
        return "failed"
    return "skipped" if case.find("skipped") is not None else "passed"


def current_platform() -> tuple[str, str]:
    platform_id = next((p for p in PLATFORM_LABELS if sys.platform.startswith(p)), sys.platform)
    return platform_id, f"{sys.version_info.major}.{sys.version_info.minor}"


def junit_summary(xml: Path, platform_id: str, python: str) -> dict:
    """Résumé du rapport JUnit d'un poste : compteurs, état de son volet de TA_0008, essais en
    échec (hors TA_0008) et propriétés (temps de réponse mesurés)."""
    summary = {"platform": platform_id, "python": python}
    if not xml.is_file():
        summary["error"] = "rapport JUnit absent"
        return summary
    root = ET.parse(xml).getroot()
    cases = list(root.iter("testcase"))
    own = f"{PORTABILITY}[{platform_id}-{python}]"
    summary.update(counts=junit_counts(xml),
                   own=next((case_state(c) for c in cases if c.get("name") == own), "skipped"),
                   failing=[c.get("name") for c in cases
                            if case_state(c) == "failed" and not c.get("name", "").startswith(PORTABILITY)],
                   properties={p.get("name"): p.get("value") for p in root.iter("property")})
    return summary


def summary_line(xml: Path) -> str:
    """Ligne écrite dans le journal du poste par ``--resume-junit`` (ASCII, une seule ligne)."""
    return f"{SUMMARY_TAG} " + json.dumps(junit_summary(xml, *current_platform()), ensure_ascii=True, sort_keys=True)


def summaries_from_log(text: str) -> list[dict]:
    """Résumés trouvés dans le journal d'une exécution du workflow, un par poste."""
    found = {}
    for match in SUMMARY_LINE.finditer(text):
        try:                            # le motif peut aussi figurer dans une sortie d'essai citée
            summary = json.loads(match.group(1))
        except ValueError:
            continue
        if isinstance(summary, dict) and {"platform", "python"} <= summary.keys():
            found[(summary["platform"], summary["python"])] = summary
    return [found[key] for key in sorted(found)]


def run_record(summary: dict) -> dict:
    """Verdict d'un poste pour son propre volet de TA_0008."""
    platform_id, python = summary["platform"], summary["python"]
    name = PLATFORM_LABELS.get(platform_id, platform_id)
    record = {"case": f"{PORTABILITY}[{platform_id}-{python}]", "label": f"{name} {python}", "message": "",
              "counts": summary.get("counts", dict.fromkeys(("tests", "failures", "errors", "skipped"), 0)),
              "properties": summary.get("properties", {})}
    failing = summary.get("failing", [])
    if "error" in summary:
        record.update(state="failed", message=f"{summary['error']} sur {name} avec Python {python}")
    elif failing:
        record.update(state="failed", message=f"{len(failing)} essai(s) en échec sur {name} avec Python {python} : "
                      + ", ".join(failing[:5]) + (" …" if len(failing) > 5 else ""))
    else:
        record["state"] = summary["own"]
        if record["state"] == "failed":
            record["message"] = f"volet {name} avec Python {python} en échec"
    return record


def gh_json(*args: str) -> dict:
    return json.loads(gh(*args))


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def ci_runs(source: str) -> tuple[list[dict], dict]:
    """Postes de l'intégration continue et description de l'exécution.

    ``source`` est soit le numéro d'une exécution du workflow « Portabilité », dont les journaux
    sont lus par ``gh run view --log``, soit un répertoire d'artefacts
    ``junit-<système>-latest-<python>/junit.xml`` (``gh run download``) avec ``run.json`` facultatif."""
    if source.isdigit():
        summaries = summaries_from_log(gh("run", "view", source, "--log"))
        info = gh_json("run", "view", source, "--json", "databaseId,headSha,createdAt,url,conclusion")
    else:
        directory = Path(source)
        summaries = []
        for xml in sorted(directory.glob("junit-*/junit.xml")):
            match = CI_ARTIFACT.fullmatch(xml.parent.name)
            if match:
                summaries.append(junit_summary(xml, CI_OS[match["os"]], match["python"]))
        info = json.loads((directory / "run.json").read_text(encoding="utf-8")) \
            if (directory / "run.json").is_file() else {}
    order = list(PLATFORM_LABELS)
    summaries.sort(key=lambda s: (order.index(s["platform"]) if s["platform"] in order else len(order), s["python"]))
    return [run_record(s) for s in summaries], info


def merge_portability(xml: Path, runs: list[dict]) -> list[str]:
    """Reporte dans le JUnit d'acceptation le verdict de chaque poste pour son volet de TA_0008.
    Par volet, l'échec l'emporte sur la réussite, qui l'emporte sur la non-exécution."""
    tree = ET.parse(xml)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    cases = {c.get("name"): c for s in suites for c in s.iter("testcase")}
    merged = []
    for run_ in runs:
        case = cases.get(run_["case"])
        if case is None or RANK[run_["state"]] <= RANK[case_state(case)]:
            continue
        for child in [c for c in case if c.tag in ("failure", "error", "skipped")]:
            case.remove(child)
        if run_["state"] == "failed":
            ET.SubElement(case, "failure", message=run_["message"]).text = run_["message"]
        merged.append(f"{run_['case']} : {run_['state']} ({run_['label']})")
    for suite in suites:
        states = [case_state(c) for c in suite.iter("testcase")]
        suite.set("tests", str(len(states)))
        suite.set("failures", str(states.count("failed")))
        suite.set("errors", "0")
        suite.set("skipped", str(states.count("skipped")))
    tree.write(xml, encoding="utf-8", xml_declaration=True)
    return merged


def portability_note(info: dict, runs: list[dict]) -> str:
    """Phrase de synthèse du rapport RTA décrivant les postes de l'intégration continue."""
    origin = "workflow GitHub Actions « Portabilité »"
    if info:
        origin += (f", exécution {info.get('databaseId')} du {str(info.get('createdAt', ''))[:10]}"
                   f" sur le commit {str(info.get('headSha', ''))[:7]}")
    postes = "; ".join(
        f"{r['label']} : {r['counts']['tests']} essais, {r['counts']['failures'] + r['counts']['errors']} en échec"
        for r in runs)
    worst = ", ".join(f"{r['label']} {r['properties']['TV_0270_pire_evenement_ms']} ms"
                      for r in runs if "TV_0270_pire_evenement_ms" in r["properties"])
    note = f" Le cas TA_REQTRACK_0008_a est complété par l'intégration continue ({origin}) : {postes}."
    if worst:
        note += (" Pire événement de l'interface pendant l'analyse du projet volumineux (TV_REQTRACK_0270_a) : "
                 f"{worst}.")
    return note


def update_report(level: str, generated: Path, xml: Path, date: str, version: str, note: str = "") -> Path:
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
               f"tous ses essais réussissent, FAIL sinon (échec ou essai non exécuté), avec la justification.{note}")
    results = results.replace("## 2. Synthèse\n", f"## 2. Synthèse\n\n{context}\n", 1)
    target.write_text(header + "\n\n" + results.rstrip("\n") + "\n", encoding="utf-8")
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update-docs", action="store_true", help="remplacer les résultats des rapports de docs/")
    parser.add_argument("--levels", default=",".join(LEVELS))
    parser.add_argument("--portabilite", metavar="EXÉCUTION|RÉPERTOIRE",
                        help="numéro d'exécution du workflow Portabilité, ou répertoire de ses artefacts JUnit")
    parser.add_argument("--resume-junit", type=Path, metavar="FICHIER",
                        help="écrire le résumé du rapport JUnit de ce poste (étape du workflow) et s'arrêter")
    args = parser.parse_args(argv)
    if args.resume_junit:
        print(summary_line(args.resume_junit), flush=True)
        return 0
    runs, info = [], {}
    if args.portabilite:
        try:
            runs, info = ci_runs(args.portabilite)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            parser.error(f"résultats de l'intégration continue illisibles ({args.portabilite}) : {exc}")
        if not runs:
            parser.error(f"aucun résultat de poste dans {args.portabilite}")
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
        note = ""
        if level == "acceptance" and runs:
            for line in merge_portability(xml, runs):
                print("portabilité :", line)
            note = portability_note(info, runs)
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
            print("mis à jour :", update_report(level, generated, xml, date, __version__, note).relative_to(ROOT))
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
