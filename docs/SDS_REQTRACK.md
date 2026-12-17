# REQTRACK — Spécification de conception logicielle (SDS)

| Référence | SDS_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document amont | SRS_REQTRACK |
| Documents aval | SDD_REQTRACK, PTI_REQTRACK |
| Statut | Projet — en relecture |

## 1. Introduction

Ce document décrit l'architecture logicielle de REQTRACK : décomposition en composants, responsabilités, interfaces, flux de données, formats de fichiers et principes transverses. Les exigences de conception suivent le gabarit `[Exigence] AL_REQTRACK_(FR|NFR)_NNNN_x : Titre`, suivi d'une description et de `[Source]` listant les exigences SRS couvertes. Elles sont détaillées dans SDD_REQTRACK et vérifiées par le plan de tests d'intégration PTI_REQTRACK.

## 2. Vue d'ensemble

```text
                +-------------------- reqtrack.gui (tkinter) --------------------+
                |  App, onglets, éditeurs, concepteur de rapport, testeur regex  |
                +-------------------------------+--------------------------------+
                                                |            reqtrack.cli (argparse)
                                                v                    |
  +------------------------------- reqtrack.reports -----------------+-------------+
  |  ReportSpec -> sections ou arbre de blocs -> ReportData -> rendus HTML/DOCX/XLSX |
  |  modèle de document Word (page de garde, styles) appliqué par les rendus        |
  +---------------------------------------+-----------------------------------------+
                                          v
  +---------------------------------- reqtrack.core --------------------------------+
  | model, project_io, capture, graph, checks, vv, impact, conformity,              |
  | analysis, richtext                                                              |
  +-------------------+-------------------------------------------------------------+
                      v
  +------------------------------ reqtrack.extractors ------------------------------+
  |  registre | docx | pdf | markdown/texte | junit xml   -> TextSource            |
  +----------------------------------------------------------------------------------+
```

Flux d'une analyse : projet YAML → validation → pour chaque document : extraction (TextSource) → capture (éléments, via cache) → graphe de traçabilité (résolution, couverture) → vérifications → statuts V&V → matrice de conformité → AnalysisResult, consommé par l'IHM, la CLI et les rapports.

## 3. Exigences de conception

### 3.1 Principes transverses

[Exigence] AL_REQTRACK_NFR_0010_a : Découpage en paquets

Le logiciel est organisé en un paquet Python `reqtrack` comprenant les sous-paquets `core`, `extractors`, `reports`, `gui` et le module `cli`. Les dépendances sont unidirectionnelles : `gui` et `cli` dépendent de `reports` et `core` ; `reports` dépend de `core` ; `core` dépend de `extractors` via son registre. Aucun module hors de `gui` n'importe tkinter. Les extracteurs, rendus de rapport, constructeurs de section et vérifications sont enregistrés dans des registres (dictionnaires alimentés par des fonctions `register_*`), et des extensions externes peuvent être chargées depuis la liste `plugins` du projet (modules Python importés au chargement).

[Source] SP_REQTRACK_NFR_0050_a, SP_REQTRACK_NFR_0060_a, SP_REQTRACK_NFR_0100_a

[Exigence] AL_REQTRACK_NFR_0020_a : Dépendances externes

Les bibliothèques tierces (python-docx, pdfplumber, pypdf, openpyxl, PyYAML, ttkbootstrap) sont importées de façon paresseuse par une fonction utilitaire unique qui, en cas d'absence, lève une erreur indiquant le paquet pip à installer. pdfplumber est le moteur PDF principal et pypdf le moteur de repli. ttkbootstrap est facultative : son absence fait seulement afficher l'interface avec le thème standard.

[Source] SP_REQTRACK_NFR_0010_a, SP_REQTRACK_FR_0303_a, SP_REQTRACK_NFR_0080_a

[Exigence] AL_REQTRACK_NFR_0030_a : Isolation des dépendances système

Les chemins sont manipulés avec `pathlib`. Les seuls traitements dépendant du système d'exploitation (ouverture d'un fichier avec l'application associée, emplacement du répertoire de préférences) sont regroupés dans le module `reqtrack.system`.

[Source] SP_REQTRACK_NFR_0020_a, SP_REQTRACK_FR_0912_a

[Exigence] AL_REQTRACK_NFR_0040_a : Libellés centralisés

Tous les libellés de l'interface, des messages d'anomalie et des rapports sont définis dans le module `reqtrack.i18n` et obtenus par une fonction de traduction à paramètres nommés.

[Source] SP_REQTRACK_NFR_0110_a

[Exigence] AL_REQTRACK_NFR_0050_a : Unicode

