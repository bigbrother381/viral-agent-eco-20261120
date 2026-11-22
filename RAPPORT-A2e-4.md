# RAPPORT A2e-4 — mini-mission « zéro attente »

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code — décideur : Billel.
Preuves : `PREUVES\a2e-4-20261121\` (avant, diffs, tests, état, scripts).

**Résumé.**
- Point 1 (cadence) appliqué : 0 h entre cycles, 12 cycles par jour.
- Point 2 non appliqué, sur décision de Billel : la réutilisation est impossible sans affaiblir le STOP.
- Point 3 appliqué au tableau de bord seul, sur décision de Billel.
- Ajout décidé par Billel en cours de mission : une pause fixe de 6 h après 20 échecs techniques (END_CYCLE).
- test_a2e4 : 19/19. Mutations : 11/11 détectées. Régression complète : **325/325** (19 suites, une à la fois).
- AUCUN rendu réel, AUCUNE publication, AUCUN réseau. Aucun accès au PIN, au code de secours, à `config\`, au contenu
  du journal réel, à `%LOCALAPPDATA%\ViralAgent` ni au journal d'événements.
- Dossier `d894548…` intact. `real_render_enabled` = false. Aucun commit ni push.
- Contre-audit de Terminator requise avant le prochain rendu réel.

## 1. Décisions de Billel prises pendant la mission (3 questions posées)
1. **Point 2 → « Ne pas réutiliser ».** Un cycle n'est utilisable que dans son époque (`adaptive._window` :
   `row["closed"]` ou `row["epoch"]!=epoch` → refus). Chaque ouverture du moteur fait un STOP de démarrage (époque +1,
   `interrupt_all` qui ferme tous les cycles), et chaque réarmement par PIN fait aussi époque +1. render_once réarme
   avant de créer le cycle. Un cycle d'un essai précédent n'est donc jamais réutilisable selon les règles existantes.
   Le rendre réutilisable obligerait à le rattacher à la nouvelle époque : ce serait affaiblir le STOP. render_once.py
   n'est **pas modifié** (`engine.new_cycle()` conservé).
2. **Point 3 → « Tableau de bord seul ».** render_once exige `real_render_enabled = true` au départ (preflight). Le
   remettre à false au démarrage de render_once.main() rendrait render_once inutilisable. render_once garde son
   comportement : exige true au départ, remet false à la fin dans tous les cas.
3. **20 échecs techniques → « Pause de 6 h après 20 échecs ».** La régression a montré que, après une décision END_CYCLE
   (production_failures, 20 échecs techniques sur 24 h glissantes), seule la règle des 6 h empêchait un nouveau cycle
   immédiat (test_failures test_04). Une pause FIXE de 6 h est donc ajoutée après END_CYCLE. Elle est indépendante de
   policy.json. Les essais normaux restent sans attente.

## 2. Fichiers : diff résumé et SHA-256 avant → après
| Fichier | Changement | SHA avant | SHA après |
|---|---|---|---|
| adaptive.py | validateur `hours_between_cycles` 0..24 (au lieu de 6..24), `cycles_per_day` 1..12 (au lieu de 1..4) ; `new_cycle_in_db` : pause fixe `SIX_HOURS` après la dernière décision END_CYCLE (lecture seule de `production_failure`) | caba81767938e2516417a80f7b0b1183e7bca65f7df9acb5372c179d4d88ca09 | dc85914bd88358de6188bb17cd21a7e8a356beefc0dc06db467634ccf4a6a949 |
| policy.json | `hours_between_cycles` 6 → 0 ; `cycles_per_day` 4 → 12 ; rien d'autre | d075cc8b9b4b3c73586afdc522e51383ba4c5939ea006641b81175c517ca68cd | a1e3fe3e31245c00b7876efa8bf8d3bdc155ebfed4aca95c6a4cd1b1ad39ebb3 |
| tableau_de_bord.py | `reset_flag_at_startup(engine)` (utilise `recovery._flags_false`) ; `open_and_reset(factory)` (verrou pris → rien n'est touché) ; `main()` l'utilise et affiche dans MESSAGES « indicateur remis à false au démarrage » | df07bb96a7bb47118356326058f58fb2f6f9d0bc61224a11055de9c6774f9c92 | a5680feca5cb85ba7226ba5e2e9fb893b29e410df355fbf853744c03c2a8fadf |
| test_va009.py | v07 : l'assertion « règle des 6 h entre cycles » (ancienne valeur) devient « nouveau cycle accepté » | 020e00d3b131b0dd431e448a71a7589c823c727849184be5d39ffc2ed5e22b9c | 9638b1f0846243f4aefcf288530c966adfdc844d34df44c2aa9f22697fe1fb89 |
| test_a2e4.py | créé (19 tests) | — | bdb50382383b20aeb42a1152a436c74aaa7787d8c20419775a677cbd93142487 |
| render_once.py | **inchangé** (décision 2) | b9ed820f… | b9ed820f… |

Inchangés : `stages == [1,5,20]`, `cycle_max` 20, `day_max` 80, `min_start_interval_seconds` 300, toute la
politique de ressources A2e-3. Cela est vérifié par le test v03 (toutes les autres valeurs de policy.json sont
identiques à l'avant). test_failures.py n'a pas été modifié : il passe grâce à la pause END_CYCLE. Comparaison des
empreintes de la racine : seuls les 5 fichiers ci-dessus diffèrent. Diffs complets : `diffs\`. Copies « avant » :
`avant\`.

**Défaut de ma part, corrigé avant la régression.** Ma première modification de `adaptive.py:54` plaçait un commentaire
`#` au milieu de la ligne. Il masquait les vérifications de `queue_limit` et de `max_storage_bytes`. Aucun test ne
l'a détecté. Je l'ai vu en relisant. C'est corrigé : le diff ne touche plus que les deux bornes. Un test (v02) vérifie
maintenant `queue_limit` 0/101, `max_storage_bytes` 0/10¹⁰+1, `ram_floor` et `cpu_limit`.

