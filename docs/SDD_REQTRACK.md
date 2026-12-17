# REQTRACK — Description de conception détaillée (SDD)

| Référence | SDD_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document amont | SDS_REQTRACK |
| Documents aval | Code source, PTU_REQTRACK |
| Statut | Projet — en relecture |

## 1. Introduction

Ce document détaille la conception de chaque module de REQTRACK : classes, fonctions, structures de données et algorithmes. Les exigences suivent le gabarit `[Exigence] SDD_REQTRACK_(FR|NFR)_NNNN_x : Titre`, suivi d'une description et de `[Source]` listant les exigences SDS couvertes. Elles sont vérifiées par le plan de tests unitaires PTU_REQTRACK.

## 2. Organisation du code

```text
reqtrack/
  pyproject.toml            README.md            requirements.txt
  reqtrack/
    __init__.py  __main__.py  cli.py  i18n.py  errors.py  compat.py  system.py  log.py  guard.py
    core/        model.py  project_io.py  capture.py  cache.py  graph.py  checks.py
                 vv.py  impact.py  analysis.py  junit.py  templates.py  structure.py
                 library.py  stdlib.py  overview.py  richtext.py  conformity.py  views.py
    extractors/  __init__.py (registre)  base.py  docx_ext.py  pdf_ext.py  text_ext.py  junit_ext.py
    reports/     model.py  builders.py  presets.py  html_render.py  docx_render.py  xlsx_render.py  __init__.py
                 template.py  doc_template.py
    gui/         app.py  worker.py  widgets.py  project_tab.py  doctype_editor.py  checks_tab.py
                 elements_tab.py  coverage_tab.py  matrix_tab.py  vcycle_tab.py  issues_tab.py
                 impact_tab.py  regex_tab.py  reports_tab.py  report_wizard.py  dashboard_tab.py
                 graph_tab.py  library_dialog.py  document_tab.py  rich_view.py  conformity_tab.py
                 theme.py  report_designer.py  report_preview.py
  tests/       docs/       examples/
```

## 3. Conception détaillée

### 3.1 Modules transverses

[Exigence] SDD_REQTRACK_NFR_0010_a : Arborescence et point d'entrée

Le code respecte l'arborescence de la section 2. `pyproject.toml` déclare le paquet `reqtrack`, Python >= 3.12, les dépendances et les points d'entrée `reqtrack = reqtrack.cli:main` et `reqtrack-gui = reqtrack.cli:gui_entry` ; la distribution sans Python est construite par PyInstaller d'après `packaging/reqtrack.spec` (un répertoire autonome contenant `reqtrack-gui`, fenêtré, et `reqtrack`, console, qui partagent les mêmes bibliothèques ; modules chargés paresseusement, données de python-docx et pdfminer, sous-modules, données et métadonnées de ttkbootstrap et `PIL.ImageTk` déclarés explicitement), par le script `packaging/build_exe.py` (construction, contrôles sur une copie de `examples/demo`, archive zip) et, pour Windows, par le workflow `.github/workflows/windows.yml` ; `python -m reqtrack` sans argument lance l'IHM et avec arguments la CLI. Lancé depuis les sources avec un Python antérieur à 3.12, sans passer par pip qui applique `requires-python`, le paquet s'arrête dès son chargement (`reqtrack/__init__.py`, `MIN_PYTHON`) avec un message qui donne la version requise et la version utilisée, au lieu de l'erreur de syntaxe d'un de ses modules. Le chargement des extensions déclarées dans `plugins` se fait par `importlib.import_module` ; un module d'extension appelle les fonctions `register_*` des registres.

[Source] AL_REQTRACK_NFR_0010_a, AL_REQTRACK_NFR_0070_a

[Exigence] SDD_REQTRACK_NFR_0020_a : Import paresseux

`compat.require(module: str, pip_name: str)` importe le module par `importlib.import_module` et, en cas d'`ImportError`, lève `MissingDependencyError` dont le message indique `pip install <pip_name>`. `compat.pdf_backend()` retourne `"pdfplumber"` si disponible, sinon `"pypdf"`, sinon lève `MissingDependencyError`.

[Source] AL_REQTRACK_NFR_0020_a

[Exigence] SDD_REQTRACK_NFR_0030_a : Module système

`system.open_file(path)` utilise `os.startfile` sous Windows, `open` sous macOS et `xdg-open` sous les autres systèmes (via `subprocess.Popen`, sans shell). `system.config_dir()` retourne `%APPDATA%/reqtrack` sous Windows, `~/Library/Application Support/reqtrack` sous macOS et `$XDG_CONFIG_HOME/reqtrack` (défaut `~/.config/reqtrack`) ailleurs. `system.lower_thread_priority()` abaisse la priorité du fil appelant et renvoie vrai si elle a été abaissée : classe de qualité de service `QOS_CLASS_UTILITY` sous macOS (`pthread_set_qos_class_self_np`), `THREAD_PRIORITY_BELOW_NORMAL` sous Windows (`SetThreadPriority`), politesse du seul fil augmentée de 10 sous Linux (`os.setpriority` sur son identifiant natif). Sur un autre système, ou si l'appel échoue, la priorité n'est pas changée.

[Source] AL_REQTRACK_NFR_0030_a

[Exigence] SDD_REQTRACK_NFR_0040_a : Libellés

`i18n.MESSAGES` est un dictionnaire clé → gabarit `str.format`. `i18n.tr(key, **kwargs)` retourne le gabarit formaté ; une clé inconnue retourne la clé elle-même entre chevrons pour être repérable sans lever d'exception.

[Source] AL_REQTRACK_NFR_0040_a

[Exigence] SDD_REQTRACK_NFR_0050_a : Lecture de textes

`compat.read_text(path)` lit les octets, tente le décodage `utf-8-sig` puis `cp1252` et normalise les fins de ligne en `\n`. Les écritures utilisent `encoding="utf-8"` et `newline="\n"` ; `yaml.safe_dump` est appelé avec `allow_unicode=True` et `sort_keys=False`.

[Source] AL_REQTRACK_NFR_0050_a

[Exigence] SDD_REQTRACK_NFR_0060_a : Exceptions

`errors.py` définit `ReqtrackError` et ses sous-classes `ProjectError` (porte `key_path`), `RuleError` (porte `doc_type`, `rule`, `position`), `ExtractionError` (porte `path`), `MissingDependencyError`, `ReportError` et `ProtectedPathError` (porte `path`). L'orchestrateur convertit ces exceptions en objets `Issue` de sévérité `error`.

[Source] AL_REQTRACK_NFR_0060_a

[Exigence] SDD_REQTRACK_NFR_0070_a : Organisation des tests

Les tests sont dans `tests/unit`, `tests/integration`, `tests/validation` et `tests/acceptance`. Chaque fonction de test est nommée `test_<ID>_<description>` où `<ID>` est l'identifiant TU, TI, TV ou TA réalisé, du niveau de son répertoire, par exemple `test_TU_REQTRACK_0180_a_split_until_next_start`. `tests/conftest.py` fournit des fixtures générant à la volée des fichiers DOCX (python-docx), PDF (reportlab, dépendance de test) et Markdown dans un répertoire temporaire. La campagne est lancée niveau par niveau par `docs/run_campaign.py` (rapports JUnit, conversion par `reqtrack junit2md`, bilan V&V) ; le workflow `.github/workflows/portabilite.yml` exécute la suite sous Linux et Windows avec Python 3.12. Chaque poste écrit ensuite dans son journal le résumé de son rapport JUnit, sur une ligne `REQTRACK-JUNIT {…}` produite par `run_campaign.py --resume-junit` : compteurs, état de son volet de TA_REQTRACK_0008_a, essais en échec et propriétés mesurées. `run_campaign.py --portabilite <exécution>` lit ces résumés par `gh run view --log`, ou les calcule depuis un répertoire d'artefacts. Il reporte dans le rapport JUnit d'acceptation le verdict de chaque poste pour son propre volet : un poste dont un essai échoue rend son volet en échec, et, par volet, l'échec l'emporte sur la réussite, qui l'emporte sur la non-exécution. Chaque rapport de test reçoit comme version testée `reqtrack.__version__` (option `--version` de `junit2md`). La synthèse du RTA cite l'exécution, les compteurs de chaque poste et le pire événement de l'interface mesuré par TV_REQTRACK_0270_a. La notice d'utilisation `docs/notice/NOTICE_REQTRACK.md` cite ses captures sous la forme `![légende](captures/NN_nom.png)`. Ces captures sont produites par `docs/notice/make_screenshots.py`, qui pilote l'IHM sous Xvfb sur des copies de `examples/demo` et de `docs/` placées dans un répertoire temporaire. `docs/build_docx.py` convertit chaque image en figure centrée d'au plus 16 cm, suivie de sa légende en italique, et fait repartir chaque liste numérotée à 1. Les inspections TV_REQTRACK_0350_a et TA_REQTRACK_0011_a contrôlent les sections de la notice et la présence de chaque image citée.

[Source] AL_REQTRACK_NFR_0070_a

[Exigence] SDD_REQTRACK_NFR_0080_a : Journalisation

Le module `log.py` configure un journal `logging` nommé `reqtrack` : niveau `INFO` par défaut, `DEBUG` avec l'option `--verbose` de la CLI ou la préférence correspondante de l'IHM ; sortie dans `system.config_dir()/reqtrack.log` par un `RotatingFileHandler` (1 Mo, 3 fichiers). Chaque étape de l'orchestrateur, chaque document analysé (durée, nombre d'éléments, utilisation du cache) et chaque exception convertie en anomalie (avec trace) sont journalisés.

[Source] Dérivée

[Dérivée] Exigence introduite au niveau de la conception détaillée pour faciliter le diagnostic des anomalies d'analyse signalées par les utilisateurs (expressions régulières, documents mal formés) ; elle ne découle d'aucune exigence de la SDS, qui ne traite pas de l'exploitation du logiciel.

[Exigence] SDD_REQTRACK_NFR_0090_a : Garde d'écriture

Le module `guard.py` tient l'ensemble des chemins protégés (chemins résolus par `Path.resolve()`, comparés en minuscules sous Windows). `protect(paths)` ajoute des chemins, `protect_project(project)` remplace l'ensemble par les chemins de tous les documents déclarés (appelée par `load_project`, par l'orchestrateur avant l'analyse et par l'IHM à chaque modification des documents), `is_protected(path)` teste un chemin : il est aussi vrai pour un fichier existant déclaré comme document par un fichier projet (`*.rqtk.yaml`) du répertoire de la destination ou de ses deux parents (`neighbour_documents(path)`, lecture YAML sûre, projet illisible ignoré), même si ce projet n'est pas celui en cours, de sorte qu'une conversion `--force` sans `--project` ou un rapport ne puisse écraser le document d'un autre projet. `check_writable(path, overwrite=True)` lève `ProtectedPathError` si le chemin est protégé, ou s'il existe et que `overwrite` est faux. `open_output(path, mode, overwrite=True)`, `atomic_write_text(path, text, overwrite=True)`, `atomic_write_bytes(path, data, overwrite=True)` (fichier temporaire voisin contrôlé puis `os.replace`) et `compat.write_text` appellent `check_writable` avant toute ouverture en écriture ; c'est le seul moyen d'écriture utilisé par `project_io`, `cache`, `impact`, les rendus de rapport, `junit` (avec `overwrite` égal à l'option `--force`), les préférences et le journal. Les extracteurs ouvrent les documents par `open(path, "rb")` ou par les bibliothèques en lecture, sans sauvegarde.

[Source] AL_REQTRACK_NFR_0080_a

[Exigence] SDD_REQTRACK_NFR_0100_a : Module de thème

`gui/theme.py` est le seul module qui importe ttkbootstrap, par `compat.require`. `LIGHT_THEMES` liste les thèmes proposés (`bootstrap-light`, thème par défaut `DEFAULT_THEME`, `pulse-light`, `minty-light`, `sandstone-light`, `united-light`, `nord-light`, `solarized-light`) : thèmes clairs seulement, car les couleurs porteuses de sens des vues sont choisies pour un fond clair. `theme_names()` retourne `standard` suivi de ces thèmes, ou `standard` seul sans la bibliothèque. `apply_theme(root, name)` relève une fois le thème et le fond d'origine de Tk ; un nom inconnu donne `DEFAULT_THEME`, et toute exception (bibliothèque absente, erreur Tcl) donne le thème d'origine, avec un avertissement au journal. Il retourne le thème appliqué, gardé dans la fenêtre (`current_theme(root)`). Application d'un thème ttkbootstrap :
1. Chaque widget Tk ordinaire de la fenêtre est marqué `_tb_no_autostyle`, l'équivalent de l'option `autostyle=False` de ttkbootstrap. Sinon, à chaque changement de thème, ttkbootstrap repeindrait tous les widgets Tk et remplacerait leurs couleurs : message d'erreur rouge, fond des canevas, rendu des textes.
2. Le style `ttkbootstrap.Style`, unique par processus et rattaché à la racine par défaut de tkinter, est créé pendant que `tkinter._default_root` désigne la fenêtre. Un style rattaché à une autre fenêtre (détruite, ou précédente dans les essais) est remplacé ; sinon, `theme_use(name)` change le thème.
3. Les styles de base sont construits par un exemplaire éphémère de chaque classe ttkbootstrap (`Button`, `Checkbutton`, `Combobox`, `Entry`, `Frame`, `Label`, `Labelframe`, `Menubutton`, `Notebook`, `Radiobutton`, `Separator`, `Sizegrip`, `Spinbox`, `Treeview`, et `Panedwindow`, `Progressbar`, `Scale`, `Scrollbar` dans les deux orientations). Sans cela, les widgets `ttk` ordinaires garderaient le style de base du thème.
4. Le fond du thème est retourné.

`_set_background(root, fond)` ajoute `*Toplevel.background`, `*Frame.background`, `*Label.background` et `*Canvas.background` à la base d'options, pour les widgets à venir. Il parcourt ensuite les widgets existants : la fenêtre principale, quelle que soit sa classe (`Reqtrack`), et les widgets de ces classes dont le fond est encore le fond précédent, d'origine au premier appel, prennent le nouveau fond ; les couleurs explicites sont conservées. `App` applique au démarrage le thème des préférences (`Preferences.theme`, vide : `DEFAULT_THEME`) avant de construire ses widgets. Le menu Outils › « Thème de l'interface » est une liste de boutons radio liée à `theme_var`. `App.set_theme(name)` applique le thème sans reconstruire l'interface ni toucher au projet et au résultat. Il enregistre le thème dans les préférences, écrit `theme` seulement s'il est renseigné, et l'annonce dans la barre d'état.

[Source] AL_REQTRACK_NFR_0090_a, AL_REQTRACK_NFR_0020_a

### 3.2 Modèle

[Exigence] SDD_REQTRACK_FR_0010_a : Localisation et texte source

`Location(page: int|None, paragraph: int|None, line: int|None, style: str|None)` et sa méthode `label()` (ex. « p. 3, l. 12 »). `TextSource(text: str, offsets: list[int], locations: list[Location])` où `offsets` est la liste croissante des positions de début de segment ; `locate(pos)` retourne la localisation du segment contenant `pos` par `bisect_right(offsets, pos) - 1`. `TextBuilder.add(text, location)` ajoute un segment suivi d'un saut de ligne et `build()` produit le `TextSource`. Le `TextSource` porte aussi `tables: list[RichTable]`, `images: list[ImageRef]` (images hors tableaux) et `image_data: dict[str, bytes]` (contenu par empreinte SHA-256), alimentés par `TextBuilder.add_table`, `add_image` et `add_image_data` (SDD_REQTRACK_FR_0680_a) ; `TextBuilder.mark()` et `text_from(marque)` rendent le texte ajouté depuis une marque.

[Source] AL_REQTRACK_FR_0010_a, AL_REQTRACK_FR_0030_a

[Exigence] SDD_REQTRACK_FR_0020_a : Classes des règles et des types

`RegexSpec(pattern: str, flags: list[str] = ["MULTILINE"])` avec `compile()` combinant les drapeaux `re`. `ElementRule(start: RegexSpec, end: RegexSpec|None, stop_at_heading: bool = False)`. `ReferenceRule(name, pattern: RegexSpec, item_pattern: str|None, kind: str = "couvre")`. `AttributeRule(name, pattern: RegexSpec, multiple: bool = False, split: str|None)`. `DocType(name, role: "exigence"|"test"|"résultat", extractor: str|None, extractor_options: dict, ignore_lines: list[RegexSpec], scope_start, scope_end: RegexSpec|None, element: ElementRule, references: list[ReferenceRule], attributes: list[AttributeRule], revision: RegexSpec|None, verdict_attribute: str|None, verdict_map: dict[str, str], date_attribute: str|None, derived: DerivedRule|None, structure: StructureRule|None, params: dict[str, TypeParam])` avec `DerivedRule(marker: RegexSpec, justification_attribute: str)` et `TypeParam(name, description = "", default: str|None = None)` (paramètre obligatoire si `default` vaut `None`). Chaque classe possède `to_dict()` et `from_dict()`.

[Source] AL_REQTRACK_FR_0010_a

[Exigence] SDD_REQTRACK_FR_0030_a : Classe Projet

