# REQTRACK — Plan de tests de validation (PTV)

| Référence | PTV_REQTRACK |
|---|---|
| Version | 1.0 (indice a) |
| Date | 2026-12-08 |
| Document vérifié | SRS_REQTRACK |
| Rapport associé | RTV_REQTRACK |
| Statut | Projet — en relecture |

## 1. Objet et stratégie

Ce plan décrit les tests de validation de REQTRACK, qui vérifient chaque exigence de SRS_REQTRACK sur le logiciel intégré, par l'interface en ligne de commande, par l'API Python publique ou par l'IHM. La méthode `[Méthode]` de chaque cas appartient à la justification `[Justification]` des exigences vérifiées. Les cas de méthode T sont automatisés dans `tests/validation/` (nom de fonction contenant l'identifiant du cas) ; les cas D sont des démonstrations pilotées depuis l'IHM ; les cas I sont des inspections.

## 2. Environnement

- Python 3.12, dépendances de `requirements.txt`, pytest, reportlab (génération de PDF de test).
- Jeux d'essai : `tests/data/` (DOCX, PDF, Markdown, JUnit générés par les fixtures), documentation `docs/`.
- IHM sous Xvfb pour les démonstrations automatisées par captures d'écran.

## 3. Cas de test

### 3.1 Projet et règles

[Test] TV_REQTRACK_0010_a : Cycle de vie et validation d'un projet

[Source] SP_REQTRACK_FR_0101_a, SP_REQTRACK_FR_0102_a, SP_REQTRACK_FR_0103_a, SP_REQTRACK_FR_0105_a

[Méthode] T

[Prérequis] Répertoire temporaire contenant trois documents.

[Procédure]

1. Créer par l'API un projet déclarant trois documents, deux types, deux liens, une vérification et un rapport ; l'enregistrer.
2. Relire le fichier YAML produit et le recharger.
3. Déplacer le répertoire complet et recharger le projet.
4. Charger des projets erronés : alias dupliqué, type inconnu, lien vers alias inexistant, expression invalide, groupe `id` absent.

[Résultat attendu] Le YAML contient toutes les sections et des chemins relatifs ; le rechargement restitue un projet identique, y compris après déplacement ; chaque projet erroné produit un défaut indiquant le chemin de clé YAML.

[Test] TV_REQTRACK_0020_a : Préférences utilisateur

[Source] SP_REQTRACK_FR_0104_a

[Méthode] D

[Prérequis] IHM lancée avec un répertoire de préférences vierge.

[Procédure]

1. Ouvrir successivement deux projets, redimensionner la fenêtre, quitter.
2. Relancer l'IHM et ouvrir le menu Fichier > Récents.

[Résultat attendu] Les deux projets figurent dans les récents ; la fenêtre retrouve sa géométrie ; le fichier `settings.yaml` est présent dans le répertoire de configuration.

[Test] TV_REQTRACK_0030_a : Type de document, début et fin d'élément

[Source] SP_REQTRACK_FR_0201_a, SP_REQTRACK_FR_0202_a, SP_REQTRACK_FR_0203_a

[Méthode] T

[Prérequis] Document Markdown de trois exigences séparées par un paragraphe libre.

[Procédure]

1. Analyser avec un type de rôle `exigence` dont la règle de début capture `id` et `title`, sans règle de fin.
2. Ajouter une règle de fin correspondant au paragraphe libre et relancer.
3. Retirer le groupe `title` de la règle de début et relancer.

[Résultat attendu] Trois éléments avec identifiants et titres ; sans règle de fin le paragraphe libre appartient à l'élément qui le précède, avec règle de fin il en est exclu ; sans groupe `title` les titres sont vides.

[Test] TV_REQTRACK_0040_a : Règles de référence

[Source] SP_REQTRACK_FR_0204_a, SP_REQTRACK_FR_0402_a

[Méthode] T

[Prérequis] Document dont les éléments référencent leurs sources par une ligne `[Source] A, B; C`, par une mention unique en ligne de début et par deux règles de natures différentes.

[Procédure]

1. Analyser avec une règle `refs` et une expression d'élément de liste, puis sans expression d'élément de liste.
2. Analyser avec une règle `ref` appliquée à la ligne de début.

[Résultat attendu] Les listes sont découpées en identifiants sans doublon, dans l'ordre ; la référence en ligne de début est capturée ; chaque référence porte le nom de sa règle et sa nature.

[Test] TV_REQTRACK_0050_a : Attributs et options des expressions

[Source] SP_REQTRACK_FR_0205_a, SP_REQTRACK_FR_0206_a

[Méthode] T

[Prérequis] Document dont les éléments ont des attributs simples, répétés et en liste, en casses variées et sur plusieurs lignes.

[Procédure]

1. Analyser avec des attributs simple, multiple et découpé.
2. Analyser avec les options IGNORECASE, DOTALL, VERBOSE puis ASCII, et sans aucune option.

[Résultat attendu] Les valeurs capturées correspondent au comportement documenté de chaque option ; MULTILINE est actif par défaut.

[Test] TV_REQTRACK_0060_a : Lignes ignorées et zone d'analyse

[Source] SP_REQTRACK_FR_0207_a, SP_REQTRACK_FR_0208_a

[Méthode] T

[Prérequis] PDF de trois pages avec en-tête et numéro de page, dont une exigence chevauche deux pages ; document avec sommaire et annexe contenant des identifiants.

[Procédure]

1. Analyser le PDF avec et sans lignes ignorées.
2. Analyser le second document avec et sans bornes de zone.

[Résultat attendu] Avec lignes ignorées, le texte de l'exigence à cheval ne contient ni en-tête ni numéro de page ; avec bornes, les identifiants du sommaire et de l'annexe ne sont pas capturés.

[Test] TV_REQTRACK_0070_a : Validation des règles

[Source] SP_REQTRACK_FR_0209_a

[Méthode] T

[Prérequis] Aucun.

[Procédure]

1. Valider des règles contenant : une parenthèse non fermée, un groupe `id` absent, une règle de référence sans `ref` ni `refs`, un attribut sans `value`, une révision sans `rev`.

[Résultat attendu] Chaque défaut est signalé avec le nom de la règle et, pour les erreurs de syntaxe, la position.

[Test] TV_REQTRACK_0080_a : Révisions et références obsolètes

[Source] SP_REQTRACK_FR_0210_a, SP_REQTRACK_FR_0605_a

[Méthode] T

[Prérequis] Document amont contenant `X_0001_b` ; document aval référençant `X_0001_a` et `X_0001_b`.

[Procédure]

1. Analyser avec un motif de révision `^(?P<base>.+)_(?P<rev>[a-z])$` sur le type amont, puis sans motif.

[Résultat attendu] Avec motif : la référence à `X_0001_a` est obsolète avec indice courant `X_0001_b`, l'exigence amont est couverte ; sans motif : la référence est inconnue.

[Test] TV_REQTRACK_0090_a : Bibliothèque de types

[Source] SP_REQTRACK_FR_0211_a

[Méthode] D

[Prérequis] IHM ouverte sur la documentation REQTRACK.

