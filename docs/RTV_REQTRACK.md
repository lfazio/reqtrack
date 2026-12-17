# REQTRACK — Rapport de tests de validation (RTV)

| Référence | RTV_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-17 |
| Plan exécuté | PTV_REQTRACK |
| Niveau vérifié | SRS_REQTRACK |
| Version du logiciel | 0.9.0 |
| Statut | Campagne exécutée |

## 1. Objet

Ce rapport consigne les résultats de l'exécution du plan PTV_REQTRACK. Il est déclaré document modificateur de PTV_REQTRACK (`modifies: PTV` dans le projet) : chaque bloc complète le cas de même identifiant du plan, dont il ne reprend que le résultat. Chaque résultat suit le gabarit `[Test] <identifiant du cas> : <titre>` (titre facultatif), puis `[Resultat] PASS` (réussi) ou `[Resultat] FAIL` (échoué ou non exécuté) ; tout FAIL est suivi de `[Justification] <texte de la justification>`. La version du logiciel et la date de la campagne figurent dans l'en-tête. Exécution : automatisée (pytest) ; démonstrations pilotées dans l'interface graphique sous affichage virtuel, avec captures d'écran ; inspections automatisées du dépôt.

## 2. Synthèse

Rapport généré par REQTRACK à partir de « junit_validation.xml » le 2026-12-17.

Version testée : 0.9.0. Campagne du 2026-12-17 : 73 essais pytest du répertoire `tests/validation` (73 réussis, 0 en échec, 0 non exécutés), Python 3.14.6 sous Linux. Un cas est PASS si tous ses essais réussissent, FAIL sinon (échec ou essai non exécuté), avec la justification.

| Cas | PASS | FAIL |
|---|---|---|
| 61 | 61 | 0 |

## 3. Résultats

[Test] TV_REQTRACK_0010_a : Cycle de vie et validation d'un projet

[Resultat] PASS

[Test] TV_REQTRACK_0020_a : Préférences utilisateur

[Resultat] PASS

[Test] TV_REQTRACK_0030_a : Type de document, début et fin d'élément

[Resultat] PASS

[Test] TV_REQTRACK_0040_a : Règles de référence

[Resultat] PASS

[Test] TV_REQTRACK_0050_a : Attributs et options des expressions

[Resultat] PASS

[Test] TV_REQTRACK_0060_a : Lignes ignorées et zone d'analyse

[Resultat] PASS

[Test] TV_REQTRACK_0070_a : Validation des règles

[Resultat] PASS

[Test] TV_REQTRACK_0080_a : Révisions et références obsolètes

[Resultat] PASS

[Test] TV_REQTRACK_0090_a : Bibliothèque de types

[Resultat] PASS

[Test] TV_REQTRACK_0100_a : Extraction DOCX

[Resultat] PASS

[Test] TV_REQTRACK_0110_a : Extraction PDF

[Resultat] PASS

[Test] TV_REQTRACK_0120_a : Extraction Markdown, texte et Unicode

[Resultat] PASS

[Test] TV_REQTRACK_0130_a : Extraction JUnit XML

[Resultat] PASS

[Test] TV_REQTRACK_0140_a : Extracteurs et points d'extension

[Resultat] PASS

[Test] TV_REQTRACK_0150_a : Robustesse

[Resultat] PASS

[Test] TV_REQTRACK_0160_a : Découpage et contenu des éléments

[Resultat] PASS

[Test] TV_REQTRACK_0170_a : Identifiants dupliqués

[Resultat] PASS

[Test] TV_REQTRACK_0180_a : Cache et performances

[Resultat] PASS

[Test] TV_REQTRACK_0190_a : Liens, niveaux multiples et cycles

[Resultat] PASS

[Test] TV_REQTRACK_0200_a : Couverture et anomalies de traçabilité

[Resultat] PASS

[Test] TV_REQTRACK_0210_a : Vérifications déclaratives

[Resultat] PASS

[Test] TV_REQTRACK_0220_a : Statuts de vérification

[Resultat] PASS

