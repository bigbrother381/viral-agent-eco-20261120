# RAPPORT A2e-5a — DIAGNOSTIC SEUL : refus « OUTPUT_NOT_VALIDATED » du 3e essai (10:52)

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code — décideurs : Billel, Akira, Terminator.
Preuves : `PREUVES\a2e-5a-20261121\` (scripts, sorties brutes, état avant/après). Fichiers temporaires : `diag-a2e-5a\`.

**Conclusion en une phrase.** La vidéo est bonne. Le refus vient d'un **simple changement de format signalé par Media
Foundation** dès la première image : la surface décodée passe de 1080×1920 à 1088×1920, avec l'ouverture géométrique
1080×1920. `mf_decode.samples` refuse tout drapeau autre que fin de flux, et ne sait pas recadrer une surface plus
large. Ce n'est **pas** une erreur de décodage : 540/540 images, 0 écart d'horodatage, et après recadrage à 1080
colonnes **0 image visuellement différente** avec les fonctions officielles `fingerprint` / `visually_matches`.
Aucune correction n'a été appliquée.

## 1. Message exact (étape 2)
`quiz_guards.validate_mp4` a été appelé **sans modification** sur la COPIE, par le même chemin que
`encode-block-puzzle.validation_entry` : `pin_poses` → `locked` → `validate_mp4`, avec la même fonction `checkpoint`.
```
EXCEPTION : mf_decode.InvalidMedia: decoder reported a discontinuity or changed type
Traceback (most recent call last):
  File "...\PREUVES\a2e-5a-20261121\etape2_validate_copie.py", line 20, in <module>
    proof = quiz.validate_mp4(target, opened, poses, checkpoint)
  File "C:\dev\viral-agent-eco-20261120\quiz_guards.py", line 256, in validate_mp4
    return audit_file(path,opened,(b"avc1",b"avc3"),evaluate,checkpoint)
  File "C:\dev\viral-agent-eco-20261120\quiz_guards.py", line 225, in audit_file
    proof=evaluate(fmt,frames)
  File "C:\dev\viral-agent-eco-20261120\quiz_guards.py", line 253, in evaluate
    return validate_sequence(fmt,decoded(),reference,checkpoint)
  File "C:\dev\viral-agent-eco-20261120\quiz_guards.py", line 218, in validate_sequence
    return _check_sequence(fmt,rows,reference,checkpoint,H264,(WIDTH,HEIGHT))
  File "C:\dev\viral-agent-eco-20261120\quiz_guards.py", line 202, in _check_sequence
    for i,(stamp,duration,visual) in enumerate(rows):
  File "C:\dev\viral-agent-eco-20261120\quiz_guards.py", line 248, in decoded
    for stamp,duration,data,stride in frames:
  File "C:\dev\viral-agent-eco-20261120\mf_decode.py", line 95, in samples
    raise InvalidMedia("decoder reported a discontinuity or changed type")