## 3. Cycle de 04:04 : comment il sera traité au prochain lancement réel
Ce traitement est déduit du code. Le journal réel n'a été ni lu ni haché (sauf son SHA final). Les valeurs ne sont
donc pas vérifiées sur les vraies données.
- 04:04 : render_once a créé le cycle C1 (époque E, cap = min(cycle_max, palier 1) = 1). Le rendu a été arrêté
  (ResourcePause). La vidéo n'est pas terminée (`done` NULL).
- Toute ouverture suivante du moteur (09:52 inclus) fait `rest.interrupt_all("controller startup")`. C1 est donc fermé
  (`closed=1`) et la tentative est marquée INTERRUPTED. Aucun RETRY réutilisable.
- 09:52 : refus « cycle cadence ». 5 h 48 après 04:04, donc moins de 6 h. La transaction a été annulée : aucun cycle
  créé à 09:52.
- **Prochain lancement** (après installation de cette version dans l'environnement de Billel) :
  - C1 compte toujours dans les cycles des 24 dernières heures, jusqu'à 04:04 le 22/11. Cela fait 1 cycle sur 12 :
    il reste 11 cycles possibles.
  - Aucun écart horaire n'est exigé.
  - C1 ne compte **pas** dans `day_max`, qui ne compte que les vidéos terminées.
  - Aucune décision END_CYCLE ne le concerne : un seul échec, alors qu'il en faut 20.
  - Le délai de 300 s depuis le dernier démarrage admis (04:04) est largement dépassé.
  - Résultat : le prochain essai crée un nouveau cycle C2 (cap 1) **sans attente**.
  - Aucun quota contourné, aucun palier réinitialisé, aucun cycle passé modifié.
- Tests de ce scénario sur un journal de TEST : r02 (cycle interrompu fermé par le STOP, tentative INTERRUPTED,
  compté dans les 12/jour, pas dans `day_max`) ; h01 (deux essais complets à 5 min d'écart, via render_once.run :
  acceptés, plus de « cycle cadence »).

## 4. Tests (simulés : dossiers temporaires, faux PIN de test, aucun rendu réel)
`test_a2e4.py` : **19/19 OK**.
- Les essais 1 à 4 ont échoué sur des attentes de test erronées. (1) Après un STOP, la tentative est INTERRUPTED,
  pas DEFERRED. (2) Le délai de 300 s est contrôlé dans le vrai render_h264, qui est simulé ici. Ce cas est couvert
  par v02/v03 et par test_va009 / test_mode_eco. (3) Un saut de ligne manquant avait absorbé r03.
- Sorties brutes : `tests\essai-1…5`, `tests\apres-pause-*`.

Ce qui est couvert :
- **Cadence.**
  - c01 : deux cycles enchaînés sans attente.
  - c02 : 12 cycles acceptés, le 13ᵉ refusé, nouveau cycle accepté après 24 h.
  - c03 : le contrôle d'écart existe toujours si on le règle.
  - c04 : cap inchangé.
- **Validateur.**
  - v01 : `hours_between_cycles` -1, 25 et 1,5 refusés ; 0 et 24 acceptés. `cycles_per_day` 0 et 13 refusés ;
    1 et 12 acceptés.
  - v02 : stages ≠ [1,5,20], cycle_max 21, day_max 81, délai 299, queue_limit, max_storage, ram_floor et cpu_limit
    refusés.
  - v03 : le reste de policy.json est inchangé.
- **Réutilisation.**
  - r01 : un cycle d'une époque précédente est refusé (fermé par le STOP **et** d'une autre époque).
  - r02 : traitement du cas de 04:04.
  - r03 : render_once est inchangé.
  - r04 : l'époque seule suffit à refuser un ancien cycle rouvert artificiellement.
  - Aucun dépassement de stage, cycle_max ou day_max : aucune de ces règles n'est modifiée (c04, v02).
