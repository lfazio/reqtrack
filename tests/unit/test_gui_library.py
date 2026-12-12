"""TU_REQTRACK_0490_a — IHM des bibliothèques (SDD_REQTRACK_FR_0670_a, SDD_REQTRACK_FR_0440_a,
SDD_REQTRACK_FR_0450_a, SDD_REQTRACK_FR_0460_a)."""
import pytest

pytest.importorskip("tkinter")

from reqtrack.core import library as libs                                    # noqa: E402
from reqtrack.core.analysis import analyse                                   # noqa: E402
from reqtrack.core.checks import CHECKS                                      # noqa: E402
from reqtrack.core.model import CheckSpec, RegexSpec, StructureRule, TypeParam  # noqa: E402
from reqtrack.core.project_io import validate_project                        # noqa: E402
from reqtrack.gui import widgets                                             # noqa: E402
from reqtrack.gui.library_dialog import LIBRARY_TYPES, STANDARD_IID          # noqa: E402
from reqtrack.i18n import tr                                                 # noqa: E402

LIB = r"""
library: {name: Equipe, version: '2'}
doc_types:
  BALISE:
    params:
      prefixe: {description: Préfixe des identifiants}
      balise: {default: R}
    element:
      start: '^\[{{balise}}\]\s+(?P<id>{{prefixe}}\d+)\s*:\s*(?P<title>.+)$'
checks:
  PRIO:
    description: Priorité présente
    kind: attribute_required
    severity: warning
    params: {attribute: prio}
"""


@pytest.fixture
def lib_file(mini_app):
    path = mini_app.project.base_dir / "equipe.yaml"
    path.write_text(LIB, encoding="utf-8")
    return path


def auto_ok(monkeypatch, fill=None) -> None:
    """Les dialogues modaux se valident d'eux-mêmes, après ``fill(dialogue)``."""
    def show(self):
        if fill is not None:
            fill(self)
        self.ok()
        return self.result
    monkeypatch.setattr(widgets.ModalDialog, "show", show)


def text_rows(view) -> list[tuple]:
    return [tuple(str(v) for v in row) for row in view.rows()]


# --------------------------------------------------------------------------- 1. dialogue des bibliothèques
def clipped_buttons(window) -> list[str]:
    """Boutons affichés plus étroits que demandé ou dépassant de la fenêtre."""
    window.update()
    out, right = [], window.winfo_rootx() + window.winfo_width()

    def walk(widget):
        for child in widget.winfo_children():
            if child.winfo_class() == "TButton" and child.winfo_ismapped():
                if (child.winfo_width() < child.winfo_reqwidth()
                        or child.winfo_rootx() + child.winfo_width() > right):
                    out.append(child.cget("text"))
            walk(child)
    walk(window)
    return out


