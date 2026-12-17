# REQTRACK — Plan de tests unitaires (PTU)

| Référence | PTU_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document vérifié | SDD_REQTRACK |
| Rapport associé | RTU_REQTRACK (généré depuis le rapport JUnit) |
| Statut | Projet — en relecture |

## 1. Objet et stratégie

Ce plan décrit les tests unitaires de REQTRACK, qui vérifient chaque exigence de conception détaillée de SDD_REQTRACK au niveau des fonctions et des classes, isolément (dépendances remplacées par des objets factices lorsque nécessaire). Les cas de méthode T sont réalisés par des fonctions pytest de `tests/unit/` dont le nom contient l'identifiant du cas (`test_TU_REQTRACK_NNNN_x_…`) ; un cas peut être réalisé par plusieurs fonctions, son verdict étant FAIL si l'une échoue ou n'est pas exécutée. Le rapport RTU_REQTRACK est produit par `reqtrack junit2md`.

## 2. Environnement

Python 3.12, pytest, pytest-cov, reportlab (génération de PDF), Xvfb pour les cas portant sur l'IHM. Les fichiers de test sont générés dans des répertoires temporaires par les fixtures de `tests/conftest.py`.

## 3. Cas de test

[Test] TU_REQTRACK_0010_a : Import paresseux des dépendances

[Source] SDD_REQTRACK_NFR_0020_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Appeler `require` sur un module existant puis inexistant ; appeler `pdf_backend` en simulant l'absence de pdfplumber puis des deux moteurs.

[Résultat attendu] Module retourné ; `MissingDependencyError` mentionnant `pip install` ; moteur `pypdf` puis erreur.

[Test] TU_REQTRACK_0020_a : Ouverture de fichier et répertoire de configuration

[Source] SDD_REQTRACK_NFR_0030_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Simuler chaque plate-forme (`sys.platform`, `os.startfile`, `subprocess.Popen` remplacés) et appeler `open_file` et `config_dir`.

[Résultat attendu] Commande et chemin attendus pour Windows, macOS et Linux, avec et sans `XDG_CONFIG_HOME`.

[Test] TU_REQTRACK_0030_a : Fonction de traduction

[Source] SDD_REQTRACK_NFR_0040_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Appeler `tr` avec une clé existante et ses paramètres, puis avec une clé inconnue.

[Résultat attendu] Message formaté ; clé inconnue retournée entre chevrons sans exception.

[Test] TU_REQTRACK_0040_a : Lecture et écriture des textes

[Source] SDD_REQTRACK_NFR_0050_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Lire des fichiers UTF-8 avec BOM, cp1252, fins de ligne CRLF ; écrire un YAML accentué.

[Résultat attendu] Texte décodé, BOM retiré, fins de ligne `\n` ; YAML contenant les accents non échappés.

[Test] TU_REQTRACK_0050_a : Hiérarchie d'exceptions

[Source] SDD_REQTRACK_NFR_0060_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Instancier chaque exception avec ses attributs.

[Résultat attendu] Toutes dérivent de `ReqtrackError` et exposent leurs attributs dans le message.

[Test] TU_REQTRACK_0060_a : Inspection de l'organisation du code et des tests

[Source] SDD_REQTRACK_NFR_0010_a, SDD_REQTRACK_NFR_0070_a

[Méthode] I

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Comparer l'arborescence et `pyproject.toml` à la conception ; vérifier le nommage des tests et les fixtures ; exécuter `python -m reqtrack --help` ; charger le paquet sous une version de Python simulée antérieure à 3.12.

[Résultat attendu] Conformité de l'arborescence, du point d'entrée, du chargement des extensions et des conventions de test ; sous un Python trop ancien, arrêt immédiat avec un message qui donne la version requise et la version utilisée.

[Test] TU_REQTRACK_0070_a : Texte source et localisation

[Source] SDD_REQTRACK_FR_0010_a, SDD_REQTRACK_FR_0110_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Construire un `TextSource` par `TextBuilder` ; appeler `locate` en début, milieu et fin de segment ; enregistrer un extracteur factice et le retrouver par nom et par extension ; demander une extension inconnue et un fichier absent.

[Résultat attendu] Localisations exactes ; extracteur retrouvé ; `ExtractionError` dans les deux derniers cas.

[Test] TU_REQTRACK_0080_a : Règles et compilation

[Source] SDD_REQTRACK_FR_0020_a, SDD_REQTRACK_FR_0160_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Sérialiser et relire chaque classe de règle et `DocType` ; compiler des types valides et invalides (syntaxe, groupes manquants).

[Résultat attendu] Aller-retour identique ; drapeaux combinés ; `RuleError` portant type, règle et position.

[Test] TU_REQTRACK_0090_a : Classes Projet et Élément

[Source] SDD_REQTRACK_FR_0030_a, SDD_REQTRACK_FR_0040_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Construire un projet et des éléments ; appeler `document`, `upstream_links`, `downstream_links`, `resolve_path`, `key`, `attr`.

[Résultat attendu] Valeurs retournées conformes.

[Test] TU_REQTRACK_0100_a : Chargement, enregistrement et schéma YAML

[Source] SDD_REQTRACK_FR_0050_a, SDD_REQTRACK_FR_0060_a, SDD_REQTRACK_FR_0100_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Charger un projet complet, puis des projets mal typés ; enregistrer avec des documents dans et hors du répertoire du projet ; charger un projet utilisant la forme abrégée des expressions ; simuler une erreur d'écriture.

[Résultat attendu] Objets conformes ; `ProjectError` avec chemin de clé ; chemins relatifs uniquement pour les documents internes ; forme abrégée acceptée ; fichier d'origine intact en cas d'erreur.

[Test] TU_REQTRACK_0110_a : Validation du projet

[Source] SDD_REQTRACK_FR_0070_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Valider un projet présentant chacun des défauts contrôlés.

[Résultat attendu] Un `ValidationIssue` par défaut avec chemin de clé et message.

[Test] TU_REQTRACK_0120_a : Bibliothèque de types et préférences

[Source] SDD_REQTRACK_FR_0080_a, SDD_REQTRACK_FR_0090_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Exporter puis importer des types avec conflit de nom ; lire des préférences absentes, invalides, puis enregistrer 12 projets récents.

[Résultat attendu] Types identiques, renommage en cas de conflit ; valeurs par défaut ; 10 récents conservés.

[Test] TU_REQTRACK_0130_a : Extracteur DOCX

[Source] SDD_REQTRACK_FR_0120_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Extraire un DOCX généré contenant paragraphes, tableau avec cellules fusionnées, tableau imbriqué, en-tête et pied, avec chaque combinaison d'options.

[Résultat attendu] Ordre, dédoublonnage des cellules fusionnées, numérotation, styles et préfixes conformes.

[Test] TU_REQTRACK_0140_a : Extracteur PDF

[Source] SDD_REQTRACK_FR_0130_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Extraire un PDF généré avec chaque moteur, et un PDF comportant une page vide.

[Résultat attendu] Lignes et localisations (page, ligne) conformes ; avertissement pour la page vide.

[Test] TU_REQTRACK_0150_a : Extracteur texte

[Source] SDD_REQTRACK_FR_0140_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Extraire un fichier Markdown de lignes connues.

[Résultat attendu] Texte identique ; numéros de ligne à partir de 1.

[Test] TU_REQTRACK_0160_a : Extracteur JUnit

[Source] SDD_REQTRACK_FR_0150_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Extraire des rapports à racine `testsuites` et `testsuite` contenant les quatre verdicts, un message et des propriétés.

[Résultat attendu] Lignes normalisées conformes au format décrit.

[Test] TU_REQTRACK_0170_a : Prétraitement

[Source] SDD_REQTRACK_FR_0170_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Appliquer des lignes ignorées et des bornes de zone (présentes, absentes, fin avant début).

