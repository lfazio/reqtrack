# REQTRACK — Spécification des exigences logicielles (SRS)

| Référence | SRS_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document amont | BU_REQTRACK — Expression de besoin |
| Documents aval | SDS_REQTRACK, PTV_REQTRACK |
| Statut | Projet — en relecture |

## 1. Introduction

### 1.1 Objet

Ce document spécifie les exigences fonctionnelles (FR) et non fonctionnelles (NFR) du logiciel **REQTRACK**, outil générique de gestion de la traçabilité des exigences.

### 1.2 Conventions

Chaque exigence suit le gabarit :

```text
[Exigence] SP_REQTRACK_(FR|NFR)_NNNN_x : Titre de l'exigence
Description.
[Source] identifiants des besoins sources
[Justification] méthode(s) de vérification
```

Une exigence dérivée (sans besoin source) remplace la liste des sources par `[Source] Dérivée` et ajoute une ligne `[Dérivée]` exposant la raison de son introduction :

```text
[Source] Dérivée
[Dérivée] justification de l'exigence dérivée
```

- `NNNN` : numéro sur quatre chiffres ; `x` : indice de révision (`a` à la création, puis `b`, `c`…).
- `[Justification]` : liste séparée par des virgules parmi **I** (Inspection), **A** (Analyse), **D** (Démonstration), **T** (Test).
- Les exigences sont vérifiées par le plan de tests de validation PTV_REQTRACK ; la méthode `[Méthode]` d'un cas de test doit appartenir à la justification de l'exigence qu'il vérifie.

### 1.3 Glossaire

| Terme | Définition |
|---|---|
| Projet | Ensemble des documents, types de documents, liens, vérifications et rapports, décrit dans un fichier YAML. |
| Document | Fichier analysé (DOCX, PDF, Markdown, texte, JUnit XML…), désigné dans le projet par un alias unique. |
| Type de document | Ensemble nommé de règles de capture et d'options applicable à un ou plusieurs documents. |
| Rôle | Nature des éléments d'un type de document : `exigence`, `test` ou `résultat`. |
| Élément | Objet capturé dans un document : exigence, cas de test ou résultat de test. |
| Règle de capture | Expression régulière associée à une fonction : début d'élément, fin d'élément, référence, attribut. |
| Lien | Relation orientée entre un document aval et un document amont, de nature `couvre`, `vérifie` ou `résultat`. |
| Couverture | Proportion des éléments amont référencés par au moins un élément aval à travers un lien. |
| Élément dérivé | Élément d'un document ayant au moins un document amont, qui n'est issu d'aucun élément amont. Il est déclaré par un marqueur (ex. `[Source] Dérivée`) et justifié par un attribut (ex. `[Dérivée] justification`). |
| Dérivation | Classification d'un élément : tracé, dérivé justifié, dérivé non justifié, dérivé non déclaré, incohérent. |
| Indice de révision | Partie d'un identifiant désignant sa version (ex. suffixe `_a`). |
| Instantané | Copie YAML de l'état des éléments capturés, servant de référence de comparaison. |
| Verdict | Résultat d'exécution d'un cas de test : réussi, échoué, non exécuté, non applicable. |
| Niveau de conformité | Degré de conformité d'une exigence, sur une échelle ordonnée, par défaut C (conforme), PC (partiellement conforme), NC (non conforme) et N/A (non applicable). |
| Matrice de conformité | Tableau des exigences d'un document avec le niveau attendu (écrit dans le document), le niveau convenu avec le client (saisi dans REQTRACK), le commentaire de l'accord et la justification. |
| Vue filtrée | Sous-ensemble nommé du projet, défini par des conditions sur les attributs des éléments d'un ou plusieurs documents (ex. exigences de la SRS d'impact `SW`), étendu à leur aval et à leurs ancêtres. |
| Fichier des accords | Fichier YAML déclaré par le projet, où REQTRACK range les niveaux convenus ; ce n'est jamais un document du projet. |

## 2. Description générale

REQTRACK lit des documents, sans jamais les modifier, en extrait du texte, y capture des éléments à l'aide de règles d'expressions régulières définies par l'utilisateur, relie ces éléments à travers les liens déclarés entre documents, calcule couverture, anomalies, statuts de vérification et impacts, puis restitue ces informations dans une interface graphique tkinter, en ligne de commande et sous forme de rapports HTML, DOCX et XLSX. Aucun format d'exigence n'est codé en dur.

## 3. Exigences fonctionnelles

### 3.1 Gestion de projet

[Exigence] SP_REQTRACK_FR_0101_a : Cycle de vie d'un projet

L'outil doit permettre de créer un projet, de l'ouvrir et de l'enregistrer dans un fichier YAML unique contenant les documents, les types de documents, les liens, les vérifications, les définitions de rapports et les réglages du projet.

[Source] BU_REQTRACK_0003, BU_REQTRACK_0013

[Justification] T, D

[Exigence] SP_REQTRACK_FR_0102_a : Chemins relatifs

L'outil doit enregistrer les chemins des documents relativement au répertoire du fichier projet lorsqu'ils sont situés sous ce répertoire, et doit résoudre les chemins relatifs par rapport à ce même répertoire au chargement.

[Source] BU_REQTRACK_0014

[Justification] T

[Exigence] SP_REQTRACK_FR_0103_a : Déclaration des documents

L'outil doit permettre de déclarer un nombre quelconque de documents, chacun défini par un alias unique, un chemin de fichier, un type de document et une description optionnelle.

[Source] BU_REQTRACK_0001, BU_REQTRACK_0004

[Justification] T

[Exigence] SP_REQTRACK_FR_0104_a : Préférences utilisateur

L'outil doit conserver dans un fichier YAML propre à l'utilisateur la liste des projets récents, la géométrie de la fenêtre et le dernier répertoire utilisé.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0013

[Justification] D

[Exigence] SP_REQTRACK_FR_0105_a : Validation du projet

Au chargement et avant chaque analyse, l'outil doit valider le projet (alias uniques, types référencés existants, liens entre alias existants, expressions régulières compilables, groupes nommés requis présents) et doit signaler chaque défaut avec sa position dans le fichier YAML.

[Source] BU_REQTRACK_0003

[Justification] T

### 3.2 Types de documents et règles de capture

[Exigence] SP_REQTRACK_FR_0201_a : Type de document

L'outil doit permettre de définir des types de documents nommés, comportant un rôle (`exigence`, `test` ou `résultat`), des options d'extraction et un ensemble de règles de capture, et de les affecter à un ou plusieurs documents.

[Source] BU_REQTRACK_0003, BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0202_a : Règle de début d'élément

Chaque type de document doit comporter une règle de début d'élément, expression régulière contenant obligatoirement le groupe nommé `id` et optionnellement le groupe nommé `title`.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0203_a : Règle de fin d'élément

Un type de document peut comporter une règle de fin d'élément ; en son absence, un élément se termine au début de l'élément suivant ou à la fin de la zone analysée.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0204_a : Règles de référence

Un type de document doit pouvoir comporter plusieurs règles de référence, chacune nommée et associée à une nature de lien. Une règle capture soit un identifiant unique par le groupe nommé `ref`, soit une liste par le groupe nommé `refs`, découpée en identifiants par une expression régulière d'élément de liste configurable.

[Source] BU_REQTRACK_0002, BU_REQTRACK_0004

[Justification] T

[Exigence] SP_REQTRACK_FR_0205_a : Règles d'attribut

Un type de document doit pouvoir comporter plusieurs règles d'attribut nommées, capturant une valeur par le groupe nommé `value`, avec possibilité de valeurs multiples et de découpage par une expression régulière de séparation.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0206_a : Options des expressions régulières

L'outil doit permettre d'associer à chaque règle les options IGNORECASE, MULTILINE, DOTALL, VERBOSE et ASCII du module `re` de Python ; l'option MULTILINE doit être active par défaut.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0207_a : Lignes ignorées

Un type de document doit pouvoir déclarer des expressions régulières de lignes à ignorer (en-têtes, pieds de page, numéros de page), retirées du texte avant la capture.

[Source] BU_REQTRACK_0001, BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0208_a : Zone d'analyse

Un type de document doit pouvoir déclarer une expression régulière de début et une expression régulière de fin de zone d'analyse ; seule la partie du texte comprise entre ces deux bornes est analysée.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0209_a : Validation des règles

