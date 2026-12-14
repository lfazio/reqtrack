"""Validation — vérification et validation, impact et évolutions (PTV §3.4 et §3.5, méthode T).

TV_REQTRACK_0220_a (mode lien et mode modificateur), TV_REQTRACK_0230_a, TV_REQTRACK_0240_a,
TV_REQTRACK_0400_a, TV_REQTRACK_0250_a, TV_REQTRACK_0260_a, TV_REQTRACK_0600_a.
"""
from __future__ import annotations


import pytest

from reqtrack.compat import read_text, yaml_load
from reqtrack.core.impact import downstream, upstream
from reqtrack.core.project_io import load_project, validate_project
from reqtrack.core.vv import Verdict, VStatus

from vtools import analyse_file, cli, codes, write, yaml_project

REQ = {
    "role": "exigence",
    "element": {"start": r"^\[R\]\s+(?P<id>[A-Z]+_\d{2}(?:_[a-z])?)\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$",
                    "item_pattern": r"[A-Z]+_\d{2}(?:_[a-z])?", "kind": "couvre"}],
    "attributes": [{"name": "justification", "pattern": r"^\[J\]\s*(?P<value>.+?)\s*$", "split": r"[,\s]+"}],
    "revision": r"^(?P<base>.+)_(?P<rev>[a-z])$",
}
TEST = {
    "role": "test",
    "element": {"start": r"^\[T\]\s+(?P<id>T[A-Z]?_\d{2}(?:_[a-z])?)\s*:\s*(?P<title>.+?)\s*$", "end": r"^(?=#)"},
    "references": [{"name": "source", "pattern": r"^\[S\]\s*(?P<refs>.+)$",
                    "item_pattern": r"[A-Z]+_\d{2}(?:_[a-z])?", "kind": "vérifie"}],
    "attributes": [{"name": "methode", "pattern": r"^\[M\]\s*(?P<value>.+?)\s*$", "split": r"[,\s]+"}],
    "revision": r"^(?P<base>.+)_(?P<rev>[a-z])$",
}
RES = {
    "role": "résultat",
    "element": {"start": r"^\[X\]\s+(?P<id>T[A-Z]?_\d{2}(?:_[a-z])?)\s*:\s*\w+\s*$", "end": r"^(?=#)"},
    "references": [{"name": "cas", "pattern": r"^\[X\]\s+(?P<ref>\S+)", "kind": "résultat"}],
    "attributes": [{"name": "verdict", "pattern": r"^\[X\]\s+\S+\s*:\s*(?P<value>\w+)"},
                   {"name": "date", "pattern": r"^\[Date\]\s*(?P<value>\S+)"}],
    "verdict_attribute": "verdict",
    "verdict_map": {"OK": "PASSED", "KO": "FAILED", "NE": "NOT_RUN", "NA": "NOT_APPLICABLE"},
    "date_attribute": "date",
}
TYPES = {"REQ": REQ, "TEST": TEST, "RES": RES}


def doc(alias, dtype, modifies=""):
    out = {"alias": alias, "path": f"{alias.lower()}.md", "type": dtype}
    if modifies:
        out["modifies"] = modifies
    return out


def links(*entries):
    return [{"downstream": d, "upstream": u, "kind": k} for d, u, k in entries]


# --------------------------------------------------------------------------- TV_0220
SRS = "".join(f"[R] S_{n:02d} : Exigence {n}\n" for n in range(1, 8))
SDS = "[R] D_01 : Conception de S_05\n[S] S_05\n"
PTV = """
[T] TV_01 : vérifie S_01
[S] S_01
[T] TV_02 : vérifie S_02
[S] S_02
[T] TV_03 : vérifie S_03
[S] S_03
[T] TV_04 : réexécuté
[S] S_06
[T] TV_05 : sans résultat
[S] S_03
[T] TV_06 : non applicable
[S] S_07
"""
PTI = "[T] TI_01 : intégration de D_01\n[S] D_01\n"
RTV1 = """
[X] TV_01 : OK
[Date] 2026-01-10
[X] TV_02 : KO
[Date] 2026-01-10
[X] TV_03 : NE
[Date] 2026-01-10
[X] TV_04 : KO
[Date] 2026-01-10
[X] TV_06 : NA
[Date] 2026-01-10
"""
RTV2 = "[X] TV_04 : OK\n[Date] 2026-02-01\n"
RTI = "[X] TI_01 : KO\n[Date] 2026-01-12\n"


