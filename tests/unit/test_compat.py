"""TU_REQTRACK_0010_a, TU_REQTRACK_0040_a."""
import importlib

import pytest

from reqtrack import compat
from reqtrack.errors import MissingDependencyError


def test_TU_REQTRACK_0010_a_require_existing_and_missing():
    assert compat.require("json").__name__ == "json"
    with pytest.raises(MissingDependencyError, match="pip install paquet-absent"):
        compat.require("module_inexistant_xyz", "paquet-absent")


def test_TU_REQTRACK_0010_a_pdf_backend_fallback(monkeypatch):
    real = importlib.import_module

    def fake(name, missing):
        if name in missing:
            raise ImportError(name)
        return real(name)

    monkeypatch.setattr(compat.importlib, "import_module", lambda n: fake(n, {"pdfplumber"}))
    assert compat.pdf_backend() == "pypdf"
    monkeypatch.setattr(compat.importlib, "import_module", lambda n: fake(n, {"pdfplumber", "pypdf"}))
    with pytest.raises(MissingDependencyError, match="pip install"):
        compat.pdf_backend()


def test_TU_REQTRACK_0040_a_read_text_encodings(tmp_path):
    bom = tmp_path / "bom.md"
    bom.write_bytes("﻿Été\r\nligne 2\r\n".encode("utf-8"))
    assert compat.read_text(bom) == "Été\nligne 2\n"
    legacy = tmp_path / "cp.txt"
    legacy.write_bytes("Exigence accentuée\rfin".encode("cp1252"))
    assert compat.read_text(legacy) == "Exigence accentuée\nfin"


def test_TU_REQTRACK_0040_a_yaml_unicode_and_write(tmp_path):
    text = compat.yaml_dump({"clé": "Méthode : vérifiée"})
    assert "clé" in text and "Méthode" in text and "\\u" not in text
    out = tmp_path / "sortie.yaml"
    compat.write_text(out, text)
    assert out.read_bytes().decode("utf-8") == text
    assert b"\r\n" not in out.read_bytes()
    assert compat.yaml_load(compat.read_text(out)) == {"clé": "Méthode : vérifiée"}
