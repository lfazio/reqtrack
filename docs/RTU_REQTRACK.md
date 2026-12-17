# REQTRACK — Rapport de tests unitaires (RTU)

| Référence | RTU_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-17 |
| Plan exécuté | PTU_REQTRACK |
| Niveau vérifié | SDD_REQTRACK |
| Version du logiciel | 0.9.0 |
| Statut | Campagne exécutée |

## 1. Objet

Ce rapport consigne les résultats de l'exécution du plan PTU_REQTRACK. Il est déclaré document modificateur de PTU_REQTRACK (`modifies: PTU` dans le projet) : chaque bloc complète le cas de même identifiant du plan, dont il ne reprend que le résultat. Chaque résultat suit le gabarit `[Test] <identifiant du cas> : <titre>` (titre facultatif), puis `[Resultat] PASS` (réussi) ou `[Resultat] FAIL` (échoué ou non exécuté) ; tout FAIL est suivi de `[Justification] <texte de la justification>`. La version du logiciel et la date de la campagne figurent dans l'en-tête. Exécution : automatisée (pytest).

## 2. Synthèse

Rapport généré par REQTRACK à partir de « junit_unit.xml » le 2026-12-17.

Version testée : 0.9.0. Campagne du 2026-12-17 : 439 essais pytest du répertoire `tests/unit` (439 réussis, 0 en échec, 0 non exécutés), Python 3.14.6 sous Linux. Un cas est PASS si tous ses essais réussissent, FAIL sinon (échec ou essai non exécuté), avec la justification.

| Cas | PASS | FAIL |
|---|---|---|
| 65 | 65 | 0 |

## 3. Résultats

[Test] TU_REQTRACK_0010_a : Import paresseux des dépendances

[Resultat] PASS

[Test] TU_REQTRACK_0020_a : Ouverture de fichier et répertoire de configuration

[Resultat] PASS

[Test] TU_REQTRACK_0030_a : Fonction de traduction

[Resultat] PASS

[Test] TU_REQTRACK_0040_a : Lecture et écriture des textes

[Resultat] PASS

[Test] TU_REQTRACK_0050_a : Hiérarchie d'exceptions

[Resultat] PASS

[Test] TU_REQTRACK_0060_a : Inspection de l'organisation du code et des tests

[Resultat] PASS

[Test] TU_REQTRACK_0070_a : Texte source et localisation

[Resultat] PASS

[Test] TU_REQTRACK_0080_a : Règles et compilation

[Resultat] PASS

[Test] TU_REQTRACK_0090_a : Classes Projet et Élément

[Resultat] PASS

[Test] TU_REQTRACK_0100_a : Chargement, enregistrement et schéma YAML

[Resultat] PASS

[Test] TU_REQTRACK_0110_a : Validation du projet

[Resultat] PASS

[Test] TU_REQTRACK_0120_a : Bibliothèque de types et préférences

[Resultat] PASS

[Test] TU_REQTRACK_0130_a : Extracteur DOCX

[Resultat] PASS

[Test] TU_REQTRACK_0140_a : Extracteur PDF

[Resultat] PASS

[Test] TU_REQTRACK_0150_a : Extracteur texte

[Resultat] PASS

[Test] TU_REQTRACK_0160_a : Extracteur JUnit

[Resultat] PASS

[Test] TU_REQTRACK_0170_a : Prétraitement

[Resultat] PASS

[Test] TU_REQTRACK_0180_a : Découpage

[Resultat] PASS

[Test] TU_REQTRACK_0190_a : Références et attributs

[Resultat] PASS

[Test] TU_REQTRACK_0200_a : Cache de capture

[Resultat] PASS

[Test] TU_REQTRACK_0210_a : Index et cycles de documents

[Resultat] PASS

[Test] TU_REQTRACK_0220_a : Résolution des références

[Resultat] PASS

[Test] TU_REQTRACK_0230_a : Couverture et dérivés

[Resultat] PASS

[Test] TU_REQTRACK_0240_a : Vérifications intégrées

[Resultat] PASS

[Test] TU_REQTRACK_0250_a : Vérifications déclaratives

[Resultat] PASS

