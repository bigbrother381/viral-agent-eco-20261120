# RAPPORT A2e-5b — correction du faux refus de validation (largeur 1080 codée en 1088)

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code — décideur : Billel.
Base : `RAPPORT-A2e-5a.md` (eed74b67…). Preuves : `PREUVES\a2e-5b-20261121\` (avant, diffs, tests, état, scripts).

**Résumé.**
- **Preuve réelle** : une copie du vrai `trial.mp4` (`7b2d522b…`) et des 16 images passe désormais
  `quiz_guards.validate_mp4`, qui n'a **pas été modifié** : 540 images, 1080×1920, 30 i/s, révélation à l'image 270,
  aucune piste audio, SHA identique.
- `test_a2e5b` : 23/23.
- **Mutations : 17/17 détectées.**
- **Régression complète : 348/348** (20 suites, une à la fois, 0 échec, 0 ignoré).
- `quiz_guards.py` et le MANIFESTE (`3ac1d901…`) ne sont pas modifiés. Les 16 images et les dossiers `d894548…` et
  `19505a05…` sont intacts.
- `real_render_enabled` = false. Aucun rendu réel, aucune publication, aucun réseau. Aucun commit ni push.

## 1. Fichiers : diff et SHA-256 avant → après
| Fichier | SHA avant | SHA après |
|---|---|---|
| mf_decode.py | 452c6d024eddf47af2a72da0424b489168f8308a505153c68bb3b8e0dcd05412 | 24262fc42560f712739c14a25f98d469eb168e2202c055f1d7f469cece09d472 |
| encode-block-puzzle.py | 5cd6f4e70e665e50007ff5740d315d216aef18181b721741e10482ee246924e3 | 18306889ac372da9dc891af5464539901ab3b86158707f09d3b31dc962a64d1e |
| test_a2e5b.py (nouveau) | — | 1504968d9d3605b22f37a927ca782cfcfb6ace2bdd46c20f9a0838b31d3e2130 |
| quiz_guards.py | 3842ca83b093b8ec612ed2aeda694898a427fa9ec51623ae9866a3067abf2cb6 | **identique** |

Comparaison des empreintes de la racine : seuls ces 3 fichiers diffèrent. Diffs complets : `diffs\mf_decode.py.diff`
(+111 / −24) et `diffs\encode-block-puzzle.py.diff` (+15 / −1). Modifications appliquées par `appliquer_a2e5b.py`
(remplacements exacts, comptés).

### Correction 1 — `mf_decode.py` (`stream()` inchangé ; `samples()` réécrit)
- Nouvelles constantes :
  - `EOS = 0x2`, `TYPE_CHANGED = 0x20` ;
  - `PADDED = {(1080, 1920): 1088}` : seule surface élargie admise ;
  - GUID de `MF_MT_GEOMETRIC_APERTURE` et de `MF_MT_MINIMUM_DISPLAY_APERTURE`.
- `read_sample(reader)` : un `ReadSample` avec les mêmes appels (`GetSampleDuration`, `ConvertToContiguousBuffer`,
  `Lock`, `Unlock`). Il renvoie (idx, drapeaux, horodatage, durée, octets ou None).
- `check_padded_type(mt, 1080, 1920)` vérifie le type courant relu après le drapeau. Chaque condition a son message :
  - sous-type RGB32, sinon « changed type refused: subtype is not RGB32 » ;
  - taille exactement 1088×1920, sinon « unexpected size W×H » ;
  - zone utile : `MF_MT_GEOMETRIC_APERTURE` à défaut `MINIMUM_DISPLAY_APERTURE`, exactement (0,0,1080,1920), octet
    pour octet, sinon « visible area is not (0,0,1080,1920) ». Un attribut illisible ou mal formé est refusé ;
  - stride présent, sinon « stride missing » ;
  - stride = ±4352, sinon « unexpected stride N ».
- `samples()` :
  - `idx ≠ 0` → « decoder reported stream index N (frame i) » ;
  - tout drapeau autre que 0x2 ou 0x20 → « decoder reported a discontinuity or unexpected flag 0x… (frame i) » ;
  - 0x20 une 2e fois → « second decoder type change refused (frame i) » ;
  - 0x20 après l'image 0, ou sans image → « decoder type change refused after the first frame (frame i) » ;
  - après le changement, buffer différent de 4352×1920 → « unexpected padded surface length (frame i) » ;
  - sans changement, le comportement d'origine est conservé : 1080×1920×4 exigé, sinon
    « truncated decoded surface (frame i) ».
- **Recadrage** : les 4320 premiers octets de chaque ligne mémoire (zone utile en x = 0), dans l'ordre mémoire. Le
  signe du stride est donc respecté. L'image est livrée à `quiz_guards` au format **inchangé** : 1080×1920×4 avec un
  stride de +4320 ou −4320.
- Chaque `InvalidMedia` porte `.frame` (index d'image) et « (frame i) » dans son message.

### Correction 2 — `encode-block-puzzle.py` (`validation_entry`)
`validation_error(folder, error)` écrit `validation-error.json` **avant** `SystemExit(71)`, avec `type` (module.classe),
`message` (`str(error)` exact), `heure` (horodatage local à la seconde) et `image` (index si connu, sinon null). Le
fichier est écrit en mode « x », comme `resource-stop.json`, et aucun secret n'y figure. Une erreur d'écriture est
ignorée. **Code 71 et classement `OUTPUT_NOT_VALIDATED` inchangés.**

## 2. Preuve réelle (copies temporaires, `essais\a2e5b-<hex>\`, supprimées après chaque test)
- `test_r01` : `validate_mp4` (inchangé) sur la copie →
  `{frames: 540, width: 1080, height: 1920, fps: 30, reveal_frame: 270, last_frame: 539, audio_tracks: 0,
  sha256: 7b2d522b…}`. **VALIDE.** Également : `tests\preuve-reelle-rapide.txt`, via le même chemin que
  `validation_entry`.
- Négatifs sur copies (messages réels dans `tests\messages-negatifs.txt`) :
  - mauvaise image de référence (pose 0 remplacée par la 270) → « visual mismatch at frame 0 » (`test_r02`) ;
  - vidéo tronquée à 60 % → « invalid MP4 box size » (`test_r03`) ;
  - 64 Kio écrasés au milieu → « incorrect frame timestamp or duration » (`test_r04`) ;
  - `validation_entry` sur la copie abîmée → sortie 71, `validation-error.json` contenant **exactement** le même
    message que l'appel direct, avec l'heure, et sans `decoded.json` (`test_r05`).
- Les originaux sont relus (SHA) avant et après la classe de tests : identiques.

## 3. Tests (`test_a2e5b.py`, 23/23)
- **Type relu (vrais IMFMediaType, `MFCreateMediaType`)** :
  - t01 : accepté avec +4352 et −4352, et avec la zone utile donnée par l'ouverture minimale seule ;
  - t02 : sous-type NV12 refusé ;
  - t03 : tailles 1096, 1080, 1104 de large et 1088×1936 refusées ; autre taille source refusée ;
  - t04 : zones utiles décalées en x ou en y, de 1088 de large, ou de 1912 / 1072 refusées ; zone absente refusée ;
    ouverture géométrique fausse avec ouverture minimale correcte refusée (pas de repli) ; blob de 12 octets refusé ;
  - t05 : stride absent refusé ; 4320, −4320, 4356, 0 et 8704 refusés.
- **Flux (lecteur scripté)** :
  - f01 : un changement à l'image 0, recadrage exact (colonnes 1080 à 1087 retirées, première et dernière lignes
    vérifiées), stride 4320 livré ;
  - f02 : signe négatif conservé (−4320) ;
  - f03 : sans changement, comportement d'origine ; une surface élargie sans drapeau est refusée ;
  - f04 : 2e changement refusé ;
  - f05 : changement à l'image 1 ou sans image refusé ;
  - f06 : longueur ±1 octet ou 1080×1920×4 refusée ;
  - f07 : drapeaux 0x1, 0x4, 0x8, 0x10, 0x100, 0x200 et 0x23 refusés ; idx = 1 refusé ;
  - f08 : une erreur du type relu est propagée ;
  - f09 : index d'image joint à l'erreur.
- **`validation-error.json`** :
  - v01 : message exact et image 7 ;
  - v02 : image lue dans « frame 270 », ou null pour une OSError ;
  - v03 : seulement les champs type, message, heure et image.
- **s01** : `quiz_guards.py` identique à sa copie de phase 0 ; MANIFESTE = `3ac1d901…`.

## 4. Mutations (`tests\mutations-a2e5b.txt`) : 17/17 détectées
- sous-type non vérifié ;
- taille non vérifiée ;
- largeur élargie quelconque (multiple de 16) ;
- zone utile non vérifiée ;
- décalage x accepté ;
- stride absent accepté ;
- valeur du stride non vérifiée ;
- longueur de surface élargie non vérifiée ;
- **recadrage décalé de 8 pixels** (détecté aussi par la preuve réelle r01 : le contrôle visuel le refuse) ;
- signe du stride perdu ;
- **2 changements acceptés** ;
- changement après l'image 0 accepté ;
- autres drapeaux acceptés ;
- idx ≠ 0 accepté ;
- longueur non vérifiée sans changement ;
- **fichier d'erreur non écrit** ;
- message d'erreur altéré.

## 5. Régression complète, une suite à la fois : 348/348
20 suites, 0 échec, 0 ignoré, test_25 inclus (`tests\regression-complete\RESUME.txt`, 17f4da4f…). Les 19 suites
précédentes représentent 325 tests, et `test_a2e5b` en ajoute 23. Les suites existantes, y compris `test_quiz_guards`
avec ses fixtures synthétiques, passent sans modification.

Essai 1 de `test_a2e5b` : 22/23. v02 réutilisait le même dossier ; le fichier, écrit en « x », n'est pas remplacé. Le
défaut était dans le test et a été corrigé (un dossier neuf par appel). Essai 2 : 23/23.

## 6. Intégrité — SHA des dossiers de preuve (identiques avant et après)
`d894548ba66a43dba76027caabf70fdf` :
- `encoding-cc14…mp4` : `1e678d51639659f0f42270eaa3635430c260294570c7ce7952eccf257339b839` (168 120 o, 04:04:49)
- `one-shot-trial` : 0 o
- `stop.signal` : 0 o

`19505a058e2f471fb90d59693d5a6639` :
- `trial.mp4` : `7b2d522bc57c43358b4d7ba19b5ceba1a30555a824c906041811f8d2a426cc3d` (931 865 o, 10:53:07)
- `progress.json` : `ff75178c…` (28 o)
- `one-shot-trial` : 0 o
- aucun `validation-error.json` ajouté dans `console-locale`

Autres contrôles :
- approved-frames (16) identiques ; MANIFESTE `3ac1d901…` ; `real_render_enabled` false ; journal réel non ouvert
  (dernière écriture 10:53:09).
- MP4 : 11 nouveaux, tous des fichiers de test synthétiques de la régression. 0 retiré. 0 dossier `a2e5b-*` restant :
  les copies de la vidéo réelle sont supprimées à la fin de chaque test.
- Le dossier `diag-a2e-5a\` (mission A2e-5a, copie de la vidéo réelle) est toujours présent. Billel peut le supprimer.

**Scripts et sorties** (`PREUVES\a2e-5b-20261121\`) :

| Fichier | SHA-256 |
|---|---|
| appliquer_a2e5b.py | c8c8a78d9fc236b4fd8c2b3665a50669b5d08d0a6956811191153f5fa3fc5bba |
| mutation_a2e5b.py | ff8caaecf208d8f6016bfcc15a1fad5bd82010df61a453bb33ffeb38fe9b4ea4 |
| messages_negatifs.py | f30ea60fab24f9d20fe5377eba8fb5f6969d5600fea5469e2c6c3bbd90fcb6d9 |
| tests\essai-2-test_a2e5b.txt | 1956aaf81d852625fc967e8e41109c286ff570920a1829fa337e0e96e1e8b4b1 |
| tests\mutations-a2e5b.txt | 0b68df13f8aa85b0789543b7ec639ab0400d3ab251989982eb7f4da18de12d71 |
| tests\messages-negatifs.txt | 898dc4aeb2760c03da637bad5a024ddf89abc0af32d45c705c9cbbb71019993e |
| tests\preuve-reelle-rapide.txt | 7e621b8f112d5c6d2b9b4c38c443f0b97a840a502ac205a8bac31044b31c973f |
| tests\regression-complete\RESUME.txt | 17f4da4fed7fe43878ffc043b322d0b2e9fdc608bbad4c3914ecc47f7cb43b1b |

## 7. Points pour Terminator
1. L'acceptation est volontairement étroite : seulement 1080×1920 → 1088×1920. Une autre taille source qui
   déclencherait un changement reste refusée, comme avant.
2. Le recadrage suppose une zone utile en x = 0. C'est vérifié octet pour octet, sinon refus.
3. Le 4e essai réel produira un nouveau `trial.mp4`. Si la validation échoue encore, `validation-error.json` donnera
   la cause exacte.
4. `test_a2e5b` lit la vidéo réelle du 3e essai, en lecture seule et par copie. Si elle est déplacée, la classe
   `RealCopy` est ignorée (skip) au lieu d'échouer.

SHA-256 de ce rapport : dans le message de fin.

STOP. Contre-audit de Terminator avant le 4e essai réel.
