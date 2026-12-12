"""Évolutions de la documentation REQTRACK sur une copie modifiée.

TI_REQTRACK_0060_a — impact et comparaison sur deux versions.
TI_REQTRACK_0120_a — classification de dérivation dans l'analyse (deux niveaux).
"""
from collections import Counter

from reqtrack.core.analysis import analyse
from reqtrack.core.impact import diff_snapshot, downstream, load_snapshot, save_snapshot, upstream
from reqtrack.core.model import Derivation as D
from reqtrack.core.project_io import load_project
from reqtrack.reports import build_report, preset

from _docs import edit_element, rebuild_docx, replace_source

X = ("SRS", "SP_REQTRACK_FR_0301_a")      # modifiée
Y = ("SDS", "AL_REQTRACK_FR_0050_a")      # supprimée
Z = ("SDD", "SDD_REQTRACK_FR_0999_a")     # ajoutée

IMPACTED = {
    ("SDS", "AL_REQTRACK_FR_0040_a"),
    ("PTV", "TV_REQTRACK_0100_a"), ("PTI", "TI_REQTRACK_0030_a"),
    *(("SDD", f"SDD_REQTRACK_FR_{n:04d}_a") for n in range(120, 201, 10)),
    *(("PTU", f"TU_REQTRACK_{n:04d}_a") for n in (80, 130, 140, 150, 160, 170, 180, 190)),
    # contenu riche des documents Word (lot I) : extraction des tableaux et images, rattachement
    ("SDD", "SDD_REQTRACK_FR_0680_a"), ("SDD", "SDD_REQTRACK_FR_0690_a"),
    ("PTU", "TU_REQTRACK_0500_a"), ("PTI", "TI_REQTRACK_0180_a"),
}
# Les rapports de test sont des documents modificateurs : leurs blocs complètent les cas des plans
# et ne sont pas des éléments du graphe, l'impact s'arrête donc aux cas de test.


def _new_version(docs_copy):
    d = docs_copy.parent
    edit_element(d / "SRS_REQTRACK.md", X[1],
                 lambda b: b.replace("[Source]", "Précision ajoutée par la version 2.\n\n[Source]", 1))
    edit_element(d / "SDS_REQTRACK.md", Y[1], lambda b: "")
    sdd = d / "SDD_REQTRACK.md"
    sdd.write_text(sdd.read_text(encoding="utf-8") + "\n## Ajout\n\n[Exigence] SDD_REQTRACK_FR_0999_a : "
                   "Nouvel élément\n\nDescription.\n\n[Source] AL_REQTRACK_FR_0040_a\n", encoding="utf-8")
    rebuild_docx(sdd)                                       # la SDD est lue en DOCX


def test_TI_REQTRACK_0060_a_impact_and_diff(docs_copy, tmp_path):
    p = load_project(docs_copy)
    r1 = analyse(p)
    root, flat = downstream(r1.graph, X)
    assert [(c.element.doc, c.kind, c.depth) for c in root.children] == \
        [("SDS", "couvre", 1), ("PTV", "vérifie", 1)]
    assert {e.key for e in flat} >= {("SDD", "SDD_REQTRACK_FR_0120_a"), ("PTU", "TU_REQTRACK_0130_a")}
    assert not any(r1.graph.is_modifier(e.doc) for e in flat)
    assert [e.key for e in upstream(r1.graph, ("PTU", "TU_REQTRACK_0130_a"), max_depth=2)[1]] == \
        [("SDD", "SDD_REQTRACK_FR_0120_a"), ("SDS", "AL_REQTRACK_FR_0040_a")]
    snap = save_snapshot(r1, tmp_path / "v1.snapshot.yaml")

    _new_version(docs_copy)
    r2 = analyse(p)
    diff = diff_snapshot(r2, load_snapshot(snap))
    assert diff.modified == [(X, ["text_hash"])]
    assert diff.removed == [Y]
    assert diff.added == [Z]
    assert set(diff.impacted) == IMPACTED and len(diff.impacted) == len(IMPACTED)
    # la suppression rend inconnues les références vers Y
    unknown = {(i.doc, i.element) for i in r2.issues if i.code == "unknown_reference"}
    assert unknown == {("SDD", f"SDD_REQTRACK_FR_{n:04d}_a") for n in (*range(160, 201, 10), 690)} | \
        {("PTI", "TI_REQTRACK_0030_a"), ("PTI", "TI_REQTRACK_0180_a")}
    assert diff_snapshot(r2, {"elements": {}}).added and diff_snapshot(r1, load_snapshot(snap)).empty


