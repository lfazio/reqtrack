"""Validation — concepteur de rapport dans l'interface (PTV, méthode D, captures d'écran).

TV_REQTRACK_0590_a : construction d'un rapport par glisser-déposer sur une copie de la documentation
REQTRACK, champs insérés par le menu, annuler et rétablir, modèle de document choisi dans le groupe
« Modèle », page de garde dans l'aperçu, clic de l'aperçu vers le bloc, enregistrement et génération.
"""
from __future__ import annotations

import re
import time
import unicodedata

import pytest

pytest.importorskip("docx")

import docx                                                     # noqa: E402

from vtools import (declared_documents, designer_drag, fingerprints, pump_until,  # noqa: E402
                    timed_update)

from reqtrack.i18n import tr                                    # noqa: E402
from reqtrack.reports.doc_template import load_template         # noqa: E402

FRAME_MS = 200
TEMPLATE = "modeles/modele_reqtrack.docx"
TITLE = "Fiches de la SRS"


def _field_menu(designer):
    """Menu « Insérer un champ » du panneau des propriétés (premier bouton trouvé), rempli."""
    from tkinter import ttk
    stack = [designer.props]
    while stack:
        widget = stack.pop(0)
        if isinstance(widget, ttk.Menubutton) and widget.cget("text") == tr("gui.designer.field"):
            menu = widget.nametowidget(widget["menu"])
            menu.tk.eval(menu.cget("postcommand"))
            return menu
        stack += widget.winfo_children()
    raise AssertionError("bouton « Insérer un champ » introuvable")


def _invoke_field(menu, var: str, ref: str) -> None:
    """Choisit ``{ref}`` dans la cascade de la variable ``var`` du menu des champs."""
    for i in range(menu.index("end") + 1):
        if menu.type(i) == "cascade" and menu.entrycget(i, "label").startswith(f"{var} — "):
            sub = menu.nametowidget(menu.entrycget(i, "menu"))
            for j in range(sub.index("end") + 1):
                if sub.type(j) == "command" and sub.entrycget(j, "accelerator") == "{" + ref + "}":
                    sub.invoke(j)
                    return
    labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) == "cascade"]
    raise AssertionError(f"champ {ref} absent du menu : {labels}")


def _open_and_analyse(app, project, note) -> float:
    """Ouvre ``project`` et l'analyse sans cache ; chaque phase est chronométrée à part : ouverture du
    projet, passages pendant l'analyse, puis passage qui applique le résultat (onglet visible rafraîchi)."""
    assert app.open_project(project) is True
    worst = note("ouverture du projet", timed_update(app))
    app.no_cache.set(True)
    assert app.run_analysis() is True
    deadline = time.monotonic() + 120
    while app.analysing:
        assert time.monotonic() < deadline, "analyse non terminée"
        ms = timed_update(app)
        worst = note("analyse en cours" if app.analysing else "résultat de l'analyse", ms)
        time.sleep(0.005)
    assert app.result is not None
    return worst


def _property_name(step: str) -> str:
    """Nom de propriété JUnit ASCII d'une étape : « clic dans l'aperçu » → ``TV_0590_clic_dans_l_apercu_ms``."""
    ascii_ = unicodedata.normalize("NFKD", step).encode("ascii", "ignore").decode()
    return "TV_0590_" + re.sub(r"[^A-Za-z0-9]+", "_", ascii_).strip("_") + "_ms"