[Procédure]

1. Copier dans le projet les types de bibliothèque qu'utilisent ses documents, puis les exporter par Outils > Exporter vers une bibliothèque.
2. Créer un projet vierge, importer le fichier et y déclarer le document SRS avec le type importé et ses paramètres.

[Résultat attendu] Les types importés sont identiques, utilisables immédiatement ; un conflit de nom produit un renommage.

[Test] TV_REQTRACK_0460_a : Types génériques et bibliothèques

[Source] SP_REQTRACK_FR_0212_a, SP_REQTRACK_FR_0213_a, SP_REQTRACK_FR_0214_a, SP_REQTRACK_FR_1104_a

[Méthode] T

[Prérequis] Copie de l'exemple de démonstration ; bibliothèque écrite à côté du projet.

[Procédure]

1. Déclarer dans une bibliothèque un type générique paramétré, l'appliquer à deux documents Markdown avec des paramètres différents, puis analyser.
2. Retirer un paramètre obligatoire, citer un paramètre non déclaré, déclarer une bibliothèque absente ; valider le projet.
3. Définir dans le projet un type de même nom ; analyser.
4. Lister les bibliothèques par la ligne de commande.

[Résultat attendu] Chaque document est capturé avec ses propres valeurs ; chaque défaut est signalé avec son chemin de clé et bloque l'analyse ; le type du projet est utilisé ; la commande liste types, paramètres, vérifications et noms masqués.

[Test] TV_REQTRACK_0470_a : Vérifications génériques

[Source] SP_REQTRACK_FR_0611_a, SP_REQTRACK_FR_0214_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK.

[Procédure]

1. Analyser la copie, dont les vérifications citent celles de la bibliothèque standard.
2. Redéfinir la sévérité d'une vérification et un de ses paramètres ; analyser.
3. Citer une vérification inconnue, puis retirer un paramètre obligatoire d'une vérification générique ; valider.
4. Remplacer une vérification citée par une vérification propre au projet équivalente ; analyser.

[Résultat attendu] Anomalies identiques à celles des vérifications propres au projet équivalentes ; redéfinitions appliquées ; défauts signalés avec leur chemin de clé ; résultats identiques après remplacement.

### 3.2 Extraction

[Test] TV_REQTRACK_0100_a : Extraction DOCX

[Source] SP_REQTRACK_FR_0301_a, SP_REQTRACK_FR_0302_a, SP_REQTRACK_FR_0306_a

[Méthode] T

[Prérequis] DOCX contenant des paragraphes de styles variés, un tableau d'exigences, un tableau imbriqué, un en-tête et un pied de page.

[Procédure]

1. Extraire avec et sans option d'en-têtes et pieds de page.
2. Extraire avec l'option de préfixe de style et capturer par une règle fondée sur `[[Heading 2]]`.

[Résultat attendu] Ordre du document respecté ; chaque cellule sur sa ligne ; en-tête et pied présents uniquement avec l'option ; capture par style fonctionnelle ; localisation paragraphe et style correcte.

[Test] TV_REQTRACK_0110_a : Extraction PDF

[Source] SP_REQTRACK_FR_0303_a, SP_REQTRACK_FR_0306_a

[Méthode] T

[Prérequis] PDF de trois pages.

[Procédure]

1. Extraire avec pdfplumber puis avec pypdf forcé.

[Résultat attendu] Texte de chaque page restitué dans l'ordre avec les deux moteurs ; numéros de page et de ligne corrects.

[Test] TV_REQTRACK_0120_a : Extraction Markdown, texte et Unicode

[Source] SP_REQTRACK_FR_0304_a, SP_REQTRACK_NFR_0090_a

[Méthode] T

[Prérequis] Fichiers Markdown UTF-8 avec BOM, texte cp1252, contenus accentués ; expressions et attributs accentués (`[Méthode]`, `[Résultat]`).

[Procédure]

1. Analyser les fichiers, générer un rapport HTML, DOCX et XLSX et enregistrer le projet.

[Résultat attendu] Texte identique à l'original, numéros de ligne exacts, accents préservés dans les éléments, le YAML et les rapports.

[Test] TV_REQTRACK_0130_a : Extraction JUnit XML

[Source] SP_REQTRACK_FR_0305_a

[Méthode] T

[Prérequis] Rapports JUnit à racine `testsuites` et `testsuite`, avec cas réussis, échoués, en erreur, ignorés et propriétés.

[Procédure]

1. Extraire les rapports et capturer les cas par des règles sur `[testcase]` et `[verdict]`.

[Résultat attendu] Un bloc normalisé par cas ; verdict, durée, message et propriétés restitués.

[Test] TV_REQTRACK_0140_a : Extracteurs et points d'extension

[Source] SP_REQTRACK_FR_0307_a, SP_REQTRACK_NFR_0060_a

[Méthode] T

[Prérequis] Module d'extension de test enregistrant un extracteur `.foo`, un format de rapport, une section de rapport et une vérification.

[Procédure]

1. Déclarer le module dans `plugins`, analyser un document `.foo`, générer un rapport utilisant le nouveau format et la nouvelle section.
2. Forcer l'extracteur `text` sur un fichier d'extension inconnue par l'option du type.

[Résultat attendu] Les quatre extensions sont utilisées sans modification du code de REQTRACK ; l'option d'extracteur prévaut sur l'extension.

[Test] TV_REQTRACK_0150_a : Robustesse

[Source] SP_REQTRACK_FR_0308_a, SP_REQTRACK_NFR_0080_a

[Méthode] T

[Prérequis] Projet de quatre documents : un valide, un absent, un DOCX corrompu, un document dont le type comporte une vérification levant une exception.

[Procédure]

1. Analyser le projet.

[Résultat attendu] Le document valide est analysé ; une anomalie de sévérité erreur au message explicite est produite pour chacun des trois autres ; l'analyse se termine.

[Test] TV_REQTRACK_0410_a : Modifications suivies dans les documents Word

[Source] SP_REQTRACK_FR_0309_a, SP_REQTRACK_FR_0310_a

[Méthode] T

[Prérequis] DOCX comportant des insertions, des suppressions et un déplacement suivis de deux auteurs, touchant l'identifiant, le titre et le corps d'exigences.

[Procédure]

1. Relever l'empreinte du DOCX.
2. Analyser avec le type par défaut, puis avec `revisions: original`.
3. Lire les anomalies et le nombre de révisions de chaque élément.
4. Ouvrir le DOCX avec python-docx et compter ses révisions.

[Résultat attendu] Version révisée : identifiants, titres et corps insérés capturés, texte supprimé absent, texte déplacé à sa nouvelle place ; version d'origine : l'inverse ; une anomalie d'information indiquant le nombre de révisions, les auteurs et la version analysée ; révisions et auteurs par élément exacts ; empreinte et révisions du DOCX inchangées.

[Test] TV_REQTRACK_0420_a : Titres et sections des éléments

[Source] SP_REQTRACK_FR_0311_a, SP_REQTRACK_FR_0406_a

[Méthode] T

