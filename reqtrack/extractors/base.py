"""Registre des extracteurs (SDD_REQTRACK_FR_0110_a).

Un extracteur est une fonction ``func(path: Path, options: dict) -> TextSource``. Il ouvre le
document exclusivement en lecture (SDD_REQTRACK_NFR_0090_a) et ne l'écrit jamais.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core.model import TextSource
from ..errors import ExtractionError, ReqtrackError
from ..i18n import tr

ExtractorFunc = Callable[[Path, dict], TextSource]


@dataclass
class ExtractorInfo:
    name: str
    extensions: tuple[str, ...]
    func: ExtractorFunc


_BY_NAME: dict[str, ExtractorInfo] = {}
_BY_EXT: dict[str, str] = {}


def register_extractor(name: str, extensions: list[str] | tuple[str, ...], func: ExtractorFunc) -> None:
    """Enregistre (ou remplace) un extracteur et les extensions qu'il prend en charge."""
    exts = tuple(e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensions)
    _BY_NAME[name] = ExtractorInfo(name, exts, func)
    for ext in exts:
        _BY_EXT[ext] = name


def extractor_names() -> list[str]:
    return sorted(_BY_NAME)


def supported_extensions() -> dict[str, str]:
    return dict(_BY_EXT)


def get_extractor(path: str | Path, name: str | None = None) -> ExtractorFunc:
    """Extracteur désigné par ``name`` ou, à défaut, par l'extension de ``path``."""
    if name:
        info = _BY_NAME.get(name)
        if info is None:
            raise ExtractionError(tr("ext.unknown_name", name=name), str(path))
        return info.func
    ext = Path(path).suffix.lower()
    key = _BY_EXT.get(ext)
    if key is None:
        raise ExtractionError(tr("ext.unknown", ext=ext or "∅"), str(path))
    return _BY_NAME[key].func


def extract(path: str | Path, options: dict | None = None, name: str | None = None) -> TextSource:
    """Extrait le texte d'un document ; toute erreur devient une ExtractionError."""
    path = Path(path)
    if not path.is_file():
        raise ExtractionError(tr("ext.missing"), str(path))
    func = get_extractor(path, name)
    try:
        return func(path, dict(options or {}))
    except ReqtrackError:
        raise
    except Exception as exc:  # bibliothèque tierce : format corrompu, etc.
        raise ExtractionError(tr("ext.failed", error=f"{type(exc).__name__}: {exc}"), str(path)) from exc
