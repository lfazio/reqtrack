"""TU_REQTRACK_0020_a."""
import ctypes
import os
import sys
import threading
from pathlib import Path

from reqtrack import system


def test_TU_REQTRACK_0020_a_open_file_per_platform(monkeypatch):
    calls = []
    monkeypatch.setattr(system.subprocess, "Popen", lambda args: calls.append(args))
    monkeypatch.setattr(system.os, "startfile", lambda p: calls.append(("startfile", p)), raising=False)
    for platform, expected in (("win32", ("startfile", "doc.pdf")), ("darwin", ["open", "doc.pdf"]),
                               ("linux", ["xdg-open", "doc.pdf"])):
        monkeypatch.setattr(sys, "platform", platform)
        system.open_file("doc.pdf")
        assert calls[-1] == expected


def test_TU_REQTRACK_0020_a_config_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert system.config_dir() == tmp_path / "xdg" / "reqtrack"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert system.config_dir() == Path.home() / ".config" / "reqtrack"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert system.config_dir() == Path.home() / "Library" / "Application Support" / "reqtrack"
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert system.config_dir() == tmp_path / "appdata" / "reqtrack"


def _in_thread(func):
    out = {}
    thread = threading.Thread(target=lambda: out.update(value=func()))
    thread.start()
    thread.join(10)
    return out["value"]


def test_TU_REQTRACK_0020_a_lower_thread_priority_current_platform():
    """Sur le poste courant (Linux, macOS ou Windows), le fil de fond est abaissé, le fil
    principal ne l'est pas."""
    def probe():
        if not sys.platform.startswith("linux"):
            return system.lower_thread_priority(), None, None
        tid = threading.get_native_id()
        before = os.getpriority(os.PRIO_PROCESS, tid)
        return system.lower_thread_priority(), before, os.getpriority(os.PRIO_PROCESS, tid)
    main_before = os.getpriority(os.PRIO_PROCESS, threading.get_native_id()) if hasattr(os, "getpriority") else None
    lowered, before, after = _in_thread(probe)
    assert lowered is True
    if sys.platform.startswith("linux"):
        assert after == min(before + system.LINUX_NICE_STEP, 19)
        assert os.getpriority(os.PRIO_PROCESS, threading.get_native_id()) == main_before


def test_TU_REQTRACK_0020_a_lower_thread_priority_per_platform(monkeypatch):
    calls = []

    class FakeLib:
        def __init__(self, name):
            calls.append(("dlopen", name))

            def qos(level, priority):          # fonction ordinaire : accepte argtypes, comme ctypes
                calls.append(("qos", level, priority))
                return 0
            self.pthread_set_qos_class_self_np = qos
    monkeypatch.setattr(ctypes, "CDLL", FakeLib)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert system.lower_thread_priority() is True
    assert calls == [("dlopen", "/usr/lib/libSystem.B.dylib"), ("qos", system.QOS_CLASS_UTILITY, 0)]

    class Kernel32:
        def GetCurrentThread(self):
            return 7

        def SetThreadPriority(self, handle, priority):
            calls.append(("win", handle, priority))
            return 1
    monkeypatch.setattr(ctypes, "windll", type("WinDLL", (), {"kernel32": Kernel32()})(), raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    assert system.lower_thread_priority() is True and calls[-1] == ("win", 7, system.THREAD_PRIORITY_BELOW_NORMAL)

    # échecs : bibliothèque absente, politesse refusée, système non pris en charge → rien n'est changé
    def refuse(*_args):
        raise PermissionError("refusé")
    monkeypatch.setattr(ctypes, "CDLL", refuse)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert system.lower_thread_priority() is False
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(system.os, "setpriority", refuse, raising=False)
    monkeypatch.setattr(system.os, "getpriority", lambda *_a: 0, raising=False)
    assert system.lower_thread_priority() is False
    monkeypatch.setattr(sys, "platform", "sunos5")
    assert system.lower_thread_priority() is False
