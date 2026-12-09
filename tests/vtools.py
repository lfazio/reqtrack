"""Utilitaires communs des essais de validation (TV) et d'acceptation (TA).

Les essais travaillent toujours dans des répertoires temporaires ou sur des copies : les
documents du dépôt (``docs/``, ``examples/``) ne sont jamais modifiés.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    """Écrit un texte (dédenté) dans un fichier d'essai."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(textwrap.dedent(text).lstrip("\n").encode(encoding))
    return path


def make_project(directory: Path, project_yaml: str, name: str = "projet.rqtk.yaml", **documents: str) -> Path:
    """Écrit les documents Markdown ``nom=contenu`` puis le fichier projet ; retourne son chemin."""
    for filename, content in documents.items():
        write(directory / filename.replace("__", "."), content)
    return write(directory / name, project_yaml)


def analyse_file(path: Path, use_cache: bool = False):
    from reqtrack.core.analysis import analyse
    from reqtrack.core.project_io import load_project
    return analyse(load_project(path), use_cache=use_cache)


def codes(result, *wanted: str) -> list[tuple[str, str, str, str]]:
    """(code, document, élément, sévérité) des anomalies, éventuellement filtrées par code."""
    return [(i.code, i.doc, i.element, i.severity) for i in result.issues if not wanted or i.code in wanted]


def cli(*args, cwd: Path | None = None, timeout: float = 300) -> tuple[int, str, str]:
    """Exécute ``python -m reqtrack`` dans un sous-processus (interface utilisateur réelle)."""
    env = dict(os.environ, PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
               PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, "-m", "reqtrack", *map(str, args)], cwd=cwd, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def fingerprints(paths) -> dict[str, tuple[str, int, int]]:
    """Empreinte SHA-256, taille et date de modification (ns) de chaque fichier."""
    out = {}
    for p in map(Path, paths):
        st = p.stat()
        out[str(p)] = (hashlib.sha256(p.read_bytes()).hexdigest(), st.st_size, st.st_mtime_ns)
    return out


def tree_listing(directory: Path) -> set[str]:
    """Chemins relatifs de tous les fichiers d'un répertoire (détection de créations / suppressions)."""
    return {str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file()}


def declared_documents(project_path: Path) -> list[Path]:
    from reqtrack.core.project_io import load_project
    p = load_project(project_path, plugins=False)
    return [p.resolve_path(d) for d in p.documents]


def pump_until(app, condition, timeout: float = 120.0) -> float:
    """Traite les événements de l'IHM jusqu'à ``condition()`` ; retourne la pire durée d'un ``update``."""
    worst, t_end = 0.0, time.monotonic() + timeout
    while not condition():
        if time.monotonic() > t_end:
            raise TimeoutError("condition non atteinte")
        t0 = time.perf_counter()
        app.update()
        worst = max(worst, time.perf_counter() - t0)
        time.sleep(0.005)
    app.update()
    return worst


def open_and_analyse(app, project_path: Path, use_cache: bool = True, timeout: float = 120.0) -> float:
    """Ouvre un projet dans l'IHM, lance l'analyse et attend la fin ; retourne la pire durée d'événement."""
    assert app.open_project(project_path) is True
    app.no_cache.set(not use_cache)
    assert app.run_analysis() is True
    worst = pump_until(app, lambda: not app.analysing, timeout)
    assert app.result is not None, "analyse non terminée"
    return worst
