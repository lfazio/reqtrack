"""TU_REQTRACK_0570_a — activation des vérifications (SDD_REQTRACK_FR_0260_a, FR_0460_a, FR_0660_a)."""
from __future__ import annotations

import pytest
from vtools import MINI_DOCS, MINI_LINKS

from reqtrack import __version__
from reqtrack.cli import main
from reqtrack.core.analysis import analyse
from reqtrack.core.checks import enabled_summary
from reqtrack.core.model import CheckSpec
from reqtrack.core.project_io import load_project, save_project, validate_project
from reqtrack.errors import ProjectError, ReqtrackError

# vérification propre au projet : justification obligatoire dans DOWN, où aucune exigence n'en a
OWN = {"name": "JUSTIF_DOWN", "kind": "attribute_required", "severity": "warning", "documents": ["DOWN"],
       "params": {"attribute": "justification"}}
# vérification de la bibliothèque standard : source obligatoire dans UP, où aucune exigence n'en a
GENERIC = {"use": "SOURCE_OBLIGATOIRE", "documents": ["UP"], "severity": "error"}
DERIVED = {"use": "DERIVEES_JUSTIFIEES", "documents": ["DOWN"]}


def _by_code(result, code):
    return [i for i in result.issues if i.code == code]


def test_TU_REQTRACK_0570_a_yaml_round_trip():
    spec = CheckSpec.from_dict({**OWN, "enabled": False}, "checks[0]")
    assert spec.enabled is False and spec.to_dict()["enabled"] is False
    active = CheckSpec.from_dict(OWN, "checks[1]")
    assert active.enabled is True and "enabled" not in active.to_dict()
    assert CheckSpec.from_dict(active.to_dict(), "x") == active
    with pytest.raises(ProjectError) as err:
        CheckSpec.from_dict({**OWN, "enabled": "non"}, "checks[2]")
    assert err.value.key_path == "checks[2].enabled"


def test_TU_REQTRACK_0570_a_disabled_checks_not_run(make_project, tmp_path):
    project = make_project(MINI_DOCS, MINI_LINKS, checks=[OWN, GENERIC])
    names = [c.name or c.use for c in project.checks]
    before = analyse(project, use_cache=False)
    own_issues, generic_issues = _by_code(before, "attribute_required"), _by_code(before, "reference_required")
    assert {i.doc for i in own_issues} == {"DOWN"} and {i.doc for i in generic_issues} == {"UP"}
    for check in project.checks:
        check.enabled = False
    assert enabled_summary(project) == (0, [c.name or c.use for c in project.checks])
    after = analyse(project, use_cache=False)
    assert not _by_code(after, "attribute_required") and not _by_code(after, "reference_required")
    assert len(after.issues) == len(before.issues) - len(own_issues) - len(generic_issues)
    # réglages conservés, enregistrés et relus ; anomalies retrouvées après réactivation
    path = tmp_path / "proj" / "p.rqtk.yaml"
    save_project(project, path)
    text = path.read_text(encoding="utf-8")
    assert text.count("enabled: false") == 2 and "attribute: justification" in text
    again = load_project(path, plugins=False)
    assert [c.enabled for c in again.checks] == [False, False]
    for check in again.checks:
        check.enabled = True
    assert enabled_summary(again) == (2, [])
    assert len(analyse(again, use_cache=False).issues) == len(before.issues)
    assert names == [c.name or c.use for c in again.checks]


def test_TU_REQTRACK_0570_a_disabled_derived_scope(make_project):
    project = make_project(MINI_DOCS, MINI_LINKS, checks=[DERIVED])
    scoped = analyse(project, use_cache=False)
    project.checks[0].enabled = False
    unscoped = analyse(project, use_cache=False)
    # B_3_a dérivée justifiée : information dans les deux cas ; périmètre inchangé pour les autres
    assert [i for i in scoped.issues if i.code == "derived"] == [i for i in unscoped.issues if i.code == "derived"]


def test_TU_REQTRACK_0570_a_disabled_invalid_checks(make_project):
    project = make_project(MINI_DOCS, MINI_LINKS, checks=[
        {"use": "INCONNUE", "documents": ["UP"], "enabled": False},
        {"kind": "attribute_required", "severity": "warning", "documents": ["UP"], "params": {}, "enabled": False}])
    issues = validate_project(project, ["attribute_required"])
    assert issues and all(i.severity == "warning" for i in issues)
    assert {i.key_path for i in issues} >= {"checks[0].use"}
    result = analyse(project, use_cache=False)              # analyse non bloquée
    assert not [i for i in result.issues if i.code == "check_failure"]
    project.checks[0].enabled = True                        # réactivée : erreur bloquante
    assert any(i.severity == "error" for i in validate_project(project))
    with pytest.raises(ReqtrackError):
        analyse(project, use_cache=False)


def test_TU_REQTRACK_0570_a_cli(make_project, tmp_path, capsys):
    project = make_project(MINI_DOCS, MINI_LINKS, checks=[OWN, {**GENERIC, "enabled": False}])
    path = tmp_path / "proj" / "p.rqtk.yaml"
    save_project(project, path)
    main(["analyse", str(path), "--no-cache", "--fail-on", "never"])
    out = capsys.readouterr().out
    assert "Vérifications : 1 active(s), 1 désactivée(s) : SOURCE_OBLIGATOIRE" in out
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"reqtrack {__version__}"
