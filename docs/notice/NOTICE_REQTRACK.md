# REQTRACK — Notice d'utilisation

| Champ | Valeur |
|---|---|
| Document | NOTICE_REQTRACK |
| Version du logiciel | 0.9.0 |
| Date | 2026-12-13 |
| Public | Utilisateurs de REQTRACK : rédacteurs d'exigences, responsables de la traçabilité et des essais |

Cette notice décrit l'utilisation de REQTRACK pas à pas, sur l'exemple fourni avec l'outil
(`examples/demo`) puis sur la documentation de REQTRACK elle-même (`docs/`). Le fichier
`README.md` du dépôt complète cette notice : il détaille le format YAML du projet et le guide
des expressions régulières.

## 1. Présentation

REQTRACK établit la traçabilité entre des documents d'ingénierie (expression de besoin,
spécifications, conception, plans et rapports d'essais) écrits en Word (DOCX), en PDF, en
Markdown ou produits par un outil de test (JUnit XML). Il capture les éléments de chaque
document (exigences, cas de test, résultats) à l'aide d'expressions régulières que vous
définissez, relie les documents entre eux, puis calcule la couverture, les anomalies, l'impact
d'une modification et le statut de vérification de chaque exigence. Il produit enfin des
rapports HTML, DOCX ou XLSX.

**Les documents sont la base de données.** REQTRACK les lit et ne les modifie jamais : il
n'écrit que le fichier projet (`.rqtk.yaml`), son cache d'analyse, le fichier des accords de
conformité, les instantanés, les rapports et les conversions que vous demandez. Toute écriture vers un document déclaré du projet est
refusée.

Vocabulaire :

| Terme | Sens |
|---|---|
| Projet | Fichier YAML qui décrit les documents, leurs types, les liens et les vérifications. |
| Type de document | Règles de capture d'une famille de documents : rôle, extracteur, expressions. |
| Élément | Exigence, cas de test ou résultat capturé dans un document. |
| Lien | Relation entre deux documents : le document **aval** cite les éléments du document **amont**. |
| Vérification | Règle de contrôle (attribut obligatoire, valeurs permises, justification des dérivées…). |
| Document modificateur | Rapport de test qui complète les cas d'un plan par leurs résultats. |
| Matrice de conformité | Niveau de conformité attendu (écrit dans le document) et niveau convenu avec le client (saisi dans REQTRACK) de chaque exigence. |

## 2. Installation

### 2.1 Sous Windows, sans Python

Décompressez l'archive `reqtrack-<version>-windows-<architecture>.zip` dans un répertoire de
votre choix. Elle contient :

- `reqtrack-gui.exe` : l'interface graphique (double-clic, ou fichier `.rqtk.yaml` déposé sur
  l'exécutable) ;
- `reqtrack.exe` : la ligne de commande, à utiliser dans une invite de commandes ;
- le répertoire `_internal`, qui doit rester à côté des deux exécutables.

Aucune installation, aucun droit d'administrateur ni accès réseau n'est nécessaire.

### 2.2 Avec Python

