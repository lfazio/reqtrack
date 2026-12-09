"""Modèle de projet commenté produit par ``reqtrack init`` (SDD_REQTRACK_FR_0420_a).

Le modèle est un fichier YAML valide : il se charge sans erreur de structure et illustre
chaque notion (types de documents, règles de capture, liens, vérifications, rapport
personnalisé). Les chemins de documents sont des exemples à adapter.
"""
from __future__ import annotations

from .. import SCHEMA_VERSION

PROJECT_TEMPLATE = """\
# Projet REQTRACK — modèle généré par « reqtrack init ».
# Tout est configurable : aucun format d'exigence n'est imposé par l'outil.
# Les expressions sont des expressions régulières Python (module re) ; l'option MULTILINE
# est appliquée par défaut (^ et $ désignent le début et la fin de chaque ligne).
# Les documents déclarés ne sont JAMAIS modifiés par REQTRACK : ils sont la base de données.
schema_version: {schema}

project:
  name: Mon projet
  version: 0.1.0
  description: Traçabilité spécification → conception → tests.

settings:
  propagate_status: true        # statut de vérification propagé vers l'amont
  cache_dir: .reqtrack_cache    # cache des captures (régénérable)
  fail_on: error                # seuil du code de sortie 1 de « reqtrack analyse »

plugins: []                     # modules Python ajoutant extracteurs, vérifications, rendus

doc_types:

  # Spécification en Markdown :
  #   [Exigence] SPEC_0010_a : Titre
  #   Texte de l'exigence.
  #   [Source] BESOIN_0001, BESOIN_0002
  #   [Justification] T, D
  SPECIFICATION:
    role: exigence              # exigence | test | résultat
    element:
      # groupe nommé obligatoire : id ; facultatif : title
      start: '^\\[Exigence\\]\\s+(?P<id>SPEC_\\d{{4}}_[a-z])\\s*:\\s*(?P<title>.+?)\\s*$'
      # fin exclusive : l'anticipation (?=...) laisse le titre suivant hors du corps
      end: '^(?=#{{1,6}}\\s)'
    references:
      - name: source
        pattern: '^\\[Source\\]\\s*(?P<refs>.+)$'    # refs : liste découpée par item_pattern
        item_pattern: 'BESOIN_\\d{{4}}'
        kind: couvre
    attributes:
      - name: justification
        pattern: '^\\[Justification\\]\\s*(?P<value>.+?)\\s*$'
      - name: derivee
        pattern: '^\\[Dérivée\\]\\s*(?P<value>.+?)\\s*$'
    revision: '^(?P<base>.+)_(?P<rev>[a-z])$'      # indice de révision dans l'identifiant
    derived:
      marker: '^\\[Source\\]\\s*Dérivée\\s*$'
      justification_attribute: derivee

  # Besoins dans un document Word, repérés par le style de paragraphe « Exigence » :
  #   BESOIN_0001 : Titre       (l'option style_prefix produit « [[Exigence]] BESOIN_0001 : Titre »)
  BESOINS_WORD:
    role: exigence
    extractor: docx
    extractor_options: {{style_prefix: true}}       # préfixe chaque paragraphe par [[style]]
    element:
      start:
        pattern: '^\\[\\[Exigence\\]\\]\\s*(?P<id>BESOIN_\\d{{4}})\\s*:\\s*(?P<title>.+)$'
        flags: [MULTILINE, IGNORECASE]
      end: '^(?!\\[\\[Exigence\\]\\])'          # le corps s'arrête au premier autre style
    ignore_lines: ['^\\[\\[Commentaire\\]\\]']

  # Plan de tests (cas de test vérifiant la spécification)
  PLAN_TEST:
    role: test
    element:
      start: '^\\[Test\\]\\s+(?P<id>TEST_\\d{{4}}_[a-z])\\s*:\\s*(?P<title>.+?)\\s*$'
      end: '^(?=#{{1,6}}\\s)'
    references:
      - name: source
        pattern: '^\\[Source\\]\\s*(?P<refs>.+)$'
        item_pattern: 'SPEC_\\d{{4}}_[a-z]'
        kind: vérifie
    attributes:
      - name: methode
        pattern: '^\\[Méthode\\]\\s*(?P<value>[IADT])\\s*$'
    revision: '^(?P<base>.+)_(?P<rev>[a-z])$'

  # Rapport de tests : document modificateur du plan (voir « modifies » ci-dessous). Chaque bloc
  # [Test] ID ne porte que le résultat ; il complète le cas de même identifiant du plan, sans lien
  # ni référence. Pour un rapport relié par un lien « résultat », ajouter une règle « references ».
  RAPPORT_TEST:
    role: résultat
    element:
      start: '^\\[Test\\]\\s+(?P<id>TEST_\\d{{4}}_[a-z])(?:\\s*:\\s*(?P<title>.+?))?\\s*$'
      end: '^(?=#{{1,6}}\\s)'
    attributes:
      - name: verdict                # [Resultat] PASS ou FAIL
        pattern: '^\\[Resultat\\]\\s*(?P<value>PASS|FAIL)\\s*$'
      - name: justification          # obligatoire si FAIL (vérification ci-dessous)
        pattern: '^\\[Justification\\]\\s*(?P<value>.+?)\\s*$'
    verdict_attribute: verdict
    verdict_map: {{PASS: PASSED, FAIL: FAILED}}

documents:                      # chemins relatifs au répertoire de ce fichier
  - {{alias: BESOINS, path: besoins.docx, type: BESOINS_WORD}}
  - {{alias: SPEC, path: specification.md, type: SPECIFICATION}}
  - {{alias: TESTS, path: plan_tests.md, type: PLAN_TEST}}
  # modifies : RESULTATS complète les cas de TESTS (verdict, justification) au lieu d'être relié par un lien
  - {{alias: RESULTATS, path: rapport_tests.md, type: RAPPORT_TEST, modifies: TESTS}}

links:                          # le document aval cite le document amont
  - {{downstream: SPEC, upstream: BESOINS, kind: couvre}}
  - {{downstream: TESTS, upstream: SPEC, kind: vérifie}}

checks:
  - name: Justification de la forme [IADT](, [IADT])
    kind: attribute_pattern
    severity: error
    documents: [SPEC]
    params: {{attribute: justification, pattern: '[IADT](?:\\s*,\\s*[IADT])*'}}
  - name: Justification de tout résultat FAIL
    kind: attribute_required
    severity: error
    documents: [RESULTATS]
    params: {{attribute: justification, when_attribute: verdict, when_pattern: FAIL}}
  - name: Source obligatoire (sauf dérivée justifiée)
    kind: reference_required
    severity: error
    documents: [SPEC, TESTS]
    params: {{allow_derived: true}}

reports:
  - name: exigences_non_couvertes
    title: Exigences non couvertes
    format: html
    output: rapports/non_couvertes.html
    sections:
      - kind: uncovered
        title: Exigences sans couverture
"""


def project_template() -> str:
    """Texte YAML du modèle de projet."""
    return PROJECT_TEMPLATE.format(schema=SCHEMA_VERSION)
