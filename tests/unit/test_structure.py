"""TU_REQTRACK_0060_a — inspection automatisée de l'organisation du code et des tests."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "reqtrack"
TEST_NAME = re.compile(r"^test_T(?P<level>[UIVA])_REQTRACK_\d{4}_[a-z]_\w+$")
LEVEL_OF_DIR = {"unit": "U", "integration": "I", "validation": "V", "acceptance": "A"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_TU_REQTRACK_0060_a_no_tkinter_outside_gui():
    for path in PKG.rglob("*.py"):
        if "gui" in path.relative_to(PKG).parts:
            continue
        assert "tkinter" not in _imports(path), path


def test_TU_REQTRACK_0060_a_platform_checks_only_in_system():
    for path in PKG.rglob("*.py"):
        if path.name == "system.py":
            continue
        assert "sys.platform" not in path.read_text(encoding="utf-8"), path


def test_TU_REQTRACK_0060_a_packaging():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.12"' in text
    assert 'reqtrack = "reqtrack.cli:main"' in text
    for sub in ("core", "extractors"):
        assert (PKG / sub / "__init__.py").is_file()


def test_TU_REQTRACK_0060_a_python_too_old():
    """Sous un Python antérieur à 3.12 (version simulée), le paquet s'arrête avec un message explicite au lieu
    de l'erreur de syntaxe d'un de ses modules."""
    import subprocess
    import sys
    code = "import sys; sys.version_info = (3, 10, 20, 'final', 0); import reqtrack.cli"
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 1 and run.stdout == ""
    assert "REQTRACK nécessite Python 3.12 ou supérieur" in run.stderr and "3.10.20" in run.stderr, run.stderr
    assert "Traceback" not in run.stderr


def test_TU_REQTRACK_0060_a_test_naming_convention():
    """Chaque fonction de test porte l'identifiant d'un cas du niveau de son répertoire
    (TU : unit, TI : integration, TV : validation, TA : acceptance)."""
    found = set()
    for path in (ROOT / "tests").rglob("test_*.py"):
        level = LEVEL_OF_DIR[path.relative_to(ROOT / "tests").parts[0]]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                m = TEST_NAME.match(node.name)
                assert m and m.group("level") == level, f"{path.name}::{node.name}"
                found.add(level)
    assert found == set(LEVEL_OF_DIR.values())


# --------------------------------------------------------------------------- campagne : portabilité
def _campaign():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_campaign", ROOT / "docs" / "run_campaign.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _junit(path: Path, cases, properties=None) -> Path:
    """Rapport JUnit synthétique (format pytest xunit2) : ``cases`` = [(nom, état)]."""
    import xml.etree.ElementTree as ET
    root = ET.Element("testsuites", name="pytest tests")
    suite = ET.SubElement(root, "testsuite", name="pytest", tests=str(len(cases)), errors="0",
                          failures=str(sum(s == "failed" for _, s in cases)),
                          skipped=str(sum(s == "skipped" for _, s in cases)))
    if properties:
        props = ET.SubElement(suite, "properties")
        for name, value in properties.items():
            ET.SubElement(props, "property", name=name, value=str(value))
    for name, state in cases:
        case = ET.SubElement(suite, "testcase", classname="tests.x", name=name, time="0.1")
        if state != "passed":
            ET.SubElement(case, "failure" if state == "failed" else "skipped", message=state)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return path


def test_TU_REQTRACK_0060_a_campaign_portability_merge(tmp_path, capsys):
    import json
    import pytest
    rc = _campaign()
    volets = [(p, v) for p in ("linux", "win32") for v in ("3.12",)]
    names = {pv: f"{rc.PORTABILITY}[{pv[0]}-{pv[1]}]" for pv in volets}
    ci = tmp_path / "ci"
    for os_name, platform_id in rc.CI_OS.items():          # un artefact par poste, chacun son volet
        for python in ("3.12",):
            cases = [(names[pv], "passed" if pv == (platform_id, python) else "skipped") for pv in volets]
            cases.append(("test_TU_REQTRACK_0010_a_ok", "passed"))
            if (platform_id, python) == ("win32", "3.12"):
                cases.append(("test_TV_REQTRACK_0270_a_lent", "failed"))
            _junit(ci / f"junit-{os_name}-latest-{python}" / "junit.xml", cases,
                   {"TV_0270_pire_evenement_ms": 12.5})
    (ci / "run.json").write_text(json.dumps({"databaseId": 4242, "createdAt": "2026-12-10T08:56:34Z",
                                             "headSha": "01bc46b231df"}), encoding="utf-8")
    runs, info = rc.ci_runs(str(ci))
    states = {r["case"]: r["state"] for r in runs}
    assert states == {n: ("failed" if pv == ("win32", "3.12") else "passed") for pv, n in names.items()}
    failed = next(r for r in runs if r["state"] == "failed")
    assert "Windows avec Python 3.12" in failed["message"] and "test_TV_REQTRACK_0270_a_lent" in failed["message"]
    # fusion dans le JUnit d'acceptation local : l'échec l'emporte sur la réussite, la réussite sur
    # la non-exécution ; un échec local n'est pas effacé par une réussite du poste
    local = _junit(tmp_path / "junit_acceptance.xml",
                   [(names[pv], "failed" if pv == ("linux", "3.12") else "skipped") for pv in volets]
                   + [("test_TA_REQTRACK_0001_a_ok", "passed")])
    merged = rc.merge_portability(local, runs)
    assert len(merged) == 1 and not any("linux-3.12" in line for line in merged)
    assert rc.junit_counts(local) == {"tests": 3, "failures": 2, "errors": 0, "skipped": 0}
    note = rc.portability_note(info, runs)
    assert "exécution 4242 du 2026-12-10 sur le commit 01bc46b" in note
    assert "Windows 3.12 : 4 essais, 1 en échec" in note and "Linux 3.12 12.5 ms" in note
    assert [r["label"] for r in runs] == ["Linux 3.12", "Windows 3.12"]
    # résumé écrit dans le journal d'un poste puis relu depuis le journal de l'exécution
    xml = ci / "junit-ubuntu-latest-3.12" / "junit.xml"
    line = rc.summary_line(xml)
    assert line.startswith("REQTRACK-JUNIT {") and line.isascii() and "\n" not in line
    assert rc.summaries_from_log(line) == [rc.junit_summary(xml, *rc.current_platform())]

    def logged(job, summary):
        return f"essais ({job})\tSynthèse JUnit\t2026-12-10T09:00:00.1Z REQTRACK-JUNIT {json.dumps(summary)}\r\n"
    log = (logged("ubuntu-latest, 3.12", rc.junit_summary(xml, "linux", "3.12"))
           + logged("windows-latest, 3.12", rc.junit_summary(tmp_path / "absent.xml", "win32", "3.12"))
           + 'essais (windows-latest, 3.12)\tEssais\t2026-12-10T09:00:00.3Z E   assert x.startswith("REQTRACK-JUNIT {") '
             'and "{y}"\n'                                     # sortie d'essai citant le motif : ignorée
           + "essais (windows-latest, 3.12)\tEssais\t2026-12-10T09:00:00.4Z REQTRACK-JUNIT {\"x\": 1}\n")
    summaries = rc.summaries_from_log(log)
    assert [(s["platform"], s["python"]) for s in summaries] == [("linux", "3.12"), ("win32", "3.12")]
    assert summaries[0] == rc.junit_summary(xml, "linux", "3.12") and summaries[0]["own"] == "passed"
    missing = rc.run_record(summaries[1])
    assert missing["state"] == "failed" and missing["message"] == "rapport JUnit absent sur Windows avec Python 3.12"
    # ligne de commande : --resume-junit écrit la ligne ; un répertoire sans rapport est refusé
    assert rc.main(["--resume-junit", str(xml)]) == 0 and capsys.readouterr().out.strip() == line
    with pytest.raises(SystemExit) as exc:
        rc.main(["--portabilite", str(tmp_path / "vide")])
    assert exc.value.code == 2 and "aucun résultat" in capsys.readouterr().err
