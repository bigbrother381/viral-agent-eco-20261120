# VIRAL AGENT — Rapport final : reprise du mode économique (20/11/2026)

Exécutant : Claude Code. Décideur : Billel. Coordinateur : Akira.
**Simulation uniquement.** Aucun encodage H.264 réel, aucune vidéo produite, aucune publication, aucun OAuth, aucune
dépendance installée, aucun commit ni push. Rien n'est intégré au projet original. DARKMATTER n'a pas été modifié.
Les preuves sont relatives à `PREUVES\reprise-20261120`.

## 1. État initial de la copie isolée
- Instantané : `etat\eco-etat-initial-reprise.json` (474 fichiers).
- Changements par rapport à la copie d'origine : seul `pilot.py` était modifié (VA-001, ligne 100, présente). S'y
  ajoutaient 13 fichiers déjà connus (suites « verrous » et « échecs » avec leurs dépendances, test_correction_plafond),
  ainsi que les essais et les preuves. Aucun conflit.
- Refus de démarrage confirmé avant toute modification : `C:\dev\viral-agent-eco-20261120\PREUVES\tests\test_correction_plafond-A3-controle-initial.txt` (2/2).
  Les journaux intermédiaires (A4, A6, premiers passages) sont aussi dans `PREUVES\tests\`.

## 2. Modifications exactes
| Fichier | Nature | Diff |
|---|---|---|
| policy.json | + `min_start_interval_seconds: 7200` | diffs\policy.json.diff |
| adaptive.py | validation de la cadence (minimum 7 200, maximum 86 400) ; table `start_cadence` ; `cadence_check` / `cadence_admit` ; index unique « une seule tentative RUNNING » ; initialisation de la file | diffs\adaptive.py.diff |
| quiz_guards.py | `engine.cadence_admit` dans la transaction d'admission | diffs\quiz_guards.py.diff |
| rest_state.py | `interrupt_all` remet en file l'élément RUNNING | diffs\rest_state.py.diff |
| pilot.py | messages de cadence ; aperçu de la cadence placé **après** plafond, budget et ressources ; liaison avec la file | diffs\pilot.py.diff ; depuis la finalisation : diffs\pilot.py.depuis-finalisation.diff |
| test_failures.py | 3 endroits `COMPLETE` → `SIMULATED_COMPLETE` (simulations uniquement) | diffs\test_failures.py.diff |
| test_pilot.py | tests 06 et 09 : refus vérifié avant 7 200 s, puis autorisation (écart E1) | diffs\test_pilot.py.diff |
| eco_mode.py (nouveau) | configuration figée et file FIFO persistante | — |
| eco_config.json (nouveau) | profil 1080 × 1920 / 30 i/s / 18 s / 540 images ; dossier de sortie ; un seul rendu | — |
| test_mode_eco.py (nouveau) | 20 tests : cadence, séquentiel, faux COMPLETE, RAM et réarmement | — |
| REGLES-VIRAL-AGENT.md (nouveau) | règle permanente B1 et rappel du mode économique | — |
| output\ (nouveau, vide) | dossier de sortie provisoire | — |

Les copies « avant » sont dans `diffs\*.AVANT`. Les empreintes sont dans `etat\empreintes-fichiers-modifies.txt`.
Instantané final : `etat\eco-etat-final.json` (997 fichiers, agrégat 114b1655…562c).

## 3. Résultats des tests (campagne A10, une suite à la fois)
| Suite | Total | Réussis | Échoués | Ignorés | Non exécutés | RAM libre avant → après |
|---|---|---|---|---|---|---|
| 01 Pilotage (test_pilot) | 18 | 18 | 0 | 0 | 0 | 397 → 405 Mio |
| 02 Finalisation | 11 | 11 | 0 | 0 | 0 | 405 → 406 Mio |
| 03 « Échecs » (test_failures) | 14 | 14 | 0 | 0 | 0 | 406 → 408 Mio |
| 04 « Verrous » (test_quiz_guards) | 26 | 25 | 0 | 0 | **1 (test_25)** | 408 → 405 Mio |
| 05 Correction VA-001 | 2 | 2 | 0 | 0 | 0 | 405 → 406 Mio |
| 06 Mode économique | 20 | 20 | 0 | 0 | 0 | 406 → 405 Mio |
| **Total** | **91** | **90** | **0** | **0** | **1** | |

Sorties brutes : `tests\CAMPAGNE-*.txt` et `tests\CAMPAGNE-RESUME.txt`.
Contrôle par mutation : avec la cadence neutralisée en mémoire, 4 tests de cadence sur 4 échouent (`tests\mutation_cadence.txt`).

Correspondance avec la liste A10 :
- STOP GLOBAL : pilotage 07, 08, 12, 15, 17 ; mode éco c10, s03 ; finalisation (STOP à la frontière de fin).
- RAM insuffisante : pilotage 04, 05 ; mode éco r01 (limite exacte de 1 024 Mio), c06, c08.
- Réarmement après PAUSE : pilotage 09 ; mode éco r02 (1,25 Gio pendant 60 s), r03 (120 s).
- Seuils de 20 et 30 incidents : « échecs » 04, 05, 08, 09.
- Cadence de 2 h : mode éco c05, c06, c07, c08, c10, c11.
- Clics répétés : c01 ; pilotage 03.
- Redémarrage simulé : c02 ; pilotage 08.
- Horloge qui recule : c03 ; « échecs » 14.
- Horodatages incohérents : c04.
- Persistance des verrous : c10, c02 ; pilotage 08.
- Production séquentielle : s01, s02, s03, c09.
- Refus des faux COMPLETE : f01, f02 ; finalisation (aucun COMPLETE, même avec une taille non nulle).

**Ce n'est pas un « tout vert » :** test_25 est NON EXÉCUTÉ. La réussite des simulations ne valide pas l'encodage réel.
Note : les 22 fichiers `.mp4` présents sous `essais\` sont des témoins synthétiques Motion JPEG de 16 × 16 pixels
construits en pur Python par la suite « verrous ». Ce ne sont ni du H.264 ni des vidéos produites.

## 4. test_25
NON EXÉCUTÉ — encodeur H.264 réel absent. Voir `etat\TEST25-ET-ENCODEURS.md` (trois versions, dépendances exactes).

## 5. Protections RAM et STOP
Inchangées : 1 024 Mio pour démarrer ; 1,25 Gio stables pendant 60 s et 120 s depuis la PAUSE pour le réarmement ;
20 échecs → fin de cycle ; 30 échecs ou incident critique → STOP ; STOP GLOBAL prioritaire. Les clés RAM de policy.json
ne sont pas modifiées (voir diffs\policy.json.diff : seule la clé de cadence est ajoutée).

## 6. Mécanisme des deux heures
- 7 200 s entre deux tentatives **admises**. Une configuration plus basse est refusée au chargement (c11).
- La règle est vérifiée et enregistrée dans la **même transaction** que l'admission. Un refus avant admission (RAM,
  STOP, confirmation expirée) ne compte pas (c08) ; une tentative admise puis échouée compte (c07).
- Horloge qui recule ou horodatage de cadence incohérent → incident critique, STOP, refus maintenu même après réarmement (c03, c04).
- Persistant dans SQLite : survit à l'arrêt et au redémarrage (c02, c10). Aucun démarrage automatique.
- Écart E1 (VA-007) : une reprise après PAUSE compte comme une nouvelle admission, donc elle attend 2 h. C'est la règle
  stricte retenue ; elle reste à confirmer par Billel.
- Superposition des règles (VA-008) : avec le palier par défaut, la règle existante des 6 h entre cycles et la limite
  d'une vidéo par cycle dominent. La règle des 2 h est un garde-fou supplémentaire.
- Limite (VA-009) : les chemins synthétiques `run_one` et `run_cycle` ne passent pas par l'admission, donc pas par la cadence.

## 7. Production séquentielle
- File FIFO persistante (`eco_queue`) avec un seul élément RUNNING (index unique). Un élément n'est lié qu'au moment
  d'une admission confirmée par l'opérateur.
- Fin simulée → SIMULATED_DONE ; échec → FAILED, sans enchaînement ; PAUSE, STOP ou redémarrage → l'élément revient en
  tête de file, sans relance automatique (s01 à s03).
- Index unique global : une seule tentative RUNNING dans tout le journal (c09).
- Aucun fichier produit ; aucun état simulé n'est présenté comme une vraie vidéo.

## 8. Stockage
`C:\dev\viral-agent-eco-20261120\output` (vide). Une configuration qui pointe vers Temp, OneDrive ou un autre dossier
est refusée (s04). Le SSD définitif reste à choisir par Billel.

## 9 à 13. Documents éditoriaux
- Étude YouTube et section « Conformité éditoriale, juridique et plateforme » : `docs\ETUDE-YOUTUBE.md`. Sources datées
  du 20/11/2026 : S1 (monétisation), S2 (signalement IA), S3 (conçu pour les enfants), S4 (Commission), S5 (miroir non
  officiel de l'article 50). Points « À VÉRIFIER » : texte officiel de l'AI Act (EUR-Lex illisible), effet de l'AI
  Omnibus, Content ID, marques, règles Rockstar/Take-Two et Roblox, licences musicales, conséquences d'une mauvaise
  classification, RGPD et DSA.
- Proposition audio : `docs\PROPOSITION-AUDIO.md`.
- Public cible : `docs\PUBLIC-CIBLE.md`.
- Feuille de route du détecteur de formats viraux : `docs\FEUILLE-DE-ROUTE-DETECTEUR.md`.
- Règle B1 : `C:\dev\viral-agent-eco-20261120\REGLES-VIRAL-AGENT.md`.

## 14. Points juridiques à faire valider
Rôle de VIRAL AGENT au sens de l'article 50 (fournisseur ou déployeur) ; statut d'hypertrucage ou non des puzzles
animés ; textes GTA 6 et « intérêt public » ; usage des marques de jeux dans les titres et les schémas ; licences
musicales (publication et monétisation) ; voix synthétiques ; classification « conçu pour les enfants » (cas Roblox) ;
règles européennes sur les mineurs. Cette étude n'est pas une conformité juridique certifiée.

## 15. Incidents à transmettre à DARKMATTER
`incidents\FICHES-DARKMATTER-20261120.md` : VA-002, VA-003 et VA-006 (récurrents) ; VA-007 à VA-010 (nouveaux).

## 16. Limites et risques restants
- Le mode économique réduit la charge moyenne, **pas le pic d'un rendu**. La RAM libre (389 à 434 Mio) reste très
  en dessous du seuil.
- L'encodage réel n'a jamais été validé dans cette copie (test_25 et VA-006).
- `run_cycle` reste hors cadence (VA-009).
- La file n'est pas obligatoire : si elle est vide, le banc fonctionne comme avant.
- Le dossier Temp « verrous » est illisible (VA-004) ; la version de l'encodeur requise n'existe que dans l'archive.

## 17. Recommandation pour la prochaine étape
1. Billel tranche l'écart E1 (VA-007) et la question de `run_cycle` (VA-009).
2. Billel décide d'un essai de mesure RAM réel, PC au repos et sans encodage, avec la métrique du banc, pour
   déterminer si un rendu est seulement envisageable sur ce PC.
3. Seulement ensuite, et sur autorisation : relecture complète de la version fa8c5dc5 de l'encodeur, puis exécution de
   test_25 dans la copie isolée.
4. Revue juridique des points de la section 14 avant toute création de compte ou publication.

**ARRÊT.** J'attends une nouvelle décision de Billel.
