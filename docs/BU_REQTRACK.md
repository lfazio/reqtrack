# REQTRACK — Expression de besoin

| Référence | BU_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Statut | Projet — en relecture |

## 1. Objet

Ce document exprime le besoin à l'origine de l'outil **REQTRACK**, outil générique de gestion de la traçabilité des exigences entre documents d'ingénierie, équivalent fonctionnel de Reqtify, développé en Python avec une interface graphique tkinter.

Chaque besoin est identifié par une étiquette `[Besoin] BU_REQTRACK_NNNN : Titre`. Ces besoins sont les sources de la spécification des exigences logicielles (SRS_REQTRACK) et sont vérifiés par le plan de tests d'acceptation (PTA_REQTRACK). Chaque besoin porte le niveau de conformité attendu, `[Conformité] C`, `PC`, `NC` ou `N/A`, à partir duquel REQTRACK établit sa propre matrice de conformité (BU_REQTRACK_0030).

## 2. Contexte

Les projets soumis à un cycle en V produisent des documents de spécification, de conception, de plans de test et de rapports de test dans des formats hétérogènes (Word, PDF, Markdown, rapports d'outils de test). Les exigences y sont repérées par des conventions d'écriture propres à chaque projet. Il faut pouvoir capturer ces exigences, établir les liens entre niveaux, détecter les trous de couverture et produire des rapports de traçabilité et de vérification, sans dépendre d'un outil commercial et sans adapter le code à chaque convention.

## 3. Besoins

[Besoin] BU_REQTRACK_0001 : Capture dans des documents hétérogènes

L'utilisateur a besoin de capturer des exigences et des éléments de test dans des documents Word (DOCX), PDF et Markdown, ainsi que dans les rapports produits par les outils de test automatisés.

[Conformité] C

[Besoin] BU_REQTRACK_0002 : Formats d'exigences définis par expressions régulières

L'utilisateur a besoin de décrire librement la forme des identifiants, titres, références et attributs des exigences à l'aide d'expressions régulières complètes (groupes nommés, options, assertions).

[Conformité] C

[Besoin] BU_REQTRACK_0003 : Outil générique configurable sans programmation

L'utilisateur a besoin d'adapter l'outil à n'importe quelle convention documentaire et à n'importe quelle organisation de projet par simple configuration, sans modifier le code source.

[Conformité] C

[Besoin] BU_REQTRACK_0004 : Traçabilité multi-niveaux

L'utilisateur a besoin d'établir des liens de traçabilité entre un nombre quelconque de niveaux de documents (besoin, spécification, conception, tests…), un document pouvant avoir plusieurs documents amont et aval.

[Conformité] C

[Besoin] BU_REQTRACK_0005 : Analyse de couverture et détection d'anomalies

L'utilisateur a besoin de connaître le taux de couverture de chaque niveau et la liste des anomalies : exigences non couvertes, références inconnues, exigences dérivées, doublons, attributs non conformes.

[Conformité] C

[Besoin] BU_REQTRACK_0006 : Analyse d'impact

L'utilisateur a besoin de connaître, pour une exigence donnée, l'ensemble des éléments amont dont elle découle et des éléments aval qui en dépendent.

[Conformité] C

[Besoin] BU_REQTRACK_0007 : Couverture du cycle en V complet

L'utilisateur a besoin de prendre en compte les plans de test et les rapports de test de chaque niveau (unitaire, intégration, validation, acceptation) afin de connaître le statut de vérification de chaque exigence.

[Conformité] C

[Besoin] BU_REQTRACK_0008 : Rapports types

L'utilisateur a besoin de produire sans paramétrage des rapports standard : synthèse de couverture, matrices de traçabilité et de vérification, listes d'anomalies, d'exigences non couvertes et de tests en échec.

[Conformité] C

[Besoin] BU_REQTRACK_0009 : Rapports personnalisés

L'utilisateur a besoin de composer ses propres rapports en choisissant les sections, les documents, les colonnes, les filtres et l'ordre de tri, et de réutiliser ces définitions.

[Conformité] C

[Besoin] BU_REQTRACK_0010 : Formats de rapport HTML, DOCX et XLSX

L'utilisateur a besoin d'obtenir les rapports en HTML (consultation), DOCX (intégration documentaire) et XLSX (exploitation tabulaire).

[Conformité] C

[Besoin] BU_REQTRACK_0011 : Interface graphique

L'utilisateur a besoin d'une interface graphique de bureau, réalisée avec tkinter, pour configurer le projet, mettre au point les expressions régulières, naviguer dans les exigences et la traçabilité, et produire les rapports.

[Conformité] C

[Besoin] BU_REQTRACK_0012 : Utilisation en ligne de commande

L'utilisateur a besoin d'exécuter les analyses et la génération de rapports en ligne de commande, notamment dans une chaîne d'intégration continue.

[Conformité] C

[Besoin] BU_REQTRACK_0013 : Configuration et métadonnées au format YAML

L'utilisateur a besoin que la configuration du projet et toutes les métadonnées produites par l'outil soient conservées dans des fichiers YAML lisibles et gérables en configuration.

[Conformité] C

[Besoin] BU_REQTRACK_0014 : Portabilité

L'utilisateur a besoin d'utiliser l'outil sous Windows et Linux avec Python 3.12 ou supérieur et un nombre limité de bibliothèques tierces.

[Conformité] C

[Besoin] BU_REQTRACK_0015 : Performances

L'utilisateur a besoin d'analyser des projets de plusieurs milliers d'exigences et de plusieurs centaines de pages en un temps compatible avec un usage interactif.

[Conformité] C

[Besoin] BU_REQTRACK_0016 : Extensibilité

L'utilisateur a besoin de pouvoir ajouter de nouveaux formats de documents, de nouveaux formats de rapport et de nouvelles vérifications sous forme d'extensions.

[Conformité] C

[Besoin] BU_REQTRACK_0017 : Gestion des évolutions

L'utilisateur a besoin de gérer les indices de révision des exigences, de détecter les références obsolètes et de comparer l'état courant à un état de référence pour identifier les éléments modifiés et leurs impacts.

[Conformité] C

[Besoin] BU_REQTRACK_0018 : Qualité et maintenabilité

L'utilisateur a besoin d'un outil documenté, testé automatiquement et maintenable, dont la documentation d'ingénierie est elle-même traçable par l'outil.

[Conformité] C

[Besoin] BU_REQTRACK_0019 : Détection des exigences dérivées

L'utilisateur a besoin d'identifier automatiquement les exigences dérivées, c'est-à-dire les exigences introduites à un niveau sans être issues d'une exigence de niveau supérieur, qu'elles soient déclarées comme telles ou non.

[Conformité] C

[Besoin] BU_REQTRACK_0020 : Justification des exigences dérivées

L'utilisateur a besoin que chaque exigence dérivée soit explicitement déclarée et justifiée dans le document qui la porte, et de contrôler la présence et la cohérence de ces justifications.

[Conformité] C

[Besoin] BU_REQTRACK_0021 : Documents sources en lecture seule

Les documents sont la base de données des exigences : ils constituent l'unique référence. L'utilisateur a besoin que l'outil ne modifie jamais les documents initiaux, sous aucune forme, et que toutes les informations produites par l'outil soient conservées dans des fichiers distincts.

[Conformité] C

[Besoin] BU_REQTRACK_0022 : Rapports de test complétant les plans

L'utilisateur a besoin de déclarer qu'un rapport de test complète un plan de test : le rapport ne porte que les résultats des cas définis dans le plan (verdict, justification), sans en répéter les références ni le contenu, et ces résultats sont attribués aux cas du plan pour l'analyse de vérification.
[Conformité] C

[Besoin] BU_REQTRACK_0023 : Documents Word en cours de révision

L'utilisateur a besoin d'analyser des documents Word qui comportent des modifications suivies non encore acceptées. Le texte analysé est celui du document révisé ou, à son choix, celui d'origine. Les éléments touchés par une révision en attente lui sont signalés.

[Conformité] C

[Besoin] BU_REQTRACK_0024 : Structure des documents

L'utilisateur a besoin de connaître la place de chaque élément dans le plan de son document. Les titres et sous-titres des documents Word, PDF et Markdown sont reconnus, et chaque élément est rattaché à la section qui le contient.

[Conformité] C

[Besoin] BU_REQTRACK_0025 : Vue d'ensemble du projet

L'utilisateur a besoin d'un tableau de bord simplifié qui donne d'un coup d'œil l'état du projet :
- nombre de documents et d'éléments ;
- couverture de chaque lien ;
- état de vérification des exigences ;
- anomalies ;
- documents en cours de révision.

[Conformité] C

[Besoin] BU_REQTRACK_0026 : Représentation graphique des documents

L'utilisateur a besoin d'une vue graphique des documents du projet et des liens qui les relient, documents modificateurs compris, avec le taux de couverture de chaque lien. Cette vue est disponible dans l'interface et dans les rapports.

[Conformité] C

[Besoin] BU_REQTRACK_0027 : Types d'analyse et vérifications partagés

L'utilisateur a besoin de définir une seule fois la manière de reconnaître les éléments d'une convention documentaire, ainsi que les vérifications qui s'y appliquent. Il veut paramétrer ces définitions génériques (préfixe des identifiants, balises…) et les partager entre les documents d'un projet et entre plusieurs projets. Il garde la possibilité de définir ou d'adapter des types de documents et des vérifications propres à un projet.

[Conformité] C

[Besoin] BU_REQTRACK_0028 : Tableaux et images des exigences Word

Dans les documents Word, la description d'une exigence comporte souvent des tableaux (seuils, cas, états) et des images (schémas, chronogrammes). L'utilisateur a besoin que ces tableaux et ces images soient importés avec l'exigence qu'ils décrivent, qu'il les retrouve dans l'interface et dans les rapports, et qu'une modification d'une image soit prise en compte comme une modification de l'exigence.

[Conformité] C

[Besoin] BU_REQTRACK_0029 : Lecture des exigences dans le plan de leur document

L'utilisateur a besoin de lire les éléments capturés d'un document dans l'ordre et le plan de ce document, titres et sous-titres compris, comme s'il lisait le document initial. Il passe de cette lecture à l'analyse de chaque élément, et peut produire la même présentation dans un rapport.

[Conformité] C

[Besoin] BU_REQTRACK_0030 : Matrice de conformité

L'utilisateur a besoin d'établir la matrice de conformité d'un document de besoins vis-à-vis de son client. Le document indique, pour chaque exigence, le niveau de conformité attendu : conforme (C), partiellement conforme (PC), non conforme (NC) ou non applicable (N/A). L'utilisateur saisit dans l'outil le niveau convenu avec le client, avec un commentaire, sans modifier le document. L'outil construit automatiquement la justification de chaque exigence à partir de la traçabilité et des résultats de vérification, signale les incohérences entre le niveau attendu, le niveau convenu et l'état de vérification, et présente la matrice dans l'interface et dans les rapports.

[Conformité] C

[Besoin] BU_REQTRACK_0031 : Conception graphique des rapports

L'utilisateur a besoin de concevoir graphiquement ses propres rapports, sans écrire de code. Il organise les éléments capturés à sa guise : boucles sur les documents, les éléments, leurs liens amont et aval, leurs tests et leurs résultats, regroupements, tris et conditions. Il règle la mise en page : titres, fiches, tableaux, contenu des exigences, sauts de page, sommaire, en-têtes et pieds de page. Un aperçu lui montre le résultat pendant qu'il le compose. La présentation peut venir d'un modèle Word de son entreprise, qui fournit la page de garde type, les couleurs, les polices et les styles des rapports, sans que ce modèle soit jamais modifié.

[Conformité] C
