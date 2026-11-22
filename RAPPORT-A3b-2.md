# RAPPORT A3b-2 — Autorisations PIN du kit et des lots (SANS rendu)

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code — décideur : Billel.
Preuves : `PREUVES\a3b-2-20261121\` (copies « avant », diffs, sorties brutes, empreintes, scripts).

## 1. Résumé
- Billel peut **approuver un kit** puis **autoriser un lot** avec son PIN. Ce sont deux nouveaux purposes,
  `approve-kit` et `authorize-lot`, avec les mêmes contrôles que les jetons existants.
- Chaque approbation, autorisation, révocation et ajout au répertoire est **journalisé et ancré dans B et C** par le
  mécanisme existant `anchors.apply_change` (la séquence monte). `anchors.py` n'a **pas** été modifié.
- **Tout STOP révoque les lots.** Chaque épisode a une **place unique**. Le 41e épisode, une place reprise deux fois
  et un lot expiré sont refusés. Aucun rendu n'est lancé : la consommation est seulement préparée.
- **Résultats :**
  - `test_a3b2` : **26/26** ;
  - mutations : **20/20 détectées**, avec un témoin non modifié à **18/18** ;
  - régression : **374/374** (20 suites existantes, soit 348 tests, plus 26), une suite à la fois ;
  - `studio\verifier.cmd` : 45/45 et 21/21, **TOUT EST VERT**.
- `real_render_enabled` = false. Dossiers de preuve intacts. Aucun commit, aucun push, aucun réseau.

## 2. Vérifications préalables (phase 0)
- Tous les fichiers attendus étaient présents :
  - `CONCEPTION-A3b-2.md` (dossier temporaire de Claude Code, `3654e0ce…`) ;
  - `studio\RAPPORT-A3b-1.md` ;
  - `real_auth.py`, `adaptive.py`, `rest_state.py`, `anchors.py` ;
  - `studio\formats.py` v2 (`810df374…`) et `studio\verifier.cmd`.
- Empreintes de **1 101 fichiers** relevées avant modification (`empreintes-avant.txt`). `real_render_enabled`
  valait false.
- **Constat 1.** La table existante `render_grant` impose `CHECK(purpose IN ('render','diagnostic','arm'))`. SQLite ne
  permet pas de modifier cette contrainte sans reconstruire la table, ce qui reviendrait à migrer le vrai journal.
  → Les jetons du studio vont dans une **nouvelle table `studio_grant`**, avec les mêmes contrôles. `render_grant`
  n'est pas touchée.
- **Constat 2.** Pendant `apply_change`, B et C sont volontairement « en attente » : le contrôle « anchors » y
  répond « mixed », qui est bloquant.
  → Tous les contrôles du jeton, « anchors » compris, sont faits **juste avant** `apply_change`
  (`precheck_studio`). La consommation se fait ensuite **dans** la transaction ancrée, avec les mêmes contrôles sauf
  « anchors », dont l'état intermédiaire est alors tenu par `apply_change`. Ce point est à valider par Terminator.

## 3. Fichiers modifiés — différences et SHA-256
| Fichier | Changement | SHA avant | SHA après |
|---|---|---|---|
| real_auth.py | +613 / −1 : section A3b-2 ajoutée à la fin ; `initialize()` appelle `studio_install(db)` ; `cancel_all()` annule aussi les jetons du studio | e71c3a4c190cd3391f58b6a2c343ffa21ec0a5279cac06403e14ae9a72d839d8 | 4d209e0c7d3ade9347389427a5795b92a21e9edef5a935e1e638e03556e03cf1 |
| adaptive.py | +23 : au démarrage `studio_startup` ; après STOP `anchor_revocations` ; 7 méthodes qui délèguent à `real_auth` | dc85914bd88358de6188bb17cd21a7e8a356beefc0dc06db467634ccf4a6a949 | 67bd26dd35736f854efec09574c0f7a122e6767e33c0fdaf77e51af45f885939 |
| rest_state.py | +1 : `interrupt_all` appelle `real_auth.revoke_lots` | 12e92fd7c19b978752ca68aaead2f4b40befbd1e544e002d2e02c22f2194d2bb | d5f878e4a7061f5769f094cc9ce47f97e106297bd514c2b0f11edd4dd2c60856 |
| test_a3b2.py (nouveau) | 26 tests + mutations | — | eee4a2efd43c3d8b983b9296c920bc50f0c800398ad2864b332f746f5e2cc5d1 |

- Comparaison de tous les fichiers (hors `essais\`, `config\` et le dossier de preuves de la mission) : **seuls ces 4
  fichiers diffèrent**. `anchors.py`, `studio\`, `atelier\`, le tableau de bord, `policy.json` et `eco_config.json`
  sont **inchangés**.
- Diffs complets : `diffs\`. L'intégration a été faite par `integrer_a3b2.py` (remplacements exacts et comptés),
  puis par une correction manuelle de `_repertoire_lines` (§5).

**Contenu de la section A3b-2 (`real_auth.py`).**
- **Tables** :
  - `studio_grant` (jetons) ;
  - `kit_approval` (kit_sha, jeton, séquence) ;
  - `lot_authorization` (lot_sha, kit_sha, séquence, époque, création et expiration en secondes, max_videos de 1 à
    40, restant, révoqué) ;
  - `lot_episode` (place par épisode et scénario) ;
  - `repertoire_state` et `repertoire_log` (empreinte, longueur, attente, confirmation, annulation) ;
  - `publication` (une ligne par plateforme : `youtube_shorts`, `facebook_reels`) ;
  - `studio_fault` (défauts permanents).
- **16 déclencheurs** :
  - aucune approbation ni autorisation sans jeton PIN consommé du bon type et du bon sujet ;
  - lot seulement sur un kit approuvé ;
  - places limitées à `max_videos`, une seule consommation par place ;
  - `restant` ne remonte jamais, une révocation n'est jamais annulée, l'époque, les dates et `max_videos` sont figés ;
  - aucune suppression ;
  - l'état du répertoire ne fait que croître ;
  - une publication exige un épisode consommé.
- **Au démarrage** : le texte exact des déclencheurs est comparé **avant** de recréer ceux qui manquent. Un
  déclencheur supprimé ou modifié laisse un défaut permanent et le studio reste bloqué. Ensuite :
  - reprise du répertoire ;
  - ancrage des révocations en attente ;
  - **concordance** : chaque ligne protégée a son événement (`KIT_APPROVED`, `LOT_AUTHORIZED`, `REPERTOIRE_AJOUT`)
    et une séquence inférieure ou égale à la séquence ancrée.
- **Avant toute opération** (`_studio_ready`) :
  - ancres configurées et conformes ;
  - aucun défaut enregistré ;
  - aucune écriture en attente ;
  - révocations ancrées ;
  - concordance vérifiée.
  - Au moindre doute : refus.
- **Vérificateurs** : ceux de `studio\formats.py`, en lecture seule. **Son empreinte est fixée**
  (`STUDIO_FORMATS_SHA`) : un `formats.py` modifié bloque le studio.

## 4. Fonctionnement
1. **Approuver un kit** : `issue_studio_grant(PIN, "approve-kit", kit_sha)`, puis `approve_kit(jeton, kit)`. Le
   jeton est lié au `kit_sha`. L'approbation est ancrée, avec l'événement `KIT_APPROVED`.
2. **Autoriser un lot** : `authorize_lot(jeton, lot, épisodes, scénarios, kit)`. Le jeton est lié au `lot_sha`, au
   `kit_sha` et à `max_videos`. Le moteur vérifie :
   - le kit est approuvé, le lot est valide (40 au plus, 12 h au plus, **horloge du moteur**) ;
   - la liste fermée est complète, sans doublon ;
   - le verdict éditorial est « ok » pour chaque épisode ;
   - un scénario distinct « propose » par épisode, dont la signature de structure correspond.
   Dans **une seule transaction ancrée** : consommation du jeton, lot, places, passage des scénarios à « reserve »,
   puis `LOT_AUTHORIZED` et `REPERTOIRE_AJOUT`.
3. **Place unique** : `consume_lot_place` (préparée pour la future admission). Le moteur contrôle que le lot n'est pas
   révoqué, qu'il est de la même époque et dans sa fenêtre de validité, qu'il reste une place, et que l'épisode n'a pas
   déjà été consommé. **Aucun rendu.**
4. **STOP** (global, Ctrl+C, incident, démarrage) : les lots sont révoqués dans la même transaction, puis la
   révocation est ancrée (`LOT_REVOKED`, séquence +1).
5. **Répertoire** :
   - ajout seul ; l'empreinte et la longueur sont vérifiées contre le journal **avant toute lecture** ;
   - la date de chaque ligne vient de l'**horloge du moteur** ;
   - nouveaux scénarios : seul le verdict de nouveauté « ok » est accepté (Jaccard 0,6 et 60 jours inchangés) ;
   - **écriture récupérable**, en trois temps : attente au journal, écriture du fichier, confirmation ancrée. Après une
     coupure, un ajout non confirmé est retiré du fichier : rien n'est accepté silencieusement ni dupliqué, et rien de
     confirmé n'est perdu. Un état inexplicable bloque le studio.
6. **Statuts** :
   - « reserve » : seulement par l'autorisation PIN du lot ;
   - « produit » : **refusé** (validation effective d'une vidéo, phase future) ;
   - « publie » : seulement sur **confirmation explicite** de Billel (phrase exacte), plateforme par plateforme
     (YouTube Shorts et Facebook Reels, états distincts).
7. **Horloge** : un retour en arrière est détecté par la garde existante `clock_guard`, qui provoque un refus et un
   incident critique.

## 5. Tests et mutations
- **`test_a3b2.py` : 26/26** (`tests\essai-3-test_a3b2.txt`).
  - PIN : approbation ancrée (séquence +1, B et C confirmés) ; PIN faux, jeton absent ou mal formé ; jeton expiré
    après 120 s ; rejeu ; kit modifié (1 octet, autre sujet, kit non approuvé) ; mauvais purpose ; `max_videos` lié.
  - Lots : lot autorisé et ancré, scénarios « reserve », 3 séquences ; lot expiré, 41 épisodes, doublon, liste
    incomplète, épisode en quarantaine ; chaque place une seule fois et pas de 41e ; consommation répétée et
    épisode hors lot ; STOP (révoqué, ancré, toujours refusé après réarmement) ; expiration à la consommation ;
    idempotence.
  - Répertoire : fichier réécrit (défaut permanent) ; **interruption entre le fichier et le journal**, et avant
    l'écriture (redémarrage, ajout retiré, reprise sans doublon) ; statuts falsifiés (« reserve » à l'ajout,
    « produit » par l'API ou écrit dans le fichier) ; dates du moteur ; **retour arrière de l'horloge**.
  - Déclencheurs : **déclencheur supprimé et ligne modifiée → refus après redémarrage** ; 11 écritures directes
    refusées ; ligne insérée puis déclencheur restauré à l'identique → détectée par la concordance ; empreinte de
    `formats.py` vérifiée.
  - Publication : non produit, confirmation absente, plateforme inconnue, deux plateformes distinctes, double
    confirmation refusée.
- **Défauts trouvés et corrigés** (sorties brutes conservées) :
  - essai 1 : 2 défauts de test (mise à jour sans effet, suppression sur une table vide) et **1 défaut réel de mon
    code**. Un répertoire réécrit était refusé, mais par l'analyse du fichier et **avant** la comparaison d'empreinte,
    donc sans défaut enregistré. Corrigé : `_repertoire_lines` vérifie l'empreinte et la longueur contre le journal
    avant toute lecture, et la mutation correspondante couvre ce contrôle.
- **Mutations : 20/20 détectées** (`tests\mutations-a3b2.txt`), après un **témoin non modifié à 18/18** :
  - jeton : expiration, usage unique, sujet, purpose, `max_videos` ;
  - lot : kit non approuvé, verdict « ok » non exigé, place restante, consommation répétée, STOP sans révocation,
    révocation non ancrée, expiration du lot ;
  - répertoire : empreinte, ajout interrompu non retiré, date du fichier, « produit » accepté ;
  - déclencheurs au démarrage, concordance, empreinte de `formats.py`, confirmation explicite.
- **Régression, une suite à la fois : 374/374**, 21 suites, 0 échec, 0 ignoré (`tests\regression-complete\RESUME.txt`,
  48f9d8f5…).
- **`studio\verifier.cmd`** : 45/45 tests et témoin OK, mutations 21/21, « TOUT EST VERT »
  (`tests\studio-verifier.txt`).

## 6. Limites et risques résiduels
- 🔴 **Prochaine ouverture du moteur réel.** Au prochain lancement par Billel (`ViralAgent.pyw`), le moteur **créera
  dans le vrai journal** les 9 nouvelles tables et les 16 déclencheurs. C'est un ajout seulement, sans modification
  de l'existant, et le studio reste vide et inactif. Cela reste un changement du journal réel : à valider par
  Billel avant le prochain lancement.
- 🔴 **Détection, pas prévention**, comme les ancres actuelles. Un programme du même compte Windows peut modifier la
  base, B et C. Les déclencheurs, la concordance et l'ancrage rendent ces actes **visibles et bloquants**, sans les
  rendre impossibles.
- 🟡 **Contrôle « anchors » fait juste avant la transaction ancrée** (§2, constat 2), et non dedans. C'est imposé
  par l'état « en attente » d'`apply_change`. À relire par Terminator.
- 🟡 **Un lot ne survit pas au redémarrage du moteur.** Le démarrage est un STOP, donc il révoque les lots. Un lot
  vaut pour une session armée : c'est voulu, mais il faut le savoir.
- 🟡 **« produit » est inaccessible** tant que la validation effective d'une vidéo n'existe pas (A3b-5). La
  publication a été testée par un chemin interne simulant « produit ».
- 🟡 **Les incidents ne se lèvent pas tout seuls.** Un défaut du studio (`studio_fault`) est permanent : aucune
  procédure de levée n'existe encore, elle sera à décider par Billel. Un retour arrière de l'horloge déclenche
  l'incident critique existant.
- 🟡 **Mots-clés et dates.** Le seuil Jaccard de 0,6 porte sur des mots-clés **déclarés** (contournable en en
  choisissant d'autres). La fenêtre de 60 jours ne détecte que les structures identiques. Ces deux règles sont
  conservées sans changement, et leurs limites documentées.
- 🟡 **Toute mise à jour de `studio\formats.py`** bloque le studio jusqu'à la mise à jour de `STUDIO_FORMATS_SHA`,
  c'est-à-dire une nouvelle mission. C'est voulu.

## 7. État final
- `real_render_enabled` = **false**.
- `d894548ba66a43dba76027caabf70fdf` et `19505a058e2f471fb90d59693d5a6639` : **identiques** avant et après.
- Journal réel `simulation.sqlite` : **non ouvert** (dernière écriture 11:43:25, avant la mission).
- Aucun accès à `config\`, `owner_pin.json`, `%LOCALAPPDATA%\ViralAgent` ni au journal d'événements. Tests uniquement
  avec un PIN de TEST, une ancre B en dossier temporaire et C en mémoire.
- Aucun rendu, aucun encodage, aucune publication, aucun réseau, aucun commit, aucun push, aucun déploiement.
- Le studio est **développé mais non intégré** : rien ne l'appelle depuis le tableau de bord ni depuis le rendu.

SHA-256 de ce rapport : dans le message de fin.

STOP.
