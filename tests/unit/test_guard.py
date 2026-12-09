"""TU_REQTRACK_0410_a."""
import os

import pytest

from reqtrack import compat, guard
from reqtrack.core.model import DocumentRef, Project
from reqtrack.errors import ProtectedPathError


def test_TU_REQTRACK_0410_a_protected_forms(tmp_path, monkeypatch):
    doc = tmp_path / "spec.docx"
    doc.write_bytes(b"original")
    guard.protect([doc])
    monkeypatch.chdir(tmp_path)
    link = tmp_path / "lien.docx"
    os.symlink(doc, link)
    for form in (doc, "spec.docx", tmp_path / "sous" / ".." / "spec.docx", link):
        assert guard.is_protected(form)
        with pytest.raises(ProtectedPathError):
            guard.check_writable(form)
        with pytest.raises(ProtectedPathError):
            guard.open_output(form, "wb")
    with pytest.raises(ProtectedPathError):
        compat.write_text(doc, "écrasé")
    with pytest.raises(ProtectedPathError):
        guard.atomic_write_text(link, "écrasé")
    assert doc.read_bytes() == b"original"


def test_TU_REQTRACK_0410_a_overwrite_control(tmp_path):
    existing = tmp_path / "existant.md"
    existing.write_text("v1", encoding="utf-8")
    with pytest.raises(ProtectedPathError, match="existe déjà"):
        guard.check_writable(existing, overwrite=False)
    guard.atomic_write_text(existing, "v2")
    assert existing.read_text(encoding="utf-8") == "v2"
    new = tmp_path / "rep" / "nouveau.md"
    with guard.open_output(new, "w", overwrite=False, encoding="utf-8") as fh:
        fh.write("ok")
    assert new.read_text(encoding="utf-8") == "ok"
    with pytest.raises(ValueError):
        guard.open_output(new, "r")


def test_TU_REQTRACK_0410_a_protect_project(tmp_path):
    guard.protect([tmp_path / "ancien.md"])
    p = Project(base_dir=tmp_path, documents=[DocumentRef("A", "a.md", "T"),
                                              DocumentRef("B", str(tmp_path / "x" / "b.pdf"), "T")])
    guard.protect_project(p)
    assert guard.protected_paths() == {guard._norm(tmp_path / "a.md"), guard._norm(tmp_path / "x" / "b.pdf")}
    assert not guard.is_protected(tmp_path / "ancien.md")


def test_TU_REQTRACK_0410_a_neighbour_projects(tmp_path):
    """Un document existant déclaré par un projet voisin est protégé, même hors du projet en cours."""
    work = tmp_path / "projet" / "docs"
    work.mkdir(parents=True)
    for name in ("spec.md", "libre.md", "annexe.md"):
        (work / name).write_text("contenu", encoding="utf-8")
    (work.parent / "p.rqtk.yaml").write_text(
        "documents:\n  - {alias: S, path: docs/spec.md, type: T}\n  - {alias: X, path: docs/absent.md, type: T}\n",
        encoding="utf-8")
    (work / "casse.rqtk.yaml").write_text("documents: [: ]\n", encoding="utf-8")          # illisible : ignoré
    (work / "liste.rqtk.yaml").write_text("- a\n- b\n", encoding="utf-8")                # pas un dictionnaire
    guard.clear()
    assert guard.neighbour_documents(work / "spec.md") >= {guard._norm(work / "spec.md")}
    assert guard.is_protected(work / "spec.md")
    with pytest.raises(ProtectedPathError):
        guard.open_output(work / "spec.md", "w", overwrite=True)
    assert (work / "spec.md").read_text(encoding="utf-8") == "contenu"
    assert not guard.is_protected(work / "libre.md")                # existant, non déclaré
    assert not guard.is_protected(work / "absent.md")               # déclaré, mais inexistant
    guard.atomic_write_text(work / "libre.md", "remplacé")
    assert (work / "libre.md").read_text(encoding="utf-8") == "remplacé"
    deep = tmp_path / "projet" / "a" / "b" / "c"                     # au-delà de deux parents : non examiné
    deep.mkdir(parents=True)
    assert guard.neighbour_documents(deep / "f.md") == set()


def test_TU_REQTRACK_0410_a_atomic_bytes(tmp_path):
    target = tmp_path / "sous" / "f.bin"
    assert guard.atomic_write_bytes(target, b"\x00\x01") == target and target.read_bytes() == b"\x00\x01"
    guard.atomic_write_bytes(target, bytearray(b"\x02"))
    assert target.read_bytes() == b"\x02" and [p.name for p in target.parent.iterdir()] == ["f.bin"]
    with pytest.raises(ProtectedPathError):
        guard.atomic_write_bytes(target, b"x", overwrite=False)
    guard.protect([target])
    with pytest.raises(ProtectedPathError):
        guard.atomic_write_bytes(target, b"x")
    assert target.read_bytes() == b"\x02"