- **Pause END_CYCLE.**
  - e01 : 20 échecs entraînent un refus pendant 6 h moins 1 s, puis acceptation à 6 h.
  - e02 : 19 échecs, aucune pause.
  - e03 : la pause n'est pas réglable par policy.json.
- **Indicateur.**
  - i01 : true et verrou libre → false.
  - i02 : true et verrou pris → fichier inchangé octet pour octet.
  - i03 : false → rien n'est écrit.
  - i04 : main() utilise open_and_reset et affiche le message.
- **Bout en bout.** h01 : deux essais à 5 min d'écart.

**Mutations : 11/11 détectées** (`tests\mutations-a2e4.txt`) :
- bornes 6..24 remises ;
- bornes 1..4 remises ;
- plafond `cycles_per_day` supprimé ;
- stages non vérifiés ;
- époque ignorée ;
- fermeture **et** époque ignorées ;
- le STOP ne ferme plus les cycles ;
- pause END_CYCLE supprimée ;
- pause END_CYCLE rendue réglable ;
- remise à false supprimée ;
- remise à false même si déjà false.

Un premier passage avait donné « époque ignorée » NON détectée. La fermeture par le STOP protège déjà ce cas.
r04 a été ajouté pour tester l'époque seule. Ce résultat brut est conservé dans `tests\mutations-a2e4-essai1.txt`.

**Régression complète, une suite à la fois.**
- 1ʳᵉ campagne : 323 tests, 2 échecs (test_failures test_04, test_va009 v07), tous deux liés à l'ancienne règle des
  6 h. Décision 3 de Billel, puis correction.
- **2ᵉ campagne : 325/325, 0 échec, 0 ignoré** (19 suites, test_25 inclus). Fichiers : `tests\regression-complete-2\RESUME.txt`
  (eb80065f…) et `tests\regression-complete\` (1ʳᵉ campagne, conservée).

## 5. Données réelles, MP4, indicateur
- **Journal console-locale** : SHA `08052845531dbeea0b69463d4887f3ecc38301d75f5f8a76d7dddc4384fa1d96`. Il a changé
  depuis la fin de la partie B (`a7f4c20c…`) à cause de l'essai réel de Billel à 09:52. Dernière écriture :
  **09:53:33**, avant le début de cette mission (copies « avant » créées à 10:17:58). Il n'a donc pas été modifié
  pendant la mission. Limite : je n'avais pas pris son SHA en phase 0 ; la preuve repose sur sa date de modification.
- approved-frames : 16 fichiers (`90b75141…`), MANIFESTE `3ac1d901…`, `config\` (1 élément, 01:44:22),
  `%LOCALAPPDATA%\ViralAgent` (2 éléments, 01:44:22) : identiques.
- **Dossier d894548… intact** : SHA, tailles et dates identiques avant et après.
- **real_render_enabled = false** (`eco_config.json`, dernière écriture 09:53:32, avant la mission).
- MP4 : 22 nouveaux, tous des fichiers de test synthétiques (11 par régression complète), 0 retiré. Aucun trial.mp4 ni
  encoding-*.mp4 nouveau. Seul MP4 de console-locale : celui du dossier de preuve.
- Aucune commande takeown ou icacls, aucun changement de permissions. Rien d'écrit hors de la copie.

## 6. Risques résiduels et points pour Terminator
1. Volume : jusqu'à 12 cycles par jour, sans écart horaire. Les freins restants sont le délai de 300 s entre deux
   démarrages, `day_max` 80, `cycle_max` 20, le palier (cap 1), la pause de 6 h après 20 échecs techniques et le
   STOP global à 30 échecs ou à toute erreur de sécurité.
2. Un essai interrompu consomme un des 12 cycles du jour (pas de réutilisation, décision 2).
3. La remise à false au démarrage ne concerne que le tableau de bord. Si le processus est tué pendant un rendu,
   l'indicateur reste true jusqu'au prochain lancement du tableau de bord (render_once ne le remet pas à false au
   démarrage, décision de Billel).
4. `C:\dev\CLAUDE.md` et `REGLES-VIRAL-AGENT.md` ne décrivent pas encore la nouvelle cadence (hors fichiers autorisés).
5. Les déductions sur le cycle de 04:04 viennent du code ; elles ne sont pas vérifiées sur le journal réel (interdit).

## 7. Empreinte
SHA-256 de ce rapport : dans le message de fin (un fichier ne peut pas contenir sa propre empreinte).

STOP. Contre-audit de Terminator avant le prochain rendu réel de Billel.