[Prérequis] Un document de chaque format (DOCX à styles de titre et à niveaux hiérarchiques, PDF à signets, Markdown) ; un type personnalisé à expression de titre.

[Procédure]

1. Analyser les documents avec les règles par défaut.
2. Analyser le PDF avec l'expression de titre du type personnalisé, puis avec un niveau maximal de 1.
3. Analyser de nouveau avec le cache.
4. Générer un rapport d'éléments filtré par section.

[Résultat attendu] Section de chaque élément égale au chemin des titres englobants ; règles du type appliquées et niveau limité ; sections identiques depuis le cache ; rapport limité aux éléments de la section.

[Test] TV_REQTRACK_0510_a : Numérotation des titres modifiable

[Source] SP_REQTRACK_FR_0314_a

[Méthode] T, D

[Prérequis] Projet d'essai à deux documents : un DOCX dont les titres Word sont numérotés « A », « A.1 » et « Annexe B », et un Markdown dont les titres « II », « II-1 » et « II-2 » sont des lignes ordinaires, reconnues par une expression de titre ; affichage virtuel.

[Procédure]

1. Analyser les documents avec la numérotation par défaut ; lire le plan et les sections.
2. Définir dans le fichier projet une expression de numérotation et des séparateurs de niveaux ; analyser de nouveau ; générer la présentation des documents.
3. Dans l'IHM, ouvrir l'éditeur du type, modifier la page Structure, essayer le type sur le document, valider, puis analyser et afficher l'onglet Document.

[Résultat attendu] Avec la numérotation par défaut, seuls les numéros décimaux sont reconnus ; avec les réglages du type, chaque titre a son numéro, son intitulé et son niveau ; sections, plan et rapport les reprennent ; l'éditeur modifie la structure sans éditer le YAML, l'essai présente le plan attendu ; documents inchangés ; captures d'écran jointes.

[Test] TV_REQTRACK_0490_a : Tableaux et images des exigences Word

[Source] SP_REQTRACK_FR_0312_a, SP_REQTRACK_FR_0313_a, SP_REQTRACK_FR_0407_a, SP_REQTRACK_FR_0215_a, SP_REQTRACK_FR_1010_a

[Méthode] T

[Prérequis] Copie de l'exemple de démonstration, dont la spécification Word comporte un schéma de la chaîne d'acquisition (EXF-001, ligne d'un tableau d'exigences) et un tableau de délais (ENF-002).

[Procédure]

1. Analyser la copie ; lire le contenu riche d'EXF-001 et d'ENF-002.
2. Générer le rapport `presentation_documents` et un rapport d'éléments comportant la colonne texte, en HTML, DOCX et XLSX ; relire les fichiers.
3. Prendre un instantané, remplacer dans une copie le schéma par une autre image, réanalyser et comparer.
4. Analyser un DOCX dont chaque ligne d'un tableau est une exigence, et un DOCX dont les exigences sont suivies de titres.
5. Analyser un DOCX dont la description d'une exigence mêle paragraphes, deux tableaux, un schéma, un pictogramme placé dans une phrase et une cellule à texte et image entremêlés ; générer sa présentation en HTML et DOCX et relire les fichiers.

[Résultat attendu] Le tableau et le schéma sont rattachés à leur exigence, texte, références et attributs inchangés ; les rapports HTML et DOCX contiennent tableaux et images, le XLSX leur texte ; seul EXF-001 est modifié dans la comparaison ; chaque exigence d'un tableau ne reçoit que sa ligne et l'en-tête ; aucune exigence ne déborde sur le titre suivant ; le contenu entremêlé est restitué dans son ordre du document, le pictogramme dans sa phrase, dans la capture comme dans les rapports.

### 3.3 Capture et traçabilité

[Test] TV_REQTRACK_0160_a : Découpage et contenu des éléments

[Source] SP_REQTRACK_FR_0401_a, SP_REQTRACK_FR_0403_a

[Méthode] T

[Prérequis] Document Markdown connu.

[Procédure]

1. Analyser et comparer chaque élément à la valeur attendue (alias, identifiant, titre, texte, localisation, références, attributs).

[Résultat attendu] Égalité stricte avec les valeurs attendues.

[Test] TV_REQTRACK_0170_a : Identifiants dupliqués

[Source] SP_REQTRACK_FR_0404_a

[Méthode] T

[Prérequis] Document contenant deux fois le même identifiant.

[Procédure]

1. Analyser.

[Résultat attendu] Une anomalie `duplicate_id` de sévérité erreur est produite.

[Test] TV_REQTRACK_0180_a : Cache et performances

[Source] SP_REQTRACK_FR_0405_a, SP_REQTRACK_NFR_0030_a

[Méthode] T

[Prérequis] Jeu généré de 5 000 éléments sur 1 000 pages réparties en DOCX, PDF et Markdown.

[Procédure]

1. Analyser sans cache en mesurant la durée.
2. Réanalyser sans modification, puis après modification d'un document, puis après modification d'un type.

[Résultat attendu] Première analyse en moins de 30 s ; réanalyse sans modification en moins de 3 s sans relecture des documents ; seul le document ou les documents du type modifié sont relus ; le cache est en YAML.

[Test] TV_REQTRACK_0190_a : Liens, niveaux multiples et cycles

[Source] SP_REQTRACK_FR_0501_a, SP_REQTRACK_FR_0502_a, SP_REQTRACK_FR_0503_a, SP_REQTRACK_FR_0504_a

[Méthode] T

[Prérequis] Projet de six documents sur quatre niveaux, dont un document à deux amont, et des liens des trois natures ; variante comportant un cycle.

[Procédure]

1. Analyser le projet puis la variante.

[Résultat attendu] Les références sont résolues uniquement dans les documents amont de la nature correspondante ; le document à deux amont référence les deux ; le cycle est signalé.

[Test] TV_REQTRACK_0200_a : Couverture et anomalies de traçabilité

[Source] SP_REQTRACK_FR_0601_a, SP_REQTRACK_FR_0602_a, SP_REQTRACK_FR_0603_a, SP_REQTRACK_FR_0604_a

[Méthode] T

[Prérequis] Projet à deux documents : 10 exigences amont dont 7 référencées ; aval avec une référence inconnue et un élément sans référence. Projet dont une architecture de 10 éléments est vérifiée par deux plans de test, l'un des éléments 1 à 5, l'autre des éléments 4 à 8.

[Procédure]

1. Analyser.
2. Analyser le projet à deux plans, lancer `reqtrack analyse` puis produire le rapport type de synthèse de couverture.

[Résultat attendu] Couverture 7/10 soit 70 % ; trois éléments non couverts listés ; une référence inconnue ; un élément dérivé. Avec deux plans : 5/10 pour chacun et couverture combinée de 8/10 soit 80 % ; seuls les éléments 9 et 10 sont non couverts, chacun par une anomalie qui nomme les deux plans ; ligne combinée « PTA + PTB » dans la synthèse de la commande et dans le rapport.

[Test] TV_REQTRACK_0210_a : Vérifications déclaratives

[Source] SP_REQTRACK_FR_0606_a, SP_REQTRACK_FR_0607_a

[Méthode] T

