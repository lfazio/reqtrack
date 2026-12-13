# REQTRACK — Plan de tests d'acceptation (PTA)

| Référence | PTA_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document vérifié | BU_REQTRACK — Expression de besoin |
| Rapport associé | RTA_REQTRACK |
| Statut | Projet — en relecture |

## 1. Objet et stratégie

Ce plan décrit les tests d'acceptation (recette) de REQTRACK, qui démontrent que chaque besoin de BU_REQTRACK est satisfait dans des conditions d'utilisation réelles. Les tests sont exécutés manuellement par l'utilisateur ou par un script de pilotage de l'IHM. Chaque cas suit le gabarit `[Test] TA_REQTRACK_NNNN_x : Titre`, `[Source]`, `[Méthode]` (I, A, D ou T), `[Prérequis]`, `[Procédure]` et `[Résultat attendu]`. Les résultats sont consignés dans RTA_REQTRACK.

## 2. Environnement

- Postes : Windows 10/11, Ubuntu 22.04 ou plus ; Python 3.12.
- REQTRACK installé par `pip install .` dans un environnement virtuel.
- Jeux de données : documentation de REQTRACK (`docs/`), projet d'exemple (`examples/`), jeu volumineux généré par `examples/generate_large.py`.

## 3. Cas de test

[Test] TA_REQTRACK_0001_a : Traçabilité de la documentation de REQTRACK

[Source] BU_REQTRACK_0001, BU_REQTRACK_0002, BU_REQTRACK_0004, BU_REQTRACK_0005, BU_REQTRACK_0011, BU_REQTRACK_0013

[Méthode] D

[Prérequis] REQTRACK installé ; répertoire `docs/` contenant les documents Markdown et DOCX générés.

[Procédure]

1. Lancer l'IHM et ouvrir `docs/reqtrack_docs.rqtk.yaml`.
2. Lancer l'analyse (F5).
3. Consulter les onglets Éléments, Couverture, Matrice et Anomalies.
4. Modifier une référence `[Source]` d'une exigence SDS vers un identifiant inexistant, enregistrer le document et relancer l'analyse.
5. Ouvrir le fichier projet dans un éditeur de texte.

[Résultat attendu] Tous les documents sont analysés ; les éléments BU, SP, AL, SDD, TA, TV, TI, TU et les résultats sont capturés avec titre et localisation ; la couverture de chaque lien est affichée ; l'étape 4 fait apparaître une référence inconnue et une exigence SRS non couverte ; le projet est un fichier YAML lisible.

[Test] TA_REQTRACK_0002_a : Projet utilisateur mêlant DOCX, PDF et Markdown

[Source] BU_REQTRACK_0001, BU_REQTRACK_0002, BU_REQTRACK_0003

[Méthode] D

[Prérequis] Trois documents de l'utilisateur : une spécification DOCX contenant des exigences dans des tableaux et des paragraphes stylés, une conception PDF avec en-têtes et pieds de page, des tests Markdown, chacun avec sa propre convention d'identifiants.

[Procédure]

1. Créer un nouveau projet et déclarer les trois documents.
2. Créer un type de document par convention à l'aide de l'éditeur de types et du testeur regex, sans modifier le code.
3. Déclarer les liens et lancer l'analyse.

[Résultat attendu] Les exigences des trois documents sont capturées, y compris dans les tableaux DOCX, sans pollution par les en-têtes et pieds de page PDF ; les liens sont résolus ; aucune modification du code n'a été nécessaire.

[Test] TA_REQTRACK_0003_a : Cycle en V complet avec résultats de tests

[Source] BU_REQTRACK_0007

[Méthode] D

[Prérequis] Projet de la documentation REQTRACK ; campagne pytest exécutée produisant `build/junit.xml`.

[Procédure]

