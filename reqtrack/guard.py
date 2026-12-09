"""Garde d'écriture (SDD_REQTRACK_NFR_0090_a).

Les documents déclarés dans le projet sont la base de données des exigences : REQTRACK ne les
modifie jamais. Toute écriture de fichier de l'outil passe par ce module, qui refuse :

* toute destination égale à un document protégé (chemins résolus, liens symboliques suivis) ;
* toute destination existante déclarée comme document par un projet (``*.rqtk.yaml``) de son
  répertoire ou des deux répertoires parents, même si ce projet n'est pas celui en cours ;
* toute destination existante lorsque l'écrasement n'est pas autorisé.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import IO, Iterable

from .errors import ProtectedPathError
from .i18n import tr

_lock = threading.Lock()
_protected: set[str] = set()
PROJECT_GLOB = "*.rqtk.yaml"
NEIGHBOUR_LEVELS = 3                # répertoire de la destination et ses deux parents


def _norm(path: str | Path) -> str:
    p = Path(path).expanduser()
    try:
        p = p.resolve(strict=False)
    except OSError:
        p = p.absolute()
    return os.path.normcase(str(p))


def protect(paths: Iterable[str | Path]) -> None:
    """Ajoute des chemins à l'ensemble protégé."""
    with _lock:
        _protected.update(_norm(p) for p in paths)


def clear() -> None:
    with _lock:
        _protected.clear()


def protected_paths() -> set[str]:
    with _lock:
        return set(_protected)


def protect_project(project) -> None:
    """Remplace l'ensemble protégé par les chemins de tous les documents du projet."""
    paths = {_norm(project.resolve_path(d)) for d in project.documents}
    with _lock:
        _protected.clear()
        _protected.update(paths)


def _declared_by(project_file: Path) -> set[str]:
    """Documents déclarés par un fichier projet (lecture YAML sûre ; projet illisible : ignoré)."""
    from .compat import read_text, yaml_load
    try:
        data = yaml_load(read_text(project_file))
        documents = (data.get("documents") if isinstance(data, dict) else None) or []
        return {_norm(project_file.parent / str(d["path"])) for d in documents
                if isinstance(d, dict) and d.get("path")}
    except Exception:  # noqa: BLE001 — un projet voisin mal formé ne doit pas empêcher l'écriture
        return set()


def neighbour_documents(path: str | Path) -> set[str]:
    """Documents déclarés par les projets du répertoire de ``path`` et de ses deux parents."""
    directory = Path(_norm(path)).parent
    found: set[str] = set()
    for folder in [directory, *directory.parents][:NEIGHBOUR_LEVELS]:
        try:
            projects = sorted(folder.glob(PROJECT_GLOB))
        except OSError:
            continue
        for project_file in projects:
            found |= _declared_by(project_file)
    return found


def is_protected(path: str | Path) -> bool:
    """Vrai pour un document protégé, ou pour un fichier existant déclaré par un projet voisin
    (une conversion ``--force`` ou un rapport ne peut ainsi écraser le document d'un autre projet)."""
    norm = _norm(path)
    with _lock:
        if norm in _protected:
            return True
    return Path(norm).exists() and norm in neighbour_documents(norm)


def check_writable(path: str | Path, overwrite: bool = True) -> Path:
    """Vérifie qu'une écriture vers ``path`` est autorisée ; retourne le chemin."""
    path = Path(path)
    if is_protected(path):
        raise ProtectedPathError(tr("guard.protected"), str(path))
    if not overwrite and path.exists():
        raise ProtectedPathError(tr("guard.exists"), str(path))
    return path


def open_output(path: str | Path, mode: str = "w", overwrite: bool = True, **kwargs) -> IO:
    """Ouvre un fichier de sortie après contrôle ; crée les répertoires parents."""
    if not any(c in mode for c in "wax"):
        raise ValueError(tr("guard.mode", mode=repr(mode)))
    path = check_writable(path, overwrite)
    path.parent.mkdir(parents=True, exist_ok=True)
    return open(path, mode, **kwargs)


def _atomic_write(path: str | Path, data: str | bytes, overwrite: bool) -> Path:
    path = check_writable(path, overwrite)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    check_writable(tmp)
    try:
        if isinstance(data, bytes):
            with open(tmp, "wb") as fh:
                fh.write(data)
        else:
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(data)
        check_writable(path, overwrite)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def atomic_write_text(path: str | Path, text: str, overwrite: bool = True) -> Path:
    """Écrit un texte UTF-8 dans un fichier temporaire puis le substitue à la cible."""
    return _atomic_write(path, str(text), overwrite)


def atomic_write_bytes(path: str | Path, data: bytes, overwrite: bool = True) -> Path:
    """Écrit des octets (DOCX, XLSX…) dans un fichier temporaire puis le substitue à la cible."""
    return _atomic_write(path, bytes(data), overwrite)
