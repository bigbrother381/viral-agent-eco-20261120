# VIRAL AGENT — Rapport : sécurisation finale du mode économique (VA-009), 20/11/2026

**Simulation uniquement.** Aucun encodage, aucune vidéo, aucune publication, test_25 non exécuté, rien intégré au
projet original, DARKMATTER non modifié, MNP-BigBrother non lu, aucune installation, aucun commit.
Les simulations ne valident pas l'encodage réel.

## 1. État initial et fichiers modifiés
- État initial : `etat\eco-etat-initial-va009.json`. Depuis la fin de la reprise, seuls mes propres compléments au
  rapport et aux fiches avaient changé. Aucun conflit.
- Copies « avant » et diffs dans `diffs\` :

| Fichier | Changement |
|---|---|
| adaptive.py (+35 / −1) | `cadence_admit` devient le contrôle central (ajout du STOP) ; appel dans `_run_one` pour toute tentative non réelle, avant `reserve()` ; anomalie durable `cadence_fault` ; `verify_cadence` ; enregistrement de l'anomalie par `lock_incident` |
| pilot.py (+2 / −1) | message « vérification explicite requise » |
| test_failures.py (+14 / −2) | test_02 : nouvelles attentes de `run_cycle` (décision E1), puis vidéos distinctes à 6 h et 2 h |
| test_va009.py (nouveau) | 11 tests ciblés |

Empreintes : `etat\empreintes-va009.txt`.
- Les seuils RAM, la politique de STOP et les limites de cycle ne sont pas modifiés ; policy.json n'est pas touché par cette mission.

## 2. Cause précise de VA-009
`Engine.run_one` et `run_cycle` aboutissent à `_run_one`. Pour une tentative simulée, `_run_one` réservait la tâche et
insérait la tentative (`render_attempt RUNNING`) **sans** passer par `quiz_guards.consume_once`, le seul endroit où la
cadence était contrôlée. Le panneau et la route réelle y passaient ; pas ces deux chemins. RAM, STOP, verrou
d'exclusivité et limites de cycle étaient bien appliqués ; la cadence ne l'était pas.

## 3. Correction et preuve d'absence de contournement (chemins testés)
- Contrôle central unique : `Engine.cadence_admit(db, tentative)`. Il vérifie le STOP, l'horloge de confiance,
  l'absence d'anomalie non vérifiée et l'intervalle de 7 200 s, puis enregistre l'admission. Il est appelé dans la
  transaction d'admission de :
  - `consume_once` (panneau et route réelle) ;
  - `_run_one` pour les tentatives simulées (`run_one`, `run_cycle`).
- Un refus, quel qu'il soit, annule la transaction entière : l'horodatage n'est jamais modifié par un refus.
- Les seuls appels à `FixtureTree` sont dans `_run_one`, toujours après l'admission, et dans `inspect_h264`, un
  diagnostic sans vidéo traité par VA-012.
- **Avant correction**, 6 tests sur 10 échouaient : `run_cycle` a enchaîné 5 vidéos en un seul appel.
  **Après correction**, 11/11. **Mutation** (contrôle central neutralisé) : 6 tests sur 6 la détectent.
- **Renforcement (VA-011)** : un horodatage incohérent ou une horloge qui recule laisse désormais une anomalie
  durable. Le refus tient malgré le temps qui passe, le réarmement et le redémarrage, jusqu'à `verify_cadence` :
  confirmation du propriétaire pendant un STOP, puis l'intervalle repart de zéro.

## 4. Résultats détaillés (une suite à la fois, `tests\CAMPAGNE-*.txt`)
| Suite | Total | Réussis | Échoués | Ignorés | Non exécutés | RAM libre avant → après |
|---|---|---|---|---|---|---|
| Pilotage | 18 | 18 | 0 | 0 | 0 | 520 → 506 Mio |
| Finalisation | 11 | 11 | 0 | 0 | 0 | 507 → 489 Mio |
| « Échecs » | 14 | 14 | 0 | 0 | 0 | 489 → 484 Mio |
| « Verrous » | 26 | 25 | 0 | 0 | 1 (test_25 : encodeur H.264 réel absent, non autorisé) | 484 → 474 Mio |
| Correction VA-001 | 2 | 2 | 0 | 0 | 0 | 475 → 478 Mio |
| Mode économique | 20 | 20 | 0 | 0 | 0 | 483 → 477 Mio |
| VA-009 (chemins du moteur) | 11 | 11 | 0 | 0 | 0 | 479 → 473 Mio |
| **Total fonctionnel** | **102** | **101** | **0** | **0** | **1** | |
| Mutation cadence (panneau) | 4 | — | — | — | — | détectée 4/4 |
| Mutation VA-009 (moteur) | 6 | — | — | — | — | détectée 6/6 |

Couverture des exigences de la décision 2 :
- cadence : v01, v02, v07, v11 ;
- RAM : v03 ;
- STOP GLOBAL : v03, v06, v07 ;
- production unique : v06 ;
- limites de cycle : v03 ;
- pas d'enchaînement : v04, v05 ;
- refus sans effet sur l'horodatage : v01, v03, v08 ;
- échec qui consomme l'intervalle : v02, v05 et « échecs » test_02 ;
- interruption et redémarrage : v07, v08 ;
- horloges incohérentes : v08, v09, v11 ;
- route réelle intacte : v10.

Journaux intermédiaires (preuve brute du contournement, passages successifs) : `C:\dev\viral-agent-eco-20261120\PREUVES\tests\test_va009-*.txt`, `test_failures-VA009-avant-adaptation.txt`.

## 5. Mesure de RAM réelle (non intrusive)
- **La mesure a été faite pendant que Claude Code fonctionnait** (application Claude ouverte, avec cette session active).
  Le PC n'était donc pas au repos ; aucune application n'a été fermée.
- Programmes ouverts au moment de la mesure : relevé des processus fait à 13:38:24, juste après les lectures de
  13:37:23 à 13:38:23 (mémoire de travail cumulée par programme ; `ram\PROCESSUS-RAM.txt`) :

  | Programme | Processus | Mémoire de travail | Mémoire privée |
  |---|---|---|---|
  | Application Claude (dont cette session Claude Code) | 11 | 1 089 Mio | 1 603 Mio |
  | Services Windows (svchost) | 80 | 661 Mio | 386 Mio |
  | Microsoft Defender (MsMpEng) | 1 | 297 Mio | 330 Mio |
  | Microsoft Edge | 5 | 245 Mio | 94 Mio |
  | Explorateur Windows | 1 | 101 Mio | 90 Mio |
  | OneDrive | 1 | 77 Mio | 97 Mio |
  | PowerShell (commande de mesure) | 1 | 66 Mio | 56 Mio |
  | RuntimeBroker | 5 | 50 Mio | 26 Mio |
  | Registry | 1 | 48 Mio | 7 Mio |
  | Compression mémoire | 1 | 40 Mio | 1 Mio |
  | conhost | 5 | 39 Mio | 32 Mio |
  | ShellExperienceHost | 1 | 32 Mio | 16 Mio |

  Ces mémoires de travail se recouvrent en partie (pages partagées) : elles ne s'additionnent pas exactement.
- 20/11/2026, de 13:37:23 à 13:38:23, métrique du banc (GlobalMemoryStatusEx), 13 lectures sur 60 s :
  **473 / 522 / 555 Mio** disponibles (min / moy / max) sur 4 007 Mio.
  WMI FreePhysicalMemory : 561 Mio. `ram\MESURE-RAM.json`.
- **Seuil de 1 024 Mio non atteint : il manque au moins 551 Mio. Blocage constaté ; démarrage non forcé.**
  Le seuil de reprise (1 280 Mio) n'est pas atteint non plus.
- Principaux consommateurs (`ram\PROCESSUS-RAM.txt`) : application Claude, 11 processus, environ 1 089 Mio ;
  svchost, environ 661 Mio ; Microsoft Defender, environ 297 Mio ; Edge, environ 245 Mio.
  Le PC n'était donc pas réellement « au repos ». Aucune application n'a été fermée.

## 6. Intégrité des références protégées
viral-agent 40/40, sauvegarde 4/4, finalisation 207/207 : SHA-256 identiques aux relevés précédents. DARKMATTER :
76 fichiers, dernière écriture 12:35 (avant la mission). CLAUDE.md = AGENTS.md. `output\` vide ; aucun fichier H.264
(`avc1`) dans la copie. MNP-BigBrother non lu.

## 7. Incidents (`FICHES-DARKMATTER-VA009.md`)
- VA-009 : résolu dans la copie isolée.
- VA-011 (nouveau) : résolu dans la copie isolée.
- VA-003 : ouvert, blocage RAM constaté.
- VA-006 : ouvert, test_25 non autorisé.
- VA-012 (nouveau) : `inspect_h264` hors contrôle central.

## 8. Risques résiduels et recommandations
- Le mode économique ne règle pas la RAM : c'est le pic d'un rendu qui compte. Sur ce PC, avec l'application Claude
  ouverte, aucun rendu ne serait admis.
- `verify_cadence` repose sur un jeton de test ; un vrai authentificateur reste à enrôler (décision de Billel).
- VA-012 : soumettre `inspect_h264` au contrôle central avant toute restauration de l'encodeur.
- Les modules annexes `test_rest.py` et `test_light.py` (dépendances des suites) n'ont pas été lancés comme suites :
  ils précèdent la finalisation et n'ont pas été demandés.
- Recommandations :
  1. Billel mesure lui-même la RAM, application Claude et navigateur fermés, avec `ram\mesure_ram.py`.
  2. Si le seuil reste inaccessible, il décide d'une piste matérielle avant tout essai réel.
  3. Ensuite seulement : autorisation séparée pour relire l'encodeur `fa8c…` et lancer test_25.
  4. Aucune intégration au projet original avant ces étapes.

## 9. Addendum — précisions de Billel (20/11/2026)
1. **Composants absents** : `test_va009.py` n'utilise plus aucun composant restauré. Le travailleur est un remplaçant
   fictif en mémoire (`FakeTree`), défini dans le fichier de test, et la création de processus par `worker_tree` est
   bloquée par un garde-fou (test v00).
   - Résultat : 12/12.
   - Contrôle sous hook d'audit Python : 0 ouverture des 4 fichiers cités, 0 création de processus
     (`precisions-20261120\tests\audit_independance.txt`). Contrôle positif du hook : `audit_controle_positif.txt`.
   - Le hook ne voit pas l'appel direct `CreateProcessW` par ctypes : c'est le garde-fou v00 qui couvre ce chemin.
   - **Conflit signalé** : `synthetic_worker.py` (44aa9e99…) et `fixture_decoder_worker.py` (acfd47c4…) sont présents
     dans la copie depuis 11:58 aujourd'hui, copiés depuis la sauvegarde avec la récupération autorisée des suites
     « verrous » et « échecs ». Les suites d'Astra s'en servent encore : « échecs » (run_one réel synthétique) et
     « verrous » test_24. Je ne les ai ni supprimés ni modifiés (une suppression exige l'autorisation de Billel).
     Décision attendue. `encode-block-puzzle.py` et `MANIFESTE.json` sont absents et n'ont jamais été restaurés.
   - Aucun chemin `run_one` ou `run_cycle` n'a eu besoin d'un composant restauré : pas d'ARRÊT nécessaire.
2. **E1 et PAUSE** : voir `precisions-20261120\E1-PAUSE-COMPORTEMENT.md` (5 observations, 5/5). La vidéo reste en
   attente (`RETRY`) tant que son cycle est ouvert. Elle est abandonnée de fait (`DEFERRED` ou `INTERRUPTED`) si le
   cycle se ferme, et la demande de file est alors refaite en nouvelle vidéo. Cinq ambiguïtés sont signalées, sans
   aucun changement.
3. **RAM** : section 5 complétée (mesure faite pendant que Claude Code fonctionnait, liste des programmes).

**ARRÊT.** Aucune intégration, aucun encodage réel, aucune publication sans nouveau feu vert explicite de Billel.