1. Convertir `build/junit.xml` en rapport de test Markdown par la commande `junit2md`.
2. Analyser le projet et ouvrir l'onglet Cycle en V.
3. Consulter le statut de vérification d'une exigence SRS dans l'onglet Éléments.
4. Générer le rapport type « Matrice de vérification ».

[Résultat attendu] Le V présente BU, SRS, SDS, SDD à gauche et les plans et rapports de test à droite, avec couverture et taux de vérification ; chaque exigence affiche un statut cohérent avec les verdicts ; la matrice relie exigence, test et verdict.

[Test] TA_REQTRACK_0004_a : Impact d'une évolution d'exigence

[Source] BU_REQTRACK_0006, BU_REQTRACK_0017

[Méthode] D

[Prérequis] Projet de la documentation REQTRACK analysé.

[Procédure]

1. Enregistrer un instantané.
2. Modifier le texte d'une exigence SRS et passer son indice de `a` à `b`.
3. Relancer l'analyse, consulter l'onglet Impact pour cette exigence et comparer avec l'instantané.

[Résultat attendu] Les éléments amont et aval de l'exigence sont affichés ; la comparaison liste l'exigence comme modifiée et ses éléments aval comme impactés ; les références à l'indice `a` sont signalées obsolètes.

[Test] TA_REQTRACK_0005_a : Rapports types dans les trois formats

[Source] BU_REQTRACK_0008, BU_REQTRACK_0010

[Méthode] D

[Prérequis] Projet de la documentation REQTRACK analysé ; navigateur, traitement de texte et tableur disponibles.

[Procédure]

1. Générer chaque rapport type en HTML, DOCX et XLSX depuis l'onglet Rapports.
2. Ouvrir chaque fichier dans l'application associée.

[Résultat attendu] Tous les rapports s'ouvrent sans erreur, présentent l'en-tête, les sections attendues et le code couleur des statuts.

[Test] TA_REQTRACK_0006_a : Rapport personnalisé par l'assistant

[Source] BU_REQTRACK_0009, BU_REQTRACK_0010

[Méthode] D

[Prérequis] Projet de la documentation REQTRACK analysé.

[Procédure]

1. Créer avec l'assistant un rapport listant les exigences SRS non fonctionnelles (filtre `_NFR_`) avec les colonnes identifiant, titre, justification et statut de vérification, triées par identifiant.
2. Enregistrer le projet, le rouvrir et générer le rapport en XLSX.

[Résultat attendu] Le rapport ne contient que les exigences NFR avec les colonnes demandées ; sa définition est conservée dans le projet et réutilisable.

[Test] TA_REQTRACK_0007_a : Intégration continue

[Source] BU_REQTRACK_0012

[Méthode] D

[Prérequis] Script d'intégration continue exécutant REQTRACK en ligne de commande.

[Procédure]

1. Exécuter `reqtrack analyse docs/reqtrack_docs.rqtk.yaml --fail-on error` puis `reqtrack report … --preset synthese_couverture -o build/couverture.html`.
2. Introduire une référence inconnue et relancer.

[Résultat attendu] La première exécution retourne 0 et produit le rapport ; la seconde retourne 1.

[Test] TA_REQTRACK_0008_a : Portabilité

[Source] BU_REQTRACK_0014

[Méthode] D

[Prérequis] Postes Windows et Linux ; Python 3.12.

[Procédure]

1. Installer REQTRACK sur chaque poste.
2. Rejouer TA_REQTRACK_0001_a et TA_REQTRACK_0005_a.

[Résultat attendu] Résultats identiques sur toutes les plates-formes ; ouverture des documents sources fonctionnelle.

[Test] TA_REQTRACK_0009_a : Volumétrie

[Source] BU_REQTRACK_0015

[Méthode] T

[Prérequis] Jeu volumineux de 5 000 exigences sur 1 000 pages (DOCX, PDF, Markdown).

[Procédure]

