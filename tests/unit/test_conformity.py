"""TU_REQTRACK_0540_a — matrice de conformité : configuration, accords, lignes, justification,
synthèse, anomalies, section de rapport, rapport type et ligne de commande."""
from __future__ import annotations

import pytest
import vtools
from vtools import CONFORMITY_ISSUES, conformity_project

from reqtrack import cli, guard
from reqtrack.compat import read_text, yaml_load
from reqtrack.core import conformity as conf
from reqtrack.core.analysis import analyse
from reqtrack.core.model import DEFAULT_LEVELS, ConformityConfig
from reqtrack.core.overview import dashboard_data
from reqtrack.core.project_io import (conformity_config_issues, load_project, project_from_dict,
                                      project_to_dict, save_project, validate_project)
from reqtrack.core.vv import VStatus
from reqtrack.errors import ProjectError, ProtectedPathError
from reqtrack.reports import generate_report
from reqtrack.reports.builders import build_report, conformity_row_status
from reqtrack.reports.model import ReportSpec, SectionSpec
from reqtrack.reports.presets import preset


@pytest.fixture
def conf_file(tmp_path):
    return conformity_project(tmp_path / "p")


@pytest.fixture
def conf_result(conf_file):
    return analyse(load_project(conf_file), use_cache=False)


def _keys(issues):
    return [(i.element, i.code) for i in issues]


# --------------------------------------------------------------------------- configuration
def test_TU_REQTRACK_0540_a_config_roundtrip_and_errors(conf_file, tmp_path):
    project = load_project(conf_file)
    c = project.conformity
    assert (c.file, c.documents, c.attribute, c.levels, c.not_applicable) == \
        ("projet.conformite.yaml", ["BES"], "conformite", list(DEFAULT_LEVELS), "N/A")
    data = project_to_dict(project)
    assert data["conformity"] == c.to_dict()
    assert project_from_dict(data, project.base_dir).conformity == c
    # projet sans matrice : clé absente à l'enregistrement
    plain = load_project(conformity_project(tmp_path / "sans", configured=False))
    assert plain.conformity is None and "conformity" not in project_to_dict(plain)
    # formes courtes : documents et niveaux en chaînes séparées par des virgules
    short = ConformityConfig.from_dict({"file": "a.yaml", "documents": "BES, SRS", "levels": "OK, KO, SO",
                                        "not_applicable": "SO"})
    assert short.documents == ["BES", "SRS"] and short.levels == ["OK", "KO", "SO"]
    for bad, key in (([1], "conformity"), ({"levels": 3}, "conformity.levels"),
                     ({"documents": 3}, "conformity.documents"), ({"levels": [[1]]}, "conformity.levels[0]")):
        with pytest.raises(ProjectError) as exc:
            ConformityConfig.from_dict(bad)
        assert exc.value.key_path == key


def test_TU_REQTRACK_0540_a_config_validation(conf_file):
    project = load_project(conf_file)
    assert validate_project(project) == []
    cases = [
        (ConformityConfig("a.yaml", []), "conformity.documents"),
        (ConformityConfig("a.yaml", ["XX"]), "conformity.documents[0]"),
        (ConformityConfig("a.yaml", ["RTV"]), "conformity.documents[0]"),         # document modificateur
        (ConformityConfig("a.yaml", ["BES"], levels=[]), "conformity.levels"),
        (ConformityConfig("a.yaml", ["BES"], levels=["C", "C", "NC"], not_applicable=""), "conformity.levels"),
        (ConformityConfig("a.yaml", ["BES"], not_applicable="SO"), "conformity.not_applicable"),
        (ConformityConfig("a.yaml", ["BES"], attribute=""), "conformity.attribute"),
        (ConformityConfig("", ["BES"]), "conformity.file"),
        (ConformityConfig("besoins.md", ["BES"]), "conformity.file"),             # un document déclaré
    ]
    for config, key in cases:
        assert [i.key_path for i in conformity_config_issues(project, config)] == [key], config
    # fichier des accords illisible : l'ouverture réussit, la validation bloque l'analyse
    (conf_file.parent / "projet.conformite.yaml").write_text("agreements: [1, 2]\n", encoding="utf-8")
    broken = load_project(conf_file)
    assert broken.agreements is not None and len(broken.agreements) == 0 and broken.agreements_error
    assert [i.key_path for i in validate_project(broken)] == ["conformity.file"]


