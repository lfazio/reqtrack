"""TU_REQTRACK_0020_a."""
import sys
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