[Résultat attendu] Texte filtré attendu ; `locate` exact après filtrage ; bornes absentes sans effet.

[Test] TU_REQTRACK_0180_a : Découpage

[Source] SDD_REQTRACK_FR_0180_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Découper un texte avec et sans règle de fin, avec un élément final, avec des groupes `title` absents.

[Résultat attendu] Blocs, identifiants et titres attendus.

[Test] TU_REQTRACK_0190_a : Références et attributs

[Source] SDD_REQTRACK_FR_0190_a, SDD_REQTRACK_FR_0200_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Appliquer des règles `ref`, `refs` avec et sans expression d'élément, attributs simples, multiples et découpés, sur des blocs contenant doublons et valeurs vides.

[Résultat attendu] Références dédoublonnées dans l'ordre avec règle et nature ; attributs conformes.

[Test] TU_REQTRACK_0200_a : Cache de capture

[Source] SDD_REQTRACK_FR_0210_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Écrire puis relire le cache ; modifier la date du fichier, le type ; corrompre le fichier de cache.

[Résultat attendu] Relecture identique ; `None` après modification ; fichier corrompu ignoré puis réécrit.

[Test] TU_REQTRACK_0210_a : Index et cycles de documents

[Source] SDD_REQTRACK_FR_0220_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Construire un graphe avec doublons et avec un cycle de trois documents.

[Résultat attendu] Premier élément indexé, doublons listés ; cycle retourné.

[Test] TU_REQTRACK_0220_a : Résolution des références

[Source] SDD_REQTRACK_FR_0230_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Résoudre des références de natures différentes, inconnues et obsolètes.

[Résultat attendu] Statuts, identifiant courant et arêtes conformes ; aucune résolution hors des liens de même nature.

[Test] TU_REQTRACK_0230_a : Couverture et dérivés

[Source] SDD_REQTRACK_FR_0240_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Calculer la couverture d'un lien partiel, d'un lien à document amont vide, et les dérivés.

[Résultat attendu] Totaux, listes et taux attendus ; taux 1.0 pour un amont vide.

[Test] TU_REQTRACK_0240_a : Vérifications intégrées

[Source] SDD_REQTRACK_FR_0250_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Exécuter les vérifications intégrées sur un graphe présentant chaque défaut ; enregistrer une vérification factice.

[Résultat attendu] Une anomalie par défaut avec code et sévérité prévus, triées ; vérification factice exécutée.

[Test] TU_REQTRACK_0250_a : Vérifications déclaratives

[Source] SDD_REQTRACK_FR_0260_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Exécuter chaque type avec des éléments conformes et non conformes, `attribute_consistency` en modes `subset` et `intersect`, et une vérification levant une exception.

[Résultat attendu] Anomalies uniquement pour les non conformes ; anomalie `check_failure` pour l'exception.

[Test] TU_REQTRACK_0260_a : Verdicts, statut des tests et tests sans résultat

[Source] SDD_REQTRACK_FR_0270_a, SDD_REQTRACK_FR_0290_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Évaluer des valeurs de verdict variées ; retenir un résultat parmi plusieurs avec et sans dates ; lister les tests sans résultat.

[Résultat attendu] Verdicts conformes, NOT_RUN par défaut ; résultat le plus récent puis le dernier ; liste attendue.

[Test] TU_REQTRACK_0270_a : Statut de vérification et propagation

[Source] SDD_REQTRACK_FR_0280_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Calculer les statuts pour chaque combinaison de verdicts, avec et sans propagation, y compris avec un cycle.

[Résultat attendu] Statuts conformes à la table de priorité ; propagation correcte ; terminaison en présence d'un cycle.

[Test] TU_REQTRACK_0280_a : Parcours d'impact

[Source] SDD_REQTRACK_FR_0300_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Parcourir l'aval et l'amont d'un élément avec et sans profondeur maximale, sur un graphe à chemins multiples.

[Résultat attendu] Arbres et listes attendus, sans doublon.

[Test] TU_REQTRACK_0290_a : Instantané et comparaison

[Source] SDD_REQTRACK_FR_0310_a, SDD_REQTRACK_FR_0320_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Créer, enregistrer et relire un instantané ; comparer après ajout, suppression et modification de chaque champ ; modifier uniquement des espaces.

[Résultat attendu] Instantané conforme ; différences et impacts attendus ; modification d'espaces non détectée.

[Test] TU_REQTRACK_0300_a : Orchestrateur

[Source] SDD_REQTRACK_FR_0330_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Analyser un petit projet avec fonction de progression ; annuler ; analyser un projet invalide.

[Résultat attendu] Séquence de progression conforme ; `AnalysisCancelled` ; `ProjectError` ; `AnalysisResult` gelé.

[Test] TU_REQTRACK_0310_a : Spécification, constructeurs et rapports types

[Source] SDD_REQTRACK_FR_0340_a, SDD_REQTRACK_FR_0350_a, SDD_REQTRACK_FR_0360_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Sérialiser une spécification ; construire chaque type de section avec filtres et tris ; obtenir chaque rapport type paramétré.

[Résultat attendu] Aller-retour identique ; lignes, colonnes et statuts attendus ; rapports types complets.

[Test] TU_REQTRACK_0320_a : Rendus et génération

[Source] SDD_REQTRACK_FR_0370_a, SDD_REQTRACK_FR_0380_a, SDD_REQTRACK_FR_0390_a, SDD_REQTRACK_FR_0400_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Rendre un `ReportData` contenant caractères spéciaux, statuts et section matrice dans chaque format ; relire les fichiers ; générer avec format déduit de l'extension.

[Résultat attendu] HTML échappé et autonome ; DOCX avec titres, tableaux et ombrages ; XLSX avec feuilles uniques, filtres, volets figés ; format déduit correctement.

[Test] TU_REQTRACK_0330_a : Conversion JUnit

[Source] SDD_REQTRACK_FR_0410_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Convertir un rapport contenant des identifiants dans les noms et les propriétés, en double, avec chaque verdict, avec gabarit par défaut et personnalisé.

[Résultat attendu] Contenu Markdown attendu, trié, avec règles de priorité des verdicts.

[Test] TU_REQTRACK_0340_a : Analyse des arguments et codes de sortie

[Source] SDD_REQTRACK_FR_0420_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Appeler `cli.main` avec chaque sous-commande et des arguments invalides.

[Résultat attendu] Actions appelées avec les bons paramètres ; codes 0, 1, 2 ; messages d'erreur sur la sortie d'erreur.

[Test] TU_REQTRACK_0350_a : Application et exécuteur d'analyse

[Source] SDD_REQTRACK_FR_0430_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Sous Xvfb, instancier `App`, vérifier menus et barre d'état ; exécuter `AnalysisWorker` avec un analyseur factice émettant progression, fin, erreur ; annuler ; invoquer un bouton dont le rappel lève une exception, puis recommencer avec un affichage d'erreur lui-même défaillant. Réduire la fenêtre principale sous la hauteur demandée par l'onglet affiché, faire défiler par l'ascenseur et par la molette (au-dessus d'un bouton, puis d'une liste), changer d'onglet, puis agrandir la fenêtre.

[Résultat attendu] Messages reçus dans l'ordre par `_poll` ; barre de progression et état mis à jour ; annulation transmise ; l'exception du rappel est journalisée avec sa trace et affichée par le message « Erreur inattendue de l'interface », et un affichage défaillant est seulement journalisé ; ascenseur à droite de la fenêtre, affiché seulement quand le contenu dépasse ; contenu à la largeur de la fenêtre et au moins à sa hauteur ; molette au-dessus d'une liste : seule la liste défile.

[Test] TU_REQTRACK_0360_a : Éditeurs