Toutes les lectures et écritures de fichiers texte précisent l'encodage UTF-8 ; la lecture des documents texte accepte la marque d'ordre d'octets et se replie sur cp1252 en cas d'échec de décodage ; le YAML est écrit avec les caractères Unicode non échappés.

[Source] SP_REQTRACK_NFR_0090_a

[Exigence] AL_REQTRACK_NFR_0060_a : Gestion des erreurs

Les erreurs sont représentées par une hiérarchie d'exceptions propre à l'outil. Les erreurs survenant dans le traitement d'un document, d'une règle ou d'une vérification sont interceptées par l'orchestrateur d'analyse et converties en anomalies de sévérité erreur, sans interrompre les autres traitements.

[Source] SP_REQTRACK_NFR_0080_a, SP_REQTRACK_FR_0308_a

[Exigence] AL_REQTRACK_NFR_0070_a : Tests et documentation

Le dépôt comprend un répertoire `tests` (pytest) dont chaque test porte dans son nom l'identifiant du cas de test TU ou TI qu'il réalise, un fichier README décrivant installation et usage, un guide des règles d'expressions régulières, une notice d'utilisation illustrée de captures d'écran (`docs/notice`, en Markdown et en Word) et la documentation d'ingénierie dans `docs`, accompagnée d'un projet REQTRACK l'analysant. Chaque rapport de test produit par la campagne cite comme version testée le numéro de version du paquet.

[Source] SP_REQTRACK_NFR_0100_a, SP_REQTRACK_NFR_0120_a, SP_REQTRACK_NFR_0150_a

[Exigence] AL_REQTRACK_NFR_0080_a : Accès en lecture seule aux documents

Les extracteurs ouvrent les documents exclusivement en lecture binaire et ne disposent d'aucune fonction d'écriture. Toutes les écritures de fichiers de l'outil (projet, cache, instantanés, rapports, conversions, préférences, journaux) passent par une garde d'écriture unique qui refuse toute destination égale à un document déclaré du projet chargé et toute destination existante lorsque l'écrasement n'est pas autorisé. Aucun composant ne renomme, ne déplace ni ne supprime de document.

[Source] SP_REQTRACK_NFR_0130_a

[Exigence] AL_REQTRACK_NFR_0090_a : Thème de l'interface

Un module unique de l'IHM, `gui.theme`, applique le thème de l'interface ; c'est le seul à connaître la bibliothèque de thèmes ttkbootstrap. Les onglets et dialogues restent écrits avec les widgets `tkinter.ttk` : le thème fournit les styles de ces widgets, sans remplacer leurs classes. Les widgets Tk ordinaires (textes, canevas des vues dessinées, libellés colorés) gardent leurs couleurs ; seul leur fond, quand ils n'en ont pas de propre, suit celui du thème. Le thème choisi est appliqué au démarrage depuis les préférences et peut être changé par le menu Outils sans redémarrage. Une absence ou une erreur de la bibliothèque est journalisée et donne le thème standard de Tk.

[Source] SP_REQTRACK_NFR_0140_a, SP_REQTRACK_NFR_0010_a

### 3.2 Modèle et persistance

[Exigence] AL_REQTRACK_FR_0010_a : Composant Modèle

Le module `core.model` définit, sous forme de classes de données sans dépendance d'entrée-sortie, les objets : projet, référence de document, type de document et ses règles (début, fin, référence, attribut, révision, options d'expression régulière), lien entre documents, spécification de vérification, élément capturé, référence, localisation. Le type de document porte l'option de dérivation (marqueur et attribut de justification) et l'élément porte sa classification de dérivation.

[Source] SP_REQTRACK_FR_0103_a, SP_REQTRACK_FR_0201_a, SP_REQTRACK_FR_0501_a, SP_REQTRACK_FR_0502_a, SP_REQTRACK_FR_0608_a

[Exigence] AL_REQTRACK_FR_0020_a : Composant Persistance YAML

Le module `core.project_io` charge et enregistre le projet YAML (chargement sûr, version de schéma et migration, chemins relatifs), valide le projet et produit la liste des défauts avec leur chemin de clé YAML, importe et exporte des bibliothèques de types, et lit et écrit les préférences utilisateur. Au chargement, il fait charger par `core.library` les bibliothèques déclarées par le projet ; la validation signale leurs défauts et ceux des paramètres des documents et des vérifications génériques. Il fait aussi lire par `core.conformity` le fichier des accords de conformité, sans empêcher l'ouverture du projet : une erreur de lecture est signalée par la validation et bloque l'analyse.

[Source] SP_REQTRACK_FR_0101_a, SP_REQTRACK_FR_0102_a, SP_REQTRACK_FR_0104_a, SP_REQTRACK_FR_0105_a, SP_REQTRACK_FR_0211_a, SP_REQTRACK_FR_0212_a, SP_REQTRACK_FR_1201_a, SP_REQTRACK_NFR_0070_a

