"""Cache YAML des éléments capturés (SDD_REQTRACK_FR_0210_a, SDD_REQTRACK_FR_0700_a).

Un fichier par document dans le répertoire de cache. La clé combine chemin, taille, date de
modification du document, définition du type et version de l'outil : toute modification
de l'une de ces données invalide l'entrée. Le cache ne contient que des données dérivées ;
les documents restent l'unique référence. Les images des éléments sont écrites à part, une fois
chacune, dans ``images/<sha256><extension>`` ; une entrée dont une image manque n'est pas réutilisée.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .. import SCHEMA_VERSION, __version__
from ..compat import read_text, yaml_dump, yaml_load
from ..guard import atomic_write_bytes, atomic_write_text
from ..log import logger
from .model import DocType, Element, Heading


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

    @property
    def image_dir(self) -> Path:
        return self.directory / "images"

    def image_file(self, sha256: str, extension: str) -> Path:
        return self.image_dir / f"{sha256}{extension}"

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
            for e in elements:
                for ref in e.image_refs():
                    if not self.image_file(ref.sha256, ref.extension).is_file():
                        logger.info("cache de %s ignoré : image %s absente", alias, ref.sha256[:12])
                        return None
            info = data.get("document_info") or {}
            info = dict(info) if isinstance(info, dict) else {}
            info["headings"] = [Heading(int(h["offset"]), int(h["level"]), str(h.get("number") or ""),
                                        str(h.get("title") or "")) for h in info.get("headings") or []]
            return elements, info
        except Exception as exc:  # cache illisible : ignoré, il sera réécrit
            logger.warning("cache illisible %s : %s", path, exc)
            return None

    def get(self, alias: str, key: str) -> list[Element] | None:
        entry = self.load(alias, key)
        return None if entry is None else entry[0]

    def put(self, alias: str, key: str, elements: list[Element], info: dict | None = None,
            headings=(), image_data: dict[str, bytes] | None = None) -> Path:
        image_data = image_data or {}
        for e in elements:
            for ref in e.image_refs():
                target = self.image_file(ref.sha256, ref.extension)
                if ref.sha256 in image_data and not target.is_file():
                    atomic_write_bytes(target, image_data[ref.sha256])
        data = {"schema_version": SCHEMA_VERSION, "document": alias, "key": key,
                "elements": [e.to_dict() for e in elements]}
        info = {k: v for k, v in (info or {}).items() if k != "headings"}
        if headings:
            info["headings"] = [{"offset": h.offset, "level": h.level, "number": h.number, "title": h.title}
                                for h in headings]
        if info:
            data["document_info"] = info
        return atomic_write_text(self.file_for(alias), yaml_dump(data))
