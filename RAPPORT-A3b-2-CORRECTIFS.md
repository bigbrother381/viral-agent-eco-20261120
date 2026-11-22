# RAPPORT A3b-2-CORRECTIFS + RANGEMENTS

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code.
Référence : `RAPPORT-A3b-2.md` (ac53f2a6…). Preuves : `PREUVES\a3b-2-correctifs-20261121\`.

**Résumé.**
- Les 3 correctifs sont faits et testés :
  - **C1** : le STOP réussit toujours, même si le studio est en panne ;
  - **C2** : une panne du studio ne bloque pas le démarrage du quiz ;
  - **C3** : le journal est copié et vérifié avant d'installer le studio.
- Résultats :
  - tests correctifs : **12/12** ;
  - mutations : **10/10**, avec un témoin à 7/7 ;
  - régression complète : **386/386** (22 suites, une à la fois) ;
  - `studio\verifier.cmd` : **TOUT EST VERT**.
- Rangements : R1 était déjà fait ; R2 donne **26/26** ; R3 est fait (voir §6).
- `real_render_enabled` = false. Journal réel non ouvert. Aucun commit ni push.

## 0. Phase 0
- Les 6 empreintes correspondent au rapport A3b-2 :
  - `real_auth.py` 4d209e0c ;
  - `adaptive.py` 67bd26dd ;
  - `rest_state.py` d5f878e4 ;
  - `test_a3b2.py` eee4a2ef ;
  - `anchors.py` 4bc9d9d3 ;
  - `studio\formats.py` 810df374.
- Seul changement depuis A3b-2 : l'ajout de `RAPPORT-A3b-2.md`.
- `real_render_enabled` = false.

## 1. Défauts et corrections exactes
**C1 — le STOP ne dépend jamais du studio.**
- **Défaut** : `revoke_lots` s'exécutait dans la transaction du STOP. Une erreur annulait tout le STOP.
- **Correction** : `rest_state.interrupt_all` appelle `real_auth.revoke_lots_isolated`. La révocation se fait dans un
  **SAVEPOINT** :
  - en cas d'erreur, `ROLLBACK TO` n'annule que la révocation, et le STOP est validé ;
  - le défaut est ensuite enregistré (`studio_fault`) dans un second SAVEPOINT ;
  - si cet enregistrement échoue aussi, un **drapeau en mémoire** bloque le studio jusqu'au prochain démarrage
    réussi.
- **2e barrière, vérifiée par test** : tout STOP fait époque +1, et `consume_lot_place` refuse « another STOP epoch ».
  Un lot non révoqué reste donc inutilisable.
- **Limite du SAVEPOINT** : il isole les erreurs ordinaires (erreur Python, contrainte, requête invalide). Une panne
  fatale de SQLite (disque plein, erreur d'entrée-sortie) peut annuler toute la transaction. Mais le STOP lui-même ne
  pourrait alors pas être écrit non plus : ce n'est pas un défaut propre au studio. Le verrou STOP en mémoire
  (`latched`) reste posé dans ce cas.

**C2 — une panne du studio ne bloque pas le démarrage.**
- `adaptive.py` : **seul** `real_auth.studio_startup` est entouré d'un `try`. En cas d'erreur,
  `studio_startup_failed` enregistre le défaut au journal, sinon en mémoire.
- `anchor_check.startup` reste **au-dessus**, hors isolation : un défaut des ancres partagées bloque toujours tout
  le moteur (vérifié par test).
- L'installation du studio (`studio_install`) est aussi confinée à un SAVEPOINT (`studio_install_isolated`).
- `_studio_ready` refuse si un drapeau en mémoire existe ou si le studio n'est pas installé.
- **Message au tableau de bord** : la ligne « Sécurité » (`security_summary`) affiche « STUDIO BLOQUÉ : <raison> (le
  quiz n'est pas affecté) ». Le tableau de bord n'a pas été modifié : il affiche déjà ce texte.

**C3 — sauvegarde automatique avant l'installation du studio.**
- `adaptive.py` appelle `real_auth.studio_backup(self, initialize)` **avant** toute transaction de création.
- Si le journal **existe** et que `kit_approval` est absente :
  1. copie par l'API de sauvegarde SQLite (`Connection.backup`) vers
     `<essai>\sauvegardes\simulation-avant-studio-AAAAMMJJ-HHMMSS.sqlite` ;
  2. vérification : `PRAGMA integrity_check` = « ok », même liste de tables, même nombre de lignes pour chacune.
- Si la copie échoue ou n'est pas vérifiée : **aucune table du studio créée**, studio bloqué, moteur démarré.
- Un journal neuf (`initialize=True`) n'est pas copié, et un studio déjà installé non plus : pas de nouvelle copie.
- La copie n'est jamais supprimée.

## 2. Fichiers modifiés — SHA-256 avant → après
| Fichier | Avant | Après |
|---|---|---|
| real_auth.py | 4d209e0c7d3ade9347389427a5795b92a21e9edef5a935e1e638e03556e03cf1 | 33dab890700e7af29a110b7647764f1be2369ec3c555f1214b43c05281c17e80 |
| rest_state.py | d5f878e4a7061f5769f094cc9ce47f97e106297bd514c2b0f11edd4dd2c60856 | 490f043149e45645d5faf5a566afd3799960112ab9c23ae8a7f936f2d4443e5a |
| adaptive.py | 67bd26dd35736f854efec09574c0f7a122e6767e33c0fdaf77e51af45f885939 | 458f24ce3cea75bd4ff8c75a522ea7841deae23df29ebae4ac08030ab9f361a3 |
| test_a3b2_correctifs.py (nouveau) | — | ff3377279f5440140274b7042c11509dfc8b5753af5aca03945d9b152c1156ca |
| studio\mutations_a3b1.py (R2) | 2dd878796148692e974dcd8f70cf4a0cfc00d0447a2a7e1be751144a95bd8519 | c443ebad4eaeb907b7c9bda5c69d5e76f9af951cd0af19b197eb84a24bf9261a |
| REGLES-VIRAL-AGENT.md (R3) | 6c9198b96ddfc104178de80df5fd5fbf587a2a63cb4928680011d61dd7807eea | bbd85a4e21cbad028582bb0de0be93f70555acfd92304c4722ac73f12b70f189 |

- La comparaison de tous les fichiers (hors `essais\`, `config\` et dossiers de preuves) montre **seulement ces 6
  fichiers** modifiés, plus `RAPPORT-A3b-2.md` déjà présent.
- **Inchangés** : `anchors.py`, `studio\formats.py`, `studio\test_a3b1.py`, `atelier\`, tableau de bord,
  `policy.json`, `eco_config.json`.
- Modifications appliquées par `appliquer_correctifs.py` (remplacements exacts et comptés), copies « avant » dans
  `avant\`.

## 3. Tests, mutations, régression
- **`test_a3b2_correctifs.py` : 12/12.**
  - C1 :
    - panne SQLite pendant la révocation : STOP réussi, cycle fermé, défaut enregistré, consommation refusée, et
      refus « époque » vérifié seul ;
    - échec de l'enregistrement du défaut : drapeau en mémoire, studio bloqué, message « STUDIO BLOQUÉ » ;
    - aucune réutilisation du lot après redémarrage.
  - C2 :
    - démarrage normal ;
    - `studio_startup` en panne : quiz démarré (réarmement et cycle), studio bloqué, message affiché ;
    - **défaut d'ancre partagée : moteur bloqué** (statut « divergence », réarmement refusé) ;
    - installation en panne isolée ;
    - reprise après interruption.
  - C3 :
    - copie créée, vérifiée, faite **avant** l'installation ;
    - échec de copie et copie non vérifiée : studio non installé, quiz démarré ;
    - 2e et 3e démarrages : pas de nouvelle copie ;
    - journal neuf : pas de copie.
- **Mutations : 10/10 détectées**, après un témoin non muté à 7/7 :
  - C1 : révocation non isolée, défaut non enregistré, drapeau en mémoire absent ;
  - C2 : démarrage non isolé, drapeau en mémoire ignoré, installation non isolée ;
  - C3 : sauvegarde absente, installation malgré l'échec, copie non vérifiée, nouvelle copie à chaque démarrage.
- **Régression, une suite à la fois : 386/386**, 22 suites, 0 échec, 0 ignoré (`regression-complete\RESUME.txt`).
  - `test_a3b2` : 26/26, inchangé.
- **`studio\verifier.cmd`** : 45/45, mutations 21/21, « TOUT EST VERT » ; après R2 : 45/45, **26/26**, « TOUT EST
  VERT ».

## 4. Risques résiduels
- 🔴 **Prochain lancement réel** : le moteur créera la copie de sauvegarde, puis les tables du studio, dans
  `essais\console-locale\`. C'est voulu, et c'est l'objet de C3 ; Billel doit le savoir avant de lancer.
- 🟡 **Panne fatale de SQLite** pendant un STOP : non isolable par un SAVEPOINT (§1). Elle concerne le moteur
  entier, pas seulement le studio.
- 🟡 **Le drapeau en mémoire** disparaît au redémarrage. C'est voulu (« jusqu'au prochain démarrage réussi ») : au
  démarrage, la révocation et les contrôles sont refaits.
- 🟡 **La copie de sauvegarde** occupe de la place (taille du journal) et n'est jamais supprimée automatiquement.
- 🟡 Les risques du rapport A3b-2 restent valables : détection et non prévention ; contrôle « anchors » fait juste
  avant la transaction ancrée ; lots révoqués à chaque démarrage ; « produit » inaccessible.

## 5. Au prochain lancement réel (`ViralAgent.pyw`, par Billel)
1. Le moteur voit que le journal existe sans studio. Il copie `simulation.sqlite` vers
   `essais\console-locale\sauvegardes\simulation-avant-studio-AAAAMMJJ-HHMMSS.sqlite` et vérifie la copie
   (intégrité, nombre de lignes).
2. Seulement si la copie est bonne : création des 9 tables et 16 déclencheurs du studio, vides.
3. Au tableau de bord, la ligne « Sécurité » est **inchangée** si tout va bien. Si la copie ou le studio échoue, elle
   ajoute « STUDIO BLOQUÉ : … (le quiz n'est pas affecté) ». Le quiz démarre normalement.
4. Aux démarrages suivants : pas de nouvelle copie.

## 6. Rangements
- **R1** : déjà fait lors de la demande précédente de Billel. `studio\archive-claude-code-v1\` contient
  `construire_exemples.py`, `exemples\episode-1/2/3.json` et `preuves\` (37 fichiers, empreintes identiques).
  Rien n'a été redéplacé. `verifier.cmd` est vert, et `formats.py` est toujours `810df374…`.
- **R2** : 5 mutations ajoutées dans `studio\mutations_a3b1.py`. `formats.py` et `test_a3b1.py` n'ont pas été
  modifiés. Les 5 sont **toutes détectées** :
  - filtre URL/@/téléphone supprimé ;
  - validité de 12 h ignorée ;
  - lot de plus de 40 accepté ;
  - signature dépendante des noms ;
  - règle de plus de 3 bulles en 5 s supprimée.
  Total 26/26, témoin OK (`studio-verifier-R2.txt`).
- **R3** : aucun des deux documents ne contenait l'ancienne règle des 6 h entre cycles.
  - `REGLES-VIRAL-AGENT.md` : la règle actuelle est **ajoutée** dans « Mode économique » : 0 h entre cycles, 12 par
    jour, 300 s entre deux démarrages, pause fixe de 6 h après 20 échecs techniques.
  - Le `CLAUDE.md` de la copie ne décrit pas la cadence (il renvoie à `REGLES-VIRAL-AGENT.md`). Il est **laissé
    inchangé** pour éviter un doublon.
  - `C:\dev\CLAUDE.md` n'a pas été touché.

## 7. À faire vérifier indépendamment par Terminator
1. Que le SAVEPOINT de `revoke_lots_isolated` ne puisse jamais annuler le STOP (§1, limite du SAVEPOINT).
2. Que l'isolation de C2 ne couvre **que** `studio_startup` et `studio_install`, et jamais `anchor_check.startup`
   (lire `adaptive.py`, ouverture du moteur).
3. Que `studio_backup` s'exécute bien **avant** toute création, et que la vérification (intégrité et nombre de
   lignes) suffit.
4. Le choix de R3 (ajout dans `REGLES-VIRAL-AGENT.md`, `CLAUDE.md` de la copie inchangé).
5. Le texte « STUDIO BLOQUÉ » au tableau de bord.

## 8. Intégrité
- `real_render_enabled` = false.
- `d894548…` et `19505a05…` identiques.
- `atelier\` intact.
- Journal réel non ouvert (dernière écriture 11:43:25) ; aucun dossier `sauvegardes` réel créé.
- Aucun accès à `config\`, `%LOCALAPPDATA%\ViralAgent` ni au journal d'événements.
- Aucun rendu, aucune publication, aucun réseau, aucun commit, aucun push.

STOP final. Contre-audit de Terminator, puis validation de Billel et d'Akira.