def test_TU_REQTRACK_0490_a_libraries_dialog(mini_app, lib_file, tmp_path, monkeypatch):
    app, tab = mini_app, mini_app.tab("project")
    app.geometry("1000x700")                              # boutons de l'onglet Projet visibles en 1024×768
    app.select_tab("project")
    assert clipped_buttons(app) == []
    dialog = tab.libraries_dialog(modal=False)
    assert clipped_buttons(dialog) == []
    standard = text_rows(dialog.view)[-1]                 # bibliothèque standard : dernière, fixe
    assert standard[:2] == (tr("gui.library.builtin"), "Standard") and standard[5] == tr("gui.library.always")
    assert dialog.add_library(lib_file) == "equipe.yaml"  # chemin relatif au projet
    assert text_rows(dialog.view)[0] == ("equipe.yaml", "Equipe", "2", "1", "1", tr("gui.library.state_ok"))
    with pytest.raises(ValueError, match="equipe.yaml"):
        dialog.add_library(lib_file)                      # déjà déclarée
    bad = tmp_path / "mauvaise.yaml"
    bad.write_text("doc_types: [\n", encoding="utf-8")
    with pytest.raises(ValueError):
        dialog.add_library(bad)                           # illisible : refusée
    other = tmp_path / "autre.yaml"
    other.write_text("library: {name: Autre}\n", encoding="utf-8")
    assert dialog.add_library(other) == str(other.resolve())     # hors du projet : chemin absolu
    assert dialog.move(1, -1) == 0 and dialog.entries == [str(other.resolve()), "equipe.yaml"]
    dialog.view.tree.selection_set(STANDARD_IID)
    assert dialog.selected() is None                      # la bibliothèque standard ne se déplace pas
    dialog.on_move(1)
    dialog.view.tree.selection_set("0")
    dialog.on_remove()
    assert dialog.ok() is True and dialog.result == ["equipe.yaml"]

    app.mark_modified(False)
    tab.set_libraries(dialog.result)
    assert app.modified and app.project.libraries == ["equipe.yaml"]
    assert app.project.loaded_libraries[0].label == "Equipe" and "BALISE" in tab.types.tree.get_children()

    # « Ajouter » passe par le sélecteur filtré sur YAML ; un doublon est signalé dans le dialogue
    dialog = tab.libraries_dialog(modal=False)
    app.dialogs.open_files = [str(lib_file)]
    dialog.on_add()
    assert app.dialogs.calls[-1]["filetypes"] == list(LIBRARY_TYPES)
    assert "equipe.yaml" in dialog.error_label.cget("text")
    app.dialogs.open_files = [str(other)]
    dialog.on_add()
    assert dialog.error_label.cget("text") == "" and len(dialog.entries) == 2
    dialog.cancel()
    assert dialog.result is None and app.project.libraries == ["equipe.yaml"]
    # une bibliothèque devenue illisible est signalée dans la liste
    app.project.libraries.append("absente.yaml")
    dialog = tab.libraries_dialog(modal=False)
    assert text_rows(dialog.view)[1][5].startswith(tr("gui.library.state_error", error="")[:6])
    dialog.cancel()
    app.project.libraries.pop()
    # bouton « Bibliothèques… » : la liste validée est appliquée au projet
    auto_ok(monkeypatch, lambda d: d.remove(0))
    tab.on_libraries()
    assert app.project.libraries == [] and "BALISE" not in tab.types.tree.get_children()


# --------------------------------------------------------------------------- 2. types de toutes origines
def test_TU_REQTRACK_0490_a_types_from_libraries(mini_app, lib_file, monkeypatch):
    app, tab = mini_app, mini_app.tab("project")
    tab.set_libraries(["equipe.yaml"])
    rows = {r[0]: r for r in text_rows(tab.types)}
    assert rows["REQ"][1] == tr("gui.library.origin_project") and rows["BALISE"][1] == "Equipe"
    assert rows["BALISE"][4] == "prefixe, balise?"        # « ? » : paramètre ayant une valeur par défaut
    assert rows["EXIGENCE_BALISEE"][1] == tr("gui.library.standard")
    assert "library" in tab.types.tree.item("BALISE", "tags")
    with pytest.raises(ValueError, match="Equipe"):
        tab.remove_type("BALISE")                         # un type de bibliothèque ne se supprime pas

    opened = []

    class Editor:
        def show(self):
            return None
    monkeypatch.setattr(tab, "type_editor", lambda name=None, modal=True: opened.append(name) or Editor())
    tab.types.tree.selection_set("BALISE")
    app.dialogs.answers = [False]
    tab.on_edit_type()                                    # copie refusée : rien ne change
    assert "BALISE" not in app.project.doc_types and opened == []
    assert tr("gui.library.copy_type", name="BALISE", origin="Equipe") in app.dialogs.asked[-1]
    app.dialogs.answers = [True]
    tab.on_edit_type()                                    # copie acceptée, puis éditeur ouvert sur la copie
    assert opened == ["BALISE"]
    assert app.project.doc_types["BALISE"] == libs.load_library(lib_file).doc_types["BALISE"]
    assert app.project.doc_types["BALISE"] is not libs.find_type(app.project, "COMMUN")
    assert dict((r[0], r[1]) for r in text_rows(tab.types))["BALISE"] == tr("gui.library.origin_project")
    assert tab.copy_type_to_project("BALISE") is app.project.doc_types["BALISE"]
    with pytest.raises(ValueError):
        tab.copy_type_to_project("INCONNU")

    # la copie du projet masque l'original ; retirée, l'original reprend sa place, même utilisé
    tab.add_document(app.project.base_dir / "b.md", "B", "BALISE", params={"prefixe": "B_"})
    tab.remove_type("BALISE")
    assert libs.type_origin(app.project, "BALISE").label == "Equipe" and app.project.document("B").type == "BALISE"
    name = tab.duplicate_type("EXIGENCE_BALISEE")         # variante d'un type standard, propre au projet
    assert name == "EXIGENCE_BALISEE_copie" and "identifiant" in app.project.doc_types[name].params


