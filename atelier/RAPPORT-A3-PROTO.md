# RAPPORT A3-PROTO — Atelier d'animation « Le Roi du Miroir »

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code — décideurs : Billel, Akira et Terminator.
Rappel : l'atelier est une **preuve technique**. Ce n'est pas une validation officielle ViralAgent.

## 1. Résumé (5 lignes)
1. **Ça marche** : une vraie vidéo animée de 14 s en 1080×1920, 30 i/s, H.264 + son AAC, fabriquée sur le PC de
   Billel en **25 secondes**, avec **194 Mio** de RAM au maximum, **sans rien installer** et sans Internet.
2. Le chat-lion marche, gonfle sa crinière devant son reflet bleuté, rugit raté, saute en voyant la souris et
   s'enfuit dans la poussière. La souris se déclare reine. Bulles, étincelles, caméra qui zoome et tremble, cartons
   de début et de fin.
3. Le son est 100 % synthétisé : mélodie pincée, pas, montée sonore, GRRR, miaou, couic, boing, whoosh, accord final.
   Les bruitages tombent à **5 à 15 ms** des gestes, sans aucune saturation.
4. **Le contrôle complet est conforme** : 1 piste vidéo + 1 piste audio, 420/420 images décodées et fidèles,
   horodatages réguliers, son synchronisé à 1,6 ms. Les 8 images clés sont extraites.
5. **Ce qui ne marche pas, ou diffère** :
   - aucune des 3 bibliothèques autorisées n'a été installée : le dessin utilise GDI+ de Windows (voir §3) ;
   - le MP4 n'est pas identique octet pour octet d'un rendu à l'autre (le contenu, lui, est identique, voir §4) ;
   - le son est mono.

