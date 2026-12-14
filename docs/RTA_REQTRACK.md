# REQTRACK — Rapport de tests d'acceptation (RTA)

| Référence | RTA_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-14 |
| Plan exécuté | PTA_REQTRACK |
| Niveau vérifié | BU_REQTRACK |
| Version du logiciel | 0.8.0 |
| Statut | Campagne exécutée |

## 1. Objet

Ce rapport consigne les résultats de l'exécution du plan PTA_REQTRACK. Il est déclaré document modificateur de PTA_REQTRACK (`modifies: PTA` dans le projet) : chaque bloc complète le cas de même identifiant du plan, dont il ne reprend que le résultat. Chaque résultat suit le gabarit `[Test] <identifiant du cas> : <titre>` (titre facultatif), puis `[Resultat] PASS` (réussi) ou `[Resultat] FAIL` (échoué ou non exécuté) ; tout FAIL est suivi de `[Justification] <texte de la justification>`. La version du logiciel et la date de la campagne figurent dans l'en-tête. Exécution : automatisée (pytest) ; parcours de l'utilisateur pilotés dans l'interface graphique et la ligne de commande sur des copies de la documentation et de l'exemple, avec captures d'écran.

## 2. Synthèse

Rapport généré par REQTRACK à partir de « junit_acceptance.xml » le 2026-12-14.

Version testée : 0.8.0. Campagne du 2026-12-14 : 22 essais pytest du répertoire `tests/acceptance` (22 réussis, 0 en échec, 0 non exécutés), Python 3.12.3 sous Linux. Un cas est PASS si tous ses essais réussissent, FAIL sinon (échec ou essai non exécuté), avec la justification. Le cas TA_REQTRACK_0008_a est complété par l'intégration continue (workflow GitHub Actions « Portabilité », exécution 49319903078 du 2026-12-14 sur le commit 15051f2) : Linux 3.12 : 550 essais, 0 en échec; Windows 3.12 : 550 essais, 0 en échec. Pire événement de l'interface pendant l'analyse du projet volumineux (TV_REQTRACK_0270_a) : Linux 3.12 25.4 ms, Windows 3.12 139.5 ms.

| Cas | PASS | FAIL |
|---|---|---|
| 21 | 21 | 0 |

## 3. Résultats

[Test] TA_REQTRACK_0001_a : Traçabilité de la documentation de REQTRACK

[Resultat] PASS

[Test] TA_REQTRACK_0002_a : Projet utilisateur mêlant DOCX, PDF et Markdown

[Resultat] PASS

[Test] TA_REQTRACK_0003_a : Cycle en V complet avec résultats de tests

[Resultat] PASS

[Test] TA_REQTRACK_0004_a : Impact d'une évolution d'exigence

[Resultat] PASS

[Test] TA_REQTRACK_0005_a : Rapports types dans les trois formats

[Resultat] PASS

[Test] TA_REQTRACK_0006_a : Rapport personnalisé par l'assistant

[Resultat] PASS

[Test] TA_REQTRACK_0007_a : Intégration continue

[Resultat] PASS

[Test] TA_REQTRACK_0008_a : Portabilité

[Resultat] PASS

[Test] TA_REQTRACK_0009_a : Volumétrie

[Resultat] PASS

[Test] TA_REQTRACK_0010_a : Extension par un module externe

[Resultat] PASS

[Test] TA_REQTRACK_0011_a : Revue de qualité

[Resultat] PASS

[Test] TA_REQTRACK_0012_a : Exigences dérivées

[Resultat] PASS

[Test] TA_REQTRACK_0013_a : Documents initiaux jamais modifiés

[Resultat] PASS

[Test] TA_REQTRACK_0014_a : Rapports de test complétant les plans

[Resultat] PASS

[Test] TA_REQTRACK_0015_a : Documents Word révisés et structure des documents

[Resultat] PASS

[Test] TA_REQTRACK_0016_a : Vue d'ensemble et graphe des documents

[Resultat] PASS

[Test] TA_REQTRACK_0017_a : Types et vérifications partagés entre projets

[Resultat] PASS

[Test] TA_REQTRACK_0018_a : Lecture d'une spécification Word avec tableaux et images

[Resultat] PASS

[Test] TA_REQTRACK_0019_a : Matrice de conformité pour le client

[Resultat] PASS

[Test] TA_REQTRACK_0020_a : Revue des anomalies et mise au point des vérifications

[Resultat] PASS

[Test] TA_REQTRACK_0021_a : Conception d'un dossier de fiches avec le modèle de l'entreprise

[Resultat] PASS