[Source] SDD_REQTRACK_FR_0440_a, SDD_REQTRACK_FR_0450_a, SDD_REQTRACK_FR_0460_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Sous Xvfb, ajouter et supprimer documents, liens, types et vérifications par les méthodes des onglets ; saisir des expressions valides et invalides dans `RegexField` ; valider l'éditeur. Appeler la façade réelle `Dialogs` avec les commandes Tcl `tk_getOpenFile` et `tk_getSaveFile` remplacées par des enregistreurs, sans puis avec filtre et dossier ; actionner chaque sélecteur de fichier (« Ajouter » et « … » des documents, JUnit → Markdown, essai d'un type, chargement du testeur regex, paramètre chemin, logo et sortie de l'assistant). Ouvrir chaque liste déroulante du formulaire des liens, puis une liste d'un autre dialogue. Afficher l'éditeur de type à 980 × 720, puis le réduire à 980 × 460, afficher ses pages « Général », « Références » et « Attributs », choisir le dernier attribut, puis saisir une expression invalide. Dans chaque liste de règles (lignes ignorées, références, attributs, paramètres) : dupliquer une règle deux fois ; modifier une règle puis choisir une autre ligne sans « Appliquer » ; saisir une modification invalide puis choisir une autre ligne ; ajouter une règle depuis une ligne modifiée ; double-cliquer une ligne ; valider l'éditeur avec une modification valide non appliquée, puis avec une modification invalide ; afficher un formulaire vierge.

[Résultat attendu] Modèle de projet mis à jour ; voyant et message conformes ; validation refusée si expression invalide ; aucune option vide transmise au sélecteur, un abandon rend une chaîne vide ; chaque sélecteur reçoit son titre, son dossier initial (dossier du projet ou du fichier courant) et son filtre, celui des documents couvrant toutes les extensions des extracteurs enregistrés et « Tous les fichiers » ; le chemin choisi est enregistré relatif au projet ; listes des liens placées au-dessus de leur champ, dessous faute de place au-dessus ; les autres listes s'ouvrent dessous ; six pages dans l'éditeur, pages « Références » et « Attributs » sans ascenseur à 980 × 720 ; à 980 × 460, pages à ascenseur, formulaire de l'attribut choisi amené en vue, zone de défilement agrandie par le message d'erreur ; copies nommées `<nom>_copie` puis `<nom>_copie_2`, placées juste après l'original, sélectionnées, nom sous le focus ; modification gardée au changement de ligne et par OK ; modification invalide signalée, ancienne ligne resélectionnée, OK refusé sur la page de la liste ; « Ajouter » laisse l'original intact ; double clic : focus dans le champ Expression ; formulaire vierge sans message d'erreur.

[Test] TU_REQTRACK_0370_a : Vues d'analyse

[Source] SDD_REQTRACK_FR_0470_a, SDD_REQTRACK_FR_0480_a, SDD_REQTRACK_FR_0490_a, SDD_REQTRACK_FR_0500_a, SDD_REQTRACK_FR_0510_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Sous Xvfb, rafraîchir chaque onglet avec un `AnalysisResult` connu ; appliquer filtres et tris ; faire défiler la matrice ; calculer les niveaux du V. Dans chaque vue qui présente des éléments (Éléments et son panneau, Document, Couverture, Anomalies, Impact et comparaison, Conformité et justification, essai d'un type), sélectionner plusieurs lignes, dont une sans identifiant, et copier par Ctrl+C puis par le menu contextuel ; dans la matrice, ouvrir le menu d'une cellule et d'un en-tête. Ctrl-cliquer sur le signe d'ouverture d'un nœud de premier niveau de l'onglet Couverture, puis d'un nœud imbriqué, puis à nouveau ; Ctrl-cliquer hors du signe ; Ctrl-cliquer dans le concepteur de rapport. Dans l'onglet Anomalies, cliquer une ligne puis Maj-cliquer une autre, vers le bas puis vers le haut, Ctrl-cliquer une ligne de la plage ; copier par Ctrl+C, puis, après un tri, tout sélectionner (Ctrl+A) et copier avec les en-têtes ; ouvrir le menu contextuel sur une sélection multiple, puis sur une ligne seule, et sur une liste vide ; copier de même les anomalies du panneau de l'onglet Éléments ; copier des lignes dont une valeur contient une tabulation ou un saut de ligne.

[Résultat attendu] Contenus des arbres, cellules dessinées limitées à la zone visible, niveaux et positions des boîtes conformes. Le presse-papiers contient les identifiants sélectionnés dans l'ordre d'affichage, un par ligne, sans doublon ni ligne sans identifiant ; l'article du menu donne leur nombre et la barre d'état confirme la copie ; le menu de la matrice propose l'identifiant amont, l'identifiant aval et les deux. Le Ctrl-clic sur le signe déplie le nœud, ses voisins et tous leurs descendants, nœuds remplis à l'ouverture compris, puis les replie ; hors du signe, il bascule seulement la sélection ; le concepteur retient les blocs repliés. Le Maj-clic sélectionne la plage qui va de la dernière ligne cliquée à la ligne visée, dans les deux sens, et le Ctrl-clic en retire une ligne. Le presse-papiers contient les lignes complètes sélectionnées, dans l'ordre d'affichage, colonnes séparées par des tabulations, précédées de la ligne des libellés de colonnes sans flèche de tri quand elle est demandée ; tabulations et sauts de ligne des valeurs y sont remplacés par une espace. Le menu propose « Copier les lignes (N) » (Ctrl+C), « Copier avec les en-têtes », la copie des identifiants et « Tout sélectionner » (Ctrl+A), grisés sur une liste vide ; la barre d'état confirme le nombre de lignes copiées.

[Test] TU_REQTRACK_0380_a : Testeur regex et assistant de rapport

[Source] SDD_REQTRACK_FR_0520_a, SDD_REQTRACK_FR_0530_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Sous Xvfb, saisir une expression à groupes nommés dans le testeur ; ouvrir le menu « Charger un document », y charger un document déclaré du projet, puis un fichier par « Autre fichier… » ; parcourir les quatre étapes de l'assistant par programme.

[Résultat attendu] Étiquettes de surlignage par groupe et liste des correspondances conformes ; menu listant chaque document déclaré (fichier introuvable désactivé) puis « Autre fichier… » ; document déclaré extrait avec l'extracteur et les options de son type concret, « Extraire comme » renseigné, document inchangé ; `ReportSpec` attendu ajouté au projet.

[Test] TU_REQTRACK_0390_a : Algorithme de classification de dérivation

[Source] SDD_REQTRACK_FR_0540_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Appeler `classify_derivation` sur un graphe factice couvrant chaque combinaison (référence résolue, obsolète, inconnue ; marqueur ; justification présente, vide, absente), un document sans lien amont et un type sans option de dérivation ; lire `derivation_counts`.

[Résultat attendu] Classes conformes à l'ordre des règles (une référence inconnue seule ne rend pas l'élément tracé) ; `None` pour le document sans amont ; décomptes exacts.

[Test] TU_REQTRACK_0400_a : Journalisation

[Source] SDD_REQTRACK_NFR_0080_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; répertoire de configuration redirigé vers un répertoire temporaire.

[Procédure] Configurer le journal avec et sans mode verbeux ; analyser un petit projet comportant un document absent ; lire le fichier journal.

