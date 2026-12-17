# REQTRACK — Rapport de tests d'intégration (RTI)

| Référence | RTI_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-17 |
| Plan exécuté | PTI_REQTRACK |
| Niveau vérifié | SDS_REQTRACK |
| Version du logiciel | 0.9.0 |
| Statut | Campagne exécutée |

## 1. Objet

Ce rapport consigne les résultats de l'exécution du plan PTI_REQTRACK. Il est déclaré document modificateur de PTI_REQTRACK (`modifies: PTI` dans le projet) : chaque bloc complète le cas de même identifiant du plan, dont il ne reprend que le résultat. Chaque résultat suit le gabarit `[Test] <identifiant du cas> : <titre>` (titre facultatif), puis `[Resultat] PASS` (réussi) ou `[Resultat] FAIL` (échoué ou non exécuté) ; tout FAIL est suivi de `[Justification] <texte de la justification>`. La version du logiciel et la date de la campagne figurent dans l'en-tête. Exécution : automatisée (pytest), interface graphique pilotée sous affichage virtuel.

## 2. Synthèse

Rapport généré par REQTRACK à partir de « junit_integration.xml » le 2026-12-17.

Version testée : 0.9.0. Campagne du 2026-12-17 : 32 essais pytest du répertoire `tests/integration` (32 réussis, 0 en échec, 0 non exécutés), Python 3.14.6 sous Linux. Un cas est PASS si tous ses essais réussissent, FAIL sinon (échec ou essai non exécuté), avec la justification.

| Cas | PASS | FAIL |
|---|---|---|
| 22 | 22 | 0 |

## 3. Résultats

[Test] TI_REQTRACK_0010_a : Inspection de l'architecture

[Resultat] PASS

[Test] TI_REQTRACK_0020_a : Chaîne de persistance du projet

[Resultat] PASS

[Test] TI_REQTRACK_0030_a : Extraction et capture par le registre

[Resultat] PASS

[Test] TI_REQTRACK_0040_a : Cache de capture dans l'analyse

[Resultat] PASS

[Test] TI_REQTRACK_0050_a : Analyse complète de bout en bout

[Resultat] PASS

[Test] TI_REQTRACK_0060_a : Impact et comparaison sur deux versions

[Resultat] PASS

[Test] TI_REQTRACK_0070_a : Chaîne de génération des rapports

[Resultat] PASS

[Test] TI_REQTRACK_0080_a : Boucle JUnit vers rapport de test

[Resultat] PASS

[Test] TI_REQTRACK_0090_a : Ligne de commande de bout en bout

[Resultat] PASS

[Test] TI_REQTRACK_0100_a : IHM pilotée

[Resultat] PASS

[Test] TI_REQTRACK_0110_a : Propagation des erreurs entre composants

[Resultat] PASS

[Test] TI_REQTRACK_0120_a : Classification de dérivation dans l'analyse

[Resultat] PASS

[Test] TI_REQTRACK_0130_a : Garde d'écriture dans tous les composants

[Resultat] PASS

[Test] TI_REQTRACK_0140_a : Boucle JUnit vers rapport modificateur

[Resultat] PASS

[Test] TI_REQTRACK_0150_a : Révisions et structure dans l'analyse

[Resultat] PASS

[Test] TI_REQTRACK_0160_a : Tableau de bord, graphe et rapport

[Resultat] PASS

[Test] TI_REQTRACK_0170_a : Bibliothèque partagée par deux projets

[Resultat] PASS

[Test] TI_REQTRACK_0180_a : Documentation lue en DOCX et contenu riche de bout en bout

[Resultat] PASS

[Test] TI_REQTRACK_0190_a : Matrice de conformité de bout en bout

[Resultat] PASS

[Test] TI_REQTRACK_0200_a : Interface thémée de bout en bout

[Resultat] PASS

[Test] TI_REQTRACK_0210_a : Rapports conçus et modèle de document de bout en bout

[Resultat] PASS

[Test] TI_REQTRACK_0220_a : Vues filtrées de bout en bout

[Resultat] PASS
