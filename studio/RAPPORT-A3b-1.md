# RAPPORT A3b-1 — formats kit / épisode / lot / répertoire + vérificateurs

21/11/2026. **Exécutant : Terminator** (et non Claude Code, faute de limite disponible ; décision de Billel).
Le travail a été fait dans l'espace de Terminator, puis livré en ZIP. Billel le décompresse lui-même dans la copie isolée.

## 1. Résumé
- Création d'un dossier **`studio\`** autonome : formats de données et vérificateurs, **sans aucun branchement au moteur**.
- Quatre formats : **kit** (briques approuvées), **épisode** (une vidéo), **lot** (liste fermée à autoriser par PIN), **répertoire** anti-doublons.
- Contrôle du résultat à trois issues : `ok`, `quarantaine` ou `refus`. **Jamais « ok » par défaut** : toute erreur imprévue mène à la quarantaine.
- **Tests : 45/45. Mutations : 21/21 détectées, avec un témoin non muté au vert** (version 2, après le contre-audit d'Akira).
- **Aucun fichier existant n'est touché** : le ZIP contient uniquement le dossier `studio\`.

## 2. Fichiers livrés (SHA-256)
| Fichier | SHA-256 |
|---|---|
| formats.py | 810df37466205646275d1e9ee9287993e8c31f4e415d1d4d30d94b1a274d17b9 |
| test_a3b1.py | 593e4dbc8786c2d5f5267bde8b4d63462c708a3dea9bf96f7115b4ad8e312255 |
| mutations_a3b1.py | 2dd878796148692e974dcd8f70cf4a0cfc00d0447a2a7e1be751144a95bd8519 |
| verifier.cmd | 0d1330a29fab64d3a10212e5eb66c342e3dce55c562b6ce089056c8335f35c91 |
| POLITIQUE-CONSERVATION.md | 19f057b645d0691fd3d8d433dcc8c8cb7a71d3a12077046551d03bb055d8dc0c |
| BIBLE-SERIE.md | a3ef74e6485b069fcf82ef64d7086c6a534dad8a33528797eec56f7ae0cb9ac0 |
| exemples/kit.json | 49b47895fd1d7f6860475d62e1dc305bc72a2cb871ed235cf153f4ec175232ce |
| exemples/ep-roi-du-miroir.json | 7c4ad90406fd4a4232e382b84861775da65ca527331a85cc84fd8cd515c7e4d1 |
| exemples/ep-echange-de-voix.json | 8d026c6dabcbc8da4fc5c0a6be6645891caf31cd17682f681cc6b7c6f509aacf |
| exemples/ep-couronne-en-fuite.json | 0f1a49c1807560c582f620125b7914b90831d79027fba7b2c1e9a84a7c99ca7d |
| exemples/lot.json | ad855c10e692bff0ac5a4f5b7dfe4f4d049eba41bc2f62459a29c945d858ebf6 |
| exemples/repertoire_scenarios.jsonl | 10a1e9fef282ef42a950e0cd87db1f2e1d0ae0d0ff153fdfd8449f4c4617f4dc |
| exemples/fabriquer_exemples.py | 4a34119a1e915f556938829cf0f1c4cf8f4a999170814f6ed5fde1a4720794f3 |

`formats.py` n'importe que la bibliothèque standard (`datetime`, `hashlib`, `json`, `math`, `re`) :
aucun module du moteur, aucun réseau. `code_rendu_sha` du kit d'exemple = SHA de `atelier\chat_lion_miroir.py` (eb7fb15d…).

## 3. Les formats en bref
Pour tous les formats : **JSON canonique** (UTF-8, clés triées, sans espaces). Un fichier non canonique est refusé.
Tailles maximales : 1 Mo (kit), 256 Ko (épisode), 64 Ko (lot). **Tout champ inconnu est refusé.**
- **Kit** : personnages (avec leurs gestes autorisés), décors, effets, accessoires (avec leurs états), gestes avec bornes, gags (structure + famille),
  **banque fermée de phrases** (60 caractères au plus, ni URL, ni @, ni numéro), paires interdites, sons, SHA du code de rendu, profil vidéo.
- **Épisode** : uniquement des ids du kit.
  - `presence` (qui est à l'écran, quand) ; scènes (geste autorisé pour l'acteur, paramètres dans les bornes) ; bulles (phrase de la banque, acteur à l'écran) ; caméra ; sons.
  - `kit_sha` obligatoire.
  - `signature_structure` **interdite dans l'épisode** : elle est toujours calculée.
- **Lot** : `episodes` = **liste fermée** de SHA (de 1 à 40), sans doublon ; `max_videos` égal à la longueur de la liste ; validité de 12 h au plus.
  Un épisode hors liste, un lot expiré ou un lot d'un autre kit est refusé.
- **Répertoire** (`.jsonl`) : une ligne canonique par événement, **en ajout seul**.
  - Nouveauté : même structure en moins de 60 jours → **refus**.
  - Même personnage principal + même famille + même chute → **quarantaine**.
  - Mots-clés avec un Jaccard ≥ 0,6 → **quarantaine**.
  - Répertoire illisible → **refus**.
  - Les lignes rejetées sont ignorées.

## 4. Tests et mutations
- `test_a3b1.py` : **45 tests, 45 OK** (42 en version 1, plus 3 tests ajoutés après le contre-audit d'Akira).
  - Les exemples sont acceptés, et les fichiers d'exemple sur disque sont identiques à ceux que produit le générateur.
  - Tous les refus demandés par la mission sont testés, ainsi que toutes les quarantaines.
  - Le doute ne mène jamais à « ok », dans les 2 phases.
  - La signature est identique quand seuls les couleurs et les noms changent, et différente quand la structure change.
- `mutations_a3b1.py` : **21/21 mutations détectées**. Les 15 de la mission, plus « chevauchement ignoré », « durée 5–60 s ignorée », et 4 mutations ajoutées après le contre-audit d'Akira (§8).
- **Témoin** : une copie non mutée doit passer avant toute mutation.
  **Erreur de Terminator, découverte grâce au témoin et corrigée** : la première version du lanceur « détectait » les mutations
  à cause d'une erreur d'import (avec `python -I`, le dossier du script n'est pas dans le chemin). Après correction, le témoin est vert et les 17 mutations sont réellement détectées.
- **Environnement** : les tests ont été exécutés sous Linux, Python 3.13. Ils sont à relancer sur le PC de Billel (Python 3.15) avec `verifier.cmd`.
- **Régression des suites existantes** : non exécutée ici, car leurs tests demandent Windows et Media Foundation.
  Elle n'est pas nécessaire tant qu'**aucun fichier existant n'est modifié**. À confirmer par les empreintes (§7).

## 5. Plan pour A3b-2 (non codé)
- **Jeton PIN lié au lot** : nouvel usage `approve-lot` dans `real_auth`. Le jeton est lié au SHA du `lot.json` canonique, à usage unique,
  avec l'expiration du lot (12 h au plus).
- **Approbation du kit** : nouvel usage `approve-kit`. La table `kit_approval(sha, epoch)` est écrite **uniquement** dans la transaction
  qui consomme ce jeton. Un événement est ancré B/C, comme les autres événements de sécurité.
- **STOP** : il incrémente l'époque ; un lot d'une époque précédente est refusé ; aucun rendu suivant n'est possible.
- **Test obligatoire** : « déclencheur SQL supprimé + ligne insérée à la main → refus grâce à l'ancre B/C ».
- **Rendu** : `consume_once` vérifie que le SHA de l'épisode est dans la liste fermée du lot **et** que le kit est approuvé.

## 6. Limites et risques
- 🟡 **Auteur = auditeur.** Terminator a écrit ce code et ne peut pas en être le contre-auditeur indépendant.
  Il faut une relecture par Akira (lecture du rapport et du code), ou une mission de lecture seule par Claude Code.
- 🟡 Les tests ont tourné sous Linux : il faut les **relancer sur Windows** (`verifier.cmd`).
- 🟡 Le « doublon de sens » n'est pas détectable automatiquement de façon fiable (voir le plan, §8.3) ; ce sont les scénaristes qui le contrôlent.
- 🟡 Le contrôle « acteur à l'écran » dépend du champ `presence`, que l'épisode déclare. Le futur rendu devra dessiner
  **exactement** cette présence (à vérifier dans A3b-3 et A3b-5).
- 🟡 Les sons du kit d'exemple ont des SHA symboliques (synthèse) : les vrais SHA viendront de l'atelier.

## 7. Intégrité
- Le ZIP ne contient **que** `studio\` : aucun fichier du moteur, de l'atelier, de la configuration ou des preuves.
- Aucun accès au PIN, au code de secours, à `config\`, au journal réel ni au journal d'événements. Aucun réseau. Aucun rendu.
- **Après la décompression par Billel**, Terminator vérifiera en lecture seule :
  - le SHA de chaque fichier de `studio\` (ce tableau) ;
  - que les fichiers du moteur sont inchangés (`adaptive.py` dc85914b, `mf_decode.py` 24262fc4, `quiz_guards.py` 3842ca83, `tableau_de_bord.py` a5680fec) ;
  - que `real_render_enabled` vaut false.

## 8. Version 2 : corrections après le contre-audit indépendant d'Akira
Akira a reproduit les résultats de la v1 (42/42 tests, 17/17 mutations, témoin vert, 13 SHA conformes), puis a relevé deux failles :
1. **Le même identifiant permettait de contourner l'anti-doublons.** Dans la v1, une entrée du répertoire qui portait le même `id` que le candidat
   était ignorée pendant la comparaison. Un nouveau scénario pouvait donc reprendre l'`id` d'un ancien scénario pour échapper à la comparaison avec lui.
   **Correction :** un nouveau scénario doit avoir un **identifiant neuf** ; sinon, il est refusé.
   Un changement de statut passe par une fonction séparée, `verifier_changement_statut` : seuls `statut` et `cree_le` peuvent changer,
   les transitions vont dans l'ordre (propose → reserve → produit → publie, ou → rejete), et la date ne peut pas reculer.
2. **Le lot n'exigeait pas un contrôle éditorial « ok ».** **Correction :** `verifier_episode_dans_lot`, la condition minimale avant tout rendu,
   exige maintenant que `verifier_resultat_episode` renvoie `ok`. Une quarantaine ou un refus est refusé.

Tests ajoutés : identifiant réutilisé (refus) ; changement de statut (valide, transition interdite, champ figé modifié, id inconnu, date antérieure) ;
épisode en quarantaine présent dans le lot (refus).
Mutations ajoutées et détectées : résultat « ok » non exigé ; identifiant réutilisé accepté ; champs figés ignorés ; transitions ignorées.

STOP. Nouvelle relecture par Akira de la v2, puis relance de `verifier.cmd` sur le PC de Billel, avant A3b-2.
