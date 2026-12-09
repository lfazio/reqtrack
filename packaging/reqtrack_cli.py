"""Point d'entrée de l'exécutable console ``reqtrack`` (PyInstaller)."""
import sys

from reqtrack.cli import main

if __name__ == "__main__":
    sys.exit(main())
