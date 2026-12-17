# REQTRACK — Plan de tests d'intégration (PTI)

| Référence | PTI_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document vérifié | SDS_REQTRACK |
| Rapport associé | RTI_REQTRACK (généré depuis le rapport JUnit) |
| Statut | Projet — en relecture |

## 1. Objet et stratégie

Ce plan décrit les tests d'intégration de REQTRACK, qui vérifient les exigences de conception architecturale de SDS_REQTRACK : enchaînement des composants, interfaces, flux de données et principes transverses. Les cas de méthode T sont automatisés dans `tests/integration/` avec pytest ; chaque fonction de test porte l'identifiant du cas dans son nom. Le rapport RTI_REQTRACK est produit par `reqtrack junit2md` à partir du rapport JUnit de la campagne.

## 2. Environnement

Python 3.12, dépendances de `requirements.txt`, pytest, reportlab, Xvfb pour TI_REQTRACK_0100_a.

## 3. Cas de test

[Test] TI_REQTRACK_0010_a : Inspection de l'architecture

[Source] AL_REQTRACK_NFR_0010_a, AL_REQTRACK_NFR_0020_a, AL_REQTRACK_NFR_0030_a, AL_REQTRACK_NFR_0040_a, AL_REQTRACK_NFR_0050_a, AL_REQTRACK_NFR_0070_a

[Méthode] I

[Prérequis] Code source.

[Procédure]