1. Analyser le projet volumineux en mesurant la durée.
2. Relancer l'analyse sans modification.
3. Naviguer dans la matrice et l'explorateur pendant une nouvelle analyse sans cache.

[Résultat attendu] Durées respectives inférieures à 30 s et 3 s ; l'interface reste utilisable pendant l'analyse.

[Test] TA_REQTRACK_0010_a : Extension par un module externe

[Source] BU_REQTRACK_0016, BU_REQTRACK_0003

[Méthode] D

[Prérequis] Module Python externe définissant un extracteur `.csv` personnalisé et une vérification déclarative supplémentaire.

[Procédure]

1. Déclarer le module dans la clé `plugins` du projet.
2. Ajouter un document CSV et une vérification du nouveau type ; analyser.

[Résultat attendu] Le document CSV est analysé par l'extracteur de l'extension et la nouvelle vérification produit ses anomalies, sans modification de REQTRACK.

[Test] TA_REQTRACK_0011_a : Revue de qualité

[Source] BU_REQTRACK_0018

[Méthode] I

[Prérequis] Dépôt du code source.

[Procédure]

1. Relire le README et le guide des règles.
2. Exécuter la campagne pytest avec mesure de couverture.
3. Vérifier que la documentation d'ingénierie est analysée sans anomalie de sévérité erreur.

[Résultat attendu] Documentation complète ; tests réussis ; couverture du cœur d'au moins 80 % ; documentation traçable sans erreur.

[Test] TA_REQTRACK_0012_a : Exigences dérivées

[Source] BU_REQTRACK_0019, BU_REQTRACK_0020

[Méthode] D

[Prérequis] Projet de la documentation REQTRACK analysé ; la SDD contient l'exigence dérivée justifiée SDD_REQTRACK_NFR_0080_a.

[Procédure]

1. Filtrer l'onglet Éléments sur la dérivation « dérivé justifié » et consulter le détail de SDD_REQTRACK_NFR_0080_a.
2. Dans la SDS, retirer la ligne `[Source]` d'une exigence ; dans la SDD, retirer la ligne `[Dérivée]` de SDD_REQTRACK_NFR_0080_a ; dans la SRS, ajouter `[Source] Dérivée` à une exigence ayant déjà des sources ; relancer l'analyse.
3. Générer le rapport type « Exigences dérivées » et consulter le cycle en V.

[Résultat attendu] SDD_REQTRACK_NFR_0080_a est identifiée comme dérivée justifiée avec sa justification ; l'étape 2 produit respectivement une anomalie « dérivée non déclarée », une anomalie « dérivée non justifiée » et un avertissement d'incohérence ; le rapport et le cycle en V présentent les décomptes par document.

[Test] TA_REQTRACK_0013_a : Documents initiaux jamais modifiés

[Source] BU_REQTRACK_0021

[Méthode] T

[Prérequis] Projet de la documentation REQTRACK ; empreintes SHA-256, tailles et dates de modification de tous les documents déclarés relevées avant le test.

[Procédure]

1. Dans l'IHM : analyser, naviguer dans tous les onglets, éditer et essayer les types de documents, enregistrer le projet, créer un instantané, générer tous les rapports types.
2. En ligne de commande : exécuter toutes les sous-commandes.
3. Tenter de générer un rapport, un instantané et une conversion JUnit vers le chemin d'un document déclaré.
4. Relever de nouveau empreintes, tailles et dates.

[Résultat attendu] Les tentatives de l'étape 3 sont refusées avec un message explicite ; empreintes, tailles et dates de modification sont inchangées ; aucun fichier n'a été créé, renommé ou supprimé à côté des documents en dehors des sorties demandées et du cache.

[Test] TA_REQTRACK_0014_a : Rapports de test complétant les plans

[Source] BU_REQTRACK_0022

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK, dont les rapports RTA, RTV, RTI et RTU sont déclarés modificateurs de PTA, PTV, PTI et PTU ; rapport JUnit d'une campagne d'intégration.

