"""TI_REQTRACK_0020_a — chaîne de persistance du projet (modèle ↔ YAML ↔ validation)."""
from reqtrack.compat import read_text, yaml_load
from reqtrack.core.checks import CHECKS
from reqtrack.core.project_io import load_project, project_to_dict, save_project, validate_project

from _docs import DOCS, DOCS_PROJECT, sha256_tree

TOP_KEYS = ["schema_version", "project", "settings", "plugins", "doc_types", "documents",
            "links", "checks", "conformity", "reports"]


def _model(p):
    return (p.name, p.version, p.description, dict(p.settings), list(p.plugins), dict(p.doc_types),
            list(p.links), list(p.checks), [dict(r) for r in p.reports])


def test_TI_REQTRACK_0020_a_save_elsewhere_and_reload(tmp_path):
    before = sha256_tree(DOCS, "*")
    p = load_project(DOCS_PROJECT)
    assert not [i for i in validate_project(p, CHECKS.keys()) if i.severity == "error"]
    doc_paths = {d.alias: p.resolve_path(d).resolve() for d in p.documents}
    out = save_project(p, tmp_path / "ailleurs" / "copie.rqtk.yaml")
    q = load_project(out)
    assert _model(q) == _model(p)
    assert [(d.alias, d.type, d.description) for d in q.documents] == \
        [(d.alias, d.type, d.description) for d in p.documents]
    assert {d.alias: q.resolve_path(d).resolve() for d in q.documents} == doc_paths
    assert not [i for i in validate_project(q, CHECKS.keys()) if i.severity == "error"]
    text = read_text(out)
    assert text.startswith("#")
    assert list(yaml_load(text)) == TOP_KEYS
    assert sha256_tree(DOCS, "*") == before  # la documentation d'origine est intacte


def test_TI_REQTRACK_0020_a_relative_paths_kept(docs_copy):
    original = yaml_load(read_text(docs_copy))
    p = load_project(docs_copy)
    out = save_project(p, docs_copy.with_name("autre.rqtk.yaml"))
    saved = yaml_load(read_text(out))
    assert [d["path"] for d in saved["documents"]] == [d["path"] for d in original["documents"]]
    assert saved["doc_types"] == project_to_dict(load_project(docs_copy))["doc_types"]
