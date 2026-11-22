# VA-014 — Travailleurs lançables sans le contrôle central

| Champ | Valeur |
|---|---|
| Identifiant | VA-014 |
| Date | 2026-11-20 |
| Projet | VIRAL AGENT (copie isolée C:\dev\viral-agent-eco-20261120) |
| Gravité (évaluation Claude Code) | Faible aujourd'hui, à traiter avant toute intégration |
| Statut | Ouvert. ARRÊT demandé par la décision 1c. Non corrigé. |

## Symptômes
`fixture_decoder_worker.py` (et potentiellement `synthetic_worker.py`) peut être lancé sans passer par
`Engine.cadence_admit` : pas de cadence, de STOP, de RAM ni d'exclusivité.

## Faits confirmés
- Le seul lanceur du code est `worker_tree.FixtureTree`. Il n'applique **aucun** contrôle ; ceux-ci sont dans les
  appelants de `adaptive.Engine`.
- `test_quiz_guards.py` test_24 (ligne 299) construit directement `FixtureTree(folder,"h264-check-decode-fixture")`,
  ce qui lance `fixture_decoder_worker.py` hors de tout contrôle. Ce test a été exécuté lors des campagnes du
  20/11/2026, à 11:58, 13:21 et 13:36.
- Ce que fait ce travailleur (lecture du code) : il décode un témoin Motion JPEG de 16 × 16 pixels avec Media Foundation,
  en lecture seule, et n'ouvre jamais d'encodeur. Il refuse tout dossier hors `essais\…\<32 hex>` sans `control-only`.
- Les scripts peuvent aussi être exécutés directement par n'importe quel processus (C8), et `FixtureTree` peut être
  appelé par n'importe quel code Python (C9).
- La production simulée (`run_one`, `run_cycle`) passe, elle, par le contrôle central avant tout lancement (C1).
- Empreintes conformes à l'inventaire : synthetic_worker.py 44aa9e99… ; fixture_decoder_worker.py acfd47c4….

## Hypothèses
- Risque pratique faible tant que ces travailleurs restent fictifs (marqueurs de fichiers, décodage d'un témoin de
  16 × 16 pixels).
- Le même schéma (`FixtureTree` sans garde) permettrait de lancer `encode-block-puzzle.py` hors contrôle si l'encodeur
  était restauré (modes `h264-*`, voir C3, C5 et VA-012).

## Correction
Aucune (interdite par la décision 1c). Pistes à soumettre à Billel :
- faire vérifier par `FixtureTree` un jeton d'admission délivré par `cadence_admit` ;
- ou réserver `FixtureTree` aux appels internes d'`Engine` ;
- et soumettre test_24, ou le retirer de la campagne.

## Preuves
- PREUVES\decisions-20261120-b\etat\CHEMINS-TRAVAILLEURS.md (inventaire C1 à C9)
- PREUVES\decisions-20261120-b\etat\empreintes-travailleurs.txt
- Journaux des campagnes : PREUVES\tests\test_quiz_guards*.txt, PREUVES\reprise-20261120\tests\CAMPAGNE-04-verrous.txt,
  PREUVES\va009-20261120\tests\CAMPAGNE-04-verrous.txt