[Exigence] AL_REQTRACK_FR_0210_a : Format du fichier projet

Le fichier projet YAML comporte les clés de premier niveau `schema_version`, `project` (nom, version, description), `settings` (propagation des statuts, répertoire de cache, seuil d'échec, modèle de document des rapports, facultatif), `plugins`, `libraries` (chemins des bibliothèques, facultatif), `doc_types`, `documents`, `links`, `checks`, `reports`, `views` (vues filtrées, facultatif : nom, description, conditions document, attribut et expression, éléments sans l'attribut retenus) et `conformity` (matrice de conformité, facultatif : fichier des accords, documents, attribut du niveau attendu, niveaux, niveau non applicable). Un document peut porter les valeurs des paramètres de son type (`params`) ; une vérification peut citer une vérification générique (`use`). Les instantanés, le cache et les bibliothèques sont également des fichiers YAML portant `schema_version` ; une bibliothèque comporte les clés `library` (nom, version, description), `doc_types` et `checks`. Le fichier des accords de conformité porte `schema_version`, `project` et `agreements` (par document puis par identifiant : niveau, commentaire, date). Un rapport de `reports` est défini soit par ses `sections`, soit par sa mise en page (`page`) et son arbre de blocs (`body`) ; ces deux clés ne sont écrites que si elles sont présentes.

[Source] SP_REQTRACK_FR_0101_a, SP_REQTRACK_FR_0103_a, SP_REQTRACK_FR_0501_a, SP_REQTRACK_FR_0213_a, SP_REQTRACK_FR_1201_a, SP_REQTRACK_FR_1203_a, SP_REQTRACK_FR_1012_a, SP_REQTRACK_FR_1016_a, SP_REQTRACK_FR_0613_a, SP_REQTRACK_NFR_0070_a

[Exigence] AL_REQTRACK_FR_0280_a : Composant Bibliothèques

Le module `core.library` charge les bibliothèques déclarées par un projet et la bibliothèque standard, définie dans `core.stdlib`. Il résout un nom de type ou de vérification dans l'ordre projet, bibliothèques déclarées, bibliothèque standard. Il instancie un type générique avec les valeurs de paramètres d'un document : on obtient un type concret, seul connu de la capture, du cache, du graphe et des vues. Il produit aussi la vérification concrète d'une vérification qui cite une vérification générique. Ce module ne dépend ni de l'IHM ni des extracteurs. Le type standard des exigences balisées capture le niveau de conformité attendu (`[Conformité]`).

[Source] SP_REQTRACK_FR_0212_a, SP_REQTRACK_FR_0213_a, SP_REQTRACK_FR_0214_a, SP_REQTRACK_FR_0611_a, SP_REQTRACK_FR_1202_a

### 3.3 Extraction et capture

[Exigence] AL_REQTRACK_FR_0030_a : Interface d'extraction

Un extracteur est une fonction recevant un chemin et un dictionnaire d'options et retournant un objet `TextSource` composé du texte concaténé et d'une table de segments associant à chaque position du texte une localisation. Le `TextSource` peut aussi porter, repérés par leurs positions dans le texte, la structure des tableaux, les images et le contenu de chaque image. Le registre des extracteurs associe extensions de fichier et nom d'extracteur ; l'option `extractor` du type de document prévaut sur l'extension.

[Source] SP_REQTRACK_FR_0306_a, SP_REQTRACK_FR_0307_a

[Exigence] AL_REQTRACK_FR_0040_a : Extracteurs fournis

