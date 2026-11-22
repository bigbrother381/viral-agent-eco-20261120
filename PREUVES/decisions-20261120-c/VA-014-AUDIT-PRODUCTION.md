# VA-014 — Audit en lecture seule des chemins de PRODUCTION (décision de Billel, 20/11/2026)

Aucune correction, aucun lancement de travailleur ni de processus, test_24 non modifié. Les empreintes des fichiers
lus sont dans `empreintes-sources.txt` (même dossier).

## Périmètre
- **Code de production** (racine de la copie isolée) : adaptive.py, worker_tree.py, pilot.py, pipe_controller.py,
  eco_mode.py, quiz_guards.py, h264_native.py, mf_decode.py, owner_auth.py, production_failures.py, rest_state.py,
  stop_lab.py, windows_meter.py, operator_stop.py, synthetic_worker.py, fixture_decoder_worker.py, Pilotage.cs
  (Pilotage.exe a la même empreinte que dans la finalisation : 3cca7900…).
- **Code de test**, exclu des chemins de production et cité seulement pour mémoire : test_*.py, fixture_mp4.py.
- **Outils de preuve** de Claude Code (PREUVES\…) : aucun ne lance de travailleur.
- Méthode : recherche des motifs `FixtureTree`, `synthetic_worker`, `fixture_decoder_worker`, `subprocess`, `Popen`,
  `CreateProcess`, `os.system`, `startfile`, `exec`, `spawn`, `Process(`, `ProcessStartInfo`, `run_one(`,
  `run_cycle(`, `inspect_h264(`, `_run_one(`, puis lecture des fonctions concernées.

## Mécanisme unique de lancement
`worker_tree.FixtureTree.__init__` → `_spawn` (worker_tree.py:107-133), via un appel direct à `CreateProcessW`.
Le script est choisi selon le mode (worker_tree.py:121-123) :
- `h264-check-decode-fixture` → fixture_decoder_worker.py ;
- autre mode `h264-*` → encode-block-puzzle.py (absent) ;
- tout autre mode → synthetic_worker.py.

`FixtureTree` est une classe publique **sans aucun contrôle** (cadence, STOP, RAM ou exclusivité).

## Chemins de production
| # | Fichier et fonction | Conditions de déclenchement | Passe par `Engine.cadence_admit` ? | Lancement possible sans admission ? | Preuves |
|---|---|---|---|---|---|
| P1 | adaptive.py `Engine._run_one` → `FixtureTree(folder, mode)` (l.512), appelée par `Engine.run_one` (l.406) et `Engine.run_cycle` (l.632) | mode non `h264-*` ; observation des ressources favorable (l.488), puis transaction d'admission et réservation, puis STOP non levé (l.509) | **Oui** : `cadence_admit` (l.501) dans la transaction précédente ; un refus annule tout avant `FixtureTree` | **Non** dans ce chemin | adaptive.py c22345e1… ; test_va009 v01-v05, v07 (12/12) ; mutation 6/6 |
| P2 | adaptive.py `Engine._run_one`, route réelle `h264-render-once` (l.512, l.532) | `Engine.render_h264` (l.389-398) appelle d'abord `require_render_authorization()`, qui refuse toujours | Oui, via `consume_once` (l.495) | Non. Elle lancerait de toute façon encode-block-puzzle.py, pas les deux travailleurs | h264_native.require_render_authorization ; test v10 |
| P3 | adaptive.py `Engine.inspect_h264` → `FixtureTree(folder, mode)` (l.359) | modes acceptés : `h264-check`, `h264-stubborn-child` seulement (l.346) ; STOP vérifié ; exclusivité | **Non** (VA-012) | **Ne lance pas** les deux travailleurs : les modes `h264-*` visent encode-block-puzzle.py, et le mode du décodeur est refusé l.346 | adaptive.py l.344-359 |
| P4 | synthetic_worker.py `main` → `subprocess.Popen(... "child")` (l.21) | s'exécute **à l'intérieur** d'un synthetic_worker déjà lancé (non `child`, mode hors `fault-*`, dossier sous `essais`, marqueur `synthetic-only`) | Hérite de P1 : le parent a été admis | Non, s'il est lancé via P1 | synthetic_worker.py l.11-22 |
| P5 | pilot.py `Panel` (confirm/tick/pause) | Simulation par horloge (`tick`) ; aucun appel à `run_one`, `run_cycle` ou `FixtureTree` | Oui pour l'admission (`consume_once`) | **Ne lance aucun travailleur** | grep : aucun appel `run_*`/`FixtureTree` dans pilot.py |
| P6 | pipe_controller.py `main` | Console du panneau ; Panel seulement ; sockets bloqués par un hook d'audit | sans objet | **Ne lance aucun travailleur** | pipe_controller.py l.17-18, l.76-78 |
| P7 | Pilotage.cs `Launch` → `Process` (l.108-114) | Lance seulement `python -IBS -X utf8 pipe_controller.py` | sans objet | **Ne lance aucun travailleur** (lance P6) | Pilotage.cs l.104-114 |
| P8 | operator_stop.py `request` | Écrit une demande de STOP dans SQLite | sans objet | **Ne lance aucun processus** | operator_stop.py |
| P9 | windows_meter.py `other_encoders` | **Lit** les lignes de commande pour détecter `synthetic_worker.py` (l.88) | sans objet | Détection seulement, aucun lancement | windows_meter.py l.60-92 |

