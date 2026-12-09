"""Imports paresseux et lecture de textes (SDD_REQTRACK_NFR_0020_a, SDD_REQTRACK_NFR_0050_a)."""
from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType

from .errors import MissingDependencyError


def require(module: str, pip_name: str | None = None) -> ModuleType:
    """Importe ``module`` ; lève MissingDependencyError en indiquant le paquet pip à installer."""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        pkg = pip_name or module
        raise MissingDependencyError(
            f"Le module « {module} » est requis : pip install {pkg}"
        ) from exc


def pdf_backend() -> str:
    """Moteur PDF disponible : pdfplumber de préférence, sinon pypdf."""
    for name in ("pdfplumber", "pypdf"):
        try:
            importlib.import_module(name)
            return name
        except ImportError:
            continue
    raise MissingDependencyError(
        "Aucun moteur PDF disponible : pip install pdfplumber (ou pip install pypdf)"
    )


def decode_text(data: bytes) -> str:
    """Décode des octets (UTF-8 avec ou sans BOM, sinon cp1252) et normalise les fins de ligne."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_text(path: str | Path) -> str:
    """Lit un fichier texte quel que soit son encodage usuel (UTF-8, UTF-8 BOM, cp1252)."""
    return decode_text(Path(path).read_bytes())


def write_text(path: str | Path, text: str, overwrite: bool = True) -> None:
    """Écrit un fichier texte en UTF-8 avec fins de ligne Unix, via la garde d'écriture."""
    from . import guard

    with guard.open_output(path, "w", overwrite=overwrite, encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def yaml_dump(data, stream=None) -> str | None:
    """Sérialise en YAML lisible : Unicode non échappé, ordre des clés conservé.

    Utilise l'implémentation C de libyaml (CSafeDumper) lorsqu'elle est disponible.
    """
    yaml = require("yaml", "PyYAML")
    dumper = getattr(yaml, "CSafeDumper", yaml.SafeDumper)
    return yaml.dump(data, stream, Dumper=dumper, allow_unicode=True, sort_keys=False,
                     default_flow_style=False, width=1000)


def yaml_load(text: str):
    """Chargement YAML sûr (CSafeLoader si disponible, sinon SafeLoader)."""
    yaml = require("yaml", "PyYAML")
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    return yaml.load(text, Loader=loader)  # noqa: S506 - chargeur sûr explicite


def yaml_error_types() -> tuple[type, ...]:
    yaml = require("yaml", "PyYAML")
    return (yaml.YAMLError,)