Python 3.12 ou plus récent est requis, avec tkinter pour l'interface graphique (paquet
`python3-tk` sous Debian et Ubuntu ; fourni par l'installeur python.org sous Windows).

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -e .
```

L'installation fournit les commandes `reqtrack` et `reqtrack-gui`.

### 2.3 Premier lancement

```bash
reqtrack-gui examples/demo/demo.rqtk.yaml
```

Les préférences (projets récents, taille de la fenêtre, dernier répertoire, thème) et le journal
`reqtrack.log` sont rangés dans le répertoire de configuration de l'utilisateur :
`%APPDATA%\reqtrack` sous Windows, `~/.config/reqtrack` sous Linux.

Quand la fenêtre est plus basse que l'onglet affiché, un ascenseur apparaît à droite : la
molette fait défiler l'onglet, sauf au-dessus d'une liste, d'un texte ou d'un graphique, qui
défilent eux-mêmes. Les listes gardent ainsi leur nombre de lignes. Les pages « Général »,
« Références » et « Attributs » de l'éditeur de type ont le même ascenseur.

### 2.4 Thème de l'interface

L'interface est dessinée par un thème moderne, `bootstrap-light` par défaut, fourni par la
bibliothèque ttkbootstrap. Le menu **Outils › Thème de l'interface** propose d'autres thèmes
clairs et le thème « Standard (système) » de Tk. Le thème choisi s'applique aussitôt, sans perdre
l'analyse affichée, et il est retrouvé au lancement suivant. Les couleurs qui ont un sens
(statuts de vérification, couverture, conformité, sévérité des anomalies) ne changent pas d'un
thème à l'autre.

![Tableau de bord de l'exemple avec le thème minty-light](captures/28_theme.png)

Si ttkbootstrap n'est pas installé, l'interface s'ouvre avec le thème standard et le menu ne
propose que celui-ci.

## 3. Prise en main avec l'exemple

Le projet `examples/demo/demo.rqtk.yaml` supervise des stations de pompage. Il réunit quatre
documents, chacun avec sa propre convention :

- une spécification Word (`specification.docx`) : exigences `EXF-nnn` dans un tableau et
  `ENF-nnn` en paragraphes de style « Exigence » ;
- un dossier de conception PDF (`conception.pdf`) : composants `CPT_nnn`, qui citent les
  exigences par une ligne `Couvre :` ;
- un plan d'essais Markdown (`essais.md`) : cas `ESSAI-nn` qui citent les composants par une
  ligne `Vérifie :` ;
- les résultats d'une campagne JUnit (`essais_junit.xml`).

Ouvrez le projet (menu Fichier, Ouvrir, ou Ctrl+O), puis lancez l'analyse avec le bouton
« Lancer l'analyse » ou la touche F5.

![Fenêtre principale : onglet Projet de l'exemple après analyse](captures/01_projet.png)

La fenêtre comprend :

- une barre d'outils : Nouveau, Ouvrir, Enregistrer, Lancer l'analyse, Annuler l'analyse, et
  la case « Sans cache » ;
- dix onglets ;
- une barre d'état : message, résumé de la dernière analyse (éléments, erreurs, avertissements,
  informations) et barre de progression.

L'analyse s'exécute en arrière-plan sur une copie du projet. L'interface reste utilisable et
le projet modifiable pendant ce temps.

## 4. Décrire un projet

### 4.1 Documents

L'onglet Projet présente :

- les informations du projet : nom, version, description, propagation des statuts de
  vérification vers l'amont ;
- les documents ;
- les liens ;
- les types de documents, ceux du projet et ceux des bibliothèques (section 4.4).

Pour chaque document, le tableau donne le nombre d'éléments capturés et l'état de la dernière
analyse. Les boutons ont les effets suivants :

- « Ajouter » et « Modifier… » ouvrent le dialogue ci-dessous ;
- « Paramètres… » saisit les valeurs des paramètres d'un type générique (section 4.4) ;
- « Adapter le type… » modifie le type du document, par exemple l'expression d'un attribut,
  pour ce document seul ou pour tous ceux de ce type (section 4.3) ;
- « Ouvrir » ouvre le document dans l'application associée du système, en lecture ;
- « Voir les éléments » affiche ses éléments dans l'onglet Éléments.

![Dialogue d'un document](captures/02_dialogue_document.png)

L'alias est le nom court du document dans le projet (par exemple `SPEC`). Le chemin est
enregistré relativement au fichier projet. Le sélecteur de fichier, ouvert par « Ajouter » ou
par le bouton « … » du chemin, montre d'abord les documents pris en charge (Word, PDF, texte
et Markdown, JUnit XML, et les formats ajoutés par des modules d'extension). Le filtre « Tous
les fichiers » permet de choisir un autre fichier. Il s'ouvre sur le dossier du projet, ou sur
celui du fichier déjà choisi. La liste « Document modifié » ne sert qu'aux rapports
de test déclarés comme modificateurs (section 10.2).

### 4.2 Liens

Un lien s'ajoute en choisissant le document aval, la nature du lien (`couvre`, `vérifie`,
`résultat` ou une nature libre) et le document amont, puis en cliquant sur « Ajouter ». Le
document aval est celui qui **cite** : la conception (aval) couvre la spécification (amont), le
plan d'essais (aval) vérifie la conception (amont). Un document amont peut avoir plusieurs
documents aval de même nature : la conception architecturale peut être vérifiée par plusieurs
plans d'essais, chacun déclaré comme un document et relié par son propre lien `vérifie`. Les
plans couvrent alors la conception ensemble : un élément n'est signalé non couvert que si aucun
d'eux ne le cite. Les trois listes du formulaire s'ouvrent
vers le haut, pour rester visibles au bas de la fenêtre ; faute de place au-dessus, elles
s'ouvrent dessous.

### 4.3 Types de documents

Un type de document regroupe les règles de capture communes à plusieurs documents. « Nouveau »,
« Modifier… » et « Dupliquer » ouvrent l'éditeur. « Importer… » copie dans le projet les types
d'un fichier exporté ou d'une bibliothèque ; un nom déjà utilisé est renommé. « Exporter… »
écrit les types du projet, et sur demande ses vérifications, dans une bibliothèque (section
4.4).

La page **Général** porte les champs suivants :

- le rôle : `exigence`, `test` ou `résultat` ;
- l'extracteur : déduit de l'extension si vide, ou `docx`, `pdf`, `md`, `txt`, `junit` ;
- les options de l'extracteur, par exemple `{style_prefix: true}` pour préfixer chaque
  paragraphe Word par `[[nom du style]]` ;
- les expressions de début et de fin d'élément, de zone, de révision et de marqueur
  d'exigence dérivée ;
- les attributs de justification, de verdict et de date, et la table des verdicts ;
- la liste des **lignes ignorées** (en-têtes et pieds de page d'un PDF, par exemple).

![Éditeur de type, page Général : type CONCEPTION_PDF et ses lignes ignorées](captures/03_type_general.png)

Le voyant placé devant chaque expression est vert si elle est valide, gris si elle est vide, et
rouge en cas d'erreur, avec le message et la position de l'erreur. Les cases I, M, D, V et A
activent les options `IGNORECASE`, `MULTILINE`, `DOTALL`, `VERBOSE` et `ASCII`.

La page **Références** décrit les références vers l'amont : expression avec le groupe `refs`,
et « Élément de liste » pour découper une liste d'identifiants.

![Éditeur de type, page Références](captures/04_type_references.png)

La page **Attributs** décrit les attributs : expression avec le groupe `value`, valeurs
multiples et séparateur.

Sur ces deux pages, comme pour les lignes ignorées et les paramètres, la liste des règles est
suivie du formulaire de la règle choisie :

- choisir une ligne charge sa règle dans le formulaire ; un double clic place en plus le curseur
  dans le champ « Expression » ;
- une modification est gardée sans « Appliquer » : elle est appliquée dès que l'on choisit une
  autre ligne ou que l'on clique OK. Si elle est invalide, le message s'affiche sous le
  formulaire et la ligne reste choisie ;
- « Dupliquer » copie la règle choisie juste après elle, sous le nom `<nom>_copie`, prêt à être
  changé : c'est le moyen le plus simple d'écrire une variante d'une règle ;
- « Ajouter » crée une nouvelle règle à partir du formulaire, sans modifier la règle choisie ;
- « Supprimer », « Monter » et « Descendre » agissent sur la règle choisie.

![Éditeur de type, page Attributs : attribut dupliqué, copie prête à être modifiée](captures/04_type_attributs.png)

La page **Paramètres** déclare les paramètres d'un type générique (section 4.4).

La page **Essai** applique le type, tel qu'il est saisi, à un document choisi. Elle affiche les
éléments capturés avec leur localisation, leurs références et leurs attributs. C'est le moyen
le plus rapide de mettre au point un type.

![Éditeur de type, page Essai : six composants capturés dans le PDF et le plan obtenu](captures/05_type_essai.png)

Le bouton OK reste refusé tant qu'une expression est invalide ou qu'un nom manque ; la page en
cause est alors affichée.

**Adapter le type d'un document.** Pour changer une règle du type d'un document précis, par
exemple l'expression d'un attribut que son auteur écrit autrement, sélectionner le document
dans l'onglet Projet, puis « Adapter le type… ». Si d'autres documents utilisent ce type,
REQTRACK demande la portée du changement :

- « Oui » : pour ce document seul. Le type est copié sous un nouveau nom, par exemple
  `RAPPORT_TEST_BALISE_RTA`, et seul ce document utilise la copie ;
- « Non » : pour tous les documents de ce type. Un type de bibliothèque est copié dans le
  projet sous le même nom (section 4.4) ; la bibliothèque n'est pas modifiée ;
- « Annuler » : rien ne change.

L'éditeur s'ouvre sur la page « Attributs », avec l'attribut du verdict choisi s'il existe,
sinon le premier attribut. La page « Essai » propose « Essayer sur » suivi de l'alias du document,
pour vérifier la capture sur le document lui-même, avec ses paramètres. À la validation, le
projet est marqué modifié ; le document, lui, n'est jamais modifié.

![Adapter le type du rapport RTA : copie propre au document, ouverte sur l'attribut du verdict](captures/05e_adapter_type.png)

### 4.4 Types et vérifications partagés : bibliothèques

Un même format de document sert souvent à plusieurs documents, et à plusieurs projets. Plutôt
que de recopier un type pour chacun, on le rend **générique** : ses expressions citent des
**paramètres**, écrits `{{nom}}`, et chaque document qui l'utilise donne ses propres valeurs.
Par exemple, le type standard `EXIGENCE_BALISEE` capture les lignes
`[{{balise}}] {{identifiant}} : titre` ; la documentation de REQTRACK l'utilise pour son
expression de besoin, sa spécification et ses deux dossiers de conception, chacun avec son
motif d'identifiant. Un paramètre sans valeur par défaut est obligatoire. Sa valeur est un
morceau d'expression régulière, inséré tel quel.

Les types et les vérifications génériques se rangent dans des **bibliothèques** : des fichiers
YAML partagés, que REQTRACK lit sans jamais les modifier. Un projet les déclare par le bouton
« Bibliothèques… » de l'onglet Projet. Le dialogue montre pour chacune son nom, sa version, ses
nombres de types et de vérifications et son état. Les boutons « Monter » et « Descendre »
règlent l'ordre de recherche. Un nom est cherché dans le projet, puis dans les bibliothèques
dans cet ordre, puis dans la **bibliothèque standard** fournie avec REQTRACK, toujours
consultée en dernier. Le premier trouvé l'emporte.

![Bibliothèques du projet : une bibliothèque d'équipe, puis la bibliothèque standard](captures/05b_bibliotheques.png)

La liste des types indique l'origine de chacun (Projet, nom de la bibliothèque ou Standard) et
ses paramètres ; un `?` signale un paramètre qui a une valeur par défaut. Un type de
bibliothèque ne se modifie pas en place. « Modifier… » propose de le **copier dans le projet**
sous le même nom ; la copie, adaptable, remplace l'original pour ce projet seulement.
« Dupliquer » en fait une variante sous un autre nom.

Quand le type choisi pour un document a des paramètres, le dialogue des paramètres s'ouvre
après celui du document, prérempli avec les valeurs par défaut. « Paramètres… » le rouvre plus
tard. Seules les valeurs différentes du défaut sont enregistrées ; la colonne Paramètres de la
liste des documents les affiche.

![Paramètres d'un document du type générique ESSAIS_GENERIQUE](captures/05c_parametres_document.png)

La bibliothèque standard contient :

| Type | Rôle | Paramètres |
|---|---|---|
| `EXIGENCE_BALISEE` | exigence | `balise` (Exigence), `identifiant`, `source`, `fin` |
| `PLAN_TEST_BALISE` | test | `balise` (Test), `identifiant`, `source`, `fin` |
| `RAPPORT_TEST_BALISE` | résultat | `balise` (Test), `identifiant`, `fin`, `balise_resultat`, `succes`, `echec`, `non_execute`, `non_applicable` (section 10.3) |
| `RESULTATS_JUNIT` | résultat | `reference`, `propriete` |

et onze vérifications : `SOURCE_OBLIGATOIRE`, `DERIVEES_JUSTIFIEES`, `DERIVEES_COHERENTES`,
`JUSTIFICATION_PRESENTE`, `JUSTIFICATION_IADT`, `METHODE_IADT`, `METHODE_DANS_JUSTIFICATION`,
`VERDICT_RECONNU` (réponse admise par le rapport, section 10.3), `VERDICT_PASS_FAIL`,
`JUSTIFICATION_ECHEC` (pour toute réponse qui vaut échec) et `CONFORMITE_VALEURS` (section 6). La commande `reqtrack library` les
détaille (section 11).

Pour créer une bibliothèque, on met au point les types et les vérifications dans un projet,
puis on utilise « Exporter… » (ou le menu Outils, « Exporter vers une bibliothèque… »). Les
vérifications exportées deviennent génériques : leurs documents sont retirés. Dans le fichier
projet, l'ensemble s'écrit ainsi :

```yaml
libraries: [../commun/equipe.yaml]          # chemins relatifs au fichier projet
documents:
  - alias: SRS
    path: SRS.md
    type: EXIGENCE_BALISEE
    params: {identifiant: 'SP_\d{4}_[a-z]', source: 'BU_\d{4}'}