1. Établir le graphe des imports entre sous-paquets (outil d'analyse statique ou `grep`).
2. Vérifier les imports des bibliothèques tierces, l'usage de `pathlib`, la localisation des appels système, des libellés et des ouvertures de fichiers texte.
3. Vérifier l'arborescence des tests et de la documentation.

[Résultat attendu] Dépendances unidirectionnelles conformes ; aucun import tkinter hors `gui` ; bibliothèques tierces importées via la fonction utilitaire ; appels système uniquement dans `reqtrack.system` ; libellés dans `reqtrack.i18n` ; encodage explicite ; organisation conforme.

[Test] TI_REQTRACK_0020_a : Chaîne de persistance du projet

[Source] AL_REQTRACK_FR_0010_a, AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a

[Méthode] T

[Prérequis] Projet de la documentation REQTRACK.

[Procédure]

1. Charger `docs/reqtrack_docs.rqtk.yaml`, valider, enregistrer dans un autre répertoire, recharger.
2. Comparer les objets du modèle et les clés de premier niveau du YAML.

[Résultat attendu] Objets identiques ; clés de premier niveau conformes au format ; aucun défaut de validation.

[Test] TI_REQTRACK_0030_a : Extraction et capture par le registre

[Source] AL_REQTRACK_FR_0030_a, AL_REQTRACK_FR_0040_a, AL_REQTRACK_FR_0050_a

[Méthode] T

[Prérequis] Mêmes exigences rédigées en DOCX, PDF et Markdown ; rapport JUnit.

[Procédure]

1. Pour chaque document, obtenir l'extracteur par le registre, extraire puis capturer avec le même type de document.

[Résultat attendu] Mêmes identifiants, titres, références et attributs pour les trois formats ; localisations propres à chaque format ; cas JUnit capturés.

[Test] TI_REQTRACK_0040_a : Cache de capture dans l'analyse

[Source] AL_REQTRACK_FR_0060_a

[Méthode] T

[Prérequis] Projet de la documentation REQTRACK ; extracteurs instrumentés pour compter leurs appels.

[Procédure]

1. Analyser deux fois ; modifier un document ; analyser ; modifier un type ; analyser.

[Résultat attendu] Aucun appel d'extracteur à la deuxième analyse ; seul le document modifié, puis les documents du type modifié, sont réextraits ; résultats identiques avec et sans cache.

[Test] TI_REQTRACK_0050_a : Analyse complète de bout en bout

[Source] AL_REQTRACK_FR_0070_a, AL_REQTRACK_FR_0080_a, AL_REQTRACK_FR_0090_a, AL_REQTRACK_FR_0110_a, AL_REQTRACK_FR_0220_a

[Méthode] T

[Prérequis] Projet de la documentation REQTRACK `docs/reqtrack_docs.rqtk.yaml` (douze documents sur quatre niveaux) et ses invariants attendus `tests/integration/expected_docs.yaml` : couverture de 100 % de chaque lien, aucune anomalie d'erreur ni d'avertissement hormis l'avertissement `conformity_unverified` de chaque besoin convenu C que la dernière campagne n'a pas vérifié (comparé un à un aux statuts V&V), unique exigence dérivée justifiée SDD_REQTRACK_NFR_0080_a, statut de chaque cas de test égal au verdict de son rapport, aucune exigence non testée.

[Procédure]

1. Lancer l'orchestrateur avec une fonction de progression enregistrant les appels.
2. Comparer couverture, anomalies, dérivations et statuts V&V aux invariants attendus.
3. Relancer en déclenchant l'annulation à 50 %.
4. Vérifier qu'aucun composant postérieur à la capture n'accède aux fichiers sources.

[Résultat attendu] Résultats égaux aux attendus ; progression croissante de 0 à 100 ; annulation effective ; résultat immuable ; aucun accès aux fichiers sources après la capture.

[Test] TI_REQTRACK_0060_a : Impact et comparaison sur deux versions

[Source] AL_REQTRACK_FR_0100_a

[Méthode] T

[Prérequis] Deux versions de la documentation REQTRACK : l'originale et une copie modifiée dans un répertoire temporaire (exigence SRS modifiée, exigence SDS supprimée, exigence SDD ajoutée).

[Procédure]

1. Analyser la version 1, enregistrer un instantané, analyser la version 2, comparer ; calculer l'impact d'un élément modifié.

[Résultat attendu] Différences et impacts égaux aux attendus.

[Test] TI_REQTRACK_0070_a : Chaîne de génération des rapports

[Source] AL_REQTRACK_FR_0120_a, AL_REQTRACK_FR_0130_a

[Méthode] T

[Prérequis] Résultat d'analyse du projet de la documentation REQTRACK.

[Procédure]

1. Pour chaque rapport type et un rapport personnalisé relu depuis le YAML, construire les données puis appeler chacun des rendus.
2. Enregistrer un rendu factice dans le registre et l'utiliser.

[Résultat attendu] Mêmes sections et lignes dans les trois formats ; rendu factice appelé avec les données construites.

[Test] TI_REQTRACK_0080_a : Boucle JUnit vers rapport de test

[Source] AL_REQTRACK_FR_0140_a

[Méthode] T

[Prérequis] Rapport JUnit d'une exécution de pytest sur des tests nommés d'après des identifiants TU.

[Procédure]

1. Convertir le rapport en Markdown, l'ajouter au projet comme document de rôle `résultat`, analyser.

[Résultat attendu] Chaque cas TU reçoit le verdict de son test pytest.

[Test] TI_REQTRACK_0090_a : Ligne de commande de bout en bout

[Source] AL_REQTRACK_FR_0150_a

[Méthode] T

[Prérequis] Interpréteur Python avec REQTRACK installé.

[Procédure]

1. Exécuter en sous-processus chaque sous-commande sur le projet de la documentation REQTRACK.

[Résultat attendu] Fichiers attendus produits ; codes de sortie 0, 1 et 2 dans les cas prévus.

[Test] TI_REQTRACK_0100_a : IHM pilotée

[Source] AL_REQTRACK_FR_0160_a, AL_REQTRACK_FR_0170_a, AL_REQTRACK_FR_0180_a, AL_REQTRACK_FR_0190_a, AL_REQTRACK_FR_0200_a

[Méthode] T

[Prérequis] Xvfb ; projet de la documentation REQTRACK.

[Procédure]

1. Instancier l'application, ouvrir le projet, lancer l'analyse et traiter les événements jusqu'au message de fin.
2. Vérifier le contenu de chaque onglet, la propagation d'une sélection, la modification du projet par les éditeurs et la génération d'un rapport depuis l'onglet Rapports.
3. Mesurer la durée maximale de traitement d'un événement tkinter pendant l'analyse.

[Résultat attendu] Onglets remplis conformément au résultat d'analyse ; sélection propagée ; projet marqué modifié ; rapport produit ; aucune durée de traitement supérieure à 200 ms.

[Test] TI_REQTRACK_0110_a : Propagation des erreurs entre composants

[Source] AL_REQTRACK_NFR_0060_a

[Méthode] T

[Prérequis] Projet comportant un document absent, un DOCX corrompu et une vérification d'extension levant une exception.

[Procédure]

1. Analyser par l'orchestrateur, par la CLI et par l'IHM.

[Résultat attendu] Les erreurs sont converties en anomalies de sévérité erreur dans les trois cas ; l'analyse se termine ; la CLI retourne 1.

[Test] TI_REQTRACK_0120_a : Classification de dérivation dans l'analyse

[Source] AL_REQTRACK_FR_0230_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK modifiée pour comporter des éléments des cinq classes de dérivation sur deux niveaux (SDS et SDD).

[Procédure]

1. Analyser par l'orchestrateur ; comparer classifications et décomptes aux attendus.
2. Vérifier que les anomalies, les données de l'onglet Éléments et la section `derived` d'un rapport utilisent les mêmes classifications.

[Résultat attendu] Classifications et décomptes égaux aux attendus et identiques dans les vérifications, l'IHM et les rapports.

[Test] TI_REQTRACK_0130_a : Garde d'écriture dans tous les composants

[Source] AL_REQTRACK_NFR_0080_a

[Méthode] T

[Prérequis] Projet de la documentation REQTRACK ; fonctions `open` et `os.replace` instrumentées pour enregistrer les ouvertures et renommages pendant le test.

[Procédure]

1. Exécuter une analyse complète, l'enregistrement du projet, un instantané, une comparaison, chaque rendu de rapport et une conversion JUnit.
2. Analyser le journal des ouvertures de fichiers.

[Résultat attendu] Les documents déclarés ne sont ouverts qu'en lecture ; toutes les ouvertures en écriture et tous les renommages sont précédés d'un appel à la garde d'écriture ; aucune écriture ne vise un document déclaré.

[Test] TI_REQTRACK_0140_a : Boucle JUnit vers rapport modificateur

[Source] AL_REQTRACK_FR_0240_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK ; rapport JUnit synthétique nommé d'après les 13 cas TI, dont un en échec, plus un identifiant absent du plan.

[Procédure]

1. Convertir le JUnit en rapport Markdown avec les titres du projet.
2. Réviser un cas du plan PTI de la copie (indice `b`), désigner le rapport produit comme document RTI (modificateur de PTI) et analyser.
3. Enregistrer le projet de la copie et exécuter `reqtrack analyse`.

[Résultat attendu] Bloc du cas révisé rattaché à l'indice `b` (avertissement), bloc inconnu signalé ; verdict et justification lus sur les cas du plan ; cas en échec FAILED et exigences SDS et SRS amont en échec ; les autres rapports complètent toujours leur plan ; décompte « 14 blocs, 13/13 » en ligne de commande ; documents originaux inchangés.
[Test] TI_REQTRACK_0150_a : Révisions et structure dans l'analyse

[Source] AL_REQTRACK_FR_0250_a, AL_REQTRACK_FR_0260_a

[Méthode] T

[Prérequis] Copie de l'exemple `examples/demo`, dont la spécification DOCX comporte des titres et des modifications suivies, et dont la documentation Markdown et le PDF comportent des titres et des signets.

[Procédure]

1. Analyser le projet sans cache, puis avec cache.
2. Changer la version analysée de la spécification (`revisions: original`) et analyser de nouveau.
3. Générer le rapport `liste_elements` avec les colonnes `section` et `revisions`.

[Résultat attendu] Texte inséré capturé et texte supprimé exclu en version révisée, l'inverse en version d'origine ; anomalie d'information sur la spécification ; section de chaque élément conforme au plan du document dans les trois formats ; sections et révisions identiques avec et sans cache ; colonnes du rapport renseignées ; documents inchangés.

[Test] TI_REQTRACK_0160_a : Tableau de bord, graphe et rapport

[Source] AL_REQTRACK_FR_0270_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel.

[Procédure]

1. Ouvrir la copie dans l'IHM et lancer l'analyse.
2. Lire le tableau de bord et le graphe des documents.
3. Générer un rapport comportant la section `documents_graph` dans les trois formats.
4. Inspecter les importations de `core/overview.py`.

[Résultat attendu] Tableau de bord, graphe et rapport présentent les mêmes documents, liens, taux et modificateurs que le résultat d'analyse ; graphe à un nœud par document et une arête par lien ou modificateur ; `core/overview.py` n'importe ni tkinter ni le paquet `gui`.

[Test] TI_REQTRACK_0170_a : Bibliothèque partagée par deux projets

[Source] AL_REQTRACK_FR_0280_a, AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0210_a

[Méthode] T

[Prérequis] Deux projets et une bibliothèque commune dans un répertoire temporaire ; documents Markdown.

[Procédure]

1. Analyser chaque projet : leurs documents utilisent un type générique de la bibliothèque avec des paramètres différents, et leurs vérifications citent des vérifications de la bibliothèque.
2. Modifier un type et une vérification de la bibliothèque, puis réanalyser les deux projets avec le cache.
3. Ajouter au second projet un type de même nom que celui de la bibliothèque, puis réanalyser.
4. Analyser la copie de la documentation REQTRACK, qui n'utilise que la bibliothèque standard.

[Résultat attendu] Éléments et anomalies attendus pour chaque projet ; après modification, captures recalculées et résultats changés dans les deux projets ; le type du projet l'emporte pour le seul second projet ; décomptes de la documentation inchangés ; empreintes des documents inchangées.

[Test] TI_REQTRACK_0180_a : Documentation lue en DOCX et contenu riche de bout en bout

[Source] AL_REQTRACK_FR_0290_a, AL_REQTRACK_FR_0040_a, AL_REQTRACK_FR_0050_a, AL_REQTRACK_FR_0060_a, AL_REQTRACK_FR_0220_a

[Méthode] T

[Prérequis] Copies de la documentation REQTRACK et de l'exemple de démonstration ; répertoire temporaire.

[Procédure]

1. Pour chaque document du projet de la documentation lu en DOCX, capturer le DOCX et sa source Markdown.
2. Analyser la copie de la documentation : couverture, anomalies, plan de la SRS et tableaux de ses exigences.
3. Analyser la copie de la démonstration sans cache puis avec cache, et générer la présentation de sa spécification.

[Résultat attendu] Mêmes identifiants, titres, références et attributs dans le DOCX et dans sa source ; aucun élément ne déborde sur le titre suivant ; 7 liens à 100 %, aucune erreur ; plan de la SRS conforme à ses titres, tableaux rattachés à leurs exigences ; images de la démonstration servies depuis le cache, identiques ; empreintes des documents inchangées.

[Test] TI_REQTRACK_0190_a : Matrice de conformité de bout en bout

[Source] AL_REQTRACK_FR_0300_a, AL_REQTRACK_FR_0020_a, AL_REQTRACK_FR_0110_a, AL_REQTRACK_FR_0120_a, AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0280_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK, avec son fichier des accords ; répertoire temporaire.

[Procédure]

1. Capturer le besoin depuis son DOCX et depuis sa source Markdown ; comparer les niveaux attendus.
2. Analyser la copie : lire la matrice du besoin, sa synthèse et les anomalies de conformité.
3. Modifier un accord par l'API, enregistrer le projet, le recharger et l'analyser de nouveau.
4. Générer le rapport type `matrice_conformite` dans les trois formats et relire chaque fichier.

[Résultat attendu] Niveaux attendus identiques dans le DOCX et dans sa source ; toutes les exigences du besoin attendues et convenues C et couvertes, taux 100 % ; statut V&V de chaque ligne égal à celui de l'analyse, avertissement `conformity_unverified` pour chaque besoin que la dernière campagne n'a pas vérifié et pour lui seul, aucune autre anomalie de conformité ; accord modifié relu après rechargement et seul fichier des accords réécrit ; rapports conformes à la matrice ; empreintes des documents inchangées.

[Test] TI_REQTRACK_0200_a : Interface thémée de bout en bout

[Source] AL_REQTRACK_NFR_0090_a, AL_REQTRACK_FR_0180_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel ; bibliothèque ttkbootstrap installée.

[Procédure]

1. Lancer l'IHM au thème par défaut, ouvrir et analyser la copie ; afficher chaque onglet en mesurant la durée de son affichage.
2. Relever les couleurs des marques des vues Conformité, Anomalies et Couverture ; appliquer successivement un autre thème clair, le thème standard et le thème par défaut, en mesurant chaque changement.
3. Ouvrir le dialogue d'un document et l'éditeur de type de la SRS à leur taille par défaut.

[Résultat attendu] Chaque onglet affiché en moins de 200 ms ; chaque changement de thème en moins de 1 s, sans nouvelle analyse : même résultat, même projet non modifié, mêmes couleurs de marques, synthèse et liste des éléments conservées ; boutons des dialogues visibles dans leur fenêtre ; empreintes des documents inchangées.

[Test] TI_REQTRACK_0210_a : Rapports conçus et modèle de document de bout en bout

[Source] AL_REQTRACK_FR_0310_a, AL_REQTRACK_FR_0120_a, AL_REQTRACK_FR_0130_a, AL_REQTRACK_FR_0150_a, AL_REQTRACK_FR_0200_a, AL_REQTRACK_FR_0210_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK, avec son modèle de document `modeles/modele_reqtrack.docx` ; répertoire temporaire.

[Procédure]

1. Analyser la copie ; produire les rapports types conçus `fiches_exigences` et `dossier_verification` dans les trois formats et relire chaque fichier.
2. Produire en ligne de commande le rapport `fiches_srs` du projet, qui utilise le modèle, dans les trois formats ; relire la page de garde, les styles, l'en-tête et le pied de page.
3. Déclarer le modèle comme modèle par défaut de la copie ; produire un rapport type en DOCX ; le produire de nouveau avec `--no-template`.

[Résultat attendu] Fiches, tests et tableaux aval conformes au graphe et à la V&V de l'analyse ; rapport `fiches_srs` portant la page de garde du modèle, ses champs remplacés, ses styles et son en-tête ; rapport type commençant par la page de garde du modèle, puis sans elle avec `--no-template` ; empreintes des documents et du modèle inchangées.

[Test] TI_REQTRACK_0220_a : Vues filtrées de bout en bout

[Source] AL_REQTRACK_FR_0320_a, AL_REQTRACK_FR_0110_a, AL_REQTRACK_FR_0120_a, AL_REQTRACK_FR_0150_a, AL_REQTRACK_FR_0160_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK à laquelle sont ajoutées deux vues : `D` (exigences de la SRS justifiées par démonstration) et `T-NFR` (exigences de la SRS justifiées par essai, et éléments de la SDD portant une justification) ; répertoire temporaire ; affichage virtuel.

[Procédure]

1. Analyser la copie ; appliquer la vue `D` ; relever les éléments de chaque document, la couverture, les anomalies, les statuts de vérification et les blocs du rapport de tests de validation.
2. Appliquer la vue `T-NFR` depuis la vue `D` ; relever les références de la SDS du résultat complet.
3. Exécuter `reqtrack analyse --view D --fail-on error` puis `reqtrack report --preset synthese_couverture --view D`.
4. Dans l'IHM, ouvrir la copie avec le résultat de l'analyse, appliquer successivement `D`, `T-NFR` et le projet complet, puis afficher l'onglet Projet.

[Résultat attendu] Vue `D` : exigences de la SRS justifiées par démonstration exactement ; dans la SDS et le plan de validation, exactement les éléments qui les citent ; besoins limités à ceux qu'elles citent ; couverture de 100 % sur chaque lien de la vue, sans plan d'acceptation ; ni élément non couvert, ni référence inconnue, ni accord inconnu ; statuts de vérification des exigences retenues égaux à ceux du projet complet ; blocs du rapport de validation des seuls cas retenus. Vue `T-NFR` calculée depuis le résultat complet, exigences de la SRS justifiées par essai seulement ; résultat complet inchangé. Commande : code 0, ligne « Vue : D (SRS.justification ~ ^D$) — Exigences démontrées », couverture complète du plan de validation ; rapport portant « Vue » dans son en-tête. IHM : chaque changement de vue en moins de 5 s, sans nouvelle analyse ; nombre d'éléments de la vue `D` dans l'onglet Projet égal à celui de sa projection. Empreintes des documents inchangées.