# --------------------------------------------------------------------------- 3. paramètres des documents
def test_TU_REQTRACK_0490_a_document_params(mini_app, monkeypatch):
    app, tab = mini_app, mini_app.tab("project")
    base = app.project.base_dir
    with pytest.raises(ValueError, match="identifiant"):
        tab.add_document(base / "spec.md", "SPEC", "EXIGENCE_BALISEE")            # obligatoire manquant
    with pytest.raises(ValueError, match="autre"):
        tab.add_document(base / "spec.md", "SPEC", "EXIGENCE_BALISEE", params={"identifiant": "X", "autre": "Y"})
    doc = tab.add_document(base / "spec.md", "SPEC", "EXIGENCE_BALISEE", params={"identifiant": r"SP_\d+"})
    assert doc.params == {"identifiant": r"SP_\d+"} and text_rows(tab.documents)[-1][6] == r"identifiant=SP_\d+"
    assert validate_project(app.project, CHECKS.keys()) == []

    dialog = tab.params_dialog("EXIGENCE_BALISEE", doc.params, modal=False)
    assert [(p.name, p.required) for p in dialog.form.params] == [("balise", False), ("identifiant", True),
                                                                   ("source", False), ("fin", False)]
    assert dialog.form.params[1].label.startswith("Expression des identifiants")
    assert dialog.form.raw("balise") == "Exigence" and dialog.form.raw("identifiant") == r"SP_\d+"
    dialog.form.set_value("identifiant", "")
    assert dialog.ok() is False and dialog.error_label.cget("text")        # obligatoire vide : refusé
    dialog.cancel()
    assert tab.params_dialog("REQ", modal=False) is None                   # type sans paramètres

    # « Paramètres… » : seules les valeurs différentes du défaut sont enregistrées
    auto_ok(monkeypatch, lambda d: d.form.set_value("balise", "Spec"))
    tab.documents.tree.selection_set("SPEC")
    tab.on_document_params()
    assert app.project.document("SPEC").params == {"balise": "Spec", "identifiant": r"SP_\d+"}
    tab.documents.tree.selection_set("UP")
    tab.on_document_params()
    assert app.dialogs.infos[-1] == tr("gui.library.no_params", type="REQ")

    # « Ajouter » : sélecteur, dialogue du document (type générique), puis dialogue des paramètres
    def fill(dialog):
        if isinstance(dialog, widgets.ParamDialog):
            dialog.form.set_value("identifiant", r"TV_\d+")
            dialog.form.set_value("source", r"SP_\d+")
        else:
            dialog.set("type", "PLAN_TEST_BALISE")
    auto_ok(monkeypatch, fill)
    app.dialogs.open_files = [str(base / "plan.md")]
    tab.on_add_document()
    plan = app.project.document("PLAN")
    assert plan.type == "PLAN_TEST_BALISE" and plan.params == {"identifiant": r"TV_\d+", "source": r"SP_\d+"}
    # changement de type : seules les valeurs que le nouveau type déclare sont gardées
    tab.update_document("PLAN", doc_type="RAPPORT_TEST_BALISE")
    assert plan.params == {"identifiant": r"TV_\d+"}
    tab.update_document("PLAN", doc_type="REQ", params={})
    assert plan.params == {}