## 2. Fichiers
**Aucun fichier existant n'a changé.** Les 1 013 fichiers préexistants de la copie (hors `atelier\`, `essais\` et
`config\`) ont été relevés avant et après : **0 différence** (`preuves\empreintes-avant.txt` /
`empreintes-apres.txt`). Rien n'a été écrit dans `essais\` (0 nouvel élément), ni dans `PREUVES\`,
`bibliotheque.json` ou `config\`.

Fichiers nouveaux, tous sous `atelier\` (SHA-256) :

| Fichier | SHA-256 | Taille |
|---|---|---|
| chat_lion_miroir.py | eb7fb15dc5f6e8e8ba74af901c85be865a8a0de22e2eeb93da14c31546a3eb35 | 41 177 |
| controle_video.py | ab577f31a713f3503d56402f07532b22bc259b54229f5f8a8f8ee4261daf4182 | 12 656 |
| relancer.cmd | 97512fa858866bcb5b7446fd3d717e80eb1c5f09cc3cbedc222c441aa5cc18b4 | 653 |
| LISEZMOI.md | c34ca1b6d99cccb8a36b08b180c40f40f05ecf6c87b62ed76ae3ba2b7ce414ed | 2 140 |
| PLAN-A3b.md | 3d8e3872b3f112a99707cebe26c6ab8b5e8130b650db653a6a9971c40b418a09 | 15 195 |
| sorties\chat-lion-miroir.mp4 | d2ac2a2a63f0272afc7b1bfb9077ad2bed0036253122a4ba80c2127565f92cb8 | 6 545 080 |
| sorties\chat-lion-miroir.mesures.json | d1f36e06cba757cc2cb0d97c0cc7c13ff42ad37d3c14307bd24222a0137d4062 | 507 |
| sorties\chat-lion-miroir.empreintes.json | c85c5619db0eea42deefeb5a8b448b416972fc9f9513423fc9b7d708280e199a | 636 786 |
| sorties\controle\controle.json | 498d6f7bf918608842ad9279c25d03a9e634f5e0407205583bdc696934c88d4a | 2 299 |
| sorties\controle\ (8 PNG) | voir §5 | |
| preuves\ (empreintes avant/après, sorties brutes, aperçus) | `preuves\atelier-fichiers.txt` | |

Les deux fichiers d'essai court (`essai-court-1080.mp4` et `.mesures.json`, créés par moi pour mesurer la RAM) ont
été supprimés.

## 3. Dépendances
- Vérification au départ :
  - Python 3.15.2 ;
  - **numpy** : absent ;
  - **Pillow** : absent ;
  - **pycairo** : absent.
- **Rien n'a été installé**, et aucun accès réseau n'a eu lieu. J'ai préféré **GDI+**, la bibliothèque de dessin
  intégrée à Windows, déjà utilisée par `h264_native.py`, appelée par ctypes. Elle offre l'anticrénelage, les
  courbes, la transparence, le découpage et le texte à contour.
- Raisons :
  - zéro téléchargement ;
  - Python 3.15 est très récent, et des paquets précompilés risquaient de manquer (compilation impossible sans
    outils) ;
  - les modules seraient de toute façon invisibles avec l'option `-S` utilisée pour le moteur.
- Le son est calculé en Python pur (environ 3 s). Police utilisée : Comic Sans MS, police système de Windows.

## 4. Vidéo
| Élément | Valeur |
|---|---|
| Chemin | `atelier\sorties\chat-lion-miroir.mp4` |
| SHA-256 | d2ac2a2a63f0272afc7b1bfb9077ad2bed0036253122a4ba80c2127565f92cb8 |
| Taille | 6 545 080 octets (6,2 Mio) |
| Durée annoncée | 14,0016 s |
| Résolution / cadence | 1080×1920, 30 i/s (H.264, environ 4,5 Mbit/s) |
| Images | 420 |
| Pistes | 1 vidéo H.264 + 1 audio AAC (44,1 kHz, mono, 128 kbit/s) |
| RAM maximale du processus | **194,4 Mio** (RAM libre du système jamais sous 316 Mio pendant les rendus) |
| Temps de rendu | **24,6 s** (dont 3,3 s pour le son) |

- Rendu image par image : chaque image est dessinée dans un seul tampon de 8 Mio puis envoyée à l'encodeur. Jamais
  les 420 images en mémoire.
- Un essai court de 45 images a d'abord confirmé que le 1080×1920 tient dans la RAM (192,7 Mio).
- Reproductibilité : relancer donne un MP4 au SHA différent, car l'encodeur Media Foundation n'est pas
  déterministe octet pour octet. Les images, elles, sont identiques au rendu : le contrôle compare chaque image à
  l'empreinte de l'image d'origine, et il a été repassé après la relance via `relancer.cmd`. Le SHA ci-dessus est
  celui de la vidéo présente.

## 5. Contrôles de relecture (`controle_video.py`, lecteur Media Foundation)
| Point | Mesure | Exigence |
|---|---|---|
| Pistes | flux 0 = audio AAC 44 100 Hz 1 canal ; flux 1 = vidéo H.264 1080×1920 30/1 ; aucun 3e flux | 1 vidéo + 1 audio |
| Durée | 14,0016 s | 14 ± 0,1 s |
| Images | 420 décodées une par une, aucune manquante | 420 |
| Horodatages | écart max 0,00007 ms ; durée de chaque image 333 333 (×100 ns) | ≤ 1 ms |
| Images corrompues | 0. Écart moyen max 2,69 et écart max par case 47 sur 255 par rapport à l'empreinte de l'image d'origine | ≤ 6 et ≤ 80 |
| Contrôle négatif | comparée à une MAUVAISE image (7 s plus loin) : 420/420 détectées | discriminant |
| Changement de type | 1 seul, à l'image 0 : 1088×1920, stride 4352, zone utile (0,0,1080,1920). Même phénomène que A2e-5a, géré par recadrage | — |
| Durée audio et vidéo | audio 14,0016 s (617 472 échantillons), écart +1,6 ms | ± 50 ms |
| Saturation | crête 0,848 ; 0 échantillon saturé | aucune |
| Miaou | geste 5,20 s ; pic mesuré 5,205 s (+5 ms) | ± 100 ms |
| Couic | geste 7,20 s ; pic mesuré 7,205 s (+5 ms) | ± 100 ms |
| Boing | geste 7,60 s ; pic mesuré 7,615 s (+15 ms) | ± 100 ms |

**8 images clés** (extraites de la vidéo DÉCODÉE, dans `atelier\sorties\controle\`) :

| Temps | Fichier | Contenu attendu | SHA-256 |
|---|---|---|---|
| 0,8 s | image-00.80s-n024.png | carton titre, le chat entre en marchant | 06962e0f3bddbc525e12a6ce007ccbb397310f1553d467c5a1118707bd9d830b |
| 3,2 s | image-03.20s-n096.png | crinière gonflée, reflet, étincelles, « Je suis le ROI ! » | 74a1e278e93fcf6b71c7cfcddd2f9696b0dc278a8cc7cbf01b9d2daaad145a7a |
| 4,8 s | image-04.80s-n144.png | rugissement : bouche ouverte, crinière hérissée, « GRRR... miaou ? » | 41ed523a6569b608ac702ebf10a655c9926cba94908e53ce08128c5a1ea2ef52 |
| 7,4 s | image-07.40s-n222.png | la souris arrivée, « Couic ! » | e211d735d241065859c519dd42143518f18cd0a9505305d07fc2b633ae85e9b7 |
| 8,1 s | image-08.10s-n243.png | bond en l'air, yeux exorbités, « !!! » | 82990cda0963e27de5225ae34ba17617c4a96661d02cd18fa362025fabfaa8fa |
| 9,3 s | image-09.30s-n279.png | fuite vers la gauche, poussière | 2bd613cec7a8f39ae25fa606e9a65b879b57e06e21fc38509b34c5f5d15e9ed6 |
| 10,0 s | image-10.00s-n300.png | la souris regarde la caméra, « ... » | 8d88f3d750cb8c8a9d547412e61378937a85958481cf9e1fafa088bd9c1f1364 |
| 12,3 s | image-12.30s-n369.png | souris gonflée face au miroir, « Le vrai roi, c'est moi. » | 72c114ffd087416d3e7d61a9d3db67d54f5c21b91e919a69b1b30828ac5379ad |

Lors de la 1re extraction, les PNG étaient blancs : l'octet alpha de la vidéo décodée vaut 0, et je les enregistrais
en ARGB. C'est corrigé par un enregistrement en RGB 32 bits. La vidéo n'était pas en cause : ses empreintes
concordaient.

## 6. Écarts avec le scénario
- **Dessin GDI+ au lieu de pycairo/Pillow** : rendu équivalent (aplats, contours foncés épais, anticrénelage), sans
  installation (§3).
- **Son mono** (le scénario ne fixait pas le nombre de canaux) : plus simple et plus léger.
- **Carton titre** : affiché en bandeau en haut, pendant que le chat entre (0–1,6 s), comme demandé.
- **Bulle « Couic ! »** : apparaît à 7,15 s, calée sur le son à 7,20 s, après le trottinement de 6,3 à 7,0 s.
- **Ajout** : la souris a aussi son reflet dans le miroir, et elle s'y admire à la fin. C'est cohérent avec la chute.
- Le « léger zoom » atteint 1,10. Le décor dépasse le cadre de 60 à 120 px logiques : aucun bord noir pendant les
  tremblements (vérifié sur les images clés 4,8 s et 8,1 s).
- Les aperçus de `preuves\apercus\` ont été faits **avant** le renforcement de la teinte bleue du reflet (0,42 → 0,55).
  Les images de `sorties\controle\` sont la version finale.

## 7. Résumé du PLAN-A3b (`atelier\PLAN-A3b.md`)
- **Manifeste par vidéo** : JSON canonique avec images clés, profil, empreinte du son, du scénario et du script.
  Son SHA-256 remplace la constante `MANIFEST_SHA` dans la liaison du jeton PIN. Approbation par Billel avec un
  nouveau `purpose` PIN, une table `episode_approval` protégée par déclencheur et un événement ancré.
- **Durée variable** : relevé ligne par ligne des hypothèses « 540 » (`h264_native` 28, 129, 143–146 ;
  `quiz_guards` 20–22, 65–78, 85, 204, 213, 215, 272, 294 ; `encode-block-puzzle` 40–49 ; `adaptive` 607, 621–622,
  701 ; `render_once` 56–59, 124 ; `tableau_de_bord` 98–100). Le nombre d'images vient **uniquement** du manifeste
  approuvé.
- **Son** : profil audio dans `mf_decode` (un seul AAC exigé, 3e flux refusé), `audio_tracks` paramétré,
  validation de la durée, de la saturation, de l'enveloppe et des bruitages clés (déjà démontrée par l'atelier).
- **Contrôle visuel** sur deux niveaux :
  - images clés approuvées, avec la comparaison actuelle inchangée ;
  - toutes les images, avec les empreintes réduites incluses dans le manifeste signé.
- **Risques 🔴** :
  - approbation sans voir le contenu ;
  - table d'approbation écrite sans PIN ;
  - preuve à durée lue dans la vidéo produite ;
  - piste audio cachée ;
  - empreintes fournies par le producteur ;
  - texte d'une IA en ligne intégré sans contrôle.
- **Risques 🟡** :
  - manifeste mal formé ;
  - durée longue (RAM, temps) ;
  - décalage d'amorce AAC ;
  - tolérance trop large ;
  - répétitivité des scénarios.
- **Missions proposées** : A3b-1 (manifeste en lecture), A3b-2 (approbation PIN), A3b-3 (validateur paramétré),
  A3b-4 (audio), A3b-5 (encodeur 2 flux), A3b-6 (tableau de bord), A3b-7 (1er rendu réel, après Terminator).
  Chaque mission a ses tests et ses mutations.
- **Vers l'autonomie** : un épisode décrit en données (`episode.json` : personnages, décor, scènes, gestes, bulles,
  caméra, sons), et l'atelier qui l'interprète. Une bibliothèque de gags permet des combinaisons locales, toujours
  approuvées par PIN. Une IA de texte en ligne (réseau, clé, coût) est une étape séparée, à décider plus tard.

## 8. Intégrité
- `real_render_enabled` = **false** (inchangé).
- `d894548ba66a43dba76027caabf70fdf` : **identique** (encoding-cc14…mp4 `1e678d51…` 168 120 o, one-shot-trial,
  stop.signal).
- `19505a058e2f471fb90d59693d5a6639` : **identique** (trial.mp4 `7b2d522b…` 931 865 o, progress.json,
  one-shot-trial).
- Journal réel `simulation.sqlite` : jamais ouvert. Sa dernière écriture (11:43:25) vient du 4e essai réel de Billel
  (dossier `b2cb616d…`, 11:43:24), avant le début de cette mission (12:23:23).
- Aucun accès à `config\`, `owner_pin.json`, `%LOCALAPPDATA%\ViralAgent` ni au journal d'événements. L'atelier
  n'importe aucun module du moteur : uniquement la bibliothèque standard, ctypes, GDI+ et Media Foundation de Windows.
- Aucun rendu réel ViralAgent, aucune publication, aucun réseau, aucun pip. Aucun commit ni push.
- Personnages 100 % originaux (chaton roux à crinière, souris grise), sans référence à une œuvre existante.

SHA-256 de ce rapport : dans le message de fin.

STOP. Contre-audit de Terminator avant toute suite.
