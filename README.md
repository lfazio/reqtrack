# REQTRACK

REQTRACK est un outil générique de traçabilité des exigences, dans l'esprit de Reqtify. Il
capture des éléments (besoins, exigences, cas de test, résultats) dans des documents **DOCX,
PDF, Markdown/texte et JUnit XML** à l'aide d'**expressions régulières Python** entièrement
configurables. Il relie ensuite ces éléments sur autant de niveaux que nécessaire et produit :

- les taux de couverture ;
- les anomalies ;
- les statuts de vérification (V&V) et les analyses d'impact ;
- des rapports types ou personnalisés en **HTML, DOCX et XLSX**, conçus graphiquement (boucles,
  conditions, mise en page) et présentés, si on le souhaite, avec le modèle Word de l'entreprise.

Une interface graphique **tkinter** et une ligne de commande donnent accès aux mêmes fonctions.

> **Les documents sont la base de données : REQTRACK ne les modifie jamais.**
> REQTRACK n'écrit que le fichier projet (YAML), son cache, les instantanés, les rapports et
> les fichiers que vous lui demandez explicitement de produire. Toute écriture passe par une
> garde qui refuse tout chemin désignant un document déclaré, et ce refus s'applique même avec
> `--force`. Elle protège aussi les documents déclarés par les fichiers projet (`*.rqtk.yaml`)
> du répertoire de destination et de ses deux parents, même lorsque ce projet n'est pas celui
> en cours (par exemple `junit2md --force` sans `--project`). « Ouvrir le document » confie le
> fichier à l'application associée du système.

Aucun format d'exigence n'est codé en dur. Les types de documents, les règles de capture, les
liens, les vérifications, les rapports personnalisés et les préférences sont décrits en YAML.

**Notice d'utilisation illustrée** : [`docs/notice/NOTICE_REQTRACK.md`](docs/notice/NOTICE_REQTRACK.md)
(version Word : `docs/notice/NOTICE_REQTRACK.docx`). Elle suit pas à pas l'exemple fourni, avec une
capture d'écran de chaque vue. Ce README sert de référence (formats YAML, guide des expressions
régulières, ligne de commande).

---

## Sommaire