# --------------------------------------------------------------------------- TI_0120
JUSTIFIED = "[Source] Dérivée\n\n[Dérivée] Justification introduite par l'essai."
CHANGES = {
    "SDS_REQTRACK.md": {
        "AL_REQTRACK_FR_0200_a": (lambda b: replace_source(b, JUSTIFIED), D.DERIVED_JUSTIFIED),
        "AL_REQTRACK_FR_0190_a": (lambda b: replace_source(b, ""), D.DERIVED_UNDECLARED),
        "AL_REQTRACK_FR_0180_a": (lambda b: replace_source(b, "[Source] Dérivée"), D.DERIVED_UNJUSTIFIED),
        "AL_REQTRACK_FR_0170_a": (lambda b: b.rstrip("\n") + "\n\n" + JUSTIFIED + "\n\n", D.INCONSISTENT),
    },
    "SDD_REQTRACK.md": {
        "SDD_REQTRACK_FR_0300_a": (lambda b: replace_source(b, ""), D.DERIVED_UNDECLARED),
        "SDD_REQTRACK_FR_0290_a": (lambda b: b.rstrip("\n") + "\n\n[Source] Dérivée\n\n", D.INCONSISTENT),
        "SDD_REQTRACK_FR_0280_a": (lambda b: replace_source(b, "[Source] Dérivée"), D.DERIVED_UNJUSTIFIED),
    },
}
EXPECTED = {("SDS", i) if f.startswith("SDS") else ("SDD", i): cls
            for f, items in CHANGES.items() for i, (_, cls) in items.items()}
EXPECTED[("SRS", "SP_REQTRACK_NFR_0150_a")] = D.DERIVED_JUSTIFIED      # dérivée de la SRS
EXPECTED[("SDD", "SDD_REQTRACK_NFR_0080_a")] = D.DERIVED_JUSTIFIED


def test_TI_REQTRACK_0120_a_derivation_classes(docs_copy):
    for name, items in CHANGES.items():
        for ident, (transform, _) in items.items():
            edit_element(docs_copy.parent / name, ident, transform)
    r = analyse(load_project(docs_copy), use_cache=False)
    g = r.graph
    got = {e.key: e.derivation for a in ("SRS", "SDS", "SDD") for e in g.derived(a)}
    assert got == EXPECTED
    for alias in ("SRS", "SDS", "SDD"):
        expected_counts = Counter(c for (doc, _), c in EXPECTED.items() if doc == alias)
        expected_counts[D.TRACED] = len(g.elements(alias)) - sum(expected_counts.values())
        assert g.derivation_counts[alias] == expected_counts
    assert "BU" not in g.derivation_counts  # document sans amont : non classé

    def flagged(code, severity=None):
        return {(i.doc, i.element) for i in r.issues if i.code == code and (severity is None or i.severity == severity)}

    def of(*classes):
        return {k for k, c in EXPECTED.items() if c in classes}
    assert flagged("derived_undeclared", "warning") == of(D.DERIVED_UNDECLARED)
    assert flagged("derived_unjustified", "warning") == of(D.DERIVED_UNJUSTIFIED)
    assert flagged("derived_inconsistent", "warning") == of(D.INCONSISTENT)
    assert flagged("derived", "info") == of(D.DERIVED_JUSTIFIED)
    assert flagged("reference_required", "error") == of(D.DERIVED_UNDECLARED, D.DERIVED_UNJUSTIFIED)

    # le rapport des dérivées reprend exactement les classifications et décomptes du graphe
    counts, listing = build_report(r, preset("derivees")).sections[0].tables
    by_doc = {row[0]: row[1:6] for row in counts.rows}
    order = (D.TRACED, D.DERIVED_JUSTIFIED, D.DERIVED_UNJUSTIFIED, D.DERIVED_UNDECLARED, D.INCONSISTENT)
    assert list(by_doc) == ["SRS", "SDS", "SDD"]  # documents d'exigences ayant un amont
    for alias in by_doc:
        c = g.derivation_counts[alias]
        assert by_doc[alias] == [str(c.get(cls, 0)) for cls in order]
    assert {(row[0], row[1]): row[3] for row in listing.rows} == {k: c.value for k, c in EXPECTED.items()}
    justified = {row[1]: row[4] for row in listing.rows if row[3] == D.DERIVED_JUSTIFIED.value}
    assert justified["AL_REQTRACK_FR_0200_a"] == "Justification introduite par l'essai."