def test_TV_REQTRACK_0590_a_designer(make_app, docs_copy, screenshot, tmp_path, record_testsuite_property):
    template = docs_copy.parent / TEMPLATE
    watched = [*declared_documents(docs_copy), template]
    before = fingerprints(watched)
    app = make_app()
    app.geometry("1280x800")
    app.update()                                       # mise en place de la fenêtre (système de fenêtres)
    steps: dict[str, float] = {}                       # pire passage par étape (ms), pour le diagnostic

    def note(step: str, ms: float) -> float:
        steps[step] = max(steps.get(step, 0.0), ms)
        return max(steps.values())
    worst = _open_and_analyse(app, docs_copy, note)
    reports = app.tab("reports")
    app.notebook.select(reports)

    # 1. « Nouveau » ouvre le concepteur
    d = reports.new_report(modal=False)
    d.geometry("1280x800+0+0")
    app.update()
    d.flush()
    d.set_props("", name="fiches_srs_ihm", title=TITLE)

    # 2. glisser-déposer : boucle sur les documents, éléments groupés par section, éléments du groupe
    worst = note("glisser loop:documents", designer_drag(d, d.palette, "loop:documents", d.iids[""], 0.5))
    docs = "body[0]"
    assert d.spec().body[0].get("over") == "documents"
    d.set_props(docs, of=["SRS"])
    worst = note("glisser loop:elements", designer_drag(d, d.palette, "loop:elements", d.iids[docs], 0.5))
    groups = f"{docs}.children[0]"
    d.set_props(groups, group_by="section", var="g")
    worst = note("glisser heading", designer_drag(d, d.palette, "heading", d.iids[groups], 0.5))
    d.set_props(f"{groups}.children[0]", level=2, text="{g.key}")
    worst = note("glisser loop:items",
                 designer_drag(d, d.palette, "loop:items", d.iids[f"{groups}.children[0]"], 0.9))
    items = f"{groups}.children[1]"
    d.set_props(items, var="e")
    assert d.spec().nodes() and [n.type for n in d.spec().body[0].children[0].children] == ["heading", "loop"]
    # titre de l'élément : champs insérés par le menu « Insérer un champ »
    worst = note("glisser heading", designer_drag(d, d.palette, "heading", d.iids[items], 0.5))
    title = f"{items}.children[0]"
    d.set_props(title, level=3, text="")
    d.select(title)
    d.update()
    entry_var = d.iids[title]
    menu = _field_menu(d)
    _invoke_field(menu, "e", "e.id")
    menu = _field_menu(d)
    _invoke_field(menu, "e", "e.title")
    d.flush()
    assert d.spec().body[0].children[0].children[1].children[0].get("text") == "{e.id}{e.title}", entry_var
    d.set_props(title, text="{e.id} : {e.title}")
    # fiche, condition et tableau aval, déposés après le titre puis les uns après les autres
    for key in ("fields", "if", "table"):
        last = d.spec().body[0].children[0].children[1].children
        worst = note(f"glisser {key}",
                     designer_drag(d, d.palette, key, d.iids[f"{items}.children[{len(last) - 1}]"], 0.9))
    fields, cond, table = (f"{items}.children[{i}]" for i in (1, 2, 3))
    d.set_props(fields, rows=[{"label": "Sources", "value": "{e.references}"},
                              {"label": "Statut V&V", "value": "{e.vstatus}", "status": "e"}])
    d.set_props(cond, conditions=[{"field": "e.vstatus", "op": "is", "value": "FAILED"}])
    worst = note("glisser paragraph", designer_drag(d, d.palette, "paragraph", d.iids[cond], 0.5))
    d.set_props(f"{cond}.children[0]", style="alert", text="Vérification en échec : {e.id}")
    d.set_props(table, title="Couverture aval", rows={"over": "downstream", "of": "e", "var": "a", "max_depth": 1},
                columns=[{"label": "Identifiant", "value": "{a.id}", "width": 30},
                         {"label": "Titre", "value": "{a.title}", "width": 50},
                         {"label": "Statut V&V", "value": "{a.vstatus}", "width": 20}])
    assert [n.type for n in d.spec().body[0].children[0].children[1].children] == \
        ["heading", "fields", "if", "table"]
    assert d.errors() == [] and d.check() == []
    # annuler puis rétablir la dernière modification
    current = d.spec().to_dict()
    assert d.undo() and d.spec().to_dict() != current
    assert d.redo() and d.spec().to_dict() == current
    d.select(items)
    d.flush()
    worst = note("structure terminée", timed_update(d))
    screenshot(d, "TV_0590_concepteur")
    preview = d.preview_text()
    assert "SP_REQTRACK_FR_0101_a" in preview or "SP_REQTRACK_FR_0" in preview

    # 3. modèle de document choisi dans le groupe « Modèle » de la racine
    d.select("")
    d.update()
    d.set_props("", template=TEMPLATE)
    d.flush()
    d.select("")
    worst = note("modèle choisi", timed_update(d))
    tpl = load_template(template)
    assert d.template_summary.cget("text") == tpl.summary()
    group = d.template_summary.master
    d.props_canvas.yview_moveto(group.winfo_y() / max(d.props.winfo_height(), 1))   # groupe « Modèle » visible
    d.update()
    screenshot(d, "TV_0590_modele")
    d.props_canvas.yview_moveto(0)
    preview = d.preview_text()
    assert TITLE in preview and app.project.name in preview                        # page de garde, champs remplacés
    assert "{report.title}" not in preview and "Mode d'emploi" not in preview
    screenshot(d, "TV_0590_apercu_garde")
    # clic dans l'aperçu : le bloc qui a produit le texte est sélectionné
    text = d.preview.text
    index = text.search("Couverture aval", "1.0", "end")
    assert index
    path = d.click_preview(index)
    assert path is not None and path.startswith(table) and d.selected == path
    worst = note("clic dans l'aperçu", timed_update(d))

    # 4. enregistrement dans le projet, puis génération DOCX
    assert d.save() and d.winfo_exists()
    assert any(r.get("name") == "fiches_srs_ihm" for r in app.project.reports) and app.modified
    out = tmp_path / "fiches_srs_ihm.docx"
    d.generate(out, open_after=False)
    worst = note("génération DOCX", pump_until(app, lambda: out.exists() and out.stat().st_size > 0) * 1000)
    produced = docx.Document(str(out))
    assert any(p.text == TITLE for p in produced.paragraphs[:12])                     # page de garde du modèle
    assert any(p.style.name == "Heading 3" and " : " in p.text for p in produced.paragraphs)
    for step, ms in steps.items():                     # relevés par poste (propriétés JUnit)
        record_testsuite_property(_property_name(step), round(ms, 1))
    assert worst < FRAME_MS, f"pire passage de la boucle d'événements : {worst:.0f} ms " + \
        ", ".join(f"{k} {v:.0f}" for k, v in sorted(steps.items(), key=lambda kv: -kv[1])[:4])
    assert fingerprints(watched) == before                                           # documents et modèle intacts
