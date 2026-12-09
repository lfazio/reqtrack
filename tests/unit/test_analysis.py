"""TU_REQTRACK_0300_a, TU_REQTRACK_0400_a (journalisation de l'analyse)."""
import dataclasses
import threading

import pytest

from reqtrack import log
from reqtrack.core.analysis import analyse
from reqtrack.errors import AnalysisCancelled, ProjectError

DOCS = {"UP": ("REQ", "[R] A_1_a : a\n"), "DOWN": ("REQ", "[R] B_1_a : b\n[S] A_1_a\n")}
LINKS = [("DOWN", "UP", "couvre")]


def test_TU_REQTRACK_0300_a_progress_sequence(make_project):
    calls = []
    r = analyse(make_project(DOCS, LINKS), progress=lambda p, m: calls.append((p, m)), use_cache=False)
    pcts = [p for p, _ in calls]
    assert pcts[0] == 0 and pcts[-1] == 100 and pcts == sorted(pcts)
    assert {85, 90, 95} <= set(pcts) and any("DOWN" in m for _, m in calls)
    assert r.coverage["DOWN>UP"].ratio == 1.0 and r.duration > 0
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.duration = 0
    with pytest.raises(TypeError):
        r.coverage["x"] = None


def test_TU_REQTRACK_0300_a_cancel(make_project):
    cancel = threading.Event()

    def progress(pct, msg):
        if pct >= 40:
            cancel.set()
    with pytest.raises(AnalysisCancelled):
        analyse(make_project(DOCS, LINKS), progress=progress, cancel=cancel, use_cache=False)


def test_TU_REQTRACK_0300_a_invalid_project(make_project):
    p = make_project(DOCS, [("DOWN", "ABSENT", "couvre")])
    with pytest.raises(ProjectError, match="ABSENT"):
        analyse(p)


def test_TU_REQTRACK_0300_a_threshold(make_project):
    r = analyse(make_project({**DOCS, "DOWN": ("REQ", "[R] B_1_a : b\n[S] A_9_a\n")}, LINKS), use_cache=False)
    assert r.max_severity_reached("error") and r.max_severity_reached("warning")
    assert not r.max_severity_reached("never")


def test_TU_REQTRACK_0400_a_analysis_logged(make_project, tmp_path):
    path = log.setup_logging(verbose=True, directory=tmp_path / "logs")
    p = make_project({**DOCS, "GONE": ("REQ", "")}, LINKS)
    (p.base_dir / "GONE.md").unlink()
    analyse(p)
    analyse(p)
    for h in log.logger.handlers:
        h.flush()
    text = path.read_text(encoding="utf-8")
    assert "document UP : 1 éléments" in text and "(cache)" in text
    assert "document GONE non analysé" in text and "Traceback" in text
    assert "analyse terminée" in text
