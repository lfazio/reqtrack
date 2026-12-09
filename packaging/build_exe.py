"""Construit les exécutables de REQTRACK avec PyInstaller, les vérifie puis les archive.

Usage : python packaging/build_exe.py [--skip-checks]

Prérequis : ``pip install -e . pyinstaller`` dans l'environnement Python qui sert à construire
(Python 3.10 ou plus, avec tkinter). Sous Windows, le résultat est ``dist/reqtrack/`` contenant
``reqtrack-gui.exe`` (interface graphique, sans console) et ``reqtrack.exe`` (ligne de commande),
et l'archive ``dist/reqtrack-<version>-windows-<architecture>.zip`` à distribuer.

Contrôles après construction : aide et liste des rapports types de l'exécutable console, analyse,
rapports HTML, DOCX et XLSX et conversion JUnit sur une copie de ``examples/demo`` (les
documents d'origine ne sont jamais ouverts en écriture), démarrage de l'interface graphique.
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"
APP = DIST / "reqtrack"
EXE = ".exe" if os.name == "nt" else ""


def run(cmd, **kwargs) -> subprocess.CompletedProcess:
    print("$", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(list(map(str, cmd)), **kwargs)


def build() -> None:
    proc = run([sys.executable, "-m", "PyInstaller", HERE / "reqtrack.spec", "--noconfirm", "--clean",
                "--distpath", DIST, "--workpath", ROOT / "build" / "pyinstaller"], cwd=ROOT)
    if proc.returncode != 0:
        sys.exit(proc.returncode)


def check() -> None:
    cli, gui = APP / f"reqtrack{EXE}", APP / f"reqtrack-gui{EXE}"
    assert cli.is_file() and gui.is_file(), "exécutables absents"
    env = dict(os.environ, PYTHONIOENCODING="utf-8")

    def ok(*args, expect=0) -> str:
        proc = run([cli, *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
        assert proc.returncode == expect, f"{args} → {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
        return proc.stdout

    assert "analyse" in ok("--help") and "synthese_couverture" in ok("presets")
    with tempfile.TemporaryDirectory() as tmp:
        demo = Path(tmp) / "demo"
        shutil.copytree(ROOT / "examples" / "demo", demo)
        before = {p.name: p.read_bytes() for p in demo.iterdir()}
        out = ok("analyse", demo / "demo.rqtk.yaml", "--fail-on", "never")
        assert "SPEC" in out and "CONC" in out, out
        for fmt in ("html", "docx", "xlsx"):
            target = Path(tmp) / f"couverture.{fmt}"
            ok("report", demo / "demo.rqtk.yaml", "--preset", "synthese_couverture", "--format", fmt, "-o", target)
            assert target.stat().st_size > 0
        ok("junit2md", demo / "essais_junit.xml", "-o", Path(tmp) / "rapport.md", "--id-pattern", r"ESSAI-\d{2}")
        ok("report", demo / "demo.rqtk.yaml", "--preset", "anomalies", "-o", demo / "essais.md", expect=2)
        assert {p.name: p.read_bytes() for p in demo.iterdir() if p.name in before} == before, "document modifié"
        # interface graphique : démarre et reste ouverte (fermée après quelques secondes)
        proc = subprocess.Popen([gui, demo / "demo.rqtk.yaml"], env=env)
        time.sleep(8)
        alive = proc.poll() is None
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        assert alive, f"l'interface graphique s'est arrêtée (code {proc.returncode})"
    print("contrôles de l'exécutable : réussis")


def archive() -> Path:
    sys.path.insert(0, str(ROOT))
    from reqtrack import __version__
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    name = DIST / f"reqtrack-{__version__}-{system}-{platform.machine().lower()}"
    path = Path(shutil.make_archive(str(name), "zip", DIST, "reqtrack"))
    print("archive :", path.relative_to(ROOT))
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-checks", action="store_true", help="ne pas vérifier les exécutables construits")
    args = parser.parse_args(argv)
    build()
    if not args.skip_checks:
        check()
    archive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
