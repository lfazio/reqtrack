"""TU_REQTRACK_0310_a — spécification de rapport : sérialisation YAML et fichiers séparés."""
import re

import pytest

from reqtrack import guard
from reqtrack.compat import read_text, yaml_load
from reqtrack.errors import ProtectedPathError, ReportError
from reqtrack.reports.model import Filters, ReportSpec, SectionSpec, load_spec, load_specs, save_spec

FULL = {
    "name": "perso", "title": "Mon rapport", "author": "Moi", "logo": "logo.png", "format": "docx",
    "output": "build/perso.docx",
    "sections": [
        {"kind": "elements", "title": "Exigences", "documents": ["SRS"], "links": ["SDS>SRS"],
         "columns": ["id", "attr:justification"],
         "filters": {"id_regex": "_NFR_", "title_regex": "^A", "text_regex": "doit", "attributes": {"justification": "T"},
                     "coverage": "uncovered", "vstatus": ["FAILED"], "derivation": ["DERIVED_JUSTIFIED"]},
         "sort": ["-id"], "options": {"row_status": "coverage"}},
        {"kind": "issues"},
    ],
}


def test_TU_REQTRACK_0310_a_spec_round_trip():
    spec = ReportSpec.from_dict(FULL)
    assert spec.to_dict() == FULL
    assert ReportSpec.from_dict(spec.to_dict()) == spec
    assert spec.sections[1] == SectionSpec("issues")
    assert spec.sections[0].filters.attributes == {"justification": "T"}


def test_TU_REQTRACK_0310_a_empty_values_not_written():
    assert SectionSpec("matrix").to_dict() == {"kind": "matrix"}
    assert Filters().to_dict() == {} and Filters().empty()
    assert ReportSpec("r").to_dict() == {"name": "r", "sections": []}
    # chaîne seule acceptée pour une liste
    sec = SectionSpec.from_dict({"kind": "elements", "documents": "SRS", "sort": "id"}, "s")
    assert sec.documents == ["SRS"] and sec.sort == ["id"]


@pytest.mark.parametrize("data, where", [
    ({"title": "sans nom"}, "report.name"),
    ({"name": "r", "sections": [{"title": "sans type"}]}, "report.sections[0].kind"),
    ({"name": "r", "sections": [{"kind": "elements", "filters": {"attributes": "x"}}]},
     "report.sections[0].filters.attributes"),
    ({"name": "r", "sections": "pas une liste"}, "report.sections"),
    ("pas un dictionnaire", "report"),
])
def test_TU_REQTRACK_0310_a_spec_errors_located(data, where):
    with pytest.raises(ReportError, match="^" + re.escape(where) + " :"):
        ReportSpec.from_dict(data)


def test_TU_REQTRACK_0310_a_separate_files(tmp_path):
    a, b = ReportSpec.from_dict(FULL), ReportSpec("autre", sections=[SectionSpec("coverage")])
    path = save_spec([a, b], tmp_path / "rapports.yaml")
    text = read_text(path)
    assert text.startswith("#") and yaml_load(text)["schema_version"] == 1
    assert load_specs(path) == [a, b]
    assert load_spec(path) == a and load_spec(path, "autre") == b
    with pytest.raises(ReportError):
        load_spec(path, "absent")
    single = tmp_path / "seul.yaml"
    single.write_text("name: seul\nsections:\n  - kind: summary\n", encoding="utf-8")
    assert load_spec(single).sections[0].kind == "summary"
    bad = tmp_path / "mauvais.yaml"
    bad.write_text("reports: {a: 1}\n", encoding="utf-8")
    with pytest.raises(ReportError):
        load_specs(bad)
    bad.write_text("name: [\n", encoding="utf-8")
    with pytest.raises(ReportError, match="invalide"):
        load_specs(bad)
    with pytest.raises(ReportError):
        load_specs(tmp_path / "absent.yaml")
    guard.protect([single])
    with pytest.raises(ProtectedPathError):
        save_spec(a, single)