L'outil doit vérifier chaque règle à sa saisie et au chargement : compilation de l'expression, présence des groupes nommés requis par la fonction de la règle ; un défaut doit être signalé avec le nom de la règle et la position de l'erreur dans l'expression.

[Source] BU_REQTRACK_0002, BU_REQTRACK_0011

[Justification] T

[Exigence] SP_REQTRACK_FR_0210_a : Motif de révision

Un type de document doit pouvoir déclarer une expression régulière de révision, appliquée aux identifiants, contenant les groupes nommés `base` (identifiant sans indice) et `rev` (indice de révision).

[Source] BU_REQTRACK_0017

[Justification] T

[Exigence] SP_REQTRACK_FR_0211_a : Bibliothèque de types

L'outil doit permettre d'exporter des types de documents dans un fichier YAML et de les importer dans un autre projet.

[Source] BU_REQTRACK_0003, BU_REQTRACK_0013

[Justification] D

[Exigence] SP_REQTRACK_FR_0212_a : Types génériques paramétrés

Un type de document doit pouvoir déclarer des paramètres nommés, chacun avec une description et éventuellement une valeur par défaut ; un paramètre sans valeur par défaut est obligatoire. Les expressions et les autres textes du type citent un paramètre sous la forme `{{nom}}`. Chaque document qui utilise le type doit pouvoir donner ses propres valeurs : la capture porte alors sur le type dont les paramètres sont remplacés par ces valeurs. Un paramètre inconnu, un paramètre obligatoire sans valeur ou un paramètre cité mais non déclaré doivent être signalés à la validation du projet.

[Source] BU_REQTRACK_0027, BU_REQTRACK_0003

[Justification] T

[Exigence] SP_REQTRACK_FR_0213_a : Bibliothèques partagées

Un projet doit pouvoir déclarer des bibliothèques : fichiers YAML distincts du projet, contenant des types de documents et des vérifications génériques, désignés par un chemin relatif au projet et partageables entre plusieurs projets. Un nom de type ou de vérification est recherché d'abord dans le projet, puis dans les bibliothèques dans l'ordre de leur déclaration, puis dans la bibliothèque standard. Un type ou une vérification du projet masque ainsi l'élément de même nom d'une bibliothèque, pour ce projet seulement. Une bibliothèque absente ou invalide n'empêche pas d'ouvrir le projet, mais elle est signalée et bloque l'analyse. Une modification d'une bibliothèque doit être prise en compte par l'analyse suivante de chaque projet qui l'utilise.

[Source] BU_REQTRACK_0027, BU_REQTRACK_0013

[Justification] T

[Exigence] SP_REQTRACK_FR_0214_a : Bibliothèque standard

L'outil doit fournir une bibliothèque standard, toujours disponible, contenant des types génériques pour les conventions balisées (exigence, plan de test, rapport de test) et pour les résultats JUnit, ainsi que les vérifications usuelles d'un cycle en V : source obligatoire, dérivées justifiées et cohérentes, justification présente et de forme I, A, D, T, méthode de test valide et incluse dans la justification, verdict valide ou reconnu parmi les réponses admises, justification d'un échec.

[Source] BU_REQTRACK_0027, BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0215_a : Fin d'élément au titre suivant

Une règle de début d'élément doit pouvoir déclarer, en option, que l'élément s'arrête au premier titre reconnu dans la structure du document (exigence SP_REQTRACK_FR_0311_a) qui suit sa ligne de début, quel que soit le format du document. Cette fin s'ajoute à la règle de fin éventuelle : la plus proche l'emporte. Les types balisés de la bibliothèque standard doivent utiliser cette option.

[Source] BU_REQTRACK_0024, BU_REQTRACK_0002

[Justification] T

### 3.3 Extraction du texte

[Exigence] SP_REQTRACK_FR_0301_a : Extraction DOCX

L'outil doit extraire le texte des documents DOCX en respectant l'ordre du document, paragraphes et tableaux compris, chaque cellule de tableau étant restituée sur sa propre ligne ; l'extraction des en-têtes et pieds de page doit être optionnelle.

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0302_a : Styles Word

Sur option du type de document, l'outil doit préfixer chaque paragraphe DOCX extrait par le nom de son style sous la forme `[[Nom du style]]`, afin de permettre des règles fondées sur les styles.

[Source] BU_REQTRACK_0001, BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0303_a : Extraction PDF

L'outil doit extraire le texte des documents PDF page par page, avec une bibliothèque principale et une bibliothèque de repli.

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0304_a : Extraction Markdown et texte

L'outil doit extraire le texte des documents Markdown et texte brut sans transformation, ligne par ligne.

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0305_a : Extraction JUnit XML

L'outil doit convertir les rapports JUnit XML en texte normalisé, un bloc par cas de test, comportant le nom de la suite, le nom qualifié du cas, son verdict, sa durée, son message d'échec et ses propriétés, afin de permettre leur capture par des règles d'expressions régulières.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0306_a : Localisation des éléments

L'outil doit associer à chaque élément capturé sa localisation dans le document source : page (PDF), numéro de paragraphe et style (DOCX), numéro de ligne (texte, Markdown, JUnit).

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0307_a : Extracteurs extensibles

L'outil doit sélectionner l'extracteur d'un document d'après son extension ou une option du type de document, à partir d'un registre auquel une extension peut ajouter un extracteur sans modifier le cœur de l'outil.

[Source] BU_REQTRACK_0016

[Justification] T, I

[Exigence] SP_REQTRACK_FR_0308_a : Erreurs d'extraction

Un document absent, illisible ou corrompu doit produire une anomalie de sévérité erreur pour ce document sans interrompre l'analyse des autres documents.

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0309_a : Modifications suivies dans les documents Word

L'outil doit tenir compte des modifications suivies des documents DOCX.
- Par défaut, le texte analysé est la version révisée : texte inséré pris en compte, texte supprimé exclu, texte déplacé à sa nouvelle place.
- Sur option du type de document, il est la version d'origine : texte supprimé restitué, texte inséré exclu.

Le document n'est jamais modifié, et les révisions ne sont ni acceptées ni refusées.

[Source] BU_REQTRACK_0023, BU_REQTRACK_0021

[Justification] T

[Exigence] SP_REQTRACK_FR_0310_a : Révisions en attente

L'outil doit signaler, par une anomalie de sévérité information, chaque document qui comporte des révisions non acceptées : nombre de révisions, auteurs et version analysée. Il doit indiquer pour chaque élément le nombre de révisions qui touchent son texte et leurs auteurs.

[Source] BU_REQTRACK_0023

[Justification] T

[Exigence] SP_REQTRACK_FR_0311_a : Reconnaissance des titres

L'outil doit reconnaître les titres et sous-titres des documents, avec leur niveau, leur numéro et leur intitulé :
- DOCX : styles de titre ou niveau hiérarchique des paragraphes ;
- Markdown : lignes commençant par `#` ;
- PDF : signets.

Le type de document peut remplacer ces règles par une expression régulière de titre et un motif de nom de style, et limiter le niveau retenu.

[Source] BU_REQTRACK_0024, BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0314_a : Numérotation des titres modifiable

L'utilisateur doit pouvoir définir, pour chaque type de document, la numérotation de ses titres et sous-titres :
- l'expression de numérotation, qui sépare le numéro de l'intitulé d'un titre (par exemple « A.2 », « II-3 » ou « Annexe B ») ; à défaut, un numéro est une suite de nombres séparés par des points ;
- les séparateurs des niveaux d'un numéro, qui donnent la profondeur d'un titre quand son niveau ne vient ni du document ni de l'expression de titre (« II-3 » est de niveau 2 avec le séparateur « - ») ;
- l'expression de titre et le niveau maximal retenu (SP_REQTRACK_FR_0311_a).

Ces réglages doivent être modifiables dans l'éditeur de type de l'interface, sans éditer le fichier projet, et l'essai d'un type sur un document doit présenter le plan obtenu. Le plan des documents, la section des éléments, la vue Document et les rapports doivent utiliser les numéros ainsi reconnus.

[Source] BU_REQTRACK_0024, BU_REQTRACK_0029, BU_REQTRACK_0011

[Justification] T, D

[Exigence] SP_REQTRACK_FR_0312_a : Tableaux des documents Word