1. [Installation](#installation)
2. [Démarrage rapide](#démarrage-rapide)
3. [Concepts](#concepts)
4. [Guide des expressions régulières](#guide-des-expressions-régulières)
5. [Structure des documents et modifications suivies](#structure-des-documents-et-modifications-suivies)
6. [Bibliothèques, types et vérifications génériques](#bibliothèques-types-et-vérifications-génériques)
7. [Interface graphique](#interface-graphique)
8. [Ligne de commande](#ligne-de-commande)
9. [Rapports](#rapports)
10. [Boucle de tests JUnit](#boucle-de-tests-junit)
11. [Documents modificateurs](#documents-modificateurs)
12. [Matrice de conformité](#matrice-de-conformité)
13. [Exemple : la documentation de REQTRACK](#exemple--la-documentation-de-reqtrack)
14. [Développement et tests](#développement-et-tests)

---

## Installation

Prérequis :

- Python **3.12 ou plus récent** ;
- tkinter, pour l'interface graphique seulement. Sous Debian ou Ubuntu, installez le paquet
  `python3-tk`. Sous Windows, tkinter est fourni avec l'installeur python.org.

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -e .
```

Sous Windows, l'environnement s'active avec `.venv\Scripts\activate`.

L'installation fournit deux commandes : `reqtrack` (ligne de commande) et `reqtrack-gui`
(interface graphique). Les dépendances sont python-docx, pdfplumber (avec pypdf en repli),
openpyxl, PyYAML et ttkbootstrap (thème de l'interface). Une bibliothèque absente ne désactive
que le format concerné, avec un message explicite ; sans ttkbootstrap, l'interface s'affiche
avec le thème standard de Tk.

### Exécutable Windows (sans installer Python)

Chaque version publiée fournit l'archive `reqtrack-<version>-windows-<architecture>.zip`. Le
workflow GitHub Actions « Windows — essais et exécutable » la produit à chaque envoi sur le
dépôt, comme artefact du workflow, et la joint à une release pour toute étiquette `v*`.
Décompressez-la dans un répertoire de votre choix, puis :

- double-cliquez sur `reqtrack-gui.exe` pour ouvrir l'interface graphique ; un fichier
  `.rqtk.yaml` déposé sur l'exécutable, ou associé à lui, est ouvert directement ;
- utilisez `reqtrack.exe` dans une invite de commandes pour la ligne de commande (mêmes
  sous-commandes que `reqtrack`, par exemple `reqtrack.exe analyse projet.rqtk.yaml`).

Les deux exécutables partagent le répertoire `_internal` de l'archive, qui doit rester à côté
d'eux. Aucune installation, aucun droit d'administrateur ni accès réseau n'est nécessaire.

Pour construire l'exécutable vous-même, sur le système visé (PyInstaller ne fait pas de
compilation croisée), depuis un environnement où REQTRACK est installé :

```bash
pip install pyinstaller
```

```bash
python packaging/build_exe.py
```

Le script construit `dist/reqtrack/` d'après `packaging/reqtrack.spec`. Il vérifie ensuite
l'exécutable console sur une copie de `examples/demo` (analyse, rapports HTML, DOCX et XLSX,
conversion JUnit, refus d'écrire sur un document déclaré) et le démarrage de l'interface
graphique. Il produit enfin l'archive `dist/reqtrack-<version>-<système>-<architecture>.zip`.

## Démarrage rapide

```bash
reqtrack init mon_projet.rqtk.yaml
```

Cette commande écrit un modèle de projet commenté, sans jamais écraser un fichier existant.
Adaptez ensuite les types de documents et les chemins, puis :

```bash
reqtrack analyse mon_projet.rqtk.yaml
```

```bash
reqtrack report mon_projet.rqtk.yaml --preset synthese_couverture -o rapports/synthese.html
```

```bash
reqtrack-gui mon_projet.rqtk.yaml
```

## Concepts

| Notion | Description |
|---|---|
| **Projet** | Fichier YAML (`*.rqtk.yaml`). Il contient les informations générales, les réglages, les types de documents, les documents, les liens, les vérifications et les rapports personnalisés. Les chemins des documents sont relatifs au fichier projet. |
| **Type de document** | Rôle (`exigence`, `test` ou `résultat`), extracteur (`docx`, `pdf`, `text` ou `junit` ; déduit de l'extension par défaut) et ses options, règles de capture. |
| **Règles de capture** | `element.start` (début d'élément, groupe `id` obligatoire, `title` facultatif), `element.end` (fin), `references` (références vers l'amont), `attributes` (valeurs nommées), `ignore_lines`, `scope_start`/`scope_end` (zone analysée), `revision` (indice de révision), `derived` (marqueur d'exigence dérivée), `structure` (titres du document, voir [Structure des documents](#structure-des-documents-et-modifications-suivies)). |
| **Section** | Chemin des titres qui englobent un élément, par exemple « 2 Exigences › 2.1 Sécurité ». |
| **Lien** | `downstream` (aval) cite `upstream` (amont) avec une nature : `couvre` (exigence → exigence), `vérifie` (test → exigence) ou `résultat` (résultat → test, sauf rapport modificateur). Le nombre de niveaux n'est pas limité ; un élément peut citer plusieurs sources. |
| **Document modificateur** | Document déclaré avec `modifies: <alias>` : ses blocs ne sont pas des éléments de traçabilité, ils complètent les éléments de même identifiant du document modifié (voir [Documents modificateurs](#documents-modificateurs)). |
| **Couverture** | Pour chaque lien, part des éléments amont cités par au moins un élément aval. Plusieurs documents aval peuvent être reliés au même document amont avec la même nature, par exemple plusieurs plans de test qui vérifient la SDS : chacun a son lien, et la couverture combinée du groupe (`PTA + PTB>SDS`) suit leurs lignes dans la commande `analyse`, le tableau de bord, l'onglet Couverture et la synthèse de couverture. Un élément n'est alors non couvert que si aucun document du groupe ne le cite. |
| **Vue filtrée** | Partie du projet choisie par la valeur d'un attribut (clé `views`), par exemple la vue `SW` des exigences de la SRS d'impact `SW`. Elle garde ces exigences, leur aval (conception, essais, résultats ; un élément mixte compris), les dérivés aval qui portent eux-mêmes la valeur et leurs ancêtres. Couverture, anomalies, V&V et conformité sont recalculées sur la vue. Dans l'IHM, la liste « Vue » de la barre d'outils change de vue sans relancer l'analyse ; en ligne de commande, `--view` ; dans un rapport, la clé `view`. |
| **Dérivée** | Élément sans source amont. Il est classé tracé, dérivé justifié, dérivé non justifié, dérivé non déclaré ou incohérent, selon le marqueur et l'attribut de justification du type. Une exigence dérivée peut apparaître à tout niveau qui a un document amont : SRS, SDS, SDD ou tout autre document d'exigences lié à un amont. |
| **V&V** | Verdict d'un résultat (Réussi, Échoué, Non exécuté, Non applicable) via `verdict_attribute` et `verdict_map`. Statut d'une exigence (Vérifiée, Échec, Non exécutée, Non testée, Non applicable), propagé vers l'amont si `propagate_status` est vrai. |
| **Vérifications** | Règles déclaratives : `id_pattern`, `attribute_required`, `attribute_pattern`, `attribute_values`, `reference_required`, `derived_justified`, `derived_consistency`, `attribute_consistency` (par exemple, cohérence de la méthode de test avec la justification de l'exigence). Chacune a une sévérité `error`, `warning` ou `info`. Une vérification peut être désactivée sans être supprimée (`enabled: false`) : elle garde ses réglages mais n'est plus exécutée. |
| **Anomalies** | Références inconnues ou obsolètes, doublons, éléments non couverts, tests sans résultat, documents illisibles, résultats des vérifications. |
| **Impact** | Éléments amont et aval d'un élément ; comparaison avec un instantané (éléments ajoutés, supprimés, modifiés et impactés). |

Réglages (`settings`) :

- `propagate_status` (défaut `true`) ;
- `cache_dir` (défaut `.reqtrack_cache`, régénérable) ;
- `fail_on` (`error`, `warning`, `info` ou `never`) : seuil du code de sortie 1 de `reqtrack analyse`.

Extensions : la liste `plugins` du projet nomme des modules Python qui enregistrent des
extracteurs, des vérifications, des types de section ou des formats de rapport supplémentaires.

## Guide des expressions régulières

Les expressions sont celles du module `re` de Python. Chaque expression peut s'écrire sous
deux formes :

- une simple chaîne ;
- `{pattern: …, flags: [...]}`, avec les options `IGNORECASE`, `MULTILINE`, `DOTALL`, `VERBOSE`
  et `ASCII`.

**`MULTILINE` est appliquée par défaut** : `^` et `$` désignent alors le début et la fin de
chaque ligne. En YAML, écrivez les expressions entre apostrophes (`'…'`) pour que les
barres obliques inverses restent intactes.

| Règle | Groupes nommés | Rôle |
|---|---|---|
| `element.start` | `id` (obligatoire), `title` | Début d'un élément. Le corps de l'élément va jusqu'à sa fin, jusqu'au début suivant ou jusqu'à la fin du texte. |
| `element.end` | — | Fin d'un élément, **incluse** dans le corps. Pour une **fin exclusive**, utilisez une anticipation : `'^(?=#{1,6}\s)'` s'arrête avant le titre suivant. |
| `references[].pattern` | `ref` (une référence) ou `refs` (une liste) | `refs` est découpé par `item_pattern` s'il est fourni (`'BU_\d{4}'`), sinon par virgules, points-virgules et espaces. |
| `attributes[].pattern` | `value` | Valeur d'un attribut. Avec `multiple: true`, toutes les occurrences sont retenues. `split` découpe chaque valeur (par exemple `'[,\s]+'`). |
| `ignore_lines[]` | — | Une ligne est ignorée si l'expression la reconnaît **entièrement** (`fullmatch`, espaces de bord retirés). |
| `scope_start` / `scope_end` | — | L'analyse commence après `scope_start` et s'arrête avant `scope_end`. |
| `revision` | `base`, `rev` | Découpe l'identifiant (`SP_0010_b` → base `SP_0010`, indice `b`) pour signaler les références obsolètes. |
| `derived.marker` | — | Ligne déclarant une exigence dérivée ; la justification est lue dans l'attribut nommé par `justification_attribute`. |

Exemple d'exigence Markdown et de règles correspondantes :

```text
[Exigence] SP_REQTRACK_FR_0010_a : Capture des exigences par expression régulière
L'outil doit capturer…
[Source] BU_REQTRACK_0002, BU_REQTRACK_0003
[Justification] T, D
```

```yaml
element:
  start: '^\[Exigence\]\s+(?P<id>SP_REQTRACK_(?:FR|NFR)_\d{4}_[a-z])\s*:\s*(?P<title>.+?)\s*$'
  end: '^(?=#{1,6}\s)'
references:
  - {name: source, pattern: '^\[Source\]\s*(?P<refs>.+)$', item_pattern: 'BU_REQTRACK_\d{4}', kind: couvre}
attributes:
  - {name: justification, pattern: '^\[Justification\]\s*(?P<value>.+?)\s*$'}
revision: '^(?P<base>.+)_(?P<rev>[a-z])$'
```

Particularités des formats :

- **DOCX** — paragraphes et tableaux dans l'ordre du document, une cellule par ligne.
  L'option `{style_prefix: true}` préfixe chaque paragraphe par son style
  (`[[Exigence]] BESOIN_0001 : Titre`), ce qui permet de filtrer sur le style Word.
  L'option `{headers_footers: true}` ajoute les en-têtes et pieds de page. La structure des
  tableaux et les images sont relevées en plus du texte, qui n'en est pas changé (voir
  [Tableaux et images Word](#tableaux-et-images-word)).
- **PDF** — texte page par page. L'option `{engine: auto | pdfplumber | pypdf}` choisit le
  moteur ; la localisation indique la page et la ligne.
- **JUnit XML** — chaque cas est restitué sous forme de lignes `[testcase] classe::nom`,
  `[verdict] passed|failed|error|skipped`, `[message] …` et `[property] nom = valeur`, que
  les règles capturent comme un texte ordinaire.

Le **testeur regex** de l'interface (onglet « Testeur regex ») surligne les correspondances et
chaque groupe nommé dans sa couleur, sur un texte saisi ou sur un document chargé en lecture
seule. La liste « Extraire comme » charge le document avec l'extracteur et les options d'un
type du projet (par exemple `style_prefix` pour un DOCX), c'est-à-dire tel que l'analyse le
verra. Le testeur peut ensuite copier l'expression dans une règle d'un type de document.

## Structure des documents et modifications suivies

### Titres et sections

Chaque élément reçoit sa **section** : le chemin des titres qui l'englobent, « numéro intitulé »
de chaque niveau joints par « › ». Un élément qui est lui-même un titre appartient à la section
parente. Les titres sont reconnus sans configuration :

| Format | Titres reconnus | Option d'extraction |
|---|---|---|
| DOCX | Styles `Heading n` / `Titre n` ; tout paragraphe de niveau hiérarchique 1 à 9 (paragraphe ou style). Le numéro est celui de la numérotation automatique Word, sinon celui qui commence le texte. | `heading_styles` : expression sur le nom de style, groupe `level` facultatif |
| Markdown | Lignes `#` à `######`, hors blocs de code délimités. | `markdown_headings: false` pour les ignorer (`true` pour un `.txt`) |
| PDF | Signets du document, rattachés à la ligne de leur page qui porte leur intitulé. | `bookmarks: false` pour les ignorer |

Un type de document peut remplacer ces titres par une expression et limiter leur niveau :

```yaml
doc_types:
  CONCEPTION_PDF:
    extractor: pdf
    structure:
      heading: '^(?P<number>\d+(?:\.\d+)*)\s+(?P<title>\S.*)$'   # groupes level, number, hashes, title
      max_level: 2
```

Le niveau vient du groupe `level`, sinon du nombre de `#` du groupe `hashes`, sinon de la
profondeur du numéro (`2.1` → 2). L'expression doit contenir un groupe `title` ou `number`.

La **numérotation** des titres se règle aussi par type. Par défaut, un numéro est une suite de
nombres séparés par des points ; `numbering` la remplace par une expression (groupe `number`
obligatoire, `title` facultatif) appliquée à chaque titre, ceux de l'extracteur compris, et
`level_separators` donne les caractères qui séparent les niveaux d'un numéro :

```yaml
doc_types:
  ANNEXES_WORD:
    structure:
      numbering: '^(?:Annexe\s+)?(?P<number>[A-Z](?:\.\d+)*|[IVX]+(?:-\d+)*)\.?\s+(?P<title>\S.*)$'
      level_separators: '.-'      # « II-3 » est de niveau 2
```

Un titre que l'expression ne reconnaît pas garde son numéro et son intitulé. Ces réglages se
modifient aussi dans la page Structure de l'éditeur de type, dont l'essai présente le plan
obtenu.

### Documents Word en cours de révision

Les modifications suivies (insertions, suppressions, déplacements) d'un DOCX ne sont jamais
acceptées ni refusées : le document n'est qu'ouvert en lecture. L'option d'extraction
`revisions` choisit le texte analysé :

```yaml
doc_types:
  SPECIFICATION_WORD:
    extractor: docx
    extractor_options: {revisions: final}   # final (défaut) : révisions acceptées ; original : texte d'origine
```

Un document révisé produit une anomalie d'information `doc_revisions` (nombre de révisions,
auteurs, version analysée). Chaque élément touché porte le nombre et les auteurs de ses
révisions (détail de l'onglet Éléments, colonne de rapport `revisions`). Limite : une marque
de paragraphe supprimée ne fusionne pas deux paragraphes.

### Tableaux et images Word

Le descriptif d'une exigence Word garde ses **tableaux** et ses **images** :

- un tableau garde ses lignes, ses cellules, ses fusions (horizontales et verticales) et ses
  lignes d'en-tête (« Répéter en tête » de Word) ; un tableau imbriqué reste du texte dans sa
  cellule ;
- quand chaque ligne d'un tableau est une exigence, chaque élément ne reçoit que ses lignes,
  précédées des lignes d'en-tête ;
- une image garde son format, sa taille et son texte de remplacement (`descr`, sinon `title`) ;
  une image placée dans une suppression suivie n'appartient pas à la version finale ;
- texte, tableaux et images restent **dans leur ordre du document**, y compris dans une
  cellule : un paragraphe, un tableau, un schéma, un autre paragraphe… Une image seule dans son
  paragraphe est affichée à la largeur de la page (ou de sa colonne), une image placée dans une
  ligne de texte (pictogramme) reste dans cette ligne.

Le texte capturé ne change pas : les règles, les références, les attributs et les empreintes
restent les mêmes. Les images sont gardées dans le cache, une fois chacune
(`.reqtrack_cache/images/`). Une image modifiée rend l'élément « modifié » pour l'analyse
d'impact. L'option d'extraction `{images: false}` ignore les images.

### Fin d'élément au titre suivant

```yaml
doc_types:
  SPEC_WORD:
    element:
      start: '^(?P<id>EX_\d{4})\s*:\s*(?P<title>.+)$'
      stop_at_heading: true      # l'élément s'arrête au premier titre qui suit sa ligne de début
```

Sans expression de fin, un élément s'étend jusqu'au début du suivant. Avec `stop_at_heading`,
il s'arrête aussi au premier titre reconnu (styles Word, `#` Markdown, signets PDF), quel que
soit le format. Les types balisés de la bibliothèque standard l'activent.

## Bibliothèques, types et vérifications génériques

Un type de document peut être **générique** : il déclare des paramètres, cités `{{nom}}` dans
ses expressions, et chaque document qui l'utilise donne ses valeurs. Un paramètre sans valeur
par défaut est obligatoire ; sa valeur, un fragment d'expression régulière, est insérée telle
quelle. La capture et le cache portent sur le type **instancié** : changer une valeur, ou la
bibliothèque qui fournit le type, fait relire le document.

```yaml
doc_types:
  BALISE:
    params:
      prefixe: {description: Préfixe des identifiants}      # obligatoire
      balise: {description: Balise ouvrante, default: R}
    element:
      start: '^\[{{balise}}\]\s+(?P<id>{{prefixe}}\d+)\s*:\s*(?P<title>.+)$'
documents:
  - {alias: SPEC, path: spec.md, type: BALISE, params: {prefixe: SPEC_}}
  - {alias: CONC, path: conception.md, type: BALISE, params: {prefixe: CONC_, balise: C}}
```

Les types et les vérifications génériques se partagent par des **bibliothèques** : des fichiers
YAML déclarés par le projet (`libraries`, chemins relatifs au fichier projet) et seulement lus.

```yaml
schema_version: 1
library: {name: Equipe, version: '2', description: Conventions de l'équipe}
doc_types:
  BALISE: { ... }                     # même syntaxe que dans un projet, paramètres compris
checks:
  PRIO_PRESENTE:
    description: Priorité présente
    kind: attribute_required
    severity: warning
    params: {attribute: prio}
```

Un nom de type ou de vérification est cherché dans le projet, puis dans les bibliothèques dans
l'ordre de leur déclaration, puis dans la **bibliothèque standard** fournie avec REQTRACK. Le
premier trouvé l'emporte : un type du projet de même nom masque donc celui d'une bibliothèque,
pour ce projet seulement. Un nom présent dans deux bibliothèques est signalé par un
avertissement.

Une vérification du projet applique une vérification générique par `use`. Sa nature vient de la
bibliothèque ; sa sévérité et ses paramètres peuvent être redéfinis, et seuls les paramètres
redéfinis sont écrits :

```yaml
libraries: [../commun/equipe.yaml]
checks:
  - {use: PRIO_PRESENTE, documents: [SPEC]}
  - {use: JUSTIFICATION_IADT, documents: [SPEC], severity: warning, params: {pattern: 'T'}}
  - {use: SOURCE_OBLIGATOIRE, documents: [SPEC], enabled: false}   # désactivée, conservée
```

`enabled: false` désactive une vérification, propre au projet ou de bibliothèque, sans la
supprimer : elle reste enregistrée avec ses réglages, n'est pas exécutée et ne bloque pas
l'analyse ; une erreur de sa configuration (vérification générique inconnue, paramètre manquant)
n'est signalée qu'en avertissement. `enabled` vaut vrai par défaut et n'est écrit que s'il est
faux.

La bibliothèque standard fournit les types `EXIGENCE_BALISEE`, `PLAN_TEST_BALISE`,
`RAPPORT_TEST_BALISE` et `RESULTATS_JUNIT`, ainsi que onze vérifications usuelles d'un cycle en
V (source obligatoire, dérivées justifiées et cohérentes, justification présente et de la forme
I/A/D/T, méthode d'essai valide et incluse dans la justification, verdict reconnu parmi les
réponses admises ou PASS/FAIL, justification d'un échec, niveau de conformité valide). La
documentation de REQTRACK n'utilise qu'elle.

Les **verdicts d'un rapport de test balisé** (`RAPPORT_TEST_BALISE`) se règlent par document,
dans ses paramètres :

- `balise_resultat` : balise du verdict, sans crochets. Par défaut `[Résultat]`, `[Resultat]`,
  `[RésultatGlobal]` et `[Résultat global]`.
- `succes`, `echec`, `non_execute`, `non_applicable` : réponses admises pour chaque verdict,
  séparées par `|`. Par défaut `PASS|OK`, `FAIL|KO`, `NE` et `NA`.

Par exemple `{balise_resultat: RésultatGlobal, succes: 'Conforme|C', echec: 'Non conforme|NC|NOK'}`
lit `[RésultatGlobal] Non conforme` comme un échec. Une réponse peut avoir plusieurs mots ; la
casse et les espaces répétés sont ignorés. `VERDICT_RECONNU` signale une réponse non admise, et
`JUSTIFICATION_ECHEC` exige une justification pour toute réponse qui vaut échec.

`reqtrack library [PROJET]` affiche les bibliothèques d'un projet, puis la standard.

Dans l'interface, le bouton « Bibliothèques… » de l'onglet Projet déclare et ordonne les
bibliothèques. La liste des types indique l'origine de chacun. « Modifier… » sur un type de
bibliothèque propose de le copier dans le projet pour l'adapter. « Paramètres… » saisit les
valeurs d'un document. « Adapter le type… » modifie le type d'un document, par exemple
l'expression d'un attribut : pour ce document seul (copie nommée `<type>_<alias>`) ou pour
tous les documents de ce type ; un type de bibliothèque est alors copié dans le projet, et la
bibliothèque n'est pas modifiée. L'éditeur de type a une page Paramètres, et son essai accepte des
valeurs. L'onglet Vérifications ajoute une vérification « Depuis une bibliothèque… », la
redéfinit ou la copie dans le projet. « Exporter vers une bibliothèque… » (menu Outils) écrit
les types du projet et, sur demande, ses vérifications devenues génériques.

## Interface graphique

```bash
reqtrack-gui [PROJET]
```

`reqtrack gui [PROJET]` est équivalent.

| Onglet | Contenu |
|---|---|
| Projet | Informations, documents (état de la dernière analyse, ouverture par le système, « Adapter le type… »), liens (listes ouvertes vers le haut), vues filtrées (conditions et nombre d'éléments de chaque vue ; la liste « Vue » de la barre d'outils choisit la vue affichée), types de documents (éditeur avec validation des expressions à la frappe et essai sur un document ; pages Général, Références, Attributs, Paramètres, Structure et Essai ; chaque règle se modifie dans le formulaire placé sous sa liste, sans perte si l'on oublie « Appliquer », et « Dupliquer » en crée une variante), import et export de types ; modèle de rapport par défaut (Parcourir, « Créer un modèle… », Ouvrir) avec son résumé. |
| Tableau de bord | Vue rapide : documents, éléments, couverture, exigences vérifiées, anomalies, dérivés ; barres de couverture par lien, statuts V&V par document, avancement des documents modificateurs, documents en cours de révision. Chaque indicateur ouvre la vue détaillée correspondante. |
| Vérifications | Liste des vérifications (colonne Active : ✓ ou —, vérifications désactivées grisées) et formulaire construit d'après les paramètres du type choisi. « Activer / désactiver » agit sur une sélection multiple ; la case « Active » du formulaire donne l'état enregistré. |
| Éléments | Arbre document → éléments avec colonnes Anomalies (décompte par sévérité, par exemple « 1 E · 2 A »), Section et Révisions ; fond rouge clair ou orange clair selon la plus grave anomalie de l'élément, ou du document et de ses éléments ; filtre regex (identifiant, titre, texte, section), filtre de dérivation et case « Avec anomalie » ; sélection multiple. Détail en lecture seule (section, révisions, texte avec ses tableaux et ses images, attributs, amont avec statut, aval) et, dessous, panneau des anomalies de la sélection : un double clic sur l'une d'elles sélectionne son élément. Les anomalies d'un rapport de test modificateur sont rangées sous le cas qu'il complète. Le menu « Voir dans le document » ouvre l'élément dans l'onglet Document. |
| Document | Un document lu comme l'original : à gauche son plan (titres et sous-titres, puis éléments à leur place, colorés selon leur statut), à droite sa page (titres hiérarchisés, éléments avec leurs tableaux et leurs images ; un format non affichable, EMF par exemple, est remplacé par un cadre portant son nom). Un clic dans le plan fait défiler la page ; un double clic ouvre l'élément dans l'onglet Éléments. Les préfixes de style (`style_prefix`) n'y sont pas montrés. |
| Couverture | Lien (taux) → élément amont (vert : couvert, rouge : non couvert) → éléments aval ; éléments dérivés en violet. Après les liens d'un groupe de plusieurs documents aval, un nœud donne leur couverture combinée. |
| Matrice | Matrice amont × aval virtualisée, avec en-têtes figés et infobulle. |
| Conformité | Matrice de conformité d'un document de besoins : niveau attendu (lu dans le document), niveau convenu avec le client, écart, statut V&V, commentaire et justification ; lignes colorées selon le niveau convenu ; filtres (niveau, écarts, anomalies) et synthèse. Le volet de l'accord saisit le niveau et le commentaire d'une ou plusieurs exigences, ou reprend le niveau attendu ; la justification détaillée ouvre l'élément par un double clic. « Configurer… » déclare la matrice d'un projet qui n'en a pas. |
| Cycle en V | Exigences à gauche par niveau, plans de test à droite, rapports de résultats à côté ; taux de couverture et de vérification ; dérivées en violet. Un clic ouvre les éléments du document. |
| Graphe des documents | Documents en couches, de l'amont vers l'aval, colorés selon leur couverture ; une flèche par lien avec sa nature et son taux, en pointillés pour un document modificateur. Clic sur un document : ses éléments ; clic sur une flèche : la matrice du lien. Les documents se déplacent à la souris ; leur position est mémorisée par projet jusqu'à « Disposition automatique ». |
| Anomalies | Liste triable et filtrable ; un double-clic sélectionne l'élément. Sélection multiple (Maj-clic pour une plage, Ctrl-clic, Ctrl+A) ; Ctrl+C copie les lignes complètes (colonnes séparées par des tabulations), le clic droit les copie aussi avec les en-têtes, ou copie les identifiants des éléments. |
| Impact | Amont et aval d'un élément, avec profondeur ; comparaison avec un instantané. |
| Testeur regex | Mise au point des expressions (voir ci-dessus). |
| Rapports | Rapports types et personnalisés, colonne Nature (conçu ou à sections) ; génération en arrière-plan, au format de l'extension du fichier choisi ; « Nouveau » et « Modifier » ouvrent le concepteur de rapport (palette, structure par glisser-déposer, propriétés, aperçu en direct, modèle de document) ; « Assistant rapide… » construit un rapport à sections en quatre étapes (en-tête, sections, configuration, récapitulatif YAML et aperçu HTML). |

Quand la fenêtre est plus basse que l'onglet affiché, un ascenseur apparaît à droite ; la molette
fait défiler l'onglet, sauf au-dessus d'une liste ou d'un texte, qui défilent eux-mêmes. Les pages
« Général », « Références » et « Attributs » de l'éditeur de type défilent de la même façon.

Dans les vues qui présentent des éléments (Éléments, Document, Couverture, Matrice, Conformité,
Anomalies, Impact, essai d'un type), Ctrl+C ou le clic droit « Copier l'identifiant » copie les
identifiants des lignes sélectionnées, un par ligne ; dans la matrice, le clic droit sur une case
propose l'identifiant amont, l'identifiant aval ou les deux. Dans les listes d'anomalies (onglet
Anomalies et panneau de l'onglet Éléments), Ctrl+C copie les lignes complètes, colonnes séparées
par des tabulations ; le clic droit les copie avec les en-têtes ou copie les identifiants. Dans tout arbre, un Ctrl-clic sur le
« + » (ou le « − ») d'un nœud déplie (ou replie) ce nœud, ses voisins et tous leurs descendants :
sur un nœud de premier niveau, tout l'arbre.

L'analyse et la génération de rapports s'exécutent dans des fils séparés, sur une copie du
projet : l'interface reste réactive et le projet reste modifiable pendant ce temps. Les
modifications faites dans l'interface ne concernent que le fichier projet YAML, enregistré
avec « Enregistrer ». Les préférences (projets récents, géométrie, positions du graphe des
documents, thème) sont stockées dans le répertoire de configuration de l'utilisateur.

L'interface est dessinée par un thème moderne de la bibliothèque ttkbootstrap (`bootstrap-light`
par défaut). Le menu Outils › « Thème de l'interface » propose d'autres thèmes clairs
(`pulse-light`, `minty-light`, `sandstone-light`, `united-light`, `nord-light`,
`solarized-light`) et le thème standard du système. Le changement est immédiat, sans perdre
l'analyse affichée, et le choix est retrouvé au démarrage suivant. Les couleurs porteuses de sens
(statuts, couverture, conformité, sévérités) sont les mêmes dans tous les thèmes.

## Ligne de commande

| Commande | Rôle |
|---|---|
| `reqtrack analyse PROJET [--no-cache] [--fail-on error\|warning\|info\|never] [--quiet] [--view VUE]` | Avec `--view`, analyse la seule vue filtrée et l'indique (« Vue : SW (SRS.impact ~ ^SW$) »). Vérifications actives et désactivées (« Vérifications : 8 active(s), 1 désactivée(s) : NOM »), couverture par lien, documents modificateurs, matrice de conformité (décomptes par niveau convenu, taux, écarts) et anomalies. |
| `reqtrack report PROJET (--preset NOM \| --spec FICHIER [--name NOM] \| --name NOM) [--format html\|docx\|xlsx] [-o SORTIE] [--param clé=valeur]… [--view VUE] [--template FICHIER \| --no-template]` | Génère un rapport type, un rapport du projet ou un rapport défini dans un fichier séparé. Sans `-o`, la sortie est l'`output` de la spécification. `--template` remplace le modèle de document Word du rapport, `--no-template` produit la présentation REQTRACK. `--view` produit le rapport sur une vue filtrée, à la place de la clé `view` de la spécification. Un rapport conçu en erreur (variable hors de portée, champ inconnu…) est refusé avec le chemin de chaque bloc fautif (code 2). |
| `reqtrack presets` | Liste des rapports types. |
| `reqtrack library [PROJET]` | Bibliothèques du projet puis bibliothèque standard : types et paramètres, vérifications, noms masqués. Code 2 si une bibliothèque est illisible. |
| `reqtrack init FICHIER` | Modèle de projet commenté. |
| `reqtrack junit2md XML -o SORTIE --id-pattern REGEX [--title T] [--version V] [--date D] [--force] [--project PROJET]` | Convertit un rapport JUnit en rapport de tests Markdown. |
| `reqtrack snapshot PROJET -o FICHIER` | Instantané des éléments (titre, empreinte du texte, attributs, références). |
| `reqtrack diff PROJET INSTANTANÉ` | Éléments ajoutés, supprimés, modifiés et impactés depuis l'instantané. |
| `reqtrack gui [PROJET]` | Interface graphique. |

L'option globale `-v`/`--verbose` active le journal détaillé ; `reqtrack --version` affiche la
version, la même que la boîte Aide › À propos et que la version testée citée par les rapports de
test de la campagne.

Codes de sortie :

- **0** : succès ;
- **1** : au moins une anomalie atteint le seuil `--fail-on` (par défaut, `settings.fail_on`) ;
- **2** : erreur de projet ou d'utilisation, avec un message sur la sortie d'erreur.

Ces codes permettent d'intégrer `reqtrack analyse` dans une chaîne d'intégration continue.

## Rapports

Rapports types (`reqtrack presets`) :

| Nom | Titre | Paramètre |
|---|---|---|
| `synthese_couverture` | Synthèse de couverture (avec le graphe des documents) | — |
| `matrice_tracabilite` | Matrice de traçabilité | — |
| `non_couverts` | Éléments non couverts | — |
| `anomalies` | Anomalies | — |
| `liste_elements` | Liste des éléments | — |
| `matrice_verification` | Matrice de vérification | — |
| `synthese_vv` | Synthèse V&V par niveau | — |
| `tests_ko` | Tests en échec ou non exécutés | — |
| `derivees` | Exigences dérivées | — |
| `impact` | Analyse d'impact | `--param element=DOC:ID` |
| `comparaison` | Comparaison avec un instantané | `--param snapshot=FICHIER` |
| `presentation_documents` | Présentation des documents (plan, éléments, tableaux, images) | `--param documents=ALIAS` (facultatif) |
| `matrice_conformite` | Matrice de conformité (synthèse, niveaux attendus et convenus, justification) | — |
| `fiches_exigences` | Fiches des exigences (rapport conçu : par document et par section, fiche, contenu, alerte en cas d'échec, tableau aval) | — |
| `dossier_verification` | Dossier de vérification (rapport conçu : cas de test de chaque exigence, verdicts, résultats, alertes) | — |

Un rapport personnalisé est soit une liste de sections (ci-dessous), soit un rapport conçu, arbre
de blocs (voir [Rapports conçus](#rapports-conçus)). Il est décrit dans la clé `reports` du
projet, ou dans un fichier séparé. Les quinze types de section sont : `summary`, `coverage`, `matrix`,
`uncovered`, `elements`, `issues`, `verification_matrix`, `vv_summary`, `failed_tests`,
`impact`, `diff`, `derived`, `documents_graph`, `document` et `conformity`. Chaque section peut
préciser :

- ses documents et ses liens ;
- ses colonnes, y compris `attr:<nom>`, `section` et `revisions` (« nombre (auteurs) ») ;
- ses filtres : regex sur l'identifiant, le titre, le texte, la section (`section_regex`) et
  les attributs ; couverture ; statut V&V ; dérivation ;
- son tri (préfixe `-` pour un ordre décroissant) et ses options.

L'assistant de l'interface produit exactement ce YAML :

```yaml
reports:
  - name: exigences_nfr
    title: Exigences non fonctionnelles de la SRS
    format: xlsx
    output: ../build/exigences_nfr.xlsx
    sections:
      - kind: elements
        documents: [SRS]
        columns: [id, title, 'attr:justification', covered_by, vstatus]
        filters: {id_regex: '_NFR_'}
        sort: [id]
```

La section `documents_graph` donne le tableau des liens (aval, amont, nature, couverts, total,
taux) et celui des documents modificateurs ; en HTML, elle ajoute l'image du graphe des
documents (SVG intégré).

La section `document` présente chacun de ses documents comme l'original : ses titres, puis
chaque élément à sa place avec son texte, ses tableaux, ses images et, selon les options
`attributes` et `status`, ses attributs et son statut V&V. La colonne `text` des autres
sections rend elle aussi les tableaux et les images d'un élément Word (en XLSX, une image
devient « [image : texte de remplacement] »).

Caractéristiques des formats de sortie :

- **HTML** autonome : styles intégrés, sommaire, logo, graphe et images intégrés.
- **DOCX** : tableaux ombrés selon le statut, sections en paysage pour les matrices, tableaux et
  images des exigences reproduits.
- **XLSX** : une feuille par tableau, filtres automatiques, volets figés. Une cellule
  commençant par `=` reste du texte, jamais une formule.

### Rapports conçus

Un rapport conçu organise les éléments capturés en un arbre de blocs : boucles, conditions,
contenus et mise en page. Le concepteur de l'interface (onglet Rapports, « Nouveau » ou
« Modifier ») le construit par glisser-déposer, avec un aperçu en direct sur les données de la
dernière analyse ; il produit exactement ce YAML, enregistré dans la clé `reports` du projet :

```yaml
reports:
  - name: fiches_srs
    title: Fiches des exigences logicielles
    format: docx
    output: ../build/fiches_srs.docx
    page: {size: A4, margins_mm: 20, toc: true, numbering: true, header: '{report.title}',
           footer: 'Page {page}/{pages}', template: modeles/modele_reqtrack.docx}
    body:
      - type: loop                       # pour chaque groupe g d'éléments de la SRS, par section
        over: elements
        of: SRS
        var: g
        group_by: section
        children:
          - {type: heading, level: 1, text: '{g.key}'}
          - type: loop                   # pour chaque élément e du groupe
            over: items
            of: g
            var: e
            children:
              - {type: heading, level: 2, text: '{e.id} : {e.title}'}
              - type: fields
                rows:
                  - {label: Sources, value: '{e.references}'}
                  - {label: Statut V&V, value: '{e.vstatus}', status: e}
              - {type: element_text, of: e}
              - type: if
                conditions: [{field: e.vstatus, op: is, value: FAILED}]
                children:
                  - {type: paragraph, style: alert, text: 'Vérification en échec.'}
              - type: table
                title: Couverture aval
                rows: {over: downstream, of: e, var: a, max_depth: 1}
                columns:
                  - {label: Identifiant, value: '{a.id}', width: 30}
                  - {label: Titre, value: '{a.title}', width: 50}
                  - {label: Statut V&V, value: '{a.vstatus}', width: 20}
                empty: Aucun élément aval.
```

Blocs (`type`) :

| Famille | Blocs |
|---|---|
| Boucle | `loop` : `over` (source), `of` (ce qu'on parcourt), `var` (nom de la variable), `filters`, `sort`, `group_by`, `limit`, `empty` (texte si aucune itération), et selon la source `kind`, `max_depth`, `role`, `severities`, `attribute`. |
| Condition | `if` : `conditions` (`field`, `op`, `value`), `match: all` (ET) ou `any` (OU), branche `else` (liste de blocs). |
| Contenu | `heading` (`level`, `text`), `paragraph` (`text`, `style` : `normal`, `note`, `alert`, `quote`, `bullet`, `caption`), `fields` (fiche : `rows` de `label`, `value`, `status`), `table` (`title`, `rows` : une boucle, `columns` de `label`, `value`, `width` en %, `row_status`, `total`, `empty`), `element_text` (contenu de l'élément `of`, tableaux et images compris), `image` (`path`, `width_mm`, `caption`). |
| Mise en page | `section` (`orientation`, `break_before`), `columns` puis `column` (`width`), `page_break`, `toc` (sommaire). |
| Prédéfini | `predefined` : une section des rapports à sections (`section`, `level`). |

Sources de boucle :

| `over` | `of` | Variable |
|---|---|---|
| `documents` | alias ou liste d'alias (tous par défaut), filtrés par `role` | document |
| `elements` | document ou alias | élément |
| `downstream`, `upstream` | élément (`kind`, `max_depth` : 0 pour toute la chaîne) | élément, avec `depth` et `link_kind` |
| `tests` | exigence | cas de test |
| `results` | cas de test | résultat |
| `headings` | document ou alias | titre du plan |
| `issues` | projet, document, alias ou élément (`severities`) | anomalie |
| `links` | projet | lien et sa couverture |
| `conformity` | document ou alias | ligne de la matrice de conformité |
| `values` | élément (`attribute`) | valeur d'un attribut |
| `items` | groupe | élément du groupe |

Une boucle groupée (`group_by` : un champ de la variable, par exemple `section`, `doc`,
`vstatus` ou `attr.<nom>`) parcourt des groupes (`{g.key}`, `{g.count}`) ; la boucle `items`
parcourt les éléments d'un groupe.

Champs `{variable.champ}` (`{{` donne une accolade) :

- élément : `id`, `title`, `text`, `doc`, `location`, `section`, `references`, `covered_by`,
  `vstatus`, `verdict`, `derivation`, `derived_justification`, `revisions`, `attr.<nom>`,
  `count_down`, `count_up`, `issue_count`, `worst_issue`, `depth`, `link_kind`… ;
- document : `alias`, `title`, `description`, `path`, `type`, `role`, `count`, `issue_count` ;
- groupe : `key`, `count` ; titre : `label`, `number`, `title`, `level` ;
- anomalie : `severity`, `code`, `message`, `doc`, `element`, `location`, `check` ;
- lien : `label`, `downstream`, `upstream`, `kind`, `covered`, `total`, `percent` ;
- ligne de conformité : `id`, `title`, `expected`, `agreed`, `gap`, `comment`, `date`, `vstatus`,
  `justification` ;
- partout : `{project.name}`, `{project.version}`, `{project.description}`, `{report.title}`,
  `{report.author}`, `{report.name}`, `{date}` ; dans l'en-tête et le pied : `{page}`, `{pages}`.

Opérateurs des conditions : `is`, `is_not`, `contains`, `matches` (expression régulière),
`empty`, `not_empty`, `gt`, `lt`, `ge`, `le`, `in` (liste séparée par des virgules). Les statuts se comparent par leur code (`VERIFIED`, `FAILED`, `NOT_RUN`,
`NOT_TESTED`…).

Mise en page (`page`) : `size` (A4, A3, Letter), `orientation`, `margins_mm`, `cover` (page de
garde), `toc` et `toc_depth`, `numbering` (titres 1, 1.1, 1.1.1), `font`, `font_size`, `accent`,
`table_style` (`grid`, `bands`, `plain`), `header`, `footer`, `template` et `styles` (voir
ci-dessous). Seuls les réglages différents des valeurs par défaut sont écrits.

Les erreurs (variable hors de portée, champ inconnu, source incompatible, expression invalide,
document inconnu) sont relevées avec le chemin du bloc, par exemple `body[0].children[2]` :
le concepteur affiche le bloc en rouge, la génération refuse le rapport. Les blocs
conteneurs s'imbriquent sur 8 niveaux au plus, et un rapport produit au plus 200 000 blocs. En XLSX, chaque
tableau a sa feuille (colonne « Contexte » : le titre qui le précède) et la feuille « Rapport »
reprend le reste à plat.

### Modèle de document

Un modèle de document Word (`.docx` ou `.dotx`) donne aux rapports la présentation de
l'entreprise. Il est déclaré :

- pour tout le projet, rapports types compris : `settings.report_template:
  modeles/modele_societe.docx` (chemin relatif au projet ; onglet Projet, « Modèle de rapport
  par défaut ») ;
- pour un rapport conçu : `page.template`, qui vaut `project` (modèle du projet, par défaut),
  un chemin propre au rapport, ou `none` (présentation REQTRACK) ;
- en ligne de commande : `--template FICHIER` ou `--no-template`.

Ce qui est repris :

- la **première page** du modèle, jusqu'au premier saut de page ou de section, devient la page
  de garde ; le reste du modèle ne sert qu'à ses styles ;
- ses **champs** sont remplacés dans la page de garde (paragraphes, tableaux, zones de texte)
  et dans les en-têtes et pieds de page : `{report.title}`, `{report.author}`, `{report.name}`,
  `{project.name}`, `{project.version}`, `{project.description}`, `{date}` et `{documents}`,
  même découpés en plusieurs morceaux par Word ; un champ inconnu reste tel quel et est signalé ;
- en **DOCX** : la page, les marges, les styles, les polices, les couleurs, les en-têtes et les
  pieds du modèle ; les titres de niveau N prennent « Heading N » (ou son nom localisé,
  « Titre N ») ; `page.styles` associe un autre style à un type de bloc (`heading1` à
  `heading4`, `paragraph`, `note`, `alert`, `quote`, `bullet`, `caption`, `table`, `fields`) ;
- en **HTML** : la page de garde (texte, tableaux, logo), les polices et les couleurs des
  titres et des en-têtes de tableau ;
- en **XLSX** : une feuille « Page de garde » en tête, et les couleurs et la police du modèle
  dans les en-têtes de tableau.

Les fonds de statut des lignes (vérifiée, échec, non exécutée) sont conservés. Le modèle n'est
jamais modifié : il est lu puis copié en mémoire, et un rapport dont la sortie serait le modèle
est refusé. Un modèle par défaut absent ou illisible est signalé par un avertissement à
l'analyse ; la génération d'un rapport dont le modèle est introuvable ou invalide échoue avec
un message explicite.

« Créer un modèle… » (onglet Projet ou concepteur) écrit un modèle de départ : page de garde
(emplacement du logo, `{report.title}` en style Titre, `{project.name} — version
{project.version}`, tableau Auteur / Date / Documents), styles nommés (titres en couleur,
« Encadré note », « Encadré alerte », « Tableau REQTRACK », « Fiche »), en-tête
`{report.title}` et pied « Page / Pages » absents de la première page, puis une page de mode
d'emploi. On l'ouvre ensuite dans Word pour y mettre le logo, les couleurs et les polices de
l'entreprise. L'exemple `docs/modeles/modele_reqtrack.docx` est utilisé par le rapport conçu
`fiches_srs` de la documentation de REQTRACK.

## Boucle de tests JUnit

```bash
pytest --junitxml=build/junit.xml
```

```bash
reqtrack junit2md build/junit.xml -o build/RTU.md --id-pattern 'TU_\w+_\d{4}_[a-z]' --project projet.rqtk.yaml
```

Les identifiants de cas sont cherchés dans `classe::nom` et dans les propriétés des cas. Chaque
identifiant reçoit un verdict `PASS` ou `FAIL` :

- `PASS` si tous les cas JUnit qui le citent ont réussi (`passed`) ;
- `FAIL` si l'un d'eux a échoué (`failed`), est en erreur (`error`) ou n'a pas été exécuté
  (`skipped`).

Un `FAIL` est toujours suivi d'une justification, construite à partir des messages des cas non
réussis (« Échec : … », « Erreur : … », « Non exécuté : … »). Chaque entrée du rapport produit
suit le gabarit :

```text
[Test] TU_REQTRACK_0010_a : Titre du cas

[Resultat] FAIL

[Justification] Échec : assert 1 == 2 (tests.unit.test_a::test_TU_REQTRACK_0010_a_ok)
```

L'option `--template FICHIER` remplace ce gabarit ; ses champs sont `{id}`, `{title}`,
`{title_suffix}`, `{verdict}`, `{justification}`, `{justification_block}`, `{message}`,
`{cases}`, `{version}` et `{date}`.

Avec `--project`, la conversion refuse d'écrire sur un document déclaré du projet, et les
titres des cas sont repris des plans de test (documents de rôle `test`). Le fichier produit se
déclare ensuite comme document de rôle `résultat`, de préférence modificateur du plan (section
suivante). Une vérification `attribute_required` avec `when_attribute: verdict` et
`when_pattern: FAIL` impose la justification de chaque échec.

## Documents modificateurs

Un rapport de test n'a pas besoin de répéter les références de chaque cas : il peut être
déclaré **document modificateur** du plan qu'il complète. Seuls les résultats y sont capturés.

```yaml
documents:
  - {alias: PTU, path: PTU_REQTRACK.md, type: PLAN_TEST}
  - {alias: RTU, path: RTU_REQTRACK.md, type: RAPPORT_TEST, modifies: PTU}
```

- Chaque bloc capturé dans RTU (par exemple `[Test] TU_REQTRACK_0010_a` suivi de `[Resultat]` et
  `[Justification]`) complète le cas de même identifiant de PTU. Ses attributs (`verdict`,
  `justification`) s'ajoutent à ceux du cas ; ceux du cas, capturés dans PTU, ne sont pas
  modifiés. Si plusieurs blocs complètent un même cas, le dernier appliqué l'emporte (ordre des
  documents, puis ordre dans le document).
- Un bloc qui cite un indice antérieur (`_a` alors que le plan est à `_b`) complète l'indice
  courant, avec l'avertissement `modifier_obsolete`. Un bloc sans cas correspondant est ignoré,
  avec l'avertissement `modifier_unknown`.
- Les blocs ne sont pas des éléments : un modificateur n'a pas de lien (le lien `résultat` est
  inutile et refusé), il ne peut pas se modifier lui-même ni modifier un autre modificateur.
- Pour la V&V, les blocs d'un modificateur de rôle `résultat` sont les résultats des cas du plan.
  Les vérifications déclarées sur le modificateur (verdict valide, justification d'un FAIL)
  s'appliquent à ses blocs.
- Dans l'IHM, l'onglet Projet a une colonne « Modifie », et le dialogue de document une liste
  « Document modifié ». Le détail d'un cas (onglet Éléments) marque les attributs issus d'un
  modificateur et liste les blocs « Complété par ». Le cycle en V relie le rapport à son plan par
  une flèche pointillée.
- `reqtrack analyse` affiche une section « Documents modificateurs » : document modifié, nombre
  de blocs et cas complétés.

Le mode lien reste possible. Le rapport est alors un document ordinaire, relié au plan par un
lien `résultat`, et ses blocs citent le cas par une règle de référence. L'exemple
`examples/demo` illustre ce mode ; la documentation `docs/` et le modèle `reqtrack init`
utilisent le mode modificateur.

## Matrice de conformité

Le document de besoins porte, pour chaque exigence, le **niveau de conformité attendu**. Le
**niveau convenu** avec le client est saisi dans REQTRACK, avec un commentaire, et rangé dans un
fichier YAML dédié : il n'est jamais écrit dans un document.

```yaml
conformity:
  file: reqtrack_docs.conformite.yaml   # niveaux convenus, écrit par REQTRACK
  documents: [BU]                       # documents de besoins concernés
  attribute: conformite                 # attribut du niveau attendu, capturé dans le document
  levels: [C, PC, NC, N/A]              # du plus au moins conforme
  not_applicable: N/A
```

- **Niveau attendu.** C'est un attribut capturé comme les autres. Le type standard
  `EXIGENCE_BALISEE` lit la ligne `[Conformité] C` (ou PC, NC, N/A) ; la vérification standard
  `CONFORMITE_VALEURS` contrôle ses valeurs.
- **Niveaux convenus.** Le fichier des accords est écrit par l'onglet Conformité, à
  l'enregistrement du projet, ou par l'API (`set_agreement`, `save_agreements`), toujours par la
  garde : il ne peut pas désigner un document déclaré. Chaque accord porte le niveau, le
  commentaire et la date ; la forme courte `ID: C` est acceptée.

  ```yaml
  agreements:
    BU:
      BU_REQTRACK_0001: {level: C, date: '2026-12-11'}
      BU_REQTRACK_0014: {level: PC, comment: Exécutable Windows livré séparément, date: '2026-12-11'}
  ```
- **Justification automatique.** Elle est construite à partir de la traçabilité : éléments aval,
  par document, puis cas de test avec leur verdict, par exemple « Couverte par SRS : SP_…, SP_… ;
  SDS : AL_… — vérifiée par PTA : TA_… (Réussi) ». Une exigence sans élément aval est « Non
  couverte ».
- **Synthèse.** Pour chaque document : décomptes par niveau attendu et par niveau convenu,
  exigences sans accord, écarts (niveau convenu moins conforme que l'attendu), taux de
  conformité (exigences convenues au premier niveau sur les exigences applicables, hors N/A).
- **Anomalies.**

  | Code | Sévérité | Cas |
  |---|---|---|
  | `conformity_invalid` | erreur | niveau attendu ou convenu hors des niveaux |
  | `conformity_expected_missing` | avertissement | exigence sans niveau attendu |
  | `conformity_missing` | avertissement | exigence sans niveau convenu |
  | `conformity_comment_missing` | avertissement | niveau convenu autre que le premier, ou en écart, sans commentaire |
  | `conformity_unverified` | avertissement | premier niveau convenu, mais exigence non couverte, ou en échec, non exécutée, non testée |
  | `conformity_gap` | information | écart commenté |
  | `conformity_unknown` | avertissement | accord d'un identifiant absent ou d'un document non concerné |
  | `conformity_obsolete` | avertissement | accord d'un indice antérieur, appliqué à l'indice courant |
- **Rapport.** La section `conformity` (options `levels`, avec `none` pour « sans accord », et
  `gaps_only`) et le rapport type `matrice_conformite` donnent la synthèse puis une ligne par
  exigence, en HTML, DOCX (paysage) et XLSX (filtres, volets figés).

## Exemple : la documentation de REQTRACK

Le répertoire `docs/` contient la documentation d'ingénierie de l'outil, écrite au format
qu'il analyse : besoin (BU), SRS, SDS, SDD, plans de test (PTA, PTV, PTI, PTU) et rapports de
test (RTA, RTV, RTI, RTU). Les rapports sont des documents modificateurs de leur plan : on
compte 12 documents, 459 éléments et 163 blocs de résultat. Le projet
`docs/reqtrack_docs.rqtk.yaml` les décrit, uniquement avec les types et les vérifications de la
bibliothèque standard. Le besoin, la SRS, la SDS et la SDD y sont lus dans leur version Word
(`docs/*.docx`) ; les plans et les rapports de test, que la campagne réécrit, restent en
Markdown. Chaque besoin porte son niveau de conformité attendu (`[Conformité] C`), et le fichier
`docs/reqtrack_docs.conformite.yaml` les niveaux convenus. Deux exigences dérivées justifiées
illustrent les dérivées à des niveaux différents : SP_REQTRACK_NFR_0150_a dans la SRS
(identification de la version) et SDD_REQTRACK_NFR_0080_a dans la SDD. REQTRACK s'analyse donc
lui-même :

```bash
reqtrack analyse docs/reqtrack_docs.rqtk.yaml
```

```bash
reqtrack report docs/reqtrack_docs.rqtk.yaml --preset synthese_vv -o build/synthese_vv.html
```

```bash
reqtrack report docs/reqtrack_docs.rqtk.yaml --preset matrice_conformite -o build/matrice_conformite.xlsx
```

```bash
reqtrack-gui docs/reqtrack_docs.rqtk.yaml
```

Les fichiers `docs/*.docx` sont générés à partir des sources Markdown par
`python3 docs/build_docx.py`. Un essai d'intégration vérifie que chaque DOCX lu par le projet
capture les mêmes éléments, titres, références et attributs que sa source.

La matrice de conformité reflète la dernière campagne : un besoin convenu C que les rapports de
test ne déclarent pas vérifié est signalé par l'avertissement `conformity_unverified`. C'est le
cas de BU_REQTRACK_0014 (portabilité) tant que TA_REQTRACK_0008_a n'a pas reçu les résultats de
l'intégration continue (`--portabilite`, ci-dessous).

## Développement et tests

```bash
pip install -e ".[test]"
```

```bash
python -m pytest -q --cov=reqtrack
```

Les essais de l'interface graphique demandent tkinter et un affichage ; sans affichage, ils sont
ignorés. Sous Linux sans écran, lancez-les avec Xvfb :

```bash
xvfb-run -a python -m pytest -q
```

Le nom de chaque essai porte l'identifiant du cas de test (`test_TU_REQTRACK_0350_a_…`,
`test_TI_…`, `test_TV_…`, `test_TA_…` selon le répertoire), ce qui permet de produire les
rapports RTU, RTI, RTV et RTA avec `reqtrack junit2md`. Les essais ne modifient jamais `docs/`
ni `examples/` : ceux qui écrivent travaillent sur une copie dans un répertoire temporaire.

Une campagne complète se lance par le script de développeur `docs/run_campaign.py` : pytest
niveau par niveau (`tests/unit`, `integration`, `validation`, `acceptance`), rapports JUnit et
captures d'écran des démonstrations dans `build/campagne/`, conversion par `reqtrack junit2md`,
puis bilan V&V (`docs/bilan_vv.yaml`) en HTML, DOCX et XLSX dans `build/`. Avec
`--update-docs`, le script (et non REQTRACK) remplace les résultats des rapports
`docs/RT*_REQTRACK.md` en conservant leur en-tête :

```bash
xvfb-run -a python docs/run_campaign.py --update-docs
```

Le cas de portabilité TA_REQTRACK_0008_a demande Linux et Windows avec Python 3.12. Le
workflow GitHub Actions « Portabilité » exécute toute la suite sur ces deux postes. Chaque
poste écrit le résumé de son rapport JUnit dans son journal. `--portabilite` reporte ces verdicts
dans le rapport RTA. Le script prend le numéro d'une exécution du workflow, dont il lit les
journaux par `gh run view --log`, ou un répertoire d'artefacts téléchargés par `gh run download`.
Le numéro de la dernière exécution s'obtient ainsi :

```bash
gh run list --workflow Portabilité --limit 1
```

Remplacez ensuite `EXECUTION` par ce numéro :

```bash
xvfb-run -a python docs/run_campaign.py --update-docs --portabilite EXECUTION
```

Les captures de la notice sont produites par `docs/notice/make_screenshots.py`, qui pilote
l'interface sur des copies de `examples/demo` et de `docs/` dans un répertoire temporaire.
Le script peut ne refaire que les captures nommées. `docs/build_docx.py` produit ensuite les
versions Word, images et légendes comprises :

```bash
xvfb-run -a -s "-screen 0 1440x900x24" python docs/notice/make_screenshots.py
```

```bash
python docs/build_docx.py
```

Organisation du code :

```text
reqtrack/
  core/        modèle, projet YAML, capture, graphe, V&V, vérifications, impact, orchestrateur, JUnit
  extractors/  registre et extracteurs DOCX, PDF, texte, JUnit XML
  reports/     spécifications, sections, rapports types, rendus HTML, DOCX, XLSX
  gui/         application tkinter et onglets
  cli.py       ligne de commande
  guard.py     garde d'écriture (documents protégés, écritures atomiques)
docs/          documentation d'ingénierie (cycle en V) et projet REQTRACK correspondant
docs/notice/   notice d'utilisation illustrée et script de ses captures d'écran
tests/         essais unitaires (TU), d'intégration (TI), de validation (TV) et d'acceptation (TA)
examples/      projet d'exemple (DOCX, PDF, Markdown, JUnit) et générateur du jeu volumineux
```
