"""Produit les captures d'écran de la notice d'utilisation (docs/notice/captures/*.png).

Usage (affichage virtuel sous Linux) :
    xvfb-run -a -s "-screen 0 1440x900x24" .venv/bin/python docs/notice/make_screenshots.py [nom ...]

L'interface est pilotée sur des COPIES temporaires de ``examples/demo`` et de ``docs/`` : les
documents d'origine ne sont ni ouverts en écriture ni modifiés. Seul le répertoire des captures
est écrit. Avec des noms en argument, seules les captures correspondantes sont refaites.
La capture du rapport HTML utilise Playwright (Node.js) s'il est disponible.
"""
from __future__ import annotations

import gc
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "captures"
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "tests"))

from PIL import ImageGrab                                        # noqa: E402

from reqtrack.core.model import CheckSpec, RegexSpec              # noqa: E402
from reqtrack.gui import theme                                  # noqa: E402
from reqtrack.gui.app import App                                # noqa: E402
from reqtrack.gui.report_wizard import ReportWizard             # noqa: E402
from reqtrack.reports import generate_report, preset            # noqa: E402
from vtools import ESSAIS_LIBRARY, RECETTE_DOC                  # noqa: E402

WANTED = set(sys.argv[1:])
WORK = Path(tempfile.gettempdir()) / "reqtrack_notice"      # chemin fixe : captures reproductibles
GEOMETRY = "1280x800+0+0"


def copy_demo(name: str = "demo") -> Path:
    target = WORK / name
    shutil.copytree(ROOT / "examples" / "demo", target)
    return target / "demo.rqtk.yaml"


def copy_docs() -> Path:
    target = WORK / "docs"
    target.mkdir()
    # sources Markdown et DOCX : le besoin, la SRS, la SDS et la SDD sont lus dans leur version Word
    for path in (*(ROOT / "docs").glob("*_REQTRACK.md"), *(ROOT / "docs").glob("*_REQTRACK.docx")):
        shutil.copy2(path, target / path.name)
    for name in ("reqtrack_docs.rqtk.yaml", "reqtrack_docs.conformite.yaml"):   # projet et accords
        shutil.copy2(ROOT / "docs" / name, target)
    return target / "reqtrack_docs.rqtk.yaml"


def settle(window, delay: float = 0.3) -> None:
    for _ in range(3):
        window.update_idletasks()
        window.update()
        time.sleep(delay / 3)


def shot(window, name: str) -> None:
    """Capture de la fenêtre ``window`` (application ou dialogue) dans captures/<name>.png."""
    if WANTED and name not in WANTED:
        return
    settle(window)
    x, y = window.winfo_rootx(), window.winfo_rooty()
    box = (x, y, x + window.winfo_width(), y + window.winfo_height())
    image = ImageGrab.grab(bbox=box, xdisplay=os.environ.get("DISPLAY"))
    OUT.mkdir(parents=True, exist_ok=True)
    image.save(OUT / f"{name}.png", optimize=True)
    print(f"{name}.png  {image.width}x{image.height}")


def wait(app, condition, timeout: float = 60.0) -> None:
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise TimeoutError("l'interface n'a pas terminé à temps")
        app.update()
        time.sleep(0.01)
    settle(app, 0.1)


def analyse(app) -> None:
    app.run_analysis()
    wait(app, lambda: not app.analysing and app.result is not None)


