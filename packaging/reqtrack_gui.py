"""Point d'entrée de l'exécutable fenêtré ``reqtrack-gui`` (PyInstaller) : ouvre l'IHM, avec le
projet passé en argument (double-clic sur un fichier ``.rqtk.yaml`` associé à l'exécutable)."""
import sys

from reqtrack.cli import gui_entry

if __name__ == "__main__":
    sys.exit(gui_entry())