[Résultat attendu] Niveau conforme ; fichier `reqtrack.log` créé avec rotation configurée ; étapes, documents (durée, nombre d'éléments, cache) et trace de l'exception journalisés.

[Test] TU_REQTRACK_0410_a : Garde d'écriture

[Source] SDD_REQTRACK_NFR_0090_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py`.

[Procédure] Protéger des chemins (absolus, relatifs, via lien symbolique) ; appeler `is_protected`, `check_writable` et `open_output` sur des chemins protégés, existants et nouveaux, avec et sans écrasement ; appeler `protect_project` sur un projet ; appeler `compat.write_text` sur un chemin protégé.

[Résultat attendu] `ProtectedPathError` pour tout chemin protégé, quelle que soit sa forme, et pour un fichier existant sans écrasement ; écriture réalisée sinon ; ensemble protégé égal aux chemins des documents du projet.

[Test] TU_REQTRACK_0420_a : Documents modificateurs

[Source] SDD_REQTRACK_FR_0550_a, SDD_REQTRACK_FR_0560_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel pour le volet IHM.

[Procédure] Analyser un mini-projet dont deux rapports modifient un plan (bloc exact, bloc à l'indice antérieur, bloc inconnu, cas complété deux fois, attribut masqué) ; réappliquer les modificateurs ; reconstruire le graphe sans le second rapport ; contrôler la V&V, les vérifications sur les blocs, un cas sans bloc, la validation des quatre déclarations invalides et l'aller-retour YAML de `modifies` ; dans l'IHM, éditer les documents (colonne, dialogue, refus de lien, renommage, suppression), lire le détail d'un cas, l'onglet Éléments et la boîte du cycle en V.

[Résultat attendu] Statuts `resolved`, `obsolete`, `unknown` et avertissements correspondants ; surcouche du dernier bloc sans altération des attributs capturés, hors égalité et sérialisation, identique après réapplication ; résultat retenu par date ; vérifications appliquées aux blocs ; erreurs de validation sur les clés attendues ; `modifies` conservé ; affichages IHM conformes.
[Test] TU_REQTRACK_0430_a : Texte des paragraphes DOCX et révisions

[Source] SDD_REQTRACK_FR_0570_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; paragraphes construits en XML WordprocessingML ; DOCX des essais et de l'exemple, lus sans modification.

[Procédure] Calculer le texte, en versions `final` et `original`, de paragraphes comportant des passages, tabulations, sauts de ligne, liens, contrôles de contenu, champs simples, insertions, suppressions et déplacements, avec et sans auteur ni date ; comparer le texte calculé et `Paragraph.text` sur tous les DOCX sans révision ; extraire un DOCX révisé avec l'option `revisions` absente, `final`, `original` et invalide.

[Résultat attendu] Texte conforme à chaque version ; révisions de nature, auteur, date et étendue attendues, étendue nulle pour une révision exclue ; texte identique à `Paragraph.text` sans révision ; version `final` par défaut ; option invalide refusée à la validation du type.

[Test] TU_REQTRACK_0440_a : Titres et sections

[Source] SDD_REQTRACK_FR_0580_a, SDD_REQTRACK_FR_0590_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; DOCX à styles de titre français et anglais et à niveaux hiérarchiques ; PDF à signets ; Markdown à titres.

[Procédure] Construire un texte avec titres et révisions par `TextBuilder` ; extraire les titres des DOCX (styles, niveaux hiérarchiques, numérotation automatique) et des signets PDF (pypdf puis repli pdfminer) ; choisir les titres d'un type sans règle, avec expression (`level`, `number`, `hashes`), avec motif de style et avec niveau maximal ; calculer la section de positions avant, dans et après des titres imbriqués ; capturer des éléments, relire et réécrire le cache ; analyser un projet comportant un DOCX révisé.

[Résultat attendu] Positions absolues et ordonnées ; titres et niveaux attendus pour chaque format et chaque règle ; chemin « numéro intitulé › … » correct, vide avant le premier titre ; section et révisions de chaque élément conservées par le cache ; anomalie `doc_revisions` d'information avec nombre, auteurs et version ; règle de structure invalide refusée à la validation.

[Test] TU_REQTRACK_0450_a : Données de la vue d'ensemble

[Source] SDD_REQTRACK_FR_0600_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; mini-projets analysés en chaîne, en losange, avec cycle et avec document modificateur.

[Procédure] Calculer `dashboard_data` ; calculer `graph_layout` avec et sans résultat d'analyse ; produire `graph_svg` pour des alias comportant `<&>"` et relire le SVG comme XML.

[Résultat attendu] Décomptes égaux à ceux du résultat d'analyse ; niveaux par plus long chemin, cycle rompu sans erreur, modificateur placé sous le document modifié ; ordre des couches réduisant les croisements du losange ; arêtes pointillées pour les modificateurs ; SVG bien formé, textes échappés, sans ressource externe.

[Test] TU_REQTRACK_0460_a : Section graphe des documents, colonnes section et révisions

[Source] SDD_REQTRACK_FR_0620_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; mini-projet analysé comportant un modificateur, des sections et des révisions.

[Procédure] Construire la section `documents_graph` et la rendre dans les trois formats ; construire une section `elements` avec les colonnes `section` et `revisions` et le filtre `section_regex` ; relire les fichiers produits.

[Résultat attendu] Tableaux des liens et des modificateurs complets ; figure SVG présente dans le HTML seulement ; colonnes renseignées ; filtre appliqué ; expression invalide signalée par `spec_errors`.

[Test] TU_REQTRACK_0470_a : Onglets Tableau de bord et Graphe des documents

[Source] SDD_REQTRACK_FR_0610_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; mini-projet analysé.

[Procédure] Afficher le tableau de bord avant et après l'analyse ; activer chaque zone cliquable ; afficher le graphe, cliquer un nœud puis une arête, glisser un nœud, enregistrer et relire les préférences, demander la disposition automatique ; lire la colonne Section et le détail d'un élément révisé.

[Résultat attendu] Valeurs affichées égales à `dashboard_data` ; chaque clic ouvre l'onglet attendu avec la sélection ou le filtre attendu ; position du nœud déplacé conservée puis oubliée ; section et révisions affichées.

[Test] TU_REQTRACK_0480_a : Types génériques, bibliothèques et vérifications génériques

[Source] SDD_REQTRACK_FR_0630_a, SDD_REQTRACK_FR_0640_a, SDD_REQTRACK_FR_0650_a, SDD_REQTRACK_FR_0660_a, SDD_REQTRACK_FR_0020_a, SDD_REQTRACK_FR_0030_a, SDD_REQTRACK_FR_0080_a, SDD_REQTRACK_FR_0100_a

[Méthode] T

[Prérequis] Fichiers de bibliothèque et projets écrits dans un répertoire temporaire.

[Procédure]

1. Relire et réécrire un projet comportant `libraries`, des paramètres de type, des paramètres de document et des vérifications `use` ; réécrire un projet qui n'en comporte pas.
2. Instancier un type générique : valeurs par défaut, valeurs du document, paramètre inconnu, obligatoire manquant, cité mais non déclaré.
3. Charger des bibliothèques valides et invalides ; résoudre des noms présents dans le projet, dans deux bibliothèques et dans la bibliothèque standard.
4. Résoudre des vérifications génériques avec et sans redéfinitions ; nom inconnu.
5. Capturer un exemple avec chaque type standard et exécuter chaque vérification standard.
6. Exporter une bibliothèque puis la relire ; calculer la clé de cache avant et après une modification de bibliothèque.
7. Valider des projets présentant chacun des défauts prévus.

[Résultat attendu] Aller-retour YAML sans perte, projet sans bibliothèque inchangé ; type concret correct et erreurs portant leur chemin de clé ; ordre de résolution projet, bibliothèques, standard, masquage relevé ; vérification concrète conforme (nature, paramètres fusionnés, sévérité héritée ou redéfinie, nom) ; types standard sans erreur de règle, éléments capturés ; clé de cache modifiée ; chaque défaut signalé avec son chemin et sa sévérité.

[Test] TU_REQTRACK_0490_a : IHM des bibliothèques

[Source] SDD_REQTRACK_FR_0670_a, SDD_REQTRACK_FR_0440_a, SDD_REQTRACK_FR_0450_a, SDD_REQTRACK_FR_0460_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; bibliothèque écrite dans un répertoire temporaire.

[Procédure]

1. Dans une fenêtre de 1000×700, relever les boutons de l'onglet Projet et du dialogue `LibrariesDialog` ; ajouter, ordonner et retirer des bibliothèques par ce dialogue.
2. Lire la liste des types ; éditer un type de bibliothèque ; tenter de le supprimer.
3. Ajouter un document d'un type générique, saisir ses paramètres, puis les modifier par « Paramètres… ».
4. Déclarer des paramètres dans l'éditeur de type et essayer le type avec des valeurs.
5. Ajouter une vérification depuis une bibliothèque, redéfinir un paramètre et la sévérité, puis la copier dans le projet.
6. Exporter les types et les vérifications vers une bibliothèque.
7. Dans un projet dont deux rapports utilisent le même type de bibliothèque, adapter par « Adapter le type… » le type d'un rapport pour ce document seul (modifier l'expression d'un attribut), puis pour tous les documents ; annuler l'éditeur ; adapter un type du projet utilisé par un seul document ; essayer le type sur le document depuis l'éditeur.

[Résultat attendu] Aucun bouton rogné ; projet mis à jour à chaque étape et marqué modifié ; origines et paramètres affichés ; type de bibliothèque copié dans le projet avant édition, suppression refusée ; paramètres du document enregistrés ; essai sur le type instancié ; seules les redéfinitions enregistrées, vérification concrète après copie ; bibliothèque exportée relisible ; éditeur ouvert sur la page « Attributs », attribut du verdict choisi ; pour un document seul, nouveau type `<type>_<alias>` affecté à ce seul document et pris en compte par sa seule capture ; pour tous, copie sous le même nom ; annulation sans modification ; essai sur le document avec ses paramètres.

[Test] TU_REQTRACK_0500_a : Tableaux et images DOCX, rattachement aux éléments

[Source] SDD_REQTRACK_FR_0680_a, SDD_REQTRACK_FR_0690_a, SDD_REQTRACK_FR_0700_a, SDD_REQTRACK_FR_0010_a, SDD_REQTRACK_FR_0040_a

[Méthode] T

[Prérequis] DOCX synthétiques produits dans un répertoire temporaire par python-docx : tableaux, fusions, ligne d'en-tête, tableau imbriqué, images PNG en ligne, dans une cellule, au format VML et dans une suppression suivie.

[Procédure]

1. Extraire chaque document, avec et sans l'option `images`, et comparer le texte à celui de l'extraction sans lecture des tableaux et des images.
2. Lire la structure des tableaux (lignes, cellules, `colspan`, `rowspan`, lignes d'en-tête, tableau imbriqué) et les images (format, dimensions, texte de remplacement, empreinte, cellule).
3. Capturer un tableau compris dans une exigence, puis un tableau dont chaque ligne est une exigence ; capturer avec lignes ignorées et zone d'analyse.
4. Capturer avec et sans `stop_at_heading`, avec et sans règle de fin.
5. Enregistrer puis relire le cache ; supprimer une image du cache ; calculer les condensats d'impact d'un élément avec et sans image.

[Résultat attendu] Texte identique avec et sans tableaux et images ; structures et images conformes au document, image supprimée absente de la version révisée ; chaque élément reçoit ses tableaux et ses images, positions relatives à son début, et seulement ses lignes d'un tableau partagé, en-tête compris ; positions recalées ; fin au titre suivant la plus proche ; contenu riche relu identique depuis le cache, entrée ignorée si une image manque ; condensat inchangé sans image et modifié par une image.

[Test] TU_REQTRACK_0510_a : Blocs, plan et rapports enrichis

[Source] SDD_REQTRACK_FR_0710_a, SDD_REQTRACK_FR_0730_a

[Méthode] T

[Prérequis] Résultat d'analyse d'un projet dont un DOCX synthétique comporte titres, tableaux et images ; répertoire temporaire.

[Procédure]

1. Calculer les blocs et le texte à plat d'éléments avec et sans contenu riche, dont un élément dont la description mêle texte, tableaux, images seules sur leur ligne, image placée dans une ligne de texte, et cellule de tableau à texte et images entremêlés, avec et sans préfixes de style.
2. Calculer le plan du document, y compris un élément porté par un titre et un document modificateur.
3. Générer un rapport comportant la colonne `text` et la section `document`, ainsi que le rapport type `presentation_documents`, dans les trois formats ; relire chaque fichier.

[Résultat attendu] Blocs dans l'ordre du texte, tableaux à la place de leur étendue, élément sans contenu riche réduit à son texte ; plan conforme aux titres, éléments sous leur titre ; HTML : tableaux et images en `data:` ; DOCX : tableaux imbriqués et images relus par python-docx ; XLSX : texte et mention des images ; format non affichable remplacé par son cadre ; rapports d'éléments sans contenu riche inchangés.

[Test] TU_REQTRACK_0520_a : Onglet Document et détail enrichi

[Source] SDD_REQTRACK_FR_0720_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; résultat d'analyse du DOCX synthétique de TU_REQTRACK_0510_a, avec une image PNG, une image JPEG et une image EMF.

[Procédure]

1. Afficher l'onglet Document : liste des documents, plan, page rendue par tranches ; mesurer la durée de chaque passage de la boucle d'événements.
2. Lire les marques, les tableaux et les images insérés dans la page.
3. Choisir un élément dans le plan, puis l'ouvrir par un double clic ; depuis l'onglet Éléments, choisir « Voir dans le document ».
4. Afficher le détail enrichi d'un élément dans l'onglet Éléments.
5. Afficher un élément dont la description mêle texte, tableaux et images, dont une image placée dans une ligne de texte et une cellule à texte et image entremêlés.

[Résultat attendu] Plan conforme au document ; titres, éléments, tableaux et images présents dans la page, image EMF remplacée par son cadre ; navigation dans les deux sens ; chaque passage sous 200 ms ; détail comportant le tableau et l'image ; contenu entremêlé affiché dans son ordre, l'image en ligne restant dans sa ligne de texte.

[Test] TU_REQTRACK_0530_a : Numérotation des titres et page Structure de l'éditeur

[Source] SDD_REQTRACK_FR_0590_a, SDD_REQTRACK_FR_0450_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; textes et DOCX synthétiques à numérotations « A.2 », « II-3 » et « Annexe B » ; affichage virtuel pour l'éditeur.

[Procédure]

1. Découper des titres par l'expression de numérotation par défaut puis par des expressions personnalisées ; calculer la profondeur de numéros avec plusieurs séparateurs.
2. Appliquer la numérotation aux titres d'une expression de titre (avec et sans groupe `number`) et aux titres fournis par l'extracteur DOCX et Markdown.
3. Relire et réécrire la structure en YAML ; contrôler les erreurs d'une expression de numérotation sans groupe `number`, d'un séparateur vide et d'un niveau maximal hors bornes.
4. Dans l'éditeur de type : lire et modifier la page Structure, construire le type, essayer le type sur un document et lire le plan obtenu ; vérifier que la case « S'arrêter au titre suivant » est conservée.

[Résultat attendu] Numéros, intitulés et niveaux conformes ; titres non reconnus gardés tels quels ; aller-retour YAML identique, valeurs par défaut non écrites ; erreurs signalées avec leur chemin de clé ; le type construit porte la structure saisie et l'essai présente le plan attendu.

[Test] TU_REQTRACK_0540_a : Matrice de conformité

[Source] SDD_REQTRACK_FR_0740_a, SDD_REQTRACK_FR_0750_a, SDD_REQTRACK_FR_0760_a, SDD_REQTRACK_FR_0780_a, SDD_REQTRACK_FR_0100_a, SDD_REQTRACK_FR_0330_a, SDD_REQTRACK_FR_0600_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; projet synthétique de `tests/vtools.py` (`conformity_project`) dans un répertoire temporaire : besoins Markdown aux niveaux attendus C, C, PC, N/A, absent et invalide, une SRS, un plan de test et son rapport (verdicts PASS et FAIL), fichier des accords couvrant chaque cas (C vérifié, C en échec, PC sans commentaire, N/A commenté, écart commenté, identifiant inconnu, indice antérieur).

[Procédure]

1. Relire et réécrire la configuration `conformity` et le fichier des accords ; lire un fichier absent, la forme courte et des fichiers invalides ; valider des configurations incohérentes.
2. Convenir de niveaux (`set_agreement`), dont la suppression d'un accord et le remplacement d'un accord d'indice antérieur ; enregistrer les accords, puis tenter de les écrire sur un document déclaré.
3. Analyser le projet ; lire les lignes de la matrice, la justification de chaque exigence, la synthèse, les anomalies de conformité et les données du tableau de bord.
4. Générer la section `conformity` (options `levels` et `gaps_only`) et le rapport type `matrice_conformite` dans les trois formats ; relire chaque fichier ; générer la section pour un projet sans matrice.
5. Exécuter `reqtrack analyse` sur le projet.

[Résultat attendu] Aller-retour YAML identique, clé `conformity` absente d'un projet qui ne la déclare pas ; erreurs signalées avec leur chemin de clé ; accords triés, date du jour enregistrée, écriture sur un document refusée par la garde ; niveaux, écarts, statuts V&V, justifications (couverture par document, cas de test et verdicts, « Non couverte ») et synthèse (décomptes, taux sur les exigences applicables) conformes ; chaque code d'anomalie produit pour son cas seulement ; rapports relus avec la synthèse et une ligne par exigence, statuts de ligne selon le niveau convenu ; bloc « Conformité » affiché par la ligne de commande.

[Test] TU_REQTRACK_0550_a : Onglet Conformité

[Source] SDD_REQTRACK_FR_0770_a, SDD_REQTRACK_FR_0610_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; projet synthétique de TU_REQTRACK_0540_a et projet sans matrice.

[Procédure]

1. Ouvrir le projet, analyser, afficher l'onglet Conformité : lignes, couleurs, synthèse ; appliquer chaque filtre.
2. Choisir une ligne : lire le volet de l'accord, les anomalies et la justification détaillée ; ouvrir un élément de la justification par un double clic.
3. Convenir d'un niveau avec un commentaire pour une ligne, puis pour plusieurs lignes ; supprimer un accord ; reprendre le niveau attendu pour une sélection ; mesurer la durée de chaque passage de la boucle d'événements.
4. Enregistrer le projet, le rouvrir et relire les accords.
5. Sur le projet sans matrice : lire le message, configurer la matrice par le dialogue, puis convenir d'un niveau.
6. Activer la zone Conformité du tableau de bord.

[Résultat attendu] Matrice conforme au calcul du cœur, filtres appliqués ; volet et justification conformes à la ligne, élément ouvert dans l'onglet Éléments ; matrice et synthèse recalculées après chaque saisie sans nouvelle analyse, projet marqué modifié ; chaque passage sous 200 ms ; accords relus à l'identique après réouverture ; configuration proposée par défaut puis enregistrée ; tableau de bord ouvrant l'onglet Conformité sur le document.

[Test] TU_REQTRACK_0560_a : Thème de l'interface

[Source] SDD_REQTRACK_NFR_0100_a, SDD_REQTRACK_FR_0430_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; bibliothèque ttkbootstrap installée.

[Procédure]

1. Sur une fenêtre portant un libellé sans couleur, un libellé et un canevas de couleur explicite : appliquer chaque thème clair, puis un nom inconnu, le thème standard et de nouveau un thème clair ; mesurer chaque application.
2. Créer une application, la fermer, en créer une seconde.
3. Remplacer l'import de la bibliothèque par une absence, puis créer une application.
4. Choisir des thèmes par le menu Outils › Thème de l'interface ; relire les préférences ; créer une nouvelle application.

[Résultat attendu] Thème en usage, styles de base construits, fond de la fenêtre et des widgets sans couleur égal à celui du thème, couleurs explicites conservées, chaque application sous 1 s ; nom inconnu remplacé par le thème par défaut, thème et fond d'origine rétablis à l'identique par le thème standard ; seconde application thémée, style rattaché à sa fenêtre ; sans la bibliothèque, thème standard, avertissement au journal, menu réduit au thème standard et interface complète ; menu de boutons radio, thème choisi annoncé dans la barre d'état, enregistré dans les préférences et réappliqué au démarrage suivant.

[Test] TU_REQTRACK_0570_a : Activation des vérifications

[Source] SDD_REQTRACK_FR_0100_a, SDD_REQTRACK_FR_0260_a, SDD_REQTRACK_FR_0660_a, SDD_REQTRACK_FR_0460_a, SDD_REQTRACK_FR_0420_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; projet Markdown synthétique avec une vérification propre au projet et une vérification de bibliothèque qui produisent chacune des anomalies.

[Procédure]

1. Relire et réécrire une vérification désactivée et une vérification active ; relire une valeur `enabled` invalide.
2. Analyser le projet, désactiver chaque vérification, analyser de nouveau, puis les réactiver ; désactiver une vérification `derived_justified`.
3. Désactiver une vérification de bibliothèque inconnue et une vérification sans paramètre obligatoire ; valider et analyser le projet.
4. Dans l'onglet Vérifications : lire la colonne Active ; désactiver une sélection de plusieurs vérifications par le bouton, puis la réactiver ; enregistrer une vérification désactivée par la case du formulaire ; enregistrer le projet et le rouvrir.
5. Exécuter `reqtrack analyse` sur le projet et `reqtrack --version`.

[Résultat attendu] `enabled: false` écrit seulement pour une vérification désactivée, valeur invalide signalée avec son chemin de clé ; anomalies d'une vérification désactivée absentes, réglages conservés, anomalies retrouvées après réactivation ; vérification de dérivation désactivée sans effet sur le périmètre de l'anomalie `derived` ; défauts d'une vérification désactivée signalés en avertissement, analyse exécutée ; colonne et lignes grisées conformes, projet marqué modifié, état relu après réouverture ; ligne « Vérifications » de la ligne de commande avec les noms désactivés ; version affichée égale à celle du paquet.

[Test] TU_REQTRACK_0580_a : Anomalies dans l'onglet Éléments

[Source] SDD_REQTRACK_FR_0470_a, SDD_REQTRACK_FR_0250_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; projet synthétique comprenant des éléments avec erreurs, avertissements et informations, un document modificateur dont un bloc porte une anomalie et une anomalie de niveau document.

[Procédure]

1. Calculer l'index des anomalies par élément, la plus grave sévérité et les décomptes.
2. Analyser le projet dans l'IHM ; lire la colonne Anomalies, les marques de chaque élément et de chaque document.
3. Sélectionner un élément, puis plusieurs éléments, puis un document ; lire le panneau des anomalies ; mesurer la durée de chaque passage de la boucle d'événements.
4. Activer une anomalie du panneau ; activer le filtre « Avec anomalie ».

[Résultat attendu] Anomalies d'un bloc de modificateur rangées sous le cas complété, anomalies de document sous leur document ; décomptes et plus grave sévérité exacts ; colonne et couleurs conformes à l'index, couleur du statut V&V conservée ; panneau limité aux anomalies de la sélection, document compris ; chaque passage sous 200 ms ; élément de l'anomalie sélectionné ; seuls les éléments qui ont une anomalie affichés.

[Test] TU_REQTRACK_0590_a : Modèle et moteur des rapports conçus

[Source] SDD_REQTRACK_FR_0790_a, SDD_REQTRACK_FR_0800_a, SDD_REQTRACK_FR_0100_a, SDD_REQTRACK_FR_0340_a, SDD_REQTRACK_FR_0360_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; projet synthétique analysé comprenant des exigences, une conception, un plan et un rapport de test (verdicts réussi et échec), des titres, des attributs et des anomalies.

[Procédure]

1. Relire et réécrire chaque type de nœud et une mise en page complète ; relire un nœud de type inconnu, une propriété de mauvais type et un enfant sous un bloc qui n'en accepte pas ; réécrire un rapport à sections ; convertir un rapport à sections en rapport conçu.
2. Exécuter une boucle de chaque source, puis avec filtres, tri croissant et décroissant, regroupement, limite et texte si vide ; imbriquer des boucles.
3. Remplacer des champs de chaque nature de variable, les champs globaux, un champ seul de contenu riche et des accolades littérales ; lister les champs insérables selon la portée.
4. Évaluer chaque opérateur de condition, la combinaison ET et OU et la branche « sinon », sur un libellé et sur un code de statut.
5. Relever les erreurs d'arbres fautifs : variable hors de portée, champ inconnu, source incompatible, expression invalide, document inconnu, imbrication excessive.
6. Produire plus de blocs que la limite ; produire l'aperçu limité aux premières itérations.

[Résultat attendu] Aller-retour identique, erreurs signalées avec leur chemin de clé, rapport à sections identique à l'octet près, conversion sans perte ; itérations conformes au graphe, à l'impact, à la V&V, au plan, aux anomalies et à la conformité ; champs remplacés sans évaluation d'expression, contenu riche conservé, choix de champs limités aux variables en portée ; conditions conformes ; chaque erreur signalée avec la position du bloc ; erreur explicite au-delà de la limite ; trois itérations au plus par boucle suivies de « … et N autres ».

[Test] TU_REQTRACK_0600_a : Rendus des rapports conçus

[Source] SDD_REQTRACK_FR_0810_a, SDD_REQTRACK_FR_0350_a, SDD_REQTRACK_FR_0370_a, SDD_REQTRACK_FR_0380_a, SDD_REQTRACK_FR_0390_a, SDD_REQTRACK_FR_0400_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; rapport conçu synthétique utilisant chaque type de bloc, mise en page en A3 paysage avec en-tête, pied de page, sommaire, numérotation, police et couleur d'accent.

[Procédure]

1. Produire le rapport en HTML et relire la feuille de style, la page de garde, le sommaire, les titres numérotés, les fiches, les colonnes, les classes de statut et le chemin de chaque bloc.
2. Le produire en DOCX et relire, par python-docx, le format, l'orientation et les marges de chaque section, l'en-tête et le pied de page avec les champs `PAGE` et `NUMPAGES`, le champ `TOC`, les fiches ombrées, les styles des tableaux, les colonnes, les images et le contenu riche.
3. Le produire en XLSX et relire, par openpyxl, la feuille « Rapport », les feuilles des tableaux et la mise en page d'impression.
4. Produire un rapport à sections et comparer chaque fichier à celui de la version précédente.

[Résultat attendu] Chaque bloc restitué dans chaque format, mise en page conforme à la spécification ; rapports à sections inchangés, horodatage mis à part.

[Test] TU_REQTRACK_0610_a : Concepteur de rapport et aperçu

[Source] SDD_REQTRACK_FR_0820_a, SDD_REQTRACK_FR_0830_a, SDD_REQTRACK_FR_0530_a, SDD_REQTRACK_FR_0440_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; affichage virtuel ; projet synthétique analysé ; modèle de document synthétique.

[Procédure]

1. Ouvrir le concepteur sur un nouveau rapport ; insérer des blocs depuis la palette, par double clic et par glisser-déposer simulé avant, après et dans un conteneur ; déplacer un bloc ; tenter de le déplacer dans ses descendants ; envelopper un bloc dans une boucle puis dans une condition ; couper, copier, coller, dupliquer, supprimer.
2. Régler les propriétés de chaque type de bloc, le concepteur à 1024×740 pixels, et relever les contrôles des propriétés qui dépassent le bord droit du panneau ; lister les champs proposés par « Insérer un champ » à différentes profondeurs ; saisir un champ hors de portée.
3. Annuler et rétablir plusieurs modifications.
4. Lire l'aperçu après chaque modification ; cliquer dans l'aperçu ; mesurer la durée de chaque passage de la boucle d'événements.
5. Dans le groupe « Modèle » de la racine, choisir le modèle du projet, un autre modèle puis aucun ; lire le résumé et la correspondance des styles ; lire la page de garde de l'aperçu.
6. Ouvrir un rapport à sections, l'enregistrer ; dans l'onglet Rapports, ouvrir le concepteur par Nouveau et Modifier et l'assistant rapide ; dans l'onglet Projet, choisir, créer et ouvrir le modèle par défaut.
7. Par le menu « Actions », monter, descendre, dupliquer, copier, coller, envelopper, supprimer et couper un bloc, puis sur la racine ; ajouter, saisir, déplacer et retirer des lignes des grilles de colonnes et de fiche ; cocher puis décocher une sévérité d'une boucle des anomalies, choisir l'attribut d'une boucle des valeurs, saisir un filtre et une couverture ; choisir logo, sortie, image et modèle par les sélecteurs, abandonner puis faire échouer « Créer un modèle… » ; afficher des colonnes, une image, un calcul en tâche de fond et une erreur du moteur dans l'aperçu ; Vérifier sans erreur, Enregistrer sans nom puis avec une erreur.

[Résultat attendu] Structure conforme à chaque action, déplacement dans les descendants refusé ; propriétés enregistrées, aucun contrôle hors du panneau ; champs proposés limités à la portée, bloc fautif en rouge avec son erreur ; annulation et rétablissement exacts ; aperçu à jour et bloc sélectionné par le clic, chaque passage sous 200 ms ; résumé, styles proposés et page de garde conformes au modèle choisi ; rapport converti sans perte et enregistré dans le projet ; modèle par défaut enregistré dans les réglages du projet, modèle créé lisible ; commandes sans effet hors d'un bloc ou en bout de liste, grilles et filtres enregistrés en valeurs (non en libellés), propriété retirée quand plus rien n'est coché ; chemins choisis relatifs au projet, échec de création signalé ; aperçu conforme, erreur du moteur affichée ; enregistrement refusé sans nom ou si l'erreur n'est pas acceptée.

[Test] TU_REQTRACK_0620_a : Modèle de document Word

[Source] SDD_REQTRACK_FR_0840_a, SDD_REQTRACK_FR_0070_a, SDD_REQTRACK_FR_0400_a, SDD_REQTRACK_FR_0420_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; modèles synthétiques produits par python-docx ; projet synthétique analysé.

[Procédure]

1. Lire un modèle `.docx` et un modèle `.dotx`, puis un fichier absent et un fichier qui n'est pas un document Word.
2. Délimiter la page de garde de modèles portant un saut de page en milieu de paragraphe, un paragraphe `pageBreakBefore` (direct et par son style), un saut de section, aucune rupture, puis un corps vide.
3. Remplacer des champs découpés en plusieurs runs, dans un tableau, dans une zone de texte, dans les en-têtes et pieds de première page, de pages paires et par défaut ; insérer un champ inconnu.
4. Relire les styles, les polices et les couleurs, y compris de thème ; associer des types de blocs à des styles, localisés ou absents.
5. Produire un rapport conçu et un rapport type avec le modèle dans les trois formats ; résoudre le modèle effectif avec un modèle de projet, un modèle de rapport, `none`, `--template` et `--no-template`.
6. Créer un modèle de départ et le relire ; tenter d'écrire un rapport sur le modèle ; valider un projet dont le modèle est absent, puis générer un rapport.

[Résultat attendu] Modèles `.docx` et `.dotx` lus, erreur explicite sinon ; page de garde délimitée selon la règle, texte avant le saut gardé ; champs remplacés avec la mise en forme du premier run, champ inconnu laissé et signalé ; styles, polices et couleurs résolus, correspondance avec repli sur la présentation REQTRACK ; DOCX commençant par la page de garde, aux styles, en-têtes et pieds du modèle, fonds de statut gardés ; page de garde en HTML (image en `data:`) et feuille « Page de garde » en XLSX ; priorité option > rapport > projet ; modèle de départ conforme ; écriture refusée, empreinte du modèle inchangée ; avertissement de validation et erreur de génération explicites.

[Test] TU_REQTRACK_0630_a : Réponses admises des verdicts

[Source] SDD_REQTRACK_FR_0270_a, SDD_REQTRACK_FR_0650_a, SDD_REQTRACK_FR_0260_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; bibliothèque standard.

[Procédure]

1. Évaluer `match_verdict` sur des réponses de casse et d'espacement variés, de plusieurs mots, sur une table dont une clé est vide et une autre invalide, puis sur une valeur vide.
2. Instancier `RAPPORT_TEST_BALISE` sans paramètre de verdict, puis avec `balise_resultat`, `succes`, `echec`, `non_execute` vide et `non_applicable`, et capturer un rapport balisé `[RésultatGlobal]`.
3. Analyser un projet dont le rapport porte des réponses admises, une réponse inconnue, un verdict absent et un échec sans justification, avec `VERDICT_RECONNU` et `JUSTIFICATION_ECHEC`.

[Résultat attendu] Réponses reconnues quelle qu'en soit la casse ou l'espacement, « NC » distinct de « C », clé vide et clé invalide ignorées, valeur vide non reconnue ; type sans paramètre de verdict identique au comportement antérieur (PASS, OK, FAIL, KO, NE, NA) ; table et balise du type instancié tirées des paramètres, réponse de plusieurs mots capturée entière ; statuts des cas de test conformes aux réponses ; anomalies `verdict_unknown` (réponses admises rappelées) et `verdict_missing` ; justification exigée pour chaque réponse qui vaut échec et pour elles seules.

[Test] TU_REQTRACK_0640_a : Couverture par plusieurs documents aval de même nature

[Source] SDD_REQTRACK_FR_0240_a, SDD_REQTRACK_FR_0250_a, SDD_REQTRACK_FR_0350_a, SDD_REQTRACK_FR_0420_a, SDD_REQTRACK_FR_0600_a, SDD_REQTRACK_FR_0480_a, SDD_REQTRACK_FR_0610_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; projet dont un document d'architecture de trois éléments est vérifié par deux plans de test (le premier élément par l'un, le deuxième par l'autre) et raffiné par une conception qui couvre le premier élément.

[Procédure]

1. Regrouper les liens du projet, puis avec un lien déclaré deux fois ; calculer la couverture de chaque groupe, de groupes restreints à un lien et la couverture du document par nature.
2. Relever les anomalies `uncovered` du projet, puis du même projet sans le second plan.
3. Produire les sections `coverage` et `uncovered`, puis `uncovered` restreinte au premier plan.
4. Lancer `reqtrack analyse` et calculer les données du tableau de bord.
5. Ouvrir l'onglet Couverture, déplier le nœud combiné et un lien, ouvrir le nœud combiné depuis le tableau de bord, puis cocher « uniquement non couverts ».

[Résultat attendu] Groupes « vérifie » (deux plans) et « couvre » (conception) dans l'ordre de première apparition, lien répété compté une fois ; couverture combinée `PTA + PTB>AL` de 2/3, troisième élément seul non couvert, groupe d'un lien identique à la couverture du lien et à celle du document par nature ; une seule anomalie pour le troisième élément au titre des plans, nommant les deux plans, et anomalies inchangées avec un seul plan ; ligne combinée après les lignes des deux plans, éléments non couverts du groupe seulement, et du seul premier plan pour la section restreinte ; ligne combinée dans la synthèse de la commande et dans le tableau de bord, couverture globale calculée sur la ligne combinée ; nœud combiné après les deux plans, éléments amont colorés selon la couverture combinée, éléments aval des deux plans, nœud ouvert et sélectionné depuis le tableau de bord, filtre appliqué.

[Test] TU_REQTRACK_0650_a : Vues filtrées

[Source] SDD_REQTRACK_FR_0850_a, SDD_REQTRACK_FR_0860_a, SDD_REQTRACK_FR_0870_a, SDD_REQTRACK_FR_0340_a, SDD_REQTRACK_FR_0420_a

[Méthode] T

[Prérequis] Fixtures de `tests/conftest.py` ; projet besoin → SRS (attribut `impact` : deux exigences SW, deux HW, une sans impact) → SDS (un composant par impact, un composant mixte SW et HW, un dérivé SW, un dérivé sans impact) ; plan de validation des exigences SW et d'une exigence HW, et ses résultats (un échec HW) ; vues `SW` et `HW`.

[Procédure]

1. Calculer le périmètre des vues SW et HW, d'une vue retenant les éléments sans l'attribut, d'une vue à deux conditions sur la SRS et d'une vue à conditions sur la SRS et le besoin.
2. Projeter le résultat sur la vue SW, puis de la vue SW sur la vue HW, puis revenir au projet complet.
3. Enregistrer et relire le projet ; chercher une vue inconnue ; ajouter des vues invalides (nom en double, sans condition, sans nom avec expression invalide, document et attribut inconnus) et valider le projet ; appliquer une vue invalide.
4. Lancer `reqtrack analyse` avec et sans `--view`, avec une vue inconnue, puis `reqtrack report --view`.
5. Construire un rapport dont la spécification nomme une vue, sans vue, depuis un résultat projeté, avec une autre vue puis une vue inconnue.
6. Dans l'IHM : choisir une vue avant puis après l'analyse, changer de vue par la liste, choisir une vue inconnue, revenir au projet complet ; créer, refuser, modifier et supprimer une vue dans l'onglet Projet ; renommer un document ; prendre un instantané sous une vue, modifier le titre d'une exigence SW et d'une exigence HW, analyser et comparer sous la vue puis sans vue ; enregistrer ; modifier la conformité sous une vue.

[Résultat attendu] Périmètre SW : exigences SW, leurs besoins, le composant mixte, le dérivé SW, leurs essais et résultats, sans l'exigence sans impact ; HW symétrique, composant mixte compris ; exigence sans impact retenue sur demande ; conditions combinées en ET dans un document et en intersection entre documents. Vue SW : couverture complète, référence du composant mixte vers l'exigence HW retirée, ni anomalie de couverture ni référence inconnue, dérivé signalé, statuts V&V recalculés ; projection d'une vue toujours faite depuis le résultat complet, laissé intact ; nom vide : résultat complet. Vues relues à l'identique ; vue inconnue nommée avec la liste des vues ; avertissements attendus sur leurs chemins de clé ; analyse possible, application refusée. Ligne « Vue » et couverture de la vue dans la synthèse de la commande, seuil non atteint sous la vue et atteint sans ; vue inconnue refusée ; ligne « Vue » dans l'en-tête du rapport. En-tête « SW — description », seules les exigences de la vue ; aucune ligne « Vue » sans vue ; vue de la spécification prioritaire ; vue inconnue refusée. IHM : liste « (tout le projet), SW, HW », vue mémorisée avant l'analyse, synthèse préfixée, tableau de bord et onglets rafraîchis sans nouvelle analyse, vue inconnue refusée avec un message ; nombres d'éléments par vue dans l'onglet Projet ; doublon et expression invalide refusés ; vue ajoutée à la liste, active recalculée après modification, projet complet après suppression ; conditions renommées avec le document ; instantané du projet complet, éléments modifiés limités à l'exigence SW sous la vue, les deux exigences sans vue ; vues enregistrées ; résultats complet et filtré mis à jour ensemble.
