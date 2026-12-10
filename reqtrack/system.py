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


QOS_CLASS_UTILITY = 0x11                 # macOS : travail de fond dont l'utilisateur suit l'avancement
THREAD_PRIORITY_BELOW_NORMAL = -1        # Windows
LINUX_NICE_STEP = 10


def lower_thread_priority() -> bool:
    """Abaisse la priorité du fil appelant, qui exécute un travail de fond (analyse, rapport).

    Quand le processeur est disputé, le fil de l'interface et le serveur de fenêtres passent
    devant l'analyse : un redimensionnement reste fluide (SP_REQTRACK_NFR_0040_a).
    - macOS : classe de qualité de service « utility » ;
    - Windows : priorité « en dessous de la normale » ;
    - Linux : politesse augmentée du fil seul, par son identifiant natif.
    Ailleurs, et en cas d'échec, rien n'est changé. Renvoie vrai si la priorité a été abaissée."""
    import ctypes
    import threading
    try:
        if sys.platform == "darwin":
            libsystem = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            func = libsystem.pthread_set_qos_class_self_np
            func.argtypes, func.restype = (ctypes.c_uint, ctypes.c_int), ctypes.c_int
            return func(QOS_CLASS_UTILITY, 0) == 0
        if sys.platform.startswith("win"):
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            return bool(kernel32.SetThreadPriority(kernel32.GetCurrentThread(), THREAD_PRIORITY_BELOW_NORMAL))
        if sys.platform.startswith("linux"):
            tid = threading.get_native_id()
            nice = os.getpriority(os.PRIO_PROCESS, tid)
            os.setpriority(os.PRIO_PROCESS, tid, min(nice + LINUX_NICE_STEP, 19))
            return True
    except (OSError, AttributeError):
        return False
    return False