# --------------------------------------------------------------------------- 4. éditeur de type
def test_TU_REQTRACK_0490_a_type_editor_params(mini_app, pump):
    tab = mini_app.tab("project")
    mini_app.project.doc_types["REQ"].structure = StructureRule(RegexSpec(r"^#+\s+(?P<title>.+)$"), 2)
    editor = tab.type_editor("REQ", modal=False)
    assert editor.build().structure == mini_app.project.doc_types["REQ"].structure   # conservée
    editor.regex["start"].set(r"^\[{{balise}}\]\s+(?P<id>\S+)\s*:\s*(?P<title>.+?)\s*$")
    assert editor.errors() == [tr("val.param_undeclared", params="balise", type="REQ")]
    params = editor.params
    params.name.set("balise")
    params.description.set("Balise ouvrante")
    params.required.set(False)
    params.default.set("R")
    assert params.add() is True
    assert text_rows(params.view)[0] == ("balise", "Balise ouvrante", "R", "")
    assert params.add() is False and "balise" in params.message.cget("text")      # doublon
    params.name.set("2 mots")
    assert params.add() is False                                                    # nom invalide
    params.name.set("motif")
    params.required.set(True)
    assert params.add() is True and text_rows(params.view)[1][3] == tr("gui.yes")
    params.view.tree.selection_set("0")
    params._on_select()
    assert (params.name.get(), params.default.get(), params.required.get()) == ("balise", "R", False)
    params.remove(1)
    assert editor.errors() == []
    assert editor.build().params == {"balise": TypeParam("balise", "Balise ouvrante", "R")}

    up = mini_app.project.base_dir / "UP.md"
    editor.trial_params.set("{balise: X}")              # aucune ligne ne commence par [X]
    assert editor.try_document(up) is True
    pump(editor, lambda: editor.trial_worker.finished)
    assert editor.trial_elements == []
    editor.trial_params.set("")                          # valeur par défaut R
    assert editor.try_document(up) is True
    pump(editor, lambda: editor.trial_worker.finished)
    assert [e.id for e in editor.trial_elements] == ["A_1_a", "A_2_a", "A_3_a"]
    editor.trial_params.set("{inconnu: 1}")
    assert editor.try_document(up) is False and "inconnu" in editor.trial_error
    editor.trial_params.set("[liste]")
    assert editor.try_document(up) is False
    editor.destroy()
    # valeurs d'essai proposées : celles du premier document du projet qui utilise le type
    mini_app.project.doc_types["REQ"].params = {"balise": TypeParam("balise", default="R")}
    mini_app.project.documents[0].params = {"balise": "R"}
    editor = tab.type_editor("REQ", modal=False)
    assert editor.trial_params.get() == "{balise: R}"
    editor.destroy()


