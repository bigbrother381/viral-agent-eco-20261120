# Fiches compatibles DARKMATTER — mission « reprise du mode économique » (20/11/2026)

À transmettre à DARKMATTER sur décision de Billel. Rien n'a été écrit dans C:\dev\darkmatter.
Gravité = évaluation de Claude Code. Les preuves sont relatives à C:\dev\viral-agent-eco-20261120\PREUVES\reprise-20261120.

---
## VA-002 (récurrent) — Suites « verrous » et « échecs »
- **Date** : 2026-11-20 · **Projet** : VIRAL AGENT · **Gravité** : moyenne → faible · **Statut** : résolu en simulation, sauf test_25 (VA-006)
- **Symptômes** : 0/14 (« échecs »), 25/26 (« verrous »).
- **Cause confirmée** : la suite « échecs » écrivait `COMPLETE` pour des simulations, ce que le verrou de la finalisation interdit.
- **Correction** : 3 endroits de `test_failures.py` passent à `SIMULATED_COMPLETE` (historique synthétique,
  sortie de `run_cycle` avec le travailleur fictif, budget rempli artificiellement). Aucune protection n'est modifiée.
- **Tests** : « échecs » 14/14 ; « verrous » 25/25 lancés + 1 NON EXÉCUTÉ.
- **Preuves** : diffs/test_failures.py.diff ; tests/CAMPAGNE-03-echecs.txt ; tests/CAMPAGNE-04-verrous.txt.

## VA-003 (récurrent) — RAM insuffisante
- **Date** : 2026-11-20 · **Gravité** : élevée pour un rendu réel · **Statut** : ouvert
- **Faits** : mémoire physique libre relevée entre 389 et 434 Mio pendant la campagne (520 Mio ce matin) ; seuil 1 024 Mio inchangé.
- **Hypothèse** : charge croissante du poste au fil de la journée ; métrique différente de celle du banc (`FreePhysicalMemory` contre `GlobalMemoryStatusEx`).
- **Preuves** : en-têtes de tests/CAMPAGNE-*.txt.

## VA-006 (récurrent) — test_25 non exécuté
- **Date** : 2026-11-20 · **Gravité** : moyenne, bloquante avant le rendu réel · **Statut** : ouvert
- **Faits** : test_25 dépend du mode `h264-validate-output`, présent seulement dans encode-block-puzzle.py fa8c5dc5… ;
  restauration interdite par la mission ; NON EXÉCUTÉ — encodeur H.264 réel absent.
- **Preuves** : etat/TEST25-ET-ENCODEURS.md ; run_verrous_sans_test25.py.

## VA-007 (nouveau) — Écart E1 : reprise après PAUSE et cadence de 2 h
- **Date** : 2026-11-20 · **Gravité** : faible (choix de conception) · **Statut** : à valider par Billel
- **Symptômes** : avec la cadence, test_pilot 06 et 09 échouaient : une reprise après PAUSE était refusée.
- **Cause confirmée** : une reprise après PAUSE crée une **nouvelle admission** (nouvelle tentative, nouveau jeton).
  La règle « toute tentative admise compte » l'oblige donc à attendre 2 h.
- **Correction** : règle stricte retenue, aucun verrou affaibli. Les tests 06 et 09 vérifient désormais le refus, puis
  l'autorisation après 7 200 s ; le reste de leurs vérifications est inchangé.
- **Décision demandée** : confirmer la règle stricte, ou autoriser une exception pour la reprise de la même vidéo.
- **Preuves** : C:\dev\viral-agent-eco-20261120\PREUVES\tests\test_pilot-A6-ecart-E1-avant-adaptation.txt (2 FAIL) ; diffs/test_pilot.py.diff.

## VA-008 (nouveau) — Règles de cadence superposées
- **Date** : 2026-11-20 · **Gravité** : information / limite · **Statut** : à vérifier
- **Faits confirmés** :
  - la règle existante des 6 h entre cycles (au plus 4 cycles sur 24 h) s'applique avant celle des 2 h quand un nouveau
    cycle est nécessaire, par exemple après un STOP ou un redémarrage, qui ferment le cycle ;
  - sans historique de durée, le moteur limite un cycle neuf à **une** vidéo, et ce plafond ne remonte plus pendant le cycle.
  - le palier par défaut vaut 1 (`tier.n=1`), donc un cycle = une tentative au plus, échouée ou réussie.
    Le palier ne peut monter (5, puis 20) qu'avec une preuve et une confirmation (`authorize_fixture_tier`).
- **Conséquence** : avec la configuration par défaut, le débit est d'au plus 4 tentatives par 24 h, espacées d'au moins
  6 h. La règle des 2 h ne devient active que si le palier est relevé, ou pour une reprise après PAUSE (VA-007).
  Elle reste un garde-fou supplémentaire, jamais un relâchement.
- **Preuves** : C:\dev\viral-agent-eco-20261120\PREUVES\tests\test_mode_eco-premier-passage.txt (6 FAIL expliqués) ; test_mode_eco.py (`Base.tier`).

## VA-009 (nouveau) — Chemins synthétiques hors cadence
- **Date** : 2026-11-20 · **Gravité** : faible (simulation) / à traiter avant intégration · **Statut** : ouvert
- **Faits** : `Engine.run_one` et `Engine.run_cycle` (simulations sans admission) ne passent pas par `consume_once`,
  donc pas par la cadence. Le panneau et la route réelle (`_run_one` réel) y passent.
  `run_cycle` peut enchaîner des vidéos fictives sans attendre 2 h.
- **Recommandation** : avant toute intégration, rendre `run_cycle` inaccessible en mode économique ou le soumettre à la cadence.
- **Risque associé** : `h264-check` instancie un écrivain H.264 réel à zéro image si l'encodeur est restauré.

## VA-010 (nouveau) — Texte officiel de l'AI Act non consulté
- **Date** : 2026-11-20 · **Gravité** : faible · **Statut** : ouvert
- **Faits** : EUR-Lex a répondu sans contenu ; l'article 50 a été lu sur un miroir non officiel ; les dates viennent de la page de la Commission.
- **Preuves** : docs/ETUDE-YOUTUBE.md, section 3.5 (points « À VÉRIFIER »).
