# PLAN A3b — brancher l'atelier d'animation sur le vrai moteur, sans affaiblir la sécurité

Plan écrit en LECTURE SEULE. Aucun fichier du moteur n'a été modifié. Les numéros de ligne renvoient aux fichiers de
la copie au 21/11/2026, après A2e-5b.
Légende : 🔴 risque élevé (sécurité ou faux « COMPLETE ») ; 🟡 risque moyen (refus à tort, régression, ressources).

## 0. Ce qui existe aujourd'hui (et qu'il faut garder)
- **Une seule vidéo possible.** `quiz_guards.MANIFEST_SHA` (l. 19) est une constante dans le code. Elle désigne
  `MANIFESTE.json` (16 images, poses fixes aux images 0–9, 90–99, 270–279, 390–399 ; l. 20–21).
- **Liaison au PIN.** Le PIN d'autorisation délivre un jeton à usage unique, valable 120 s, lié à
  (tentative, cycle, **empreinte du manifeste**) :
  - `real_auth.issue` (l. 170–205) et `CHECKS` ;
  - `quiz_guards.binding` (l. 83–85, profil `gta-1080x1920-30-540-noaudio-v1`) ;
  - `consume_once` (l. 87–117 : époque, nonce, `quiz_admission`, cadence).
- **Validation de la sortie.** `validate_mp4` décode les 540 images, compare chaque image à la dernière pose de
  référence (`_check_sequence`, l. 200–215) et produit une preuve (`check_evidence`, l. 271–275). Des déclencheurs
  SQL (`install_completion_guards`, l. 287–301) interdisent « COMPLETE » sans `quiz_output` avec `frames=540`.
- **À garder absolument** :
  - empreinte SHA-256 du contenu approuvé, liée au jeton PIN et à l'admission ;
  - usage unique, époque du STOP, cadence ;
  - décodage COMPLET de la sortie et comparaison visuelle tolérante (`fingerprint` / `visually_matches`, REGIONS) ;
  - aucun « COMPLETE » sans preuve vérifiée ;
  - verrouillage des fichiers lus (`locked`) et refus des chemins redirigés (`check_path`).