# --------------------------------------------------------------------------- fichier des accords
def test_TU_REQTRACK_0540_a_agreements_file(conf_file, tmp_path):
    project = load_project(conf_file)
    agreements = project.agreements
    assert len(agreements) == 8 and not agreements.dirty
    assert agreements.get(("BES", "BES_001_a")) == conf.Agreement("C")              # forme courte
    assert agreements.get(("BES", "BES_004_a")).comment == "Sans objet pour ce client"
    assert conf.agreements_path(project) == conf_file.parent / "projet.conformite.yaml"
    assert conf.load_agreements(tmp_path / "absent.yaml").entries == {}
    for text, key in (("- 1\n", ""), ("agreements: {BES: [1]}\n", "agreements.BES"),
                      ("agreements: {BES: {X: {comment: a}}}\n", "agreements.BES.X.level"),
                      ("agreements: {BES: {X: {level: [1]}}}\n", "agreements.BES.X.level"),
                      ("agreements: {BES: {X: 3}}\n", "agreements.BES.X"),
                      ("agreements: [\n", "accords.yaml")):
        bad = tmp_path / "accords.yaml"
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(ProjectError) as exc:
            conf.load_agreements(bad)
        assert "accords.yaml" in exc.value.key_path and exc.value.key_path.endswith(key), text
    # saisie : date du jour, suppression, remplacement de l'accord d'un indice antérieur
    result = analyse(project, use_cache=False)
    a = conf.set_agreement(agreements, ("BES", "BES_009_a"), " NC ", " Hors périmètre ", today="2026-12-11")
    assert (a.level, a.comment, a.date) == ("NC", "Hors périmètre", "2026-12-11") and agreements.dirty
    assert conf.set_agreement(agreements, ("BES", "BES_009_a"), "C").date  # date du jour par défaut
    assert conf.set_agreement(agreements, ("BES", "BES_009_a"), "") is None
    assert agreements.get(("BES", "BES_009_a")) is None
    conf.set_agreement(agreements, ("BES", "BES_007_b"), "C", graph=result.graph)
    assert agreements.get(("BES", "BES_007_a")) is None and agreements.get(("BES", "BES_007_b")).level == "C"
    conf.set_agreement(agreements, ("X", "Y"), "C")
    conf.set_agreement(agreements, ("X", "Y"), "")
    assert "X" not in agreements.entries
    # écriture par la garde : ordre stable, entrées renseignées seulement
    path = conf.save_agreements(project, agreements)
    assert not agreements.dirty
    text = read_text(path)
    assert text.startswith(conf.AGREEMENTS_HEADER)
    data = yaml_load(text)
    assert data["schema_version"] == 1 and data["project"] == project.name
    ids = list(data["agreements"]["BES"])
    assert ids == sorted(ids) and "BES_007_a" not in ids and data["agreements"]["BES"]["BES_001_a"] == {"level": "C"}
    assert conf.load_agreements(path).to_dict() == agreements.to_dict()
    # un fichier des accords qui désigne un document est refusé : le document reste intact
    before = vtools.fingerprints([conf_file.parent / "besoins.md"])
    project.conformity.file = "besoins.md"
    with pytest.raises(ProtectedPathError):
        conf.save_agreements(project, agreements)
    assert vtools.fingerprints([conf_file.parent / "besoins.md"]) == before
    project.conformity = None
    with pytest.raises(ProjectError):
        conf.save_agreements(project)
    guard.clear()


