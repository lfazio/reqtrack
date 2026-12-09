"""Traitements dépendant du système d'exploitation (SDD_REQTRACK_NFR_0030_a).

C'est le seul module autorisé à tester la plate-forme.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def open_file(path: str | Path) -> None:
    """Ouvre un fichier avec l'application associée du système."""
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def config_dir() -> Path:
    """Répertoire des préférences et journaux de l'utilisateur."""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "reqtrack"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "reqtrack"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "reqtrack"