def _vv_project(directory, mode, propagate):
    modifier = mode == "modificateur"
    documents = [doc("SRS", "REQ"), doc("SDS", "REQ"), doc("PTV", "TEST"), doc("PTI", "TEST"),
                 doc("RTV1", "RES", "PTV" if modifier else ""), doc("RTV2", "RES", "PTV" if modifier else ""),
                 doc("RTI", "RES", "PTI" if modifier else "")]
    lks = [("SDS", "SRS", "couvre"), ("PTV", "SRS", "vérifie"), ("PTI", "SDS", "vérifie")]
    if not modifier:
        lks += [("RTV1", "PTV", "résultat"), ("RTV2", "PTV", "résultat"), ("RTI", "PTI", "résultat")]
    return yaml_project(directory, {"settings": {"propagate_status": propagate}, "doc_types": TYPES,
                                    "documents": documents, "links": links(*lks)},
                        srs__md=SRS, sds__md=SDS, ptv__md=PTV, pti__md=PTI, rtv1__md=RTV1, rtv2__md=RTV2,
                        rti__md=RTI)


@pytest.mark.parametrize("mode", ["lien", "modificateur"])
def test_TV_REQTRACK_0220_a_verification_status(tmp_path, mode):
    r = analyse_file(_vv_project(tmp_path / "sans", mode, propagate=False))
    vv = r.vv
    # verdicts conformes à la table
    verdicts = {k[1]: v for k, v in vv.result_verdict.items() if k[0] == "RTV1"}
    assert verdicts == {"TV_01": Verdict.PASSED, "TV_02": Verdict.FAILED, "TV_03": Verdict.NOT_RUN,
                        "TV_04": Verdict.FAILED, "TV_06": Verdict.NOT_APPLICABLE}
    # résultat le plus récent retenu pour le test réexécuté
    assert vv.selected_result[("PTV", "TV_04")].doc == "RTV2"
    assert vv.test_status[("PTV", "TV_04")] == Verdict.PASSED
    status = {e.id: vv.req_status[e.key] for e in r.graph.elements("SRS")}
    assert status == {"S_01": VStatus.VERIFIED, "S_02": VStatus.FAILED, "S_03": VStatus.NOT_RUN,
                      "S_04": VStatus.NOT_TESTED, "S_05": VStatus.NOT_TESTED, "S_06": VStatus.VERIFIED,
                      "S_07": VStatus.NOT_APPLICABLE}
    assert vv.req_status[("SDS", "D_01")] == VStatus.FAILED
    assert [e.id for e in vv.tests_without_result] == ["TV_05"]
    assert codes(r, "test_without_result") == [("test_without_result", "PTV", "TV_05", "warning")]

    # avec propagation : l'échec du test d'intégration remonte à l'exigence SRS
    r = analyse_file(_vv_project(tmp_path / "avec", mode, propagate=True))
    assert r.vv.req_status[("SRS", "S_05")] == VStatus.FAILED
    assert r.vv.req_status[("SRS", "S_01")] == VStatus.VERIFIED
    if mode == "modificateur":
        assert not r.graph.elements("RTV1") and len(r.graph.results(("PTV", "TV_04"))) == 2


# --------------------------------------------------------------------------- TV_0230
def test_TV_REQTRACK_0230_a_method_justification_consistency(tmp_path):
    srs = "[R] S_01 : Justifiée T, D\n[J] T, D\n[R] S_02 : Justifiée I\n[J] I\n"
    ptv = ("[T] TV_01 : test T de S_01\n[S] S_01\n[M] T\n[T] TV_02 : démonstration D de S_01\n[S] S_01\n[M] D\n"
           "[T] TV_03 : test T de S_02\n[S] S_02\n[M] T\n")
    checks = [{"name": "méthode ⊆ justification", "kind": "attribute_consistency", "severity": "error",
               "documents": ["PTV"], "params": {"attribute": "methode", "upstream_attribute": "justification",
                                                "mode": "subset"}}]
    path = yaml_project(tmp_path, {"doc_types": TYPES, "documents": [doc("SRS", "REQ"), doc("PTV", "TEST")],
                                   "links": links(("PTV", "SRS", "vérifie")), "checks": checks},
                        srs__md=srs, ptv__md=ptv)
    r = analyse_file(path)
    found = [i for i in r.issues if i.code == "attribute_consistency"]
    assert [(i.doc, i.element, i.severity) for i in found] == [("PTV", "TV_03", "error")]
    assert "S_02" in found[0].message and "I" in found[0].message