**Aucun point d'entrée de production n'appelle `run_one`, `run_cycle` ni `inspect_h264`.** Panneau, console et
interface n'y font pas appel. Ces méthodes ne sont atteintes que par du code qui importe `adaptive` directement
(aujourd'hui : les tests).

## Appels de TEST (pour mémoire, hors production)
| Test | Appel | Contrôle central | Remarque |
|---|---|---|---|
| test_quiz_guards.py test_24 (l.299) | `FixtureTree(folder,"h264-check-decode-fixture")` direct → **fixture_decoder_worker.py** | **Non** | Constat VA-014 ; test conservé sans modification |
| test_quiz_guards.py test_25 (l.317) | `FixtureTree(..., "h264-validate-output")` → encode-block-puzzle.py (absent) | Non | Non exécuté |
| test_failures.py, test_rest.py, test_light.py | `run_one`/`run_cycle` → P1 | Oui (via P1) | test_failures remplace `FixtureTree` à l'intérieur de P1 |
| test_va009.py | `FixtureTree` remplacé par un faux ; création de processus bloquée | sans objet | aucun processus |

## Possibilités hors chemins de code
- **Exécution directe** d'un script par un utilisateur ou un autre programme : `python synthetic_worker.py …` ou
  `python fixture_decoder_worker.py …`. Seules les vérifications internes du script s'appliquent : dossier sous `essais`,
  marqueur `synthetic-only` ou `control-only`, nom hexadécimal à 32 caractères, mode attendu.
- **Appel direct de `FixtureTree`** par tout code Python qui importe worker_tree.

## Risques
| Risque | Statut |
|---|---|
| Un chemin de **production** lance synthetic_worker.py sans admission | **Non confirmé** : P1 passe par `cadence_admit` ; aucun autre chemin de production ne lance ce script |
| Un chemin de **production** lance fixture_decoder_worker.py | **Non confirmé** : aucun ; P3 refuse ce mode, P5 à P9 ne lancent aucun travailleur |
| Lancement hors contrôle par du code de **test** | **Confirmé** : test_24 (fixture_decoder_worker.py) |
| Lancement hors contrôle par **appel direct** de `FixtureTree` ou exécution directe d'un script | **Confirmé comme possibilité**, sans aucun appel de ce type dans le code de production |
| Même schéma appliqué au futur encodeur réel | **Risque potentiel** : `FixtureTree` lancerait encode-block-puzzle.py sans contrôle via P3 (VA-012) ou un appel direct, si l'encodeur était restauré |
| Nature des travailleurs | synthetic_worker.py : marqueurs de fichiers et attente. fixture_decoder_worker.py : décodage en lecture d'un témoin Motion JPEG de 16 × 16 pixels, aucun encodeur |

## Conclusion
- **Production** : aucun lancement de ces travailleurs sans admission n'a été trouvé.
- **Tests et appels directs** : lancement hors contrôle confirmé (test_24) ou possible (appel direct, exécution directe).
- La correction éventuelle (par exemple, faire exiger par `FixtureTree` une autorisation délivrée par l'admission)
  sera décidée séparément, **avant toute restauration de l'encodeur réel**.
