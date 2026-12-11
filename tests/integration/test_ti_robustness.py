"""Robustesse et intégrité des documents.

TI_REQTRACK_0110_a — propagation des erreurs entre composants (volet orchestrateur ; volets CLI
et IHM ajoutés avec ces composants).
TI_REQTRACK_0130_a — garde d'écriture dans tous les composants (analyse, cache, enregistrement du
projet, instantané, comparaison, trois rendus de rapport, conversion JUnit).
"""
import builtins
import os
import re
import tempfile

import pytest

from reqtrack import guard
from reqtrack.core.analysis import analyse
from reqtrack.core.checks import CHECKS, CheckType
from reqtrack.core.impact import diff_snapshot, load_snapshot, save_snapshot
from reqtrack.core.junit import junit_to_markdown
from reqtrack.core.model import CheckSpec, DocumentRef
from reqtrack.core.project_io import load_project, save_project
from reqtrack.errors import ProtectedPathError
from reqtrack.reports import generate_report, preset

from _docs import sha256_tree
from vtools import spy_open as install_spy


# --------------------------------------------------------------------------- TI_0110
def _faulty_documents(p):
    """Un document absent et un document corrompu, du même type et avec les mêmes paramètres que SRS."""
    srs = p.document("SRS")
    return [DocumentRef(alias, path, srs.type, params=dict(srs.params))
            for alias, path in (("ABSENT", "ABSENT.md"), ("CORROMPU", "CORROMPU.docx"))]


def test_TI_REQTRACK_0110_a_errors_become_issues(docs_copy, monkeypatch, expected_docs):
    def boom(ctx, spec):
        raise RuntimeError("vérification d'extension défaillante")
        yield  # pragma: no cover
    monkeypatch.setitem(CHECKS, "ti_boom", CheckType("ti_boom", boom))
    (docs_copy.parent / "CORROMPU.docx").write_bytes(b"PK\x03\x04 ceci n'est pas un DOCX")
    p = load_project(docs_copy)
    p.documents += _faulty_documents(p)
    p.checks.append(CheckSpec("ti_boom", "warning", [], {}, "extension"))

    r = analyse(p)
    assert set(r.doc_errors) == {"ABSENT", "CORROMPU"}
    errors = {(i.code, i.doc) for i in r.issues if i.severity == "error"}
    assert errors == {("document_error", "ABSENT"), ("document_error", "CORROMPU"), ("check_failure", "")}
    failure = next(i for i in r.issues if i.code == "check_failure")
    assert "RuntimeError" in failure.message and failure.check == "extension"
    assert r.max_severity_reached(p.setting("fail_on"))
    # les autres documents sont analysés normalement
    assert all(c.ratio == 1.0 for c in r.coverage.values())
    stats = {s.alias: s for s in r.doc_stats}
    assert stats["ABSENT"].error and stats["CORROMPU"].error and stats["SRS"].elements == expected_docs["elements"]["SRS"]


@pytest.fixture
def faulty_project(docs_copy, monkeypatch):
    """Projet enregistré comportant un document absent, un DOCX corrompu et une vérification
    d'extension levant une exception."""
    def boom(ctx, spec):
        raise RuntimeError("vérification d'extension défaillante")
        yield  # pragma: no cover
    monkeypatch.setitem(CHECKS, "ti_boom", CheckType("ti_boom", boom))
    (docs_copy.parent / "CORROMPU.docx").write_bytes(b"PK\x03\x04 ceci n'est pas un DOCX")
    p = load_project(docs_copy)
    p.documents += _faulty_documents(p)
    p.checks.append(CheckSpec("ti_boom", "warning", [], {}, "extension"))
    path = docs_copy.parent / "defaillant.rqtk.yaml"
    save_project(p, path)
    return path


EXPECTED_ERRORS = {("document_error", "ABSENT"), ("document_error", "CORROMPU"), ("check_failure", "")}


def test_TI_REQTRACK_0110_a_cli_reports_errors(faulty_project, capsys):
    from reqtrack.cli import main
    assert main(["analyse", str(faulty_project), "--no-cache"]) == 1
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.lstrip().startswith("[error]")]
    assert len(lines) == 3
    for code, doc in EXPECTED_ERRORS:
        pattern = re.compile(rf"\[error\] {doc}\S*\s+{code} ")
        assert any(pattern.search(line) for line in lines), (code, doc, lines)