checks:
  - {use: SOURCE_OBLIGATOIRE, documents: [SRS]}
```

### 4.5 Titres, sections et documents Word révisés

REQTRACK reconnaît les titres de chaque document et rattache chaque élément à sa **section** :
le chemin des titres qui l'englobent, par exemple « 2 Exigences non fonctionnelles › 2.2
Sécurité ». Aucun réglage n'est nécessaire dans les cas courants :

- **Word** : styles « Titre 1 », « Titre 2 »… (« Heading 1 »… dans un modèle anglais) et tout
  paragraphe doté d'un niveau hiérarchique ; le numéro est celui de la numérotation automatique
  de Word, ou celui qui commence le titre ;
- **Markdown** : lignes `#`, `##`… en dehors des blocs de code ;
- **PDF** : signets du document.

Les options de l'extracteur ajustent ce comportement : `heading_styles` (expression sur le nom
de style), `markdown_headings: false`, `bookmarks: false`.

La page **Structure** de l'éditeur de type règle la reconnaissance des titres et de leur
numérotation, sans éditer le fichier projet :

- **Expression de titre** : remplace les titres fournis par le document par ceux qu'elle
  reconnaît (groupes `level`, `number`, `hashes`, `title`) ; utile pour un PDF sans signets ou un
  texte dont les titres sont des lignes ordinaires ;
- **Numérotation des titres** : sépare le numéro de l'intitulé de chaque titre (groupe `number`
  obligatoire, `title` facultatif). Par défaut, un numéro est une suite de nombres séparés par
  des points (« 2.1 ») ; une numérotation à lettres, en chiffres romains ou préfixée (« A.2 »,
  « II-3 », « Annexe B ») demande sa propre expression ;
- **Séparateurs de niveaux** : caractères qui séparent les niveaux d'un numéro (« .- » : « II-3 »
  est de niveau 2) ; ils donnent le niveau d'un titre reconnu par l'expression de titre qui n'en
  a pas d'autre ;
- **Niveau maximal** : les titres plus profonds sont ignorés.

L'essai du type (page Essai) présente, à côté des éléments capturés, le plan obtenu : on y
vérifie aussitôt les numéros et les niveaux. Le plan, les sections, l'onglet Document et les
rapports reprennent les numéros ainsi reconnus.

![Éditeur de type, page Structure : expression de numérotation des titres](captures/05d_type_structure.png)

Dans le fichier projet, ces réglages forment la clé `structure` du type :

```yaml
structure:
  heading: '^(?P<title>[IVX]+(?:-\d+)*\s+\S.*)$'
  numbering: '^(?:Annexe\s+)?(?P<number>[A-Z](?:\.\d+)*|[IVX]+(?:-\d+)*)\.?\s+(?P<title>\S.*)$'
  level_separators: '.-'
  max_level: 2
```