# --------------------------------------------------------------------------- 5. vérifications de bibliothèque
def test_TU_REQTRACK_0490_a_checks_from_library(mini_app, monkeypatch):
    app, tab = mini_app, mini_app.tab("checks")
    dialog = tab.library_dialog(modal=False)
    assert dialog.values()["check"] == "SOURCE_OBLIGATOIRE — Source obligatoire (sauf dérivée justifiée)"
    dialog.cancel()
    tab.set_documents(["UP", "DOWN"])
    spec = tab.add_from_library("JUSTIFICATION_IADT")
    assert spec == CheckSpec("", "", ["UP", "DOWN"], {}, "", "JUSTIFICATION_IADT")
    description = "Justification de la forme [IADT](, [IADT])"
    assert text_rows(tab.view)[0] == (description, "✓", "Standard", "attribute_pattern", "error", "UP, DOWN")
    assert str(tab.kind_box.cget("state")) == "disabled" and tab.kind.get() == "attribute_pattern"
    assert tab.form.raw("pattern") == r"[IADT](?:\s*,\s*[IADT])*" and "JUSTIFICATION_IADT" in tab.use_info.cget("text")
    # redéfinitions : sévérité et motif ; seules les valeurs différentes de la générique sont gardées
    tab.severity.set("warning")
    tab.form.set_value("pattern", "[IADT]")
    tab.on_apply()
    assert app.project.checks[0] == CheckSpec("", "warning", ["UP", "DOWN"], {"pattern": "[IADT]"}, "",
                                              "JUSTIFICATION_IADT")
    tab.select(0)
    tab.severity.set("error")
    tab.on_apply()
    assert app.project.checks[0].severity == ""          # retour à la sévérité de la générique
    with pytest.raises(ValueError):
        tab.add_from_library("INCONNUE")
    result = analyse(app.project, use_cache=False)
    assert not [i for i in result.issues if i.code == "check_failure"]
    # « Copier dans le projet » : la vérification devient concrète et modifiable librement
    concrete = tab.detach_check(0)
    assert concrete == CheckSpec("attribute_pattern", "error", ["UP", "DOWN"],
                                 {"attribute": "justification", "pattern": "[IADT]"}, description)
    assert tab.use == "" and str(tab.kind_box.cget("state")) == "readonly"
    assert text_rows(tab.view)[0][2] == tr("gui.library.origin_project")
    with pytest.raises(ValueError):
        tab.detach_check(0)
    tab.on_detach()
    assert tab.error.cget("text") == tr("gui.checks.not_generic")
    # bouton « Depuis une bibliothèque… »
    auto_ok(monkeypatch, lambda d: d.set("check", "METHODE_IADT — Méthode de test valide"))
    tab.set_documents(["TST"])
    tab.on_from_library()
    assert app.project.checks[-1] == CheckSpec("", "", ["TST"], {}, "", "METHODE_IADT")
    # une bibliothèque modifiée change l'origine affichée à la resynchronisation
    app.project.checks.append(CheckSpec("", "", [], {}, "", "DISPARUE"))
    tab.project_edited()
    assert text_rows(tab.view)[-1][2:4] == ("?", "?")


# --------------------------------------------------------------------------- 6. exportation
def test_TU_REQTRACK_0490_a_export_library(mini_app, tmp_path):
    app = mini_app
    app.project.checks = [CheckSpec("attribute_required", "warning", ["UP"], {"attribute": "justification"},
                                    "Justification"),
                          CheckSpec("", "", ["UP"], {"allow_derived": False}, "", "SOURCE_OBLIGATOIRE")]
    out = app.export_types(tmp_path / "lib.yaml", checks=True, name="Mini")
    lib = libs.load_library(out)
    assert (lib.name, lib.version, list(lib.doc_types)) == ("Mini", "1", ["REQ", "TEST", "RES"])
    assert list(lib.checks) == ["JUSTIFICATION", "SOURCE_OBLIGATOIRE"]
    assert lib.checks["SOURCE_OBLIGATOIRE"].kind == "reference_required"
    assert lib.checks["SOURCE_OBLIGATOIRE"].params == {"allow_derived": False}
    # sans vérifications ; puis par le sélecteur, la question décidant de l'exportation des vérifications
    assert libs.load_library(app.export_types(tmp_path / "types.yaml")).checks == {}
    app.dialogs.save_files = [str(tmp_path / "choisie.yaml")]
    app.dialogs.answers = [True]
    produced = app.export_types()
    assert app.dialogs.calls[-1]["title"] == tr("gui.cmd.export_types")
    assert tr("gui.library.export_checks", count=2) in app.dialogs.asked[-1]
    assert len(libs.load_library(produced).checks) == 2
    app.dialogs.save_files = [""]
    assert app.export_types() is None                    # sélecteur annulé
    # la bibliothèque exportée est utilisable par un autre projet (déclaration ou importation)
    names = app.import_types(out)
    assert names == {"REQ": "REQ_2", "TEST": "TEST_2", "RES": "RES_2"}
    app.project.checks.append(CheckSpec("", "", [], {}, "", "INCONNUE"))
    assert app.export_types(tmp_path / "erreur.yaml", checks=True) is None and app.dialogs.errors