[Prérequis] Projet déclarant une vérification de chaque type avec des sévérités différentes et des éléments conformes et non conformes.

[Procédure]

1. Analyser.

[Résultat attendu] Seuls les éléments non conformes produisent une anomalie, avec la sévérité déclarée ; la liste des anomalies comporte sévérité, code, document, élément, localisation et message.

[Test] TV_REQTRACK_0360_a : Déclaration, classification et contrôle des exigences dérivées

[Source] SP_REQTRACK_FR_0608_a, SP_REQTRACK_FR_0609_a, SP_REQTRACK_FR_0610_a

[Méthode] T

[Prérequis] Document amont de deux exigences ; document aval de six exigences : tracée, dérivée justifiée, dérivée sans justification, dérivée avec justification vide, sans référence ni marqueur, marquée dérivée avec une référence ; type aval déclarant le marqueur `^\[Source\]\s*Dérivée\s*$` et l'attribut de justification `derivee`.

[Procédure]

1. Analyser avec les vérifications `derived_justified` (sévérité erreur), `derived_consistency` et `reference_required` avec `allow_derived` vrai puis faux.
2. Analyser une seconde fois avec `derived_justified` en sévérité avertissement, puis avec un type aval sans option de dérivation.

[Résultat attendu] Classifications respectives : tracé, dérivé justifié, dérivé non justifié, dérivé non justifié, dérivé non déclaré, incohérent ; `derived_justified` signale les trois éléments attendus avec la sévérité configurée ; `derived_consistency` produit un avertissement pour l'élément incohérent ; `reference_required` exempte la dérivée justifiée uniquement si `allow_derived` est vrai ; sans option de dérivation, les deux éléments ayant une référence sont classés tracés et les quatre autres dérivés non déclarés.

[Test] TV_REQTRACK_0610_a : Vues filtrées

[Source] SP_REQTRACK_FR_0613_a

[Méthode] T

[Prérequis] Projet YAML : besoin de trois éléments ; SRS de six exigences portant `[Impact] SW` (trois) ou `[Impact] HW` (deux), une sans impact ; SDS d'un composant par exigence logicielle, d'un composant matériel, d'un composant mixte (une exigence SW, une HW), d'un dérivé `[Impact] SW` et d'un dérivé sans impact ; plan de validation des trois exigences SW et d'une exigence HW, rapport de test (un essai SW en échec) ; vues `SW` (avec description) et `HW` ; rapport « logiciel » portant sur la vue SW ; affichage virtuel.

[Procédure]

1. Analyser le projet complet.
2. Appliquer la vue SW ; relever les éléments, la couverture, les anomalies et les statuts de vérification.
3. Appliquer la vue HW.
4. Exécuter `reqtrack analyse --view SW --fail-on warning`, puis sans vue, puis avec une vue inconnue ; produire le rapport « logiciel », puis le même avec `--view HW`.
5. Dans l'IHM, analyser, choisir la vue SW dans la barre d'outils, afficher les onglets Couverture, Éléments et Tableau de bord, revenir au projet complet, puis afficher les vues de l'onglet Projet.

[Résultat attendu] Projet complet : couverture du plan 4/6, exigences HW_02 et sans impact non couvertes. Vue SW : deux besoins, trois exigences SW, composants SW, mixte et dérivé SW, trois essais et leurs résultats ; couverture 100 % sur chaque lien ; composant mixte ne référençant que l'exigence SW ; aucune anomalie de couverture ni référence inconnue ; statuts vérifié, échec, vérifié. Vue HW : deux exigences, composants matériel et mixte, un essai ; seule l'exigence HW non vérifiée est non couverte. Commande : ligne « Vue : SW (SRS.impact ~ ^SW$) — Exigences logicielles », couverture 3/3 du plan, code 0 sous la vue et 1 sans ; vue inconnue refusée en citant les vues du projet ; rapport limité à la vue avec « Vue » dans l'en-tête, vue HW appliquée par la commande. IHM : liste « (tout le projet), SW, HW », onglets et tableau de bord de la vue sans nouvelle analyse, synthèse « Vue SW : 15 éléments… », retour au projet complet ; onglet Projet : SW 15 éléments, HW 8 ; captures d'écran de chaque étape.

### 3.4 Vérification et validation

[Test] TV_REQTRACK_0220_a : Statuts de vérification

[Source] SP_REQTRACK_FR_0701_a, SP_REQTRACK_FR_0702_a, SP_REQTRACK_FR_0703_a, SP_REQTRACK_FR_0704_a, SP_REQTRACK_FR_0706_a

[Méthode] T

[Prérequis] Projet SRS, SDS, plan de tests de validation et d'intégration, deux rapports de test datés dont l'un réexécute un test en échec qui réussit.

[Procédure]

1. Analyser sans propagation puis avec propagation.

[Résultat attendu] Verdicts conformes à la table de correspondance ; le résultat le plus récent est retenu ; statuts Vérifiée, Échec, Non exécutée et Non testée attribués selon les règles ; avec propagation, l'échec d'un test d'intégration remonte à l'exigence SRS ; les tests sans résultat sont listés.

[Test] TV_REQTRACK_0600_a : Réponses admises des verdicts

[Source] SP_REQTRACK_FR_0709_a, SP_REQTRACK_FR_0701_a, SP_REQTRACK_FR_0214_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK.

[Procédure]

1. Ajouter à la copie un rapport de recette client balisé `[RésultatGlobal]`, déclaré de type `RAPPORT_TEST_BALISE` et modificateur du plan d'acceptation, avec pour paramètres `succes: Conforme|C`, `echec: Non conforme|NC|NOK` et `non_applicable: N/A`, et les vérifications `VERDICT_RECONNU` et `JUSTIFICATION_ECHEC` ; ses réponses : « Conforme », « C », « non  conforme », « NC » justifié, « N/A » et « Peut-être ».
2. Analyser par l'API, puis par la ligne de commande `reqtrack analyse`.
3. Analyser la copie d'origine.

[Résultat attendu] Statuts des cas de test d'acceptation tirés du rapport client : réussi pour « Conforme » et « C », échoué pour « non  conforme » et « NC », non applicable pour « N/A », non exécuté pour « Peut-être » ; une anomalie « réponse non reconnue » rappelant les réponses admises et une anomalie de justification d'échec manquante, affichées aussi par la ligne de commande ; la copie d'origine donne les mêmes verdicts et anomalies qu'avant (réponses PASS et FAIL) ; empreintes des documents de la copie inchangées.

[Test] TV_REQTRACK_0230_a : Cohérence méthode et justification

[Source] SP_REQTRACK_FR_0705_a

[Méthode] T

[Prérequis] Exigences de justification `T, D` et `I` ; tests de méthode `T` et `D` les vérifiant.

[Procédure]

1. Déclarer une vérification de cohérence `[Méthode]` ⊆ `[Justification]` et analyser.

[Résultat attendu] Seul le test de méthode incompatible avec l'exigence `I` produit une anomalie.

[Test] TV_REQTRACK_0240_a : Conversion JUnit en rapport de test

[Source] SP_REQTRACK_FR_0707_a

