"""Constantes et utilitaires des essais d'intégration sur la documentation REQTRACK."""
from __future__ import annotations

import hashlib
from pathlib import Path

from vtools import edit_element, rebuild_docx, replace_source  # noqa: F401  (partagés avec la validation et l'acceptation)

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
DOCS_PROJECT = DOCS / "reqtrack_docs.rqtk.yaml"
EXPECTED = Path(__file__).with_name("expected_docs.yaml")


def sha256_tree(directory: Path, pattern: str = "*.md") -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.glob(pattern)) if p.is_file()}