[Test] TV_REQTRACK_0230_a : Cohérence méthode et justification

[Resultat] PASS

[Test] TV_REQTRACK_0240_a : Conversion JUnit en rapport de test

[Resultat] PASS

[Test] TV_REQTRACK_0250_a : Impact amont et aval

[Resultat] PASS

[Test] TV_REQTRACK_0260_a : Instantané et comparaison

[Resultat] PASS

[Test] TV_REQTRACK_0270_a : Fenêtre principale et analyse non bloquante

[Resultat] PASS

[Test] TV_REQTRACK_0280_a : Éditeurs de projet, de types et de vérifications

[Resultat] PASS

[Test] TV_REQTRACK_0290_a : Vues d'analyse

[Resultat] PASS

[Test] TV_REQTRACK_0300_a : Testeur d'expressions régulières

[Resultat] PASS

[Test] TV_REQTRACK_0310_a : Rapports types et formats

[Resultat] PASS

[Test] TV_REQTRACK_0320_a : Assistant de rapport personnalisé

[Resultat] PASS

[Test] TV_REQTRACK_0330_a : Définitions de rapport en YAML

[Resultat] PASS

[Test] TV_REQTRACK_0340_a : Ligne de commande

[Resultat] PASS

[Test] TV_REQTRACK_0350_a : Inspection de l'environnement, du code et de la documentation

[Resultat] PASS

[Test] TV_REQTRACK_0360_a : Déclaration, classification et contrôle des exigences dérivées

[Resultat] PASS

[Test] TV_REQTRACK_0370_a : Rapport des exigences dérivées

[Resultat] PASS

[Test] TV_REQTRACK_0380_a : Exigences dérivées dans l'interface

[Resultat] PASS

[Test] TV_REQTRACK_0390_a : Intégrité des documents sources

[Resultat] PASS

[Test] TV_REQTRACK_0400_a : Documents modificateurs

[Resultat] PASS

[Test] TV_REQTRACK_0410_a : Modifications suivies dans les documents Word

[Resultat] PASS

[Test] TV_REQTRACK_0420_a : Titres et sections des éléments

[Resultat] PASS

[Test] TV_REQTRACK_0430_a : Tableau de bord

[Resultat] PASS

[Test] TV_REQTRACK_0440_a : Graphe des documents dans l'interface

[Resultat] PASS

[Test] TV_REQTRACK_0450_a : Graphe des documents dans les rapports

[Resultat] PASS

[Test] TV_REQTRACK_0460_a : Types génériques et bibliothèques

[Resultat] PASS

[Test] TV_REQTRACK_0470_a : Vérifications génériques

[Resultat] PASS

[Test] TV_REQTRACK_0480_a : Bibliothèques dans l'interface

[Resultat] PASS

[Test] TV_REQTRACK_0490_a : Tableaux et images des exigences Word

[Resultat] PASS

[Test] TV_REQTRACK_0500_a : Vue Document

[Resultat] PASS

[Test] TV_REQTRACK_0510_a : Numérotation des titres modifiable

[Resultat] PASS

[Test] TV_REQTRACK_0520_a : Matrice de conformité

[Resultat] PASS

[Test] TV_REQTRACK_0530_a : Matrice de conformité dans l'interface

[Resultat] PASS

[Test] TV_REQTRACK_0540_a : Présentation de l'interface

[Resultat] PASS

[Test] TV_REQTRACK_0550_a : Activation des vérifications

[Resultat] PASS

[Test] TV_REQTRACK_0560_a : Anomalies dans la liste des éléments

[Resultat] PASS

[Test] TV_REQTRACK_0570_a : Identification de la version

[Resultat] PASS

[Test] TV_REQTRACK_0580_a : Rapports conçus et modèle de document

[Resultat] PASS

[Test] TV_REQTRACK_0590_a : Concepteur de rapport dans l'interface

[Resultat] PASS

[Test] TV_REQTRACK_0600_a : Réponses admises des verdicts

[Resultat] PASS

[Test] TV_REQTRACK_0610_a : Vues filtrées

[Resultat] PASS