[Procédure]

1. Ouvrir le projet de la copie dans l'IHM et lancer l'analyse.
2. Dans l'onglet Projet, lire la colonne « Modifie » ; tenter de relier un rapport par un lien.
3. Convertir le JUnit en rapport Markdown (`reqtrack junit2md`), le désigner comme rapport RTI et relancer l'analyse.
4. Dans l'onglet Éléments, sélectionner un cas d'intégration réussi puis un cas échoué ; afficher le cycle en V.
5. Exécuter `reqtrack analyse` sur le projet.

[Résultat attendu] Chaque rapport modifie son plan et ne peut être relié ; les cas affichent le verdict et la justification issus du rapport (« Complété par ») ; les rapports n'apparaissent pas comme documents d'éléments ; le cycle en V relie chaque rapport à son plan par une flèche pointillée ; le statut de vérification des exigences vérifiées par le cas échoué est « Échec » ; la ligne de commande indique pour chaque rapport le nombre de cas complétés.
[Test] TA_REQTRACK_0015_a : Documents Word révisés et structure des documents

[Source] BU_REQTRACK_0023, BU_REQTRACK_0024

[Méthode] D

[Prérequis] Copie de l'exemple `examples/demo`, dont la spécification DOCX comporte des modifications suivies non acceptées ; affichage virtuel.

[Procédure]

1. Ouvrir le projet dans l'IHM et lancer l'analyse.
2. Lire l'anomalie de révision et le détail d'une exigence touchée par une révision.
3. Lire la colonne Section de l'onglet Éléments pour chaque document.
4. Choisir la version d'origine dans le type de la spécification, relancer l'analyse et comparer.
5. Générer le rapport `liste_elements` avec les colonnes `section` et `revisions`.

[Résultat attendu] Le texte révisé est analysé par défaut et la version d'origine sur demande ; le document révisé et les exigences touchées sont signalés avec leurs auteurs ; chaque élément est rattaché à sa section ; le rapport reprend sections et révisions ; les documents sont inchangés.

[Test] TA_REQTRACK_0016_a : Vue d'ensemble et graphe des documents

[Source] BU_REQTRACK_0025, BU_REQTRACK_0026

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel.

[Procédure]

1. Ouvrir le projet dans l'IHM et lancer l'analyse.
2. Lire le tableau de bord et ouvrir, par un clic, la couverture d'un lien.
3. Afficher le graphe des documents ; ouvrir la matrice d'un lien par un clic sur sa flèche.
4. Générer le rapport de synthèse comportant le graphe des documents en HTML.

[Résultat attendu] Le tableau de bord donne d'un coup d'œil documents, éléments, couverture, état de vérification, anomalies et documents révisés ; le graphe montre les documents, leurs liens avec taux de couverture et les modificateurs ; le rapport HTML contient le graphe.

[Test] TA_REQTRACK_0017_a : Types et vérifications partagés entre projets

[Source] BU_REQTRACK_0027

[Méthode] D

[Prérequis] Copies de la documentation REQTRACK et de l'exemple de démonstration ; affichage virtuel.

[Procédure]

1. Ouvrir la copie de la documentation dans l'IHM : ses documents utilisent les types génériques de la bibliothèque standard avec leurs paramètres ; analyser.
2. Exporter les types et vérifications de l'exemple de démonstration vers une bibliothèque.
3. Dans un nouveau projet, déclarer cette bibliothèque, y ajouter les documents de la démonstration avec les types de la bibliothèque, appliquer ses vérifications, analyser.
4. Adapter dans le nouveau projet un type de la bibliothèque ; analyser.

[Résultat attendu] La documentation est analysée sans type propre au projet, avec les mêmes résultats ; le nouveau projet obtient les mêmes éléments et anomalies que la démonstration sans redéfinir ses types ; l'adaptation ne touche que le nouveau projet ; aucun document n'est modifié.