Un document Word peut contenir des **modifications suivies** non encore acceptées. REQTRACK
ne les accepte ni ne les refuse : il lit le texte tel qu'il sera une fois les modifications
acceptées (option `revisions: final`, par défaut), ou le texte d'origine (`revisions:
original`). Dans l'exemple, la spécification Word contient trois révisions de deux auteurs ;
l'analyse le signale par une anomalie d'information, et chaque exigence touchée indique le
nombre et les auteurs de ses révisions (section 7.2).

Le descriptif d'une exigence Word garde ses **tableaux** (lignes, cellules fusionnées, lignes
d'en-tête) et ses **images** (format, taille, texte de remplacement), sans que le texte capturé
en soit changé : les règles s'écrivent comme avant. Quand chaque ligne d'un tableau est une
exigence, chaque exigence ne reçoit que sa ligne, précédée de la ligne d'en-tête. Texte,
tableaux et images restent dans leur ordre du document, y compris dans une cellule ; un
pictogramme placé dans une phrase reste dans sa phrase. Les images
sont gardées dans le cache ; une image modifiée dans le document rend l'exigence « modifiée »
pour l'impact (section 8). L'option `images: false` de l'extracteur les ignore.

Sans expression de fin, une exigence s'étend jusqu'à la suivante. La case « S'arrêter au titre
suivant » de l'éditeur de type (clé `stop_at_heading` de la règle de début) arrête aussi
l'exigence au premier titre qui suit, ce qui évite qu'elle englobe le texte d'une autre section.

### 4.6 Enregistrer

« Enregistrer » (Ctrl+S) écrit le fichier projet YAML, et seulement lui. Un astérisque dans le
titre de la fenêtre signale des modifications non enregistrées. Une confirmation est demandée
avant de quitter ou d'ouvrir un autre projet.

## 5. Mettre au point les expressions : le testeur regex

L'onglet Testeur regex affiche un texte et surligne en direct les correspondances d'une
expression : en jaune pour la correspondance entière, et dans une couleur propre à chaque groupe
nommé. La liste du bas donne pour chaque correspondance :

- sa position (ligne:colonne) ;
- son texte ;
- la valeur de chaque groupe.

![Testeur regex sur la spécification Word, extraite comme le type SPECIFICATION_WORD](captures/06_testeur_regex.png)

« Charger un document » lit un document en lecture seule. Son menu propose :

- les documents déclarés du projet : chacun est extrait avec son type et ses paramètres, c'est-à-dire
  tel que l'analyse le voit (ici, la spécification avec les préfixes de style Word), et « Extraire
  comme » affiche ce type ; un document dont le fichier est introuvable est grisé ;
- « Autre fichier… » : un fichier choisi dans le sélecteur ; avec « Extraire comme », il est extrait
  avec l'extracteur et les options du type choisi.

« Copier vers un type » recopie l'expression dans une règle d'un type de document.

Les groupes nommés reconnus par REQTRACK sont :

- `id` : identifiant de l'élément, obligatoire dans l'expression de début ;
- `title` : titre ;
- `ref` ou `refs` : références vers l'amont ;
- `value` : valeur d'un attribut ;
- `base` et `rev` : expression de révision.

Le guide des expressions régulières du README donne des exemples complets.

## 6. Vérifications

L'onglet Vérifications liste les règles de contrôle du projet. Chaque règle a :

- un nom ;
- une sorte de vérification ;
- une sévérité : `error`, `warning` ou `info` ;
- les documents concernés ; aucune sélection vaut tous les documents.

Le formulaire des paramètres s'adapte à la sorte choisie.

![Onglet Vérifications : valeurs permises de l'attribut priorité](captures/07_verifications.png)

| Vérification | Contrôle |
|---|---|
| `id_pattern` | L'identifiant correspond entièrement à une expression. |
| `attribute_required` | L'attribut est présent et non vide, éventuellement sous condition : valeur d'un autre attribut, ou verdict (`when_verdict`, par exemple justification exigée pour un échec, quelle que soit la réponse qui l'exprime). |
| `verdict_known` | Le verdict d'un résultat est présent et fait partie des réponses admises par la table des verdicts de son type (section 10.3). |
| `attribute_pattern` | Chaque valeur de l'attribut correspond entièrement à une expression. |
| `attribute_values` | Chaque valeur de l'attribut appartient à une liste. |
| `reference_required` | L'élément référence au moins un élément amont. |
| `derived_justified` | Un élément sans référence est déclaré dérivé et justifié. |
| `derived_consistency` | Un élément déclaré dérivé ne référence pas d'élément amont. |
| `attribute_consistency` | Les valeurs de l'attribut sont cohérentes avec celles de l'élément amont (par exemple méthode d'essai et justification). |

Une vérification peut aussi venir d'une bibliothèque (section 4.4). « Depuis une
bibliothèque… » propose les vérifications génériques disponibles, avec leur description, et
l'applique aux documents sélectionnés. La colonne Origine l'indique. Sa sorte est fixée par la
bibliothèque ; sa sévérité et ses paramètres peuvent être redéfinis dans le formulaire, et
seules les valeurs qui diffèrent de celles de la bibliothèque sont enregistrées. « Copier dans
le projet » la remplace par une vérification propre au projet, modifiable librement.

![Vérification METHODE_OBLIGATOIRE de la bibliothèque, sévérité redéfinie en avertissement](captures/07b_verification_bibliotheque.png)

Une vérification peut être désactivée sans être supprimée, par exemple le temps de mettre à jour
les documents qu'elle signale. La colonne Active indique son état (✓ ou —) et une vérification
désactivée est grisée. « Activer / désactiver » agit sur les vérifications sélectionnées : la
sélection peut être multiple. La case « Active » du formulaire donne l'état enregistré par
« Appliquer ». Une vérification désactivée garde son nom, ses documents et ses paramètres, mais
elle n'est plus exécutée : ses anomalies disparaissent à l'analyse suivante. Elle est enregistrée
dans le projet avec `enabled: false`. `reqtrack analyse` indique le nombre de vérifications
actives et le nom des vérifications désactivées.

![Deux vérifications désactivées : grisées, conservées avec leurs réglages](captures/07c_verification_desactivee.png)

## 7. Analyser et explorer les résultats

F5 lance l'analyse, « Annuler l'analyse » l'interrompt en conservant les résultats précédents.
Les documents non modifiés depuis l'analyse précédente sont relus depuis le cache
(`.reqtrack_cache` à côté du projet). La case « Sans cache » force la relecture de tous les
documents. À la fin, seul l'onglet visible est rafraîchi ; les autres le sont à leur affichage.

Deux gestes valent dans toutes les vues :

- **Copier des identifiants** : dans les onglets Éléments (et son panneau des anomalies),
  Document, Couverture, Conformité, Anomalies et Impact, ainsi que dans l'essai d'un type,
  sélectionnez une ou plusieurs lignes (Ctrl et Maj), puis Ctrl+C ou clic droit, « Copier
  l'identifiant » (« Copier les identifiants (3) » pour trois éléments). Le presse-papiers reçoit
  un identifiant par ligne, dans l'ordre affiché et sans doublon ; les lignes sans identifiant
  (document, lien, titre) sont ignorées, et la barre d'état confirme la copie. Dans la matrice,
  un clic droit sur une case propose l'identifiant amont, l'identifiant aval ou les deux ; sur
  un en-tête, l'identifiant de sa ligne ou de sa colonne. Dans les listes d'anomalies (onglet
  Anomalies et panneau de l'onglet Éléments), Ctrl+C copie les lignes complètes et les
  identifiants passent par le clic droit (section 7.9).
- **Tout déplier, tout replier** : un Ctrl-clic sur le « + » d'un nœud déplie ce nœud, les nœuds
  de même niveau et tous leurs descendants ; un Ctrl-clic sur un « − » les replie. Sur un nœud de
  premier niveau (un document, un lien), c'est tout l'arbre ; sur une exigence de la
  couverture, ce sont toutes les exigences du lien. Le geste vaut pour tous les arbres, structure
  du concepteur de rapport comprise. Un Ctrl-clic ailleurs sur la ligne ajoute ou retire
  seulement la ligne de la sélection.

### 7.1 Tableau de bord

Le tableau de bord donne la vue rapide du projet :

- en tête, six indicateurs : documents, éléments, couverture des liens, exigences vérifiées,
  anomalies et éléments dérivés ;
- la couverture de chaque lien, en barres ;
- l'état de vérification de chaque document d'exigences, en barres empilées (vérifiées, en
  échec, non exécutées, non testées) ;
- l'avancement des documents modificateurs (cas complétés par leurs rapports de test) ;
- les anomalies par sévérité et les documents Word en cours de révision.

Chaque indicateur se clique : une barre de lien ouvre l'onglet Couverture sur ce lien, un
document ouvre ses éléments, une sévérité ouvre les anomalies de cette sévérité.

![Tableau de bord de l'exemple : couverture, vérification, anomalies et document révisé](captures/24_tableau_de_bord.png)

### 7.2 Éléments

L'arbre présente les éléments par document, avec :

- l'identifiant, le titre et la localisation (paragraphe, page et ligne, ou ligne) ;
- le nombre de références ;
- la dérivation ;
- le statut de vérification : vert pour vérifié, rouge pour échec, noir pour non exécuté ou
  non testé ;
- les anomalies, décomptées par sévérité : « 1 E · 2 A · 1 I » signifie une erreur, deux
  avertissements et une information ;
- la section et le nombre de révisions non acceptées (section 4.5).

La ligne d'un élément a un fond rouge clair si sa plus grave anomalie est une erreur, orange
clair si c'est un avertissement ; la couleur de son texte reste celle de son statut. La ligne
d'un document suit la plus grave anomalie du document et de ses éléments. Les anomalies d'un
rapport de test modificateur sont rangées sous le cas qu'il complète.

Les filtres en haut de l'onglet agissent sur l'identifiant, le titre, le texte et la section
(expression régulière) et sur la dérivation ; la case « Avec anomalie » ne garde que les
éléments qui en ont, et les documents qui ont une anomalie propre. Le panneau de droite détaille l'élément sélectionné : texte,
attributs, références amont avec leur statut, éléments aval. Un clic droit propose « Copier
l'identifiant », « Ouvrir le document » et « Impact ».

![Onglet Éléments : détail du composant CPT_020](captures/08_elements.png)

La sélection est multiple (Ctrl et Maj). Sous le détail, le panneau « Anomalies de la
sélection » liste les anomalies des éléments sélectionnés ; pour un document, il liste les
siennes et celles de ses éléments. Un double clic sur une anomalie sélectionne son élément.
Les anomalies du panneau se sélectionnent et se copient comme dans l'onglet Anomalies
(section 7.9).

![Onglet Éléments : trois éléments sélectionnés et leurs anomalies, une erreur et deux avertissements](captures/08g_anomalies_elements.png)

Le détail d'une exigence touchée par une modification suivie indique sa section, le nombre et
les auteurs de ses révisions ; son texte est celui de la version analysée.

![Onglet Éléments : exigence EXF-002, modifiée par A. Martin](captures/25_element_revise.png)

Le texte d'une exigence Word est présenté avec ses tableaux et ses images. Un clic droit propose
aussi « Voir dans le document », qui ouvre l'exigence dans l'onglet Document (section 7.3).

![Onglet Éléments : exigence ENF-002 et son tableau de délais](captures/08c_detail_tableau.png)

### 7.3 Document

L'onglet Document présente un document comme on le lit dans l'original. La liste du haut
choisit le document. À gauche, son **plan** : titres et sous-titres numérotés, et sous chacun
les éléments qu'il contient, colorés selon leur statut de vérification. À droite, sa **page** :
les titres hiérarchisés, puis chaque élément à sa place, avec son texte, ses tableaux et ses
images ; la ligne qui porte l'identifiant est en gras. Une image dont le format ne s'affiche pas
(EMF ou WMF, par exemple) est remplacée par un cadre portant son nom et son format. Les
préfixes de style (`[[Normal]]`) ajoutés par l'option `style_prefix` n'y sont pas montrés.

Un clic dans le plan fait défiler la page jusqu'au titre ou à l'élément choisi, qui est
surligné. Un double clic sur un élément l'ouvre dans l'onglet Éléments. Un long document
s'affiche progressivement, sans bloquer l'interface.

![Onglet Document : la spécification Word de l'exemple, l'exigence EXF-001 et son schéma](captures/08b_document.png)

### 7.4 Couverture

Pour chaque lien, l'onglet donne le taux de couverture, puis chaque élément amont : vert s'il
est couvert, rouge s'il ne l'est pas. En dépliant un élément, on voit les éléments aval qui le
citent. Les éléments dérivés apparaissent en violet. La case « Uniquement les éléments non
couverts » réduit la liste aux manques.

Quand plusieurs documents aval sont reliés au même document amont avec la même nature, par
exemple deux plans d'essais `PTA` et `PTB` qui vérifient la conception `SDS`, chaque plan garde
son lien et son taux. Un nœud supplémentaire, `PTA + PTB>SDS`, suit leurs liens : un élément
y est vert dès qu'un des plans le vérifie, et ses éléments aval viennent de tous les plans. La
même ligne combinée figure dans le tableau de bord, dans la synthèse de couverture et dans la
synthèse de la commande `reqtrack analyse`.

![Onglet Couverture : l'essai ESSAI-06 n'a pas de résultat](captures/09_couverture.png)

Un Ctrl-clic sur le « + » d'un lien déplie tous les liens et toutes leurs exigences ; il ne reste
qu'à sélectionner les exigences voulues et à les copier.

![Onglet Couverture tout déplié par un Ctrl-clic : trois exigences sélectionnées et leur menu de copie](captures/09b_couverture_copie.png)

### 7.5 Matrice

La matrice croise les éléments amont (lignes) et aval (colonnes) du lien choisi. Une croix
marque chaque citation. Le survol d'une case affiche les deux éléments, et un double-clic
sélectionne l'élément dans l'onglet Éléments. Un clic droit sur une case ou un en-tête copie les
identifiants. Les en-têtes restent visibles au défilement, et
seules les cases visibles sont dessinées, ce qui garde la matrice fluide sur de gros projets.

![Onglet Matrice : conception × spécification](captures/10_matrice.png)

### 7.6 Matrice de conformité

La matrice de conformité confronte, pour chaque exigence d'un document de besoins, le niveau de
conformité **attendu**, écrit dans le document (ligne `[Conformité] C`, PC, NC ou N/A), au
niveau **convenu** avec le client. Ce dernier se saisit dans l'onglet Conformité et s'enregistre
avec le projet dans un fichier dédié, le fichier des accords : le document n'est jamais modifié.

Pour un projet qui n'a pas encore de matrice, « Configurer… » propose le document de besoins,
l'attribut du niveau attendu, les niveaux (du plus au moins conforme) et le nom du fichier des
accords, à côté du projet.

L'onglet présente :

- en haut, le document, les filtres (niveau convenu, « Écarts seulement », « Avec anomalie ») et
  la synthèse : décomptes par niveau convenu, exigences sans accord, taux de conformité sur les
  exigences applicables et nombre d'écarts ;
- la matrice : identifiant, titre, niveau attendu, niveau convenu, écart, statut de
  vérification, commentaire et justification. La couleur de la ligne suit le niveau convenu :
  vert pour C, orange pour PC, rouge pour NC, gris pour N/A, rouge clair sans accord ;
- en bas à gauche, l'accord de l'exigence choisie : niveau attendu, niveau convenu, commentaire,
  date, anomalies ;
- en bas à droite, la justification détaillée, construite par REQTRACK à partir de la
  traçabilité : les éléments qui couvrent l'exigence, document par document, puis les cas de
  test avec leur verdict. Un double clic ouvre l'élément dans l'onglet Éléments.

![Onglet Conformité : le besoin de REQTRACK, attendu et convenu C, avec la justification de BU_REQTRACK_0030](captures/08e_conformite.png)

Pour convenir d'un niveau, choisissez une ou plusieurs exigences, puis le niveau et le
commentaire, et cliquez sur « Appliquer ». « Reprendre l'attendu » convient du niveau attendu
pour les exigences choisies qui n'ont pas encore d'accord. La matrice, la synthèse et le tableau
de bord se mettent à jour aussitôt, sans nouvelle analyse ; « Enregistrer » écrit le projet et
le fichier des accords.

![Un niveau PC convenu avec le client, commenté : l'écart est signalé](captures/08f_conformite_saisie.png)

REQTRACK signale les incohérences dans l'onglet Anomalies : niveau absent ou hors de l'échelle,
exigence sans accord, niveau autre que C (ou en écart) sans commentaire, C convenu pour une
exigence non couverte ou dont la vérification n'est pas réussie, accord d'un identifiant
inconnu ou d'un indice antérieur. Le rapport type `matrice_conformite` produit la matrice pour
le client, en HTML, DOCX ou XLSX.

### 7.7 Cycle en V

Le schéma place :

- les documents d'exigences à gauche, par niveau ;
- les plans de test à droite, à la hauteur du niveau qu'ils vérifient ;
- les rapports de résultats à droite des plans.

Chaque boîte indique le nombre d'éléments, le taux de couverture et le taux de vérification,
ou le décompte OK / KO / NE / NA pour un rapport. Sa couleur suit le plus faible de ses taux :
vert à 100 %, jaune à partir de 80 %, rouge en dessous. Les exigences dérivées, justifiées ou
non, sont comptées en violet, à chaque niveau qui a un document amont. Dans la documentation de
REQTRACK, la SRS et la SDD ont chacune une exigence dérivée justifiée. Un clic sur une boîte
ouvre ses éléments.

![Cycle en V de l'exemple : résultats reliés au plan par un lien « résultat »](captures/11_cycle_v_demo.png)

Sur la documentation de REQTRACK, les rapports de test sont des documents modificateurs de leur
plan (section 10.2). La flèche violette en pointillés les relie au plan qu'ils complètent.

![Cycle en V de la documentation de REQTRACK : douze documents, rapports modificateurs](captures/12_cycle_v_docs.png)

### 7.8 Graphe des documents

Le graphe montre les documents et leurs liens : l'amont en haut, l'aval en dessous. Chaque
document indique son type, son nombre d'éléments et sa couverture par l'aval ; sa couleur suit
cette couverture (vert : complète, jaune : au moins 80 %, rouge : en dessous). Chaque flèche va
du document aval vers le document amont et porte la nature du lien et son taux ; une flèche en
pointillés relie un rapport de test (document modificateur) au plan qu'il complète.

Un clic sur un document ouvre ses éléments, un clic sur une flèche ouvre la matrice du lien.
Les documents se déplacent à la souris ; leur position est conservée pour le projet, jusqu'au
bouton « Disposition automatique ».

![Graphe des documents de REQTRACK : sept liens et quatre rapports modificateurs](captures/26_graphe_docs.png)

### 7.9 Anomalies

L'onglet liste les anomalies de l'analyse : références inconnues, doublons, éléments non
couverts, cas sans résultat, résultats obsolètes, vérifications en échec… Pour chacune, il
donne la sévérité, le code, le document, l'élément, le message et la localisation. Les cases de
sévérité et la liste des documents filtrent la liste. Un clic sur un en-tête la trie, et un
double-clic sélectionne l'élément.

![Onglet Anomalies : un cas de test sans résultat](captures/13_anomalies.png)

Plusieurs anomalies se sélectionnent à la fois : cliquez la première, puis Maj-cliquez la
dernière pour prendre toute la plage ; Ctrl-clic ajoute ou retire une anomalie ; Ctrl+A prend
toute la liste. Ctrl+C copie les lignes sélectionnées en entier : les six colonnes, séparées par
des tabulations, une ligne par anomalie dans l'ordre affiché. Collées dans un tableur, elles
retrouvent leurs colonnes ; les tabulations et sauts de ligne d'un message y deviennent des
espaces. Le clic droit propose :

- « Copier les lignes (N) », comme Ctrl+C ;
- « Copier avec les en-têtes », qui ajoute en tête la ligne des titres de colonnes ;
- « Copier les identifiants (N) », les éléments concernés, un par ligne et sans doublon ;
- « Tout sélectionner », comme Ctrl+A.

Un clic droit sur une anomalie déjà sélectionnée garde la sélection ; sur une autre, il la
sélectionne seule. La barre d'état confirme le nombre de lignes copiées.

![Onglet Anomalies : trois anomalies sélectionnées par Maj-clic et le menu de copie](captures/13b_anomalies_copie.png)

### 7.10 Vues filtrées

Une vue filtrée restreint l'analyse à une partie du projet, choisie par la valeur d'un attribut.
Par exemple, si chaque exigence de la SRS porte `[Impact] HW` ou `[Impact] SW`, la vue `SW`
montre les seules exigences logicielles et ce qui s'y rattache :

- les exigences de la SRS dont l'attribut `impact` vaut `SW` ;
- leur aval, de proche en proche : composants de la SDS et de la SDD, cas de test, résultats ;
  un composant qui répond à une exigence SW et à une exigence HW est gardé ;
- les éléments dérivés de la SDS ou de la SDD qui portent eux-mêmes `[Impact] SW` ;
- leurs besoins amont, sans les autres exigences de ces besoins.

Les exigences sans attribut `impact` sont écartées, sauf si la case « Retenir les éléments sans
l'attribut » est cochée. Une vue peut avoir plusieurs conditions : sur un même document, elles
doivent toutes être vérifiées ; sur plusieurs documents, la vue garde ce qui est commun aux deux
périmètres.

Sur la vue, tout est recalculé : couverture, anomalies, statuts de vérification et matrice de
conformité. Une exigence matérielle citée par un composant mixte n'apparaît pas dans la vue `SW`,
et cette référence n'y est ni une anomalie ni une couverture. Les besoins amont ne sont qu'un
contexte : la vue ne garde que les liens qui partent de la SRS ou de son aval. Le plan
d'acceptation, qui vérifie les besoins, n'en fait pas partie et n'y signale aucun besoin non
couvert.

Les vues se déclarent dans l'onglet Projet, cadre « Vues filtrées », sous les liens : « Ajouter »
ouvre un formulaire (nom, description, puis document, attribut et expression régulière de chaque
condition). La colonne « Éléments » donne la taille de chaque vue après la dernière analyse. Une
vue mal définie (document ou attribut inconnu, expression invalide) est signalée en avertissement
et ne peut pas être appliquée ; elle n'empêche pas l'analyse.

La liste « Vue » de la barre d'outils choisit la vue affichée, ou « (tout le projet) ». Changer de
vue ne relance pas l'analyse : tous les onglets se mettent à jour aussitôt. La barre d'état
commence alors par « Vue SW : » et le tableau de bord rappelle la vue dans son titre.

Dans le fichier projet, les vues sont sous la clé `views` :

```yaml
views:
  - name: SW
    description: Exigences logicielles
    conditions:
      - {document: SRS, attribute: impact, pattern: "^SW$"}
  - name: HW
    conditions:
      - {document: SRS, attribute: impact, pattern: "^HW$"}
