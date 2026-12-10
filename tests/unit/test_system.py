"""TU_REQTRACK_0020_a."""
import ctypes
import os
import sys
import threading

import pytest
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

    def target():
        try:
            out["value"] = func()
        except Exception as exc:        # motif rapporté par l'assertion
            out["error"] = exc
    thread = threading.Thread(target=target)
    thread.start()
    thread.join(10)
    assert "error" not in out, repr(out.get("error"))
    return out["value"]


def test_TU_REQTRACK_0020_a_lower_thread_priority_current_platform():
    """Sur le poste courant (Linux, macOS ou Windows), le fil de fond est abaissé, le fil
    principal ne l'est pas. L'échec éventuel est rapporté avec son motif."""
    def probe():
        if not sys.platform.startswith("linux"):
            return system._lower_priority(), None, None
        tid = threading.get_native_id()
        before = os.getpriority(os.PRIO_PROCESS, tid)
        return system._lower_priority(), before, os.getpriority(os.PRIO_PROCESS, tid)
    linux = sys.platform.startswith("linux")   # ailleurs, un identifiant de fil n'est pas un processus
    main_before = os.getpriority(os.PRIO_PROCESS, threading.get_native_id()) if linux else None
    _none, before, after = _in_thread(probe)
    assert _in_thread(system.lower_thread_priority) is True
    if linux:
        assert after == min(before + system.LINUX_NICE_STEP, 19)
        assert os.getpriority(os.PRIO_PROCESS, threading.get_native_id()) == main_before


class _Func:
    """Fonction ctypes simulée : accepte argtypes et restype, renvoie une valeur fixée."""
    def __init__(self, calls, name, result):
        self.calls, self.name, self.result = calls, name, result

    def __call__(self, *args):
        self.calls.append((self.name, *args))
        return self.result


def test_TU_REQTRACK_0020_a_lower_thread_priority_per_platform(monkeypatch):
    calls, qos_result, win_result = [], [0], [1]

    class FakeLib:
        def __init__(self, name, use_errno=False, use_last_error=False):
            calls.append(("dlopen", name))
            self.pthread_set_qos_class_self_np = _Func(calls, "qos", qos_result[0])
            self.GetCurrentThread = _Func(calls, "current", -2)
            self.SetThreadPriority = _Func(calls, "win", win_result[0])
    monkeypatch.setattr(ctypes, "CDLL", FakeLib)
    monkeypatch.setattr(ctypes, "WinDLL", FakeLib, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)
    monkeypatch.setattr(ctypes, "WinError", lambda code: OSError(code, "accès refusé"), raising=False)

    monkeypatch.setattr(sys, "platform", "darwin")
    assert system.lower_thread_priority() is True
    assert calls == [("dlopen", "/usr/lib/libSystem.B.dylib"), ("qos", system.QOS_CLASS_UTILITY, 0)]
    qos_result[0] = 1                                             # EPERM : motif rapporté
    with pytest.raises(OSError, match="pthread_set_qos_class_self_np"):
        system._lower_priority()
    assert system.lower_thread_priority() is False

    monkeypatch.setattr(sys, "platform", "win32")
    calls.clear()
    assert system.lower_thread_priority() is True
    assert calls == [("dlopen", "kernel32"), ("current",), ("win", -2, system.THREAD_PRIORITY_BELOW_NORMAL)]
    win_result[0] = 0                                             # refus : motif Windows rapporté
    with pytest.raises(OSError, match="accès refusé"):
        system._lower_priority()

    # politesse refusée, système non pris en charge : rien n'est changé
    def refuse(*_args):
        raise PermissionError("refusé")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(system.os, "setpriority", refuse, raising=False)
    monkeypatch.setattr(system.os, "getpriority", lambda *_a: 0, raising=False)
    assert system.lower_thread_priority() is False
    monkeypatch.setattr(sys, "platform", "sunos5")
    with pytest.raises(OSError, match="sunos5"):
        system._lower_priority()
    assert system.lower_thread_priority() is False
