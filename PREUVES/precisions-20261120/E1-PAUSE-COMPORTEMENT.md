# E1 — Ce que devient une vidéo en PAUSE pendant l'intervalle de 2 h

Comportement **réel** du code de la copie isolée au 20/11/2026, établi par lecture (`pilot.py` `pause()`,
`adaptive.py` `reserve()`, `close_cycle_in_db()`, `new_cycle_in_db()`, `rest_state.interrupt_all()`) **et** par
exécution : `test_e1_pause.py`, 5/5 (`C:\dev\viral-agent-eco-20261120\PREUVES\tests\test_e1_pause-observation.txt`).
Aucun comportement n'a été modifié.

## Pendant la pause
| Élément | État pendant l'intervalle |
|---|---|
| Ligne `video` | `RETRY`, `done` vide : **en attente**, ni terminée ni échouée |
| Tentative (`render_attempt`) | `INTERRUPTED` (motif « pause manuelle » ou ressources) ; elle ne sera jamais reprise |
| Élément de la file éco | remis en **tête de file** (`QUEUED`), ordre conservé |
| Panneau | « En pause » ; DÉMARRER refusé avec le message de cadence (2 h) |
| Relance automatique | **aucune**, même après plusieurs heures ou une fois les ressources stables (p1, p5) |
| Pause ressources | après 1,25 Gio stables pendant 60 s et 120 s écoulées depuis la pause, la phase passe à `REPRISE`, mais rien ne démarre seul (p5) |

## Après l'intervalle : quatre issues possibles
| Situation | Résultat réel | Test |
|---|---|---|
| Nouvelle confirmation après 2 h, **dans la fenêtre de 6 h du cycle** | La **même** vidéo est reprise (même ligne `video`), avec une nouvelle tentative ; la simulation repart de 0 % | p1, p5 |
| Confirmation après la **fin de la fenêtre de 6 h** du cycle | Le cycle est fermé ; l'ancienne vidéo passe à `DEFERRED` et n'est **jamais** reprise ; une **nouvelle** vidéo est créée dans un nouveau cycle ; l'élément de file est lié à cette nouvelle vidéo | p2 |
| STOP GLOBAL pendant l'intervalle | La vidéo passe à `INTERRUPTED` (définitif), le cycle est fermé, l'élément de file revient en `QUEUED` ; après réarmement, une nouvelle vidéo est créée | p3 |
| Redémarrage du programme pendant l'intervalle | Identique au STOP : `INTERRUPTED`, démarrage en STOP verrouillé | p4 |

En résumé : la vidéo est **en attente** tant que son cycle reste ouvert ; elle est **abandonnée de fait**
(`DEFERRED` ou `INTERRUPTED`) si le cycle se ferme. Dans ce dernier cas, la **demande** de production (l'élément de
file) n'est pas perdue : elle est refaite sous la forme d'une nouvelle vidéo, après une nouvelle confirmation.

## Ambiguïtés signalées (aucun changement fait)
1. **Le nom `DEFERRED` est trompeur** : il évoque un report, mais aucun code ne reprend jamais une vidéo `DEFERRED`.
   Dans les faits, c'est un abandon. Ces lignes ne sont ni comptées comme échecs, ni affichées dans le panneau.
2. **Même vidéo ou nouvelle vidéo selon l'heure** : l'issue dépend seulement du temps restant dans la fenêtre de 6 h
   du cycle, au moment de la pause. Une pause qui dure 2 h peut donc reprendre la même vidéo, ou en créer une nouvelle.
3. **Double identité** : la ligne `video` (moteur) peut être abandonnée alors que l'élément de file éco (demande)
   continue sous une autre ligne `video`. Il faut décider laquelle fait foi pour le suivi et les rapports.
4. **Reprise depuis zéro** : la simulation repart de 0 %. Pour un futur rendu réel, chaque tentative a son propre
   dossier, donc une reprise réencoderait tout. Le sort d'une sortie partielle de la tentative interrompue n'est pas
   défini dans cette copie.
5. **Ressources stables mais pas de démarrage** : la phase `REPRISE` signale que les ressources sont revenues, alors
   que la cadence refuse encore. Le contrôleur Python note alors « Ressources stabilisées. Confirmez un nouveau
   démarrage. », mais l'état transmis indique `can_start=false` avec le motif de cadence. D'après le code de
   `Pilotage.cs` (non exécuté ici), l'interface grise DÉMARRER et remplace ce texte par le motif de cadence : le
   risque est donc limité au journal et au texte interne du contrôleur. À harmoniser lors d'une future intégration.

Ces points demandent une décision de Billel. Rien n'a été modifié.