mf_decode.InvalidMedia: decoder reported a discontinuity or changed type
```
`mf_decode.py:94-95` : `if idx.value or flags.value & ~2: raise InvalidMedia(...)`.

Constat annexe : `encode-block-puzzle.validation_entry` convertit toute erreur `(OSError, ValueError, KeyError)` en
`SystemExit(71)` (= `OUTPUT_NOT_VALIDATED`) **sans écrire le message**. C'est pour cela que la cause n'apparaissait
nulle part.

## 2. Sortie du diagnostic (étape 3)
Le script séparé `etape3_diagnostic_mf.py` reproduit les appels de `mf_decode.stream` / `samples` :
`MF_SOURCE_READER_ENABLE_VIDEO_PROCESSING = 1`, `GetNativeMediaType`, vérification d'un 2e flux,
`SetCurrentMediaType` en RGB32 (major + sous-type seulement), `GetCurrentMediaType`, lecture du stride, puis
`ReadSample` / `GetSampleDuration` / `ConvertToContiguousBuffer` / `Lock`. Il journalise au lieu de s'arrêter.
Sortie brute complète : `etape3-sortie.txt`.

**Type natif** : H264, 1080×1920, 30/1, débit moyen 412 822 bit/s, entrelacement 7, PAR 1:1, profil 66 (Baseline),
niveau 40 (4.0). Aucune ouverture géométrique, aucune ouverture minimale d'affichage.

**Type courant après RGB32 (avant la 1re image)** : RGB32, **1080×1920**, `MF_MT_DEFAULT_STRIDE` = **4320** (attribut
présent, donc de haut en bas), `MF_MT_SAMPLE_SIZE` 8 294 400. Ouverture absente.

**1re image (index 0)** :
- drapeaux `0x20` = `MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED` ;
- nouveau type : RGB32, **1088×1920**, `MF_MT_DEFAULT_STRIDE` **4352**, `MF_MT_SAMPLE_SIZE` 8 355 840 ;
- `MF_MT_GEOMETRIC_APERTURE`, `MF_MT_MINIMUM_DISPLAY_APERTURE` et `MF_MT_PAN_SCAN_APERTURE` = **(x 0, y 0, 1080 × 1920)**.
```
image   0 : idx=0 flags=0x20 [MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED] temps=0 durée=333333 buffer=8355840
image   1 : idx=0 flags=0x0 [0] temps=333333 durée=333333 buffer=8355840
image   2 : idx=0 flags=0x0 [0] temps=666667 durée=333333 buffer=8355840
...
(sans image) idx=0 flags=0x2 [MF_SOURCE_READERF_ENDOFSTREAM]
```
- **Total : 540 images.** Une seule anomalie de drapeau, à l'image 0. Les 539 suivantes ont le drapeau 0, puis vient
  la fin de flux.
- **Première image refusée par `mf_decode.samples` : index 0**, drapeau `0x20` (CURRENTMEDIATYPECHANGED), motif
  « decoder reported a discontinuity or changed type ».
- Horodatages et durées : **0 écart** à la règle de `_check_sequence` (±1000 unités de 100 ns).
- Les 540 buffers font tous 8 355 840 octets, soit 1088×1920×4. Ce n'est pas 1080×1920×4. Si le drapeau était
  toléré, `mf_decode` lèverait ensuite « truncated decoded surface ». (Dans `etape3-sortie.txt`, « visuel=DIFFÉRENT »
  vient de cette largeur 1088 non recadrée ; voir l'étape 3b.)

**Étape 3b (`etape3b_recadrage.py`)** : même décodage. Chaque image 1088×1920 (stride 4352) est recadrée selon
l'ouverture géométrique (0, 0, 1080, 1920), soit 4320 octets par ligne. Elle est ensuite comparée par
`quiz_guards.fingerprint` et `quiz_guards.visually_matches`, **non modifiés**, avec la même référence séquentielle
que `_check_sequence`.
```
Surface décodée : 1088x1920, stride 4352 ; recadrée à 1080x1920 (ouverture géométrique)
TOTAL : 540 images ; visuellement différentes après recadrage : 0 []
```
(SHA-256 des surfaces recadrées : image 0 `e4a9c20a…`, 270 `9e0f7e90…`, 539 `a3e5d0ac…`.) Aucune tuile n'est
identique à l'octet près : c'est normal pour du H.264 avec pertes, et c'est la tolérance officielle de
`visually_matches` qui s'applique. Ce résultat concorde avec le contrôle ffmpeg indépendant de Terminator (0 écart).

**Étape 3c (`etape3c_controle_negatif.py`)** : contrôle négatif sur 100 images. Avec une MAUVAISE référence : 100/100
détectées différentes. Avec un MAUVAIS recadrage (décalage de 8 pixels) : 100/100 détectées différentes. La
comparaison de l'étape 3b est donc discriminante ; elle n'accepte pas tout.

## 3. Cause racine
Hypothèses de départ :
- **(a) changement de type** : CONFIRMÉE comme déclencheur. Drapeau `0x20` à l'image 0, une seule fois.
- **(b) largeur 1080 non multiple de 16** : CONFIRMÉE comme origine. Le flux H.264 est codé en 1088 de large
  (macroblocs de 16 pixels). Le décodeur découvre ce rognage à la 1re image et passe à une surface 1088×1920,
  stride 4352, avec l'ouverture géométrique 1080×1920. C'est le comportement documenté de Media Foundation.
- **(c) horodatages** : ÉCARTÉE. 0 écart.
- **(d) autre** : aucune autre anomalie. Pas de 2e flux, pas de discontinuité, 540 images, fin de flux normale.

`mf_decode` suppose que le type courant fixé avant la lecture ne change jamais. Il refuse donc le drapeau, et il
exigerait de toute façon un buffer exactement égal à 1080×1920×4. Le décodage lui-même est correct : c'est **un
simple changement de format sans dégradation de l'image**, et non une vraie erreur de décodage.

Pourquoi ce n'était pas visible avant : les essais réels précédents n'ont jamais atteint la validation (arrêt sur
ressources à 04:04, refus de cadence à 09:52). La validation officielle n'avait donc jamais lu un flux H.264 réel en
1080 de large.

## 4. Corrections proposées (NON appliquées) — décision : Billel, Akira, Terminator
**Correction 1 (principale), dans `mf_decode.samples` uniquement.** Accepter **un seul** cas précis de changement
de type, puis recadrer. Ni `quiz_guards` ni la tolérance visuelle ne sont touchés.
- Ne tolérer le drapeau `0x20` qu'à la **1re image**, et une seule fois. Tout autre drapeau, un `idx ≠ 0`, ou un 2e
  changement de type → `InvalidMedia`, comme aujourd'hui.
- Au changement, relire `GetCurrentMediaType` et exiger tout ce qui suit, sinon `InvalidMedia` :
  - sous-type = RGB32 ;
  - hauteur = 1920 ;
  - largeur codée W′ telle que `1080 ≤ W′ ≤ 1080 + 15` et W′ multiple de 16 (donc 1088) ;
  - stride présent, positif et = W′×4 ;
  - `MF_MT_GEOMETRIC_APERTURE` présente et = (0, 0, 1080, 1920) ; à défaut, `MINIMUM_DISPLAY_APERTURE` identique ;
  - longueur de chaque buffer = stride × 1920.
- Produire pour chaque image une surface recadrée de **1080×1920×4** (4320 octets par ligne), de haut en bas, avec le
  stride 4320. `quiz_guards.fingerprint` et `_check_sequence` restent identiques.
- Tests à prévoir :
  - le vrai cas : copie de 19505a05, 540 images, 0 écart attendu ;
  - les refus maintenus : drapeau `0x20` au milieu du flux, 2e changement, W′ = 1096, stride négatif ou absent,
    ouverture décalée ou absente, autres drapeaux (`0x1`, `0x4`, `0x10`, `0x100`) ;
  - des mutations sur chacune de ces conditions.

**Correction 2 (complémentaire, observabilité).** Dans `encode-block-puzzle.validation_entry`, avant
`SystemExit(71)`, écrire la cause exacte, sans secret, dans un fichier du dossier de tentative (par exemple
`validation-error.json` : type et message de l'exception). Le principe est le même que `resource-stop.json` de A2e-3.
render_once / le tableau de bord pourraient l'afficher, comme pour `stop_cause`. La classification ne change pas
(toujours 71 = `OUTPUT_NOT_VALIDATED`), et le contrôle n'est pas affaibli.

Écartée : changer la largeur de la vidéo (1080 est imposé par le manifeste et les 16 images approuvées) ou assouplir
`visually_matches` (inutile : 0 écart après recadrage).

## 5. Intégrité et SHA
**Dossiers de preuve : identiques avant et après** (SHA, tailles, dates ; `etat\*-avant.txt` / `*-apres.txt`).

`d894548ba66a43dba76027caabf70fdf` :
- `encoding-cc14…mp4` : `1e678d51639659f0f42270eaa3635430c260294570c7ce7952eccf257339b839` (168 120 o)
- `one-shot-trial` : 0 o
- `stop.signal` : 0 o

`19505a058e2f471fb90d59693d5a6639` :
- `trial.mp4` : `7b2d522bc57c43358b4d7ba19b5ceba1a30555a824c906041811f8d2a426cc3d` (931 865 o, 10:53:07)
- `progress.json` : `ff75178c5cccbf56795f5673133ac213d20cf76bc7ccbffd1253d419b93b06d0` (28 o)
- `one-shot-trial` : 0 o

Autres contrôles :
- **approved-frames** (16) : identiques avant et après.
- **Code** : 51 fichiers `.py`, `policy.json` et `eco_config.json` identiques avant et après (`etat\code-*.txt`).
  Aucun fichier existant modifié.
- **Journal réel** : non ouvert. Dernière écriture à 10:53:09, celle de l'essai de Billel.

**Fichiers temporaires** (`diag-a2e-5a\`, dans la copie, hors `essais\console-locale`) :
- `19505a058e2f471fb90d59693d5a6639\trial.mp4` = `7b2d522b…`, identique à l'original ;
- les 16 PNG, identiques aux originaux (SHA par fichier dans `etat\copies-temporaires-apres.txt` et
  `etat\approved-frames-avant.txt`).
- Note de méthode : `etat\copies-temporaires.txt` (avant) ne contient que 3 lignes, car un `Select -First 3` a coupé
  l'écriture. Les 3 lignes présentes sont identiques à l'après, et l'égalité des 17 fichiers avec les originaux est
  vérifiée directement.
- Ce dossier contient une copie de la vidéo réelle (exigée par la mission). Billel peut le supprimer.

**Scripts et sorties** (dans `PREUVES\a2e-5a-20261121\`) :

| Fichier | SHA-256 |
|---|---|
| etape2_validate_copie.py | 2cf06cc305dc1e9c34ccfec221113dec094c642165e9102ee18c9a7e19ff87ff |
| etape2-sortie.txt | b5c08bcefd73e68cfcbbb0eb5eee665680b3e71298479cc2a49cd18871336493 |
| etape3_diagnostic_mf.py | d3bc815716ba7c08efd4e8714b00774f2d33e943401f7581de69bc5e4676b943 |
| etape3-sortie.txt | 3adf640e8c72a20067b7b549d53e8b79216c2594d08b63d4295f9780dc819cb7 |
| etape3b_recadrage.py | 05ddf98a74468a171cabf7901a24ba54a4720dbc18ae51912ff1ab6ef326ab59 |
| etape3b-sortie.txt | 4d89d990b5e01ef02ff44954db6f66ccf889768b239d3387e2c70f7a8f3bb6ee |
| etape3c_controle_negatif.py | 452572e89ee6e642b16a3da0d35e9de7e1862c7ee65500b6d24ea1f2903d7f32 |
| etape3c-sortie.txt | 45757de0c1b2edbe56af2a4009b7460987c57452b993f665180397055eeef5e9 |

Aucun rendu réel, aucune publication, aucun réseau. Aucun accès au PIN, au code de secours, à `config\`, au journal
`simulation.sqlite` réel, à `%LOCALAPPDATA%\ViralAgent` ni au journal d'événements. Aucun commit ni push.

SHA-256 de ce rapport : dans le message de fin.

STOP. Billel, Akira et Terminator décident ensemble de la correction.