def demo_tour(app, project: Path) -> None:
    app.open_project(project)
    analyse(app)
    app.select_tab("project")
    shot(app, "01_projet")
    app.select_tab("dashboard")
    shot(app, "24_tableau_de_bord")
    status = app.status_var.get()
    app.set_theme("minty-light")                 # thème choisi par le menu Outils
    shot(app, "28_theme")
    app.set_theme(theme.DEFAULT_THEME)
    app.status_var.set(status)                   # captures suivantes : message de l'analyse

    tab = app.tab("project")
    dialog = tab.document_dialog(app.project.document("ESSAIS"), modal=False)
    shot(dialog, "02_dialogue_document")
    dialog.cancel()

    editor = tab.type_editor("CONCEPTION_PDF", modal=False)
    editor.ignore_lines.view.tree.selection_set("1")
    shot(editor, "03_type_general")
    editor.pages.select(1)
    editor.references.view.tree.selection_set("0")
    shot(editor, "04_type_regles")
    editor.pages.select(3)
    editor.numbering_field.set_spec(RegexSpec(r"^(?P<number>\d+(?:\.\d+)*)\.?\s+(?P<title>\S.*)$"))
    shot(editor, "05d_type_structure")
    editor.numbering_field.set_spec(None)
    editor.try_document(project.parent / "conception.pdf")
    wait(app, lambda: editor.trial_worker is None or editor.trial_worker.finished)
    settle(editor, 0.5)
    shot(editor, "05_type_essai")
    editor.cancel()

    regex = app.tab("regex")
    app.select_tab("regex")
    regex.as_type.set("SPECIFICATION_WORD")
    dt = app.project.doc_types["SPECIFICATION_WORD"]
    regex.load_document(project.parent / "specification.docx", dt.extractor, dt.extractor_options)
    wait(app, lambda: bool(regex.get_text().strip()))
    regex.set_pattern(dt.element.start.pattern, dt.element.start.flags)
    settle(app, 0.6)
    regex.update_matches()
    shot(app, "06_testeur_regex")

    checks = app.tab("checks")
    app.select_tab("checks")
    checks.select(0)
    shot(app, "07_verifications")

    app.select_tab("elements")
    app.tab("elements").select(("CONC", "CPT_020"))
    shot(app, "08_elements")
    app.tab("elements").select(("SPEC", "EXF-002"))
    shot(app, "25_element_revise")

    document = app.tab("document")
    app.select_tab("document")
    document.show("SPEC")
    wait(app, lambda: not document.rendering)
    document.select(("SPEC", "EXF-001"))
    shot(app, "08b_document")
    app.select_element(("SPEC", "ENF-002"))
    shot(app, "08c_detail_tableau")

    coverage = app.tab("coverage")
    app.select_tab("coverage")
    for label in ("CONC>SPEC", "RESULTATS>ESSAIS"):
        coverage.populate(label)
        coverage.view.tree.item(coverage.link_iid[label], open=True)
    shot(app, "09_couverture")

    app.select_tab("matrix")
    app.tab("matrix").show_link("CONC>SPEC")
    shot(app, "10_matrice")

    app.select_tab("vcycle")
    shot(app, "11_cycle_v_demo")

    app.select_tab("issues")
    shot(app, "13_anomalies")

    app.select_tab("impact")
    app.tab("impact").show(("SPEC", "EXF-002"))
    shot(app, "14_impact")

    # Comparaison : instantané, puis évolution d'une COPIE du plan d'essais et nouvelle analyse
    snapshot = WORK / "instantane.yaml"
    app.take_snapshot(snapshot)
    essais = project.parent / "essais.md"
    text = essais.read_text(encoding="utf-8")
    text = text.replace("## ESSAI-02 : Alarme de seuil haut", "## ESSAI-02 : Alarme de seuil haut et bas")
    text += "\n## ESSAI-07 : Reprise après coupure secteur\n\nVérifie : CPT_050\n\nMéthode : T\n"
    essais.write_text(text, encoding="utf-8")
    analyse(app)
    app.select_tab("impact")
    app.tab("impact").compare(snapshot)
    shot(app, "15_comparaison")

    reports = app.tab("reports")
    app.select_tab("reports")
    reports.select("synthese_couverture")
    shot(app, "16_rapports")

    wizard = ReportWizard(app, app.project, app.result, modal=False)
    wizard.set_header(name="revue_essais", title="Revue des essais", author="Équipe essais", format="xlsx",
                      output="revue_essais.xlsx")
    shot(wizard, "17_assistant_1")
    wizard.add_section("coverage", title="Couverture")
    wizard.add_section("elements", title="Essais de type T", documents=["ESSAIS"],
                       columns=["id", "title", "attr:methode", "vstatus"], filters={"attributes": {"methode": "T"}})
    wizard.add_section("failed_tests", title="Essais à reprendre")
    wizard.go_to(1)
    shot(wizard, "18_assistant_2")
    wizard.go_to(2)
    wizard.show_section(1)
    shot(wizard, "19_assistant_3")
    wizard.go_to(3)
    shot(wizard, "20_assistant_4")
    wizard.cancel()

    dialog = app.junit_dialog(modal=False)
    dialog.vars["xml"].set(str(project.parent / "essais_junit.xml"))
    dialog.vars["output"].set(str(WORK / "RT_ESSAIS.md"))
    dialog.regex["id_pattern"].set(r"ESSAI-\d{2}")
    dialog.vars["title"].set("Rapport d'essais de la supervision")
    dialog.vars["version"].set("1.0.0")
    shot(dialog, "21_junit")
    dialog.cancel()


def library_tour(app, project: Path) -> None:
    """Bibliothèque partagée écrite à côté d'une copie de la démonstration, déclarée par
    « Bibliothèques… » ; document d'un type générique ; vérification de bibliothèque."""
    (project.parent / "bibliotheque.yaml").write_text(ESSAIS_LIBRARY.lstrip("\n"), encoding="utf-8")
    (project.parent / "recette.md").write_text(RECETTE_DOC.lstrip("\n"), encoding="utf-8")
    app.open_project(project)
    app.select_tab("project")
    tab = app.tab("project")
    dialog = tab.libraries_dialog(modal=False)
    dialog.add_library(project.parent / "bibliotheque.yaml")
    dialog.view.tree.selection_set("0")
    shot(dialog, "05b_bibliotheques")
    dialog.ok()
    tab.set_libraries(dialog.result)
    params = tab.params_dialog("ESSAIS_GENERIQUE", modal=False)
    params.form.set_value("prefixe", "REC")
    params.form.set_value("niveau", "###")
    shot(params, "05c_parametres_document")
    params.ok()
    tab.add_document(project.parent / "recette.md", "RECETTE", "ESSAIS_GENERIQUE",
                     params={"prefixe": "REC", "niveau": "###"})
    tab.add_link("RECETTE", "CONC", "vérifie")
    checks = app.tab("checks")
    app.select_tab("checks")
    checks.set_documents(["RECETTE"])
    checks.add_from_library("METHODE_OBLIGATOIRE")
    checks.severity.set("warning")
    checks.on_apply()
    checks.select(len(app.project.checks) - 1)
    shot(app, "07b_verification_bibliotheque")
    app.mark_modified(False)                 # copie temporaire : rien à enregistrer


