"""TU_REQTRACK_0340_a — ligne de commande : sous-commandes, codes de sortie, messages."""
from __future__ import annotations

import hashlib
import io
import logging
import os
import runpy
import subprocess
import sys

import pytest

from reqtrack import cli
from reqtrack.core.checks import CHECKS
from reqtrack.core.project_io import load_project, save_project, validate_project
from reqtrack.i18n import tr
from reqtrack.log import logger

UP = """
# Haut
[R] UP_1 : Premier
[R] UP_2 : Second
"""
DOWN = """
# Bas
[R] DOWN_1 : Bas
[S] UP_1
"""
DOWN_UNKNOWN = """
# Bas
[R] DOWN_1 : Bas
[S] UP_1, UP_9
"""


@pytest.fixture
def project_file(make_project):
    """Mini-projet enregistré : UP_2 non couvert (avertissement), aucune erreur."""
    def _make(down: str = DOWN, reports=()):
        project = make_project({"UP": ("REQ", UP), "DOWN": ("REQ", down)}, links=[("DOWN", "UP", "couvre")])
        project.reports = list(reports)
        return save_project(project, project.base_dir / "mini.rqtk.yaml")
    return _make


def run(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- analyse
def test_TU_REQTRACK_0340_a_analyse_and_thresholds(capsys, project_file):
    path = project_file()
    code, out, err = run(capsys, "analyse", path)
    assert code == 0 and err == ""
    assert "Projet : Mini 1 — 2 documents, 3 éléments" in out
    assert "Couverture :" in out
    line = next(l for l in out.splitlines() if "DOWN>UP" in l)
    assert "couvre" in line and "1/2" in line and "50.0 %" in line
    assert "Anomalies : 0 erreur(s), 1 avertissement(s), 0 information(s)" in out
    assert "[warning] UP:UP_2 uncovered" in out and "(l. 3)" in out

    code, out, _ = run(capsys, "analyse", path, "--fail-on", "warning")
    assert code == 1 and "Seuil « warning » atteint" in out
    assert run(capsys, "analyse", path, "--fail-on", "info")[0] == 1
    assert run(capsys, "analyse", path, "--fail-on", "never")[0] == 0

    code, out, _ = run(capsys, "analyse", path, "--quiet", "--no-cache")
    assert code == 0 and "Couverture" not in out and "[warning]" not in out
    assert out.count("\n") == 2


def test_TU_REQTRACK_0340_a_analyse_default_threshold_from_project(capsys, project_file):
    path = project_file(DOWN_UNKNOWN)
    code, out, _ = run(capsys, "analyse", path)
    assert code == 1 and "[error] DOWN:DOWN_1 unknown_reference" in out
    text = path.read_text(encoding="utf-8").replace("fail_on: error", "fail_on: never")
    path.write_text(text, encoding="utf-8")
    assert run(capsys, "analyse", path)[0] == 0


# --------------------------------------------------------------------------- erreurs d'usage
@pytest.mark.parametrize("argv", [[], ["inconnue"], ["analyse"], ["analyse", "p", "--fail-on", "fatal"],
                                  ["junit2md", "x.xml"], ["snapshot", "p"]])
def test_TU_REQTRACK_0340_a_usage_errors(capsys, argv):
    code, out, err = run(capsys, *argv)
    assert code == 2 and "usage: reqtrack" in err


def test_TU_REQTRACK_0340_a_help_and_version(capsys):
    code, out, _ = run(capsys, "--help")
    assert code == 0 and "analyse" in out and "junit2md" in out and "gui" in out
    code, out, _ = run(capsys, "--version")
    assert code == 0 and out.startswith("reqtrack ")


class _Terminal(io.TextIOWrapper):
    def isatty(self) -> bool:
        return True


def test_TU_REQTRACK_0340_a_output_encoding(monkeypatch):
    text = "Seuil ≥ 5 → alarme"
    piped = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")      # redirection Windows
    terminal = _Terminal(io.BytesIO(), encoding="ascii", newline="\n")
    monkeypatch.setattr(sys, "stdout", piped)
    monkeypatch.setattr(sys, "stderr", terminal)
    cli.robust_output()
    print(text)
    print(text, file=sys.stderr)
    piped.flush(), terminal.flush()
    assert piped.buffer.getvalue().decode("utf-8") == text + "\n"           # redirigé : UTF-8
    assert terminal.buffer.getvalue() == b"Seuil ? 5 ? alarme\n"            # terminal : remplacement
    # flux absent (exécutable fenêtré), sans reconfigure, ou fermé : laissés tels quels
    closed = io.TextIOWrapper(io.BytesIO())
    closed.close()
    for stdout, stderr in ((None, io.StringIO()), (closed, None)):
        monkeypatch.setattr(sys, "stdout", stdout)
        monkeypatch.setattr(sys, "stderr", stderr)
        cli.robust_output()


def test_TU_REQTRACK_0340_a_redirected_output_on_legacy_code_page(project_file):
    """Sortie redirigée sous une page de code héritée (cp1252, comme l'exécutable Windows) :
    un nom de projet hors de cette page n'interrompt pas la commande, la sortie est en UTF-8."""
    loaded = load_project(project_file())
    loaded.name = "Pompe → vanne ≥ 5"
    project = save_project(loaded, loaded.base_dir / "unicode.rqtk.yaml")
    root = os.path.dirname(os.path.dirname(os.path.abspath(cli.__file__)))
    env = dict(os.environ, PYTHONIOENCODING="cp1252",
               PYTHONPATH=root + os.pathsep + os.environ.get("PYTHONPATH", ""))
    proc = subprocess.run([sys.executable, "-m", "reqtrack", "analyse", str(project), "--fail-on", "never"],
                          capture_output=True, env=env, timeout=120)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert "Pompe → vanne ≥ 5" in proc.stdout.decode("utf-8")


def test_TU_REQTRACK_0340_a_project_and_io_errors(capsys, tmp_path, project_file):
    code, out, err = run(capsys, "analyse", tmp_path / "absent.rqtk.yaml")
    assert code == 2 and out == "" and err.startswith("erreur : ")
    bad = tmp_path / "bad.rqtk.yaml"
    bad.write_text("documents: 12\n", encoding="utf-8")
    code, _, err = run(capsys, "analyse", bad)
    assert code == 2 and "documents" in err
    blocker = tmp_path / "fichier"
    blocker.write_text("x", encoding="utf-8")
    code, _, err = run(capsys, "init", blocker / "sous" / "p.yaml")
    assert code == 2 and err.startswith("erreur : ")


# --------------------------------------------------------------------------- report
def test_TU_REQTRACK_0340_a_report(capsys, tmp_path, project_file):
    path = project_file()
    out_html = tmp_path / "out" / "synthese.html"
    code, out, err = run(capsys, "report", path, "--preset", "synthese_couverture", "-o", out_html)
    assert code == 0 and err == "" and out_html.is_file()
    assert f"Rapport produit : {out_html}" in out
    code, out, _ = run(capsys, "report", path, "--preset", "anomalies", "--format", "xlsx", "-o", tmp_path / "ano")
    assert code == 0 and (tmp_path / "ano.xlsx").is_file()

    target = tmp_path / "impact.html"
    code, _, _ = run(capsys, "report", path, "--preset", "impact", "--param", "element=UP:UP_1",
                     "--param", "direction=down", "-o", target)
    assert code == 0 and "DOWN_1" in target.read_text(encoding="utf-8")

    code, _, err = run(capsys, "report", path, "--preset", "impact", "-o", tmp_path / "i2.html")
    assert code == 2 and "« element » obligatoire" in err
    code, _, err = run(capsys, "report", path, "--preset", "anomalies", "--param", "foo=1", "-o", tmp_path / "x.html")
    assert code == 2 and "« foo »" in err
    code, _, err = run(capsys, "report", path, "--preset", "anomalies", "--param", "sans_egal", "-o", tmp_path / "x.html")
    assert code == 2 and "clé=valeur" in err
    code, _, err = run(capsys, "report", path, "--preset", "inconnu", "-o", tmp_path / "x.html")
    assert code == 2 and "inconnu" in err
    assert not (tmp_path / "x.html").exists()


def test_TU_REQTRACK_0340_a_report_sources(capsys, tmp_path, project_file):
    custom = {"name": "perso", "title": "Rapport perso", "output": "rapports/perso.html",
              "sections": [{"kind": "elements", "documents": ["UP"]}]}
    path = project_file(reports=[custom])
    code, out, _ = run(capsys, "report", path, "--name", "perso")
    produced = path.parent / "rapports" / "perso.html"
    assert code == 0 and produced.is_file() and "Rapport perso" in produced.read_text(encoding="utf-8")
    code, _, _ = run(capsys, "report", path, "--name", "anomalies", "-o", tmp_path / "a.html")
    assert code == 0 and (tmp_path / "a.html").is_file()

    spec_file = tmp_path / "rapports.yaml"
    spec_file.write_text("reports:\n  - name: un\n    sections: [{kind: summary}]\n"
                         "  - name: deux\n    sections: [{kind: issues}]\n", encoding="utf-8")
    code, _, _ = run(capsys, "report", path, "--spec", spec_file, "--name", "deux", "-o", tmp_path / "d.docx")
    assert code == 0 and (tmp_path / "d.docx").is_file()

    code, _, err = run(capsys, "report", path, "-o", tmp_path / "z.html")
    assert code == 2 and "--preset, --spec ou --name" in err
    code, _, err = run(capsys, "report", path, "--preset", "anomalies", "--name", "perso", "-o", tmp_path / "z.html")
    assert code == 2 and "ne se combine" in err
    code, _, err = run(capsys, "report", path, "--preset", "anomalies")
    assert code == 2 and "aucun fichier de sortie" in err


def test_TU_REQTRACK_0340_a_report_never_overwrites_documents(capsys, project_file):
    path = project_file()
    doc = path.parent / "UP.md"
    before = digest(doc)
    code, out, err = run(capsys, "report", path, "--preset", "anomalies", "--format", "html", "-o", doc)
    assert code == 2 and "document source" in err and out == ""
    assert digest(doc) == before


# --------------------------------------------------------------------------- presets / init
def test_TU_REQTRACK_0340_a_presets(capsys):
    from reqtrack.reports import PRESETS
    code, out, _ = run(capsys, "presets")
    assert code == 0
    for name in PRESETS:
        assert any(line.startswith(name + " ") for line in out.splitlines())
    blocks: dict[str, list[str]] = {}
    for line in out.splitlines():
        if line.startswith("    "):
            blocks[current].append(line.strip())
        else:
            current = line.split()[0]
            blocks[current] = []
    assert blocks["impact"] == ["sections : impact", "paramètres : element"]
    assert blocks["comparaison"] == ["sections : diff", "paramètres : snapshot"]
    assert blocks["synthese_couverture"] == ["sections : summary, coverage, documents_graph, derived"]


def test_TU_REQTRACK_0340_a_init(capsys, tmp_path):
    target = tmp_path / "nouveau.rqtk.yaml"
    code, out, _ = run(capsys, "init", target)
    assert code == 0 and target.is_file() and "Projet modèle créé" in out
    project = load_project(target)
    assert validate_project(project, CHECKS.keys()) == []
    assert {"SPECIFICATION", "BESOINS_WORD", "PLAN_TEST", "RAPPORT_TEST"} <= set(project.doc_types)
    assert project.reports and project.checks and len(project.links) == 3
    # le modèle illustre aussi les types et vérifications génériques de la bibliothèque standard
    assert project.document("CONCEPTION").type == "EXIGENCE_BALISEE" and project.document("CONCEPTION").params
    assert any(c.use == "SOURCE_OBLIGATOIRE" for c in project.checks)
    assert project.document("RESULTATS").modifies == "TESTS"     # rapport modificateur du plan
    before = digest(target)
    code, _, err = run(capsys, "init", target)
    assert code == 2 and "existe déjà" in err and digest(target) == before


# --------------------------------------------------------------------------- junit2md
def test_TU_REQTRACK_0340_a_junit2md(capsys, tmp_path, junit_file):
    out_md = tmp_path / "RTU.md"
    args = ["junit2md", junit_file, "-o", out_md, "--id-pattern", r"TU_X_\d{4}_[a-z]"]
    code, out, _ = run(capsys, *args, "--title", "Rapport unitaire", "--version", "2.0", "--date", "2026-12-09")
    text = out_md.read_text(encoding="utf-8")
    assert code == 0 and "Rapport de tests produit" in out
    assert text.startswith("# Rapport unitaire")
    assert "[Test] TU_X_0002_a\n\n[Resultat] FAIL\n\n[Justification] Échec : assert 1 == 2" in text
    assert "[Test] TU_X_0001_a\n\n[Resultat] PASS\n" in text and "2.0" in text and "2026-12-09" in text
    code, _, err = run(capsys, *args)
    assert code == 2 and "existe déjà" in err
    assert run(capsys, *args, "--force")[0] == 0
    code, _, err = run(capsys, "junit2md", junit_file, "-o", tmp_path / "x.md", "--id-pattern", "(")
    assert code == 2 and "invalide" in err


def test_TU_REQTRACK_0340_a_junit2md_titles_from_project(capsys, tmp_path, make_project):
    project = make_project({"TST": ("TEST", "[T] T_1_a : Test un\n\n[T] T_2_a : Test deux\n")})
    project_path = save_project(project, project.base_dir / "plans.rqtk.yaml")
    xml = tmp_path / "mini.xml"
    xml.write_text('<testsuite><testcase classname="c" name="test_T_1_a"/>'
                   '<testcase classname="c" name="test_T_2_a"><skipped/></testcase></testsuite>', encoding="utf-8")
    out_md = tmp_path / "RT_mini.md"
    code, _, err = run(capsys, "junit2md", xml, "-o", out_md, "--id-pattern", r"T_\d_a", "--project", project_path)
    text = out_md.read_text(encoding="utf-8")
    assert code == 0, err
    assert "[Test] T_1_a : Test un\n\n[Resultat] PASS\n" in text
    assert "[Test] T_2_a : Test deux\n\n[Resultat] FAIL\n\n[Justification] Non exécuté (c::test_T_2_a)\n" in text


def test_TU_REQTRACK_0340_a_junit2md_protects_declared_documents(capsys, project_file, junit_file):
    path = project_file()
    doc = path.parent / "DOWN.md"
    before = digest(doc)
    code, _, err = run(capsys, "junit2md", junit_file, "-o", doc, "--id-pattern", "TU", "--force", "--project", path)
    assert code == 2 and "document source" in err and digest(doc) == before


# --------------------------------------------------------------------------- snapshot / diff
def test_TU_REQTRACK_0340_a_snapshot_and_diff(capsys, tmp_path, project_file):
    path = project_file()
    snap = tmp_path / "snap.yaml"
    code, out, _ = run(capsys, "snapshot", path, "-o", snap)
    assert code == 0 and snap.is_file() and "(3 éléments)" in out
    code, out, _ = run(capsys, "diff", path, snap)
    assert code == 0 and "Aucune différence." in out

    up = path.parent / "UP.md"
    up.write_text(up.read_text(encoding="utf-8").replace("Premier", "Premier modifié")
                  + "[R] UP_3 : Troisième\n", encoding="utf-8")
    code, out, _ = run(capsys, "diff", path, snap, "--no-cache")
    assert code == 0
    assert "Ajoutés (1)\n  UP:UP_3" in out
    assert "Modifiés (1)\n  UP:UP_1 (title, text_hash)" in out
    assert "Impactés (1)\n  DOWN:DOWN_1" in out and "Supprimés (0)" in out

    code, _, err = run(capsys, "diff", path, tmp_path / "absent.yaml")
    assert code == 2 and "illisible" in err
    code, _, err = run(capsys, "snapshot", path, "-o", up)
    assert code == 2 and "document source" in err


# --------------------------------------------------------------------------- journal, IHM, module
def test_TU_REQTRACK_0340_a_verbose_logging(capsys, project_file, monkeypatch):
    path = project_file()
    code, _, err = run(capsys, "--verbose", "analyse", path, "-q")
    assert code == 0 and "INFO analyse terminée" in err
    assert logger.level == logging.DEBUG
    assert sum(1 for h in logger.handlers if getattr(h, "_reqtrack_cli", False)) == 1
    code, _, err = run(capsys, "analyse", path, "-q")
    assert code == 0 and err == "" and logger.level == logging.INFO
    assert not any(getattr(h, "_reqtrack_cli", False) for h in logger.handlers)

    def broken(verbose):
        raise OSError("journal indisponible")
    monkeypatch.setattr(cli, "setup_logging", broken)
    assert run(capsys, "analyse", path, "-q")[0] == 0


def test_TU_REQTRACK_0340_a_gui_command(capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "reqtrack.gui.app", None)       # tkinter indisponible
    code, _, err = run(capsys, "gui")
    assert code == 2 and "interface graphique indisponible" in err

    calls = []
    import types
    fake = types.ModuleType("reqtrack.gui.app")
    fake.main = lambda argv: calls.append(argv) or 0
    monkeypatch.setitem(sys.modules, "reqtrack.gui.app", fake)
    assert run(capsys, "gui", "projet.yaml")[0] == 0 and calls == [["projet.yaml"]]
    monkeypatch.setattr(sys, "argv", ["reqtrack-gui", "autre.yaml", "ignoré"])
    assert cli.gui_entry() == 0 and calls[-1] == ["autre.yaml"]


def test_TU_REQTRACK_0340_a_module_entry(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["reqtrack", "presets"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("reqtrack", run_name="__main__")
    assert exc.value.code == 0 and "synthese_couverture" in capsys.readouterr().out


def test_TU_REQTRACK_0340_a_junit2md_template_file(capsys, tmp_path, junit_file):
    template = tmp_path / "gabarit.txt"
    template.write_text("- {id} : {verdict}{justification_block}\n", encoding="utf-8")
    out_md = tmp_path / "RTU.md"
    code, _, err = run(capsys, "junit2md", junit_file, "-o", out_md, "--id-pattern", r"TU_X_\d{4}_[a-z]",
                       "--template", template)
    assert code == 0, err
    text = out_md.read_text(encoding="utf-8")
    assert "- TU_X_0001_a : PASS\n" in text and "- TU_X_0002_a : FAIL" in text
    code, _, err = run(capsys, "junit2md", junit_file, "-o", tmp_path / "x.md", "--id-pattern", "TU",
                       "--template", tmp_path / "absent.txt")
    assert code == 2 and "gabarit illisible" in err


def test_TU_REQTRACK_0340_a_library(capsys, tmp_path):
    """Commande ``library`` : bibliothèque standard seule, puis bibliothèques d'un projet."""
    code, out, err = run(capsys, "library")
    assert code == 0 and err == ""
    assert "Bibliothèque « Standard » 1 — fournie avec REQTRACK" in out
    assert "EXIGENCE_BALISEE" in out and "identifiant (obligatoire)" in out and "balise = Exigence" in out
    assert "SOURCE_OBLIGATOIRE" in out and "reference_required (error) — Source obligatoire" in out

    (tmp_path / "equipe.yaml").write_text(
        "library: {name: Equipe, version: '2'}\n"
        "doc_types:\n  COMMUN: {element: {start: '^(?P<id>C\\d+)'}}\n"
        "checks:\n  PRIO: {kind: attribute_required, params: {attribute: prio}}\n", encoding="utf-8")
    (tmp_path / "autre.yaml").write_text(
        "doc_types:\n  COMMUN: {element: {start: '^(?P<id>K\\d+)'}}\n", encoding="utf-8")
    project = tmp_path / "p.rqtk.yaml"
    project.write_text("schema_version: 1\nproject: {name: P}\nlibraries: [equipe.yaml, autre.yaml]\n"
                       "doc_types:\n  COMMUN: {element: {start: '^(?P<id>P\\d+)'}}\n", encoding="utf-8")
    code, out, err = run(capsys, "library", project)
    assert code == 0 and err == ""
    assert out.index("« Equipe » 2") < out.index("« autre »") < out.index("« Standard »")
    assert tr("cli.library_masked", name="COMMUN", by="Equipe") in out
    assert tr("cli.library_masked_project", name="COMMUN") in out
    assert "PRIO" in out and "attribute_required (error)" in out

    project.write_text("schema_version: 1\nproject: {name: P}\nlibraries: [absente.yaml]\n", encoding="utf-8")
    code, out, err = run(capsys, "library", project)
    assert code == 2 and "absente.yaml" in err and "« Standard »" in out
    code, _out, err = run(capsys, "library", tmp_path / "inexistant.rqtk.yaml")
    assert code == 2 and err
