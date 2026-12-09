"""TI_REQTRACK_0140_a — boucle JUnit → rapport de test modificateur → statuts propagés, sur une copie
de la documentation REQTRACK : seuls les résultats sont capturés, ils complètent les cas du plan."""
import os
import re
import subprocess
import sys

from reqtrack.core.analysis import analyse
from reqtrack.core.junit import junit_to_markdown, titles_from_project
from reqtrack.core.project_io import load_project, save_project
from reqtrack.core.vv import Verdict, VStatus

from _docs import DOCS, ROOT, edit_element, sha256_tree

PATTERN = r"TI_REQTRACK_\d{4}_[a-z]"
RENAMED = "TI_REQTRACK_0010_a"          # cas révisé dans le plan (indice b) après la campagne
FAILED = "TI_REQTRACK_0030_a"
UNKNOWN = "TI_REQTRACK_9999_a"


def _junit(ids):
    cases = []
    for ident in ids + [UNKNOWN]:
        body = '<failure message="assertion échouée">trace</failure>' if ident == FAILED else ""
        cases.append(f'<testcase classname="tests.integration.test_x" name="test_{ident}_cas">{body}</testcase>')
    return ('<?xml version="1.0" encoding="utf-8"?>\n<testsuites><testsuite name="pytest">'
            + "".join(cases) + "</testsuite></testsuites>\n")


def test_TI_REQTRACK_0140_a_modifier_loop(docs_copy, tmp_path, expected_docs):
    originals = sha256_tree(DOCS, "*")
    d = docs_copy.parent
    ids = re.findall(rf"^\[Test\]\s+({PATTERN})", (d / "PTI_REQTRACK.md").read_text(encoding="utf-8"), re.M)
    n = expected_docs["elements"]["PTI"]
    assert len(ids) == n and RENAMED in ids and FAILED in ids

    # 1. campagne : JUnit converti en rapport Markdown (identifiants à l'indice de la campagne)
    xml = tmp_path / "junit_integration.xml"
    xml.write_text(_junit(ids), encoding="utf-8")
    p = load_project(docs_copy)
    out = junit_to_markdown(xml, d / "RTI_campagne.md", PATTERN, title="RTI", version="0.1.0", date="2026-12-09",
                            titles=titles_from_project(p))
    text = out.read_text(encoding="utf-8")
    assert f"[Test] {FAILED} : " in text and "[Resultat] FAIL\n\n[Justification] Échec : assertion échouée" in text

    # 2. le plan évolue après la campagne : un cas passe à l'indice b
    edit_element(d / "PTI_REQTRACK.md", RENAMED, lambda b: b.replace(RENAMED, "TI_REQTRACK_0010_b", 1))
    p.document("RTI").path = out.name
    assert p.document("RTI").modifies == "PTI"
    r = analyse(p, use_cache=False)
    g = r.graph

    # 3. rattachement des blocs : exact, indice courant (avertissement), inconnu (avertissement)
    status = {m.id: g.modification_status[m.key] for m in g.modifier_elements("RTI")}
    assert status[RENAMED] == ("obsolete", "TI_REQTRACK_0010_b") and status[UNKNOWN] == ("unknown", None)
    assert all(s == ("resolved", i) for i, s in status.items() if i not in (RENAMED, UNKNOWN))
    warnings = {(i.code, i.element) for i in r.issues if i.doc == "RTI"}
    assert warnings == {("modifier_obsolete", RENAMED), ("modifier_unknown", UNKNOWN)}
    assert r.count("error") == 0                               # justification présente pour le FAIL

    # 4. surcouche et statuts : verdict du bloc sur le cas, propagé vers les exigences amont
    case = g.element(("PTI", "TI_REQTRACK_0010_b"))
    assert case.attr("verdict") == "PASS" and r.vv.test_status[case.key] == Verdict.PASSED
    failed = g.element(("PTI", FAILED))
    assert failed.attr("verdict") == "FAIL" and "assertion échouée" in failed.attr("justification")
    assert r.vv.test_status[failed.key] == Verdict.FAILED
    assert sum(s == Verdict.PASSED for k, s in r.vv.test_status.items() if k[0] == "PTI") == n - 1
    sds = g.parents(failed.key, "vérifie")
    assert sds and all(r.vv.req_status[e.key] == VStatus.FAILED for e in sds)
    srs = {up.key for e in sds for up in g.parents(e.key, "couvre")}
    assert srs and all(r.vv.req_status[k] == VStatus.FAILED for k in srs)
    # les autres rapports, inchangés, complètent toujours leur plan
    assert all(g.results(t.key) for a in ("PTA", "PTV", "PTU") for t in g.elements(a))

    # 5. ligne de commande sur le projet enregistré : décompte des cas complétés
    save_project(p, docs_copy)
    env = dict(os.environ, PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    proc = subprocess.run([sys.executable, "-m", "reqtrack", "analyse", str(docs_copy), "--no-cache"], cwd=tmp_path,
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr
    line = next(l for l in proc.stdout.splitlines() if l.strip().startswith("RTI → PTI"))
    assert line.split()[3:6] == [str(n + 1), "blocs", f"{n}/{n}"]
    assert "modifier_unknown" in proc.stdout and "modifier_obsolete" in proc.stdout

    # 6. les documents originaux ne sont jamais modifiés
    assert sha256_tree(DOCS, "*") == originals