def test_TI_REQTRACK_0110_a_gui_shows_error_issues(faulty_project, make_app, pump):
    pytest.importorskip("tkinter")
    app = make_app(faulty_project)
    app.run_analysis()
    pump(app, lambda: not app.analysing, timeout=120)
    assert app.result is not None and app.dialogs.errors == []        # l'analyse se termine
    app.select_tab("issues")
    issues = app.tab("issues")
    issues.set_filters(severities=["error"])
    assert {(r[1], r[2]) for r in issues.rows()} == EXPECTED_ERRORS
    assert all(r[0] == "error" for r in issues.rows())
    app.select_tab("project")
    tree = app.tab("project").documents.tree
    assert tree.item("ABSENT", "tags") == ("error",) and tree.item("CORROMPU", "tags") == ("error",)
    assert tree.item("SRS", "tags") == ""


# --------------------------------------------------------------------------- TI_0130
WRITE_MODES = set("wax+")


@pytest.fixture
def io_journal(monkeypatch):
    """Journal ordonné des contrôles de la garde, ouvertures et renommages de fichiers."""
    journal = []
    real_open, real_replace, real_check = builtins.open, os.replace, guard.check_writable

    def spy_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, bytes)) or hasattr(file, "__fspath__"):
            # tempfile (fichiers temporaires internes des bibliothèques, ex. openpyxl) passe le
            # répertoire temporaire et un « opener » : journalisé à part
            action = "tempfile" if kwargs.get("opener") is not None else "open"
            journal.append((action, guard._norm(file), mode))
        return real_open(file, mode, *args, **kwargs)

    def spy_replace(src, dst, *args, **kwargs):
        journal.append(("replace", guard._norm(dst), ""))
        return real_replace(src, dst, *args, **kwargs)

    def spy_check(path, *args, **kwargs):
        result = real_check(path, *args, **kwargs)  # n'est journalisé que s'il réussit
        journal.append(("check", guard._norm(path), ""))
        return result
    install_spy(monkeypatch, spy_open)
    monkeypatch.setattr(os, "replace", spy_replace)
    monkeypatch.setattr(guard, "check_writable", spy_check)
    return journal


def test_TI_REQTRACK_0130_a_writes_go_through_guard(docs_copy, tmp_path, junit_file, io_journal):
    before = sha256_tree(docs_copy.parent)
    p = load_project(docs_copy)
    docs = {guard._norm(p.resolve_path(d)) for d in p.documents}

    r = analyse(p)                                   # extraction + écriture du cache
    analyse(p)                                       # lecture du cache
    save_project(p, docs_copy.with_name("enregistre.rqtk.yaml"))
    snap = save_snapshot(r, tmp_path / "instantane.yaml")
    diff_snapshot(analyse(p), load_snapshot(snap))
    for fmt in ("html", "docx", "xlsx"):
        generate_report(r, preset("synthese_couverture"), tmp_path / f"rapport.{fmt}")
    generate_report(r, preset("comparaison", snapshot=str(snap)), tmp_path / "comparaison.xlsx")
    junit_to_markdown(junit_file, tmp_path / "RT_junit.md", r"TU_X_\d{4}_[a-z]")
    for target in (p.resolve_path(p.documents[0]), p.resolve_path(p.documents[5])):
        with pytest.raises(ProtectedPathError):
            save_project(p, target)
        with pytest.raises(ProtectedPathError):
            save_snapshot(r, target)
        with pytest.raises(ProtectedPathError):
            generate_report(r, preset("anomalies"), target)
        with pytest.raises(ProtectedPathError):
            junit_to_markdown(junit_file, target, r"TU_X_\d{4}_[a-z]", force=True)

    checked: set[str] = set()
    writes = 0
    for action, path, mode in io_journal:
        if action == "check":
            checked.add(path)
        elif action == "tempfile":
            continue
        elif action == "replace" or WRITE_MODES & set(mode):
            writes += 1
            assert path in checked, (action, path, mode)
            assert path not in docs, (action, path, mode)
    assert writes >= 12 * 2 + 2 * 2 + 4 * 2 + 1  # cache, projet, instantané, rapports, JUnit
    temp_dirs = {path for action, path, _ in io_journal if action == "tempfile"}
    assert temp_dirs <= {guard._norm(tempfile.gettempdir())}
    doc_modes = {mode for action, path, mode in io_journal if action == "open" and path in docs}
    assert doc_modes and not any(WRITE_MODES & set(m) for m in doc_modes)
    assert sha256_tree(docs_copy.parent) == before