def test_TU_REQTRACK_0540_a_saved_with_project(conf_file, tmp_path):
    project = load_project(conf_file)
    accords = conf_file.parent / "projet.conformite.yaml"
    before = read_text(accords)
    save_project(project, conf_file)                    # accords inchangés : fichier non réécrit
    assert read_text(accords) == before
    conf.set_agreement(project.agreements, ("BES", "BES_009_a"), "C", today="2026-12-11")
    save_project(project, conf_file)
    assert load_project(conf_file).agreements.get(("BES", "BES_009_a")).level == "C"
    # projet enregistré ailleurs : ses accords le suivent
    other = tmp_path / "ailleurs" / "projet.rqtk.yaml"
    project = load_project(conf_file)
    save_project(project, other)
    assert conf.load_agreements(other.parent / "projet.conformite.yaml").to_dict() == project.agreements.to_dict()
    guard.clear()


# --------------------------------------------------------------------------- matrice, justification, synthèse
def test_TU_REQTRACK_0540_a_rows_and_justification(conf_result):
    report = conf_result.conformity["BES"]
    rows = {r.element.id: r for r in report.rows}
    assert [r.element.id for r in report.rows] == [f"BES_00{i}_a" for i in range(1, 7)] + \
        ["BES_007_b", "BES_008_a", "BES_009_a"]
    assert {i: (r.expected, r.agreed, r.gap) for i, r in rows.items()} == {
        "BES_001_a": ("C", "C", False), "BES_002_a": ("C", "C", False), "BES_003_a": ("PC", "PC", False),
        "BES_004_a": ("N/A", "N/A", False), "BES_005_a": ("", "C", False), "BES_006_a": ("TOTAL", "", False),
        "BES_007_b": ("C", "C", False), "BES_008_a": ("C", "PC", True), "BES_009_a": ("NC", "", False)}
    assert rows["BES_007_b"].obsolete and rows["BES_007_b"].agreed_id == "BES_007_a"
    assert rows["BES_007_b"].date == "2026-11-20" and not rows["BES_001_a"].obsolete
    assert {i: r.vstatus for i, r in rows.items() if r.vstatus != VStatus.NOT_TESTED} == {
        "BES_001_a": VStatus.VERIFIED, "BES_002_a": VStatus.FAILED, "BES_003_a": VStatus.VERIFIED,
        "BES_007_b": VStatus.VERIFIED, "BES_008_a": VStatus.VERIFIED}
    j = rows["BES_001_a"].justification
    assert [(a, [e.id for e in es]) for a, es in j.covered_by] == [("SRS", ["SP_001_a", "SP_008_a"])]
    assert [(a, [(t.element.id, t.verdict.name) for t in ts]) for a, ts in j.tests] == \
        [("PTV", [("TV_001_a", "PASSED")])]
    assert j.text() == "Couverte par SRS : SP_001_a, SP_008_a — vérifiée par PTV : TV_001_a (Réussi)"
    assert rows["BES_002_a"].justification.text().endswith("TV_002_a (Échoué)")
    assert rows["BES_004_a"].justification.empty and rows["BES_004_a"].justification.text() == "Non couverte"
    assert conf.justification(conf_result.graph, conf_result.vv, ("BES", "ABSENT")).empty
    # cas de test seuls : texte « Vérifiée par … »
    only_tests = conf.Justification(tests=j.tests)
    assert only_tests.text() == "Vérifiée par PTV : TV_001_a (Réussi)"