`DocumentRef(alias, path, type, description="", modifies="", params: dict[str, str])` (`modifies` : alias du document modifié, voir SDD_REQTRACK_FR_0550_a ; `params` : valeurs des paramètres de son type), `Link(downstream, upstream, kind)`, `CheckSpec(kind, severity, documents: list[str], params: dict, name, use = "")` (`use` : nom d'une vérification générique ; `kind` et `severity` peuvent alors être vides), `Project(schema_version, name, version, description, base_dir: Path, settings: dict, plugins: list[str], libraries: list[str], doc_types: dict[str, DocType], documents: list[DocumentRef], links: list[Link], checks: list[CheckSpec], reports: list[dict])`. Méthodes : `document(alias)`, `upstream_links(alias)`, `downstream_links(alias)`, `resolve_path(doc)`. Attributs non enregistrés : `loaded_libraries` (bibliothèques chargées, `None` pour une bibliothèque en erreur) et `library_errors` (indice → message).

[Source] AL_REQTRACK_FR_0010_a

[Exigence] SDD_REQTRACK_FR_0040_a : Classe Élément

`Reference(raw: str, target: str, rule: str, kind: str, status: "resolved"|"unknown"|"obsolete"|None, resolved_doc: str|None, current: str|None)`. `Element(doc, id, title, text, location, start, end, references: list[Reference], attributes: dict[str, list[str]], derivation: Derivation|None, derived_marker: bool)` où `Derivation` est l'énumération TRACED, DERIVED_JUSTIFIED, DERIVED_UNJUSTIFIED, DERIVED_UNDECLARED, INCONSISTENT (`None` pour un document sans amont) ; `derived_marker` est calculé à la capture (`marker.search(bloc)`) ; propriété `key = (doc, id)` ; méthode `attr(name, default="")` retournant la première valeur ; surcouche `overlay` des documents modificateurs et méthodes `values(name)`, `all_attributes()` (SDD_REQTRACK_FR_0550_a) ; contenu riche `tables: list[RichTable]` et `images: list[ImageRef]`, positions relatives au début de l'élément (SDD_REQTRACK_FR_0690_a), écrits par `to_dict` seulement s'ils ne sont pas vides.

[Source] AL_REQTRACK_FR_0010_a

### 3.3 Persistance

[Exigence] SDD_REQTRACK_FR_0050_a : Chargement du projet

`load_project(path) -> Project` lit le fichier par `yaml.safe_load`, applique `migrate(data)` selon `schema_version` (version courante 1), construit les objets par `from_dict` en mémorisant le chemin de clé courant (ex. `doc_types.SRS.references[0].pattern`) pour lever `ProjectError(key_path, message)` en cas de valeur manquante ou mal typée, puis charge les extensions déclarées.

[Source] AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a

[Exigence] SDD_REQTRACK_FR_0060_a : Enregistrement du projet

`save_project(project, path)` produit le dictionnaire par `to_dict`, remplace chaque chemin de document situé sous `path.parent` par son chemin relatif en séparateurs `/`, écrit le YAML par `safe_dump(allow_unicode=True, sort_keys=False)` dans un fichier temporaire puis le renomme atomiquement (`os.replace`).

[Source] AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a

[Exigence] SDD_REQTRACK_FR_0070_a : Validation du projet

`validate_project(project) -> list[ValidationIssue(key_path, message, severity)]` contrôle : alias uniques et non vides, types référencés existants, extrémités des liens existantes, nature de lien parmi `couvre`, `vérifie`, `résultat`, compilation de chaque `RegexSpec` (message incluant `re.error.pos`), présence du groupe `id` dans `element.start`, de `ref` ou `refs` dans chaque règle de référence, de `value` dans chaque règle d'attribut, de `base` et `rev` dans `revision`, type de vérification connu du registre.

[Source] AL_REQTRACK_FR_0020_a

[Exigence] SDD_REQTRACK_FR_0080_a : Bibliothèque de types

`export_doc_types(types: dict[str, DocType], path)` écrit `{schema_version, doc_types}` ; `library.export_library(path, types, checks, name, version, description)` écrit une bibliothèque complète (voir SDD_REQTRACK_FR_0640_a), les vérifications du projet y devenant génériques (documents retirés) ; `import_doc_types(path) -> dict[str, DocType]` relit ce fichier ; à l'import dans un projet, un type de même nom est renommé avec un suffixe numérique sauf demande explicite de remplacement.

[Source] AL_REQTRACK_FR_0020_a

[Exigence] SDD_REQTRACK_FR_0090_a : Préférences utilisateur

`Preferences` (dataclass : `recent_projects` limité à 10 entrées, `geometry`, `last_dir`) est lue par `load_preferences()` et écrite par `save_preferences()` dans `system.config_dir()/settings.yaml` ; un fichier absent ou invalide donne les valeurs par défaut.

[Source] AL_REQTRACK_FR_0020_a

[Exigence] SDD_REQTRACK_FR_0100_a : Schéma du fichier projet

Le fichier projet respecte le schéma suivant (extrait) : `schema_version: 1` ; `project: {name, version, description}` ; `settings: {propagate_status: bool, cache_dir: ".reqtrack_cache", fail_on: "error", report_template: chemin}` (`report_template` facultatif, relatif au projet) ; `plugins: [module]` ; `libraries: [chemin]` ; `doc_types: {NOM: {params: {nom: {description, default}}, role, extractor, extractor_options: {revisions, heading_styles, images, …}, ignore_lines: [{pattern, flags}], scope_start, scope_end, element: {start: {pattern, flags}, end, stop_at_heading}, references: [{name, pattern, flags, item_pattern, kind}], attributes: [{name, pattern, flags, multiple, split}], revision, verdict_attribute, verdict_map, date_attribute, derived: {marker, justification_attribute}}}` ; `documents: [{alias, path, type, modifies, description, params}]` ; `links: [{downstream, upstream, kind}]` ; `checks: [{name, kind | use, severity, documents, params, enabled}]` (`enabled` vrai par défaut, écrit seulement s'il est faux) ; `reports: [ReportSpec]` (rapport à sections, ou rapport conçu avec `page` et `body`, voir SDD_REQTRACK_FR_0790_a) ; `conformity: {file, documents: [alias], attribute: conformite, levels: [C, PC, NC, N/A], not_applicable: N/A}` (facultatif, écrit seulement s'il est déclaré). Une expression peut être écrite sous forme abrégée (chaîne seule) équivalente à `{pattern: chaîne, flags: [MULTILINE]}`.

[Source] AL_REQTRACK_FR_0210_a

[Exigence] SDD_REQTRACK_FR_0630_a : Paramètres d'un type et instanciation

Un paramètre est cité dans n'importe quel texte d'un type sous la forme `{{nom}}` (`library.PARAM_RE = \{\{\s*([A-Za-z_]\w*)\s*\}\}`). `type_placeholders(dt) -> set[str]` relève les noms cités dans `dt.to_dict()`, récursivement. `instantiate(dt, values, path) -> DocType` :
1. complète `values` par les valeurs par défaut des paramètres déclarés ;
2. lève `ProjectError` pour un paramètre inconnu (`path.params.<nom>`), un paramètre obligatoire sans valeur (même chemin) ou un paramètre cité mais non déclaré ;
3. remplace chaque citation dans toutes les chaînes de `dt.to_dict()`, clés comprises ;
4. reconstruit le type par `DocType.from_dict` : le type obtenu est concret, sans paramètres.

La valeur est insérée telle quelle : c'est un fragment d'expression régulière, écrit comme tel par l'utilisateur. Les groupes nommés (`id`, `title`, `refs`…) sont écrits dans le type. Un type sans paramètre est rendu tel quel.

[Source] AL_REQTRACK_FR_0280_a

[Exigence] SDD_REQTRACK_FR_0640_a : Chargement des bibliothèques et résolution des noms

`Library(name, version, description, path: Path|None, doc_types: dict[str, DocType], checks: dict[str, GenericCheck], standard: bool)` ; `GenericCheck(name, kind, severity = "error", params: dict, description)`. Une bibliothèque est un fichier YAML `{schema_version, library: {name, version, description}, doc_types, checks: {NOM: {description, kind, severity, params}}}` ; un fichier d'exportation de types (`{schema_version, doc_types}`) est aussi une bibliothèque.

`load_library(path)` lève `ProjectError` avec le chemin de clé du défaut. `load_libraries(project)` charge `project.libraries`, chemins relatifs au répertoire du projet, dans `project.loaded_libraries` ; une erreur est rangée dans `project.library_errors` sans interrompre le chargement du projet. `project_io.load_project` l'appelle, de même que l'IHM après une modification de la liste.

Résolution : `available_types(project)` et `available_checks(project)` rendent `{nom: Entry(objet, library)}` (`library` vaut `None` pour le projet) en parcourant le projet, les bibliothèques chargées dans l'ordre de déclaration, puis `standard_library()` ; le premier nom trouvé l'emporte. `masked(project)` liste les noms d'une bibliothèque masqués par une bibliothèque précédente. `document_type(project, doc)` instancie le type du document avec `doc.params` (chemin `documents[i]`). `document_types(project) -> dict[alias, DocType]` ignore les documents en erreur. Ces types concrets remplacent `project.doc_types[doc.type]` dans l'orchestrateur, le cache (dont la clé hache le type concret : un changement de bibliothèque ou de paramètre invalide la capture), le graphe, la conversion JUnit, la vue d'ensemble et l'IHM.

Validation (`project_io.validate_project`) :

| Défaut | Chemin de clé | Sévérité |
|---|---|---|
| Bibliothèque absente ou invalide, règle invalide d'un de ses types | `libraries[i]` | erreur |
| Nom déjà fourni par une bibliothèque précédente | `libraries[i]` | avertissement |
| Type inconnu | `documents[i].type` | erreur |
| Paramètre inconnu ou obligatoire sans valeur | `documents[i].params.<nom>` | erreur |
| Règle invalide du type générique instancié | `documents[i].type` | erreur |
| Paramètre cité mais non déclaré | `doc_types.<nom>.params` | erreur |

`export_library(path, types, checks, name, version, description)` écrit la bibliothèque par la garde d'écriture.

[Source] AL_REQTRACK_FR_0280_a, AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a

[Exigence] SDD_REQTRACK_FR_0650_a : Bibliothèque standard

`core.stdlib.STANDARD_LIBRARY` est une chaîne YAML embarquée dans le code, sans fichier de données à empaqueter ; `standard_library()` la lit une fois. Elle fournit :

| Type | Rôle | Paramètres (défaut) |
|---|---|---|
| `EXIGENCE_BALISEE` | exigence | `balise` (Exigence), `identifiant`, `source` (jeton d'identifiant), `fin` (titre Markdown suivant) |
| `PLAN_TEST_BALISE` | test | `balise` (Test), `identifiant`, `source`, `fin` |
| `RAPPORT_TEST_BALISE` | résultat | `balise` (Test), `identifiant`, `fin`, `balise_resultat` (`R[eé]sultat(?:\s*[Gg]lobal)?`), `succes` (`PASS\|OK`), `echec` (`FAIL\|KO`), `non_execute` (NE), `non_applicable` (NA) |
| `RESULTATS_JUNIT` | résultat | `reference` (motif de l'identifiant du cas cité par une propriété) |

`EXIGENCE_BALISEE` capture `[Source]` (nature couvre), les attributs `justification` et `derivee`, la révision `_x` et le marqueur de dérivée `[Source] Dérivée`. `PLAN_TEST_BALISE` capture `[Source]` (nature vérifie) et `[Méthode]`, découpée. `RAPPORT_TEST_BALISE` capture le verdict, ligne `[<balise_resultat>] réponse` (toute la réponse, plusieurs mots possibles : `^\[{{balise_resultat}}\]\s*(?P<value>.+?)\s*$`), et `[Justification]` ; sa table des verdicts est `{"{{succes}}": PASSED, "{{echec}}": FAILED, "{{non_execute}}": NOT_RUN, "{{non_applicable}}": NOT_APPLICABLE}`, les paramètres étant substitués dans les clés : chaque document de rapport choisit ainsi ses réponses admises (par exemple `succes: Conforme|C`, `echec: Non conforme|NC`) dans ses paramètres, sans copier le type. `RESULTATS_JUNIT` lit les cas d'un rapport JUnit XML (extracteur `junit`).

Vérifications : `SOURCE_OBLIGATOIRE`, `DERIVEES_JUSTIFIEES`, `DERIVEES_COHERENTES`, `JUSTIFICATION_PRESENTE`, `JUSTIFICATION_IADT`, `METHODE_IADT`, `METHODE_DANS_JUSTIFICATION`, `VERDICT_RECONNU` (`verdict_known`), `VERDICT_PASS_FAIL` (conservée pour les projets existants), `JUSTIFICATION_ECHEC` (`attribute_required` avec `when_verdict: [FAILED]` : justification exigée pour toute réponse qui vaut échec), `CONFORMITE_VALEURS`. Le projet `docs/reqtrack_docs.rqtk.yaml` n'utilise que ces types et ces vérifications.

[Source] AL_REQTRACK_FR_0280_a

[Exigence] SDD_REQTRACK_FR_0850_a : Vues filtrées : modèle et validation

`ViewCondition(document, attribute, pattern)` (`label()` : `DOC.attribut ~ expression`) et `ViewSpec(name, conditions: list[ViewCondition], description="", include_missing=False)`, dans `core.model`, avec `to_dict/from_dict` ; `Project.views: list[ViewSpec]` et `Project.view(name)`. `project_io` lit la clé `views` et ne l'écrit que si le projet a des vues ; `description` et `include_missing` ne sont écrits que s'ils diffèrent de leur valeur par défaut. `view_issues(project, views=None)` contrôle chaque vue et rend des avertissements (`ValidationIssue`, chemin `views[i]…`) : nom vide ou en double, aucune condition, document inconnu ou modificateur, attribut vide ou déclaré ni par le type du document ni par le type de ses documents modificateurs, expression invalide. `validate_project` les ajoute à ses anomalies : une vue invalide ne bloque pas l'analyse.

[Source] AL_REQTRACK_FR_0210_a, AL_REQTRACK_FR_0320_a

### 3.4 Extracteurs

[Exigence] SDD_REQTRACK_FR_0110_a : Registre d'extracteurs

`extractors.register_extractor(name, extensions: list[str], func)` ; `extractors.get_extractor(path, name=None)` retourne la fonction par nom ou par extension en minuscules, ou lève `ExtractionError` ; `extractors.extract(path, options) -> TextSource` vérifie l'existence du fichier puis appelle l'extracteur. Les extracteurs fournis s'enregistrent à l'import du paquet : `docx` (`.docx`), `pdf` (`.pdf`), `text` (`.md`, `.markdown`, `.txt`, `.rst`, `.csv`), `junit` (`.xml`).

[Source] AL_REQTRACK_FR_0030_a

[Exigence] SDD_REQTRACK_FR_0120_a : Extracteur DOCX

Parcourt les enfants de `document.element.body` : pour `w:p`, ajoute le texte du paragraphe ; pour `w:tbl`, ajoute chaque cellule de chaque ligne (cellules fusionnées dédoublonnées), récursivement pour les tableaux imbriqués. Les paragraphes sont numérotés à partir de 1 ; la localisation porte `paragraph` et `style`. Options : `style_prefix` (préfixe `[[Style]] `), `headers_footers` (sections ajoutées en début et fin avec style `En-tête`/`Pied de page`). Les paragraphes vides sont conservés comme lignes vides. Les lignes d'un tableau sont lues sur le XML (`w:tr`, `w:tc`) : une cellule de continuation d'une fusion verticale n'est pas relue, une cellule fusionnée horizontalement ne l'est qu'une fois (SDD_REQTRACK_FR_0680_a).

[Source] AL_REQTRACK_FR_0040_a

[Exigence] SDD_REQTRACK_FR_0570_a : Texte des paragraphes DOCX et révisions

`paragraph_text(p, version) -> (texte, révisions)` parcourt les descendants du paragraphe dans l'ordre du document.
- Dans un `w:r`, `w:t` donne son texte, `w:tab` et `w:ptab` une tabulation, `w:br` et `w:cr` un saut de ligne, `w:noBreakHyphen` un trait d'union.
- Liens, balises intelligentes, contrôles de contenu en ligne et champs simples sont parcourus.
- `w:ins` et `w:moveTo` sont restitués dans la version `final`.
- `w:del` et `w:moveFrom` sont restitués dans la version `original` (`w:delText` y est lu comme `w:t`).

Chaque révision rencontrée produit `Revision(kind: insertion|suppression|déplacement, author, date, start, end)`, avec des positions relatives au paragraphe. Une révision exclue de la version analysée a une étendue nulle à sa position.

Option d'extraction DOCX du type de document (`extractor_options.revisions`) : `final` (défaut) ou `original` ; toute autre valeur est refusée par la validation des règles (`rule_errors`, règle `extractor_options.revisions`).

Sans révision, le texte est identique à `Paragraph.text` de python-docx, sauf le contenu des contrôles de contenu en ligne, des balises intelligentes et des champs simples, que python-docx omet et que l'outil restitue. Limite : une marque de paragraphe supprimée ne fusionne pas les paragraphes.

[Source] AL_REQTRACK_FR_0250_a

[Exigence] SDD_REQTRACK_FR_0580_a : Titres fournis par les extracteurs

`Heading(offset, level, number, title)` est une position dans le texte analysé. `TextBuilder.add(text, location, revisions=(), heading=None)` convertit les positions relatives en positions absolues. `TextSource.revisions` et `TextSource.headings` sont ordonnés par position.

Les fonctions partagées par les extracteurs (`split_number`, `markdown_headings`) sont dans `core/model.py`, seul module du cœur que les extracteurs importent.

L'extracteur DOCX déclare titre un paragraphe non vide du corps (jamais un en-tête ni un pied de page) :
- dont le nom de style correspond à l'option d'extraction `heading_styles`, sans distinction de casse (défaut `^(?:Heading|Titre)\s*(?P<level>\d)$`) : niveau du groupe `level`, à défaut niveau hiérarchique + 1, à défaut 1 ;
- ou qui porte un niveau hiérarchique `w:outlineLvl` inférieur à 9 (niveau + 1), lu sur le paragraphe, sinon sur son style et ses styles de base.

Le style d'un paragraphe (nom, niveau hiérarchique et numérotation hérités) est résolu une seule fois par identifiant `w:pStyle`, absence comprise, puis réutilisé. python-docx parcourt tous les styles du document à chaque résolution du style par défaut. Sans cette mise en mémoire, ce coût proportionnel au nombre de paragraphes retenait le verrou global de l'interpréteur jusqu'à 250 ms sur le jeu volumineux (réactivité de l'interface, SDD_REQTRACK_FR_0430_a).

Le numéro d'un titre DOCX est celui de sa numérotation automatique Word, sinon le numéro en tête de son texte :
- numérotation `w:numPr` du paragraphe ou de son style ;
- listes à plusieurs niveaux de `numbering.xml` : formats décimal, décimal sur deux chiffres, lettres et chiffres romains, valeur de départ et gabarit `%1.%2` ;
- compteurs des niveaux inférieurs remis à zéro.

Avec `style_prefix`, le titre et les révisions sont décalés de la longueur du préfixe.

L'extracteur Markdown et texte fournit les lignes `#` hors blocs de code délimités par ```` ``` ```` ou `~~~`, pour les fichiers `.md` et `.markdown` ; l'option `markdown_headings` force ou supprime ce choix.

L'extracteur PDF lit les signets : pypdf s'il est installé, sinon pdfminer, fourni avec pdfplumber ; l'option `bookmarks` (vraie par défaut) les désactive. Chaque signet est rattaché à la première ligne de sa page qui contient son intitulé, en suivant l'ordre des signets de la page, à défaut à la première ligne de la page. Un plan illisible est journalisé et ignoré : le texte reste analysé.

[Source] AL_REQTRACK_FR_0260_a

[Exigence] SDD_REQTRACK_FR_0680_a : Tableaux et images DOCX

Classes figées de `core/model.py` :
- `ImageRef(offset, sha256, content_type, width, height, alt = "", name = "")` : position dans le texte, empreinte SHA-256 du contenu, type MIME, dimensions en pixels à 96 ppp, texte de remplacement, nom ; propriétés `extension` (d'après le type MIME, à défaut le nom) et `displayable` (PNG, JPEG, GIF, BMP, TIFF) ;
- `TableCell(text, colspan = 1, rowspan = 1, images: tuple[ImageRef] = ())` : positions des images relatives au texte de la cellule ;
- `RichTable(start, end, rows: tuple[tuple[TableCell]], row_spans: tuple[tuple[int, int]], header_rows = 0)` : étendue du tableau et de chaque ligne dans le texte, nombre de lignes d'en-tête en tête du tableau ; une cellule de continuation d'une fusion verticale est omise de sa ligne, comme en HTML.

Chaque classe a `to_dict()` et `from_dict()`, avec des positions décalables (`shifted`).

`paragraph_text(p, version, images=None)` relève, dans `images`, la position et le nœud de chaque image rencontrée dans la version analysée : `w:drawing`, `w:pict` et `w:object` d'un `w:r`, `mc:AlternateContent` lu par sa branche `mc:Choice`, à défaut `mc:Fallback`. Une image d'une révision exclue de la version analysée n'est pas relevée. Le texte rendu est inchangé.

`_Walker` résout chaque image :
- identifiant de relation `a:blip/@r:embed` (DrawingML) ou `v:imagedata/@r:id` (VML), partie `par.part.related_parts[rId]` (`blob`, `content_type`, nom de la partie) ; une image liée, absente ou illisible est ignorée ;
- dimensions : `wp:extent` en EMU divisées par 9 525, ou largeur et hauteur du style VML en points × 96 / 72 ;
- texte de remplacement : `wp:docPr@descr`, à défaut `@title`, ou `v:shape@alt` ; nom : `wp:docPr@name`, à défaut le nom de la partie.

Le contenu est rangé une fois par empreinte dans `image_data`.

`_Walker.table` enregistre un `RichTable` pour chaque tableau de premier niveau :
- `colspan` = `w:gridSpan` ; une cellule `w:vMerge` de continuation augmente le `rowspan` de la cellule qui l'ouvre (même colonne de grille, lignes précédentes) ;
- lignes d'en-tête : lignes initiales marquées `w:trPr/w:tblHeader` ;
- texte d'une cellule : texte ajouté par ses paragraphes, sans le saut de ligne final ; un tableau imbriqué reste du texte de sa cellule ;
- les images d'une cellule, tableaux imbriqués compris, sont rattachées à la cellule ; les autres images vont dans `TextSource.images`.

Option d'extraction `images` (vraie par défaut) : fausse, aucune image n'est relevée. Tableaux et images ne changent ni le texte extrait, ni les positions, ni les titres.

[Source] AL_REQTRACK_FR_0040_a, AL_REQTRACK_FR_0030_a

[Exigence] SDD_REQTRACK_FR_0130_a : Extracteur PDF

Avec pdfplumber : `page.extract_text()` pour chaque page, puis `page.close()` qui libère les objets de la page (sans quoi les objets de toutes les pages restent vivants et allongent les passes du ramasse-miettes, qui suspendent l'IHM pendant l'analyse d'un document volumineux) ; avec pypdf : `page.extract_text()`. Chaque ligne de page est un segment de localisation `(page, line)`. L'option `engine` force le moteur. Une page sans texte produit une ligne vide et un avertissement dans `TextSource.warnings`.

[Source] AL_REQTRACK_FR_0040_a

[Exigence] SDD_REQTRACK_FR_0140_a : Extracteur texte

Lit le fichier par `compat.read_text` et ajoute chaque ligne comme segment de localisation `line` (à partir de 1), sans autre transformation.

[Source] AL_REQTRACK_FR_0040_a

[Exigence] SDD_REQTRACK_FR_0150_a : Extracteur JUnit

Analyse le XML par `xml.etree.ElementTree` (racine `testsuites` ou `testsuite`). Pour chaque `testcase`, produit les lignes : `[testsuite] <nom>`, `[testcase] <classname>::<name>`, `[verdict] passed|failed|error|skipped`, `[time] <secondes>`, `[message] <message>` si présent, puis `[property] <nom> = <valeur>` pour chaque propriété, suivies d'une ligne vide. La localisation `line` est le rang du cas de test.

[Source] AL_REQTRACK_FR_0040_a

### 3.5 Capture

[Exigence] SDD_REQTRACK_FR_0160_a : Compilation des règles

`compile_doc_type(dt) -> CompiledDocType` compile chaque `RegexSpec` ; une `re.error` est convertie en `RuleError(doc_type, rule, position, message)`. Les groupes requis sont vérifiés via `pattern.groupindex`. Le résultat est mémorisé par l'identité et l'empreinte du type.

[Source] AL_REQTRACK_FR_0050_a

[Exigence] SDD_REQTRACK_FR_0170_a : Prétraitement

`preprocess(source, compiled) -> TextSource` : supprime chaque segment dont une ligne correspond entièrement (`fullmatch` après `strip`) à une expression de `ignore_lines` en reconstruisant `offsets` ; puis, si `scope_start` est défini, ne conserve que le texte suivant la fin de sa première correspondance, et si `scope_end` est défini, que le texte précédant le début de sa première correspondance suivante. Les décalages de localisation sont recalculés pour que `locate` reste exact.

[Source] AL_REQTRACK_FR_0050_a

[Exigence] SDD_REQTRACK_FR_0180_a : Découpage

`split_elements(text, compiled)` : `starts = list(start.finditer(text))` ; pour l'élément i, `debut = starts[i].start()`, `limite = starts[i+1].start()` ou `len(text)` ; si `end` est défini, la fin est la fin de la première correspondance de `end` dans `text[starts[i].end():limite]`, sinon `limite`. Le bloc est `text[debut:fin].rstrip()`. `id` et `title` (vide si absent) sont pris dans les groupes de `starts[i]`, `strip()` appliqué. Avec `stop_at_heading`, `limite` est d'abord ramenée au premier titre du texte prétraité dont la position suit la fin de la ligne de début (SDD_REQTRACK_FR_0690_a).

[Source] AL_REQTRACK_FR_0050_a

[Exigence] SDD_REQTRACK_FR_0190_a : Extraction des références

Pour chaque `ReferenceRule`, pour chaque correspondance dans le bloc : si le groupe `ref` existe et n'est pas vide, une référence ; si le groupe `refs` existe, découpage par `re.findall(item_pattern, valeur)` si `item_pattern` est défini, sinon par `re.split(r"[,;\s]+", valeur)` en ignorant les chaînes vides. Les identifiants sont dédoublonnés en conservant l'ordre ; chaque `Reference` porte `raw`, `target`, `rule = name`, `kind`.

[Source] AL_REQTRACK_FR_0050_a

[Exigence] SDD_REQTRACK_FR_0200_a : Extraction des attributs

Pour chaque `AttributeRule`, les valeurs du groupe `value` (`strip()`) de toutes les correspondances sont collectées ; si `multiple` est faux seule la première est conservée ; si `split` est défini chaque valeur est découpée par `re.split(split, valeur)`. Le résultat est une liste de chaînes non vides sous la clé `name`.

[Source] AL_REQTRACK_FR_0050_a

[Exigence] SDD_REQTRACK_FR_0210_a : Cache de capture

`CaptureCache(dir)`. `key(path, doc_type) = sha1(str(path.resolve()) + size + mtime_ns + yaml.safe_dump(doc_type.to_dict()))`. `get(doc_alias, key)` lit `dir/<alias>.yaml` et retourne les éléments si la clé stockée est égale, sinon `None` ; `put(doc_alias, key, elements)` écrit `{schema_version, key, elements}`. Un fichier de cache illisible est ignoré et réécrit.

[Source] AL_REQTRACK_FR_0060_a

[Exigence] SDD_REQTRACK_FR_0590_a : Sections et révisions des éléments

`DocType.structure` (facultatif) : `StructureRule(heading: RegexSpec|None, max_level: int = 6, numbering: RegexSpec|None = None, level_separators: str = ".")`, `max_level` de 1 à 9, `level_separators` non vide. YAML : clés `heading`, `max_level`, `numbering` et `level_separators`, écrites seulement si elles diffèrent du défaut. Le motif de nom de style est l'option d'extraction DOCX `heading_styles` (SDD_REQTRACK_FR_0580_a).

`structure.document_headings(source, doc_type)` choisit les titres :
1. l'expression `heading` du type s'il y en a une, avec au moins un groupe `title` ou `number` (contrôlé par `rule_errors`) ; un titre sans groupe `number` renseigné reçoit le numéro que l'expression de numérotation trouve dans son intitulé (à défaut de groupe `title`, dans le texte reconnu) ; niveau du groupe `level`, sinon longueur du groupe `hashes`, sinon profondeur du numéro, sinon 1 ;
2. sinon, les titres fournis par l'extracteur ; avec une expression `numbering`, le texte de chaque titre (« numéro intitulé ») est découpé de nouveau par elle, et un titre qu'elle ne reconnaît pas est gardé tel quel ; le niveau donné par l'extracteur est conservé.

L'expression de numérotation (`numbering`) a un groupe `number` (contrôlé par `rule_errors`) et un groupe `title` facultatif ; sans groupe `title`, l'intitulé est le texte qui suit la correspondance. À défaut, la numérotation est `split_number` : nombres séparés par des points, point final facultatif. La profondeur d'un numéro (`number_depth(number, separators)`) est le nombre de ses parties non vides, découpées par chacun des caractères de `level_separators` : « II-3 » est de profondeur 2 avec « .- ».

Les titres de niveau supérieur à `max_level` sont ignorés. Le prétraitement recale titres et révisions sur le texte conservé, après retrait des lignes ignorées et restriction à la zone d'analyse ; un titre antérieur à la zone est ramené en tête.

`SectionIndex(headings)` calcule une fois, pour chaque titre, le chemin des titres englobants (pile des niveaux) et celui de son parent. `at(pos, line_end)` cherche par dichotomie le dernier titre commençant avant la fin de la première ligne de l'élément. Si ce titre est porté par cette ligne, l'élément est lui-même un titre et appartient à la section parente. `Element.section` vaut « numéro intitulé » de chaque niveau, joints par « › ».

`RevisionIndex(revisions).within(start, end)` renvoie les révisions dont l'étendue rencontre celle de l'élément ; une révision d'étendue nulle compte si elle est située dans l'étendue. `Element.revisions` en donne le nombre, `Element.revision_authors` les auteurs triés sans distinction de casse.

Le cache conserve :
- `section`, `revisions` et `revision_authors`, lorsqu'ils ne sont pas vides ;
- les informations du document (`document_info` : nombre de révisions et auteurs).

La clé du cache comprend la définition du type, options d'extraction comprises, et la version de l'outil.

L'orchestrateur ajoute l'anomalie d'information `doc_revisions` (nombre, auteurs, version analysée) à chaque document révisé.

[Source] AL_REQTRACK_FR_0250_a, AL_REQTRACK_FR_0260_a

[Exigence] SDD_REQTRACK_FR_0690_a : Contenu riche des éléments et fin au titre suivant

`ElementRule.stop_at_heading` (YAML `element.stop_at_heading`, écrit seulement s'il est vrai) : `split_elements(text, compiled, headings)` arrête un élément au premier titre de `headings` situé après la fin de sa ligne de début et avant le début suivant ; la règle de fin est ensuite cherchée jusqu'à cette limite, la plus proche l'emportant. Les types `EXIGENCE_BALISEE`, `PLAN_TEST_BALISE` et `RAPPORT_TEST_BALISE` de la bibliothèque standard l'activent.

`_remap` recale aussi tableaux (début, fin, étendue des lignes) et images, pour le retrait des lignes ignorées comme pour la zone d'analyse ; un tableau ou une image hors de la zone est retiré.

`capture_document(source, alias, doc_type) -> Capture(elements, headings, image_data)` rend les éléments, les titres du texte prétraité et le contenu des images ; `capture()` en rend les seuls éléments. Chaque bloc garde l'étendue de son élément avant le retrait des blancs finaux, `[debut, fin brute)`. Un élément reçoit :
- les tableaux qui rencontrent cette étendue ; un tableau qui la dépasse ne garde que ses lignes d'en-tête et les lignes qui la rencontrent, et son étendue est ramenée à celle de l'élément ;
- les images hors tableaux situées dans cette étendue.

Positions relatives au début de l'élément.

[Source] AL_REQTRACK_FR_0050_a

[Exigence] SDD_REQTRACK_FR_0700_a : Titres et images dans le cache et le résultat

`CaptureCache.put(alias, key, elements, info, headings=(), image_data={})` :
- ajoute à `document_info` la liste `headings` (`offset`, `level`, `number`, `title`) ;
- écrit chaque image absente de `<cache>/images/` sous le nom `<sha256><extension>`, par la garde (écriture atomique).

`load` ne réutilise pas une entrée dont une image manque. `CaptureCache.image_dir` est ce répertoire.

`core/richtext.py` : `ImageStore(memory: dict[str, bytes], directory: Path|None)`, en lecture seule. `get(sha256)` cherche en mémoire, puis dans le répertoire (fichier `<sha256>.*`) ; `data(ref)` rend le contenu d'une `ImageRef`.

L'orchestrateur ajoute à `AnalysisResult` :
- `doc_headings: Mapping[alias, tuple[Heading]]`, titres du texte prétraité, dans les positions des éléments ;
- `images: ImageStore`, contenu des documents relus et répertoire du cache.

`impact.element_record` calcule `text_hash` sur le texte suivi des empreintes des images de l'élément, s'il en a : un élément sans image garde son condensat.

[Source] AL_REQTRACK_FR_0060_a, AL_REQTRACK_FR_0220_a, AL_REQTRACK_FR_0100_a

### 3.6 Graphe, vérifications, V&V, impact

[Exigence] SDD_REQTRACK_FR_0220_a : Index et graphe des documents

`TraceGraph(project, elements_by_doc)` : `index[doc][id] -> Element` (premier rencontré en cas de doublon), `duplicates[doc] -> list[id]`, `upstreams[doc] -> list[Link]`. `find_cycles()` par parcours en profondeur à trois couleurs ; retourne chaque cycle sous forme de liste d'alias.

[Source] AL_REQTRACK_FR_0070_a

[Exigence] SDD_REQTRACK_FR_0230_a : Résolution des références

Pour chaque élément aval, chaque référence de nature `k` est recherchée dans l'index des documents amont des liens de nature `k` du document. Trouvée : `status = resolved`, arête `(élément aval, élément amont, k)`. Sinon, si le type amont a un motif `revision` et que `base(référence)` correspond à la base d'un identifiant amont : `status = obsolete`, `current` = identifiant courant, et l'arête est créée. Sinon `status = unknown`. Une référence dont la nature ne correspond à aucun lien amont du document reçoit `status = unlinked` et n'est pas signalée. Les arêtes sont stockées dans `down_edges[key]` et `up_edges[key]`.

[Source] AL_REQTRACK_FR_0070_a

[Exigence] SDD_REQTRACK_FR_0240_a : Couverture

`coverage(link) -> LinkCoverage(link, total, covered, uncovered: list[Element], ratio)` : `covered` = éléments amont ayant au moins une arête entrante issue du document aval du lien avec la nature du lien ; `ratio = covered / total` (1.0 si `total = 0`). `link_groups(links) -> list[list[Link]]` regroupe les liens par (document amont, nature), dans l'ordre de leur première apparition ; un même document aval ne figure qu'une fois dans son groupe. `group_coverage(links)` : pour un seul lien, `coverage(link)` ; sinon, éléments amont ayant au moins une arête entrante issue de l'un des documents aval du groupe, avec la nature du groupe, rendus avec le lien `Link("A + B", amont, nature)` (libellé `A + B>amont`). `coverage_groups(links=None) -> list[(liens, LinkCoverage)]` donne les groupes des liens fournis (par défaut, ceux du projet) avec leur couverture combinée. `doc_coverage(doc, kind=None)` : couverture du document par tous ses documents aval (d'une nature). `derived(doc)` = éléments du document dont la dérivation est différente de TRACED.

[Source] AL_REQTRACK_FR_0070_a

[Exigence] SDD_REQTRACK_FR_0540_a : Classification de dérivation

`classify_derivation(graph)` est exécutée après la résolution. Pour chaque document ayant au moins un lien amont et pour chaque élément : `traced` = au moins une référence de statut `resolved` ou `obsolete` ; `marker` = `element.derived_marker` ; `justified` = l'attribut `derived.justification_attribute` existe et sa première valeur n'est pas vide après `strip()`. Règles, dans l'ordre : `marker and traced` → INCONSISTENT ; `traced` → TRACED ; `marker and justified` → DERIVED_JUSTIFIED ; `marker` → DERIVED_UNJUSTIFIED ; sinon DERIVED_UNDECLARED. Sans option `derived` dans le type, `marker` est faux. Les éléments des documents sans lien amont gardent `None`. `graph.derivation_counts[doc]` donne le nombre d'éléments par classe.

[Source] AL_REQTRACK_FR_0230_a

[Exigence] SDD_REQTRACK_FR_0550_a : Rattachement des blocs modificateurs

`DocumentRef.modifies: str = ""`, écrit dans le YAML seulement s'il est renseigné. `Element.overlay: dict[str, list[str]]`, exclu de l'égalité et de la sérialisation (donc du cache et des instantanés) ; `attr(name)` et `values(name)` lisent la surcouche puis les attributs capturés ; `all_attributes()` retourne `{**attributes, **overlay}`. `TraceGraph` : `modifier_targets` (alias du modificateur → alias du document modifié), `modifier_index` (index des blocs par document, doublons signalés comme pour les éléments), `is_modifier(alias)`, `modifier_elements(alias=None)`, `document_elements(alias)` (blocs d'un modificateur, éléments sinon) ; `elements()` et `index` excluent les modificateurs, dont les références ne sont pas résolues. `apply_modifiers()`, appelée après `resolve()`, vide `modifications` et `modification_status`, réinitialise la surcouche des éléments des documents modifiés puis, pour chaque modificateur dans l'ordre des documents et chaque bloc dans l'ordre du document : cible = élément de même identifiant (statut `resolved`), sinon élément de même base de révision (`obsolete`), sinon aucune (`unknown`) ; `modification_status[bloc.key] = (statut, identifiant de la cible)` ; si une cible existe, `cible.overlay.update(bloc.attributes)` et `modifications[cible.key].append(bloc)`.

[Source] AL_REQTRACK_FR_0240_a

[Exigence] SDD_REQTRACK_FR_0560_a : Exploitation des documents modificateurs

`validate_project` : erreur sur `documents[i].modifies` si le document se désigne lui-même, si l'alias est inconnu ou si le document désigné est lui-même modificateur ; erreur sur `links[j].downstream` ou `links[j].upstream` si l'extrémité est un modificateur. `TraceGraph.results(key)` = éléments aval de nature `résultat` suivis des blocs des modificateurs de rôle `résultat` ; `has_result_source(alias)` est vrai si un lien `résultat` ou un tel modificateur vise le document. `core.vv` évalue le verdict de chaque bloc (`document_elements`) et retient le résultat d'un cas parmi `results(key)` selon SDD_REQTRACK_FR_0270_a. `core.checks` : portée `CheckContext.scope` = `document_elements(alias)`, attributs lus par `values()`, avertissements `modifier_unknown` et `modifier_obsolete`, `test_without_result` pour les documents de test ayant une source de résultat. Rapports : colonnes et filtres d'attributs lus par `values()`, synthèse par `document_elements`. CLI `analyse` : section « Documents modificateurs » (modificateur → modifié, nombre de blocs, éléments complétés / total, pourcentage). IHM : colonne « Modifie » de l'onglet Projet et liste déroulante du dialogue de document (contrôles de la validation, renommage et suppression répercutés sur les modificateurs, ajout de lien refusé) ; onglet Éléments sans nœud pour les modificateurs, détail marquant les attributs issus d'un modificateur et listant les blocs « Complété par » ; cycle en V : boîte du modificateur placée comme un rapport à droite du document modifié, titrée « alias → modifié (blocs) », reliée par une flèche pointillée violette.

[Source] AL_REQTRACK_FR_0240_a

[Exigence] SDD_REQTRACK_FR_0250_a : Anomalies et vérifications intégrées

`Issue(severity: "error"|"warning"|"info", code, doc, element, message, location)`. Registre `CHECKS: dict[kind, func(ctx, spec) -> Iterable[Issue]]` alimenté par `register_check`. Vérifications intégrées exécutées systématiquement : `duplicate_id` (erreur), `unknown_reference` (erreur), `obsolete_reference` (avertissement), `uncovered` (avertissement, par groupe de `link_groups` : un élément amont couvert par aucun document aval du groupe, une seule anomalie par groupe, message `issue.uncovered` pour un groupe d'un lien, `issue.uncovered_group` nommant les documents du groupe sinon ; non émis pour un lien `résultat` dont l'amont est un document de rôle `test`, couvert par `test_without_result`), `derived` (information : éléments DERIVED_JUSTIFIED, et éléments DERIVED_UNDECLARED ou DERIVED_UNJUSTIFIED des documents hors du périmètre d'une vérification `derived_justified`, vérifications génériques résolues par `library.resolve_check`), `document_cycle` (erreur), `test_without_result` (avertissement). Les anomalies sont triées par sévérité, document, position. Index des anomalies par élément, pour les vues : `issues_by_element(graph, issues) -> dict[clé, list[Issue]]`. Une anomalie d'un bloc de document modificateur y est rangée sous le cas qu'il complète (`graph.modification_status`), une anomalie sans élément sous la clé `(alias, "")` de son document. `worst_severity(issues)` donne la plus grave des sévérités (ou `""`), `severity_counts(issues)` le nombre d'anomalies par sévérité.

[Source] AL_REQTRACK_FR_0080_a

[Exigence] SDD_REQTRACK_FR_0260_a : Vérifications déclaratives

Types fournis, paramètres dans `params` : `id_pattern {pattern}` (fullmatch de l'identifiant) ; `attribute_required {attribute, when_attribute?, when_pattern?, when_verdict?}` (avec `when_attribute`, seuls les éléments dont une valeur de cet attribut correspond entièrement à `when_pattern`, par défaut `.+`, sont contrôlés ; avec `when_verdict`, liste de noms de `Verdict`, seuls les éléments dont le verdict lu par `vv.match_verdict` et la table des verdicts de leur type est cité : par exemple une justification obligatoire pour tout échec, `when_verdict: [FAILED]`) ; `verdict_known {}` (pour chaque élément d'un document dont le type désigne `verdict_attribute` : anomalie `verdict_missing` si la valeur est vide, `verdict_unknown` si aucune clé de la table ne la reconnaît, message rappelant `admitted_answers`) ; `attribute_pattern {attribute, pattern}` (fullmatch de chaque valeur) ; `attribute_values {attribute, values}` ; `reference_required {kind?, allow_derived = false}` (si `allow_derived`, les éléments DERIVED_JUSTIFIED sont exemptés) ; `derived_justified {}` (anomalie pour chaque élément DERIVED_UNDECLARED ou DERIVED_UNJUSTIFIED, sévérité de la spécification) ; `derived_consistency {}` (anomalie pour chaque élément INCONSISTENT, sévérité recommandée `warning`) ; `attribute_consistency {attribute, upstream_attribute, split = "[,;\s]+", mode = "subset"|"intersect"}` : pour chaque arête montante, les valeurs découpées de l'attribut aval doivent être incluses dans (subset) ou intersecter (intersect) celles de l'attribut amont. Une exception dans une vérification produit une anomalie `check_failure`. Avant son exécution, une vérification qui cite une vérification générique (`use`) est rendue concrète par `library.resolve_check` (SDD_REQTRACK_FR_0660_a). Une vérification `enabled: false` (`CheckSpec.enabled`) est ignorée par `run_checks` et par `_resolved_checks`, qui fixe le périmètre de l'anomalie intégrée `derived` : elle ne produit aucune anomalie, même si elle ne se résout pas. `validate_project` contrôle ses champs comme ceux d'une vérification active, mais ses défauts ont la sévérité `warning` et n'empêchent donc pas l'analyse. `enabled_summary(project) -> (actives, [noms désactivés])` résume l'état des vérifications.

[Source] AL_REQTRACK_FR_0080_a

[Exigence] SDD_REQTRACK_FR_0660_a : Vérifications génériques

`resolve_check(project, spec) -> CheckSpec` : une spécification sans `use` est rendue telle quelle. Sinon, la vérification générique est recherchée par `available_checks` ; un nom inconnu lève `ProjectError` (`checks[i].use`). La vérification concrète prend la nature de la générique, ses paramètres complétés ou remplacés par ceux de la spécification, la sévérité de la spécification si elle est renseignée et sinon celle de la générique, les documents de la spécification, et pour nom celui de la spécification, à défaut la description de la générique. La validation signale un nom inconnu (`checks[i].use`), un paramètre obligatoire de la nature sans valeur après redéfinition (`checks[i].params.<nom>`) et une sévérité invalide après résolution.

[Source] AL_REQTRACK_FR_0280_a, AL_REQTRACK_FR_0080_a

[Exigence] SDD_REQTRACK_FR_0270_a : Verdicts et statut des tests

`Verdict` (énumération : PASSED, FAILED, NOT_RUN, NOT_APPLICABLE). `match_verdict(dt, valeur) -> Verdict | None`, fonction pure : la valeur, espaces normalisés (`" ".join(valeur.split())`), est comparée en `fullmatch` insensible à la casse aux clés (expressions, en général des réponses séparées par « | ») de `verdict_map`, dans leur ordre, dont les valeurs sont des noms de `Verdict` ; une clé vide n'admet aucune réponse, une clé invalide ou un nom de verdict inconnu sont ignorés ; une valeur vide donne None. `admitted_answers(dt)` résume les réponses admises par verdict (« Réussi : PASS|OK ; … »). Pour un élément résultat, `verdict_of` applique `match_verdict` à la valeur de `verdict_attribute` ; aucune correspondance donne NOT_RUN. Le statut d'un test est le verdict du résultat retenu : date maximale (`date_attribute` interprété en ISO 8601) sinon dernier résultat dans l'ordre des documents et des positions.

[Source] AL_REQTRACK_FR_0090_a

[Exigence] SDD_REQTRACK_FR_0280_a : Statut de vérification des exigences

`VStatus` (énumération ordonnée par priorité : FAILED > NOT_RUN > VERIFIED > NOT_APPLICABLE > NOT_TESTED). `status(req)` agrège les statuts des tests reliés par une arête `vérifie` : aucun test → NOT_TESTED ; sinon le statut de priorité maximale, avec VERIFIED seulement si au moins un test est PASSED. Si `settings.propagate_status`, les statuts des exigences aval reliées par `couvre` sont agrégés de la même manière, par mémoïsation récursive protégée contre les cycles.

[Source] AL_REQTRACK_FR_0090_a

[Exigence] SDD_REQTRACK_FR_0290_a : Tests sans résultat

`tests_without_result()` retourne les éléments des documents de rôle `test` n'ayant aucune arête descendante de nature `résultat` ; leur statut est NOT_RUN.

[Source] AL_REQTRACK_FR_0090_a

[Exigence] SDD_REQTRACK_FR_0300_a : Parcours d'impact

`downstream(key, max_depth=None)` et `upstream(key, max_depth=None)` : parcours en largeur sur `down_edges` / `up_edges` avec ensemble des visités ; retournent un arbre `ImpactNode(element, kind, depth, children)` et la liste à plat des éléments atteints.

[Source] AL_REQTRACK_FR_0100_a

[Exigence] SDD_REQTRACK_FR_0310_a : Instantané

`make_snapshot(result) -> dict` : `{schema_version, created, project: {name, version}, elements: {doc: {id: {title, text_hash: sha1(texte normalisé espaces), attributes, references: [cibles]}}}}`, les blocs d'un document modificateur étant enregistrés sous l'alias de ce document (attributs capturés, sans surcouche) ; `save_snapshot(result, path)` et `load_snapshot(path)` en YAML.

[Source] AL_REQTRACK_FR_0100_a

[Exigence] SDD_REQTRACK_FR_0320_a : Comparaison

`diff_snapshot(result, snapshot) -> SnapshotDiff(added, removed, modified: list[(key, champs)], impacted)` : comparaison par clé `(doc, id)` des champs `title`, `text_hash`, `attributes`, `references` ; `impacted` = union des parcours aval des éléments modifiés et, pour les supprimés, des éléments courants qui les référençaient. Un élément ajouté dont le type déclare un motif de révision et dont la base est celle d'un unique élément supprimé du même document en est la nouvelle révision : il est rapporté comme modifié, le champ `revision` en tête des champs modifiés, et n'apparaît ni dans les ajoutés ni dans les supprimés (`TraceGraph.revision_base(alias, id)`).

[Source] AL_REQTRACK_FR_0100_a

[Exigence] SDD_REQTRACK_FR_0600_a : Données de la vue d'ensemble

`core/overview.py` est sans dépendance à tkinter.

`dashboard_data(result) -> Dashboard` réunit :
- documents et éléments ;
- par lien : couverts, total et taux (`LinkStat`) ; après les liens d'un groupe de plusieurs documents aval, une ligne `combined` de leur couverture combinée (`coverage_groups`). La couverture globale (`coverage_percent`) somme les groupes : un groupe de plusieurs liens compte par sa ligne combinée ;
- par document d'exigences : nombre d'éléments par statut V&V ;
- anomalies par sévérité ;
- éléments dérivés justifiés et non justifiés ;
- documents révisés (alias, nombre de révisions, auteurs) ;
- par document de la matrice de conformité (`ConformityStat`) : exigences, exigences convenues au niveau le plus conforme, exigences applicables, écarts, exigences sans accord et taux de conformité ;
- date et durée de l'analyse.

`graph_layout(project, result=None) -> GraphLayout` dispose les documents en couches :
- niveau 0 pour les documents sans lien amont ;
- sinon un de plus que le plus haut niveau de leurs amonts (cycles rompus dans l'ordre de visite) ;
- un document modificateur au niveau suivant celui du document modifié.

Dans chaque couche, l'ordre suit le barycentre des amonts, en deux passes. Chaque nœud porte position, taille, libellés et taux de couverture amont. Chaque arête porte aval, amont, nature, taux, et l'indication pointillé pour un modificateur.

`graph_svg(layout) -> str` produit l'image SVG : textes échappés, aucune ressource externe.

[Source] AL_REQTRACK_FR_0270_a

[Exigence] SDD_REQTRACK_FR_0710_a : Blocs d'un élément et plan d'un document

`core/richtext.py` est sans dépendance à tkinter.

`element_blocks(element) -> list[TextBlock | TableBlock | ImageBlock]` parcourt le texte de l'élément :
- l'étendue d'un tableau y est remplacée par un `TableBlock` ;
- une image seule sur sa ligne (paragraphe sans autre texte, préfixe de style ignoré) donne un `ImageBlock` à sa position, coupant le texte ;
- une image qui partage sa ligne avec du texte (`is_inline`) est une image en ligne : elle reste dans le `TextBlock` de cette ligne, `TextBlock(text, images)`, à sa position relative au texte du bloc ; `TextBlock.runs()` rend la suite des morceaux de texte et des images en ligne ;
- les morceaux de texte sont débarrassés de leurs sauts de ligne de bord, et les morceaux vides omis.

`cell_blocks(cell)` découpe de même le texte d'une cellule de tableau autour de ses images (positions relatives au texte de la cellule) : le texte, les images seules sur leur ligne et les images en ligne d'une cellule gardent leur ordre. Avec `plain_style`, les positions des images sont recalées après le retrait des préfixes de style (`strip_style_images`).

Sans contenu riche, le résultat est un seul `TextBlock` égal au texte. `flat_text(element)` rend le texte où chaque image seule sur sa ligne est remplacée par la ligne « [image : texte de remplacement ou nom] », et chaque image en ligne par ce libellé à sa place dans la ligne.

`document_outline(result, alias) -> OutlineNode` construit l'arbre du plan d'un document :
- racine : le document ;
- nœuds : ses titres (`result.doc_headings`), imbriqués selon leur niveau par une pile ;
- feuilles : ses éléments (`graph.document_elements`, blocs des documents modificateurs compris), dans l'ordre de leur position.

Un élément est placé sous le dernier titre qui le précède. Un titre porté par la première ligne de l'élément est l'élément lui-même : le nœud de l'élément prend la place et le niveau de ce titre (il est donc sous le parent du titre, comme pour `SectionIndex`), et les titres et éléments plus profonds qui suivent se rangent sous lui. Chaque `OutlineNode(kind, label, level, heading, element, children)` peut être parcouru par `walk()` dans l'ordre du document.

[Source] AL_REQTRACK_FR_0290_a

[Exigence] SDD_REQTRACK_FR_0740_a : Configuration et fichier des accords de conformité

`ConformityConfig(file, documents: list[str], attribute = "conformite", levels = [C, PC, NC, N/A], not_applicable = "N/A")` (`core/model.py`) : `to_dict` et `from_dict` (erreurs avec le chemin `conformity.<clé>` ; une liste de niveaux peut être écrite en chaîne séparée par des virgules) ; `Project.conformity` vaut `None` sans la clé `conformity`, qui n'est alors pas écrite. Deux champs non enregistrés du projet portent les accords lus (`agreements`) et l'erreur de lecture (`agreements_error`).

`core/conformity.py` : `Agreement(level, comment, date)` ; `Agreements(entries: {alias: {id: Agreement}}, dirty)`. Le fichier des accords est `{schema_version, project, agreements: {ALIAS: {ID: {level, comment, date}}}}` ; la forme courte `ID: niveau` est acceptée. `agreements_path(project)` le résout par rapport au répertoire du projet. `load_agreements(path)` rend des accords vides pour un fichier absent et lève `ProjectError` avec le chemin de clé (`agreements.ALIAS.ID.level`) pour un fichier invalide. `load_project_agreements(project)`, appelé par `project_io.load_project`, range l'erreur dans `project.agreements_error` sans empêcher l'ouverture. `save_agreements(project)` appelle `guard.protect_project` puis écrit par `guard.atomic_write_text`, documents et identifiants triés, accords vides omis, et remet `dirty` à faux ; `project_io.save_project` l'appelle lorsque les accords sont modifiés, ou lorsque le projet change de répertoire et en a. `set_agreement(agreements, key, level, comment, today, graph)` enregistre le niveau, le commentaire et la date du jour ; un niveau vide supprime l'accord ; avec le graphe, les accords des indices antérieurs du même élément (`graph.revision_base`) sont retirés.

Validation (`project_io.validate_project`) :

| Défaut | Chemin de clé | Sévérité |
|---|---|---|
| Aucun document concerné | `conformity.documents` | erreur |
| Document inconnu ou document modificateur | `conformity.documents[i]` | erreur |
| Niveaux absents ou en double | `conformity.levels` | erreur |
| Niveau non applicable absent des niveaux | `conformity.not_applicable` | erreur |
| Fichier des accords absent de la configuration, égal à un document déclaré ou illisible | `conformity.file` | erreur |

`conformity_config_issues(project, config)` applique ces contrôles à une configuration proposée (dialogue « Configurer… » de l'IHM), sans modifier le projet.

La bibliothèque standard (`core/stdlib.py`) ajoute au type `EXIGENCE_BALISEE` l'attribut `conformite` (`^\[Conformit[eé]\]\s*(?P<value>.+?)\s*$`) et fournit la vérification générique `CONFORMITE_VALEURS` (`attribute_values` sur `conformite`, valeurs C, PC, NC, N/A), utile à un projet qui ne déclare pas de matrice.

[Source] AL_REQTRACK_FR_0300_a, AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a, AL_REQTRACK_FR_0280_a

[Exigence] SDD_REQTRACK_FR_0750_a : Matrice, justification et synthèse de conformité

`conformity_reports(project, graph, vv, agreements=None, config=None, justifications=None) -> (dict[alias, ConformityReport], list[Issue])` établit, pour chaque document concerné présent dans le graphe, `ConformityReport(alias, rows, summary)`.

`conformity_rows(graph, vv, config, agreements, alias, justifications=None)` donne une `ConformityRow` par élément de `graph.document_elements(alias)` : `expected` (valeur de l'attribut, surcouche des modificateurs comprise), `agreed`, `comment`, `date`, `agreed_id` (identifiant de l'accord : un indice antérieur si aucun accord ne porte sur l'identifiant courant), `gap` (rang du niveau convenu dans `levels` supérieur à celui du niveau attendu, les deux étant valides), `vstatus` (`vv.status`), `justification` et `issues`. Le dictionnaire facultatif `justifications` (clé → `Justification`) mémorise les justifications calculées : elles ne dépendent que du graphe et de la V&V, ce qui permet à l'IHM de recalculer la matrice après chaque saisie sans reparcourir l'aval.

`justification(graph, vv, key) -> Justification(covered_by, tests)` parcourt l'aval de l'élément (`impact.downstream`, sans limite de profondeur). Les éléments de rôle `test` donnent des `TestEvidence(element, verdict)`, verdict de `vv.test_status` (résultats des documents modificateurs compris) ; les éléments de rôle `résultat` sont omis ; les autres couvrent l'exigence. Les deux listes sont groupées par document dans l'ordre du projet. `Justification.text()` rend « Couverte par SRS : SP_1, SP_2 ; SDS : AL_1 — vérifiée par PTA : TA_1 (Réussi) », ou « Non couverte » sans élément aval.

`conformity_summary(alias, config, rows) -> ConformitySummary` : décomptes par niveau attendu et convenu (clé `""` pour une valeur absente ou hors de l'échelle), `applicable` (lignes dont le niveau convenu n'est pas `not_applicable`), `compliant` (lignes convenues au premier niveau), `verified` (… et au statut Vérifiée), `gaps`, `missing` (lignes sans accord) et `rate` = 100 × `compliant` / `applicable`, arrondi au dixième (`None` sans exigence applicable).

[Source] AL_REQTRACK_FR_0300_a

[Exigence] SDD_REQTRACK_FR_0760_a : Anomalies de conformité

Chaque ligne porte ses anomalies, rattachées à l'élément (`issue_for`) ; un accord sans élément est rattaché à son document :

| Code | Condition | Sévérité |
|---|---|---|
| `conformity_invalid` | niveau attendu ou convenu hors de `levels` | erreur |
| `conformity_expected_missing` | attribut du niveau attendu absent ou vide | avertissement |
| `conformity_missing` | aucun accord | avertissement |
| `conformity_comment_missing` | niveau convenu autre que le premier, ou écart, sans commentaire | avertissement |
| `conformity_unverified` | niveau convenu égal au premier, et justification vide ou statut Échec, Non exécutée ou Non testée | avertissement |
| `conformity_gap` | écart commenté | information |
| `conformity_unknown` | accord d'un identifiant absent du document (indice antérieur excepté) ou d'un document non concerné | avertissement |
| `conformity_obsolete` | accord porté par un indice antérieur de l'élément | avertissement |

Les libellés sont dans `i18n` (`issue.conformity_*`).

[Source] AL_REQTRACK_FR_0300_a

[Exigence] SDD_REQTRACK_FR_0860_a : Projection d'un résultat sur une vue

`core/views.py`. `find_view(project, name)` lève `ProjectError` (`view.unknown`, avec les noms des vues). Calculer le périmètre d'une vue que `view_issues` signale, hors anomalies de son nom, lève `ProjectError` (`view.invalid`, avec la première anomalie).

`view_scope(result, view) -> set[clé]` :
- pour chaque document filtré, les graines sont ses éléments dont une valeur de chaque attribut des conditions vérifie l'expression (`re.search`), ou dont l'attribut est absent si `include_missing` ;
- s'y ajoutent les éléments non tracés (classification de dérivation autre que tracé) des documents en aval, récursivement par les liens, qui portent l'attribut avec une valeur retenue ;
- le périmètre du document est la fermeture des graines : arêtes aval (`down_edges`) parcourues récursivement, puis arêtes amont (`up_edges`) des éléments retenus, récursivement, sans redescendre ;
- l'intersection des périmètres des documents filtrés forme le périmètre de la vue ; les blocs des documents modificateurs suivent l'élément qu'ils modifient.

`frame_links(result, view)` : liens du cadre de la vue, ceux dont le document aval est un document filtré ou un document en aval de l'un d'eux (`graph.downstreams`, récursivement). `project_view(result, view) -> AnalysisResult` porte une copie du projet réduite à ces liens (`dataclasses.replace(project, links=…)`), sur laquelle graphe, couverture, vérifications, V&V et conformité sont calculés ; il copie les éléments retenus (`dataclasses.replace`) : une référence résolue ou obsolète vers un élément hors du périmètre est retirée, une référence inconnue est gardée ; la classification de dérivation et les surcharges des modificateurs sont recalculées. Un nouveau `TraceGraph` est construit sur ces copies, puis `analyse_vv`, `conformity_reports` et `run_checks` ; les anomalies de lecture du résultat complet (`READING_CODES`) sont reprises, `conformity_unknown` (accords des besoins hors de la vue) est écartée. Le résultat porte `view` (la `ViewSpec`) et `base` (le résultat complet). `apply_view(result, name="")` part toujours du résultat complet (`result.base`) : nom vide, le résultat complet ; sinon sa projection.

Rapports : `ReportSpec.view` ; `build_report` projette le résultat par `apply_view` si la spécification nomme une vue, une vue inconnue est une erreur de la spécification (`spec_errors`). `report_header(spec, project, now, view)` ajoute la clé `view` (nom et description) que les trois rendus écrivent après la version (`report.header.view`).

[Source] AL_REQTRACK_FR_0320_a, AL_REQTRACK_FR_0120_a

### 3.7 Orchestrateur et conversion

[Exigence] SDD_REQTRACK_FR_0330_a : Orchestrateur

`analyse(project, progress=None, cancel=None, use_cache=True) -> AnalysisResult`. Étapes : validation (erreurs bloquantes → `ProjectError`), puis pour chaque document (progression de 5 % à 80 % au prorata) : cache, extraction, prétraitement, capture ; puis graphe (85 %), vérifications (90 %), V&V puis matrice de conformité (95 %), fin (100 %). `progress(pourcentage, message)` est appelée à chaque étape ; si `cancel.is_set()`, l'analyse lève `AnalysisCancelled`. `AnalysisResult` (dataclass gelée) : `project`, `elements_by_doc`, `graph`, `coverage`, `issues`, `vv`, `doc_errors`, `started`, `duration`, `conformity` (`{alias: ConformityReport}`, vide sans configuration). La matrice est établie par `conformity_reports` avec les accords du projet en mémoire (`project.agreements`, lus au chargement), et ses anomalies rejoignent celles de l'analyse.

[Source] AL_REQTRACK_FR_0110_a, AL_REQTRACK_FR_0220_a

[Exigence] SDD_REQTRACK_FR_0410_a : Conversion JUnit

`junit_to_markdown(xml_path, out_path, id_pattern, template, title, version, date, force, titles)` : pour chaque cas, les identifiants sont cherchés par `re.finditer(id_pattern)` (groupe `id` s'il existe) dans `classname::name` et les valeurs de propriétés. Un identifiant vaut `PASS` si tous les cas qui le citent sont passed, sinon `FAIL` (failed, error ou skipped) ; sa justification réunit, sur une ligne, pour chaque cas non réussi, la nature (« Échec », « Erreur », « Non exécuté »), le message (tronqué à 240 caractères ; la nature n'est pas répétée lorsque le message commence déjà par elle suivie d'un deux-points) et le nom du cas. Le gabarit par défaut produit `[Test] {id} : {title}` (titre omis s'il est inconnu), une ligne vide, `[Resultat] {verdict}` et, pour un `FAIL`, `[Justification] {justification}` ; un gabarit personnalisé dispose aussi de `{version}`, `{date}`, `{cases}` et `{message}`. Les titres viennent de `titles` : `titles_from_project(project)` lit, sans cache ni écriture, les cas des documents de rôle `test` (option `--project` de la ligne de commande) ; l'IHM les prend dans la dernière analyse. Les identifiants sont triés (tri naturel). Le document produit comporte un titre, une phrase d'origine, la version testée, un tableau de synthèse (cas, PASS, FAIL) et une section « Résultats » ; il est capturable par le type de document des rapports de test. Le fichier de sortie est écrit par `guard.open_output(out_path, overwrite=force)` : il n'écrase un fichier existant que si l'option `force` est donnée, et jamais un document déclaré.

[Source] AL_REQTRACK_FR_0140_a

### 3.8 Rapports

[Exigence] SDD_REQTRACK_FR_0340_a : Spécification de rapport

`ReportSpec(name, title, author, logo, format: ""|"html"|"docx"|"xlsx", output, sections: list[SectionSpec], page: PageLayout | None, body: list[Node] | None, view)` (format vide : déduit de l'extension ; `view` : vue filtrée du projet, SDD_REQTRACK_FR_0860_a, écrite seulement si elle est renseignée ; `logo` et `output` relatifs au répertoire du projet ; `page` et `body` : rapports conçus, SDD_REQTRACK_FR_0790_a, écrits seulement s'ils sont présents) ; `SectionSpec(kind, title, documents: list[str], links: list[str "aval>amont"], columns: list[str], filters: Filters, sort: list[str], options: dict)` ; `Filters(id_regex, title_regex, text_regex, attributes: dict[nom, regex], coverage: "all"|"covered"|"uncovered", vstatus: list[str], derivation: list[str])`. Sérialisation par `to_dict/from_dict` ; un filtre vide n'est pas écrit ; toute erreur de structure lève `ReportError` avec le chemin de clé. `load_specs(path)` lit un fichier séparé contenant une spécification ou `reports: [...]`, `save_spec(spec, path)` l'écrit par la garde.

[Source] AL_REQTRACK_FR_0120_a

[Exigence] SDD_REQTRACK_FR_0350_a : Constructeurs de section

`ReportData(header: dict, sections: list[Section], page: PageLayout | None, blocks: list[Block] | None, template: DocTemplate | None, warnings: list[str])` (`blocks` : rapport conçu, SDD_REQTRACK_FR_0800_a ; `template` : modèle de document, SDD_REQTRACK_FR_0840_a), `Section(title, kind, paragraphs: list[str], tables: list[Table], landscape: bool)`, `Table(headers, rows: list[list[str]], row_status: list["ok"|"ko"|"warn"|None], col_widths, title)`. Statut de ligne : vérifiée, réussi, couvert, tracé ou dérivé justifié → `ok` ; échec, non testée, non couvert, dérivé non justifié ou non déclaré, erreur → `ko` ; non exécuté, incohérent, avertissement → `warn`. Registre `SECTION_BUILDERS[kind] = SectionType(func, columns, default_columns, prefixes, options: list[ParamSpec], description, filters)` alimenté par `register_section` ; options : `matrix` (`layout: list|grid`, `landscape`), `elements` (`row_status: vstatus|coverage|derivation|none`), `issues` (`severities`), `failed_tests` (`statuses`), `impact` (`element: DOC:ID` obligatoire, `direction: down|up|both`, `max_depth`), `diff` (`snapshot` obligatoire), `derived` (`counts_only` ; par défaut, documents de rôle `exigence`) ; colonnes dynamiques `attr:<nom>`, et pour `verification_matrix` / `failed_tests` `test_attr:<nom>` / `result_attr:<nom>`. Types : `summary`, `coverage` (une ligne par lien, et après les liens d'un groupe de plusieurs documents aval de la section, la ligne `A + B → amont` de leur couverture combinée), `matrix`, `uncovered` (éléments couverts par aucun document aval de leur groupe parmi les liens de la section), `elements`, `issues`, `verification_matrix`, `vv_summary`, `failed_tests`, `impact`, `diff`, `derived` (tableau des décomptes par document puis liste des éléments dérivés). Colonnes disponibles pour `elements` : `doc`, `id`, `title`, `text`, `location`, `references`, `covered_by`, `vstatus`, `derivation`, `derived_justification`, `attr:<nom>` ; le filtre `derivation` restreint aux classes choisies. `spec_errors(spec, project)` liste les incohérences (type, colonne, clé de tri, document, lien, expression, valeur de filtre, option, format). `build_report(result, spec, context, template=None) -> ReportData` contrôle la spécification (et, pour un rapport conçu, `template_errors`), confie un rapport conçu au moteur `reports.template`, sinon fusionne dans les options de chaque section les valeurs par défaut, ses options puis les paramètres `context` qu'elle déclare, applique filtres puis tri (préfixe `-` décroissant, tri naturel des identifiants) ; les constructeurs ne lisent que le résultat d'analyse et, pour `diff`, l'instantané.

[Source] AL_REQTRACK_FR_0120_a

[Exigence] SDD_REQTRACK_FR_0360_a : Rapports types

`PRESETS: dict[str, ReportSpec]` : `synthese_couverture`, `matrice_tracabilite`, `non_couverts`, `anomalies`, `liste_elements`, `matrice_verification`, `synthese_vv`, `tests_ko`, `derivees`, `impact` (paramètre `element`), `comparaison` (paramètre `snapshot`). `preset(name, **params)` retourne une copie paramétrée ; `find_spec(project, name)` retourne le rapport personnalisé du projet de ce nom, sinon le rapport type. `synthese_couverture` inclut le tableau des décomptes de dérivation ; `synthese_vv` associe synthèse V&V et couverture. Deux rapports types sont conçus (arbre de blocs, SDD_REQTRACK_FR_0790_a) : `fiches_exigences` (pour chaque document d'exigences, ses éléments groupés par section, chacun en fiche avec son contenu, une alerte en cas d'échec et le tableau de ses éléments aval) et `dossier_verification` (pour chaque exigence, ses cas de test, le verdict et le résultat retenu de chacun, une alerte pour un cas en échec ou non exécuté).

[Source] AL_REQTRACK_FR_0120_a

[Exigence] SDD_REQTRACK_FR_0370_a : Rendu HTML

Produit un document HTML5 autonome : feuille de style dans `<style>`, logo intégré en `data:` base64, en-tête (titre, auteur, date, projet, version), sommaire à ancres, tableaux avec classes `st-ok`, `st-ko`, `st-warn`, `st-none` selon `row_status`. Tout texte est débarrassé des caractères de contrôle puis échappé par `html.escape`. `html_string(data)` fournit le texte pour l'aperçu de l'assistant.

[Source] AL_REQTRACK_FR_0130_a

[Exigence] SDD_REQTRACK_FR_0380_a : Rendu DOCX

Utilise python-docx : titre (style `Title`), tableau d'en-tête, `Heading 1` par section, paragraphes, tableaux de style `Table Grid` avec ligne d'en-tête en gras et ombrée, ombrage des lignes selon `row_status` (élément `w:shd`), orientation paysage pour les sections `landscape` (par défaut les matrices) puis retour au portrait ; caractères de contrôle retirés ; document produit en mémoire puis écrit par `guard.atomic_write_bytes`.

[Source] AL_REQTRACK_FR_0130_a

[Exigence] SDD_REQTRACK_FR_0390_a : Rendu XLSX

Utilise openpyxl : feuille « Synthèse » avec l'en-tête, puis une feuille par tableau (nom de section tronqué à 31 caractères, caractères interdits remplacés, unicité assurée), en-tête en gras, `freeze_panes = "A2"`, `auto_filter` sur la plage, remplissage selon `row_status`, largeur de colonnes ajustée (maximum 80), sommaire à liens internes dans « Synthèse », logo intégré si Pillow (dépendance de pdfplumber) est disponible. Une valeur commençant par `=` est écrite comme texte (`data_type = "s"`), jamais comme formule ; caractères interdits retirés (`ILLEGAL_CHARACTERS_RE`), cellules tronquées à 32 767 caractères ; écriture par `guard.atomic_write_bytes`. Un rapport conçu (SDD_REQTRACK_FR_0810_a) et un modèle de document (SDD_REQTRACK_FR_0840_a) ajoutent leurs feuilles propres.

[Source] AL_REQTRACK_FR_0130_a

[Exigence] SDD_REQTRACK_FR_0400_a : Génération de rapport

Dans `reports/__init__.py` : `RENDERERS: dict[format, func(ReportData, path)]`, `register_renderer(format, func, extensions)` (bibliothèques importées à l'appel du rendu). `generate_report(result, spec, path=None, context=None, template=None, warnings=None) -> Path` : fichier de sortie `path` (relatif au répertoire courant) sinon `spec.output` (relatif au projet), extension ajoutée si absente ; format `spec.format` sinon déduit de l'extension, HTML par défaut ; protège les documents du projet, résout le modèle de document effectif (`doc_template.effective_template`, `template` valant un chemin ou `"none"`), le protège à son tour, contrôle la destination par la garde avant toute construction, construit les données puis appelle le rendu. Les avertissements de la génération (champ inconnu d'un modèle) sont journalisés et ajoutés à `warnings`.

[Source] AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0310_a

[Exigence] SDD_REQTRACK_FR_0790_a : Rapports conçus : nœuds et YAML

`reports/model.py` :
- `PageLayout(size="A4"|"A3"|"Letter", orientation="portrait"|"landscape", margins_mm=20, cover=True, toc=False, toc_depth=3, numbering=False, font="", font_size=0, accent="", table_style="grid"|"bands"|"plain", header="", footer="", template="project", styles: dict[str, str])` ; `to_dict` n'écrit que les valeurs différentes du défaut ; `toc_depth` (1 à 6) borne les niveaux de titre repris au sommaire. `template` vaut `project` (modèle du projet), `none` (présentation REQTRACK) ou un chemin relatif au projet ; `styles` associe un type de bloc (`heading1` à `heading4`, `paragraph`, `note`, `alert`, `quote`, `bullet`, `caption`, `table`, `fields`) à un nom de style du modèle.
- `Node(type, props: dict, children: list[Node], orelse: list[Node])`. YAML : `{type, <propriétés>, children: [...], else: [...]}`, propriétés écrites dans un ordre fixe par type, `children` écrit pour un conteneur, `else` seulement s'il n'est pas vide. `Node.from_dict` refuse un type inconnu, une propriété de mauvais type et un enfant pour un bloc qui n'est pas un conteneur, avec le chemin de clé (`reports[0].body[1].children[2].level`).
- `ReportSpec.designed` : vrai si `body` n'est pas `None`. Un rapport conçu n'a pas de `sections`.

Registre `NODE_TYPES[type] = NodeType(type, category, container, props: list[PropSpec])`, utilisé par le moteur, la validation, la palette et les propriétés du concepteur :

| Type | Catégorie | Propriétés |
|---|---|---|
| `loop` | boucle | `over`, `of`, `var`, `kind`, `max_depth`, `role`, `severities`, `attribute`, `filters`, `sort`, `group_by`, `limit`, `empty` |
| `if` | condition | `match` (`all` ou `any`), `conditions: [{field, op, value}]` ; branche `else` |
| `section` | mise en page | `orientation` (vide : celle de la page), `break_before` |
| `columns`, `column` | mise en page | `column.width` (pour cent) ; un `columns` ne contient que des `column` |
| `heading` | contenu | `level` (1 à 6), `text` |
| `paragraph` | contenu | `text`, `style` (`normal`, `note`, `alert`, `quote`, `bullet`, `caption`) |
| `fields` | contenu | `rows: [{label, value, status}]` (`status` : variable dont l'état colore la ligne) |
| `table` | contenu | `title`, `rows` (une boucle sans enfant), `columns: [{label, value, width}]`, `row_status`, `empty`, `total` |
| `element_text` | contenu | `of` (variable élément) |
| `image` | contenu | `path` (relatif au projet), `width_mm`, `caption` |
| `page_break`, `toc` | mise en page | `toc.title` |
| `predefined` | prédéfinie | `section` (une `SectionSpec`), `level` |

`spec_from_sections(spec)` convertit un rapport à sections en rapport conçu sans perte : chaque section devient un nœud `predefined` de niveau 1, et l'en-tête devient la page de garde REQTRACK.

[Source] AL_REQTRACK_FR_0310_a, AL_REQTRACK_FR_0120_a

[Exigence] SDD_REQTRACK_FR_0800_a : Moteur des rapports conçus

`reports/template.py`, `Engine(result, spec, context=None, preview_limit=None, now=None)`, méthode `run() -> list[Block]` :
- **Portée** : pile de variables `{nom: Var(kind, obj, extra)}`. Natures : `document`, `element` (éléments, aval, amont, cas de test, résultats ; `extra` : `depth`, `link_kind`), `group` (`key`, `items`), `heading`, `issue`, `link`, `conformity`, `value`. Les champs globaux `project.*`, `report.*` et `date` sont toujours en portée.
- **Sources des boucles** (`over` × `of`) :

  | `over` | `of` | Calcul |
  |---|---|---|
  | `documents` | liste d'alias (vide : tous), `role` facultatif | `graph.doc_order` |
  | `elements` | variable document ou alias | `graph.elements(alias)` |
  | `downstream`, `upstream` | variable élément ; `kind`, `max_depth` (0 : toute la chaîne) | `impact.downstream` / `upstream`, parcours en largeur, nature du lien filtrée |
  | `tests` | variable élément | `graph.children(clé, "vérifie")` |
  | `results` | variable élément (cas de test) | `graph.results(clé)` |
  | `headings` | variable document ou alias | `richtext.document_outline`, titres seuls |
  | `issues` | vide (projet), variable document ou élément ; `severities` | `result.issues` |
  | `links` | — | `project.links` et leur couverture |
  | `conformity` | variable document ou alias | `result.conformity[alias].rows` |
  | `values` | variable élément ; `attribute` | `Element.values(attribute)` |
  | `items` | variable groupe | éléments du groupe |

- **Enchaînement d'une boucle** : source, puis `filters` (éléments seulement, par `builders.apply_filters`), tri `sort` (champs de la variable, préfixe `-` décroissant, `natural_key`), `limit`, puis `group_by` (un champ de la variable : chaque valeur distincte donne une variable groupe, dans l'ordre de première apparition). Sans itération, le texte `empty` est produit en paragraphe de style note.
- **Champs** : `FIELD_CATALOG[nature] = {nom: Field(label, getter, code)}`. Pour un élément, les colonnes de `builders.element_value`, plus `key`, `verdict`, `depth`, `link_kind`, `count_down`, `count_up`, `issue_count`, `worst_issue` et `attr.<nom>` pour chaque attribut du type de son document ; pour un document `alias`, `title`, `description`, `path`, `type`, `role`, `count`, `issue_count` ; pour un groupe `key`, `count` ; pour un titre `number`, `title`, `level` ; pour une anomalie `severity`, `code`, `message`, `doc`, `element`, `location`, `check` ; pour un lien `downstream`, `upstream`, `kind`, `covered`, `total`, `percent` ; pour une ligne de conformité `id`, `title`, `expected`, `agreed`, `gap`, `comment`, `date`, `vstatus`, `justification` ; pour une valeur `value`. `format_text(texte, portée)` remplace `{var.champ}` (`{var}` : champ par défaut de la nature ; `{{` et `}}` : accolades littérales) par table, sans `eval`. Un texte réduit à un seul champ `text` d'élément donne la `RichText` de l'élément (contenu riche conservé). `field_choices(portée)` liste les champs insérables.
- **Conditions** : opérateurs `is`, `is_not`, `contains`, `matches` (expression régulière), `empty`, `not_empty`, `gt`, `lt`, `ge`, `le` (comparaison numérique ; une valeur non numérique rend la comparaison fausse), `in` (valeurs séparées par des virgules). Pour un champ à valeurs codées (statut de vérification, verdict, dérivation, sévérité), la valeur est comparée au libellé et au code (`FAILED`). `match: all` exige toutes les comparaisons, `any` une seule ; sinon la branche `else` est produite.
- **Blocs produits** (`reports/model.py`), chacun avec le chemin du nœud qui l'a produit (`path`) : `HeadingBlock(level, text, number, anchor)`, `ParagraphBlock(text, style)`, `FieldsBlock(rows: [(libellé, valeur, statut)])`, `TableBlock(table, empty)`, `RichBlock(text: RichText)`, `ImageData(data, content_type, width_mm, caption)`, `PageBreakBlock`, `TocBlock(title, entries)`, `ColumnsBlock(columns: [(largeur, blocs)])`, `LayoutBlock(landscape, break_before, blocks)` et `EmbeddedBlock(section, level)` (section prédéfinie construite par son constructeur de `SECTION_BUILDERS`, avec les options fusionnées par `section_options`). Les numéros des titres (`1`, `1.2`, `1.2.3`) sont calculés si `page.numbering` ; le sommaire reçoit la liste des titres une fois l'arbre parcouru.
- **Limites** : imbrication de 8 conteneurs au plus ; au-delà de `MAX_BLOCKS` = 200 000 blocs produits, `ReportError` explicite. Avec `preview_limit` (3 pour l'aperçu), chaque boucle s'arrête après ce nombre d'itérations et produit un paragraphe « … et N autres » (style `more`).
- **`template_errors(spec, project) -> list[TemplateError(path, message)]`** : type ou propriété inconnus, source inconnue, `of` absent ou incompatible avec la nature de la variable (par exemple `downstream` d'un document), variable masquant une variable de même nom, variable ou champ hors de portée, attribut inconnu, document ou lien inconnu, expression régulière invalide, opérateur inconnu, niveau de titre hors limites, imbrication excessive, image introuvable, section prédéfinie invalide (`spec_errors` de la section). `spec_errors` y ajoute ces erreurs pour un rapport conçu.

[Source] AL_REQTRACK_FR_0310_a

[Exigence] SDD_REQTRACK_FR_0810_a : Rendus des rapports conçus

Les rendus traitent `ReportData.blocks` quand il est présent :
- **HTML** : feuille de style complétée par les variables CSS `--font`, `--font-size`, `--accent` et `--th` (en-tête de tableau), et par `@page` (format, orientation, marges) ; page de garde REQTRACK (titre, logo, en-tête) ou page du modèle ; sommaire à ancres ; titres `h1` à `h6` numérotés ; fiche en `<dl class="fields">` en grille ; paragraphes de style en classes (`note`, `alert`, `quote`, `bullet`, `caption`, `more`) ; colonnes en grille CSS ; section paysage en page nommée (`@page landscape`) ; saut de page `break-before: page` ; lignes colorées par les classes `st-*` ; attribut `data-path` sur chaque bloc.
- **DOCX** : format, marges et orientation de la section ; en-tête et pied de page à champs, `{page}` et `{pages}` devenant les champs `PAGE` et `NUMPAGES` ; page de garde REQTRACK ou du modèle ; sommaire par un champ `TOC \o "1-N" \h` (N : `page.toc_depth`) dont le résultat provisoire liste les titres, avec `w:updateFields` dans les réglages ; titres numérotés dans leur texte ; fiche en tableau à deux colonnes (3,5 cm, libellés ombrés) ; tableaux au style choisi (`grid` : `Table Grid` ; `bands` : lignes alternées ; `plain` : bordures horizontales), largeurs de colonnes en `tblGrid`, ligne d'en-tête répétée ; colonnes en tableau sans bordure ; section paysage par `add_section(NEW_PAGE)` puis retour à l'orientation de la page ; contenu riche par `_rich_blocks` ; styles de paragraphe « Encadré note » et « Encadré alerte » créés au besoin (fond et bordure gauche) ; police, taille et couleur d'accent appliquées aux styles `Normal`, `Heading 1` à `Heading 6` et `Title` ; pour tenir sur un grand projet, les paragraphes et les tableaux sont insérés directement avant le `sectPr` final du corps (au lieu d'une recherche à chaque ajout), le style d'un bloc est résolu une fois puis mis en cache, et la largeur utile de la section est calculée une fois par section.
- **XLSX** : feuille « Rapport » d'une ligne par bloc (en-tête REQTRACK et logo si page de garde, sommaire à liens internes, titres en gras et en couleur avec retrait selon le niveau, fiches en deux colonnes, paragraphes, renvoi vers la feuille de chaque tableau) ; chaque nœud `table` a une feuille, qui réunit les lignes de toutes ses itérations derrière une colonne « Contexte » (titre englobant) ; chaque tableau d'une section prédéfinie garde sa feuille ; en-tête, filtres, volets figés et remplissages par statut ; mise en page d'impression de chaque feuille (`page_setup.orientation`, `paperSize`, `fitToWidth`), en-tête et pied de `page` (`{page}` et `{pages}` devenant `&P` et `&N`).

[Source] AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0310_a

[Exigence] SDD_REQTRACK_FR_0840_a : Modèle de document Word

`reports/doc_template.py`, sans tkinter :
- **Résolution** : `effective_template(project, spec, override=None) -> Path | None` : `override` (`"none"` ou chemin) l'emporte, puis `spec.page.template` (`none` ou chemin relatif au projet), puis `settings.report_template` ; `"project"` ou vide renvoie au projet.
- **Lecture** : `load_template(path) -> DocTemplate` lit le fichier une fois en mémoire (lecture seule). Pour un `.dotx`, le type de contenu du document principal (`[Content_Types].xml`) est remplacé en mémoire par celui d'un `.docx`. Fichier absent, illisible ou non Word : `ReportError`. `DocTemplate` porte `path`, `data`, `cover_size` (nombre d'éléments de corps de la page de garde), `cover_section` (la page de garde finit par un saut de section), `fields` (champs relevés dans la page de garde, les en-têtes et les pieds), `styles` (`{nom: StyleInfo(name, type, builtin)}`), `fonts` (corps, titres), `heading_colors` (niveaux 1 à 4), `table_header_fill`, `accent`, `page` (format et marges de la dernière section), `has_header`, `has_footer`, `has_logo`, et `summary()`.
- **Page de garde** (`cover_end(body)`) : parcours des enfants du corps jusqu'à la première rupture : saut de page `w:br w:type="page"` dans un paragraphe (le paragraphe est gardé, tronqué au saut), paragraphe portant `w:pageBreakBefore`, directement ou par son style et ses styles de base (exclu), paragraphe portant un `w:sectPr` (gardé, `cover_section` vrai). Sans rupture, tout le corps ; corps vide : pas de page de garde.
- **Thème** : les polices `w:rFonts@w:asciiTheme` (`minorHAnsi`, `majorHAnsi`) et les couleurs `w:color@w:themeColor` (`accent1`…, `text2`…) sont résolues par `word/theme/theme1.xml` (`a:fontScheme`, `a:clrScheme`).
- **Champs** : `template_values(result, spec, header)` donne `report.title`, `report.author`, `report.name`, `project.name`, `project.version`, `project.description`, `date` et `documents`. `replace_fields(document, valeurs) -> list[inconnus]` traite chaque paragraphe du corps, des tableaux, des zones de texte (`w:txbxContent`) et des en-têtes et pieds de chaque section (première page, pages paires, par défaut) : le texte des runs est recomposé, chaque champ est remplacé dans le premier run qu'il touche, dont la mise en forme est gardée, et retiré des runs suivants. Un champ de forme `{mot}` ou `{mot.mot}` inconnu reste tel quel et devient un avertissement.
- **Styles** : `style_for(tpl, page, clé, niveau)` rend le style du modèle associé à un type de bloc : correspondance `page.styles`, sinon premier nom trouvé, sans tenir compte de la casse, parmi les candidats (`heading1` : « Heading 1 », « Titre 1 » ; `caption` : « Caption », « Légende » ; `note` : « Encadré note », « Note » ; `alert` : « Encadré alerte », « Alerte » ; `table` : « Tableau REQTRACK », « Table Grid », « Grille du tableau » ; `fields` : « Fiche », puis le style de tableau…), sinon `None` (mise en forme REQTRACK).
- **DOCX** : `open_document(tpl, valeurs, avertissements)` ouvre une copie en mémoire, retire du corps tout ce qui suit la page de garde sauf le dernier `w:sectPr`, remplace les champs, puis ajoute un saut de page (à la fin de son dernier paragraphe) si la page de garde ne finit pas par un saut de section ; les champs inconnus vont dans `avertissements`. Le rendu y ajoute le contenu avec les styles du modèle ; les fonds de statut des lignes sont gardés ; l'en-tête et le pied du modèle l'emportent sur ceux de `page`. Un rapport à sections part aussi de ce document : titres et tableaux aux styles du modèle, sans la page d'en-tête REQTRACK.
- **HTML** : `css_vars(tpl)` (polices, taille, couleurs des titres, accent, fond d'en-tête de tableau) et `cover_html(tpl, valeurs)` : paragraphes avec le style de titre et de sous-titre, gras, italique, couleur et taille, tableaux, images en `data:`, logo de l'en-tête de première page s'il existe.
- **XLSX** : `cover_rows(tpl, valeurs)` (texte, gras, taille, cellules d'un tableau) et `cover_image(tpl)` donnent la feuille « Page de garde », placée en tête ; les en-têtes de tableau prennent la couleur et la police du modèle.
- **Création** : `create_template(path)` écrit par la garde un modèle de départ produit par python-docx, au format A4 avec des marges de 20 mm : page de garde (cadre du logo, `{report.title}` en style `Title`, `{project.name} — version {project.version}`, tableau Auteur / Date / Documents, saut de page) ; styles `Heading 1` à `Heading 4` en couleur, « Encadré note », « Encadré alerte », `Caption` (« Légende » dans Word en français), styles de tableau « Tableau REQTRACK » (première ligne en couleur d'accent) et « Fiche » ; en-tête `{report.title}` et pied « Page / Pages » absents de la première page (`w:titlePg`) ; une seconde page qui explique l'usage du modèle.
- **Validation** : `validate_project` avertit (`val.template_missing`, `val.template_invalid`) d'un `settings.report_template` absent, ou qui n'est pas un paquet Word (`word/document.xml`), sans bloquer l'analyse ; le cœur n'important pas les rapports, ce contrôle n'ouvre pas le modèle.

[Source] AL_REQTRACK_FR_0310_a, AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0020_a

[Exigence] SDD_REQTRACK_FR_0620_a : Section graphe des documents, colonnes section et révisions

La section `documents_graph` produit :
- le tableau des liens : aval, amont, nature, couverts, total, taux ;
- le tableau des documents modificateurs ;
- `Section.figure`, image SVG de `graph_svg`, que seul le rendu HTML insère (balise `<figure>`).

Les constructeurs d'éléments ont deux colonnes supplémentaires :
- `section` ;
- `revisions` (« n (auteurs) »).

`Filters.section_regex` filtre les éléments sur leur section.

[Source] AL_REQTRACK_FR_0270_a, AL_REQTRACK_FR_0260_a, AL_REQTRACK_FR_0250_a

[Exigence] SDD_REQTRACK_FR_0730_a : Contenu riche et présentation des documents dans les rapports

`reports/model.py` :
- `RichText(str)` : chaîne égale à `flat_text(element)`, qui porte les blocs (`blocks`) et le magasin d'images (`store`) ;
- `FlowHeading(level, text)` et `FlowElement(element_id, title, text: str | RichText, details: list[tuple[str, str]], status)` ;
- `Section.flow: list[FlowHeading | FlowElement]`.

La colonne `text` vaut une `RichText` pour un élément qui a un contenu riche, sinon le texte comme avant. `make_table` conserve les `RichText`.

Rendus du contenu riche :
- HTML : `<table class="rich">` (fusions par `colspan` et `rowspan`, lignes d'en-tête en `<th>`) et `<img src="data:…;base64,…" alt=…>`, largeur limitée à celle de la page ; une image en ligne (`img.inline`) reste dans le texte de sa ligne ;
- DOCX : dans une cellule, paragraphes, tableau imbriqué (`cell.add_table`, fusions par `merge`) et images (`run.add_picture`, largeur réduite à 15 cm, ou à la largeur de la colonne pour une cellule) ; une image en ligne est un run du paragraphe de sa ligne, entre les runs de texte ;
- XLSX : texte de `flat_text`.

Le contenu d'une cellule d'un tableau d'élément est rendu bloc par bloc (`cell_blocks`), dans son ordre, dans les trois formats.

Un format non affichable (EMF, WMF, SVG…) ou une image absente du magasin est remplacé par le texte « [image non affichable : nom (format)] ».

Section `document` (`build_document`, options `attributes` et `status`, booléens vrais par défaut) : pour chaque document de la section, dans l'ordre du projet, un `FlowHeading` de niveau 0 au nom du document, puis le parcours de `document_outline` : un `FlowHeading` par titre, un `FlowElement` par élément (attributs, statut V&V ou verdict, dérivation si elle n'est pas « tracé ») ; un élément portant un titre prend la place de ce titre. Rendus :
- HTML : titres `h3` à `h6` selon le niveau, éléments en blocs encadrés colorés selon leur statut ;
- DOCX : `Heading 2` à `Heading 9`, identifiant et titre en gras, contenu riche, détails en petits caractères ;
- XLSX : une feuille, une ligne par titre ou élément (niveau, identifiant ou numéro, titre, texte, détails).

Le rapport type `presentation_documents` contient cette seule section ; le paramètre `documents` en restreint les documents.

[Source] AL_REQTRACK_FR_0120_a, AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0290_a

[Exigence] SDD_REQTRACK_FR_0780_a : Section, rapport type et ligne de commande de la conformité

Section `conformity` (`build_conformity`), colonnes `doc, id, title, expected, agreed, gap, comment, date, vstatus, justification` et préfixe `attr:` (par défaut `id, title, expected, agreed, gap, vstatus, comment, justification`), filtres des éléments et tri, options `levels` (niveaux convenus retenus, `none` pour les exigences sans accord), `gaps_only` et `landscape` (vrai par défaut). Elle reprend `result.conformity` pour les documents de la section (tous les documents concernés par défaut) :
- un paragraphe par document : exigences, taux de conformité, écarts, exigences sans accord, exigences convenues conformes et vérifiées ;
- un tableau de synthèse (document, niveau, attendu, convenu ; ligne « non renseigné ») ;
- la matrice, une ligne par exigence, de statut `ok` pour le premier niveau, `ko` pour le dernier niveau applicable ou l'absence d'accord, `warn` pour un niveau intermédiaire, sans statut pour le niveau non applicable ; l'écart vaut « oui » ou rien.

Sans matrice configurée, la section contient un seul paragraphe qui le dit. Le rapport type `matrice_conformite` contient cette seule section : page en paysage en DOCX, volets figés et filtres en XLSX comme tout tableau.

`reqtrack analyse` affiche, après les documents modificateurs, un bloc « Conformité » : pour chaque document concerné, le nombre d'exigences, les décomptes par niveau convenu, les exigences sans accord, le taux et les écarts. Le modèle de `reqtrack init` comporte un exemple commenté de la clé `conformity`.

[Source] AL_REQTRACK_FR_0120_a, AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0150_a, AL_REQTRACK_FR_0300_a

### 3.9 Ligne de commande

[Exigence] SDD_REQTRACK_FR_0420_a : Commandes

`cli.main(argv=None) -> int`, option globale `--verbose`. `main` appelle d'abord `robust_output()`. Redirigées vers un fichier ou un tube, la sortie standard et la sortie d'erreur sont alors écrites en UTF-8 : sous Windows, Python écrirait sinon en cp1252, que l'exécutable ignore `PYTHONIOENCODING` ou non, et un caractère venu d'un document, comme « ≥ », interromprait la commande. Sur un terminal, l'encodage est conservé avec remplacement des caractères non représentables. Un flux absent (exécutable fenêtré) est ignoré. `analyse PROJET [--no-cache] [--fail-on error|warning|info|never] [--quiet] [--view VUE]` : avec `--view`, analyse la vue (`apply_view`) et affiche après la ligne du projet la ligne « Vue : NOM (conditions) — description » ; affiche par lien la couverture, suivie, pour un groupe de plusieurs documents aval (`coverage_groups`), de la ligne `A + B>amont` de leur couverture combinée, puis le nombre d'anomalies par sévérité. `report PROJET (--preset NOM | --spec FICHIER | --name NOM) [--format F] [-o SORTIE] [--param clé=valeur] [--no-cache] [--view VUE] [--template MODÈLE | --no-template]` (`--view` remplace la vue de la spécification ; sortie par défaut : `output` de la spécification, relatif au répertoire du projet ; `--format` prioritaire sur le format de la spécification ; paramètre inconnu refusé ; `--template` remplace le modèle de document, `--no-template` le désactive ; les avertissements de la génération sont écrits sur la sortie d'erreur). `presets`. `init FICHIER`. `junit2md XML -o SORTIE --id-pattern REGEX [--title T] [--version V] [--date D] [--force] [--project PROJET] [--template FICHIER]` (`--template` : gabarit d'entrée lu dans un fichier ; avec `--project`, les documents déclarés du projet sont protégés par la garde, même avec `--force`). `snapshot PROJET -o FICHIER`. `diff PROJET INSTANTANÉ`. `library [PROJET]` : pour chaque bibliothèque du projet puis pour la bibliothèque standard (seule si aucun projet n'est donné), nom, version et fichier ; ses types avec rôle, paramètres et valeurs par défaut ; ses vérifications avec nature, sévérité et description ; erreurs de chargement et noms masqués. `gui [PROJET]` lance l'IHM (`gui.app.main`), également installée comme commande `reqtrack-gui`. `analyse` affiche aussi la ligne « Vérifications : n active(s), m désactivée(s) » suivie des noms des vérifications désactivées. `reqtrack --version` affiche `reqtrack <version>`, où la version est `reqtrack.__version__`, seul numéro de version du code, repris à l'identique par `pyproject.toml` ; la boîte Aide › À propos de l'IHM l'affiche aussi. Codes : 0, 1 si anomalie de sévérité au moins égale au seuil, 2 sur `ReqtrackError` ou argument invalide (message sur la sortie d'erreur).

[Source] AL_REQTRACK_FR_0150_a, AL_REQTRACK_FR_0310_a, AL_REQTRACK_FR_0320_a

### 3.10 Interface graphique

[Exigence] SDD_REQTRACK_FR_0430_a : Application et exécuteur

`App(tk.Tk)` : menus Fichier (Nouveau, Ouvrir, Récents, Enregistrer, Enregistrer sous, Quitter), Analyse (Lancer F5, Annuler, Sans cache), Rapports, Outils (Instantané, Comparer, Importer/Exporter types, JUnit → Markdown, Thème de l'interface), Aide ; barre d'outils ; `ttk.Notebook` ; barre d'état (`ttk.Label` et `ttk.Progressbar`). Le `ttk.Notebook` est placé dans un `widgets.VScrollFrame` : un `tk.Canvas` qui porte le contenu, et un `ttk.Scrollbar` vertical à droite de la fenêtre, affiché seulement quand le contenu dépasse. Le contenu prend la largeur visible et une hauteur égale au plus grand de la hauteur visible et de la hauteur demandée par l'onglet affiché, barre des onglets comprise (`App.content_height`) ; cette hauteur est recalculée au redimensionnement, au changement d'onglet et à l'ouverture d'un projet. L'ascenseur n'apparaît donc que si la fenêtre est plus basse que le contenu ne le demande, et les listes gardent alors leur nombre de lignes. La molette (`<MouseWheel>`, `<Button-4>`, `<Button-5>`) fait défiler le contenu, sauf au-dessus d'un widget qui défile lui-même (liste, arbre, texte, canevas, liste déroulante) ou d'une autre fenêtre, qui gardent leur molette. Une seule liaison de la molette est posée par interpréteur : elle remonte du widget visé jusqu'au plus proche `VScrollFrame` qui a un ascenseur, et s'arrête à sa fenêtre ; chaque cadre s'inscrit à sa création et se retire à sa destruction, si bien que les liaisons ne s'accumulent pas à l'ouverture des fenêtres. Un cadre sans hauteur imposée laisse, quand l'ascenseur est affiché, son contenu à la hauteur qu'il demande : un message d'erreur qui l'agrandit met à jour la zone de défilement. `see(widget)` amène un widget du contenu en vue. `AnalysisWorker` exécute `analyse` dans un `threading.Thread` démon et dépose dans une `queue.Queue` des messages `("progress", pct, msg)`, `("done", result)`, `("error", exc)` ; `App._poll()` vide la file toutes les 100 ms via `after`. Annulation par `threading.Event`. L'analyse porte sur une copie profonde du projet : l'édition reste possible pendant l'analyse. À la fin, seul l'onglet visible est rafraîchi ; les autres sont marqués « à rafraîchir » et le sont à leur affichage. `TaskWorker` exécute de la même façon les autres traitements longs (génération de rapport, essai d'un type, chargement d'un document dans le testeur, conversion JUnit), avec des fonctions de rappel en cas de succès ou d'échec. Les boîtes de dialogue passent par une façade `Dialogs` remplaçable dans les essais. Pour les sélecteurs de fichier, la façade ne transmet que les options renseignées (`filetypes`, `initialdir`, `initialfile`, `defaultextension`) : tkinter refuse un filtre `None`, et un sélecteur sans filtre levait auparavant une exception au lieu de s'ouvrir. Une exception levée dans un rappel de l'interface passe par `App.report_callback_exception` : trace complète dans le journal, puis message « Erreur inattendue de l'interface » ; si l'affichage de ce message échoue à son tour, l'erreur est seulement journalisée. Aucune erreur n'est ainsi silencieuse, y compris dans l'exécutable Windows sans console. Fermeture avec projet modifié : confirmation. Taille initiale : `default_geometry(largeur, hauteur)` ramène 1280 × 800 à l'écran, sans descendre sous la taille minimale 900 × 600. Réactivité pendant un traitement : tant qu'un exécuteur travaille, l'intervalle de bascule du GIL est réduit (`FAST_SWITCH_S`, 0,5 ms, restauré à la fin du dernier fil) pour que le fil de l'interface reprenne la main aussitôt après chaque appel à Tcl. Pendant ce temps, les objets existant au démarrage du premier fil (IHM, projet, résultat précédent) sont gelés par `gc.freeze()` puis dégelés à la fin du dernier fil. Une collecte complète du ramasse-miettes, qui garde le GIL, ne parcourt ainsi que les objets créés par l'analyse : la pire pause mesurée passe de 163 ms à 4 ms. Le modèle ne forme pas de cycles, donc un objet gelé devenu inutile reste libéré par le comptage de références. Chaque fil d'exécution abaisse sa propre priorité (`system.lower_thread_priority`) : quand le processeur est disputé, l'interface et le serveur de fenêtres passent devant le travail de fond ; `_poll` n'affiche que le dernier avancement reçu ; les barres de défilement sont reliées à leur widget par des commandes Tcl (`widgets.link_scroll`), sans rappel Python.

Copie des identifiants : `widgets.IdCopy(tree, id_of, menu=None)` équipe un `ttk.Treeview`. `id_of(iid)` rend l'identifiant de l'élément d'une ligne, ou `None` (titre, document, lien) ; par défaut, la valeur de la colonne `id`. `ids(items)` rend les identifiants des lignes données, sinon de la sélection, dans l'ordre d'affichage et sans doublon ; `copy(items)` les place dans le presse-papiers, un par ligne (`widgets.copy_text` : `clipboard_clear` puis `clipboard_append`), et affiche dans la barre d'état « Identifiant copié : X » ou « N identifiants copiés » (`App.set_status`, si la fenêtre racine l'offre). Ctrl+C (`<Control-c>`, `<Control-C>`) copie la sélection. Un clic droit sélectionne d'abord la ligne visée si elle ne l'est pas, puis ouvre le menu contextuel : celui de `IdCopy`, ou le menu propre de la vue (`menu`), qui reçoit en tête l'article « Copier l'identifiant », « Copier les identifiants (N) » pour plusieurs, grisé sans identifiant (`update_menu`). Identifiant d'une ligne, par vue : Éléments, `key_of` (un document n'en a pas) ; panneau des anomalies de l'onglet Éléments et onglet Anomalies, l'élément de l'anomalie ; Document, l'élément d'un nœud du plan (`node_of`) ; Couverture, `key_of` (éléments amont, aval et dérivés) ; Impact, `key_of` des deux arbres et clés des listes de la comparaison ; Conformité, colonne `id` de la matrice et éléments de la justification (`just_of`) ; essai d'un type, colonne `id`. Ces listes acceptent la sélection multiple (`selectmode="extended"`). Matrice : un clic droit sur une cellule propose de copier l'identifiant amont, l'identifiant aval ou les deux ; sur l'en-tête d'une ligne ou d'une colonne, son identifiant (`MatrixTab.ids_at(x, y)`, `copy_ids(ids)`).

Copie des lignes complètes : `IdCopy(tree, id_of, rows=True)`, utilisé par l'onglet Anomalies et le panneau des anomalies de l'onglet Éléments. Ctrl+C copie alors les lignes sélectionnées (`copy_rows`) : pour chacune, les valeurs des colonnes affichées (`columns()` : `displaycolumns`, sinon `columns`, précédées de `#0` si l'arbre montre sa colonne d'arbre), séparées par des tabulations, tabulations et sauts de ligne des valeurs remplacés par une espace (`clean_cell`), une ligne par ligne dans l'ordre d'affichage (`lines(items, headers)`). Le menu contextuel propose, dans l'ordre : « Copier la ligne » ou « Copier les lignes (N) » (Ctrl+C) ; « Copier avec les en-têtes », qui ajoute en tête la ligne des libellés de colonnes, sans la flèche de tri (`headers()`, `SORT_ARROWS`) ; l'article de copie des identifiants ; un séparateur ; « Tout sélectionner » (Ctrl+A, `select_all` : lignes de premier niveau). Les articles sont grisés quand il n'y a rien à copier ou à sélectionner. La barre d'état confirme « 1 ligne copiée » ou « N lignes copiées ». La sélection d'une plage par Maj-clic et d'une ligne isolée par Ctrl-clic est celle de la classe `Treeview` en mode `extended` (`ttk::treeview::Select … extend` et `toggle`, ce dernier repris par `install_tree_expand` hors du signe d'ouverture).

Dépliage d'une arborescence : `widgets.install_tree_expand(widget)`, appelée par `App`, par `ScrolledTree` et par le concepteur de rapport ; installée une fois par interpréteur, lie `<Control-Button-1>` à la classe `Treeview`, ce qui vaut pour tous les arbres de l'application, ceux du concepteur de rapport compris. Une liaison physique l'emporte sur l'événement virtuel `<<ToggleSelection>>` de la même classe. Sur le signe d'ouverture d'un nœud qui a des enfants (`identify_element` se terminant par `indicator`), `set_open_all(tree, item, flag)` applique l'état contraire de celui du nœud au nœud, à ses voisins de même parent et à tous leurs descendants, en profondeur d'abord et sans récursion Python. Pour ouvrir un nœud, elle lui donne le focus puis émet `<<TreeviewOpen>>` avant `item(open=True)`, comme `ttk::treeview::OpenItem` : les vues qui remplissent leurs nœuds à l'ouverture (Éléments, Couverture) les remplissent, et les enfants sont relus après l'événement. Pour fermer, elle émet de même `<<TreeviewClose>>` (le concepteur de rapport retient ainsi les blocs repliés). Le focus revient enfin au nœud cliqué, et la liaison rend `break`. Ailleurs, la sélection est basculée comme d'ordinaire, par le script de `<<ToggleSelection>>` relu à l'installation.

[Source] AL_REQTRACK_FR_0160_a

[Exigence] SDD_REQTRACK_FR_0440_a : Onglet Projet

Champs nom, version, description, case « propager les statuts » ; `ttk.Treeview` des documents (alias, type, chemin, nombre d'éléments, état) avec boutons Ajouter (sélection de fichier), Modifier, Paramètres, Adapter le type (FR_0670), Supprimer, Ouvrir, Voir les éléments ; le sélecteur de « Ajouter » et le bouton « … » du dialogue de document sont filtrés par `widgets.document_filetypes()` : « Documents pris en charge » (toutes les extensions de `extractors.supported_extensions()`, modules d'extension compris), une entrée par extracteur, puis « Tous les fichiers » ; le dossier initial est celui du fichier courant, résolu par rapport au dossier du projet, sinon le dossier du projet ; le chemin choisi est enregistré relatif au projet par `portable_path` (un chemin relatif saisi s'entend par rapport au dossier du projet, jamais par rapport au répertoire courant) ; `Treeview` des liens (aval, nature, amont) avec ajout par listes déroulantes, qui s'ouvrent vers le haut : `widgets.open_upward(combo)` marque la liste, et `ttk::combobox::PlacePopdown`, redéfinie une fois par interpréteur, place la liste d'un champ marqué au-dessus du champ, ou dessous s'il n'y a pas la place au-dessus dans l'écran ; les autres listes gardent le placement de Tk ; liste des types avec Nouveau, Éditer, Dupliquer, Supprimer. Les boutons d'une liste sont placés avant elle et restent visibles quelle que soit la largeur de la fenêtre ; les listes des liens et des types occupent chacune la moitié de la largeur. Le champ « Modèle de rapport par défaut » (`settings.report_template`) est suivi des boutons Parcourir (filtre `.docx` et `.dotx`, chemin enregistré par `portable_path`), « Créer un modèle… » (`doc_template.create_template` vers un fichier choisi, puis le champ est renseigné) et Ouvrir (`system.open_file`) ; un résumé du modèle (`DocTemplate.summary()`) ou son erreur de lecture s'affiche sous le champ. API : `set_report_template(path)`, `create_report_template(path)`.

[Source] AL_REQTRACK_FR_0170_a, AL_REQTRACK_FR_0310_a

[Exigence] SDD_REQTRACK_FR_0450_a : Éditeur de type de document

`DocTypeEditor(tk.Toplevel)` modal : nom, rôle, extracteur et options ; champs d'expression `RegexField` (Entry + cases d'options + voyant de validité mis à jour à chaque frappe avec message d'erreur et position) pour début, fin, zone, révision ; listes éditables des lignes ignorées, des références (nom, expression, élément de liste, nature) et des attributs (nom, expression, multiple, séparation) ; attribut verdict, table des verdicts, attribut date (options d'extraction et table des verdicts éditées en mapping YAML d'une ligne, `flow_mapping` et `inline_mapping` ; une clé ou une valeur qui ne se relirait pas à l'identique, telle que `{{succes}}`, `N/A` ou une clé vide, est écrite entre apostrophes) ; case « S'arrêter au titre suivant » (`ElementRule.stop_at_heading`) ; bouton « Essayer sur un document » affichant les éléments capturés, le plan obtenu (titres avec leur niveau et leur numéro) et les erreurs ; OK refusé tant qu'une expression est invalide. Pages : « Général » (champs ci-dessus et lignes ignorées), « Références », « Attributs », « Paramètres », « Structure » (expression de titre, expression de numérotation, séparateurs de niveaux, niveau maximal de 1 à 9 ; une structure laissée aux valeurs par défaut n'est pas enregistrée), « Essai ». Les pages « Général », « Références » et « Attributs » sont chacune dans un `VScrollFrame` : si la fenêtre est trop basse pour elles, un ascenseur apparaît, et choisir une règle dans une liste amène son formulaire en vue ; à 980 × 720, les pages « Références » et « Attributs » (liste de 8 lignes) tiennent sans ascenseur.

Chaque liste de règles (`RuleList` : lignes ignorées, références, attributs, paramètres) a sa liste et, dessous, le formulaire de la règle choisie, avec les boutons Ajouter, Dupliquer, Appliquer, Supprimer, Monter et Descendre :
- `current` est l'indice de la règle chargée dans le formulaire ; chaque action resélectionne sa ligne (la ligne modifiée, ou la nouvelle ligne pour Ajouter et Dupliquer) ;
- « Dupliquer » (`duplicate(index)`) insère une copie juste après la règle (`dataclasses.replace`), nommée `<nom>_copie` rendu unique par `unique_name` (`gui/widgets.py`) ; une ligne ignorée, sans nom, est copiée telle quelle ; la copie est sélectionnée et son nom reçoit le focus, texte sélectionné ;
- une modification en cours (`pending()` : formulaire différent de la règle chargée) est appliquée par `commit()` au changement de ligne et à OK ; si elle est invalide, le message s'affiche sous le formulaire, l'ancienne ligne est resélectionnée, et OK est refusé après avoir affiché la page de la liste en cause ;
- « Ajouter » crée une nouvelle règle à partir du formulaire, sans modifier la règle chargée ;
- un double clic sur une ligne la charge et donne le focus au champ Expression (au nom pour un paramètre) ;
- dans un formulaire vierge, une expression vide donne un voyant gris sans message (`RegexField(quiet_empty=True)`) ; l'ajout d'une règle vide reste refusé. `trial_capture` utilise `capture_document` et renvoie aussi les titres retenus. Comme tout `ModalDialog`, les boutons OK et Annuler sont placés en premier en bas de la fenêtre : ils restent visibles quelle que soit la taille du contenu.

[Source] AL_REQTRACK_FR_0170_a

[Exigence] SDD_REQTRACK_FR_0460_a : Onglet Vérifications

`Treeview` des vérifications (nom, active : « ✓ » ou « — », origine, type, sévérité, documents) ; une vérification désactivée est grisée. La sélection est multiple. « Activer / désactiver » inverse l'état des vérifications sélectionnées : toutes sont activées si l'une d'elles est désactivée, sinon toutes sont désactivées (`set_enabled(indices, flag)`). La case « Active » du formulaire donne l'état enregistré par « Appliquer » ou « Nouveau ». Le projet est alors marqué modifié, les vérifications restant enregistrées avec leurs réglages. Formulaire dynamique construit d'après le descripteur de paramètres déclaré par chaque type de vérification du registre. « Depuis une bibliothèque… » choisit une vérification générique (description affichée) : le formulaire est prérempli de ses paramètres, sa nature est figée, et seuls les paramètres et la sévérité modifiés sont enregistrés comme redéfinitions (`use`). « Copier dans le projet » remplace une vérification `use` par sa vérification concrète. La liste des documents visés suit les modifications de l'onglet Projet (`App.project_edited` appelle `project_edited()` des autres onglets) en conservant la sélection.

[Source] AL_REQTRACK_FR_0170_a

[Exigence] SDD_REQTRACK_FR_0470_a : Onglet Éléments

`Treeview` arborescent document → élément (colonnes id, titre, anomalies, localisation, nb références, dérivation, statut V&V) ; filtre regex sur id/titre/texte (erreur de syntaxe signalée en rouge, filtrage différé de 300 ms), liste déroulante de filtre par dérivation et case « Avec anomalie » ; panneau de détail `tk.Text` en lecture seule (texte, attributs, dérivation et justification de dérivation, références amont avec statut, éléments aval) ; menu contextuel : ouvrir le document, voir l'impact.

Anomalies, d'après `checks.issues_by_element`, calculé une fois par résultat :
- la colonne « Anomalies » donne le décompte par sévérité, par exemple « 1 E · 2 A » ;
- la ligne d'un élément reçoit la marque `issue_error` (fond rouge clair) ou `issue_warning` (fond orange clair) selon sa plus grave anomalie, la couleur du texte restant celle du statut V&V ou de la dérivation ;
- le nœud d'un document reçoit la marque de la plus grave des anomalies de ses éléments, modificateurs compris, et de ses anomalies de niveau document, avec leur décompte.

La sélection est multiple (`selectmode="extended"`). Sous le détail, dans un `PanedWindow` vertical, le panneau des anomalies (`ScrolledTree` : sévérité, code, élément, message, localisation, colorés comme l'onglet Anomalies) liste les anomalies des éléments sélectionnés. Pour un nœud de document, il liste celles du document et de ses éléments. Un double clic sur une anomalie sélectionne son élément, ou affiche son document. Le panneau accepte la sélection multiple (`selectmode="extended"`) et copie ses lignes complètes (`IdCopy(…, rows=True)`, SDD_REQTRACK_FR_0430_a). Méthodes pilotables : `issue_rows()`, `select_keys(keys)`, `set_filter(issues_only=…)`.

[Source] AL_REQTRACK_FR_0180_a

[Exigence] SDD_REQTRACK_FR_0480_a : Onglet Couverture

`Treeview` lien (avec taux) → élément amont → éléments aval couvrants ; étiquettes de couleur vert (couvert), rouge (non couvert) et violet (élément aval dérivé, listé sous un nœud « Dérivés » du lien) ; case « uniquement non couverts ». `coverage_entries(result)` donne les nœuds dans l'ordre : chaque lien, puis, après les liens d'un groupe de plusieurs documents aval, le nœud `A + B>amont` de leur couverture combinée, dont chaque élément amont liste les éléments aval de tous les documents du groupe (sans nœud « Dérivés », présent sous chaque lien). Le tableau de bord ouvre ce nœud par son libellé.

[Source] AL_REQTRACK_FR_0180_a

[Exigence] SDD_REQTRACK_FR_0490_a : Onglet Matrice

Liste déroulante du lien ; `tk.Canvas` avec barres de défilement dont seules les cellules visibles sont dessinées (virtualisation recalculée sur défilement et redimensionnement) ; en-têtes de lignes et colonnes figés ; cellule marquée d'une croix si l'arête existe ; infobulle avec les identifiants ; menu contextuel de copie des identifiants d'une cellule ou d'un en-tête (SDD_REQTRACK_FR_0430_a).

[Source] AL_REQTRACK_FR_0180_a

[Exigence] SDD_REQTRACK_FR_0500_a : Onglet Cycle en V

Niveau d'un document d'exigences = longueur du plus long chemin `couvre` vers une racine ; dessin sur `tk.Canvas` : documents d'exigences sur la branche gauche descendante par niveau, documents de test à droite à la hauteur du niveau qu'ils vérifient, rapports de résultat à leur droite ; flèches pour les liens ; chaque boîte affiche alias, nombre d'éléments, % couverture, % vérifiées et nombre de dérivés justifiés / non justifiés (en violet), colorée selon le taux ; clic sur une boîte : sélection du document dans l'onglet Éléments.

[Source] AL_REQTRACK_FR_0180_a

[Exigence] SDD_REQTRACK_FR_0510_a : Onglets Anomalies et Impact

Anomalies : `Treeview` (sévérité, code, document, élément, message, localisation), tri par clic sur l'en-tête, filtres par sévérité et document, double-clic → sélection de l'élément dans l'onglet Éléments. Sélection multiple (`selectmode="extended"` : plage par Maj-clic, Ctrl-clic, Ctrl+A) ; copie des lignes complètes par Ctrl+C et menu contextuel, avec ou sans en-têtes, ou des identifiants des éléments (`IdCopy(tree, id_of, rows=True)`, SDD_REQTRACK_FR_0430_a). Impact : champ de sélection d'élément avec complétion, profondeur maximale, deux `Treeview` (amont, aval) ; section comparaison : choix d'un instantané et listes ajoutés, supprimés, modifiés, impactés.

[Source] AL_REQTRACK_FR_0180_a

[Exigence] SDD_REQTRACK_FR_0520_a : Onglet Testeur regex

Première ligne : champ d'expression avec cases d'options, sur toute la largeur. Seconde ligne : bouton de menu « Charger un document », liste « Extraire comme » et bouton « Copier vers un type de document ». Liste « Extraire comme » (types du projet, tenue à jour par `set_project` et `project_edited`) ; menu « Charger un document » : un article par document déclaré, dans l'ordre du projet (alias, fichier, type ; désactivé et marqué « introuvable » si le fichier manque), extrait avec son type concret (`library.document_type`, paramètres du document instanciés), « Extraire comme » prenant alors le type du document ; puis « Autre fichier… », qui extrait un fichier choisi par le registre d'extracteurs ou, avec un type choisi dans « Extraire comme », avec son extracteur et ses options d'extraction ; menu reconstruit à chaque ouverture ; zone `tk.Text` ; à chaque modification (différée de 300 ms) : correspondance entière surlignée en jaune, chaque groupe nommé avec une couleur d'une palette cyclique ; `Treeview` des correspondances (n°, position, texte, groupes).

[Source] AL_REQTRACK_FR_0190_a

[Exigence] SDD_REQTRACK_FR_0530_a : Onglet Rapports et assistant

Liste des rapports types et personnalisés (colonne « Nature » : « conçu » ou « sections » ; pour un rapport conçu, la colonne des sections donne son nombre de blocs) ; boutons Générer, Nouveau, Modifier, Dupliquer, Supprimer et « Assistant rapide… ». Nouveau (`new_report()`) et Modifier (`edit_report(nom, origine)`) ouvrent le concepteur (SDD_REQTRACK_FR_0820_a) ; un rapport type modifié est enregistré comme rapport du projet, le rapport type restant inchangé. « Assistant rapide… » (`on_wizard`) ouvre l'assistant, qui reste disponible pour les rapports à sections. `ReportWizard(tk.Toplevel)` en quatre étapes : (1) titre, auteur, logo, format, fichier de sortie, modèle de document (celui du projet, un autre ou aucun) ; (2) sections ajoutées depuis la liste des types, réordonnables ; (3) par section : documents, liens, colonnes (cases), filtres, tri ; (4) récapitulatif YAML et aperçu HTML ouvert dans le navigateur. Le résultat est un `ReportSpec` ajouté à `project.reports`. La génération s'exécute dans un fil séparé ; le format produit est celui de l'extension du fichier choisi (`.html`, `.docx`, `.xlsx`), sinon celui du rapport ; elle affiche les avertissements de la génération.

[Source] AL_REQTRACK_FR_0200_a
[Exigence] SDD_REQTRACK_FR_0820_a : Concepteur de rapport

`gui/report_designer.py`, `ReportDesigner(tk.Toplevel)`, fenêtre redimensionnable qui tient dans 1024×768. Ses séparateurs sont placés d'après la taille réelle de la fenêtre, à son affichage puis à chaque redimensionnement : la palette garde sa largeur, la structure 250 pixels jusqu'à une fenêtre de 1024 pixels puis les 2/5 de la largeur supplémentaire, le reste va aux propriétés et à l'aperçu (55 % / 45 % de la hauteur) ; dès que l'utilisateur déplace un séparateur, ses positions sont conservées. Le panneau des propriétés tient dans sa largeur, avec, sous la police de référence, une marge de 32 pixels qui absorbe une police plus large d'environ 7 % (une police plus large en a déjà consommé sa part) : libellés renvoyés à la ligne au-delà de 140 pixels, champs compacts, options des sections prédéfinies par `ParamForm(..., field_width, label_wrap)` :
- **Barre d'outils** : Enregistrer (Ctrl+S), Fermer (confirmation si le rapport a changé depuis son enregistrement), Annuler (Ctrl+Z), Rétablir (Ctrl+Y), Mise en page…, Vérifier, format, « Aperçu HTML », Générer….
- **Palette** (`ScrolledTree`, largeur ajustée au plus long libellé, de 160 à 220 pixels) : catégories Boucles (une entrée par source), Conditions, Contenu, Mise en page, Prédéfinies (une entrée par type de `SECTION_BUILDERS`). Un double clic insère le bloc après la sélection, ou dans le conteneur sélectionné.
- **Structure** (`ScrolledTree`) : racine « Rapport », puis un nœud par bloc avec un pictogramme et un résumé (« Pour chaque élément e de d », « Si e.vstatus est Échec »…), couleurs par catégorie (boucle bleue, condition violette, mise en page brune, prédéfinie verte). Chaque condition porte un pseudo-nœud « Sinon » de chemin `<condition>.else`, qui reçoit les blocs de la branche `else`. Un bloc inséré ou déposé dans des colonnes est enveloppé dans une colonne de largeur 50. Un bloc inséré est prérempli selon la portée : titre de niveau égal à la profondeur des boucles englobantes, texte `{e.id} : {e.title}` pour une variable d'élément, `{d.alias} — {d.title}` pour une variable de document, sinon le champ par défaut de la variable la plus proche.
- **Glisser-déposer** depuis la palette ou dans la structure : `drop_target(chemin, fraction)` donne la cible `(conteneur, index, mode)` d'après la position verticale dans la ligne (tiers haut : avant ; tiers bas : après ; milieu d'un conteneur : dedans), signalée par une ligne d'insertion orange et une vignette qui suit le pointeur ; `drop(source, chemin, fraction)` l'applique. Un déplacement d'un bloc dans ses propres descendants est refusé, et la barre d'état l'indique en rouge ; un déplacement vers la même place n'ajoute pas d'étape d'annulation.
- **Barre de la structure** : menu « + Ajouter » (catégories de la palette), menu « Actions » (couper, copier, coller, dupliquer, supprimer, monter, descendre, envelopper dans une boucle, une condition, une section ou des colonnes), boutons Supprimer, Monter, Descendre. Le même menu « Actions » sert de menu contextuel, complété d'une cascade d'insertion. Raccourcis Suppr, Ctrl+C, Ctrl+X, Ctrl+V, Ctrl+D, Ctrl+Z et Ctrl+Y. Un bloc en erreur est en rouge ; une infobulle donne l'erreur, et le message s'affiche aussi en rouge sous ses propriétés.
- **Propriétés** : formulaire construit d'après `NODE_TYPES` : listes déroulantes (source, variable de `of`, opérateur, champ, style, niveau), champs de texte avec bouton « + Champ » (forme courte « {…} » avec infobulle dans les grilles de lignes) ouvrant un menu en cascade par variable, attributs déclarés en sous-menu (`field_choices`), `RegexField` pour les filtres (placés après tri, regroupement et limite), éditeur de lignes `RowEditor` (colonnes d'un tableau, lignes d'une fiche, comparaisons d'une condition) avec ajout, retrait et déplacement. Racine : en-tête du rapport, groupe « Page et apparence » (grisé quand un modèle s'applique), groupe « Modèle de document » (modèle du projet, autre modèle ou aucun ; boutons Créer un modèle… et Ouvrir le modèle ; résumé ; correspondance des styles par listes alimentées par `DocTemplate.style_names` et préremplies par `style_for`). Le modèle lu est gardé en mémoire tant que son chemin et sa date de modification sont inchangés. Chaque modification passe par un `Debouncer` de 300 ms avant l'aperçu.
- **Annulation** : pile d'instantanés `(spec.to_dict(), sélection)` (50 au plus) ; les frappes successives dans un même champ forment une seule étape ; rétablir rejoue la pile inverse.
- **API pilotable** : `insert_node(type, parent_path, index, **props) -> path`, `insert_entry(clé_de_palette, parent_path, index)`, `move_node(path, parent_path, index)`, `remove_node(path)`, `wrap_node(path, type)`, `duplicate_node(path)`, `select(path)`, `set_props(path, **valeurs)` (chemin vide : racine), `undo()`, `redo()`, `drop_target(path, fraction)`, `drop(source, path, fraction)`, `field_choices(path)`, `errors()`, `flush()`, `preview_text()`, `click_preview(index)`, `check()`, `spec()`, `save()`, `generate(path)`, `preview_html()`, `create_template(path)`.
- **Ouverture et enregistrement** : un rapport à sections est converti par `spec_from_sections` en blocs `predefined`, sans perte. Enregistrer remplace la spécification dans `project.reports` (ou l'y ajoute pour un rapport type ou nouveau), marque le projet modifié et laisse la fenêtre ouverte. Annuler ferme la fenêtre, après confirmation s'il reste des modifications non enregistrées.

[Source] AL_REQTRACK_FR_0200_a, AL_REQTRACK_FR_0170_a

[Exigence] SDD_REQTRACK_FR_0830_a : Aperçu du concepteur

`gui/report_preview.py`, `ReportPreview(ttk.Frame)` : un `tk.Text` en lecture seule, rendu par une sous-classe de `RichRenderer` (`gui/rich_view.py`). `render(spec, template)` calcule les blocs par `Engine(result, spec, preview_limit=3)` puis les affiche : page de garde (REQTRACK, ou celle du modèle `template` : texte, champs remplacés, polices et couleurs du modèle, logo en vignette), titres numérotés en tailles décroissantes à la couleur d'accent ou du modèle, fiches et tableaux en grilles de `Label` (lignes colorées par statut), contenu riche, colonnes côte à côte, sauts de page en filet, lignes « … et N autres » en italique. Chaque nœud reçoit sa propre étiquette ; `path_at(index)` rend le chemin du nœud à une position du texte, et un clic sélectionne le bloc correspondant dans la structure ; `highlight(path)` surligne ce que produit le bloc sélectionné. Sans résultat d'analyse, l'aperçu l'indique ; une erreur du moteur s'affiche en rouge. Le calcul ne dépasse pas 200 ms grâce à la limite des itérations : s'il a dépassé ce temps (`duration`, `slow`), les calculs suivants sont confiés à un `TaskWorker` et l'aperçu est remplacé à leur fin. L'affichage procède par tranches de 25 blocs enchaînées par `after` ; `wait()` termine le calcul et l'affichage en cours, et `plain_text()` rend le texte affiché, fenêtres incorporées comprises.

[Source] AL_REQTRACK_FR_0200_a, AL_REQTRACK_FR_0310_a

[Exigence] SDD_REQTRACK_FR_0610_a : Onglets Tableau de bord et Graphe des documents

`DashboardTab`, placé après l'onglet Projet, dessine sur un Canvas les données de `dashboard_data` :
- cartes de synthèse ;
- barres de couverture par lien, et de couverture combinée d'un groupe de plusieurs documents aval ;
- barres empilées des statuts V&V par document ;
- anomalies par sévérité ;
- liste des documents révisés.

Chaque indicateur est une zone cliquable qui ouvre la vue correspondante : Couverture sur le lien, Éléments filtrés sur le document, Anomalies filtrées sur la sévérité, Conformité sur le document. La section « Conformité », présente si le projet déclare une matrice, montre par document une barre des exigences convenues au niveau le plus conforme sur les exigences applicables, avec le taux, les écarts et les exigences sans accord.

`GraphTab` dessine `graph_layout` :
- nœuds en rectangles ;
- arêtes en flèches de l'aval vers l'amont, avec leur étiquette ;
- modificateurs en pointillés.

Un clic sur un nœud ouvre l'onglet Éléments sur le document, un clic sur une arête l'onglet Matrice sur le lien. Un glisser déplace un nœud ; les positions sont mémorisées par projet dans les préférences (`graph_positions`). « Disposition automatique » les oublie.

La colonne « Section » et le nombre de révisions s'ajoutent à l'onglet Éléments ; le filtre porte aussi sur la section. Le détail d'un élément indique sa section et ses révisions.

Les cartes ouvrent l'onglet correspondant ; la carte des dérivés ouvre l'onglet Éléments filtré sur la dérivation. Au premier affichage, le tableau de bord est redessiné dès que son canevas reçoit sa taille : le dessin fait à la sélection de l'onglet, avant cette taille, utilise la largeur minimale. Ensuite, il est redessiné 150 ms après un redimensionnement de plus de 40 px. Un appel différé (`Debouncer`) est annulé à la destruction de son widget.

[Source] AL_REQTRACK_FR_0270_a, AL_REQTRACK_FR_0260_a, AL_REQTRACK_FR_0250_a

[Exigence] SDD_REQTRACK_FR_0670_a : IHM des bibliothèques

Onglet Projet :
- la liste des types montre tous les types disponibles avec leur origine (Projet, nom de la bibliothèque, Standard) et leurs paramètres, suivis de `?` s'ils ont une valeur par défaut ; les types de bibliothèque sont grisés ;
- « Modifier… » sur un type de bibliothèque propose de le copier dans le projet sous le même nom (`copy_type_to_project`), copie qui le masque pour ce projet, puis ouvre l'éditeur sur la copie ; « Dupliquer » crée une variante d'un type de toute origine sous un nouveau nom ;
- « Supprimer » n'agit que sur un type du projet ; si ce type masquait un type de bibliothèque, celui-ci reprend sa place, y compris pour les documents qui l'utilisent ;
- « Bibliothèques… » ouvre `LibrariesDialog` (`gui/library_dialog.py`) : liste (fichier, nom, version, types, vérifications, état), boutons Ajouter (sélecteur filtré sur YAML, chemin rendu relatif au projet par `portable_path`, doublon et fichier illisible refusés), Retirer, Monter, Descendre ; la bibliothèque standard est affichée en dernier, fixe ; à la validation, `set_libraries` remplace la liste et recharge les bibliothèques ;
- la liste déroulante des types du dialogue de document propose tous les types disponibles ; si le type choisi a des paramètres, `ask_params` (`ParamDialog`, un `ParamSpec` par `TypeParam`) demande leurs valeurs, préremplies par les valeurs du document ou les valeurs par défaut ; seules les valeurs différentes du défaut sont enregistrées ; le bouton « Paramètres… » les modifie ensuite ; un changement de type ne garde que les valeurs que le nouveau type déclare ; la liste des documents a une colonne Paramètres ;
- « Adapter le type… » adapte le type du document sélectionné, de toute origine. Si d'autres documents l'utilisent, une question offre trois réponses : Oui, pour ce document seul ; Non, pour tous les documents de ce type ; Annuler. La copie de travail (`adapted_type(alias, only_this)`) reçoit, pour ce document seul, le nom `<type>_<alias>` rendu unique par `unique_name`, et garde sinon le nom du type. L'éditeur (`adapt_type_editor`) s'ouvre sur cette copie, à la page « Attributs », avec l'attribut du verdict choisi s'il existe, sinon le premier attribut. Rien ne change avant OK ; `adapt_document_type(alias, type, only_this)` enregistre alors le type adapté : nouveau type du projet affecté à ce seul document ; pour tous les documents, type du projet remplacé (`replace_type`, renommage compris), ou type de bibliothèque copié dans le projet, qu'il masque. L'éditeur reçoit le document (`DocTypeEditor(..., document=doc)`) : la page Essai propose les valeurs de ses paramètres et un bouton « Essayer sur <alias> » qui capture ce document.

Éditeur de type : page « Paramètres » (`ParamList` : nom, description, valeur par défaut, case « obligatoire » ; nom unique, formé de lettres, chiffres et `_`) ; les paramètres cités mais non déclarés refusent OK ; la règle de structure du type est conservée telle quelle. La page Essai a un champ « Valeurs des paramètres » (`{clé: valeur, …}`), prérempli avec les valeurs du premier document du projet qui utilise le type ; l'essai porte sur le type instancié. `flow_mapping` met entre apostrophes une valeur qui ne se relirait pas à l'identique (par exemple `###`).

Menu Outils et bouton « Exporter… » : « Exporter vers une bibliothèque » écrit par `export_library` les types du projet et, sur confirmation, ses vérifications résolues puis rendues génériques (`unique_check_names` : nom de la générique citée, sinon nom de la vérification ; documents retirés). La garde protège les documents déclarés.

[Source] AL_REQTRACK_FR_0170_a

[Exigence] SDD_REQTRACK_FR_0720_a : Onglet Document et détail enrichi

`DocumentTab` (`gui/document_tab.py`), placé après l'onglet Éléments :
- liste déroulante des documents, dans l'ordre du projet ;
- à gauche, `Treeview` du plan (`document_outline`) : titres avec leur numéro, puis éléments avec identifiant et titre, colorés comme dans l'onglet Éléments ; tout est déplié ;
- à droite, une page `tk.Text` en lecture seule, rendue par `RichRenderer` (`gui/rich_view.py`).

`RichRenderer(text_widget, store, wide_cell_images=False)` :
- marques `heading1`…`heading6` (tailles décroissantes), `element_id` (gras), `element_title`, `detail` ;
- un élément est rendu comme dans son document : si son texte commence par la ligne qui porte son identifiant, cette ligne est mise en gras ; sinon (élément d'une ligne de tableau, par exemple) son identifiant et son titre la précèdent en gras ; les préfixes de style (`[[Style]]`) sont retirés quand le type les ajoute (`uses_style_prefix`, `element_blocks(e, plain_style=True)`) ;
- un tableau est un `tk.Frame` en grille de cellules (`grid` avec `columnspan` et `rowspan`, lignes d'en-tête en gras sur fond gris), inséré par `window_create` ; chaque cellule empile ses blocs (`cell_blocks`) dans leur ordre : `Label` de texte, image, et ligne de texte à images en ligne (`Label` côte à côte) ;
- une image est une `PhotoImage`, insérée par `image_create` ; les références sont gardées par le rendu. Une image en ligne est insérée entre les morceaux de texte de sa ligne (`align="center"`) ; non affichable, elle est remplacée dans la ligne par son libellé en italique. Elle est réduite à la largeur de la page, par Pillow (rééchantillonnage lissé) ; sans Pillow, une image PNG ou GIF est réduite par Tk d'un facteur entier et les autres formats ne sont pas affichables. Dans une cellule, l'image est limitée à la largeur de sa colonne ; avec `wide_cell_images` (onglet Document), à la moitié de la page ;
- un format non affichable donne un `Label` encadré « Image non affichable : nom (format) » ;
- chaque titre et élément reçoit une marque `mark_set` (`h<rang>` pour un titre, `e<rang>` pour un élément, rang dans le plan) pour la navigation ;
- `plain_text()` relit le texte affiché (`dump`) : un tableau y donne ses cellules séparées par des tabulations, une image son libellé « [image : texte de remplacement] » ; `page_text()` de l'onglet Document et `detail_text()` de l'onglet Éléments l'utilisent.

Le rendu se fait par tranches de 40 blocs, enchaînées par `after(1)`. Un nouveau rendu annule le précédent, ce qui garde chaque passage de la boucle d'événements sous 200 ms.

Navigation :
- une sélection dans le plan fait défiler la page jusqu'à la marque (`see`), en terminant d'abord le rendu si nécessaire ;
- un double clic sur un élément ouvre l'onglet Éléments sur lui (`App.select_element`) ;
- le menu contextuel de l'onglet Éléments propose « Voir dans le document » (`App.show_in_document(key)`).

Méthodes pilotables : `show(alias)`, `select(key)`, `finish()` (termine le rendu), `outline_items()`.

Onglet Éléments : le détail rend le texte de l'élément par `RichRenderer` (tableaux et images, préfixes de style retirés) ; `element_detail()` reste la version texte.

[Source] AL_REQTRACK_FR_0180_a, AL_REQTRACK_FR_0290_a

[Exigence] SDD_REQTRACK_FR_0770_a : Onglet Conformité

`ConformityTab` (`gui/conformity_tab.py`), placé après l'onglet Matrice :
- barre : liste déroulante des documents concernés, filtre du niveau convenu (tous, un niveau, « non convenu »), cases « écarts seulement » et « avec anomalie », synthèse du document (exigences, décomptes par niveau convenu, sans accord, taux, écarts) ;
- matrice (`ScrolledTree`, sélection multiple) : identifiant, titre, attendu, convenu, écart, statut V&V, commentaire, justification ; étiquette de ligne selon la classe du niveau convenu (`conformity.level_class` : `best`, `mid`, `worst`, `na`, `none`) : premier niveau en vert, niveau intermédiaire en orange, dernier niveau applicable en rouge, niveau non applicable en gris, sans accord en rouge clair ; le niveau est toujours écrit dans sa colonne ;
- volet de l'accord : identifiant et titre, niveau attendu (lecture seule), niveau convenu (liste des niveaux et « non convenu »), commentaire (`tk.Text`), date du dernier accord, anomalies de la ligne, boutons « Appliquer » (aux lignes sélectionnées) et « Reprendre l'attendu » (lignes sélectionnées sans accord, niveau attendu valide) ;
- justification détaillée (`Treeview` : un nœud par document, puis ses éléments ; cas de test avec leur verdict) : un double clic ouvre l'élément dans l'onglet Éléments.

L'onglet modifie les accords en mémoire du projet (`project.agreements`, `set_agreement` avec le graphe du résultat) puis recalcule la matrice par `conformity_reports` à partir du graphe et de la V&V du dernier résultat, sans relancer l'analyse, avec les justifications déjà calculées ; il marque le projet modifié (`App.mark_modified`) et transmet la matrice recalculée à `App.update_conformity(reports, issues)`, qui remplace la matrice et les anomalies de conformité du résultat courant (les autres onglets, dont le tableau de bord, sont rafraîchis à leur affichage). Un changement de projet réinitialise les filtres. `App._save_to` enregistre le projet, ce qui écrit aussi le fichier des accords modifiés. Sans configuration, l'onglet affiche un message et un bouton « Configurer… » (`FormDialog` : fichier des accords, documents, attribut, niveaux, niveau non applicable ; valeurs proposées par `default_config` : premier document d'exigences dont des éléments portent l'attribut, sinon le premier document d'exigences, et fichier `<projet>.conformite.yaml`). Le dialogue contrôle la configuration par `conformity_config_issues` ; un fichier saisi relatif s'entend par rapport au dossier du projet. La configuration validée marque le projet modifié et relit les accords. `App.show_conformity(alias)` ouvre l'onglet sur un document.

Méthodes pilotables : `show(alias)`, `select(keys)`, `set_filters(level, gaps_only, issues_only)`, `set_level(keys, level, comment)`, `adopt_expected(keys)`, `apply_config(config)` (nom distinct du `configure` de Tk), `rows()`, `summary_text()`, `justification_items()`.

[Source] AL_REQTRACK_FR_0180_a, AL_REQTRACK_FR_0270_a

[Exigence] SDD_REQTRACK_FR_0870_a : Vues filtrées dans l'IHM

`App` garde `full_result` (résultat de la dernière analyse) et `view_name` (vue active, vide : tout le projet) ; `result`, que lisent les onglets, est `apply_view(full_result, view_name)`. La barre d'outils porte la liste « Vue : » (`view_combo`, lecture seule) : « (tout le projet) » puis les vues du projet. `set_view(name)` applique une vue sans relancer l'analyse : `result` recalculé, synthèse de la barre d'état préfixée de « Vue NOM : », message « Vue NOM : n éléments retenus », onglets marqués « à rafraîchir » ; une vue inconnue est refusée avec un message. Après une analyse, la vue active est réappliquée ; devenue inapplicable, elle est abandonnée avec un message. `Dashboard.view` porte le nom de la vue, ajouté à l'en-tête du tableau de bord. `update_conformity` sous une vue recalcule aussi la matrice du résultat complet et écarte `conformity_unknown`. Ouvrir ou créer un projet revient au projet complet. L'instantané et les titres des cas de la conversion JUnit viennent toujours du résultat complet ; la comparaison avec un instantané aussi, l'onglet Impact limitant alors les éléments ajoutés, modifiés et impactés à ceux de la vue (les éléments supprimés sont tous montrés).

Onglet Projet : cadre « Vues filtrées » sous les liens (nom, conditions, nombre d'éléments du périmètre d'après la dernière analyse, « invalide » sinon), boutons Ajouter, Modifier, Supprimer, double-clic pour modifier. `view_dialog(view=None, modal=True)` : `FormDialog` avec nom, description, case « Retenir les éléments sans l'attribut », puis par condition les champs document (documents non modificateurs), attribut (attributs des types des documents du projet) et expression, plus une ligne vide (deux au minimum) ; une ligne sans document est ignorée (`view_from_values`). `check_view` refuse un nom vide ou déjà pris et toute anomalie de `view_issues`. `add_view`, `update_view(name, view)`, `remove_view(name)` modifient le projet ; `App.project_edited` met alors à jour la liste de la barre d'outils et recalcule la vue active si les vues ont changé. Renommer un document renomme le document de ses conditions.

[Source] AL_REQTRACK_FR_0160_a, AL_REQTRACK_FR_0170_a, AL_REQTRACK_FR_0320_a
