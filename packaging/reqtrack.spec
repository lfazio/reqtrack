# -*- mode: python ; coding: utf-8 -*-
"""Spécification PyInstaller de REQTRACK : un répertoire ``dist/reqtrack`` contenant
``reqtrack-gui`` (fenêtré, sans console) et ``reqtrack`` (ligne de commande), qui partagent les
mêmes bibliothèques. Construction : ``python packaging/build_exe.py``."""
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = Path(SPECPATH)
ROOT = HERE.parent

# Modules importés paresseusement (compat.require) ou enregistrés dans les registres : invisibles
# pour l'analyse statique de PyInstaller, ils sont déclarés explicitement.
hidden = [
    *collect_submodules("reqtrack"),
    *collect_submodules("docx"), *collect_submodules("openpyxl"), *collect_submodules("pdfplumber"),
    *collect_submodules("pdfminer"), *collect_submodules("pypdf"), "yaml", "PIL.Image",
    *collect_submodules("ttkbootstrap"), "PIL.ImageTk",
]
# Modèle DOCX par défaut de python-docx, tables de caractères de pdfminer, ressources des thèmes de
# l'interface et métadonnées de ttkbootstrap (sa version est lue dans ses métadonnées).
datas = [*collect_data_files("docx"), *collect_data_files("pdfminer"), *collect_data_files("openpyxl"),
         *collect_data_files("ttkbootstrap"), *copy_metadata("ttkbootstrap")]
excludes = ["pytest", "_pytest", "reportlab", "IPython", "numpy"]


def analysis(script):
    return Analysis([str(HERE / script)], pathex=[str(ROOT)], hiddenimports=hidden, datas=datas,
                    excludes=excludes, noarchive=False)


gui_a, cli_a = analysis("reqtrack_gui.py"), analysis("reqtrack_cli.py")
gui_pyz, cli_pyz = PYZ(gui_a.pure), PYZ(cli_a.pure)
gui_exe = EXE(gui_pyz, gui_a.scripts, [], exclude_binaries=True, name="reqtrack-gui", console=False,
              upx=False)
cli_exe = EXE(cli_pyz, cli_a.scripts, [], exclude_binaries=True, name="reqtrack", console=True, upx=False)
coll = COLLECT(gui_exe, gui_a.binaries, gui_a.datas, cli_exe, cli_a.binaries, cli_a.datas,
               name="reqtrack", upx=False)