Le paquet `extractors` fournit les extracteurs `docx` (paragraphes et tableaux dans l'ordre, en-têtes et pieds optionnels, préfixe de style optionnel), `pdf` (page par page, pdfplumber puis pypdf), `text` (Markdown et texte brut) et `junit` (rendu normalisé des cas de test). L'extracteur `docx` relève en plus la structure de chaque tableau (lignes, cellules, fusions, lignes d'en-tête) et les images du corps et des cellules, dans la version analysée du texte, sans changer le texte extrait.

[Source] SP_REQTRACK_FR_0301_a, SP_REQTRACK_FR_0302_a, SP_REQTRACK_FR_0303_a, SP_REQTRACK_FR_0304_a, SP_REQTRACK_FR_0305_a, SP_REQTRACK_FR_0312_a, SP_REQTRACK_FR_0313_a

[Exigence] AL_REQTRACK_FR_0050_a : Composant Capture

Le module `core.capture` compile et valide les règles d'un type de document, prétraite le texte (lignes ignorées, zone d'analyse) en conservant la correspondance des positions, découpe le texte en éléments, puis applique à chaque bloc les règles de référence et d'attribut pour produire la liste des éléments du document. Sur option de la règle de début, un élément s'arrête au premier titre de la structure qui suit sa ligne de début. Le composant rattache à chaque élément les tableaux et les images de son étendue ; d'un tableau qui le dépasse, il ne garde que les lignes qui le recoupent et les lignes d'en-tête. Il rend aussi les titres et les images du document.

[Source] SP_REQTRACK_FR_0215_a, SP_REQTRACK_FR_0312_a, SP_REQTRACK_FR_0313_a, SP_REQTRACK_FR_0202_a, SP_REQTRACK_FR_0203_a, SP_REQTRACK_FR_0204_a, SP_REQTRACK_FR_0205_a, SP_REQTRACK_FR_0206_a, SP_REQTRACK_FR_0207_a, SP_REQTRACK_FR_0208_a, SP_REQTRACK_FR_0209_a, SP_REQTRACK_FR_0210_a, SP_REQTRACK_FR_0401_a, SP_REQTRACK_FR_0402_a, SP_REQTRACK_FR_0403_a

[Exigence] AL_REQTRACK_FR_0060_a : Cache de capture

Le module `core.cache` mémorise, dans un fichier YAML par document situé dans le répertoire de cache du projet, les éléments capturés, leur contenu riche, les titres du document et une empreinte calculée à partir du chemin, de la taille, de la date de modification du fichier et de la définition sérialisée du type de document. Les images sont écrites à part, une fois chacune, sous un nom tiré de l'empreinte de leur contenu ; une entrée dont une image manque n'est pas réutilisée.

[Source] SP_REQTRACK_FR_0405_a, SP_REQTRACK_FR_0407_a, SP_REQTRACK_NFR_0030_a

[Exigence] AL_REQTRACK_FR_0250_a : Révisions des documents Word

L'extracteur DOCX calcule lui-même le texte de chaque paragraphe à partir du XML, selon la version demandée (révisée ou d'origine). Il fournit dans le `TextSource` la liste des révisions : nature, auteur, date et étendue dans le texte analysé. Le composant Capture attribue à chaque élément les révisions situées dans son étendue. L'orchestrateur produit une anomalie d'information par document révisé.

[Source] SP_REQTRACK_FR_0309_a, SP_REQTRACK_FR_0310_a

[Exigence] AL_REQTRACK_FR_0260_a : Structure des documents

Les extracteurs fournissent dans le `TextSource` les titres qu'ils savent reconnaître, selon leurs options d'extraction (motif de nom de style, titres Markdown, signets) :
- DOCX : styles, niveaux hiérarchiques et numérotation automatique ;
- Markdown : lignes `#` ;
- PDF : signets.

Le module `core/structure.py` :
- remplace ces titres par ceux de l'expression de titre du type de document, s'il en a une, et limite le niveau retenu ;
- calcule, pour une position du texte, le chemin des titres englobants.

Le composant Capture renseigne la section de chaque élément, conservée dans le cache.

Le type de document peut aussi définir la numérotation de ses titres : une expression qui sépare le numéro de l'intitulé, appliquée à chaque titre retenu, et les séparateurs des niveaux d'un numéro, qui en donnent la profondeur quand le niveau n'est pas connu autrement.

[Source] SP_REQTRACK_FR_0311_a, SP_REQTRACK_FR_0406_a, SP_REQTRACK_FR_0314_a

### 3.4 Analyse

[Exigence] AL_REQTRACK_FR_0070_a : Composant Graphe de traçabilité

Le module `core.graph` construit l'index des éléments par document, le graphe orienté des documents et détecte ses cycles, résout les références des éléments selon la nature des liens, classe les références (résolue, inconnue, obsolète) et calcule pour chaque lien, et pour chaque groupe de liens de même nature vers un même document amont, la couverture et les éléments non couverts, ainsi que les éléments dérivés.

[Source] SP_REQTRACK_FR_0503_a, SP_REQTRACK_FR_0504_a, SP_REQTRACK_FR_0601_a, SP_REQTRACK_FR_0602_a, SP_REQTRACK_FR_0603_a, SP_REQTRACK_FR_0604_a, SP_REQTRACK_FR_0605_a

[Exigence] AL_REQTRACK_FR_0230_a : Classification de dérivation

Après la résolution des références, le composant Graphe de traçabilité attribue à chaque élément d'un document ayant au moins un lien amont une classification de dérivation (tracé, dérivé justifié, dérivé non justifié, dérivé non déclaré, incohérent) à partir des références résolues, du marqueur de dérivation et de l'attribut de justification déclarés dans son type de document, et calcule par document le décompte de chaque classe. Cette classification est la seule source utilisée par les vérifications, l'IHM et les rapports.

