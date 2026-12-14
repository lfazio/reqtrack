"""Bibliothèque standard de REQTRACK (SDD_REQTRACK_FR_0650_a).

Elle est embarquée dans le code, comme le modèle de projet (``core/templates.py``) : aucun fichier
de données n'est à empaqueter. Ses types suivent la convention balisée de la documentation de
REQTRACK, paramétrée par la balise, le motif des identifiants et celui des sources ; ses
vérifications sont celles d'un cycle en V. Elle est toujours disponible, après le projet et ses
bibliothèques déclarées.
"""
from __future__ import annotations

STANDARD_LIBRARY = r"""
schema_version: 1
library:
  name: Standard
  version: '1'
  description: Formats balisés et vérifications usuelles d'un cycle en V, fournis avec REQTRACK.

doc_types:

  # [Exigence] ID : titre — suivi de [Source], [Justification], [Dérivée], [Conformité]
  EXIGENCE_BALISEE:
    params:
      balise: {description: "Balise qui ouvre un élément, sans crochets", default: Exigence}
      identifiant: {description: "Expression des identifiants (fragment d'expression régulière)"}
      source: {description: "Expression des identifiants cités par [Source] (aucun par défaut)", default: '(?!)'}
      fin: {description: "Expression de fin d'élément, en plus du titre suivant (par défaut : titre Markdown suivant)", default: '^(?=#{1,6}\s)'}
    role: exigence
    element:
      start: '^\[{{balise}}\]\s+(?P<id>{{identifiant}})\s*:\s*(?P<title>.+?)\s*$'
      end: '{{fin}}'
      stop_at_heading: true
    references:
      - name: source
        pattern: '^\[Source\]\s*(?P<refs>.+)$'
        item_pattern: '{{source}}'
        kind: couvre
    attributes:
      - name: justification
        pattern: '^\[Justification\]\s*(?P<value>.+?)\s*$'
      - name: derivee
        pattern: '^\[Dérivée\]\s*(?P<value>.+?)\s*$'
      - name: conformite
        pattern: '^\[Conformit[eé]\]\s*(?P<value>.+?)\s*$'
    revision: '^(?P<base>.+)_(?P<rev>[a-z])$'
    derived:
      marker: '^\[Source\]\s*Dérivée\s*$'
      justification_attribute: derivee

  # [Test] ID : titre — suivi de [Source] et [Méthode]
  PLAN_TEST_BALISE:
    params:
      balise: {description: "Balise qui ouvre un cas de test, sans crochets", default: Test}
      identifiant: {description: "Expression des identifiants des cas de test"}
      source: {description: "Expression des identifiants vérifiés, cités par [Source]"}
      fin: {description: "Expression de fin d'élément, en plus du titre suivant (par défaut : titre Markdown suivant)", default: '^(?=#{1,6}\s)'}
    role: test
    element:
      start: '^\[{{balise}}\]\s+(?P<id>{{identifiant}})\s*:\s*(?P<title>.+?)\s*$'
      end: '{{fin}}'
      stop_at_heading: true
    references:
      - name: source
        pattern: '^\[Source\]\s*(?P<refs>.+)$'
        item_pattern: '{{source}}'
        kind: vérifie
    attributes:
      - name: methode
        pattern: '^\[Méthode\]\s*(?P<value>.+?)\s*$'
        split: '[,\s]+'
    revision: '^(?P<base>.+)_(?P<rev>[a-z])$'

  # [Test] ID — suivi de [Resultat] et [Justification] ; document modificateur de son plan.
  # Les réponses admises pour chaque verdict sont des paramètres : chaque rapport choisit les siennes.
  RAPPORT_TEST_BALISE:
    params:
      balise: {description: "Balise qui ouvre un résultat, sans crochets", default: Test}
      identifiant: {description: "Expression des identifiants des cas de test"}
      fin: {description: "Expression de fin d'élément, en plus du titre suivant (par défaut : titre Markdown suivant)", default: '^(?=#{1,6}\s)'}
      balise_resultat: {description: "Balise du verdict, sans crochets (par défaut : Résultat, Resultat ou RésultatGlobal)", default: 'R[eé]sultat(?:\s*[Gg]lobal)?'}
      succes: {description: "Réponses valant réussite, séparées par | (ex. PASS|OK|Conforme|C)", default: 'PASS|OK'}
      echec: {description: "Réponses valant échec, séparées par | (ex. FAIL|KO|NOK|Non conforme|NC)", default: 'FAIL|KO'}
      non_execute: {description: "Réponses valant non exécuté, séparées par | (vide : aucune)", default: NE}
      non_applicable: {description: "Réponses valant non applicable, séparées par | (vide : aucune)", default: NA}
    role: résultat
    element:
      start: '^\[{{balise}}\]\s+(?P<id>{{identifiant}})(?:\s*:\s*(?P<title>.+?))?\s*$'
      end: '{{fin}}'
      stop_at_heading: true
    attributes:
      - name: verdict
        pattern: '^\[{{balise_resultat}}\]\s*(?P<value>.+?)\s*$'
      - name: justification
        pattern: '^\[Justification\]\s*(?P<value>.+?)\s*$'
    verdict_attribute: verdict
    verdict_map: {'{{succes}}': PASSED, '{{echec}}': FAILED, '{{non_execute}}': NOT_RUN, '{{non_applicable}}': NOT_APPLICABLE}

  # Rapport JUnit XML : un élément par cas, relié au cas de test cité par une propriété
  RESULTATS_JUNIT:
    params:
      reference: {description: "Expression de l'identifiant du cas de test cité par la propriété"}
      propriete: {description: "Nom de la propriété JUnit qui cite le cas de test", default: '[\w.-]+'}
    role: résultat
    extractor: junit
    element:
      start: '^\[testcase\]\s+(?P<id>\S+)'
    references:
      - name: cas
        pattern: '^\[property\]\s*{{propriete}}\s*=\s*(?P<ref>{{reference}})'
        kind: résultat
    attributes:
      - name: verdict
        pattern: '^\[verdict\]\s*(?P<value>\w+)'
      - name: message
        pattern: '^\[message\]\s*(?P<value>.+?)\s*$'
    verdict_attribute: verdict
    verdict_map: {passed: PASSED, failed: FAILED, error: FAILED, skipped: NOT_RUN}

checks:
  SOURCE_OBLIGATOIRE:
    description: Source obligatoire (sauf dérivée justifiée)
    kind: reference_required
    severity: error
    params: {allow_derived: true}
  DERIVEES_JUSTIFIEES:
    description: Exigences dérivées déclarées et justifiées
    kind: derived_justified
    severity: warning
    params: {}
  DERIVEES_COHERENTES:
    description: Exigence dérivée sans source amont
    kind: derived_consistency
    severity: warning
    params: {}
  JUSTIFICATION_PRESENTE:
    description: Justification présente
    kind: attribute_required
    severity: error
    params: {attribute: justification}
  JUSTIFICATION_IADT:
    description: Justification de la forme [IADT](, [IADT])
    kind: attribute_pattern
    severity: error
    params: {attribute: justification, pattern: '[IADT](?:\s*,\s*[IADT])*'}
  METHODE_IADT:
    description: Méthode de test valide
    kind: attribute_values
    severity: error
    params: {attribute: methode, values: [I, A, D, T]}
  METHODE_DANS_JUSTIFICATION:
    description: Méthode de validation incluse dans la justification
    kind: attribute_consistency
    severity: error
    params: {attribute: methode, upstream_attribute: justification, split: '[,\s]+', mode: subset}
  VERDICT_RECONNU:
    description: Verdict reconnu (réponse admise par le type du rapport)
    kind: verdict_known
    severity: error
  VERDICT_PASS_FAIL:
    description: Verdict valide
    kind: attribute_values
    severity: error
    params: {attribute: verdict, values: [PASS, FAIL]}
  JUSTIFICATION_ECHEC:
    description: Justification d'un échec
    kind: attribute_required
    severity: error
    params: {attribute: justification, when_verdict: [FAILED]}
  CONFORMITE_VALEURS:
    description: Niveau de conformité attendu valide
    kind: attribute_values
    severity: error
    params: {attribute: conformite, values: [C, PC, NC, N/A]}
"""