L'outil doit lire la structure des tableaux des documents DOCX : lignes, cellules, cellules fusionnées horizontalement et verticalement, lignes d'en-tête répétées. Le texte extrait reste celui de l'exigence SP_REQTRACK_FR_0301_a, à l'identique. Un tableau compris dans un élément lui est rattaché. Quand un tableau dépasse un élément, par exemple un tableau dont chaque ligne décrit une exigence, chaque élément ne reçoit que les lignes qui le recoupent, précédées des lignes d'en-tête. Un tableau imbriqué dans une cellule est restitué comme le texte de cette cellule.

[Source] BU_REQTRACK_0028, BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0313_a : Images des documents Word

L'outil doit relever les images des documents DOCX, dans le corps du texte comme dans les cellules de tableau : contenu, format, dimensions et texte de remplacement. Une image est rattachée à l'élément, ou à la cellule de tableau, qui la contient. Avec les modifications suivies (exigence SP_REQTRACK_FR_0309_a), une image supprimée est exclue de la version révisée et une image insérée exclue de la version d'origine. La lecture des images peut être désactivée par une option du type de document.

[Source] BU_REQTRACK_0028, BU_REQTRACK_0001

[Justification] T

### 3.4 Capture des éléments

[Exigence] SP_REQTRACK_FR_0401_a : Découpage en éléments

L'outil doit découper le texte analysé en éléments : chaque correspondance de la règle de début ouvre un élément qui s'étend jusqu'à la première correspondance de la règle de fin, ou à défaut jusqu'au début de l'élément suivant ou jusqu'à la fin de la zone analysée.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0402_a : Portée des règles de référence et d'attribut

Les règles de référence et d'attribut doivent être appliquées à la totalité du bloc de l'élément, ligne de début comprise.

[Source] BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_0403_a : Contenu d'un élément

Chaque élément capturé doit comporter : alias du document, identifiant, titre, texte complet du bloc, localisation, références (texte brut, identifiant, règle, nature de lien) et attributs.

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_FR_0404_a : Identifiants dupliqués

L'outil doit signaler comme anomalie tout identifiant présent plusieurs fois dans un même document.

[Source] BU_REQTRACK_0005

[Justification] T

[Exigence] SP_REQTRACK_FR_0405_a : Cache de capture

L'outil doit conserver dans un cache YAML les éléments capturés de chaque document et les réutiliser tant que ni le fichier (taille, date de modification) ni son type de document n'ont changé.

[Source] BU_REQTRACK_0015, BU_REQTRACK_0013

[Justification] T

[Exigence] SP_REQTRACK_FR_0406_a : Section d'un élément

L'outil doit rattacher chaque élément capturé à la section qui le contient, exprimée par le chemin des titres englobants (par exemple « 3 Exigences › 3.2 Modèle »). Cette section doit être conservée dans le cache et disponible dans l'explorateur d'éléments et dans les rapports, comme colonne et comme filtre.

[Source] BU_REQTRACK_0024

[Justification] T, D

[Exigence] SP_REQTRACK_FR_0407_a : Contenu riche d'un élément

Les tableaux et les images rattachés à un élément forment son contenu riche. Le texte de l'élément, ses références et ses attributs restent inchangés. Le texte, les tableaux et les images d'un élément doivent être restitués dans leur ordre du document, y compris à l'intérieur d'une cellule de tableau ; une image placée dans une ligne de texte, comme un pictogramme, doit rester dans cette ligne. Le contenu riche doit être conservé dans le cache de capture, chaque image n'y étant enregistrée qu'une fois. Une image ajoutée, retirée ou modifiée dans un élément doit faire considérer cet élément comme modifié par la comparaison avec un instantané. Les titres de chaque document doivent être conservés avec le résultat de l'analyse.

[Source] BU_REQTRACK_0028, BU_REQTRACK_0017, BU_REQTRACK_0029

[Justification] T

### 3.5 Traçabilité

[Exigence] SP_REQTRACK_FR_0501_a : Liens entre documents

L'outil doit permettre de déclarer des liens orientés d'un document aval vers un document amont, de nature `couvre` (exigence vers exigence), `vérifie` (test vers exigence) ou `résultat` (résultat vers test).

[Source] BU_REQTRACK_0004, BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0502_a : Traçabilité multi-niveaux

L'outil doit accepter un nombre quelconque de niveaux de documents, chaque document pouvant avoir plusieurs documents amont et plusieurs documents aval.

[Source] BU_REQTRACK_0004

[Justification] T

[Exigence] SP_REQTRACK_FR_0503_a : Résolution des références

Chaque référence d'un élément doit être recherchée parmi les identifiants des documents amont de son document pour les liens dont la nature correspond à celle de la règle de référence ; une référence trouvée établit un lien entre les deux éléments.

[Source] BU_REQTRACK_0004

[Justification] T

[Exigence] SP_REQTRACK_FR_0504_a : Cycles de documents

L'outil doit détecter et signaler les cycles dans le graphe des liens entre documents.

[Source] BU_REQTRACK_0004

[Justification] T

### 3.6 Analyses

[Exigence] SP_REQTRACK_FR_0601_a : Taux de couverture

Pour chaque lien entre documents et pour chaque document amont, l'outil doit calculer le nombre d'éléments amont, le nombre d'éléments couverts et le taux de couverture en pourcentage. Lorsque plusieurs documents aval sont reliés au même document amont par des liens de même nature, par exemple plusieurs plans de test qui vérifient un même document de conception, l'outil doit aussi calculer la couverture combinée de ce groupe de liens : un élément amont y est couvert dès que l'un des documents aval le référence. Cette couverture combinée doit être présentée après celles des liens du groupe dans la synthèse de la commande d'analyse, le tableau de bord, la vue de couverture et la section de couverture des rapports.

[Source] BU_REQTRACK_0005

[Justification] T

[Exigence] SP_REQTRACK_FR_0602_a : Éléments non couverts

L'outil doit lister les éléments amont qui ne sont référencés par aucun élément aval à travers un lien donné. Pour un groupe de liens de même nature vers le même document amont, un élément amont n'est non couvert que si aucun des documents aval du groupe ne le référence ; il fait alors l'objet d'une seule anomalie, qui nomme ces documents.

[Source] BU_REQTRACK_0005

[Justification] T

[Exigence] SP_REQTRACK_FR_0603_a : Références inconnues

L'outil doit signaler toute référence qui ne correspond à aucun identifiant des documents amont concernés.

[Source] BU_REQTRACK_0005

[Justification] T

[Exigence] SP_REQTRACK_FR_0604_a : Éléments dérivés

L'outil doit lister les éléments d'un document ayant au moins un document amont qui ne référencent aucun élément amont, en distinguant ceux qui sont déclarés dérivés de ceux qui ne le sont pas.

[Source] BU_REQTRACK_0005, BU_REQTRACK_0019

[Justification] T

[Exigence] SP_REQTRACK_FR_0605_a : Références obsolètes

Lorsqu'un motif de révision est défini, une référence dont l'identifiant de base existe en amont avec un indice de révision différent doit être signalée comme obsolète en indiquant l'indice courant.

[Source] BU_REQTRACK_0017

[Justification] T

[Exigence] SP_REQTRACK_FR_0606_a : Vérifications déclaratives

L'outil doit permettre de déclarer dans le projet des vérifications paramétrables, chacune avec une sévérité (erreur, avertissement, information) et un périmètre de documents, au moins des types : forme de l'identifiant, attribut obligatoire, forme d'un attribut, valeurs autorisées d'un attribut, référence obligatoire, cohérence d'un attribut aval avec un attribut amont.

[Source] BU_REQTRACK_0005, BU_REQTRACK_0003

[Justification] T

[Exigence] SP_REQTRACK_FR_0607_a : Synthèse des anomalies

L'outil doit produire une liste unique des anomalies comportant la sévérité, le code, le document, l'élément, la localisation et un message explicite.

[Source] BU_REQTRACK_0005

[Justification] T

[Exigence] SP_REQTRACK_FR_0608_a : Déclaration d'une exigence dérivée

