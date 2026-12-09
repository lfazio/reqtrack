"""Fixtures d'intégration : la documentation REQTRACK sert de jeu d'essai multi-niveaux.

Les documents d'origine (``docs/``) ne sont jamais modifiés : les essais qui écrivent (cache,
variantes modifiées) travaillent sur une copie dans un répertoire temporaire.
"""
from __future__ import annotations

# ``docs_copy`` (copie de la documentation) et ``expected_docs`` (valeurs attendues de son analyse,
# ``expected_docs.yaml``) sont fournis par ``tests/conftest.py`` : la validation les utilise aussi.
