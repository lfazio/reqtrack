"""TU_REQTRACK_0100_a, TU_REQTRACK_0110_a, TU_REQTRACK_0120_a."""
from pathlib import Path

import pytest

from reqtrack import guard
from reqtrack.compat import read_text, yaml_load
from reqtrack.core import project_io as pio
from reqtrack.core.model import (CheckSpec, DocType, DocumentRef, ElementRule, Link, Project,
                                 RegexSpec)
from reqtrack.errors import ProjectError, ProtectedPathError

PROJECT_YAML = r"""
schema_version: 1
project: {name: Essai, version: 1.0, description: Projet de test}
settings: {propagate_status: false}
doc_types:
  REQ:
    role: exigence
    element:
      start: '^\[R\]\s+(?P<id>R\d+)\s*:\s*(?P<title>.+)$'
    references:
      - {name: source, pattern: '^\[S\]\s*(?P<refs>.+)$', item_pattern: 'B\d+', kind: couvre}
    attributes:
      - {name: prio, pattern: '^\[P\]\s*(?P<value>\w+)', flags: [MULTILINE, IGNORECASE]}
documents:
  - {alias: REQ, path: req.md, type: REQ}
links: []
checks:
  - {kind: attribute_required, severity: warning, documents: [REQ], params: {attribute: prio}}
reports:
  - {name: perso, title: Rapport, sections: []}
"""


def write_project(tmp_path, text=PROJECT_YAML, name="projet.rqtk.yaml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- TU_0100
def test_TU_REQTRACK_0100_a_load_complete(tmp_path):
    p = pio.load_project(write_project(tmp_path))
    assert (p.name, p.version, p.base_dir) == ("Essai", "1.0", tmp_path.resolve())
    assert p.settings["propagate_status"] is False and p.settings["cache_dir"] == ".reqtrack_cache"
    dt = p.doc_types["REQ"]
    assert dt.element.start.flags == ["MULTILINE"]                      # forme abrégée
    assert dt.attributes[0].pattern.flags == ["MULTILINE", "IGNORECASE"]
    assert dt.references[0].item_pattern == r"B\d+"
    assert p.checks[0] == CheckSpec("attribute_required", "warning", ["REQ"], {"attribute": "prio"})
    assert p.reports[0]["name"] == "perso"
    assert guard.is_protected(tmp_path / "req.md")


@pytest.mark.parametrize("text, key_path", [
    ("documents: [{alias: A, type: T}]", "documents[0].path"),
    ("doc_types: {T: {role: exigence}}", "doc_types.T.element"),
    ("doc_types: {T: {element: {start: 'x'}, references: [{name: r}]}}", "doc_types.T.references[0].pattern"),
    ("links: [{downstream: A}]", "links[0].upstream"),
    ("documents: {A: 1}", "documents"),
    ("schema_version: 99", "schema_version"),
])
def test_TU_REQTRACK_0100_a_load_errors_key_path(tmp_path, text, key_path):
    with pytest.raises(ProjectError) as info:
        pio.load_project(write_project(tmp_path, text))
    assert info.value.key_path == key_path


def test_TU_REQTRACK_0100_a_invalid_yaml(tmp_path):
    with pytest.raises(ProjectError, match="YAML invalide"):
        pio.load_project(write_project(tmp_path, "a: [b"))


def test_TU_REQTRACK_0100_a_save_relative_paths_and_round_trip(tmp_path):
    outside = tmp_path / "ailleurs" / "ext.pdf"
    proj_dir = tmp_path / "projet"
    p = pio.load_project(write_project(tmp_path))
    p.documents.append(DocumentRef("EXT", str(outside), "REQ"))
    saved = pio.save_project(p, proj_dir / "copie.rqtk.yaml")
    data = yaml_load(read_text(saved))
    assert list(data)[:3] == ["schema_version", "project", "settings"]
    assert data["documents"][0]["path"] == str((tmp_path / "req.md").resolve())  # hors du répertoire
    assert data["documents"][1]["path"] == str(outside.resolve())
    inside = proj_dir / "sous" / "doc.md"
    p.documents.append(DocumentRef("IN", str(inside), "REQ"))
    pio.save_project(p, saved)
    data = yaml_load(read_text(saved))
    assert data["documents"][2]["path"] == "sous/doc.md"
    reloaded = pio.load_project(saved)
    assert reloaded.doc_types == p.doc_types and reloaded.checks == p.checks
    assert [reloaded.resolve_path(d).resolve() for d in reloaded.documents] == \
           [p.resolve_path(d).resolve() for d in p.documents]


def test_TU_REQTRACK_0100_a_save_never_overwrites_document(tmp_path):
    p = pio.load_project(write_project(tmp_path))
    doc = tmp_path / "req.md"
    doc.write_text("contenu d'origine", encoding="utf-8")
    with pytest.raises(ProtectedPathError):
        pio.save_project(p, doc)
    assert doc.read_text(encoding="utf-8") == "contenu d'origine"


def test_TU_REQTRACK_0100_a_failed_write_keeps_original(tmp_path, monkeypatch):
    path = write_project(tmp_path)
    p = pio.load_project(path)
    monkeypatch.setattr(pio.guard.os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("disque plein")))
    with pytest.raises(OSError):
        pio.save_project(p, path)
    assert path.read_text(encoding="utf-8") == PROJECT_YAML
    assert not list(tmp_path.glob(".*.tmp"))


