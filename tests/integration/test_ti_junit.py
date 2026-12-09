"""TI_REQTRACK_0080_a — boucle JUnit → rapport de test Markdown → analyse V&V."""
import re

import pytest

from reqtrack.core.analysis import analyse
from reqtrack.core.junit import junit_to_markdown
from reqtrack.core.project_io import load_project
from reqtrack.core.vv import Verdict, VStatus
from reqtrack.errors import ProtectedPathError

OUTCOMES = ["", '<failure message="assertion">trace</failure>', "<skipped/>", '<error message="boom"/>']
EXPECTED = [Verdict.PASSED, Verdict.FAILED, Verdict.NOT_RUN, Verdict.FAILED]


def _junit(ids):
    cases = [f'<testcase classname="tests.unit.test_m{i % 7}" name="test_{ident}_cas" time="0.01">'
             f"{OUTCOMES[i % 4]}</testcase>" for i, ident in enumerate(ids)]
    # un second cas en échec pour le premier identifiant : KO l'emporte sur OK
    cases.append(f'<testcase classname="tests.unit.test_x" name="test_{ids[0]}_bis"><failure/></testcase>')
    return ('<?xml version="1.0" encoding="utf-8"?>\n<testsuites><testsuite name="pytest">'
            + "".join(cases) + "</testsuite></testsuites>\n")


def test_TI_REQTRACK_0080_a_junit_loop(docs_copy):
    d = docs_copy.parent
    ids = re.findall(r"^\[Test\]\s+(TU_REQTRACK_\d{4}_[a-z])", (d / "PTU_REQTRACK.md").read_text(encoding="utf-8"), re.M)
    assert len(ids) == 41
    xml = d / "junit.xml"
    xml.write_text(_junit(ids), encoding="utf-8")
    p = load_project(docs_copy)                       # documents protégés
    with pytest.raises(ProtectedPathError):
        junit_to_markdown(xml, d / "RTU_REQTRACK.md", r"TU_REQTRACK_\d{4}_[a-z]", force=True)
    out = junit_to_markdown(xml, d / "RTU_junit.md", r"TU_REQTRACK_\d{4}_[a-z]", title="RTU", version="0.1.0",
                            date="2026-12-08")
    p.document("RTU").path = out.name
    r = analyse(p, use_cache=False)

    expected = {ident: EXPECTED[i % 4] for i, ident in enumerate(ids)}
    expected[ids[0]] = Verdict.FAILED
    assert {ident: r.vv.test_status[("PTU", ident)] for ident in ids} == expected
    assert r.coverage["RTU>PTU"].ratio == 1.0 and not r.vv.tests_without_result
    assert not [i for i in r.issues if i.doc == "RTU" and i.severity == "error"]
    # propagation : une exigence SDD vérifiée par un cas KO est en échec, ainsi que ses amonts
    failed_test = ("PTU", ids[1])
    sdd = r.graph.parents(failed_test, "vérifie")[0]
    assert r.vv.req_status[sdd.key] == VStatus.FAILED
    assert all(r.vv.req_status[up.key] == VStatus.FAILED for up in r.graph.parents(sdd.key, "couvre"))
