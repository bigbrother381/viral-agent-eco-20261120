# Chemins d'appel des travailleurs (point 1 des décisions de Billel, 20/11/2026)

Lecture seule. Recherche exhaustive dans les fichiers `.py` de la copie isolée (hors `essais`) des motifs :
`FixtureTree`, `synthetic_worker`, `fixture_decoder_worker`, `subprocess.`, `Popen`, `CreateProcess`,
`sys.executable`, `os.system`, `os.startfile`.

## 1a. Empreintes
| Fichier | SHA-256 | Inventaire de la sauvegarde |
|---|---|---|
| synthetic_worker.py | 44aa9e99433da34d2fcbfb9f26f3570822bae38c47f733643f6d5ac9b9da8d7e | Identique aux versions « échecs » et « verrous ». Différente de la version 3bcf1bf8… (adaptatif, H264, repos), qui n'est pas celle copiée. |
| fixture_decoder_worker.py | acfd47c44eb2e236a23bdcb8a61da32a3f4830e6ed4dbf392824b0db6d612219 | Identique à la version « verrous », la seule de l'inventaire |

## 1b. Mécanisme de lancement
Le seul lanceur de ces scripts dans le code est `worker_tree.FixtureTree._spawn` (appel direct `CreateProcessW`).
Le script lancé dépend du mode :
- modes ne commençant pas par `h264-` → `synthetic_worker.py`, qui lance à son tour un processus enfant
  (`subprocess.Popen`, mode `child`) ;
- `h264-check-decode-fixture` → `fixture_decoder_worker.py` ;
- autres modes `h264-*` → `encode-block-puzzle.py` (absent de la copie).

`FixtureTree` ne contient **aucun** contrôle (cadence, STOP, RAM, exclusivité). Ces contrôles n'existent que dans les
appelants de `adaptive.Engine`.

## Inventaire des chemins
| # | Appelant | Mode → script | Contrôle central `cadence_admit` avant le lancement ? | Autres gardes |
|---|---|---|---|---|
| C1 | `adaptive.Engine._run_one` (via `run_one`, `run_cycle`), tentative simulée, adaptive.py:512 | `short`, `cooperative`, `fault-*`… → synthetic_worker.py | **OUI** : adaptive.py:501, dans la transaction précédente ; un refus annule tout et `FixtureTree` n'est jamais atteint | STOP (permit, latched), RAM (`checked`, `observe`), exclusivité (`exclusive`), limites de cycle (`reserve`) |
| C2 | `_run_one`, route réelle `h264-render-once`, adaptive.py:512 et :532 | → encode-block-puzzle.py (absent) | OUI, via `consume_once` (adaptive.py:495), mais la route est verrouillée en amont par `require_render_authorization` | ne lance pas les deux travailleurs étudiés |
| C3 | `adaptive.Engine.inspect_h264`, adaptive.py:359 | `h264-check`, `h264-stubborn-child` → encode-block-puzzle.py (absent) | **NON** (déjà signalé : VA-012) | STOP, exclusivité ; ne lance pas les deux travailleurs étudiés (le mode du décodeur est refusé ligne 346) |
| C4 | **test_quiz_guards.py test_24, ligne 299 : `FixtureTree(folder,"h264-check-decode-fixture")` direct** | → **fixture_decoder_worker.py** | **NON** | **aucune** : pas d'Engine, pas de STOP, pas de RAM, pas d'exclusivité, pas de cadence |
| C5 | test_quiz_guards.py test_25, ligne 317 : `FixtureTree(folder,"h264-validate-output")` direct | → encode-block-puzzle.py (absent) | NON | aucune ; test non exécuté (exclu par le lanceur) |
| C6 | test_failures.py (`patch(adaptive.FixtureTree, side_effect=choose)`) | → synthetic_worker.py | OUI : remplace `FixtureTree` à l'intérieur de C1, donc après `cadence_admit` | celles de C1 |
| C7 | test_rest.py et test_light.py : `run_one`/`run_cycle` (→ C1) ; sous-processus Python de crash, de slot ou d'operator_stop qui exécutent leur propre fichier de test | → C1 | OUI quand ils passent par C1. Ces suites n'ont pas été lancées dans les campagnes. | — |
| C8 | Exécution directe d'un script (`python synthetic_worker.py <dossier> <mode>` ou `python fixture_decoder_worker.py <dossier> h264-check-decode-fixture`) | le script lui-même | **NON** | uniquement les vérifications internes des scripts : dossier sous `essais`, présence du fichier marqueur, nom de dossier hexadécimal |
| C9 | Appel direct de `worker_tree.FixtureTree(...)` par tout code Python | selon le mode | **NON** | aucune |
| — | test_va009.py | `FixtureTree` remplacé par un faux ; `worker_tree.create` bloqué | sans objet : aucun processus | garde-fou v00 |

Les panneaux (`pilot.Panel`, `pipe_controller`) ne lancent aucun travailleur : la simulation y avance par `tick`.

## 1c. Conclusion
Des chemins lancent ces travailleurs **sans passer par le contrôle central** : C4 (test existant, exécuté pendant les
campagnes de 11:58, 13:21 et 13:36), C8 et C9 (possibles). → **ARRÊT** et fiche VA-014. Aucune correction n'a été faite.
