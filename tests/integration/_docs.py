"""Constantes et utilitaires des essais d'intégration sur la documentation REQTRACK."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
DOCS_PROJECT = DOCS / "reqtrack_docs.rqtk.yaml"
EXPECTED = Path(__file__).with_name("expected_docs.yaml")


def sha256_tree(directory: Path, pattern: str = "*.md") -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.glob(pattern)) if p.is_file()}


_BLOCK = r"^\[(?:Exigence|Besoin|Test|Résultat)\]\s+{ident}\b.*?(?=^\[(?:Exigence|Besoin|Test|Résultat)\]\s|^#{{1,6}}\s|\Z)"


def edit_element(path: Path, ident: str, transform) -> None:
    """Remplace le bloc de l'élément ``ident`` d'une copie de document par ``transform(bloc)``."""
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(_BLOCK.format(ident=re.escape(ident)), re.MULTILINE | re.DOTALL)
    matches = list(pattern.finditer(text))
    assert len(matches) == 1, (path.name, ident, len(matches))
    m = matches[0]
    path.write_text(text[:m.start()] + transform(m.group(0)) + text[m.end():], encoding="utf-8")


def replace_source(block: str, new: str) -> str:
    """Remplace la ligne ``[Source]`` d'un bloc (``new`` vide : ligne supprimée)."""
    out, n = re.subn(r"^\[Source\][^\n]*\n?", new + ("\n" if new else ""), block, count=1, flags=re.MULTILINE)
    assert n == 1, block
    return out
