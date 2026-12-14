"""TU_REQTRACK_0630_a — réponses admises des verdicts (table des verdicts, paramètres du rapport
balisé standard, vérifications VERDICT_RECONNU et JUSTIFICATION_ECHEC)."""
from __future__ import annotations

import textwrap

from reqtrack.core import library as libs
from reqtrack.core import project_io as pio
from reqtrack.core.analysis import analyse
from reqtrack.core.capture import capture
from reqtrack.core.checks import CHECKS
from reqtrack.core.model import DocType, ElementRule, RegexSpec
from reqtrack.core.vv import Verdict, admitted_answers, match_verdict
from reqtrack.extractors import extract

IDS = r"TV_\d{4}_[a-z]"


def write(path, text):
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return path


def table(verdict_map) -> DocType:
    return DocType("T", ElementRule(RegexSpec("x")), role="résultat", verdict_attribute="verdict",
                   verdict_map=verdict_map)


def report_type(**params) -> DocType:
    return libs.instantiate(libs.standard_library().doc_types["RAPPORT_TEST_BALISE"], {"identifiant": IDS, **params})


# --------------------------------------------------------------------------- 1. correspondance
def test_TU_REQTRACK_0630_a_match_verdict():
    dt = table({"Conforme|C|PASS": "PASSED", "Non conforme|NC|NOK": "FAILED", "": "NOT_RUN",
                "(": "NOT_RUN", "N/A": "NOT_APPLICABLE", "ZZ": "INCONNU"})
    cases = {"Conforme": Verdict.PASSED, "conforme": Verdict.PASSED, "  c ": Verdict.PASSED,
             "NON   CONFORME": Verdict.FAILED, "Non\tconforme": Verdict.FAILED, "nc": Verdict.FAILED,
             "NOK": Verdict.FAILED, "n/a": Verdict.NOT_APPLICABLE}
    for value, expected in cases.items():
        assert match_verdict(dt, value) is expected, value
    # « NC » n'est pas « C » ; clé vide (aucune réponse), clé invalide et verdict inconnu ignorés
    assert match_verdict(dt, "Conforme partiellement") is None
    for value in ("", "   ", None, "(", "ZZ", "Peut-être"):
        assert match_verdict(dt, value) is None, value
    assert match_verdict(None, "PASS") is None
    assert admitted_answers(dt) == ("Réussi : Conforme|C|PASS ; Échoué : Non conforme|NC|NOK ; "
                                    "Non exécuté : ( ; Non applicable : N/A ; INCONNU : ZZ")
    assert admitted_answers(None) == "—"


# --------------------------------------------------------------------------- 2. type standard paramétré
def test_TU_REQTRACK_0630_a_standard_report_parameters(tmp_path):
    # sans paramètre de verdict : comportement antérieur (PASS, OK, FAIL, KO, NE, NA)
    dt = report_type()
    assert dt.verdict_map == {"PASS|OK": "PASSED", "FAIL|KO": "FAILED", "NE": "NOT_RUN", "NA": "NOT_APPLICABLE"}
    expected = {"PASS": "PASSED", "ok": "PASSED", "FAIL": "FAILED", "KO": "FAILED", "NE": "NOT_RUN",
                "NA": "NOT_APPLICABLE", "Conforme": None}
    assert {v: (match_verdict(dt, v).name if match_verdict(dt, v) else None) for v in expected} == expected

    # réponses choisies par le document ; une liste vide n'admet aucune réponse
    dt = report_type(succes="Conforme|C", echec="Non conforme|NC|NOK", non_execute="", non_applicable="N/A")
    assert dt.verdict_map == {"Conforme|C": "PASSED", "Non conforme|NC|NOK": "FAILED", "": "NOT_RUN",
                              "N/A": "NOT_APPLICABLE"}
    assert match_verdict(dt, "NE") is None and match_verdict(dt, "PASS") is None
    assert match_verdict(dt, "non conforme") is Verdict.FAILED
    assert match_verdict(dt, "N/A") is Verdict.NOT_APPLICABLE

    # balise par défaut : [Résultat], [Resultat] et [RésultatGlobal] ; réponse de plusieurs mots entière ;
    # « [Résultat attendu] » n'est pas un verdict
    path = write(tmp_path / "rt.md", """
        [Test] TV_0001_a : un
        [RésultatGlobal] Non Conforme
        [Justification] écart
        [Test] TV_0002_a
        [Resultat] C
        [Test] TV_0003_a
        [Résultat global] Conforme
        [Test] TV_0004_a
        [Résultat attendu] Conforme
        """)
    elements = capture(extract(path, {}), "RT", dt)
    assert [(e.id, e.attr("verdict")) for e in elements] == [
        ("TV_0001_a", "Non Conforme"), ("TV_0002_a", "C"), ("TV_0003_a", "Conforme"), ("TV_0004_a", "")]
    # balise propre au document
    dt = report_type(balise_resultat="Verdict client", succes="Conforme")
    path = write(tmp_path / "rt2.md", "[Test] TV_0001_a\n[Verdict client] conforme\n[Résultat] Conforme\n")
    assert [e.attr("verdict") for e in capture(extract(path, {}), "RT", dt)] == ["conforme"]