[Test] TA_REQTRACK_0018_a : Lecture d'une spécification Word avec tableaux et images

[Source] BU_REQTRACK_0028, BU_REQTRACK_0029

[Méthode] D

[Prérequis] Copie de l'exemple de démonstration ; affichage virtuel.

[Procédure]

1. Ouvrir la copie dans l'IHM, analyser, puis lire la spécification Word dans l'onglet Document.
2. Ouvrir dans l'onglet Éléments l'exigence comportant un tableau et celle comportant un schéma.
3. Générer la présentation de la spécification en HTML et en DOCX.

[Résultat attendu] La spécification se lit dans son plan, titres et sous-titres compris, avec ses tableaux et son schéma ; le détail des exigences les présente ; les rapports les contiennent ; aucun document n'est modifié.

[Test] TA_REQTRACK_0019_a : Matrice de conformité pour le client

[Source] BU_REQTRACK_0030

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel.

[Procédure]

1. Ouvrir la copie dans l'IHM, analyser, puis afficher la matrice de conformité du besoin.
2. Convenir avec le client d'un niveau PC, avec un commentaire, pour une exigence attendue C ; lire l'écart signalé et la synthèse.
3. Enregistrer le projet, le rouvrir et relire l'accord.
4. Produire la matrice de conformité en XLSX pour le client.

[Résultat attendu] Chaque exigence présente son niveau attendu, lu dans le document, son niveau convenu et une justification construite à partir de la traçabilité et des résultats de test ; l'écart est signalé et commenté ; l'accord est conservé après réouverture ; le classeur contient la synthèse et la matrice ; seul le fichier des accords est écrit, aucun document n'est modifié.

[Test] TA_REQTRACK_0020_a : Revue des anomalies et mise au point des vérifications

[Source] BU_REQTRACK_0005, BU_REQTRACK_0003, BU_REQTRACK_0019, BU_REQTRACK_0020

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel.

[Procédure]

1. Ouvrir la copie dans l'IHM et analyser ; repérer dans l'onglet Éléments l'exigence dérivée de la SRS et lire sa justification ; la retrouver dans le cycle en V, le tableau de bord, la couverture du lien SRS > BU et le rapport des dérivées.
2. Ajouter une vérification trop stricte ; analyser ; repérer dans l'onglet Éléments les exigences colorées et lire leurs anomalies dans le panneau.
3. Désactiver la vérification sans la supprimer ; analyser ; enregistrer et rouvrir le projet.

[Résultat attendu] Exigence dérivée de la SRS présentée comme dérivée justifiée dans chaque vue ; exigences en anomalie colorées et anomalies listées pour la sélection ; anomalies disparues après désactivation, vérification conservée avec ses réglages après réouverture ; aucun document modifié.

[Test] TA_REQTRACK_0021_a : Conception d'un dossier de fiches avec le modèle de l'entreprise

[Source] BU_REQTRACK_0031, BU_REQTRACK_0009, BU_REQTRACK_0010

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel.

[Procédure]

1. Ouvrir la copie dans l'IHM ; dans l'onglet Projet, créer un modèle de document par « Créer un modèle… », le personnaliser (logo et couleurs, retouche simulée dans Word) et le déclarer comme modèle du projet.
2. Analyser ; dans le concepteur, construire un dossier de fiches des exigences de la SRS avec, pour chacune, son contenu, le tableau de ses éléments aval et une alerte si sa vérification a échoué.
3. Lire l'aperçu, enregistrer le rapport, enregistrer puis rouvrir le projet.
4. Générer le dossier en DOCX et en XLSX, puis un rapport type en DOCX.

[Résultat attendu] Aperçu conforme à la structure conçue, page de garde du modèle comprise ; rapport retrouvé après réouverture ; dossier et rapport type commençant par la page de garde du modèle, champs remplacés, couleurs du modèle reprises ; modèle et documents non modifiés.