[Méthode] T

[Prérequis] Rapport JUnit dont les noms de tests contiennent des identifiants TU, dont un identifiant porté par deux cas (réussi et échoué) et un autre porté par une propriété.

[Procédure]

1. Exécuter `reqtrack junit2md` avec le gabarit par défaut puis un gabarit personnalisé.
2. Analyser le rapport produit avec le type de rôle `résultat`.

[Résultat attendu] Une entrée par identifiant ; l'identifiant à deux cas est FAIL avec une justification ; l'identifiant en propriété est trouvé ; le gabarit personnalisé est respecté ; les résultats sont capturés.

[Test] TV_REQTRACK_0400_a : Documents modificateurs

[Source] SP_REQTRACK_FR_0708_a

[Méthode] T

[Prérequis] Projet d'essai : un document d'exigences, un plan de test dont un cas est à l'indice `b`, deux rapports déclarés modificateurs du plan (le second plus récent), contenant un bloc à l'indice `a` du cas révisé et un bloc sans cas correspondant ; une vérification de valeurs déclarée sur les rapports.

[Procédure]

1. Analyser le projet ; lire le statut de rattachement de chaque bloc, les attributs des cas, les anomalies et les statuts V&V.
2. Déclarer successivement : un rapport qui se modifie lui-même, qui modifie un document inconnu, qui modifie l'autre rapport, puis un lien vers un rapport ; valider le projet.
3. Exécuter `reqtrack analyse` sur le projet.

[Résultat attendu] Chaque cas porte les attributs de son dernier bloc, ses attributs capturés restant inchangés ; le bloc à l'indice `a` complète l'indice `b` avec un avertissement ; le bloc sans correspondant est signalé et ignoré ; la vérification s'applique aux blocs ; les statuts V&V découlent des verdicts des blocs ; chaque déclaration de l'étape 2 est refusée par la validation ; la ligne de commande indique le document modifié et le nombre de cas complétés de chaque rapport.

### 3.5 Impact et évolutions

[Test] TV_REQTRACK_0250_a : Impact amont et aval

[Source] SP_REQTRACK_FR_0801_a, SP_REQTRACK_FR_0802_a

[Méthode] T

[Prérequis] Projet à quatre niveaux.

[Procédure]

1. Calculer l'impact aval d'une exigence de premier niveau sans limite puis avec profondeur 1.
2. Calculer la remontée amont d'un test unitaire.

[Résultat attendu] Ensembles d'éléments égaux aux ensembles attendus, limités par la profondeur.

[Test] TV_REQTRACK_0260_a : Instantané et comparaison

[Source] SP_REQTRACK_FR_0803_a, SP_REQTRACK_FR_0804_a

[Méthode] T

[Prérequis] Projet analysé.

[Procédure]

1. Enregistrer un instantané par `reqtrack snapshot`.
2. Ajouter, supprimer et modifier une exigence ; exécuter `reqtrack diff`.

[Résultat attendu] Instantané YAML conforme ; comparaison listant l'ajout, la suppression, la modification avec ses champs et les éléments aval impactés.

### 3.6 Interface graphique

[Test] TV_REQTRACK_0270_a : Fenêtre principale et analyse non bloquante

[Source] SP_REQTRACK_FR_0901_a, SP_REQTRACK_FR_0913_a, SP_REQTRACK_NFR_0040_a

[Méthode] D

[Prérequis] IHM lancée ; jeu volumineux de TV_REQTRACK_0180_a.

[Procédure]

1. Ouvrir le projet, lancer l'analyse sans cache, faire défiler un onglet et redimensionner la fenêtre pendant l'analyse.
2. Relancer puis annuler l'analyse.
3. Réduire la fenêtre à sa taille minimale, puis faire défiler l'onglet Projet par l'ascenseur de droite et par la molette.

[Résultat attendu] Menus, barre d'outils, onglets et barre d'état présents ; progression affichée ; interface réactive ; l'annulation rend la main sans modifier les résultats précédents ; l'ascenseur fait apparaître le bas de l'onglet, listes comprises.

[Test] TV_REQTRACK_0280_a : Éditeurs de projet, de types et de vérifications

[Source] SP_REQTRACK_FR_0902_a, SP_REQTRACK_FR_0903_a, SP_REQTRACK_FR_0904_a

[Méthode] D

[Prérequis] IHM lancée sur un projet vide.

[Procédure]

1. Ajouter deux documents par le bouton « Ajouter » et son sélecteur de fichier, puis changer le fichier d'un document par « … » ; ajouter un type par document, un lien et une vérification par l'IHM.
2. Saisir une expression invalide dans l'éditeur de type puis la corriger ; essayer le type sur un document.
3. Enregistrer et relire le YAML.
4. Ouvrir une liste déroulante du formulaire des liens.
5. Dans l'éditeur d'un type, page « Attributs », dupliquer un attribut, modifier l'expression de la copie sans « Appliquer », valider ; enregistrer et relire le YAML.

[Résultat attendu] Toutes les opérations sont réalisables sans éditer le YAML ; la liste des liens s'ouvre au-dessus de son champ ; la copie de l'attribut, nommée `<nom>_copie`, est placée juste après l'original et enregistrée avec l'expression modifiée, l'original restant inchangé ; le sélecteur de fichier s'ouvre sur le dossier du projet (ou celui du fichier courant pour « … »), filtré sur les documents pris en charge, et le chemin choisi est enregistré relatif au projet ; l'expression invalide est signalée immédiatement et bloque la validation ; l'essai affiche les éléments capturés.

[Test] TV_REQTRACK_0290_a : Vues d'analyse

[Source] SP_REQTRACK_FR_0905_a, SP_REQTRACK_FR_0906_a, SP_REQTRACK_FR_0907_a, SP_REQTRACK_FR_0908_a, SP_REQTRACK_FR_0909_a, SP_REQTRACK_FR_0910_a, SP_REQTRACK_FR_0912_a, SP_REQTRACK_FR_0901_a

[Méthode] D

[Prérequis] IHM ouverte sur la documentation REQTRACK analysée.

[Procédure]

1. Filtrer les éléments par `_NFR_` et consulter un détail.
2. Consulter la couverture, la matrice SRS ← SDS, le cycle en V, les anomalies (double-clic), l'impact d'une exigence et une comparaison d'instantané.
3. Ouvrir le document source d'un élément.
4. Dans l'onglet Couverture, Ctrl-cliquer sur le « + » d'un lien, puis sur le « − » d'une exigence amont, puis sur le « − » du lien.
5. Sélectionner plusieurs exigences dans l'onglet Éléments et les copier par Ctrl+C ; copier par le menu contextuel une exigence de l'onglet Couverture, puis l'identifiant aval d'une cellule de la matrice.
6. Ajouter au projet une vérification « attribut obligatoire » d'un attribut que n'a aucune exigence de la SDS, puis relancer l'analyse. Dans l'onglet Anomalies, cliquer la première anomalie, puis Maj-cliquer la troisième ; copier par Ctrl+C. Ouvrir le menu contextuel sur la sélection et choisir « Copier avec les en-têtes ».