[Source] SP_REQTRACK_FR_0604_a, SP_REQTRACK_FR_0608_a, SP_REQTRACK_FR_0609_a, SP_REQTRACK_FR_0610_a

[Exigence] AL_REQTRACK_FR_0240_a : Documents modificateurs

Le composant Graphe de traçabilité indexe à part les éléments des documents déclarés modificateurs (attribut `modifies` du document dans le projet) : ces blocs ne participent ni aux liens, ni à la couverture, ni à l'impact. Après la résolution des références, il rattache chaque bloc à l'élément de même identifiant du document modifié (ou à son indice courant), lui superpose ses attributs sans modifier les attributs capturés, et conserve pour chaque élément la liste des blocs qui le complètent et pour chaque bloc son statut de rattachement. Le composant V&V obtient les résultats d'un cas de test auprès du graphe (éléments aval de nature `résultat` et blocs des modificateurs de rôle `résultat`) ; le composant Vérifications applique les vérifications aux blocs et signale les blocs rattachés à un indice courant ou sans correspondant ; le composant Persistance valide la déclaration ; l'IHM et la CLI présentent les documents modificateurs et le décompte des éléments complétés.

[Source] SP_REQTRACK_FR_0708_a

[Exigence] AL_REQTRACK_FR_0080_a : Composant Vérifications

Le module `core.checks` produit les anomalies : vérifications intégrées (doublons, références inconnues ou obsolètes, éléments non couverts, éléments dérivés, cycles, tests sans résultat) et vérifications déclaratives enregistrées dans un registre par type, dont la vérification de cohérence entre un attribut aval et un attribut amont, et les vérifications de justification et de cohérence de dérivation exploitant la classification de dérivation. Une vérification qui cite une vérification générique est d'abord rendue concrète par `core.library`. Une vérification déclarée désactivée n'est ni exécutée ni prise en compte pour le périmètre des contrôles de dérivation ; la validation du projet ne signale ses défauts qu'en avertissement. Le module indexe enfin les anomalies par élément, celles d'un bloc de document modificateur étant rattachées au cas qu'il complète, pour les vues de l'IHM.

[Source] SP_REQTRACK_FR_0404_a, SP_REQTRACK_FR_0606_a, SP_REQTRACK_FR_0607_a, SP_REQTRACK_FR_0705_a, SP_REQTRACK_FR_0609_a, SP_REQTRACK_FR_0610_a, SP_REQTRACK_FR_0611_a, SP_REQTRACK_FR_0612_a, SP_REQTRACK_FR_0920_a

[Exigence] AL_REQTRACK_FR_0090_a : Composant V&V

Le module `core.vv` détermine le verdict de chaque résultat, d'après la table des verdicts du type de son document, dont les réponses admises peuvent être des paramètres du type choisis par chaque document, le statut de chaque cas de test (résultat retenu selon la date ou l'ordre), le statut de vérification de chaque exigence et, sur option, sa propagation vers l'amont, et liste les cas de test sans résultat. La correspondance d'une réponse à un verdict est une fonction pure partagée avec les vérifications.

[Source] SP_REQTRACK_FR_0701_a, SP_REQTRACK_FR_0702_a, SP_REQTRACK_FR_0703_a, SP_REQTRACK_FR_0704_a, SP_REQTRACK_FR_0706_a, SP_REQTRACK_FR_0709_a

[Exigence] AL_REQTRACK_FR_0100_a : Composant Impact et évolutions

Le module `core.impact` calcule les parcours amont et aval d'un élément sur le graphe des éléments, enregistre et relit les instantanés YAML et compare l'analyse courante à un instantané. L'empreinte du texte d'un élément y comprend celles de ses images.

[Source] SP_REQTRACK_FR_0407_a, SP_REQTRACK_FR_0801_a, SP_REQTRACK_FR_0802_a, SP_REQTRACK_FR_0803_a, SP_REQTRACK_FR_0804_a

[Exigence] AL_REQTRACK_FR_0300_a : Composant Conformité

Le module `core.conformity`, sans dépendance à l'IHM ni aux extracteurs, lit et écrit le fichier des accords de conformité, établit la matrice de conformité des documents concernés à partir du graphe de traçabilité et du résultat de la V&V et produit les anomalies de conformité. Pour chaque exigence, il réunit le niveau attendu (attribut capturé), le niveau convenu (accord), l'écart, le statut de vérification et la justification, construite par le parcours aval de `core.impact`. Il calcule la synthèse de chaque document. Le fichier des accords n'est écrit que par la garde d'écriture, après la protection des documents du projet. La matrice est une fonction pure : l'IHM la recalcule après une saisie sans relancer l'analyse.