[Test] TU_REQTRACK_0260_a : Verdicts, statut des tests et tests sans résultat

[Resultat] PASS

[Test] TU_REQTRACK_0270_a : Statut de vérification et propagation

[Resultat] PASS

[Test] TU_REQTRACK_0280_a : Parcours d'impact

[Resultat] PASS

[Test] TU_REQTRACK_0290_a : Instantané et comparaison

[Resultat] PASS

[Test] TU_REQTRACK_0300_a : Orchestrateur

[Resultat] PASS

[Test] TU_REQTRACK_0310_a : Spécification, constructeurs et rapports types

[Resultat] PASS

[Test] TU_REQTRACK_0320_a : Rendus et génération

[Resultat] PASS

[Test] TU_REQTRACK_0330_a : Conversion JUnit

[Resultat] PASS

[Test] TU_REQTRACK_0340_a : Analyse des arguments et codes de sortie

[Resultat] PASS

[Test] TU_REQTRACK_0350_a : Application et exécuteur d'analyse

[Resultat] PASS

[Test] TU_REQTRACK_0360_a : Éditeurs

[Resultat] PASS

[Test] TU_REQTRACK_0370_a : Vues d'analyse

[Resultat] PASS

[Test] TU_REQTRACK_0380_a : Testeur regex et assistant de rapport

[Resultat] PASS

[Test] TU_REQTRACK_0390_a : Algorithme de classification de dérivation

[Resultat] PASS

[Test] TU_REQTRACK_0400_a : Journalisation

[Resultat] PASS

[Test] TU_REQTRACK_0410_a : Garde d'écriture

[Resultat] PASS

[Test] TU_REQTRACK_0420_a : Documents modificateurs

[Resultat] PASS

[Test] TU_REQTRACK_0430_a : Texte des paragraphes DOCX et révisions

[Resultat] PASS

[Test] TU_REQTRACK_0440_a : Titres et sections

[Resultat] PASS

[Test] TU_REQTRACK_0450_a : Données de la vue d'ensemble

[Resultat] PASS

[Test] TU_REQTRACK_0460_a : Section graphe des documents, colonnes section et révisions

[Resultat] PASS

[Test] TU_REQTRACK_0470_a : Onglets Tableau de bord et Graphe des documents

[Resultat] PASS

[Test] TU_REQTRACK_0480_a : Types génériques, bibliothèques et vérifications génériques

[Resultat] PASS

[Test] TU_REQTRACK_0490_a : IHM des bibliothèques

[Resultat] PASS

[Test] TU_REQTRACK_0500_a : Tableaux et images DOCX, rattachement aux éléments

[Resultat] PASS

[Test] TU_REQTRACK_0510_a : Blocs, plan et rapports enrichis

[Resultat] PASS

[Test] TU_REQTRACK_0520_a : Onglet Document et détail enrichi

[Resultat] PASS

[Test] TU_REQTRACK_0530_a : Numérotation des titres et page Structure de l'éditeur

[Resultat] PASS

[Test] TU_REQTRACK_0540_a : Matrice de conformité

[Resultat] PASS

[Test] TU_REQTRACK_0550_a : Onglet Conformité

[Resultat] PASS

[Test] TU_REQTRACK_0560_a : Thème de l'interface

[Resultat] PASS

[Test] TU_REQTRACK_0570_a : Activation des vérifications

[Resultat] PASS

[Test] TU_REQTRACK_0580_a : Anomalies dans l'onglet Éléments

[Resultat] PASS

[Test] TU_REQTRACK_0590_a : Modèle et moteur des rapports conçus

[Resultat] PASS

[Test] TU_REQTRACK_0600_a : Rendus des rapports conçus

[Resultat] PASS

[Test] TU_REQTRACK_0610_a : Concepteur de rapport et aperçu

[Resultat] PASS

[Test] TU_REQTRACK_0620_a : Modèle de document Word

[Resultat] PASS

[Test] TU_REQTRACK_0630_a : Réponses admises des verdicts

[Resultat] PASS

[Test] TU_REQTRACK_0640_a : Couverture par plusieurs documents aval de même nature

[Resultat] PASS

[Test] TU_REQTRACK_0650_a : Vues filtrées

[Resultat] PASS
