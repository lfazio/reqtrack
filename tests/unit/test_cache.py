"""TU_REQTRACK_0200_a."""
import os

from reqtrack.core.cache import CaptureCache
from reqtrack.core.capture import capture_text
from reqtrack.core.model import DocType, ElementRule, ReferenceRule, RegexSpec

DT = DocType("T", ElementRule(RegexSpec(r"^\[R\] (?P<id>R\d+) : (?P<title>.+)$")),
             references=[ReferenceRule("s", RegexSpec(r"^\[S\] (?P<refs>.+)$"))])


def test_TU_REQTRACK_0200_a_round_trip_and_invalidation(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("[R] R1 : Été\n[S] B1, B2\n", encoding="utf-8")
    elements = capture_text(doc.read_text(encoding="utf-8"), DT, "DOC")
    cache = CaptureCache(tmp_path / ".cache")
    key = cache.key(doc, DT)
    cache.put("DOC", key, elements)
    assert (tmp_path / ".cache" / "DOC.yaml").read_text(encoding="utf-8").startswith("schema_version: 1")
    assert cache.get("DOC", key) == elements
    # date de modification changée
    st = doc.stat()
    os.utime(doc, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
    assert cache.key(doc, DT) != key and cache.get("DOC", cache.key(doc, DT)) is None
    # type modifié
    other = DocType("T", ElementRule(RegexSpec(r"^\[R\] (?P<id>R\d+)")))
    assert cache.key(doc, other) != cache.key(doc, DT)


def test_TU_REQTRACK_0200_a_corrupted_cache_rewritten(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("[R] R1 : Un\n", encoding="utf-8")
    cache = CaptureCache(tmp_path / ".cache")
    (tmp_path / ".cache").mkdir()
    cache.file_for("D/1").write_text("{ cassé: [", encoding="utf-8")
    key = cache.key(doc, DT)
    assert cache.get("D/1", key) is None
    cache.put("D/1", key, [])
    assert cache.get("D/1", key) == []
    assert cache.file_for("D/1").name == "D_1.yaml"
