"""REQTRACK — outil générique de gestion de la traçabilité des exigences."""
import sys

MIN_PYTHON = (3, 12)
# Lancé depuis les sources (« python -m reqtrack ») sans passer par pip, qui applique requires-python :
# un Python trop ancien s'arrête ici avec un message clair, avant qu'un sous-module n'échoue à se charger.
if tuple(sys.version_info[:2]) < MIN_PYTHON:
    raise SystemExit("REQTRACK nécessite Python %d.%d ou supérieur ; Python utilisé : %d.%d.%d (%s)."
                     % (*MIN_PYTHON, *tuple(sys.version_info[:3]), sys.executable))

__version__ = "0.8.0"
SCHEMA_VERSION = 1
