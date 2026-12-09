"""Fixtures d'intégration : la documentation REQTRACK sert de jeu d'essai multi-niveaux.

Les documents d'origine (``docs/``) ne sont jamais modifiés : les essais qui écrivent (cache,
variantes modifiées) travaillent sur une copie dans un répertoire temporaire.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from _docs import DOCS, DOCS_PROJECT, EXPECTED


@pytest.fixture
def docs_copy(tmp_path) -> Path:
    """Copie des documents Markdown et du projet de la documentation ; retourne le fichier projet."""
    target = tmp_path / "docs"
    target.mkdir()
    for path in DOCS.glob("*.md"):
        shutil.copy2(path, target / path.name)
    shutil.copy2(DOCS_PROJECT, target / DOCS_PROJECT.name)
    return target / DOCS_PROJECT.name


@pytest.fixture
def expected_docs() -> dict:
    from reqtrack.compat import read_text, yaml_load
    return yaml_load(read_text(EXPECTED))