Un type de document doit pouvoir déclarer un marqueur de dérivation (expression régulière appliquée au bloc de l'élément) et le nom de l'attribut portant la justification de dérivation. L'outil doit classer chaque élément d'un document ayant au moins un document amont en : tracé (au moins une référence vers l'amont), dérivé justifié (marqueur présent, justification non vide, aucune référence), dérivé non justifié (marqueur présent, justification absente ou vide), dérivé non déclaré (ni référence ni marqueur), incohérent (marqueur et références présents).

[Source] BU_REQTRACK_0019, BU_REQTRACK_0020

[Justification] T

[Exigence] SP_REQTRACK_FR_0609_a : Contrôle de la justification des exigences dérivées

L'outil doit fournir une vérification déclarative produisant une anomalie, de sévérité configurable, pour chaque élément dérivé non déclaré ou dérivé non justifié. La vérification « référence obligatoire » doit pouvoir exempter les éléments dérivés justifiés.

[Source] BU_REQTRACK_0020

[Justification] T

[Exigence] SP_REQTRACK_FR_0610_a : Incohérence de dérivation

L'outil doit fournir une vérification déclarative produisant un avertissement pour chaque élément incohérent, c'est-à-dire déclaré dérivé tout en référençant des éléments amont.

[Source] BU_REQTRACK_0019, BU_REQTRACK_0020

[Justification] T

[Exigence] SP_REQTRACK_FR_0611_a : Vérifications génériques

Une bibliothèque doit pouvoir contenir des vérifications génériques nommées et décrites : nature, sévérité et valeurs de paramètres, sans liste de documents. Un projet doit pouvoir appliquer une vérification générique à ses documents en la citant par son nom, et redéfinir sa sévérité et tout ou partie de ses paramètres. Une vérification générique inconnue, ou un paramètre obligatoire sans valeur après redéfinition, doivent être signalés à la validation du projet. Les vérifications propres au projet restent possibles.

[Source] BU_REQTRACK_0027

[Justification] T

[Exigence] SP_REQTRACK_FR_0612_a : Activation des vérifications

Chaque vérification déclarée par le projet, propre au projet ou issue d'une bibliothèque, doit pouvoir être désactivée puis réactivée sans être supprimée. Une vérification désactivée reste enregistrée dans le projet avec tous ses réglages et reste modifiable. Elle n'est pas exécutée par l'analyse et ne produit aucune anomalie ; un défaut de sa configuration est signalé sans empêcher l'analyse. L'interface graphique et la ligne de commande doivent indiquer l'état de chaque vérification.

[Source] BU_REQTRACK_0005, BU_REQTRACK_0003

[Justification] T

[Exigence] SP_REQTRACK_FR_0613_a : Vues filtrées

Le projet doit pouvoir déclarer des vues filtrées nommées. Une vue porte une description facultative et une ou plusieurs conditions ; chaque condition désigne un document, un attribut de son type et une expression régulière que la valeur de l'attribut doit vérifier (ex. vue `SW` : exigences de la SRS dont l'attribut `impact` vaut `SW`). Les conditions d'un même document se combinent en ET.

Le périmètre d'une vue comprend :
- les éléments de chaque document filtré qui vérifient ses conditions ; un élément sans l'attribut est écarté, sauf si la vue demande de le retenir ;
- leur aval, récursivement : conception, plans de test, rapports de test, y compris un élément qui trace aussi vers des éléments hors de la vue ;
- les éléments dérivés des documents aval qui portent eux-mêmes l'attribut avec une valeur retenue ;
- leurs ancêtres, récursivement, sans les autres éléments aval de ces ancêtres.

Quand plusieurs documents portent des conditions, le périmètre est l'intersection des périmètres de chaque document.

Les liens de la vue sont ceux dont le document aval est un document filtré ou un document en aval de l'un d'eux. Les ancêtres ne sont qu'un contexte : un lien qui les vérifie par un autre chemin (plan d'acceptation d'un besoin) n'appartient pas à la vue et ne les rend pas non couverts.

L'analyse d'une vue doit porter sur ce seul périmètre : couverture, anomalies, statuts de vérification et matrice de conformité sont recalculés sur les éléments retenus. Une référence vers un élément hors de la vue n'est ni une référence inconnue ni une couverture.

L'interface graphique doit permettre de créer, modifier et supprimer les vues du projet, de choisir la vue affichée (ou le projet complet) sans relancer l'analyse, et rappeler la vue active. La ligne de commande doit analyser une vue (`--view`) ; un rapport doit pouvoir porter sur une vue, désignée par sa spécification ou par la ligne de commande, et en rappeler le nom dans son en-tête. Une vue invalide (document ou attribut inconnu, expression invalide, aucune condition) est signalée en avertissement sans empêcher l'analyse du projet ; elle ne peut pas être appliquée.

[Source] BU_REQTRACK_0005, BU_REQTRACK_0007

[Justification] T

### 3.7 Vérification et validation (cycle en V)

[Exigence] SP_REQTRACK_FR_0701_a : Verdict d'un cas de test

L'outil doit déterminer le verdict de chaque résultat de test à partir d'un attribut désigné dans le type de document de rôle `résultat` et d'une table de correspondance configurable vers les verdicts réussi, échoué, non exécuté et non applicable.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0702_a : Résultats multiples

Lorsqu'un cas de test possède plusieurs résultats, l'outil doit retenir le plus récent d'après un attribut de date désigné, ou à défaut le dernier dans l'ordre des documents déclarés.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0703_a : Statut de vérification d'une exigence

L'outil doit calculer pour chaque exigence un statut de vérification : Échec si un test la vérifiant a échoué, Non exécutée si un test n'a pas de verdict ou n'a pas été exécuté, Vérifiée si au moins un test a réussi et tous les autres sont réussis ou non applicables, Non testée si aucun test ne la vérifie.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0704_a : Propagation des statuts

Sur option du projet, le statut d'une exigence doit tenir compte des statuts des exigences aval qui la couvrent, selon les mêmes règles de priorité.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0705_a : Cohérence méthode et justification

L'outil doit permettre de vérifier que les valeurs d'un attribut d'un cas de test (méthode) appartiennent aux valeurs d'un attribut de l'exigence vérifiée (justification), au moyen d'une vérification déclarative de cohérence.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0706_a : Tests sans résultat

L'outil doit lister les cas de test qui ne possèdent aucun résultat.

[Source] BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_0707_a : Conversion JUnit en rapport de test

L'outil doit convertir un rapport JUnit XML en rapport de test Markdown dont le gabarit de ligne est configurable, en identifiant les cas de test à l'aide d'une expression régulière appliquée au nom qualifié et aux propriétés du cas JUnit.

[Source] BU_REQTRACK_0007, BU_REQTRACK_0012

[Justification] T

[Exigence] SP_REQTRACK_FR_0708_a : Documents modificateurs

L'outil doit permettre de déclarer qu'un document en modifie un autre. Chaque élément capturé dans un document modificateur (bloc) doit compléter l'élément de même identifiant du document modifié, ou à défaut l'indice de révision courant de cet identifiant avec un avertissement, en superposant ses attributs à ceux de l'élément sans les altérer, ceux du dernier bloc appliqué l'emportant ; un bloc sans élément correspondant doit être signalé par un avertissement et ignoré. Les blocs ne doivent pas être des éléments de traçabilité : un document modificateur ne peut être relié par un lien, ne peut se modifier lui-même ni modifier un document modificateur. Les blocs d'un document modificateur de rôle `résultat` doivent constituer les résultats des cas de test du document modifié pour la vérification et la validation ; les vérifications déclarées sur un document modificateur doivent s'appliquer à ses blocs. L'IHM et la ligne de commande doivent indiquer, pour chaque document modificateur, le document modifié et le nombre d'éléments complétés.

[Source] BU_REQTRACK_0022, BU_REQTRACK_0007

[Justification] T, D

[Exigence] SP_REQTRACK_FR_0709_a : Réponses admises des verdicts

Les réponses admises pour chaque verdict d'un rapport de test balisé (par exemple PASS, OK, Conforme ou C pour réussi ; FAIL, KO, NOK, Non conforme ou NC pour échoué ; NE pour non exécuté ; NA pour non applicable) doivent pouvoir être choisies pour chaque document de rapport, sans modifier ni copier son type, de même que la balise du verdict (par exemple `[Résultat]` ou `[RésultatGlobal]`). Une réponse peut comporter plusieurs mots ; la casse et les espaces répétés sont ignorés. Une vérification doit pouvoir signaler un verdict absent ou une réponse non admise, en rappelant les réponses admises, et la justification d'un échec doit pouvoir être exigée quelle que soit la réponse qui l'exprime.

[Source] BU_REQTRACK_0007, BU_REQTRACK_0027

[Justification] T

### 3.8 Impact et évolutions

[Exigence] SP_REQTRACK_FR_0801_a : Impact aval

L'outil doit calculer récursivement l'ensemble des éléments aval d'un élément donné, avec une profondeur maximale optionnelle.

[Source] BU_REQTRACK_0006

[Justification] T

[Exigence] SP_REQTRACK_FR_0802_a : Remontée amont

L'outil doit calculer récursivement l'ensemble des éléments amont d'un élément donné, avec une profondeur maximale optionnelle.

[Source] BU_REQTRACK_0006

[Justification] T

[Exigence] SP_REQTRACK_FR_0803_a : Instantané

L'outil doit enregistrer un instantané YAML de l'analyse comprenant, pour chaque élément, son titre, une empreinte de son texte, ses attributs et ses références.

[Source] BU_REQTRACK_0017, BU_REQTRACK_0013

[Justification] T

[Exigence] SP_REQTRACK_FR_0804_a : Comparaison avec un instantané

L'outil doit comparer l'analyse courante à un instantané et lister les éléments ajoutés, supprimés et modifiés (avec les champs modifiés), ainsi que les éléments aval impactés par les modifications et suppressions.

[Source] BU_REQTRACK_0017, BU_REQTRACK_0006

[Justification] T

### 3.9 Interface graphique

[Exigence] SP_REQTRACK_FR_0901_a : Fenêtre principale

L'interface graphique doit être réalisée avec tkinter et comporter une barre de menus, une barre d'outils, des onglets de travail et une barre d'état indiquant le projet ouvert, la date de la dernière analyse et le nombre d'anomalies. Quand la fenêtre est plus basse que ne le demande le contenu de l'onglet affiché, un ascenseur vertical placé à droite de la fenêtre doit permettre de faire défiler ce contenu, aussi à la molette de la souris.

Dans chaque vue qui présente des éléments (Éléments et son panneau des anomalies, Document, Couverture, Matrice, Conformité, Anomalies, Impact, essai d'un type), les identifiants des éléments sélectionnés doivent pouvoir être copiés dans le presse-papiers, par Ctrl+C et par le menu contextuel, à raison d'un identifiant par ligne ; dans les listes d'anomalies, Ctrl+C copie les lignes complètes (SP_REQTRACK_FR_0909_a). Dans chaque arborescence, un Ctrl-clic sur le signe d'ouverture d'un nœud (« + » ou « − ») doit déplier, ou replier, ce nœud, les nœuds de même niveau sous le même parent et tous leurs descendants ; sur un nœud de premier niveau, c'est donc tout l'arbre.

[Source] BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0902_a : Édition du projet

L'interface doit permettre d'ajouter, modifier et supprimer documents et liens, et de modifier les réglages du projet. Les listes déroulantes du formulaire des liens, placé en bas de l'onglet Projet, doivent s'ouvrir vers le haut.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0003

[Justification] D

[Exigence] SP_REQTRACK_FR_0903_a : Édition des types de documents

L'interface doit permettre d'éditer toutes les règles et options d'un type de document, avec validation immédiate de chaque expression régulière et essai du type sur un document choisi. Chaque règle (ligne ignorée, référence, attribut, paramètre) doit pouvoir être modifiée, dupliquée pour en faire une variante, déplacée ou supprimée ; une modification saisie ne doit jamais être perdue sans avertissement.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0002

[Justification] D

[Exigence] SP_REQTRACK_FR_0904_a : Édition des vérifications

L'interface doit permettre d'ajouter, modifier et supprimer les vérifications déclaratives du projet.

[Source] BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0905_a : Explorateur d'éléments

L'interface doit présenter les éléments par document, avec un filtre par expression régulière sur l'identifiant, le titre ou le texte, et un panneau de détail affichant texte, attributs, références, localisation et statut de vérification.

[Source] BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0906_a : Vue de couverture

L'interface doit présenter, par lien, l'arbre des éléments amont et des éléments aval qui les couvrent, avec le taux de couverture et une couleur distinguant éléments couverts et non couverts.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0005

[Justification] D

[Exigence] SP_REQTRACK_FR_0907_a : Matrice de traçabilité

L'interface doit présenter pour un lien choisi la matrice éléments amont × éléments aval, défilante, utilisable avec plusieurs milliers d'éléments.

[Source] BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0908_a : Vue cycle en V

L'interface doit représenter graphiquement les documents du projet disposés en V (documents d'exigences à gauche par niveau, plans et rapports de test à droite), les liens entre eux, les taux de couverture et les taux de vérification.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0007

[Justification] D

[Exigence] SP_REQTRACK_FR_0909_a : Vue des anomalies

L'interface doit présenter les anomalies dans une liste triable et filtrable par sévérité et par document, avec navigation vers l'élément concerné.

La liste doit admettre la sélection de plusieurs anomalies : une plage par un clic suivi d'un Maj-clic, des anomalies isolées par Ctrl-clic, toute la liste par Ctrl+A. Les anomalies sélectionnées doivent pouvoir être copiées dans le presse-papiers, par Ctrl+C et par le menu contextuel, en lignes complètes : toutes les colonnes affichées, séparées par des tabulations, une ligne par anomalie dans l'ordre d'affichage, de sorte qu'elles se collent dans un tableur ou un texte. Le menu contextuel doit aussi proposer la même copie précédée de la ligne des en-têtes de colonnes, et la copie des identifiants des éléments concernés.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0005

[Justification] D

[Exigence] SP_REQTRACK_FR_0910_a : Vue impact et comparaison

L'interface doit présenter l'arbre amont et l'arbre aval d'un élément sélectionné, et le résultat de la comparaison avec un instantané choisi.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0006

[Justification] D

[Exigence] SP_REQTRACK_FR_0911_a : Testeur d'expressions régulières

L'interface doit offrir un testeur d'expressions régulières appliqué à un texte saisi, à un document déclaré du projet (extrait selon son type et ses paramètres, comme l'analyse le lit) ou à un fichier choisi par l'utilisateur, surlignant les correspondances et chaque groupe nommé, et listant les correspondances avec la valeur de leurs groupes.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0002

[Justification] D, T

[Exigence] SP_REQTRACK_FR_0912_a : Ouverture du document source

L'interface doit permettre d'ouvrir le document source d'un élément avec l'application associée du système.

[Source] BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0913_a : Analyse non bloquante

L'analyse doit s'exécuter en tâche de fond sans bloquer l'interface, avec indication de progression et possibilité d'annulation.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0015

[Justification] D

[Exigence] SP_REQTRACK_FR_0914_a : Exigences dérivées dans l'interface

L'explorateur d'éléments doit afficher la dérivation de chaque élément et permettre de filtrer par dérivation ; le panneau de détail doit afficher la justification de dérivation ; les vues de couverture et du cycle en V doivent distinguer par une couleur dédiée les éléments dérivés et indiquer, par document, le nombre d'éléments dérivés justifiés et non justifiés.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0019, BU_REQTRACK_0020

[Justification] D

[Exigence] SP_REQTRACK_FR_0915_a : Tableau de bord

L'interface doit offrir un tableau de bord qui présente, après l'analyse :
- le nombre de documents et d'éléments ;
- le taux de couverture de chaque lien ;
- la répartition des statuts de vérification par document d'exigences ;
- le nombre d'anomalies par sévérité ;
- le nombre d'éléments dérivés ;
- les documents qui comportent des révisions en attente.

Un clic sur un indicateur doit ouvrir la vue détaillée correspondante.

[Source] BU_REQTRACK_0025, BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0916_a : Graphe des documents

L'interface doit représenter les documents du projet sous forme de graphe :
- un nœud par document, avec son alias, son type et son nombre d'éléments, coloré selon la couverture ;
- une flèche par lien, du document aval vers le document amont, avec la nature et le taux de couverture du lien ;
- une flèche en pointillés de chaque document modificateur vers le document qu'il modifie.

Un clic sur un nœud doit ouvrir ses éléments, et un clic sur une flèche la matrice du lien. Les nœuds doivent pouvoir être déplacés.

[Source] BU_REQTRACK_0026, BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0917_a : Bibliothèques dans l'interface

L'interface doit permettre :
- d'ajouter, de retirer et d'ordonner les bibliothèques d'un projet, et d'en voir l'état ;
- de voir l'origine de chaque type et de chaque vérification (projet, bibliothèque, standard) ;
- de déclarer les paramètres d'un type et d'essayer le type avec des valeurs ;
- de donner les valeurs des paramètres d'un document ;
- d'appliquer une vérification de bibliothèque et d'en redéfinir la sévérité et les paramètres ;
- de copier dans le projet un type ou une vérification de bibliothèque pour l'adapter ;
- d'adapter, depuis un document, le type qu'il utilise (par exemple l'expression d'un attribut), pour ce document seul ou pour tous les documents de ce type ;
- d'exporter les types et les vérifications d'un projet vers une bibliothèque.

[Source] BU_REQTRACK_0027, BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0918_a : Vue Document

L'interface doit présenter, pour un document choisi, ses éléments capturés dans l'ordre du document et sous ses titres et sous-titres, comme dans le document initial :
- le plan du document, titres et éléments, sous forme d'arbre ;
- la page du document : titres hiérarchisés, puis chaque élément avec son identifiant, son titre, son texte, ses tableaux et ses images.

Un choix dans le plan fait défiler la page. Un élément s'ouvre depuis cette vue dans l'explorateur d'éléments, et l'explorateur permet de montrer un élément dans sa vue Document. Le détail d'un élément dans l'explorateur présente aussi ses tableaux et ses images. Un format d'image non affichable est remplacé par un cadre portant son nom et son format.

[Source] BU_REQTRACK_0029, BU_REQTRACK_0028, BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0919_a : Matrice de conformité dans l'interface

L'interface doit présenter la matrice de conformité de chaque document concerné, avec pour chaque exigence l'identifiant, le titre, les niveaux attendu et convenu, l'écart, le statut de vérification, le commentaire et la justification, chaque ligne étant colorée selon le niveau convenu et accompagnée de son libellé. Elle doit permettre :
- de filtrer la matrice par niveau convenu, sur les seuls écarts ou sur les seules exigences présentant une anomalie ;
- de convenir du niveau d'une ou de plusieurs exigences, avec un commentaire, et de reprendre le niveau attendu pour les exigences sans accord ;
- de consulter la justification détaillée d'une exigence et d'ouvrir chacun de ses éléments ;
- de configurer la matrice d'un projet qui n'en a pas.

La synthèse (décomptes par niveau, taux de conformité, écarts) doit être affichée dans la vue et dans le tableau de bord. Un niveau convenu saisi marque le projet modifié ; l'enregistrement du projet écrit aussi le fichier des accords.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0920_a : Anomalies dans la liste des éléments

La liste des éléments doit signaler les anomalies de chaque élément :
- une colonne donne le nombre de ses anomalies par sévérité ;
- sa ligne est colorée selon la plus grave : rouge pour une erreur, orange pour un avertissement ;
- chaque document de la liste est coloré selon la plus grave des anomalies de ses éléments et de ses anomalies propres.

Un panneau doit lister les anomalies des éléments sélectionnés, sélection multiple comprise, ou celles du document sélectionné ; un double clic sur une anomalie doit sélectionner l'élément concerné. Ses anomalies se sélectionnent et se copient comme dans la vue des anomalies (SP_REQTRACK_FR_0909_a). Un filtre doit limiter la liste aux éléments qui ont au moins une anomalie. Une anomalie portée par un résultat de test d'un document modificateur doit être rattachée au cas de test que ce résultat complète.

[Source] BU_REQTRACK_0005, BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_FR_0921_a : Concepteur graphique de rapports

L'interface doit offrir un concepteur de rapport composé d'une palette de blocs, de la structure du rapport présentée en arbre, des propriétés du bloc sélectionné et d'un aperçu. Elle doit permettre :
- d'ajouter un bloc depuis la palette, de déplacer les blocs par glisser-déposer, de les couper, copier, coller, dupliquer et supprimer, et d'envelopper un bloc dans une boucle ou une condition ;
- de régler chaque bloc par des listes et des champs de saisie, les champs insérables dans un texte étant limités aux variables en portée ;
- d'annuler et de rétablir les modifications ;
- de signaler en rouge les blocs en erreur, avec le motif de l'erreur ;
- de choisir le modèle de document du rapport (celui du projet, un autre ou aucun), d'en voir le résumé et d'associer chaque type de bloc à un style du modèle ;
- d'ouvrir sans perte un rapport existant défini par sections.

L'aperçu doit suivre chaque modification, sur les données de la dernière analyse, en limitant chaque boucle à ses premières itérations, et montrer la page de garde du modèle. Un clic dans l'aperçu doit sélectionner le bloc qui a produit le texte. L'onglet Projet doit permettre de choisir le modèle de document par défaut du projet, d'en créer un et de l'ouvrir.

[Source] BU_REQTRACK_0031, BU_REQTRACK_0011

[Justification] D

### 3.10 Rapports

[Exigence] SP_REQTRACK_FR_1001_a : Rapports types

L'outil doit fournir au minimum les rapports types suivants : synthèse de couverture, matrice de traçabilité, éléments non couverts, anomalies, liste des éléments, matrice de vérification, synthèse V&V par niveau, tests en échec ou non exécutés, impact d'un élément, comparaison avec un instantané.

[Source] BU_REQTRACK_0008

[Justification] T

[Exigence] SP_REQTRACK_FR_1002_a : Assistant de rapport personnalisé

L'interface doit offrir un assistant permettant de composer un rapport en choisissant ses sections et leur ordre, les documents et liens concernés, les colonnes, les filtres (expression régulière sur identifiant, titre, texte ou attribut ; statut de couverture ; statut de vérification), l'ordre de tri et le format de sortie.

[Source] BU_REQTRACK_0009

[Justification] D, T

[Exigence] SP_REQTRACK_FR_1003_a : Définitions de rapport en YAML

Les définitions de rapports personnalisés doivent être enregistrées en YAML dans le projet ou dans un fichier séparé, et réutilisables dans l'interface comme en ligne de commande.

[Source] BU_REQTRACK_0009, BU_REQTRACK_0013

[Justification] T

[Exigence] SP_REQTRACK_FR_1004_a : Format HTML

L'outil doit produire les rapports au format HTML autonome (feuille de style intégrée, sans ressource externe), avec sommaire et code couleur des statuts.

[Source] BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1005_a : Format DOCX

L'outil doit produire les rapports au format DOCX, avec titres hiérarchisés et tableaux mis en forme.

[Source] BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1006_a : Format XLSX

L'outil doit produire les rapports au format XLSX, avec une feuille par section, des filtres automatiques, la ligne d'en-tête figée et un code couleur des statuts.

[Source] BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1007_a : En-tête de rapport

Chaque rapport doit comporter un titre, un auteur, la date de génération, le nom et la version du projet et, en option, un logo.

[Source] BU_REQTRACK_0008, BU_REQTRACK_0009

[Justification] I, T

[Exigence] SP_REQTRACK_FR_1008_a : Rapport des exigences dérivées

L'outil doit fournir un rapport type « Exigences dérivées » listant, par document, les éléments dérivés avec leur identifiant, leur titre, leur dérivation, leur justification et leur localisation, précédé d'un tableau donnant par document le nombre d'éléments tracés, dérivés justifiés, dérivés non justifiés, dérivés non déclarés et incohérents. Ces nombres doivent également figurer dans le rapport type de synthèse de couverture.

[Source] BU_REQTRACK_0008, BU_REQTRACK_0019, BU_REQTRACK_0020

[Justification] T

[Exigence] SP_REQTRACK_FR_1009_a : Graphe des documents dans les rapports

Une section de rapport doit représenter le graphe des documents. Dans le format HTML, c'est une image vectorielle. Dans les formats DOCX et XLSX, ce sont deux tableaux : les liens (aval, amont, nature, taux de couverture) et les documents modificateurs.

[Source] BU_REQTRACK_0026, BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1010_a : Contenu riche et présentation des documents dans les rapports

Dans les rapports HTML et DOCX, le texte d'un élément doit être accompagné de ses tableaux et de ses images. Dans le format XLSX, le texte reste du texte, et chaque image y est mentionnée par son texte de remplacement. Une section de rapport « présentation du document » doit restituer les éléments d'un ou de plusieurs documents sous leurs titres, dans l'ordre du document, et l'outil doit fournir le rapport type correspondant.

[Source] BU_REQTRACK_0028, BU_REQTRACK_0029, BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1011_a : Matrice de conformité dans les rapports

Une section de rapport doit restituer la matrice de conformité des documents concernés, avec une synthèse par document (décomptes par niveau attendu et convenu, taux de conformité, écarts) et, pour chaque exigence, les niveaux attendu et convenu, l'écart, le commentaire, la date de l'accord, le statut de vérification et la justification. Elle doit pouvoir être limitée à des documents, à des niveaux convenus ou aux seuls écarts. L'outil doit fournir le rapport type correspondant, dans les formats HTML, DOCX et XLSX.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1012_a : Rapports conçus

Un rapport personnalisé doit pouvoir être décrit par un arbre de blocs :
- des conteneurs : boucle, condition, section, colonnes ;
- des contenus : titre, paragraphe, fiche, tableau, contenu d'un élément, image, saut de page, sommaire ;
- des sections prédéfinies, qui reprennent chacune des sections des rapports définis par sections.

Cet arbre doit être enregistré en YAML avec le rapport, dans le projet ou dans un fichier séparé. Les rapports définis par sections doivent rester valides, et rester identiques à l'octet près une fois réenregistrés.

[Source] BU_REQTRACK_0031, BU_REQTRACK_0009, BU_REQTRACK_0013

[Justification] T

[Exigence] SP_REQTRACK_FR_1013_a : Boucles des rapports conçus

Une boucle doit parcourir, au choix :
- les documents du projet : tous, une liste d'alias ou un rôle ;
- les éléments d'un document ;
- les éléments aval ou amont d'un élément, avec une profondeur et une nature de lien ;
- les cas de test d'un élément, et les résultats d'un cas de test ;
- les titres d'un document ;
- les anomalies du projet, d'un document ou d'un élément, selon leur sévérité ;
- les liens du projet ;
- les lignes de la matrice de conformité d'un document ;
- les valeurs d'un attribut d'un élément ;
- les éléments d'un groupe.

Elle doit nommer sa variable et accepter des filtres (expressions régulières sur l'identifiant, le titre, le texte ou un attribut ; statuts de couverture, de vérification et de dérivation), un tri sur plusieurs champs, un regroupement (section, document, statut de vérification, dérivation ou attribut), une limite et un texte affiché si elle ne produit rien. Les boucles doivent pouvoir s'imbriquer.

[Source] BU_REQTRACK_0031

[Justification] T

[Exigence] SP_REQTRACK_FR_1014_a : Champs et conditions des rapports conçus

Un texte de bloc doit pouvoir citer des champs `{variable.champ}` choisis dans des listes :
- les champs du projet, du rapport et la date ;
- les champs de chaque variable en portée, selon sa nature. Pour un élément : identifiant, titre, texte, sources, éléments couvrants, statut de vérification, dérivation, section, localisation, attributs du type de son document, nombres d'éléments amont et aval et d'anomalies.

Une condition doit comparer un champ à une valeur par un opérateur choisi dans une liste : égal, différent, contient, correspond à une expression régulière, vide, non vide, comparaisons numériques, appartient à une liste. Elle doit pouvoir combiner plusieurs comparaisons par ET ou par OU et proposer une branche « sinon ». Aucune expression libre n'est évaluée.

Un champ hors de portée ou inconnu, une expression régulière invalide, un document inconnu ou une source incompatible avec sa variable doivent être signalés avec la position du bloc dans l'arbre.

[Source] BU_REQTRACK_0031

[Justification] T

[Exigence] SP_REQTRACK_FR_1015_a : Mise en page des rapports conçus

Un rapport conçu doit pouvoir définir :
- le format de page (A4, A3, Letter), l'orientation et les marges ; une section peut changer d'orientation ;
- un en-tête et un pied de page, avec des champs : titre du rapport, nom du projet, date, numéro de page et nombre de pages ;
- une page de garde, un sommaire et la numérotation des titres ;
- la police, sa taille, la couleur d'accent et le style des tableaux.

Les rapports conçus doivent être produits en HTML, avec une feuille de style d'impression, en DOCX et en XLSX. En XLSX, chaque tableau occupe sa propre feuille et le reste figure à plat dans une feuille « Rapport ». La génération doit s'interrompre par une erreur explicite au-delà de 200 000 blocs produits.

[Source] BU_REQTRACK_0031, BU_REQTRACK_0010

[Justification] T

[Exigence] SP_REQTRACK_FR_1016_a : Modèle de document Word des rapports

Un projet doit pouvoir déclarer un modèle de document Word (`.docx` ou `.dotx`) qui s'applique par défaut à tous ses rapports, rapports types compris. Un rapport conçu doit pouvoir utiliser un autre modèle ou n'en utiliser aucun, et la ligne de commande doit pouvoir remplacer ou désactiver le modèle. Le modèle fournit :
- la page de garde : le contenu de sa première page, jusqu'au premier saut de page ou de section. Ses champs (titre, auteur et nom du rapport ; nom, version et description du projet ; date ; documents) sont remplacés, y compris dans les tableaux, les zones de texte, les en-têtes et les pieds de page ;
- la présentation : en DOCX, le contenu est rendu avec les styles du modèle selon une correspondance réglable entre types de blocs et styles, et les en-têtes et pieds de page sont ceux du modèle ; en HTML et en XLSX, la page de garde, les polices et les couleurs du modèle sont reprises.

Le modèle ne doit jamais être modifié, et un fichier de sortie égal au modèle doit être refusé. Un modèle absent ou illisible doit être signalé par la validation du projet et faire échouer la génération par une erreur explicite. L'outil doit pouvoir créer un modèle de départ (page de garde à champs, styles nommés, en-tête et pied de page), que l'utilisateur personnalise ensuite dans Word.

[Source] BU_REQTRACK_0031, BU_REQTRACK_0010

[Justification] T

### 3.11 Ligne de commande

[Exigence] SP_REQTRACK_FR_1101_a : Analyse en ligne de commande

L'outil doit fournir une commande d'analyse d'un projet affichant une synthèse et retournant un code de sortie non nul lorsque des anomalies d'une sévérité supérieure ou égale à un seuil choisi sont présentes.

[Source] BU_REQTRACK_0012

[Justification] T

[Exigence] SP_REQTRACK_FR_1102_a : Rapports en ligne de commande

L'outil doit fournir une commande de génération d'un rapport type ou personnalisé, dans un format et vers un fichier choisis.

[Source] BU_REQTRACK_0012

[Justification] T

[Exigence] SP_REQTRACK_FR_1103_a : Initialisation d'un projet

L'outil doit fournir une commande créant un projet YAML modèle, commenté, contenant des exemples de types de documents, de liens et de vérifications.

[Source] BU_REQTRACK_0012, BU_REQTRACK_0003

[Justification] T

[Exigence] SP_REQTRACK_FR_1104_a : Consultation des bibliothèques

L'outil doit fournir une commande listant les bibliothèques d'un projet, ou la seule bibliothèque standard, avec pour chacune ses types (rôle, paramètres et valeurs par défaut) et ses vérifications (nature, sévérité, description), ainsi que les erreurs de chargement et les noms masqués.

[Source] BU_REQTRACK_0027, BU_REQTRACK_0012

[Justification] T

[Exigence] SP_REQTRACK_FR_1105_a : Conformité en ligne de commande

La commande d'analyse doit afficher, pour chaque document concerné par la matrice de conformité, les décomptes par niveau convenu, le nombre d'exigences sans accord, le taux de conformité et le nombre d'écarts.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0012

[Justification] T

### 3.12 Conformité

[Exigence] SP_REQTRACK_FR_1201_a : Configuration de la matrice de conformité

Le projet doit pouvoir déclarer une matrice de conformité : les documents concernés, l'attribut qui porte le niveau attendu (`conformite` par défaut), les niveaux de conformité ordonnés du plus au moins conforme (C, PC, NC et N/A par défaut), le niveau qui signifie « non applicable » (N/A par défaut) et le chemin du fichier des accords. Une configuration incohérente doit être signalée avec le chemin de sa clé : document inconnu, niveaux absents ou en double, niveau non applicable absent des niveaux, fichier des accords égal à un document du projet, fichier des accords illisible.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0003

[Justification] T

[Exigence] SP_REQTRACK_FR_1202_a : Niveau de conformité attendu

Le niveau attendu de chaque exigence doit être capturé dans le document, comme tout attribut, par une règle de son type de document. Le type standard des exigences balisées doit capturer l'attribut `conformite` d'une ligne `[Conformité] niveau`.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0002

[Justification] T

[Exigence] SP_REQTRACK_FR_1203_a : Niveaux convenus

L'outil doit permettre de convenir, pour chaque exigence d'un document concerné, d'un niveau de conformité avec un commentaire ; la date de l'accord est enregistrée. Les niveaux convenus doivent être rangés dans le fichier des accords, en YAML, écrit par REQTRACK seul et jamais dans un document du projet. Un accord est rattaché à l'identifiant de l'exigence ; un accord qui porte sur un indice de révision antérieur doit s'appliquer à l'indice courant avec un avertissement, et un nouvel accord sur l'indice courant le remplace. Un fichier des accords absent équivaut à l'absence d'accord.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0021, BU_REQTRACK_0013

[Justification] T

[Exigence] SP_REQTRACK_FR_1204_a : Justification et synthèse de conformité

L'outil doit construire automatiquement la justification de chaque exigence : les éléments aval qui la couvrent, récursivement, regroupés par document dans l'ordre du projet, puis les cas de test qui la vérifient avec leur verdict, résultats des documents modificateurs compris ; une exigence sans élément aval est « non couverte ». L'écart d'une exigence est un niveau convenu moins conforme que le niveau attendu. La synthèse de chaque document doit donner les décomptes par niveau attendu et par niveau convenu, le nombre d'exigences sans accord, le nombre d'écarts et le taux de conformité, rapport des exigences convenues au niveau le plus conforme aux exigences applicables (celles dont le niveau convenu n'est pas le niveau non applicable).

[Source] BU_REQTRACK_0030, BU_REQTRACK_0005, BU_REQTRACK_0007

[Justification] T

[Exigence] SP_REQTRACK_FR_1205_a : Incohérences de conformité

L'outil doit signaler, parmi les anomalies de l'analyse :
- en erreur, un niveau attendu ou convenu absent de l'échelle ;
- en avertissement, une exigence sans niveau attendu, une exigence sans niveau convenu, un niveau convenu autre que le plus conforme ou un écart sans commentaire, une exigence convenue au niveau le plus conforme mais non couverte ou dont la vérification est en échec, non exécutée ou absente, un accord dont l'exigence est inconnue, un accord qui porte sur un indice de révision antérieur ;
- en information, un écart commenté.

[Source] BU_REQTRACK_0030, BU_REQTRACK_0005

[Justification] T

## 4. Exigences non fonctionnelles

[Exigence] SP_REQTRACK_NFR_0010_a : Environnement d'exécution

L'outil doit fonctionner avec Python 3.12 ou supérieur et ne dépendre, en plus de la bibliothèque standard, que de python-docx, pdfplumber, pypdf, openpyxl et PyYAML, et, pour la seule présentation de l'interface graphique, de ttkbootstrap, dont l'absence ne doit pas empêcher l'outil de fonctionner.

[Source] BU_REQTRACK_0014

[Justification] I

[Exigence] SP_REQTRACK_NFR_0020_a : Portabilité

L'outil doit fonctionner sous Windows et Linux ; tout traitement dépendant du système doit être isolé dans un module dédié.

[Source] BU_REQTRACK_0014

[Justification] I, A

[Exigence] SP_REQTRACK_NFR_0030_a : Performances d'analyse

L'analyse d'un projet de 5 000 éléments répartis dans des documents totalisant 1 000 pages doit s'exécuter en moins de 30 secondes sur un poste de travail standard ; une nouvelle analyse sans modification des documents doit s'exécuter en moins de 3 secondes.

[Source] BU_REQTRACK_0015

[Justification] T

[Exigence] SP_REQTRACK_NFR_0040_a : Réactivité de l'interface

Aucun traitement de plus de 200 ms ne doit être exécuté dans le fil d'exécution de l'interface graphique. Cela vaut aussi pour l'aperçu d'un rapport en cours de conception, dont chaque boucle est limitée à ses premières itérations.

[Source] BU_REQTRACK_0011, BU_REQTRACK_0015, BU_REQTRACK_0031

[Justification] D, A

[Exigence] SP_REQTRACK_NFR_0050_a : Indépendance du cœur

Le cœur de l'outil (modèle, extraction, capture, analyse, rapports) ne doit pas dépendre de tkinter et doit être utilisable comme bibliothèque Python.

[Source] BU_REQTRACK_0012, BU_REQTRACK_0016

[Justification] I

[Exigence] SP_REQTRACK_NFR_0060_a : Points d'extension

Les extracteurs, les formats de rapport, les sections de rapport et les vérifications doivent être enregistrés dans des registres permettant l'ajout d'extensions sans modification du code existant.

[Source] BU_REQTRACK_0016

[Justification] I, T

[Exigence] SP_REQTRACK_NFR_0070_a : Fichiers YAML

Tous les fichiers de configuration et de métadonnées doivent être au format YAML, lus exclusivement par chargement sûr, porter un numéro de version de schéma et rester lisibles par les versions ultérieures de l'outil.

[Source] BU_REQTRACK_0013

[Justification] I, T

[Exigence] SP_REQTRACK_NFR_0080_a : Robustesse

Une erreur dans une règle, un document ou une vérification doit être isolée, signalée par un message explicite et ne pas interrompre le reste de l'analyse.

[Source] BU_REQTRACK_0001, BU_REQTRACK_0005

[Justification] T

[Exigence] SP_REQTRACK_NFR_0090_a : Encodage

L'outil doit traiter correctement les textes Unicode, notamment les caractères accentués, dans les documents, les expressions régulières, les fichiers YAML et les rapports.

[Source] BU_REQTRACK_0001

[Justification] T

[Exigence] SP_REQTRACK_NFR_0100_a : Tests automatisés

Le code doit être accompagné de tests automatisés pytest dont les noms portent l'identifiant du cas de test vérifié ; le taux de couverture de code du cœur doit être d'au moins 80 %.

[Source] BU_REQTRACK_0018

[Justification] I, T

[Exigence] SP_REQTRACK_NFR_0110_a : Langue

L'interface et les rapports doivent être en français ; les libellés doivent être centralisés dans un module unique.

[Source] BU_REQTRACK_0011

[Justification] I

[Exigence] SP_REQTRACK_NFR_0120_a : Documentation utilisateur

L'outil doit être livré avec une documentation utilisateur décrivant l'installation, la configuration d'un projet, la syntaxe des règles avec exemples, l'interface graphique et la ligne de commande.

[Source] BU_REQTRACK_0018

[Justification] I

[Exigence] SP_REQTRACK_NFR_0130_a : Intégrité des documents sources

Les documents déclarés dans le projet sont la seule référence des éléments capturés. L'outil ne doit jamais ouvrir un document déclaré autrement qu'en lecture, ni le modifier, le renommer, le déplacer ou le supprimer. Les données produites par l'outil (projet, cache, instantanés, rapports, conversions, journaux) doivent être écrites dans des fichiers distincts ; toute écriture dont la destination est un document déclaré doit être refusée avec un message explicite. Une conversion (JUnit vers Markdown) ne doit pas écraser un fichier existant sans demande explicite de l'utilisateur.

[Source] BU_REQTRACK_0021

[Justification] T, I

[Exigence] SP_REQTRACK_NFR_0140_a : Présentation de l'interface

L'interface graphique doit avoir une présentation moderne : boutons, cases à cocher, listes, onglets et barres de défilement dessinés par un thème actuel, appliqué à toutes les fenêtres. L'utilisateur doit pouvoir choisir le thème parmi plusieurs thèmes clairs et le thème standard du système, sans redémarrer l'outil ni perdre l'analyse affichée ; son choix doit être conservé d'une session à l'autre. Le thème ne doit modifier ni les couleurs porteuses de sens (statuts, couverture, conformité, sévérités), ni la taille minimale des fenêtres, et les boutons des boîtes de dialogue doivent rester visibles à leur taille par défaut. Si la bibliothèque de thèmes est absente ou en échec, l'interface doit s'afficher avec le thème standard.

[Source] BU_REQTRACK_0011

[Justification] D

[Exigence] SP_REQTRACK_NFR_0150_a : Identification de la version

L'outil doit porter un numéro de version unique, affiché par l'interface graphique (menu Aide › À propos) et par la ligne de commande (`reqtrack --version`), et cité comme version testée par les rapports de test de la campagne.

[Source] Dérivée

[Dérivée] Exigence introduite par la spécification : un rapport de test ou un signalement d'anomalie doit désigner sans ambiguïté la version testée ou utilisée. Aucun besoin ne la demande ; elle découle de l'organisation des essais du cycle en V.

[Justification] T
