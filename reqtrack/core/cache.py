"""Cache YAML des éléments capturés (SDD_REQTRACK_FR_0210_a).

Un fichier par document dans le répertoire de cache. La clé combine chemin, taille, date de
modification du document, définition du type et version de l'outil : toute modification
de l'une de ces données invalide l'entrée. Le cache ne contient que des données dérivées ;
les documents restent l'unique référence.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .. import SCHEMA_VERSION, __version__
from ..compat import read_text, yaml_dump, yaml_load
from ..guard import atomic_write_text
from ..log import logger
from .model import DocType, Element


def _safe_name(alias: str) -> str:
    return re.sub(r"[^\w.-]", "_", alias) or "_"


class CaptureCache:
    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)

    @staticmethod
    def key(path: str | Path, doc_type: DocType) -> str:
        path = Path(path)
        st = path.stat()
        h = hashlib.sha1()
        for part in (str(path.resolve()), str(st.st_size), str(st.st_mtime_ns), doc_type.name,
                     yaml_dump(doc_type.to_dict()), __version__):
            h.update(part.encode("utf-8"))
            h.update(b"\0")
        return h.hexdigest()

    def file_for(self, alias: str) -> Path:
        return self.directory / f"{_safe_name(alias)}.yaml"

    def load(self, alias: str, key: str) -> tuple[list[Element], dict] | None:
        """Éléments et informations du document (révisions) d'une entrée valide, sinon None."""
        path = self.file_for(alias)
        if not path.is_file():
            return None
        try:
            data = yaml_load(read_text(path))
            if not isinstance(data, dict) or data.get("key") != key:
                return None
            elements = [Element.from_dict(alias, e) for e in data.get("elements") or []]
            info = data.get("document_info") or {}
            return elements, dict(info) if isinstance(info, dict) else {}
        except Exception as exc:  # cache illisible : ignoré, il sera réécrit
            logger.warning("cache illisible %s : %s", path, exc)
            return None

    def get(self, alias: str, key: str) -> list[Element] | None:
        entry = self.load(alias, key)
        return None if entry is None else entry[0]

    def put(self, alias: str, key: str, elements: list[Element], info: dict | None = None) -> Path:
        data = {"schema_version": SCHEMA_VERSION, "document": alias, "key": key,
                "elements": [e.to_dict() for e in elements]}
        if info:
            data["document_info"] = dict(info)
        return atomic_write_text(self.file_for(alias), yaml_dump(data))