[Source] SP_REQTRACK_FR_1201_a, SP_REQTRACK_FR_1203_a, SP_REQTRACK_FR_1204_a, SP_REQTRACK_FR_1205_a, SP_REQTRACK_NFR_0130_a

[Exigence] AL_REQTRACK_FR_0320_a : Composant Vues filtrées

Le module `core.views`, sans dépendance à l'IHM ni aux extracteurs, projette un `AnalysisResult` complet sur une vue du projet : il calcule le périmètre de la vue sur le graphe de traçabilité (éléments retenus, aval et ancêtres), copie les éléments retenus en retirant les références vers les éléments écartés, ne garde que les liens du cadre de la vue (document aval filtré ou en aval d'un document filtré), puis reconstruit sur ces copies le graphe, la V&V, les vérifications et la matrice de conformité. Le résultat projeté garde le résultat complet dont il est issu : l'IHM change de vue sans relancer l'analyse et sans relire les documents. La CLI et les rapports appliquent la vue au résultat de l'analyse. Le résultat complet n'est jamais modifié.

[Source] SP_REQTRACK_FR_0613_a

[Exigence] AL_REQTRACK_FR_0110_a : Orchestrateur d'analyse

Le module `core.analysis` enchaîne validation, extraction, capture, graphe, vérifications, V&V et matrice de conformité, rapporte la progression par une fonction de rappel, s'interrompt sur demande via un événement d'annulation et retourne un objet `AnalysisResult` immuable rassemblant tous les résultats et la durée de l'analyse.

[Source] SP_REQTRACK_FR_0913_a, SP_REQTRACK_NFR_0030_a

[Exigence] AL_REQTRACK_FR_0220_a : Flux de données de l'analyse

Les données circulent d'un composant à l'autre exclusivement par les objets du modèle : `TextSource` de l'extraction vers la capture, listes d'éléments de la capture vers le graphe, `AnalysisResult` vers l'IHM, la CLI et les rapports ; aucun composant aval ne relit les documents sources. L'`AnalysisResult` porte les titres de chaque document et un magasin d'images en lecture seule, alimenté par l'extraction ou par le cache.

[Source] SP_REQTRACK_FR_0401_a, SP_REQTRACK_FR_0407_a, SP_REQTRACK_FR_0601_a

### 3.5 Rapports et conversion

[Exigence] AL_REQTRACK_FR_0120_a : Modèle des rapports