[Résultat attendu] Chaque vue présente les informations décrites par l'exigence correspondante ; la navigation entre vues et l'ouverture du document fonctionnent. Le Ctrl-clic déplie tous les liens et toutes leurs exigences, puis replie les exigences du lien, puis tout l'arbre. Le presse-papiers contient chaque fois les identifiants copiés, un par ligne. Le Maj-clic sélectionne les trois premières anomalies ; le presse-papiers contient alors leurs lignes complètes, colonnes séparées par des tabulations, puis les mêmes lignes précédées de la ligne des en-têtes de colonnes.

[Test] TV_REQTRACK_0300_a : Testeur d'expressions régulières

[Source] SP_REQTRACK_FR_0911_a

[Méthode] D

[Prérequis] IHM lancée sur une copie de la documentation REQTRACK.

[Procédure]

1. Dans le testeur, charger la SRS par le menu « Charger un document », parmi les documents déclarés du projet, et saisir l'expression de début d'exigence de la SRS.
2. Charger ensuite le fichier `SRS_REQTRACK.docx` par « Autre fichier… ».

[Résultat attendu] Le menu propose les documents déclarés puis « Autre fichier… » ; « Extraire comme » prend le type de la SRS ; les correspondances et les groupes `id` et `title` sont surlignés de couleurs différentes ; la liste présente une correspondance par exigence de la SRS, avec ses groupes, que la SRS soit chargée depuis le projet ou comme fichier ; le document est inchangé.

[Test] TV_REQTRACK_0380_a : Exigences dérivées dans l'interface

[Source] SP_REQTRACK_FR_0914_a

[Méthode] D

[Prérequis] IHM ouverte sur le projet de TV_REQTRACK_0360_a analysé.

[Procédure]

1. Afficher la colonne de dérivation de l'onglet Éléments, filtrer sur chaque classe, consulter le détail de la dérivée justifiée.
2. Consulter les onglets Couverture et Cycle en V.

[Résultat attendu] Classes affichées et filtrage conforme ; justification visible dans le détail ; éléments dérivés en violet dans la couverture ; décomptes de dérivés justifiés et non justifiés affichés sur la boîte du document aval.

[Test] TV_REQTRACK_0430_a : Tableau de bord

[Source] SP_REQTRACK_FR_0915_a

[Méthode] D

[Prérequis] Exemple `examples/demo` (copie) ; affichage virtuel.

[Procédure]

1. Ouvrir le projet et afficher le tableau de bord avant l'analyse.
2. Lancer l'analyse et lire chaque indicateur.
3. Cliquer successivement un lien, un document, une sévérité d'anomalie et un document révisé.
4. Capturer l'écran.

[Résultat attendu] Avant l'analyse, invitation à analyser ; après, nombres de documents et d'éléments, taux de couverture par lien, statuts V&V par document, anomalies par sévérité, dérivés et documents révisés conformes au résultat ; chaque clic ouvre la vue détaillée correspondante.

[Test] TV_REQTRACK_0440_a : Graphe des documents dans l'interface

[Source] SP_REQTRACK_FR_0916_a

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK (liens et modificateurs) ; affichage virtuel.

[Procédure]

1. Analyser le projet et afficher le graphe des documents.
2. Lire les nœuds et les arêtes.
3. Cliquer un nœud, puis une arête.
4. Déplacer un nœud, rouvrir le projet, puis demander la disposition automatique.
5. Capturer l'écran.

[Résultat attendu] Un nœud par document avec alias, type et nombre d'éléments, coloré selon la couverture ; une flèche par lien avec nature et taux ; une flèche pointillée par modificateur ; le clic sur un nœud ouvre ses éléments, sur une arête la matrice du lien ; la position déplacée est conservée puis oubliée.

[Test] TV_REQTRACK_0480_a : Bibliothèques dans l'interface

[Source] SP_REQTRACK_FR_0917_a

[Méthode] D

[Prérequis] IHM lancée sur une copie de l'exemple de démonstration ; bibliothèque écrite à côté du projet.

[Procédure]

1. Ajouter la bibliothèque par le dialogue « Bibliothèques… » ; lire l'origine des types.
2. Ajouter un document d'un type générique et saisir ses paramètres ; essayer le type depuis l'éditeur avec des valeurs.
3. Ajouter une vérification depuis la bibliothèque et redéfinir sa sévérité ; analyser.
4. Copier dans le projet un type de bibliothèque puis le modifier ; exporter les types et vérifications du projet vers une nouvelle bibliothèque.
5. Adapter, par « Adapter le type… », le type d'un document qui le partage avec un autre, pour ce document seul : l'éditeur s'ouvre sur la page « Attributs » ; modifier l'expression d'un attribut, essayer le type sur le document, valider ; analyser.

[Résultat attendu] Toutes les opérations sont réalisables sans éditer le YAML ; les origines, paramètres et redéfinitions sont affichés ; l'analyse utilise les valeurs saisies ; la bibliothèque exportée est relisible ; le type adapté ne vaut que pour son document ; captures d'écran jointes.

[Test] TV_REQTRACK_0500_a : Vue Document

[Source] SP_REQTRACK_FR_0918_a

[Méthode] D

[Prérequis] IHM lancée sur une copie de l'exemple de démonstration, puis sur une copie de la documentation REQTRACK, puis sur un projet d'essai dont la spécification Word mêle texte, tableaux et images dans la description d'une exigence.

[Procédure]

1. Ouvrir l'onglet Document sur la spécification de la démonstration ; parcourir le plan ; choisir ENF-002.
2. Ouvrir EXF-001 dans l'onglet Éléments par un double clic, puis revenir par « Voir dans le document ».
3. Afficher la SRS de la documentation REQTRACK dans l'onglet Document.
4. Afficher la spécification du projet d'essai dans l'onglet Document, puis le détail de son exigence à contenu entremêlé dans l'onglet Éléments.

[Résultat attendu] Le plan reproduit les titres du document, les éléments à leur place ; la page présente titres, éléments, tableaux et images comme dans le document initial ; la navigation fonctionne dans les deux sens ; le contenu entremêlé apparaît dans son ordre du document, le pictogramme dans sa phrase, y compris dans les cellules ; captures d'écran jointes.

### 3.7 Rapports et ligne de commande

[Test] TV_REQTRACK_0310_a : Rapports types et formats

[Source] SP_REQTRACK_FR_1001_a, SP_REQTRACK_FR_1004_a, SP_REQTRACK_FR_1005_a, SP_REQTRACK_FR_1006_a, SP_REQTRACK_FR_1007_a

[Méthode] T

[Prérequis] Projet de la documentation analysé ; logo PNG.

[Procédure]

1. Générer chaque rapport type dans chaque format avec logo.
2. Relire le HTML (absence de ressource externe, sommaire, classes de statut), le DOCX (titres, tableaux) et le XLSX (feuilles, filtres, volets figés, remplissages) par programme.

[Résultat attendu] Trente-six fichiers produits (douze rapports types, trois formats), conformes aux caractéristiques attendues, avec titre, auteur, date, projet, version et logo.