# --------------------------------------------------------------------------- TU_0110
def test_TU_REQTRACK_0110_a_validate_each_defect(tmp_path):
    good = DocType("T", ElementRule(RegexSpec(r"^(?P<id>\w+)")))
    bad = DocType("U", ElementRule(RegexSpec(r"^(?P<id>\w+")), role="autre")
    p = Project(base_dir=tmp_path, doc_types={"T": good, "U": bad},
                documents=[DocumentRef("A", "a.md", "T"), DocumentRef("A", "b.md", "X"),
                           DocumentRef(" ", "c.md", "T")],
                links=[Link("A", "Z", "relie")],
                checks=[CheckSpec("inconnu", "grave", ["Q"])])
    issues = {(i.key_path, i.message.split(" (")[0]) for i in pio.validate_project(p, check_kinds={"id_pattern"})}
    paths = {k for k, _ in issues}
    assert {"documents[1].alias", "documents[1].type", "documents[2].alias", "doc_types.U.role",
            "doc_types.U.element.start", "links[0].upstream", "links[0].kind", "checks[0].kind",
            "checks[0].severity", "checks[0].documents[0]"} <= paths
    assert "links[0].downstream" not in paths
    assert pio.validate_project(Project(base_dir=tmp_path, doc_types={"T": good},
                                        documents=[DocumentRef("A", "a.md", "T")])) == []


# --------------------------------------------------------------------------- TU_0120
def test_TU_REQTRACK_0120_a_types_library(tmp_path):
    p = pio.load_project(write_project(tmp_path))
    lib = pio.export_doc_types(p.doc_types, tmp_path / "types.yaml")
    imported = pio.import_doc_types(lib)
    assert imported == p.doc_types
    names = pio.merge_doc_types(p, imported)
    assert names == {"REQ": "REQ_2"} and set(p.doc_types) == {"REQ", "REQ_2"}
    names = pio.merge_doc_types(p, pio.import_doc_types(lib), replace=True)
    assert names == {"REQ": "REQ"} and len(p.doc_types) == 2


def test_TU_REQTRACK_0120_a_preferences(tmp_path):
    d = tmp_path / "prefs"
    assert pio.load_preferences(d) == pio.Preferences()
    d.mkdir()
    (d / "settings.yaml").write_text("[pas, un, dictionnaire", encoding="utf-8")
    assert pio.load_preferences(d) == pio.Preferences()
    prefs = pio.Preferences(geometry="800x600+0+0", last_dir=str(tmp_path))
    for i in range(12):
        prefs.add_recent(tmp_path / f"p{i}.yaml")
    prefs.add_recent(tmp_path / "p5.yaml")
    pio.save_preferences(prefs, d)
    loaded = pio.load_preferences(d)
    assert len(loaded.recent_projects) == 10
    assert loaded.recent_projects[0].endswith("p5.yaml") and loaded.recent_projects[1].endswith("p11.yaml")
    assert loaded.geometry == "800x600+0+0"


def test_TU_REQTRACK_0100_a_plugins_loaded_from_project_dir(tmp_path):
    from reqtrack import extractors
    (tmp_path / "mon_extension_rqtk.py").write_text(
        "from reqtrack.extractors import register_extractor\n"
        "from reqtrack.extractors.text_ext import extract_text\n"
        "register_extractor('ext_plugin', ['.plug'], extract_text)\n", encoding="utf-8")
    pio.load_project(write_project(tmp_path, "plugins: [mon_extension_rqtk]\n"))
    assert "ext_plugin" in extractors.extractor_names()
    with pytest.raises(ProjectError) as info:
        pio.load_project(write_project(tmp_path, "plugins: [module_absent_rqtk]\n", "p2.yaml"))
    assert info.value.key_path == "plugins[0]"
