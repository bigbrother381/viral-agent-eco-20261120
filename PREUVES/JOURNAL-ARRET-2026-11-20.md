# Journal — mode économique, copie isolée (20/11/2026)

Aucun encodage H.264, aucune publication, Pilotage.exe non lancé. Seule la copie
`C:\dev\viral-agent-eco-20261120` a été modifiée.

## Étapes 1–2 (réussies)
- VIRAL-AGENT-INTEGRAL.zip : 4a8cac97a1bfc48ee558f48da0a24a694f3837ea1afd6d2c6174772c52ddb963 (conforme).
- Finalisation Temp → `C:\dev\Viral-Agent-finalisation-cd689d62` : 207/207, agrégat 1a153eb8…0075.
  PREUVES-FINALISATION.json 60/60 conformes ; FINALISATION-ISOLEE.zip 206/206 = dossier.
- Copie isolée : 207/207 identiques (`empreintes/eco-initial.json`).

## Étape 3 — premier passage (avant correction)
- test_finalisation.py : 11/11 OK (3,664 s), RAM libre 520 → 517 Mio.
- test_pilot.py : 17/18, FAIL test_10 (« plafond » attendu, « Le budget du cycle est atteint. » reçu), RAM libre 510 → 517 Mio.
  Cause : `Panel.admission_reason()` (ajoutée par la finalisation) prévisualise `reserve()` avant la règle de plafond.

## Correction validée par Akira (option 1)
- `pilot.py` : règle de plafond évaluée avant l'aperçu du budget (voir `diagnostic/correction-pilot.diff`). Aucun seuil modifié.
- Nouveau test `test_correction_plafond.py` (plafond → « Le plafond du cycle est atteint. » ; budget → « Le budget du cycle est atteint. »).

## Suites retrouvées (archive de sauvegarde, empreintes = inventaire)
- « verrous » = test_quiz_guards.py (26), « échecs » = test_failures.py (14). Dossier Temp verrous : accès refusé (ACL non modifiée).
- Copiés sans écrasement : test_quiz_guards.py, test_failures.py, test_rest.py, test_light.py, fixture_mp4.py,
  card-0..3.jpg, synthetic_worker.py, fixture_decoder_worker.py, operator_stop.py.
- Exclu volontairement : encode-block-puzzle.py (script de l'encodeur réel).

## Deuxième passage (sorties brutes dans `tests/`)
| Suite | Résultat |
|---|---|
| test_finalisation.py | 11/11 OK |
| test_pilot.py | 18/18 OK |
| test_correction_plafond.py | 2/2 OK |
| test_failures.py | 0/14 — ERROR en setUp l.36 : `IntegrityError: verified production output required` |
| test_quiz_guards.py | 25/26 — FAIL test_25 : code 2 (script encodeur absent) au lieu de 71 |

## ARRÊT
La suite « échecs » demande une adaptation au contrat de la finalisation (COMPLETE réservé aux sorties vérifiées).
La suite « verrous » n°25 demande une décision sur la présence de encode-block-puzzle.py. Rien n'a été modifié dans ces suites.

## Empreintes avant/après (`empreintes/`)
viral-agent 40/40, sauvegarde 4/4, finalisation C:\dev 207/207, finalisation Temp 207/207, MNP-BigBrother 29 217 (taille+date) : inchangés.