```

En ligne de commande, `reqtrack analyse projet.rqtk.yaml --view SW` analyse la vue ; un rapport
porte sur une vue par la clé `view` de sa spécification ou par l'option `--view` de
`reqtrack report`, et son en-tête l'indique.

## 8. Impact et évolutions

L'onglet Impact part d'un élément (saisie avec complétion, ou « Impact » depuis l'onglet
Éléments). Il affiche l'arbre de ses éléments amont et aval, sur une profondeur réglable
(0 = illimitée).

![Onglet Impact : ce qui dépend de l'exigence EXF-002](captures/14_impact.png)

Pour suivre une évolution des documents :

1. Enregistrez un instantané : menu Outils, « Enregistrer un instantané… ». Il mémorise le
   titre, l'empreinte du texte, les attributs et les références de chaque élément.
2. Les documents évoluent. Ici, le plan d'essais (une copie) a reçu un nouvel essai et un titre
   modifié.
3. Relancez l'analyse, puis comparez avec l'instantané : bouton « Comparer » de l'onglet
   Impact, ou menu Outils.

La comparaison liste les éléments ajoutés, supprimés et modifiés, avec les champs qui ont
changé, puis les éléments impactés, c'est-à-dire en aval d'un élément modifié.

![Comparaison avec un instantané : un essai ajouté, un essai modifié, un résultat impacté](captures/15_comparaison.png)

## 9. Rapports

L'onglet Rapports présente les rapports types et les rapports définis dans le projet. La
colonne « Nature » distingue les rapports conçus (arbre de blocs, § 9.1) des rapports à
sections (§ 9.3). « Générer… » demande le fichier de sortie, ainsi que l'élément ou
l'instantané pour les rapports d'impact et de comparaison. La génération se fait en
arrière-plan, et le rapport s'ouvre ensuite si la case « Ouvrir après génération » est cochée.
Le format (HTML, DOCX ou XLSX) se déduit de l'extension du fichier choisi ; à défaut, c'est
celui du rapport. « Nouveau » et « Modifier » ouvrent le concepteur de rapport ; « Assistant
rapide… » ouvre l'assistant des rapports à sections.

![Onglet Rapports](captures/16_rapports.png)

| Rapport type | Contenu |
|---|---|
| `synthese_couverture` | Documents analysés, couverture par lien, graphe des documents, décompte des dérivées. |
| `matrice_tracabilite` | Matrice de chaque lien. |
| `non_couverts` | Éléments amont non couverts. |
| `anomalies` | Anomalies par sévérité. |
| `liste_elements` | Tous les éléments. |
| `matrice_verification` | Exigence → test → méthode → résultat → verdict → statut. |
| `synthese_vv` | Statuts de vérification par document d'exigences et taux de réussite des plans. |
| `tests_ko` | Tests en échec ou non exécutés. |
| `derivees` | Exigences dérivées et leurs justifications. |
| `impact` | Analyse d'impact d'un élément. |
| `comparaison` | Comparaison avec un instantané. |
| `presentation_documents` | Chaque document comme l'original : titres, puis éléments avec leurs tableaux et leurs images, attributs et statut. |
| `matrice_conformite` | Matrice de conformité : synthèse par niveau, puis niveau attendu, niveau convenu, écart, statut, commentaire et justification de chaque exigence. |
| `fiches_exigences` | Rapport conçu : pour chaque document d'exigences, une fiche par exigence, groupée par section (sources, couverture, statut V&V, contenu, alerte en cas d'échec, tableau des éléments aval). |
| `dossier_verification` | Rapport conçu : pour chaque exigence, ses cas de test, leur verdict et leurs résultats, avec une alerte pour chaque cas en échec ou non exécuté. |

La section « Graphe des documents » (`documents_graph`) donne le tableau des liens et celui
des documents modificateurs ; en HTML, elle montre aussi le graphe. Les listes d'éléments
proposent les colonnes « Section » et « Révisions » et un filtre sur la section.

![Graphe des documents dans la synthèse de couverture HTML](captures/27_graphe_rapport.png)

La section « Présentation du document » (`document`) et le rapport type
`presentation_documents` reproduisent les documents dans leur plan. Dans les autres rapports,
la colonne « Texte » rend aussi les tableaux et les images des exigences Word, en HTML et en
DOCX ; en XLSX, une image devient « [image : texte de remplacement] ».

![Présentation HTML de la spécification de l'exemple](captures/08d_presentation_rapport.png)

### 9.1 Concevoir un rapport

Le concepteur organise graphiquement les éléments capturés : boucles, regroupements, tris,
conditions et mise en page. Il s'ouvre par « Nouveau » ou « Modifier » dans l'onglet Rapports,
ou par le menu Rapports › « Concevoir un rapport… ». Un rapport type modifié est enregistré
comme rapport du projet ; le rapport type reste inchangé. Un rapport à sections s'ouvre
converti en blocs « section prédéfinie », sans perte.

![Concepteur : palette, structure, propriétés et aperçu](captures/29_concepteur.png)

La fenêtre comprend quatre zones :

- **Palette** (à gauche) : les blocs disponibles, par famille.
  - Boucles : documents, éléments d'un document, éléments aval ou amont, cas de test, résultats,
    titres du plan, anomalies, liens, lignes de conformité, valeurs d'un attribut, éléments d'un
    groupe.
  - Conditions : « Si … / Sinon ».
  - Contenu : titre, paragraphe (normal, note, alerte, citation, puce, légende), fiche, tableau,
    contenu de l'élément (texte, tableaux et images), image.
  - Mise en page : section (orientation, saut de page), colonnes, saut de page, sommaire.
  - Sections prédéfinies : les sections des rapports types (couverture, matrice…).
- **Structure** : l'arbre du rapport. Un bloc se glisse depuis la palette, ou se double-clique.
  Lâché en haut ou en bas d'une ligne, il se place avant ou après elle ; lâché au milieu d'une
  boucle ou d'une condition, il va dedans. Une ligne orange montre l'emplacement pendant le
  glissement. La structure se réorganise aussi par glisser-déposer. Les menus « + Ajouter » et
  « Actions » (aussi au clic droit) coupent, copient, collent, dupliquent, suppriment, montent,
  descendent et enveloppent un bloc dans une boucle ou une condition ; raccourcis Suppr,
  Ctrl+C, Ctrl+X, Ctrl+V, Ctrl+D, Ctrl+Z et Ctrl+Y.
- **Propriétés** du bloc choisi. Tout se choisit dans des listes : il n'y a pas de formule à
  écrire. Le bouton « + Champ » insère un champ `{variable.champ}` parmi ceux des variables en
  portée : identifiant, titre, texte, sources, couverture, statut V&V, dérivation, section,
  attributs, nombre d'éléments aval…, ainsi que les champs du projet et du rapport
  (`{project.name}`, `{report.title}`, `{date}`).
- **Aperçu** : le rapport sur les données de la dernière analyse, mis à jour après chaque
  modification. Il se limite aux trois premières itérations de chaque boucle, suivies de
  « … et N autre(s) ». Un clic dans l'aperçu sélectionne le bloc qui a produit ce texte.

![Glisser-déposer d'un bloc de la palette : ligne d'insertion](captures/30_concepteur_glisser.png)

Une boucle parcourt une source et nomme sa variable (`d` pour un document, `e` pour un
élément, `a` pour un élément aval…). Elle peut filtrer (identifiant, titre, texte, attributs,
couverture, statut V&V, dérivation, section), trier sur plusieurs clés, grouper (par section,
document, statut, dérivation ou attribut) et se limiter à N itérations ; un texte « Si vide »
remplace une boucle sans itération. Une boucle groupée parcourt des groupes (`{g.key}`,
`{g.count}`), dont la boucle « Éléments d'un groupe » parcourt les éléments.

Une condition compare un champ à une valeur : est, n'est pas, contient, correspond à une
expression, vide, non vide, supérieur, inférieur, parmi une liste. Plusieurs conditions se
combinent par « toutes » (ET) ou « au moins une » (OU) ; la branche « Sinon » s'affiche sous
la condition.

![Propriétés d'un tableau : lignes aval et colonnes](captures/31_concepteur_tableau.png)

Le tableau parcourt ses lignes comme une boucle ; ses colonnes ont un libellé, une valeur à
champs et une largeur en pourcentage. La case « Couleur des lignes selon le statut » colore
chaque ligne selon sa variable : statut V&V d'un élément, sévérité d'une anomalie, niveau
convenu d'une ligne de conformité ou couverture d'un lien. Une ligne de total peut s'ajouter.
La fiche présente une liste « libellé : valeur » ; une ligne qui nomme une variable dans sa
colonne « Statut » prend la couleur du statut de cette variable.

La racine « Rapport » (ou « Mise en page… ») règle le titre, l'auteur, le logo, le format et
le fichier de sortie, puis la page : format A4, A3 ou Letter, orientation, marges, en-tête et
pied de page (avec `{page}` et `{pages}`), page de garde, sommaire, numérotation des titres
(1, 1.1, 1.1.1), police, taille, couleur d'accent et style des tableaux (grille, bandes ou
sobre).

Un bloc en erreur s'affiche en rouge, avec une infobulle et un message sous les propriétés :
variable hors de portée, champ inconnu, source incompatible (les éléments aval d'un document,
par exemple), expression invalide ou document inconnu. « Vérifier » liste les erreurs et
sélectionne la première. « Enregistrer » (Ctrl+S) ajoute le rapport au projet, en YAML, et
laisse la fenêtre ouverte ; « Fermer » la ferme, après confirmation si le rapport a changé ; « Aperçu HTML » ouvre le rapport complet dans le navigateur ; « Générer… »
le produit dans le format choisi. En XLSX, chaque tableau a sa feuille (une colonne
« Contexte » rappelle le titre qui le précède) et la feuille « Rapport » reprend le reste à plat.

Un rapport conçu s'écrit aussi directement en YAML, dans la clé `reports` du projet :

```yaml
- name: fiches_srs
  title: Fiches des exigences logicielles
  page: {toc: true, numbering: true, template: modeles/modele_reqtrack.docx}
  body:
    - type: loop
      over: elements
      of: SRS
      var: g
      group_by: section
      children:
        - {type: heading, level: 1, text: '{g.key}'}
        - type: loop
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
              rows: {over: downstream, of: e, var: a}
              columns:
                - {label: Identifiant, value: '{a.id}', width: 30}
                - {label: Titre, value: '{a.title}', width: 50}
                - {label: Statut V&V, value: '{a.vstatus}', width: 20}
              empty: Aucun élément aval.
