# VA-009 — Complément du 20/11/2026 : résultat 12/12 avec un travailleur fictif

| Champ | Valeur |
|---|---|
| Identifiant | VA-009 (complément daté) |
| Date | 2026-11-20 |
| Projet | VIRAL AGENT (copie isolée) |
| Statut | Résolu dans la copie isolée, non intégré ; résultat désormais établi sans aucun composant restauré |

## Contexte
La fiche VA-009 initiale indiquait test_va009 11/11, obtenu avec le vrai `synthetic_worker.py`, copié depuis la
sauvegarde. Billel a demandé que `run_one` et `run_cycle` soient testés **sans restaurer aucun composant**, avec un
remplaçant fictif utilisé uniquement dans les tests.

## Faits confirmés
- test_va009.py (SHA-256 4a4d8cab381ebee74f8c7eaca66b0ed61ad489a819766bf159ac66417550fc9c) remplace
  `adaptive.FixtureTree` par `FakeTree`, un faux en mémoire défini dans le test, et bloque `worker_tree.create`
  (création de processus Windows) par un garde-fou.
- Résultat : **12/12** (11 scénarios + v00, qui prouve qu'aucun processus réel ne peut être créé).
  Preuve : PREUVES\precisions-20261120\tests\01-VA009-faux-travailleur.txt (e9bea855…).
- Sous un hook d'audit Python : **0** ouverture de synthetic_worker.py, fixture_decoder_worker.py,
  encode-block-puzzle.py ou MANIFESTE.json, et **0** création de processus.
  Preuve : PREUVES\precisions-20261120\tests\audit_independance.txt (c46fc668…).
- Contrôle positif du hook (il détecte bien une ouverture et un `subprocess`) :
  PREUVES\precisions-20261120\tests\audit_controle_positif.txt (9f976e26…).
- Limite : le hook ne voit pas l'appel direct `CreateProcessW` par ctypes ; ce chemin est couvert par le garde-fou v00.
- Mutation (contrôle central neutralisé en mémoire) : détectée par 6 tests sur 6.
  Preuve : PREUVES\precisions-20261120\tests\03-mutation-VA009.txt (d5574c14…).

## Hypothèses
Aucune.

## Statut
Résolu dans la copie isolée ; non intégré au projet original. Les simulations ne valident pas l'encodage réel.