# --------------------------------------------------------------------------- TV_0240
JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
<testcase classname="tests.unit.test_a" name="test_TU_X_0001_a_un" time="0.01"/>
<testcase classname="tests.unit.test_a" name="test_TU_X_0002_a_premier" time="0.01"/>
<testcase classname="tests.unit.test_b" name="test_TU_X_0002_a_second" time="0.01">
  <failure message="assert 1 == 2">trace</failure></testcase>
<testcase classname="tests.unit.test_c" name="test_sans_identifiant" time="0.01">
  <properties><property name="test_id" value="TU_X_0003_a"/></properties></testcase>
<testcase classname="tests.unit.test_d" name="test_TU_X_0004_a_ignore" time="0">
  <skipped message="plateforme absente"/></testcase>
</testsuite></testsuites>
"""
RT_TYPE = {
    "role": "résultat",
    "element": {"start": r"^\[Test\]\s+(?P<id>TU_X_\d{4}_[a-z])(?:\s*:\s*(?P<title>.+?))?\s*$", "end": r"^(?=#)"},
    "attributes": [{"name": "verdict", "pattern": r"^\[Resultat\]\s*(?P<value>PASS|FAIL)\s*$"},
                   {"name": "justification", "pattern": r"^\[Justification\]\s*(?P<value>.+?)\s*$"}],
    "verdict_attribute": "verdict",
    "verdict_map": {"PASS": "PASSED", "FAIL": "FAILED"},
}


def test_TV_REQTRACK_0240_a_junit_conversion(tmp_path):
    xml = write(tmp_path / "junit.xml", JUNIT)
    code, out, err = cli("junit2md", xml, "-o", "rtu.md", "--id-pattern", r"TU_X_\d{4}_[a-z]", "--title", "RTU",
                         "--version", "2.1", "--date", "2026-12-09", cwd=tmp_path)
    assert code == 0, err
    text = (tmp_path / "rtu.md").read_text(encoding="utf-8")
    assert [line.split()[1] for line in text.splitlines() if line.startswith("[Test] ")] == \
        ["TU_X_0001_a", "TU_X_0002_a", "TU_X_0003_a", "TU_X_0004_a"]            # une entrée par identifiant
    assert "[Test] TU_X_0002_a\n\n[Resultat] FAIL\n\n[Justification] Échec : assert 1 == 2" in text
    assert "[Test] TU_X_0003_a\n\n[Resultat] PASS\n" in text                     # trouvé dans la propriété
    assert "[Test] TU_X_0004_a\n\n[Resultat] FAIL\n\n[Justification] Non exécuté : plateforme absente" in text
    assert "2.1" in text and "2026-12-09" in text

    # gabarit personnalisé
    template = write(tmp_path / "gabarit.txt", "* {id} → {verdict} [{cases}]{justification_block}\n")
    code, _, err = cli("junit2md", xml, "-o", "perso.md", "--id-pattern", r"TU_X_\d{4}_[a-z]",
                       "--template", template, cwd=tmp_path)
    assert code == 0, err
    custom = (tmp_path / "perso.md").read_text(encoding="utf-8")
    assert "* TU_X_0001_a → PASS [tests.unit.test_a::test_TU_X_0001_a_un]\n" in custom
    assert "* TU_X_0002_a → FAIL [tests.unit.test_a::test_TU_X_0002_a_premier, tests.unit.test_b::test_TU_X_0002_a_second]" \
        in custom and "[Test]" not in custom

    # le rapport par défaut est capturé par un type de rôle « résultat »
    path = yaml_project(tmp_path, {"doc_types": {"RT": RT_TYPE}, "documents": [{"alias": "RTU", "path": "rtu.md",
                                                                               "type": "RT"}]}, "p.rqtk.yaml")
    r = analyse_file(path)
    got = {e.id: (e.attr("verdict"), bool(e.attr("justification"))) for e in r.graph.elements("RTU")}
    assert got == {"TU_X_0001_a": ("PASS", False), "TU_X_0002_a": ("FAIL", True),
                   "TU_X_0003_a": ("PASS", False), "TU_X_0004_a": ("FAIL", True)}
    assert r.vv.result_verdict[("RTU", "TU_X_0002_a")] == Verdict.FAILED


# --------------------------------------------------------------------------- TV_0400
REQS = "[R] S_01 : Un\n[R] S_02 : Deux\n[R] S_03 : Trois\n"
PLAN = """
[T] TV_01_a : Cas un
[S] S_01
[M] T
[T] TV_02_b : Cas deux, indice b
[S] S_02
[M] T
[T] TV_03_a : Cas trois
[S] S_03
[M] T
"""
CAMPAIGN_1 = """
[X] TV_01_a : OK
[Date] 2026-11-01
[X] TV_02_a : OK
[Date] 2026-11-01
[X] TV_03_a : OK
[Date] 2026-11-01
[X] TV_99_a : OK
[Date] 2026-11-01
"""
CAMPAIGN_2 = "[X] TV_03_a : KO\n[Date] 2026-12-01\n[X] TV_01_a : bizarre\n[Date] 2026-12-01\n"


def _modifier_project(directory, **change):
    documents = [doc("SRS", "REQ"), doc("PTV", "TEST"), doc("RT1", "RES", "PTV"), doc("RT2", "RES", "PTV")]
    for alias, target in change.get("modifies", {}).items():
        next(d for d in documents if d["alias"] == alias)["modifies"] = target
    checks = [{"name": "verdicts", "kind": "attribute_values", "severity": "error", "documents": ["RT1", "RT2"],
               "params": {"attribute": "verdict", "values": ["OK", "KO"]}}]
    return yaml_project(directory, {"doc_types": TYPES, "documents": documents,
                                    "links": links(("PTV", "SRS", "vérifie"), *change.get("links", ())),
                                    "checks": checks},
                        srs__md=REQS, ptv__md=PLAN, rt1__md=CAMPAIGN_1, rt2__md=CAMPAIGN_2)


def test_TV_REQTRACK_0400_a_modifier_documents(tmp_path):
    path = _modifier_project(tmp_path / "ok")
    r = analyse_file(path)
    g = r.graph
    status = {m.key: g.modification_status[m.key] for m in g.modifier_elements()}
    assert status == {("RT1", "TV_01_a"): ("resolved", "TV_01_a"), ("RT1", "TV_02_a"): ("obsolete", "TV_02_b"),
                      ("RT1", "TV_03_a"): ("resolved", "TV_03_a"), ("RT1", "TV_99_a"): ("unknown", None),
                      ("RT2", "TV_03_a"): ("resolved", "TV_03_a"), ("RT2", "TV_01_a"): ("resolved", "TV_01_a")}
    # chaque cas porte les attributs de son dernier bloc ; ses attributs capturés restent inchangés
    case = {e.id: e for e in g.elements("PTV")}
    assert {i: (c.attr("verdict"), c.attr("date")) for i, c in case.items()} == {
        "TV_01_a": ("bizarre", "2026-12-01"), "TV_02_b": ("OK", "2026-11-01"), "TV_03_a": ("KO", "2026-12-01")}
    assert all(c.attributes == {"methode": ["T"]} for c in case.values())
    assert {(i.code, i.doc, i.element, i.severity) for i in r.issues if i.code.startswith("modifier_")} == {
        ("modifier_obsolete", "RT1", "TV_02_a", "warning"), ("modifier_unknown", "RT1", "TV_99_a", "warning")}
    # la vérification de valeurs s'applique aux blocs
    assert codes(r, "attribute_values") == [("attribute_values", "RT2", "TV_01_a", "error")]
    # statuts V&V issus des blocs (résultat le plus récent)
    assert {e.id: r.vv.req_status[e.key] for e in g.elements("SRS")} == {
        "S_01": VStatus.NOT_RUN, "S_02": VStatus.VERIFIED, "S_03": VStatus.FAILED}

    # déclarations refusées par la validation
    variants = {"self": ({"modifies": {"RT1": "RT1"}}, "documents[2].modifies"),
                "inconnu": ({"modifies": {"RT1": "ABSENT"}}, "documents[2].modifies"),
                "chaîne": ({"modifies": {"RT2": "RT1"}}, "documents[3].modifies"),
                "lien": ({"links": [("RT1", "PTV", "résultat")]}, "links[1].downstream")}
    for name, (change, key_path) in variants.items():
        p = load_project(_modifier_project(tmp_path / name, **change))
        assert key_path in [i.key_path for i in validate_project(p)], name
        code, _, err = cli("analyse", tmp_path / name / "projet.rqtk.yaml", cwd=tmp_path)
        assert code == 2 and key_path in err, name

    # ligne de commande : document modifié et nombre de cas complétés
    code, out, err = cli("analyse", path, "--no-cache", cwd=tmp_path)
    assert code == 1, err                                                  # erreur de la vérification
    lines = {l.split()[0]: l for l in out.splitlines() if "→ PTV" in l}
    assert lines["RT1"].split()[2:6] == ["PTV", "4", "blocs", "3/3"]
    assert lines["RT2"].split()[2:6] == ["PTV", "2", "blocs", "2/3"]


# --------------------------------------------------------------------------- TV_0250
FOUR = {"bu__md": "[R] B_01 : Besoin\n[R] B_02 : Autre besoin\n",
        "srs__md": "[R] S_01 : Spécification\n[S] B_01\n[R] S_02 : Spécification bis\n[S] B_01\n"
                   "[R] S_03 : Autre\n[S] B_02\n",
        "sds__md": "[R] A_01 : Architecture\n[S] S_01\n[R] A_02 : Architecture bis\n[S] S_02, S_03\n",
        "sdd__md": "[R] D_01 : Détail\n[S] A_01\n[R] D_02 : Détail bis\n[S] A_02\n",
        "ptu__md": "[T] TU_01 : Test unitaire\n[S] D_01\n[T] TU_02 : Test unitaire bis\n[S] D_02\n"}


def _four(directory, **overrides):
    files = {**FOUR, **overrides}
    return yaml_project(directory, {"doc_types": TYPES,
                                    "documents": [doc(a, "REQ") for a in ("BU", "SRS", "SDS", "SDD")] + [doc("PTU", "TEST")],
                                    "links": links(("SRS", "BU", "couvre"), ("SDS", "SRS", "couvre"),
                                                   ("SDD", "SDS", "couvre"), ("PTU", "SDD", "vérifie"))}, **files)


def test_TV_REQTRACK_0250_a_impact(tmp_path):
    g = analyse_file(_four(tmp_path)).graph
    _, flat = downstream(g, ("BU", "B_01"))
    assert {e.key for e in flat} == {("SRS", "S_01"), ("SRS", "S_02"), ("SDS", "A_01"), ("SDS", "A_02"),
                                     ("SDD", "D_01"), ("SDD", "D_02"), ("PTU", "TU_01"), ("PTU", "TU_02")}
    root, flat = downstream(g, ("BU", "B_01"), max_depth=1)
    assert {e.key for e in flat} == {("SRS", "S_01"), ("SRS", "S_02")}
    assert [(c.element.id, c.kind, c.depth) for c in root.children] == [("S_01", "couvre", 1), ("S_02", "couvre", 1)]
    _, flat = upstream(g, ("PTU", "TU_02"))
    assert {e.key for e in flat} == {("SDD", "D_02"), ("SDS", "A_02"), ("SRS", "S_02"), ("SRS", "S_03"),
                                     ("BU", "B_01"), ("BU", "B_02")}


# --------------------------------------------------------------------------- TV_0260
def test_TV_REQTRACK_0260_a_snapshot_and_diff(tmp_path):
    path = _four(tmp_path)
    code, out, err = cli("snapshot", path, "-o", "v1.yaml", cwd=tmp_path)
    assert code == 0, err
    snap = yaml_load(read_text(tmp_path / "v1.yaml"))
    assert {"schema_version", "created", "project", "elements"} <= set(snap)
    assert snap["elements"]["SRS"]["S_01"]["references"] == ["B_01"] and len(snap["elements"]["SRS"]) == 3
    assert set(snap["elements"]["SDS"]["A_02"]) == {"title", "text_hash", "attributes", "references"}

    # version 2 : S_01 modifiée, S_03 supprimée, S_04 ajoutée
    write(tmp_path / "srs.md", "[R] S_01 : Spécification\nTexte précisé.\n[S] B_01\n[R] S_02 : Spécification bis\n"
                               "[S] B_01\n[R] S_04 : Nouvelle\n[S] B_02\n")
    code, out, err = cli("diff", path, "v1.yaml", "--no-cache", cwd=tmp_path)
    assert code == 0, err
    sections = {}
    current = None
    for line in out.splitlines()[1:]:
        if line.startswith("  "):
            sections[current].append(line.strip())
        else:
            current = line.split(" (")[0]
            sections[current] = []
    assert sections["Ajoutés"] == ["SRS:S_04"] and sections["Supprimés"] == ["SRS:S_03"]
    assert sections["Modifiés"] == ["SRS:S_01 (text_hash)"]
    assert set(sections["Impactés"]) == {"SDS:A_01", "SDD:D_01", "PTU:TU_01", "SDS:A_02", "SDD:D_02", "PTU:TU_02"}


# --------------------------------------------------------------------------- TV_0600
def test_TV_REQTRACK_0600_a_verdict_answers(docs_copy):
    """Rapport de recette client balisé [RésultatGlobal], réponses admises choisies par le document."""
    import yaml

    from reqtrack.core.analysis import analyse
    from vtools import fingerprints

    base = docs_copy.parent
    # 3. copie d'origine : réponses PASS et FAIL, aucune anomalie de verdict
    before = analyse(load_project(docs_copy), use_cache=False)
    raw = {"PASS": Verdict.PASSED, "FAIL": Verdict.FAILED}
    for alias in ("RTA", "RTV", "RTI", "RTU"):
        for e in before.graph.document_elements(alias):
            assert before.vv.result_verdict[e.key] is raw[e.attr("verdict")], e.key
    assert not [i for i in before.issues if i.code in ("verdict_unknown", "verdict_missing", "attribute_required")]

    # 1. rapport de recette client ajouté à la copie, modificateur du plan d'acceptation
    ta = [e.id for e in before.graph.elements("PTA")][:6]
    answers = ["Conforme", "C", "non  conforme", "NC", "N/A", "Peut-être"]
    blocks = []
    for case, answer in zip(ta, answers):
        blocks.append(f"[Test] {case}\n[RésultatGlobal] {answer}\n")
        if answer == "NC":
            blocks.append("[Justification] Écart accepté par le client.\n")
    write(base / "recette_client.md", "# Recette client\n\n" + "\n".join(blocks))
    data = yaml_load(read_text(docs_copy))
    data["documents"].append({
        "alias": "RCL", "path": "recette_client.md", "type": "RAPPORT_TEST_BALISE", "modifies": "PTA",
        "description": "Recette client",
        "params": {"identifiant": r"TA_REQTRACK_\d{4}_[a-z]", "succes": "Conforme|C",
                   "echec": "Non conforme|NC|NOK", "non_applicable": "N/A"}})
    data["checks"] += [{"use": "VERDICT_RECONNU", "documents": ["RCL"]},
                       {"use": "JUSTIFICATION_ECHEC", "documents": ["RCL"]}]
    docs_copy.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    project = load_project(docs_copy)
    assert validate_project(project) == []
    declared = [project.resolve_path(d) for d in project.documents]
    prints = fingerprints(declared)

    # 2. analyse par l'API
    r = analyse(project, use_cache=False)
    status = [r.vv.test_status[("PTA", case)] for case in ta]
    assert status == [Verdict.PASSED, Verdict.PASSED, Verdict.FAILED, Verdict.FAILED,
                      Verdict.NOT_APPLICABLE, Verdict.NOT_RUN]
    assert all(r.vv.selected_result[("PTA", case)].doc == "RCL" for case in ta)
    found = [(i.code, i.element) for i in r.issues if i.doc == "RCL"]
    assert sorted(found) == [("attribute_required", ta[2]), ("verdict_unknown", ta[5])]
    unknown = next(i for i in r.issues if i.code == "verdict_unknown")
    assert "Peut-être" in unknown.message and "Conforme|C" in unknown.message

    # 2. puis par la ligne de commande
    code, out, err = cli("analyse", docs_copy, "--no-cache", "--fail-on", "never")
    assert code == 0, err
    assert "verdict_unknown" in out and "Peut-être" in out and "attribute_required" in out
    assert fingerprints(declared) == prints
