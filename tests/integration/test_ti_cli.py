"""TI_REQTRACK_0090_a — ligne de commande de bout en bout, en sous-processus, sur une copie de la
documentation REQTRACK."""
from __future__ import annotations

import os
import subprocess
import sys

from _docs import ROOT, sha256_tree
from vtools import analyse_file, campaign_warnings

from reqtrack.core.project_io import load_project


def reqtrack(*args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run([sys.executable, "-m", "reqtrack", *map(str, args)], cwd=cwd, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    return proc.returncode, proc.stdout, proc.stderr


def test_TI_REQTRACK_0090_a_cli_end_to_end(docs_copy, tmp_path, junit_file, expected_docs):
    docs = docs_copy.parent
    before = {**sha256_tree(docs), **sha256_tree(docs, "*.docx")}      # documents lus en Markdown et en DOCX
    accords = (docs / "reqtrack_docs.conformite.yaml").read_bytes()
    work = tmp_path / "travail"
    work.mkdir()

    code, out, err = reqtrack("analyse", docs_copy, cwd=work)
    assert code == 0, err
    total = sum(expected_docs["elements"].values())
    assert f"12 documents, {total} éléments" in out and out.count("100.0 %") == 7 + 4 + 1     # liens, modificateurs, conformité
    assert "Documents modificateurs" in out
    for report, info in expected_docs["modifiers"].items():
        plan, n = info["target"], info["blocks"]
        assert any(line.split()[:4] == [report, "→", plan, str(n)] and f"{n}/{n}" in line for line in out.splitlines())
    unverified = campaign_warnings(analyse_file(docs_copy))
    infos = len(expected_docs["issues"]["info"])                     # dérivées justifiées de la SRS et de la SDD
    assert f"Anomalies : 0 erreur(s), {len(unverified)} avertissement(s), {infos} information(s)" in out
    code, out, _ = reqtrack("analyse", docs_copy, "--fail-on", "info", "--quiet", cwd=work)
    assert code == 1 and "Seuil « info » atteint" in out

    code, out, _ = reqtrack("presets", cwd=work)
    assert code == 0 and "matrice_verification" in out

    for fmt in ("html", "docx", "xlsx"):
        code, out, err = reqtrack("report", docs_copy, "--preset", "synthese_vv", "-o", f"vv.{fmt}", cwd=work)
        assert code == 0, err
        assert (work / f"vv.{fmt}").stat().st_size > 0
    code, _, err = reqtrack("report", docs_copy, "--preset", "impact", "--param", "element=SP_REQTRACK_FR_0301_a",
                            "-o", "impact.html", cwd=work)
    assert code == 0, err
    assert "AL_REQTRACK_FR_0040_a" in (work / "impact.html").read_text(encoding="utf-8")
    code, out, err = reqtrack("report", docs_copy, "--name", "exigences_nfr", cwd=work)
    assert code == 0, err
    assert (tmp_path / "build" / "exigences_nfr.xlsx").is_file()

    code, out, err = reqtrack("snapshot", docs_copy, "-o", "instantane.yaml", cwd=work)
    assert code == 0 and (work / "instantane.yaml").is_file()
    code, out, _ = reqtrack("diff", docs_copy, "instantane.yaml", cwd=work)
    assert code == 0 and "Aucune différence." in out

    code, out, err = reqtrack("junit2md", junit_file, "-o", "RTU_essai.md", "--id-pattern", r"TU_X_\d{4}_[a-z]",
                              "--title", "Essai", cwd=work)
    assert code == 0, err
    assert "[Test] TU_X_0001_a\n\n[Resultat] PASS\n" in (work / "RTU_essai.md").read_text(encoding="utf-8")

    code, out, err = reqtrack("init", "nouveau.rqtk.yaml", cwd=work)
    assert code == 0 and load_project(work / "nouveau.rqtk.yaml").doc_types

    # Codes 2 : document déclaré comme sortie, rapport inconnu, sous-commande inconnue
    code, _, err = reqtrack("report", docs_copy, "--preset", "anomalies", "--format", "html",
                            "-o", docs / "SRS_REQTRACK.docx", cwd=work)
    assert code == 2 and "document source" in err
    code, _, err = reqtrack("junit2md", junit_file, "-o", "RTU_essai.md", "--id-pattern", "TU", cwd=work)
    assert code == 2 and "existe déjà" in err                # sortie existante, sans --force
    code, _, err = reqtrack("junit2md", junit_file, "-o", docs / "RTU_REQTRACK.md", "--id-pattern", "TU",
                            "--force", cwd=work)
    assert code == 2 and "document source" in err            # déclaré par le projet voisin, même sans --project
    code, _, err = reqtrack("junit2md", junit_file, "-o", docs / "RTU_REQTRACK.md", "--id-pattern", "TU",
                            "--force", "--project", docs_copy, cwd=work)
    assert code == 2 and "document source" in err
    code, _, err = reqtrack("report", docs_copy, "--name", "inexistant", "-o", "x.html", cwd=work)
    assert code == 2 and "inconnu" in err
    assert reqtrack("bogus", cwd=work)[0] == 2

    assert {**sha256_tree(docs), **sha256_tree(docs, "*.docx")} == before
    assert sorted(p.name for p in docs.iterdir() if p.is_file()) == \
        sorted(before) + ["reqtrack_docs.conformite.yaml", "reqtrack_docs.rqtk.yaml"]
    assert (docs / "reqtrack_docs.conformite.yaml").read_bytes() == accords        # accords relus, jamais réécrits
