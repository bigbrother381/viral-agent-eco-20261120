# Fiches compatibles DARKMATTER — mission VA-009 (20/11/2026)

À transmettre à DARKMATTER sur décision de Billel. Rien n'a été écrit dans C:\dev\darkmatter.
Gravité = évaluation de Claude Code. Les preuves sont relatives à C:\dev\viral-agent-eco-20261120\PREUVES\va009-20261120.

## VA-009 (mise à jour) — Chemins run_one / run_cycle hors cadence
- **Date** : 2026-11-20 · **Projet** : VIRAL AGENT · **Gravité** : moyenne · **Statut** : **résolu dans la copie isolée**, non intégré
- **Cause confirmée** : `Engine._run_one` (appelé par `run_one` et `run_cycle`) réservait la tâche et créait la tentative
  sans passer par `consume_once`, donc sans le contrôle de cadence.
- **Preuve du contournement avant correction** : `run_cycle` a enchaîné 5 vidéos (puis 5 échecs) en un seul appel, et
  aucune admission n'était enregistrée. 6 tests sur 10 échouaient
  (C:\dev\viral-agent-eco-20261120\PREUVES\tests\test_va009-AVANT-correction-preuve-contournement.txt).
- **Correction** : le contrôle central `Engine.cadence_admit` (STOP, horloge de confiance, cadence, enregistrement) est
  appelé dans la transaction d'admission de `_run_one`, avant `reserve()`, pour toute tentative non réelle.
  La route réelle passait déjà par `consume_once`.
- **Tests** : test_va009 11/11 ; mutation (contrôle central neutralisé) détectée par 6 tests sur 6.

## VA-011 (nouveau) — Incohérence d'horloge ou de cadence « effacée » par le temps
- **Date** : 2026-11-20 · **Gravité** : moyenne · **Statut** : **résolu dans la copie isolée**, non intégré
- **Symptômes** : après un horodatage de cadence incohérent (dans le futur), puis STOP et réarmement, il suffisait
  d'attendre que l'horloge dépasse la valeur fautive pour que les démarrages reprennent, **sans aucune vérification**.
- **Cause confirmée** : la détection levait un incident (STOP) mais ne laissait aucune trace durable de l'anomalie.
- **Correction** : une table `cadence_fault`, écrite par `lock_incident`, garde l'anomalie (horloge qui recule ou
  horodatage incohérent). Tant qu'elle n'est pas levée, toute admission est refusée (« awaiting verification »).
  Seule `Engine.verify_cadence(jeton)` la lève : confirmation du propriétaire, uniquement pendant un STOP. Elle relance
  l'intervalle de 2 h à partir de la vérification.
- **Tests** : v08, v09 et v11 (refus maintenu malgré le temps, le réarmement et le redémarrage ; vérification refusée
  hors STOP ; intervalle relancé).
- **Limite** : en simulation, le jeton est un jeton de test (`owner-fixture`). Le vrai authentificateur n'est pas enrôlé.

## VA-003 (récurrent) — RAM insuffisante
- **Date** : 2026-11-20, 13:37 · **Gravité** : élevée pour un rendu réel · **Statut** : ouvert, blocage constaté
- **Faits** : métrique du banc (GlobalMemoryStatusEx), 13 lectures sur 60 s : 473 / 522 / 555 Mio (min / moy / max)
  disponibles sur 4 007 Mio ; seuil 1 024 Mio ; il manque au moins 551 Mio. WMI FreePhysicalMemory : 561 Mio.
- **Constat** : le plus gros consommateur est l'application Claude (11 processus, environ 1 089 Mio de mémoire de
  travail), avant svchost (661 Mio cumulés) et Microsoft Defender (297 Mio). Le PC n'est donc pas « au repos » pendant la mesure.
- **Hypothèse** : sans l'application Claude ouverte, la mémoire disponible pourrait approcher ou dépasser le seuil.
  Non vérifié : aucune application n'a été fermée.
- **Preuves** : ram/MESURE-RAM.json ; ram/PROCESSUS-RAM.txt.

## VA-006 (récurrent) — test_25 non exécuté
- **Statut** : ouvert. Non autorisé à cette étape (décision 5). NON EXÉCUTÉ — encodeur H.264 réel absent.

## VA-012 (nouveau) — Diagnostic inspect_h264 hors contrôle central
- **Date** : 2026-11-20 · **Gravité** : faible aujourd'hui (encodeur absent) · **Statut** : ouvert
- **Faits** : `Engine.inspect_h264` (mode `h264-check`) lance un processus de diagnostic de l'encodeur sous le STOP et le
  verrou d'exclusivité, mais sans cadence ni contrôle RAM côté superviseur. Il ne crée ni vidéo ni tentative de rendu.
  Avec l'encodeur absent, le lancement échoue.
- **Recommandation** : le soumettre au contrôle central avant toute restauration de l'encodeur.
