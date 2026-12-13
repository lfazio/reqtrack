"""Acceptation — dossier de fiches conçu avec le modèle de document de l'entreprise (méthode D).

TA_REQTRACK_0021_a.
"""
from __future__ import annotations

import hashlib
import io

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("docx")
pytest.importorskip("openpyxl")
pytest.importorskip("PIL")

import docx                                                     # noqa: E402
import openpyxl                                                 # noqa: E402
from docx.shared import Cm, RGBColor                            # noqa: E402

from vtools import declared_documents, fingerprints, open_and_analyse, png_bytes, pump_until  # noqa: E402

from reqtrack.i18n import tr                                    # noqa: E402
from reqtrack.reports import preset                             # noqa: E402
from reqtrack.reports.builders import report_title              # noqa: E402

COMPANY_COLOR = "8B0000"
TITLE = "Dossier des fiches de la SRS"
NAME = "dossier_srs"


def _customise(path) -> None:
    """Retouche du modèle « dans Word », simulée par python-docx : logo et couleurs de l'entreprise."""
    doc = docx.Document(str(path))
    logo = next(p for p in doc.paragraphs if p.text == tr("template.starter.logo"))
    for run in logo.runs:
        run.text = ""
    logo.runs[0].add_picture(io.BytesIO(png_bytes(160, 60, (139, 0, 0))), width=Cm(4))
    for name in ("Title", "Heading 1", "Heading 2", "Heading 3"):
        doc.styles[name].font.color.rgb = RGBColor.from_string(COMPANY_COLOR)
    doc.save(str(path))


def _cover(doc) -> tuple[list[str], int]:
    """Textes et images de la page de garde (jusqu'au premier saut de page)."""
    texts, images = [], 0
    for p in doc.paragraphs:
        texts.append(p.text)
        images += len(p._p.xpath(".//w:drawing"))
        if 'w:type="page"' in p._p.xml or "<w:sectPr" in p._p.xml:
            break
    return texts, images


def test_TA_REQTRACK_0021_a_company_template_designed_dossier(make_app, docs_copy, tmp_path, screenshot):
    documents = declared_documents(docs_copy)
    before = fingerprints(documents)
    directory = docs_copy.parent
    app = make_app()
    app.geometry("1280x800")
    assert app.open_project(docs_copy) is True

    # 1. onglet Projet : « Créer un modèle… », retouche dans Word, modèle déclaré pour le projet
    tab = app.tab("project")
    target = directory / "modeles" / "modele_societe.docx"
    app.dialogs.save_files.append(str(target))
    tab.on_create_template()
    assert target.is_file() and app.project.settings["report_template"] == "modeles/modele_societe.docx"
    _customise(target)
    summary = tab.refresh_template_summary()
    assert "logo" in summary and f"#{COMPANY_COLOR}" in summary
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    screenshot(app, "TA_0021_modele_projet")

    # 2. analyse, puis conception du dossier : fiches de la SRS, contenu, tableau aval, alerte d'échec
    assert app.run_analysis() is True
    pump_until(app, lambda: not app.analysing)
    reports = app.tab("reports")
    d = reports.new_report(modal=False)
    d.geometry("1280x800+0+0")
    d.set_props("", name=NAME, title=TITLE, author="Équipe qualité")
    loop = d.insert_entry("loop:elements", "", None)
    d.set_props(loop, of="SRS", var="e")
    title = d.insert_node("heading", loop)
    d.set_props(title, level=1, text="{e.id} : {e.title}")
    content = d.insert_node("element_text", loop)
    d.set_props(content, of="e")
    cond = d.insert_node("if", loop)
    d.set_props(cond, conditions=[{"field": "e.vstatus", "op": "is", "value": "FAILED"}])
    d.set_props(d.insert_node("paragraph", cond), style="alert", text="Vérification en échec : {e.id}")
    table = d.insert_node("table", loop)
    d.set_props(table, title="Éléments aval", rows={"over": "downstream", "of": "e", "var": "a", "max_depth": 1},
                columns=[{"label": "Identifiant", "value": "{a.id}", "width": 30},
                         {"label": "Titre", "value": "{a.title}", "width": 50},
                         {"label": "Statut V&V", "value": "{a.vstatus}", "width": 20}], empty="Aucun élément aval.")
    assert d.errors() == []

    # 3. aperçu conforme à la structure (page de garde du modèle comprise), enregistrement, réouverture
    d.flush()
    preview = d.preview_text()
    first = app.result.graph.document_elements("SRS")[0]
    assert TITLE in preview and f"{app.project.name} — version {app.project.version}" in preview
    assert f"{first.id} : {first.title}" in preview and "Éléments aval" in preview
    screenshot(d, "TA_0021_concepteur")
    assert d.save()
    d.destroy()
    assert app._save_to(docs_copy) is True
    open_and_analyse(app, docs_copy)
    assert any(r.get("name") == NAME for r in app.project.reports)
    assert app.project.settings["report_template"] == "modeles/modele_societe.docx"

    # 4. dossier en DOCX et XLSX, puis un rapport type en DOCX : page de garde et couleurs du modèle
    out = tmp_path / "livrables"
    for name, fmt in ((NAME, "docx"), (NAME, "xlsx"), ("synthese_couverture", "docx")):
        path = out / f"{name}.{fmt}"
        assert reports.generate(name, path, open_after=False) is not None
        pump_until(app, lambda: not app.tasks)
        assert path.is_file()
    dossier = docx.Document(str(out / f"{NAME}.docx"))
    texts, images = _cover(dossier)
    assert TITLE in texts and f"{app.project.name} — version {app.project.version}" in texts and images == 1
    assert not any("{" in t for t in texts)
    assert str(dossier.styles["Heading 1"].font.color.rgb) == COMPANY_COLOR
    headings = [p.text for p in dossier.paragraphs if p.style.name == "Heading 1"]
    assert headings == [f"{e.id} : {e.title}" for e in app.result.graph.document_elements("SRS")]
    failed = [e.id for e in app.result.graph.document_elements("SRS")
              if app.result.vv.status(e.key).name == "FAILED"]
    assert [p.text for p in dossier.paragraphs if p.text.startswith("Vérification en échec")] == \
        [f"Vérification en échec : {i}" for i in failed]
    book = openpyxl.load_workbook(out / f"{NAME}.xlsx")
    assert book.sheetnames[0] == "Page de garde"
    assert TITLE in [c for row in book.worksheets[0].iter_rows(values_only=True) for c in row if c]
    synthese = docx.Document(str(out / "synthese_couverture.docx"))
    texts, images = _cover(synthese)
    assert report_title(preset("synthese_couverture")) in texts and images == 1
    assert str(synthese.styles["Heading 1"].font.color.rgb) == COMPANY_COLOR

    # le modèle (depuis sa retouche) et les documents ne sont jamais modifiés par l'outil
    assert hashlib.sha256(target.read_bytes()).hexdigest() == digest
    assert fingerprints(documents) == before