def anomalies_tour(app, project: Path) -> None:
    """Copie de la démonstration complétée de deux vérifications : anomalies dans l'onglet
    Éléments (sélection multiple et panneau), puis une vérification désactivée sans être supprimée."""
    app.open_project(project)
    checks = app.tab("checks")
    checks.add_check(CheckSpec("id_pattern", "error", ["SPEC"], {"pattern": r"EXF-\d{3}"}, "FONCTIONNELLES_SEULEMENT"))
    checks.add_check(CheckSpec("attribute_values", "warning", ["ESSAIS"], {"attribute": "methode", "values": ["T"]},
                               "ESSAIS_AUTOMATISES"))
    analyse(app)
    app.select_tab("elements")
    elements = app.tab("elements")
    for alias in elements.doc_iid:
        elements.populate(alias)
        elements.view.tree.item(elements.doc_iid[alias], open=True)
    elements.select_keys([("SPEC", "ENF-001"), ("ESSAIS", "ESSAI-04"), ("ESSAIS", "ESSAI-06")])
    shot(app, "08g_anomalies_elements")
    app.select_tab("checks")
    last = len(app.project.checks) - 1
    checks.set_enabled([last - 1, last], False)          # la première reste visible grisée
    analyse(app)
    checks.select(last)
    shot(app, "07c_verification_desactivee")
    app.mark_modified(False)                 # copie temporaire : rien à enregistrer


def docs_tour(app, project: Path) -> None:
    app.geometry("1420x860+0+0")             # douze documents : cycle en V plus large
    app.open_project(project)
    analyse(app)
    app.select_tab("vcycle")
    shot(app, "12_cycle_v_docs")
    app.select_tab("project")
    shot(app, "22_projet_docs")
    app.select_tab("graph")
    shot(app, "26_graphe_docs")
    # matrice de conformité du besoin ; l'accord PC n'est saisi que dans la copie, jamais enregistré
    app.show_conformity("BU")
    tab = app.tab("conformity")
    tab.select(("BU", "BU_REQTRACK_0030"))
    shot(app, "08e_conformite")
    tab.set_level(("BU", "BU_REQTRACK_0014"), "PC", "Exécutable Windows livré séparément")
    tab.select(("BU", "BU_REQTRACK_0014"))
    shot(app, "08f_conformite_saisie")
    app.modified = False


def html_report(project: Path, name: str = "23_rapport_html", report: str = "synthese_vv",
                selector: str = "") -> None:
    """Rapport HTML produit sur la copie de la documentation, rendu par Playwright : la page, ou
    l'élément ``selector`` seul (par exemple la figure du graphe des documents)."""
    if WANTED and name not in WANTED:
        return
    from reqtrack.core.analysis import analyse as run
    from reqtrack.core.project_io import load_project
    result = run(load_project(project), use_cache=False)
    html = generate_report(result, preset(report), WORK / f"{report}.html")
    target = f"(await p.$('{selector}'))" if selector else "p"
    script = (
        "const { chromium } = require('playwright');"
        "(async () => { const b = await chromium.launch();"
        "const p = await b.newPage({ viewport: { width: 1100, height: 900 }, deviceScaleFactor: 1 });"
        f"await p.goto('file://{html.as_posix()}');"
        f"await {target}.screenshot({{ path: '{(OUT / (name + '.png')).as_posix()}' }});"
        "await b.close(); })();")
    try:
        subprocess.run(["node", "-e", script], check=True, timeout=120)
        print(f"{name}.png")
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"{name}.png non produite (Playwright indisponible : {exc})")


def main() -> int:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    prefs = WORK / "preferences"
    os.environ["XDG_CONFIG_HOME"] = str(prefs)
    demo, docs = copy_demo(), copy_docs()
    app = App(prefs_dir=prefs, auto_analyse=False)
    app.geometry(GEOMETRY)
    settle(app)
    try:
        demo_tour(app, demo)
        library_tour(app, copy_demo("demo_bibliotheque"))
        anomalies_tour(app, copy_demo("demo_anomalies"))
        docs_tour(app, docs)
    finally:
        app.destroy()
        del app
        gc.collect()                         # variables Tk libérées par le fil principal
    html_report(docs)
    html_report(docs, "27_graphe_rapport", "synthese_couverture", "figure.graph svg")
    html_report(demo, "08d_presentation_rapport", "presentation_documents")
    shutil.rmtree(WORK, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