```

![Rapport conçu « fiches_srs » en HTML, avec la page de garde du modèle](captures/34_rapport_concu.png)

### 9.2 Modèle de document de l'entreprise

Un modèle de document Word (`.docx` ou `.dotx`) donne aux rapports la présentation de
l'entreprise :

- sa **première page**, jusqu'au premier saut de page ou de section, sert de page de garde ;
  le reste du modèle ne sert qu'à ses styles ;
- ses **champs** sont remplacés : `{report.title}`, `{report.author}`, `{report.name}`,
  `{project.name}`, `{project.version}`, `{project.description}`, `{date}` et `{documents}`,
  dans la page de garde, ses tableaux et ses zones de texte, et dans les en-têtes et pieds de
  page. Un champ inconnu reste tel quel et est signalé ;
- ses **styles**, polices, couleurs, en-têtes et pieds de page sont repris en DOCX ; la page de
  garde, les couleurs et les polices sont reprises en HTML et en XLSX (feuille « Page de
  garde »). Les fonds de statut des lignes (vérifiée, échec, non exécutée) sont conservés.

Le modèle n'est jamais modifié par REQTRACK : il est lu, puis copié en mémoire. Un rapport dont
le fichier de sortie serait le modèle est refusé.

Dans l'onglet Projet, « Modèle de rapport par défaut » déclare le modèle de tous les rapports
du projet, rapports types compris. « Créer un modèle… » écrit un modèle de départ (page de
garde avec ses champs, styles nommés, en-tête et pied de page) et le déclare ; « Ouvrir »
l'ouvre dans Word pour y mettre le logo, les couleurs et les polices de l'entreprise. Le
résumé indique la page de garde, le nombre de champs, la présence d'un logo, les polices,
la couleur d'accent et le nombre de styles.

![Modèle de rapport par défaut dans l'onglet Projet](captures/32_modele_projet.png)

Dans le concepteur, le groupe « Modèle de document » de la racine choisit le modèle du projet,
un autre modèle ou aucun (présentation REQTRACK), et associe chaque type de bloc à un style du
modèle (titres 1 à 4, paragraphe, note, alerte, citation, puce, légende, tableau, fiche) ; le
choix « auto » reprend le style du même nom, « Heading 1 » ou « Titre 1 ». Tant qu'un modèle
s'applique, le format, les marges, les polices et les couleurs viennent de lui : ces réglages
sont grisés. L'aperçu montre la page de garde du modèle, avec ses champs remplacés et son logo.

![Groupe « Modèle de document » et page de garde dans l'aperçu](captures/33_concepteur_modele.png)

En ligne de commande, `--template FICHIER` remplace le modèle d'un rapport et `--no-template`
produit la présentation REQTRACK.

### 9.3 Assistant rapide

« Assistant rapide… » construit un rapport à sections en quatre étapes.

1. En-tête : nom, titre, auteur, logo, format, fichier de sortie et modèle de document.

   ![Assistant, étape 1 : en-tête](captures/17_assistant_1.png)

2. Sections : choix et ordre des sections parmi les douze types disponibles.

   ![Assistant, étape 2 : sections](captures/18_assistant_2.png)

3. Configuration de chaque section : titre, documents, liens, colonnes (dont les attributs
   `attr:<nom>`), tri, filtres (expressions sur l'identifiant, le titre, le texte et les
   attributs ; couverture ; statut V&V ; dérivation) et options.

   ![Assistant, étape 3 : liste des essais de méthode T](captures/19_assistant_3.png)

4. Récapitulatif : le YAML du rapport, tel qu'il sera enregistré dans le projet, et un aperçu
   HTML ouvert dans le navigateur.

   ![Assistant, étape 4 : récapitulatif YAML](captures/20_assistant_4.png)

« Terminer » ajoute le rapport au projet ; il reste modifiable, duplicable et supprimable
depuis l'onglet Rapports. Voici un rapport HTML produit sur la documentation de REQTRACK :

![Rapport HTML « Synthèse V&V par niveau »](captures/23_rapport_html.png)

Les rapports DOCX ombrent les lignes selon leur statut et passent les matrices en paysage. Les
classeurs XLSX ont une feuille par tableau, avec filtres automatiques et volets figés.

## 10. Résultats de tests

### 10.1 Rapport JUnit vers rapport Markdown

Le menu Outils, « JUnit XML → rapport Markdown… » convertit le rapport JUnit d'un outil de
test (pytest, Maven, CTest…) en rapport de test lisible et capturable. L'expression
« Identifiants des cas de test » retrouve les identifiants des cas dans les noms et les
propriétés des cas JUnit. Pour chaque identifiant, le rapport produit contient :

```text
[Test] ESSAI-03 : Purge de l'historique

