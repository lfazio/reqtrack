"""Traitements dépendant du système d'exploitation (SDD_REQTRACK_NFR_0030_a).

C'est le seul module autorisé à tester la plate-forme.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from .i18n import tr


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
    Ailleurs, et en cas d'échec (motif journalisé), rien n'est changé. Renvoie vrai si la
    priorité a été abaissée."""
    try:
        _lower_priority()
    except (OSError, AttributeError, ValueError) as exc:
        logging.getLogger("reqtrack").debug("priorité du fil inchangée : %s", exc)
        return False
    return True


def _lower_priority() -> None:
    """Abaisse la priorité du fil appelant ; lève ``OSError`` avec le motif en cas d'échec."""
    import ctypes
    import threading
    if sys.platform == "darwin":
        libsystem = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        func = libsystem.pthread_set_qos_class_self_np
        func.argtypes, func.restype = (ctypes.c_uint, ctypes.c_int), ctypes.c_int
        code = func(QOS_CLASS_UTILITY, 0)
        if code:
            raise OSError(code, tr("system.priority_failed", call="pthread_set_qos_class_self_np",
                                     error=os.strerror(code)))
    elif sys.platform.startswith("win"):
        from ctypes import wintypes
        # Types déclarés : sans eux, le pseudo-descripteur du fil courant (-2) est tronqué à 32 bits.
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32.GetCurrentThread.restype = wintypes.HANDLE
        kernel32.SetThreadPriority.argtypes = (wintypes.HANDLE, ctypes.c_int)
        kernel32.SetThreadPriority.restype = wintypes.BOOL
        if not kernel32.SetThreadPriority(kernel32.GetCurrentThread(), THREAD_PRIORITY_BELOW_NORMAL):
            raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]
    elif sys.platform.startswith("linux"):
        tid = threading.get_native_id()
        nice = os.getpriority(os.PRIO_PROCESS, tid)
        os.setpriority(os.PRIO_PROCESS, tid, min(nice + LINUX_NICE_STEP, 19))
    else:
        raise OSError(tr("system.unsupported", platform=sys.platform))
