"""Fixtures d'intégration : la documentation REQTRACK sert de jeu d'essai multi-niveaux.

Les documents d'origine (``docs/``) ne sont jamais modifiés : les essais qui écrivent (cache,
variantes modifiées) travaillent sur une copie dans un répertoire temporaire.
"""
from __future__ import annotations

import pytest

from _docs import EXPECTED

# ``docs_copy`` (copie de la documentation) est fourni par ``tests/conftest.py``.


@pytest.fixture
def expected_docs() -> dict:
    from reqtrack.compat import read_text, yaml_load
    return yaml_load(read_text(EXPECTED))