def test_TU_REQTRACK_0540_a_summary_and_issues(conf_result):
    s = conf_result.conformity["BES"].summary
    assert (s.total, s.applicable, s.compliant, s.verified, s.gaps, s.missing, s.rate) == (9, 8, 4, 2, 1, 2, 50.0)
    assert s.expected == {"C": 4, "PC": 1, "NC": 1, "N/A": 1, "": 2}
    assert s.agreed == {"C": 4, "PC": 2, "NC": 0, "N/A": 1, "": 2}
    assert conf.ConformitySummary("X", ("C",)).rate is None
    found: dict[str, list[str]] = {}
    for issue in conf_result.issues:
        if issue.code.startswith("conformity_"):
            found.setdefault(issue.element, []).append(issue.code)
    assert {k: sorted(v) for k, v in found.items()} == {k: sorted(v) for k, v in CONFORMITY_ISSUES.items()}
    by_code = {i.code: i for i in conf_result.issues}
    assert by_code["conformity_invalid"].severity == "error" and by_code["conformity_gap"].severity == "info"
    assert "Échec" in next(i.message for i in conf_result.issues if i.element == "BES_002_a")
    assert "Non couverte" in next(i.message for i in conf_result.issues
                                  if i.element == "BES_005_a" and i.code == "conformity_unverified")
    assert by_code["conformity_invalid"].location is not None           # double clic : vers l'élément


def test_TU_REQTRACK_0540_a_other_cases(conf_file, conf_result):
    project = load_project(conf_file)
    graph, vv = conf_result.graph, conf_result.vv
    agreements = conf.Agreements()
    conf.set_agreement(agreements, ("BES", "BES_001_a"), "X")            # niveau convenu hors de l'échelle
    conf.set_agreement(agreements, ("SRS", "SP_001_a"), "C")             # document non concerné
    reports, issues = conf.conformity_reports(project, graph, vv, agreements)
    assert ("BES_001_a", "conformity_invalid") in _keys(issues)
    assert any(i.code == "conformity_unknown" and "SRS" in i.message for i in issues)
    # sans configuration : aucune matrice ; document concerné absent du graphe : ignoré
    project.conformity = None
    assert conf.conformity_reports(project, graph, vv) == ({}, [])
    reports, _ = conf.conformity_reports(project, graph, vv, agreements, ConformityConfig("a.yaml", ["ZZ"]))
    assert reports == {}
    # mémoire des justifications : calculées une fois, réutilisées
    cache: dict = {}
    conf.conformity_rows(graph, vv, load_project(conf_file).conformity, agreements, "BES", cache)
    assert len(cache) == 9
    marker = conf.Justification()
    cache[("BES", "BES_001_a")] = marker
    rows = conf.conformity_rows(graph, vv, load_project(conf_file).conformity, agreements, "BES", cache)
    assert rows[0].justification is marker
    # classes de niveau et statut des lignes de rapport
    config = ConformityConfig()
    assert [conf.level_class(config, lv) for lv in ("C", "PC", "NC", "N/A", "", "X")] == \
        ["best", "mid", "worst", "na", "none", "none"]
    assert [conformity_row_status(config, lv) for lv in ("C", "PC", "NC", "N/A", "")] == \
        ["ok", "warn", "ko", None, "ko"]
    # projet construit en mémoire : accords lus par l'analyse, puis à la demande
    built = project_from_dict(project_to_dict(load_project(conf_file)), conf_file.parent)
    assert built.agreements is None
    assert len(analyse(built, use_cache=False).conformity["BES"].rows) == 9 and len(built.agreements) == 8
    built.agreements = None
    assert len(conf.project_agreements(built)) == 8
    # configuration proposée (un document de type inconnu est ignoré)
    project.documents[1].type = "INCONNU"
    proposed = conf.default_config(project, graph)
    assert proposed.documents == ["BES"] and proposed.file == "essai_de_validation.conformite.yaml"
    assert conf.default_config(project).documents == ["BES"]