[Resultat] FAIL

[Justification] Échec : purge incomplète (essais.supervision::test_purge)
```

Un identifiant est `PASS` si tous ses cas JUnit ont réussi. Il est `FAIL` dès qu'un cas a
échoué, est en erreur ou n'a pas été exécuté ; la justification reprend alors les messages des
cas. Les titres sont repris des plans de test du projet analysé. Le fichier de sortie ne peut
pas être un document du projet, et il n'est remplacé que si la case « Remplacer le fichier
existant » est cochée.

![Conversion JUnit → Markdown](captures/21_junit.png)

### 10.2 Rapports de test, documents modificateurs des plans

Le rapport ainsi produit se déclare dans le projet comme document de rôle `résultat`, de
préférence **modificateur** du plan qu'il complète : liste « Document modifié » du dialogue de
document, ou clé `modifies` du YAML. Seuls les résultats y sont capturés.

- Chaque bloc du rapport (`[Test]`, `[Resultat]`, `[Justification]`) complète le cas de même
  identifiant du plan.
- Les attributs du bloc (`verdict`, `justification`) s'ajoutent à ceux du cas, sans modifier
  ceux du plan.
- Un rapport modificateur n'a pas besoin de lien.

![Onglet Projet de la documentation de REQTRACK : colonne « Modifie »](captures/22_projet_docs.png)

### 10.3 Balise et réponses du verdict

Le type standard `RAPPORT_TEST_BALISE` lit le verdict sur la ligne `[Résultat] réponse`. La
balise et les réponses admises sont des **paramètres du document** : dans l'onglet Projet,
sélectionner le rapport, puis « Paramètres… ». Chaque rapport choisit ainsi les siennes, sans
copier le type.

| Paramètre | Rôle | Valeur par défaut |
|---|---|---|
| `balise_resultat` | Balise du verdict, sans crochets | `[Résultat]`, `[Resultat]`, `[RésultatGlobal]` et `[Résultat global]` |
| `succes` | Réponses qui valent réussite | `PASS\|OK` |
| `echec` | Réponses qui valent échec | `FAIL\|KO` |
| `non_execute` | Réponses qui valent non exécuté | `NE` |
| `non_applicable` | Réponses qui valent non applicable | `NA` |

Les réponses d'une liste sont séparées par `|` ; une liste vide n'admet aucune réponse. Une
réponse peut comporter plusieurs mots (« Non conforme ») ; la casse et les espaces répétés
sont ignorés, et « NC » ne se confond pas avec « C ». Ces valeurs sont des expressions
régulières : un caractère spécial (`.`, `(`, `+`…) s'écrit précédé de `\`. Par exemple, pour
une recette client :

```text
[Test] TA-012 : Démarrage à distance
[RésultatGlobal] Non conforme
[Justification] Délai de 4 s au lieu de 2 s.
```

avec `succes` = `Conforme|C`, `echec` = `Non conforme|NC|NOK` et `non_applicable` = `N/A`.

![Paramètres d'un rapport de test balisé : balise RésultatGlobal et réponses admises](captures/22b_parametres_rapport.png)

Dans le fichier projet, les mêmes réglages s'écrivent :

```yaml
- alias: RECETTE
  path: recette_client.docx
  type: RAPPORT_TEST_BALISE
  modifies: PTA
  params: {identifiant: 'TA-\d{3}', balise_resultat: RésultatGlobal,
           succes: 'Conforme|C', echec: 'Non conforme|NC|NOK', non_applicable: N/A}
```

La vérification `VERDICT_RECONNU` signale un verdict absent ou une réponse non admise (par
exemple « Peut-être »), en rappelant les réponses admises. Une réponse non admise compte comme
« non exécuté ». `JUSTIFICATION_ECHEC` exige une justification pour toute réponse qui vaut
échec (« NC », « Non conforme », « NOK »…).

Si la ligne du verdict a une autre forme que `[balise] réponse`, par exemple « Verdict global :
Conforme », l'expression de l'attribut `verdict` se change par « Adapter le type… » du rapport
(section 4.3), pour ce rapport seul.

Le statut de vérification des exigences se calcule ensuite à partir de ces résultats, puis se
propage vers l'amont : SDD → SDS → SRS → besoin. Ce statut vaut :

- vérifiée ;
- en échec ;
- non exécutée ;
- non testée.

Dans l'onglet Éléments, le détail d'un cas liste les blocs « Complété par ».

L'exemple `examples/demo` illustre l'autre mode : les résultats JUnit y sont capturés
directement et reliés au plan par un lien `résultat`.

## 11. Ligne de commande

Toutes les fonctions d'analyse et de rapport existent en ligne de commande, pour
l'intégration continue :

| Commande | Rôle |
|---|---|
| `reqtrack analyse PROJET [--no-cache] [--fail-on error\|warning\|info\|never] [--view VUE]` | Vérifications actives et désactivées, couverture par lien, documents modificateurs et anomalies ; `--view` limite l'analyse à une vue filtrée (section 7.10). |
| `reqtrack report PROJET --preset NOM -o SORTIE [--param clé=valeur]` | Rapport type ; `--spec FICHIER` ou `--name NOM` pour un rapport personnalisé ou conçu ; `--format` impose le format ; `--template FICHIER` ou `--no-template` remplace le modèle de document ; `--view VUE` produit le rapport sur une vue filtrée. |
| `reqtrack presets` | Liste des rapports types. |
| `reqtrack library [PROJET]` | Bibliothèques du projet puis bibliothèque standard : types, paramètres, vérifications, noms masqués. |
| `reqtrack init FICHIER` | Modèle de projet commenté. |
| `reqtrack junit2md XML -o SORTIE --id-pattern REGEX --project PROJET` | Conversion JUnit → rapport Markdown. |
| `reqtrack snapshot PROJET -o FICHIER` | Instantané. |
| `reqtrack diff PROJET INSTANTANÉ` | Comparaison avec un instantané. |
| `reqtrack gui [PROJET]` | Interface graphique. |
| `reqtrack --version` | Version de REQTRACK, celle de la boîte Aide › À propos. |

Codes de sortie :

- 0 : succès ;
- 1 : au moins une anomalie atteint le seuil `--fail-on` ;
- 2 : erreur de projet ou d'utilisation.

Par exemple, l'étape suivante d'une chaîne d'intégration continue échoue dès qu'une anomalie
d'erreur apparaît :

```bash
reqtrack analyse projet.rqtk.yaml --fail-on error
```

## 12. Dépannage

| Symptôme | Cause et solution |
|---|---|
| « écriture refusée : ce fichier est un document source du projet… » | La sortie demandée (rapport, conversion, instantané) est un document déclaré du projet, ou d'un projet voisin. Choisissez un autre fichier : REQTRACK ne modifie jamais les documents. |
| Aucun élément capturé dans un document | Ouvrez le type de document, page Essai, ou le testeur regex avec « Extraire comme » : le texte affiché est celui que voient les expressions. Vérifiez les options (`style_prefix` pour Word), les lignes ignorées et l'option `MULTILINE` pour `^` et `$`. |
| Voyant rouge devant une expression | Expression invalide : le message indique l'erreur et sa position. Le type ne peut pas être validé tant qu'elle n'est pas corrigée. |
| PDF lu sans texte | Le PDF est une image numérisée : il doit d'abord passer par une reconnaissance de caractères (OCR), hors de REQTRACK. |
| « Le module … est requis » ou « Aucun moteur PDF disponible » | Une bibliothèque optionnelle manque. Installez-la avec la commande `pip` indiquée ; seul le format concerné est indisponible. |
| Résultats qui ne reflètent pas une modification | Le cache est invalidé par la date et la taille de chaque document, et par ses règles de capture. En cas de doute, cochez « Sans cache ». |
| Référence inconnue ou résultat obsolète | Un identifiant cité n'existe pas, ou cite un indice de révision antérieur (`_a` alors que l'élément est à `_b`). Corrigez le document source ou mettez à jour le résultat. |
| Interface d'aspect ancien, menu de thèmes réduit au thème standard | La bibliothèque ttkbootstrap manque ou n'a pas pu être chargée (avertissement dans le journal). Installez-la avec `pip install ttkbootstrap` ; l'exécutable Windows l'inclut. |
| « Erreur inattendue de l'interface » | Une action de l'interface a échoué. Le message résume l'erreur ; sa trace complète est dans le journal. Joignez ce journal à votre signalement. |
| Diagnostic détaillé | Menu Aide, « Ouvrir le journal » (`reqtrack.log` dans le répertoire de configuration) ; option `--verbose` en ligne de commande. |