Le module `reports.model` définit la spécification de rapport (en-tête, format, sections ; chaque section avec type, documents, liens, colonnes, filtres et tri) sérialisable en YAML, et le modèle de données produit (sections composées de paragraphes, de tableaux typés et, pour la présentation d'un document, d'une suite de titres et d'éléments ; une cellule peut porter un contenu riche). Des constructeurs de section, enregistrés par type, transforment un `AnalysisResult` et une spécification de section en données de section. Le module `reports.presets` définit les rapports types sous forme de spécifications, dont des rapports conçus. La section de matrice de conformité s'appuie sur `core.conformity`. Une spécification de rapport porte aussi, facultativement, une mise en page et un arbre de blocs, interprétés par le composant Modèles de rapport ; une section produite peut alors être une suite de blocs typés (titre, paragraphe, fiche, tableau, contenu riche, image, colonnes, saut de page, sommaire).

[Source] SP_REQTRACK_FR_1001_a, SP_REQTRACK_FR_1002_a, SP_REQTRACK_FR_1003_a, SP_REQTRACK_FR_1007_a, SP_REQTRACK_FR_1008_a, SP_REQTRACK_FR_1010_a, SP_REQTRACK_FR_1011_a, SP_REQTRACK_FR_1012_a

[Exigence] AL_REQTRACK_FR_0130_a : Rendus de rapport

Les rendus HTML, DOCX et XLSX, enregistrés dans un registre par format, transforment les données de rapport en fichier ; ils ne contiennent aucune logique d'analyse. Les rendus HTML et DOCX restituent les tableaux et les images du contenu riche ; le rendu XLSX le restitue en texte. Ils restituent aussi les blocs des rapports conçus et leur mise en page : format, orientation, marges, en-tête et pied de page, page de garde, sommaire, numérotation des titres ; le rendu XLSX place chaque tableau dans sa feuille et le reste dans une feuille « Rapport ». Quand un modèle de document s'applique, les trois rendus partent de sa lecture par le composant Modèles de rapport : le rendu DOCX part du modèle lui-même, n'en garde que la page de garde et utilise ses styles ; les rendus HTML et XLSX reprennent la page de garde, les polices et les couleurs.

[Source] SP_REQTRACK_FR_1004_a, SP_REQTRACK_FR_1005_a, SP_REQTRACK_FR_1006_a, SP_REQTRACK_FR_1010_a, SP_REQTRACK_FR_1011_a, SP_REQTRACK_FR_1015_a, SP_REQTRACK_FR_1016_a

[Exigence] AL_REQTRACK_FR_0310_a : Composant Modèles de rapport

Le composant Modèles de rapport, sans dépendance à tkinter, comprend deux modules :
- `reports.template` interprète l'arbre de blocs d'un rapport conçu. Il parcourt les boucles en s'appuyant sur le graphe, l'impact, la V&V, le plan des documents, les anomalies et la conformité du résultat d'analyse ; il gère les portées des variables, le catalogue des champs de chaque nature de variable, la résolution des champs par table, les conditions par opérateur, les limites de taille et d'imbrication et la limitation des itérations pour l'aperçu. Il relève les erreurs d'un arbre avec la position de chaque bloc. Une section prédéfinie y réutilise les constructeurs de sections existants ;
- `reports.doc_template` lit un modèle de document Word en lecture seule : délimitation de la page de garde, champs, styles, polices et couleurs résolus par le thème, format de page, en-têtes et pieds de page. Il remplace les champs, fournit aux rendus la correspondance entre types de blocs et styles, et crée un modèle de départ. Le modèle effectif d'un rapport se résout dans l'ordre : option de la ligne de commande, modèle du rapport, modèle du projet. Pendant la génération, le modèle est ajouté aux chemins protégés par la garde.

[Source] SP_REQTRACK_FR_1012_a, SP_REQTRACK_FR_1013_a, SP_REQTRACK_FR_1014_a, SP_REQTRACK_FR_1015_a, SP_REQTRACK_FR_1016_a, SP_REQTRACK_NFR_0040_a

[Exigence] AL_REQTRACK_FR_0140_a : Conversion JUnit

Le module `core.junit` lit un rapport JUnit XML, identifie les cas de test par expression régulière, agrège les verdicts par identifiant et écrit un rapport de test Markdown à partir d'un gabarit de ligne.

[Source] SP_REQTRACK_FR_0707_a

### 3.6 Interfaces utilisateur

[Exigence] AL_REQTRACK_FR_0150_a : Interface en ligne de commande

Le module `cli` fournit, via argparse, la commande `reqtrack` et ses sous-commandes `analyse`, `report`, `presets`, `init`, `junit2md`, `snapshot`, `diff`, `library` (consultation des bibliothèques) et `gui` (lancement de l'IHM, également accessible par la commande `reqtrack-gui`) ; les codes de sortie sont 0 (succès), 1 (anomalies au-delà du seuil) et 2 (erreur d'utilisation ou de projet). La commande `analyse` affiche la synthèse de conformité de chaque document concerné et le nombre de vérifications actives et désactivées, avec le nom de ces dernières. L'option `--version` affiche le numéro de version de l'outil, défini une seule fois dans le paquet. La commande `report` produit aussi les rapports conçus, et ses options `--template` et `--no-template` remplacent ou désactivent le modèle de document.

[Source] SP_REQTRACK_FR_1101_a, SP_REQTRACK_FR_1102_a, SP_REQTRACK_FR_1103_a, SP_REQTRACK_FR_1104_a, SP_REQTRACK_FR_1105_a, SP_REQTRACK_FR_0612_a, SP_REQTRACK_FR_1016_a, SP_REQTRACK_NFR_0150_a

[Exigence] AL_REQTRACK_FR_0160_a : Architecture de l'IHM

Le paquet `gui` comprend une application principale (fenêtre, menus, barre d'outils, carnet d'onglets, barre d'état) et un exécuteur d'analyse lançant l'orchestrateur dans un fil d'exécution séparé ; la communication vers l'IHM passe par une file de messages consultée périodiquement depuis la boucle tkinter. Chaque onglet est une classe indépendante recevant l'`AnalysisResult` par une méthode de rafraîchissement. Les comportements communs des listes et des arbres (copie des identifiants des éléments sélectionnés, dépliage d'une arborescence entière) sont fournis par le module des widgets : chaque vue ne déclare que la façon de retrouver l'identifiant d'une ligne.

[Source] SP_REQTRACK_FR_0901_a, SP_REQTRACK_FR_0913_a, SP_REQTRACK_NFR_0040_a

[Exigence] AL_REQTRACK_FR_0170_a : Éditeurs de configuration

L'IHM comprend un onglet Projet (documents et paramètres de leur type, liens, types avec leur origine, réglages dont le modèle de document des rapports), un dialogue des bibliothèques, un éditeur de type de document en fenêtre modale (paramètres et structure des titres compris, essai présentant les éléments et le plan obtenus) et un onglet Vérifications (vérifications du projet et vérifications de bibliothèque, chacune activable et désactivable) ; toute modification marque le projet comme modifié.

[Source] SP_REQTRACK_FR_0902_a, SP_REQTRACK_FR_0903_a, SP_REQTRACK_FR_0904_a, SP_REQTRACK_FR_0917_a, SP_REQTRACK_FR_0314_a, SP_REQTRACK_FR_0612_a, SP_REQTRACK_FR_0921_a

[Exigence] AL_REQTRACK_FR_0180_a : Vues d'analyse

L'IHM comprend les onglets Éléments, Document, Couverture, Matrice, Conformité, Cycle en V, Anomalies et Impact ; une sélection d'élément dans un onglet peut être transmise aux autres onglets par l'application, et chaque élément peut être ouvert dans son document source. Les vues Éléments, Couverture et Cycle en V exploitent la classification de dérivation pour l'affichage, le filtrage et la coloration. L'onglet Conformité garde les niveaux convenus saisis dans les accords du projet en mémoire, recalcule la matrice par `core.conformity` et laisse l'enregistrement du projet écrire le fichier des accords. L'onglet Éléments présente les anomalies de chaque élément d'après l'index de `core.checks` : décompte, couleur de la plus grave et panneau des anomalies de la sélection.

[Source] SP_REQTRACK_FR_0920_a, SP_REQTRACK_FR_0914_a, SP_REQTRACK_FR_0918_a, SP_REQTRACK_FR_0919_a, SP_REQTRACK_FR_0905_a, SP_REQTRACK_FR_0906_a, SP_REQTRACK_FR_0907_a, SP_REQTRACK_FR_0908_a, SP_REQTRACK_FR_0909_a, SP_REQTRACK_FR_0910_a, SP_REQTRACK_FR_0912_a

[Exigence] AL_REQTRACK_FR_0190_a : Testeur d'expressions régulières

L'IHM comprend un onglet Testeur regex indépendant du projet, réutilisant le registre d'extracteurs pour charger le texte d'un document.

[Source] SP_REQTRACK_FR_0911_a

[Exigence] AL_REQTRACK_FR_0200_a : Rapports dans l'IHM

L'IHM comprend un onglet Rapports listant les rapports types et les rapports personnalisés du projet, un concepteur graphique et un assistant rapide en plusieurs étapes, qui produisent chacun une spécification de rapport enregistrée dans le projet ; la génération s'effectue hors du fil d'exécution de l'interface. Le concepteur, fenêtre indépendante, édite l'arbre de blocs (palette, structure, propriétés, annulation par instantanés de la spécification) et présente un aperçu calculé par `reports.template` avec des itérations limitées, rendu dans un composant texte qui réutilise le rendu du contenu riche ; il s'appuie sur `reports.doc_template` pour le groupe « Modèle » et la page de garde de l'aperçu.

[Source] SP_REQTRACK_FR_1001_a, SP_REQTRACK_FR_1002_a, SP_REQTRACK_FR_0921_a, SP_REQTRACK_NFR_0040_a
[Exigence] AL_REQTRACK_FR_0270_a : Tableau de bord et graphe des documents

L'IHM comporte deux vues supplémentaires : le tableau de bord et le graphe des documents. Leurs données sont calculées par des fonctions pures du résultat d'analyse dans `core/overview.py` (`dashboard_data`, `graph_layout`, `graph_svg`), sans dépendance à tkinter. Le tableau de bord reprend la synthèse de conformité. La section de rapport `documents_graph` réutilise ces fonctions : image SVG en HTML, tableaux en DOCX et XLSX.

[Source] SP_REQTRACK_FR_0915_a, SP_REQTRACK_FR_0916_a, SP_REQTRACK_FR_1009_a, SP_REQTRACK_FR_0919_a

[Exigence] AL_REQTRACK_FR_0290_a : Contenu riche et vue Document

Le module `core/richtext.py`, sans dépendance à tkinter, fournit deux fonctions pures du résultat d'analyse : la suite des blocs d'un élément (texte, tableau, image) et le plan d'un document (arbre de ses titres, avec chaque élément sous le titre le plus profond qui le précède). Il fournit aussi le magasin d'images du résultat. La vue Document de l'IHM, le détail de l'explorateur d'éléments, la colonne de texte des rapports et la section de présentation d'un document s'appuient sur ces fonctions. Un rendu d'image commun à l'IHM remplace un format non affichable par un cadre.

[Source] SP_REQTRACK_FR_0407_a, SP_REQTRACK_FR_0918_a, SP_REQTRACK_FR_1010_a