[Test] TV_REQTRACK_0370_a : Rapport des exigences dérivées

[Source] SP_REQTRACK_FR_1008_a

[Méthode] T

[Prérequis] Projet de TV_REQTRACK_0360_a analysé.

[Procédure]

1. Générer les rapports types « Exigences dérivées » et « Synthèse de couverture » dans les trois formats et les relire par programme.

[Résultat attendu] Tableau des décomptes conforme (1 tracé, 1 dérivé justifié, 2 dérivés non justifiés, 1 dérivé non déclaré, 1 incohérent) dans les deux rapports ; liste des cinq éléments dérivés ou incohérents avec dérivation, justification et localisation.

[Test] TV_REQTRACK_0450_a : Graphe des documents dans les rapports

[Source] SP_REQTRACK_FR_1009_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK.

[Procédure]

1. Générer un rapport comportant la section `documents_graph` en HTML, DOCX et XLSX.
2. Relire chaque fichier.

[Résultat attendu] HTML : image SVG en ligne, sans ressource externe, nommant chaque document ; DOCX et XLSX : tableau des liens (aval, amont, nature, taux) et tableau des modificateurs, conformes au résultat d'analyse.

[Test] TV_REQTRACK_0320_a : Assistant de rapport personnalisé

[Source] SP_REQTRACK_FR_1002_a

[Méthode] D

[Prérequis] IHM ouverte sur la documentation analysée.

[Procédure]

1. Composer avec l'assistant un rapport de deux sections (éléments filtrés par attribut et statut ; anomalies filtrées par document), réordonner les sections, choisir colonnes et tri, prévisualiser puis générer en DOCX.

[Résultat attendu] Le rapport respecte sections, ordre, colonnes, filtres et tri choisis.

[Test] TV_REQTRACK_0330_a : Définitions de rapport en YAML

[Source] SP_REQTRACK_FR_1003_a

[Méthode] T

[Prérequis] Définition de rapport personnalisée enregistrée dans le projet et copie dans un fichier séparé.

[Procédure]

1. Recharger le projet et générer le rapport par son nom, puis par `--spec` à partir du fichier séparé.

[Résultat attendu] Les deux rapports sont identiques au rapport généré depuis l'IHM.

[Test] TV_REQTRACK_0340_a : Ligne de commande

[Source] SP_REQTRACK_FR_1101_a, SP_REQTRACK_FR_1102_a, SP_REQTRACK_FR_1103_a

[Méthode] T

[Prérequis] Aucun.

[Procédure]

1. Exécuter `reqtrack init`, analyser le projet modèle, générer un rapport.
2. Analyser un projet comportant des avertissements avec `--fail-on error` puis `--fail-on warning`.
3. Analyser un projet invalide.

[Résultat attendu] Projet modèle commenté et analysable ; codes de sortie 0, 0, 1 puis 2 ; synthèse affichée.

[Test] TV_REQTRACK_0390_a : Intégrité des documents sources

[Source] SP_REQTRACK_NFR_0130_a

[Méthode] T

[Prérequis] Projet d'essai comportant un document de chaque format (DOCX, PDF, Markdown, JUnit) et un fichier existant non déclaré.

[Procédure]

1. Relever l'empreinte SHA-256, la taille et la date de modification de chaque document déclaré.
2. Analyser avec et sans cache, enregistrer le projet, créer un instantané, comparer, générer chaque rapport type dans chaque format, convertir un JUnit.
3. Demander comme destination de rapport, d'instantané, d'enregistrement du projet et de conversion le chemin d'un document déclaré.
4. Demander une conversion JUnit vers le fichier existant non déclaré, sans puis avec l'option `--force`.

[Résultat attendu] Empreintes, tailles et dates inchangées ; chaque écriture de l'étape 3 est refusée (`ProtectedPathError`, code de sortie 2 en ligne de commande) ; à l'étape 4 la conversion est refusée sans `--force` et réalisée avec.

[Test] TV_REQTRACK_0580_a : Rapports conçus et modèle de document

[Source] SP_REQTRACK_FR_1012_a, SP_REQTRACK_FR_1013_a, SP_REQTRACK_FR_1014_a, SP_REQTRACK_FR_1015_a, SP_REQTRACK_FR_1016_a

[Méthode] T

[Prérequis] Copie de la démonstration ; copie de la documentation REQTRACK et son modèle de document ; jeu volumineux.

[Procédure]

1. Définir en YAML un rapport conçu : boucle sur les documents d'exigences, éléments groupés par section, fiche, contenu, condition sur l'échec, tableau aval, saut de page ; mise en page A4 avec en-tête, pied de page, sommaire et numérotation ; enregistrer, recharger et réenregistrer le projet.
2. Produire le rapport en HTML, DOCX et XLSX ; relire les fichiers.
3. Introduire successivement un champ hors de portée, une source incompatible et une expression invalide ; valider le rapport.
4. Produire le rapport avec le modèle de document en DOCX, HTML et XLSX ; produire un rapport type avec le modèle du projet, puis avec `--no-template`.
5. Produire le rapport sur le jeu volumineux en mesurant sa durée.

[Résultat attendu] YAML stable et rapports à sections inchangés ; structure, numérotation, sommaire, en-tête et pied de page conformes ; erreurs signalées avec la position du bloc ; page de garde du modèle avec ses champs remplacés, styles et couleurs du modèle, modèle inchangé ; rapport type avec puis sans page de garde ; génération en moins de 30 secondes.

[Test] TV_REQTRACK_0590_a : Concepteur de rapport dans l'interface

[Source] SP_REQTRACK_FR_0921_a, SP_REQTRACK_NFR_0040_a

[Méthode] D

[Prérequis] Copie de la documentation REQTRACK et son modèle de document ; affichage virtuel.

[Procédure]

1. Ouvrir la copie, analyser, puis ouvrir le concepteur par « Nouveau » dans l'onglet Rapports.
2. Construire par glisser-déposer une boucle sur les documents, une boucle sur les éléments groupés par section, un titre avec des champs insérés par le menu, une fiche, une condition et un tableau aval ; annuler puis rétablir une modification.
3. Choisir le modèle de document dans le groupe « Modèle » de la racine ; lire la page de garde dans l'aperçu ; cliquer dans l'aperçu.
4. Enregistrer le rapport et le générer en DOCX.

[Résultat attendu] Structure et aperçu suivant chaque modification, chaque passage de la boucle d'événements sous 200 ms une fois la fenêtre affichée (ouverture du projet, analyse, application de son résultat, puis chaque étape du concepteur, relevées par étape) ; bloc sélectionné depuis l'aperçu ; page de garde du modèle affichée avec ses champs remplacés ; rapport enregistré dans le projet et produit ; captures d'écran jointes.

### 3.8 Conformité

[Test] TV_REQTRACK_0520_a : Matrice de conformité

[Source] SP_REQTRACK_FR_1201_a, SP_REQTRACK_FR_1202_a, SP_REQTRACK_FR_1203_a, SP_REQTRACK_FR_1204_a, SP_REQTRACK_FR_1205_a, SP_REQTRACK_FR_1011_a, SP_REQTRACK_FR_1105_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK ; projet d'essai dont le besoin, en Word, porte des niveaux attendus C, PC, NC et N/A, avec un plan de test et son rapport ; répertoire temporaire.