# --------------------------------------------------------------------------- 3. analyse et vérifications
PLAN = """
[Test] TV_0001_a : conforme
[Source] SP_0001_a
[Test] TV_0002_a : C
[Source] SP_0001_a
[Test] TV_0003_a : non conforme sans justification
[Source] SP_0001_a
[Test] TV_0004_a : NC justifié
[Source] SP_0001_a
[Test] TV_0005_a : non applicable
[Source] SP_0001_a
[Test] TV_0006_a : réponse inconnue
[Source] SP_0001_a
[Test] TV_0007_a : verdict absent
[Source] SP_0001_a
[Test] TV_0008_a : NOK sans justification
[Source] SP_0001_a
"""
REPORT = """
[Test] TV_0001_a
[RésultatGlobal] Conforme
[Test] TV_0002_a
[RésultatGlobal] c
[Test] TV_0003_a
[RésultatGlobal] Non  conforme
[Test] TV_0004_a
[RésultatGlobal] NC
[Justification] écart accepté par le client
[Test] TV_0005_a
[RésultatGlobal] N/A
[Test] TV_0006_a
[RésultatGlobal] Peut-être
[Justification] à revoir
[Test] TV_0007_a
[Justification] oubli
[Test] TV_0008_a
[RésultatGlobal] NOK
"""


def test_TU_REQTRACK_0630_a_analysis_and_checks(tmp_path):
    write(tmp_path / "sp.md", "[Exigence] SP_0001_a : exigence\n[Source] Dérivée\n[Dérivée] essai\n")
    write(tmp_path / "pt.md", PLAN)
    write(tmp_path / "rt.md", REPORT)
    documents = [
        {"alias": "SP", "path": "sp.md", "type": "EXIGENCE_BALISEE", "params": {"identifiant": r"SP_\d{4}_[a-z]"}},
        {"alias": "PT", "path": "pt.md", "type": "PLAN_TEST_BALISE",
         "params": {"identifiant": IDS, "source": r"SP_\d{4}_[a-z]"}},
        {"alias": "RT", "path": "rt.md", "type": "RAPPORT_TEST_BALISE", "modifies": "PT",
         "params": {"identifiant": IDS, "succes": "Conforme|C", "echec": "Non conforme|NC|NOK",
                    "non_applicable": "N/A"}}]
    checks = [{"use": "VERDICT_RECONNU", "documents": ["RT"]}, {"use": "JUSTIFICATION_ECHEC", "documents": ["RT"]}]
    project = pio.project_from_dict({"documents": documents, "checks": checks,
                                     "links": [{"downstream": "PT", "upstream": "SP", "kind": "vérifie"}]}, tmp_path)
    assert pio.validate_project(project, CHECKS.keys()) == []
    result = analyse(project, use_cache=False)
    status = {k[1]: v.name for k, v in result.vv.test_status.items() if k[0] == "PT"}
    assert status == {"TV_0001_a": "PASSED", "TV_0002_a": "PASSED", "TV_0003_a": "FAILED", "TV_0004_a": "FAILED",
                      "TV_0005_a": "NOT_APPLICABLE", "TV_0006_a": "NOT_RUN", "TV_0007_a": "NOT_RUN",
                      "TV_0008_a": "FAILED"}
    found = sorted((i.code, i.element, i.severity) for i in result.issues
                   if i.code in ("verdict_unknown", "verdict_missing", "attribute_required"))
    assert found == [("attribute_required", "TV_0003_a", "error"), ("attribute_required", "TV_0008_a", "error"),
                     ("verdict_missing", "TV_0007_a", "error"), ("verdict_unknown", "TV_0006_a", "error")]
    unknown = next(i for i in result.issues if i.code == "verdict_unknown")
    assert "Peut-être" in unknown.message and "Conforme|C" in unknown.message and "Non conforme|NC|NOK" in unknown.message
    missing = next(i for i in result.issues if i.code == "attribute_required")
    assert "justification" in missing.message and "Échoué" in missing.message
    assert not [i for i in result.issues if i.code == "check_failure"]


def test_TU_REQTRACK_0630_a_check_parameters(tmp_path):
    """``when_verdict`` accepte une liste ou un texte ; seul un document à table des verdicts est contrôlé."""
    write(tmp_path / "pt.md", "[Test] TV_0001_a : a\n[Test] TV_0002_a : b\n")
    write(tmp_path / "rt.md", "[Test] TV_0001_a\n[Resultat] KO\n[Test] TV_0002_a\n[Resultat] NE\n")
    documents = [
        {"alias": "PT", "path": "pt.md", "type": "PLAN_TEST_BALISE", "params": {"identifiant": IDS, "source": "X"}},
        {"alias": "RT", "path": "rt.md", "type": "RAPPORT_TEST_BALISE", "modifies": "PT",
         "params": {"identifiant": IDS}}]
    checks = [{"name": "justif", "kind": "attribute_required", "severity": "warning",
               "params": {"attribute": "justification", "when_verdict": "failed, not_run"}},
              {"name": "verdicts", "kind": "verdict_known", "severity": "warning"}]
    project = pio.project_from_dict({"documents": documents, "checks": checks}, tmp_path)
    result = analyse(project, use_cache=False)
    found = sorted((i.check, i.element) for i in result.issues if i.check in ("justif", "verdicts"))
    # KO (échec) et NE (non exécuté) sans justification ; le plan (sans table des verdicts) n'est pas contrôlé
    assert found == [("justif", "TV_0001_a"), ("justif", "TV_0002_a")]
    # VERDICT_PASS_FAIL reste disponible pour les projets existants
    assert "VERDICT_PASS_FAIL" in libs.standard_library().checks
    assert libs.standard_library().checks["VERDICT_RECONNU"].kind == "verdict_known"