## 1. Manifeste PAR VIDÉO
**Principe.** Chaque épisode a son manifeste : un fichier JSON canonique (clés triées, UTF-8, sans espace superflu).
Il contient :
- `version`, `profil` (largeur, hauteur, i/s, nombre d'images, audio oui/non) ;
- `images_cles` : liste de {index d'image, fichier PNG, SHA-256} ;
- `audio` : SHA-256 du PCM de référence, fréquence, canaux, durée en échantillons, instants des bruitages clés ;
- `scenario_sha` : empreinte du fichier de données de l'épisode (§6) ;
- `atelier_sha` : empreinte du script de rendu exact.

**Empreinte et approbation.**
1. **Création** par l'atelier (aucun secret) : il rend l'épisode et écrit le manifeste et les images clés dans un
   dossier « à approuver » (`episodes\<id>\`), en dehors de `essais\console-locale`.
2. **Approbation par Billel avec son PIN**, par une nouvelle commande du tableau de bord : « APPROUVER L'ÉPISODE ».
   Billel voit l'aperçu et les images clés, puis saisit son PIN. Le moteur calcule le SHA-256 du manifeste canonique,
   vérifie chaque fichier listé, puis enregistre dans le journal de sécurité une ligne `episode_approval(sha,
   approuve_le, epoch)` et un événement journalisé (et ancré, comme les autres événements de sécurité). Aucune IA ne
   saisit le PIN.
3. **Rendu.** `issue_render_grant(pin, cid, manifest=<sha de l'épisode>)` : même mécanisme qu'aujourd'hui, mais le
   SHA vient de la table `episode_approval` au lieu de la constante. `consume_once` refuse tout SHA absent de cette
   table, révoqué ou d'une autre époque d'approbation.

**Empêcher une substitution.**
- La valeur liée au jeton est le SHA-256 du **manifeste**. Ce manifeste contient le SHA-256 de chaque image clé, du
  son et du scénario. Modifier un seul octet change le SHA et entraîne un refus. La force reste celle de
  MANIFEST_SHA aujourd'hui (SHA-256).
- Au rendu, comme `pin_poses` aujourd'hui, le moteur verrouille et revérifie chaque fichier (`locked`,
  `check_path`) **avant** l'encodage et **pendant** la validation.
- Le script de l'atelier (`atelier_sha`) est vérifié avant le lancement. Un script modifié entraîne un refus.

**Risques.**
- 🔴 **Approbation sans voir le contenu.** Scénario : un manifeste valide mais choquant est approuvé « à l'aveugle ».
  Parade : le tableau de bord montre obligatoirement les images clés et l'aperçu avant de demander le PIN ; le SHA
  affiché est celui qui sera signé.
- 🔴 **Table d'approbation écrite hors du moteur.** Scénario : un outil insère une ligne `episode_approval` sans
  PIN. Parade : insertion uniquement dans la transaction qui consomme un jeton PIN « approve-episode » (nouveau
  `purpose` dans `real_auth`), déclencheur SQL qui refuse toute insertion sans jeton consommé, et ancrage B/C de
  l'événement.
- 🟡 **Manifeste trop gros ou mal formé** (DoS, chemins `..\`). Parade : taille maximale, noms de fichiers en liste
  blanche (`^[a-z0-9-]+\.png$`) et dossier unique.

## 2. Durée variable : tout ce qui suppose 540 images
| Fichier | Lignes | Hypothèse codée | Changement proposé |
|---|---|---|---|
| `h264_native.py` | 28 | `W,H=1080,1920` | lire le profil du manifeste (garder 1080×1920 par défaut) |
| `h264_native.py` | 129, 143–146 | `range(540)`, poses = `quiz_guards.NAMES` | boucle sur `manifeste.images` ; images produites par l'atelier (pas des PNG fixes) |
| `quiz_guards.py` | 20–22 | `POSES`, `NAMES`, `WIDTH, HEIGHT` constants | dérivés du manifeste approuvé |
| `quiz_guards.py` | 65–78 | calendrier des poses = `POSES` | calendrier = `images_cles` du manifeste |
| `quiz_guards.py` | 85 | profil `gta-1080x1920-30-540-noaudio-v1` | profil lu du manifeste (inclus dans le SHA) |
| `quiz_guards.py` | 204, 213 | `i>=540`, `count!=540` | `n = manifeste.images` |
| `quiz_guards.py` | 215, 272 | `frames=540, reveal_frame=270, last_frame=539, audio_tracks=0` | preuve paramétrée : `frames=n`, `last_frame=n-1`, `audio_tracks` du profil ; `reveal_frame` supprimé ou remplacé par la liste des images clés |
| `quiz_guards.py` | 294 | déclencheur SQL `$.frames=540` | `$.frames` = valeur enregistrée dans `episode_approval` (jointure) |
| `encode-block-puzzle.py` | 40–49 | `TOTAL_FRAMES=540`, `PRE_LOOP_CHECKPOINTS=4` | total lu du manifeste ; progression inchangée |
| `adaptive.py` | 607, 621–622, 701 | `quiz.MANIFEST_SHA` passé à `binding`, `pin_poses`, `consume_once`, `record_output` | SHA de l'épisode approuvé |
| `render_once.py` | 56–59, 124 | contrôle de `MANIFEST_SHA` et des poses | choix d'un épisode approuvé |
| `tableau_de_bord.py` | 98–100 | idem (contrôles préalables) | contrôles sur l'épisode choisi ; progression déjà lue dans `progress.json` (`total`) |
| `mf_decode.py` | 65, 94 | taille max 1080×1920, `PADDED={(1080,1920):1088}` | inchangés si le profil reste 1080×1920 |
| tests | (nombreux) | 540, 16 poses, sans audio | nouveaux tests paramétrés ; anciens tests conservés pour le profil quiz |

**Risques.**
- 🔴 **Preuve à durée libre.** Scénario : une vidéo tronquée à 60 images est déclarée complète parce que `n` vient
  de la vidéo elle-même. Parade : `n` vient UNIQUEMENT du manifeste approuvé, signé par le SHA, jamais du fichier
  produit.
- 🟡 **Durée longue et RAM / temps de validation.** Le décodage est fait image par image, sans les garder en mémoire.
  Plafond de durée dans le validateur du manifeste (par exemple 60 s).

## 3. Le son
- **`mf_decode.stream`** (l. 54–60) refuse aujourd'hui tout 2e flux (« additional stream (including audio)
  forbidden »). Proposition : un paramètre `audio` issu du profil.
  - Sans audio : comportement actuel, inchangé.
  - Avec audio : exactement **un** flux audio est exigé, AAC (sous-type `00001610-…`), avec la fréquence et les
    canaux du manifeste. Un 3e flux reste refusé (stream 2 → `MF_E_INVALIDSTREAMNUMBER`), ainsi qu'un audio d'un
    autre format.
- **`quiz_guards`** : `audio_tracks=0` (l. 215, 272) devient `audio_tracks = 1 si profil audio`, et `check_evidence`
  exige les nouveaux champs audio.
- **Encodeur** (`h264_native`) : 2e flux du SinkWriter (AAC 44,1 kHz mono, 16 000 o/s), avec un échantillon PCM
  par image, comme dans `atelier\chat_lion_miroir.py` (`audio_types`, `write_sample`).
- **Valider la piste audio** (déjà démontré dans `atelier\controle_video.py`, `check_audio`) :
  1. présence d'un seul flux AAC aux bons paramètres ;
  2. décodage complet en PCM et nombre d'échantillons = durée vidéo ± 50 ms ;
  3. aucune saturation (aucun échantillon à ±32767) ;
  4. empreinte « tolérante » : enveloppe RMS par fenêtres de 10 ms comparée à l'enveloppe de référence du manifeste,
     avec un écart moyen borné (l'AAC avec pertes interdit une comparaison octet pour octet) ;
  5. pics des bruitages clés à ± 100 ms des instants du manifeste.
- **Risques.**
  - 🟡 Décalage d'amorce AAC (environ 1 024 à 2 112 échantillons selon l'encodeur) : mesuré ici à 0 s de début et
    +1,6 ms en fin. Tolérance explicite et testée.
  - 🔴 **Piste audio cachée** (2e audio ou flux de données). Parade : énumération stricte des flux, et refus de tout
    flux non prévu par le profil.

## 4. Contrôle visuel des vidéos animées
- Aujourd'hui, chaque image est comparée à la **dernière pose** (poses fixes pendant de longues périodes). Une
  animation change à chaque image : on ne peut pas comparer chaque image à 16 poses.
- **Proposition (deux niveaux)** :
  1. **Images clés approuvées** (par exemple 8 à 16, positions dans le manifeste) : à ces index exacts, comparaison
     `fingerprint` / `visually_matches` **inchangée** (mêmes REGIONS adaptées au cadre, même tolérance de 36 sur
     12 %). Billel a vu et approuvé ces images.
  2. **Toutes les images** : empreinte réduite de chaque image source, calculée au rendu par l'atelier et incluse
     (par son SHA) dans le manifeste approuvé. La vidéo décodée est comparée image par image, avec un écart moyen
     ≤ 6 et un écart par case ≤ 80 sur 255. Mesuré sur la démo : moyenne max 2,69, case max 47, et un contrôle
     négatif (mauvaise image) détecté 420/420. Cela détecte une image manquante, inversée, corrompue ou remplacée.
- **À garder** : décodage complet, horodatages (± 1 ms), nombre exact d'images, refus à la première anomalie,
  message exact dans `validation-error.json`, et le recadrage 1088 → 1080 tel quel.
- **Risques.**
  - 🔴 **Empreintes fournies par le producteur.** Scénario : l'atelier compromis produit une vidéo différente ET les
    empreintes correspondantes. Parade : les empreintes font partie du manifeste approuvé (SHA lié au PIN), et les
    images clés sont vues par Billel. Une vidéo différente des images vues échoue au niveau 1.
  - 🟡 **Tolérance trop large** qui laisserait passer un petit élément ajouté (texte, logo). Parade : REGIONS
    denses sur les zones de texte (comme aujourd'hui), et tests par mutation « petit ajout » sur des copies.

## 5. Découpage en petites missions
| Mission | Contenu | Tests et mutations principaux |
|---|---|---|
| **A3b-1** Manifeste d'épisode (lecture) | format canonique, validateur (taille, noms, SHA de chaque fichier), sans branchement | manifeste valide accepté ; 1 octet modifié, fichier manquant, `..\`, taille excessive refusés ; mutations : SHA non vérifié, chemin non filtré |
| **A3b-2** Approbation par PIN | `purpose="approve-episode"`, table `episode_approval`, déclencheur, événement ancré, écran d'approbation | approbation sans PIN refusée, rejeu refusé, insertion SQL directe refusée ; mutations : déclencheur supprimé, usage unique supprimé |
| **A3b-3** Validateur paramétré (vidéo seule) | `quiz_guards` à durée et images clés lues du manifeste ; profil quiz actuel = un manifeste particulier | régression complète ; vidéo tronquée, image inversée ou remplacée refusées ; mutations : `n` lu de la vidéo, image clé ignorée |
| **A3b-4** Audio (décodeur et validation) | `mf_decode` profil audio, `check_audio` dans le validateur | 0 / 1 / 2 flux audio, mauvais format, durée ± 50 ms, saturation, bruitage décalé ; mutations sur chaque condition |
| **A3b-5** Encodeur 2 flux | SinkWriter H.264 + AAC dans `h264_native` (derrière `real_render_enabled` et PIN) | rendu simulé de 1 s, relecture ; mutations : audio absent accepté, désynchronisation |
| **A3b-6** Tableau de bord | choix d'un épisode approuvé, aperçu, approbation, durée variable dans la progression | interface, PIN masqué, refus d'un épisode non approuvé |
| **A3b-7** 1er rendu réel d'un épisode | Billel seul, après contre-audit Terminator | preuve réelle : la vidéo passe le validateur, `decoded.json` conforme |

Chaque mission : copie isolée, empreintes avant/après, régression complète une suite à la fois, rapport avec SHA,
puis STOP.

## 6. Vers l'autonomie
**Un épisode décrit par des DONNÉES, pas par du code.** Un fichier `episode.json` décrirait :
- `personnages` : modèle de marionnette (chat-lion, souris…), couleurs, taille ;
- `decor` : salon, cuisine, jardin… et éléments (miroir, tapis) ;
- `scenes` : liste de {début, fin, acteur, geste, paramètres}. Exemples : `marcher(de, à)`, `gonfler_criniere`,
  `rugir`, `sauter(hauteur)`, `fuir(direction)`, `regarder_camera` ;
- `bulles` : {début, fin, acteur, texte} ;
- `camera` : {début, fin, zoom, tremblement} ;
- `sons` : {instant, bruitage, volume}, plus la musique (gamme, tempo).

L'atelier devient un **interpréteur** : chaque geste est une fonction déjà écrite et testée (comme `cat_state`
aujourd'hui), chaque bruitage aussi (`meow`, `boing`…). Changer d'épisode revient à changer de données, sans écrire
de nouveau code.

**Proposer des scénarios variés, avec l'approbation de Billel.**
- **Bibliothèque de gestes et de gags** : « fanfaron puni », « quiproquo du reflet », « petit plus fort que le
  grand »… Chaque gag est un modèle de scènes avec des paramètres.
- **ViralAgent combine localement**, sans réseau : personnage, décor, gag, chute. Il produit un `episode.json`, puis
  un aperçu basse résolution et les images clés.
- **Rien n'est rendu en définitif ni publié sans approbation par PIN** (§1). Le manifeste approuvé contient
  `scenario_sha`, donc l'épisode rendu est exactement celui que Billel a vu.
- 🟡 **Répétitivité** : tirages sans remise, et historique des combinaisons déjà faites.

**Ce qui demanderait une IA de texte EN LIGNE (étape séparée, à décider).**
- Écrire des dialogues et des chutes originales en langage naturel, ou adapter à l'actualité.
- Cela demande un accès réseau, une clé d'API (secret à stocker de façon sûre) et un coût par appel. Il faut aussi
  une politique de contenu : filtre et relecture par Billel.
- 🔴 **Texte venant d'Internet intégré à une vidéo.** Scénario : injection de texte inapproprié ou de marque
  protégée. Parade :
  - l'IA en ligne ne produit qu'un `episode.json` de **proposition** ;
  - le validateur local vérifie le schéma, une liste blanche des gestes et la longueur des bulles ;
  - Billel approuve par PIN comme pour tout épisode ;
  - aucune clé et aucun réseau dans le moteur de rendu.
  À traiter comme une mission distincte, après A3b-7.