[Procédure]

1. Déclarer la matrice de conformité du projet d'essai avec une configuration incohérente, puis valide ; analyser.
2. Convenir des niveaux par l'API : accords conformes, écarts commentés et non commentés, accord d'une exigence non vérifiée, accord d'un identifiant inconnu ; enregistrer, puis réviser une exigence (indice suivant) et analyser de nouveau.
3. Générer le rapport type `matrice_conformite` en HTML, DOCX et XLSX, puis une section limitée aux écarts ; relire chaque fichier.
4. Exécuter `reqtrack analyse` sur le projet d'essai et sur la copie de la documentation.

[Résultat attendu] Configuration incohérente refusée avec le chemin de sa clé ; niveaux attendus lus dans le document Word ; justification de chaque exigence (éléments aval, cas de test et verdicts) ; chaque incohérence signalée avec sa sévérité, accord de l'indice antérieur signalé et appliqué à l'indice courant ; synthèse et taux conformes ; rapports conformes à la matrice ; bloc « Conformité » de la ligne de commande ; seul le fichier des accords est écrit, les documents sont inchangés.

[Test] TV_REQTRACK_0530_a : Matrice de conformité dans l'interface

[Source] SP_REQTRACK_FR_0919_a

[Méthode] D

[Prérequis] IHM lancée sur une copie de la documentation REQTRACK, puis sur le projet d'essai de TV_REQTRACK_0520_a sans matrice déclarée.

[Procédure]

1. Ouvrir l'onglet Conformité sur le besoin de la documentation ; lire la synthèse ; choisir une exigence, lire sa justification et ouvrir un de ses cas de test.
2. Convenir d'un niveau PC avec un commentaire, puis reprendre le niveau attendu pour une sélection ; filtrer sur les écarts ; lire la zone Conformité du tableau de bord.
3. Sur le projet d'essai, configurer la matrice par le bouton « Configurer… », convenir des niveaux, enregistrer, puis rouvrir le projet.

[Résultat attendu] Matrice colorée selon le niveau convenu, chaque niveau écrit ; synthèse et tableau de bord à jour après chaque saisie ; justification détaillée et navigation vers l'élément ; projet marqué modifié, accords relus après réouverture ; captures d'écran jointes.

[Test] TV_REQTRACK_0540_a : Présentation de l'interface

[Source] SP_REQTRACK_NFR_0140_a

[Méthode] D

[Prérequis] IHM lancée sur une copie de la démonstration, fenêtre de 1024 × 768 ; bibliothèque ttkbootstrap installée.

[Procédure]

1. Analyser la démonstration ; afficher le tableau de bord, la couverture et le dialogue d'un document.
2. Choisir par le menu Outils › Thème de l'interface un autre thème clair, puis le thème standard.
3. Choisir un troisième thème, quitter, relancer l'IHM.
4. Réduire la fenêtre à sa taille minimale (900 × 600), analyser, ouvrir l'éditeur de type.

[Résultat attendu] Thème moderne appliqué dès le démarrage ; couleurs des statuts de couverture identiques dans chaque thème ; changement de thème immédiat, analyse conservée ; thème retrouvé au redémarrage ; taille minimale respectée, boutons des dialogues visibles ; captures d'écran jointes.

[Test] TV_REQTRACK_0550_a : Activation des vérifications

[Source] SP_REQTRACK_FR_0612_a

[Méthode] T

[Prérequis] Copie de la documentation REQTRACK ; affichage virtuel.

[Procédure]

1. Ajouter à la copie une vérification qui produit des anomalies ; analyser.
2. Désactiver cette vérification et une vérification de bibliothèque, enregistrer, rouvrir le projet et l'analyser.
3. Modifier un paramètre de la vérification désactivée, la réactiver et analyser.
4. Exécuter `reqtrack analyse` sur la copie.

[Résultat attendu] Anomalies de la vérification présentes, puis absentes une fois désactivée, retrouvées après réactivation avec le paramètre modifié ; vérifications désactivées enregistrées avec leurs réglages et l'état `enabled: false` ; état de chaque vérification indiqué par l'interface et la ligne de commande ; documents inchangés.

[Test] TV_REQTRACK_0560_a : Anomalies dans la liste des éléments

[Source] SP_REQTRACK_FR_0920_a

[Méthode] D

[Prérequis] IHM lancée sur une copie de la démonstration, fenêtre de 1280 × 800. La copie reçoit deux vérifications : identifiants de la spécification limités aux exigences fonctionnelles (erreur), méthode d'essai limitée au test (avertissement).

[Procédure]

1. Analyser la démonstration ; ouvrir l'onglet Éléments et déplier les documents.
2. Sélectionner un élément qui a un avertissement, puis plusieurs éléments, dont un en erreur, puis un document.
3. Activer le filtre « Avec anomalie » ; ouvrir un élément par un double clic dans le panneau.

[Résultat attendu] Lignes et documents colorés selon leur plus grave anomalie, décompte par sévérité ; panneau listant les anomalies de la sélection ; filtre limité aux éléments avec anomalie ; élément sélectionné depuis le panneau ; captures d'écran jointes.

[Test] TV_REQTRACK_0570_a : Identification de la version

[Source] SP_REQTRACK_NFR_0150_a

[Méthode] T

[Prérequis] Code source, documentation REQTRACK et ses rapports de test ; affichage virtuel.

[Procédure]

1. Lire la version déclarée par `pyproject.toml` et celle du paquet.
2. Exécuter `reqtrack --version` ; ouvrir la boîte Aide › À propos.
3. Lire la version testée citée par chaque rapport de test de la documentation.

[Résultat attendu] Une seule version, affichée par la ligne de commande et l'interface, et citée par chaque rapport de test.

### 3.9 Exigences non fonctionnelles inspectées

[Test] TV_REQTRACK_0350_a : Inspection de l'environnement, du code et de la documentation

[Source] SP_REQTRACK_NFR_0010_a, SP_REQTRACK_NFR_0020_a, SP_REQTRACK_NFR_0050_a, SP_REQTRACK_NFR_0070_a, SP_REQTRACK_NFR_0100_a, SP_REQTRACK_NFR_0110_a, SP_REQTRACK_NFR_0120_a

[Méthode] I

[Prérequis] Code source et documentation.

[Procédure]

1. Inspecter `pyproject.toml` et les imports (version Python, dépendances).
2. Rechercher les traitements dépendant du système hors de `reqtrack/system.py` et les imports tkinter hors de `reqtrack/gui`.
3. Vérifier l'usage exclusif de `yaml.safe_load` et la présence de `schema_version` dans chaque fichier YAML produit.
4. Vérifier la présence des tests, la convention de nommage et le taux de couverture du cœur.
5. Vérifier la centralisation des libellés dans `reqtrack/i18n.py` et la langue française.
6. Relire le README et le guide des règles.

[Résultat attendu] Aucun écart.