def test_TU_REQTRACK_0540_a_stdlib_and_dashboard(conf_file, conf_result):
    # bibliothèque standard : vérification générique des valeurs de l'attribut conformite
    import yaml
    data = yaml.safe_load(conf_file.read_text(encoding="utf-8"))
    data["checks"] = [{"use": "CONFORMITE_VALEURS", "documents": ["BES"]}]
    conf_file.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    result = analyse(load_project(conf_file), use_cache=False)
    flagged = [i.element for i in result.issues if i.code == "attribute_values"]
    assert flagged == ["BES_006_a"]
    # tableau de bord
    stats = dashboard_data(conf_result).conformity
    assert [(s.alias, s.total, s.compliant, s.applicable, s.gaps, s.missing, s.rate, s.best) for s in stats] == \
        [("BES", 9, 4, 8, 1, 2, 50.0, "C")]


# --------------------------------------------------------------------------- rapports et ligne de commande
def test_TU_REQTRACK_0540_a_report_section(conf_result, tmp_path):
    data = build_report(conf_result, preset("matrice_conformite"))
    section = data.sections[0]
    assert section.kind == "conformity" and section.landscape
    assert section.paragraphs[0].startswith("BES : 9 exigence(s), taux de conformité 50.0 %")
    summary, matrix = section.tables
    assert [r[1:] for r in summary.rows] == [["C", "4", "4"], ["PC", "1", "2"], ["NC", "1", "0"],
                                             ["N/A", "1", "1"], ["non renseigné", "2", "2"]]
    assert summary.row_status == ["ok", "warn", "ko", None, None]
    assert len(matrix.rows) == 9 and matrix.headers[:4] == ["Identifiant", "Titre", "Attendu", "Convenu"]
    assert matrix.row_status == ["ok", "ok", "warn", None, "ok", "ko", "ok", "warn", "ko"]
    gap_row = matrix.rows[7]
    assert gap_row[:5] == ["BES_008_a", "Statistiques", "C", "PC", "oui"]
    # options : niveaux (« none » : sans accord), écarts seulement, colonnes et filtres
    spec = ReportSpec("r", sections=[SectionSpec("conformity", options={"levels": ["NC", "none"]})])
    assert [r[0] for r in build_report(conf_result, spec).sections[0].tables[1].rows] == ["BES_006_a", "BES_009_a"]
    spec = ReportSpec("r", sections=[SectionSpec("conformity", columns=["id", "agreed", "date"],
                                                 options={"gaps_only": "oui"})])
    assert build_report(conf_result, spec).sections[0].tables[1].rows == [["BES_008_a", "PC", "2026-12-01"]]
    # trois formats, relus
    for fmt in ("html", "docx", "xlsx"):
        out = generate_report(conf_result, preset("matrice_conformite"), tmp_path / f"m.{fmt}")
        if fmt == "html":
            text = vtools.read_html(out)["text"]
            assert "BES_008_a" in text and "Matrice de conformité" in text and "st-warn" in text
        elif fmt == "docx":
            assert vtools.read_docx(out)["rows"] == [5, 9]
        else:
            book = vtools.read_xlsx(out)
            assert book["rows"] == [5, 9]
    # projet sans matrice
    plain = analyse(load_project(conformity_project(tmp_path / "sans", configured=False)), use_cache=False)
    section = build_report(plain, preset("matrice_conformite")).sections[0]
    assert section.paragraphs == [tr_no_conformity()] and section.tables == []


def tr_no_conformity() -> str:
    from reqtrack.i18n import tr
    return tr("report.para.no_conformity")


def test_TU_REQTRACK_0540_a_cli(conf_file, capsys):
    code = cli.main(["analyse", str(conf_file), "--fail-on", "never"])
    out = capsys.readouterr().out
    assert code == 0 and "Conformité (niveaux convenus) :" in out
    line = next(lv for lv in out.splitlines() if lv.strip().startswith("BES "))
    assert "9 exigences" in line and "C 4  PC 2  NC 0  N/A 1" in line and "sans accord 2" in line
    assert "taux 50.0 %" in line and "écarts 1" in line
    code = cli.main(["report", str(conf_file), "--preset", "matrice_conformite", "-o",
                     str(conf_file.parent / "out" / "m.xlsx")])
    assert code == 0 and (conf_file.parent / "out" / "m.xlsx").is_file()
