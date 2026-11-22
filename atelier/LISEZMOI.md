# Atelier d'animation — « Le Roi du Miroir »

Prototype A3 : une vidéo **animée** de 14 secondes (style marionnette), fabriquée entièrement sur le PC, sans
logiciel à télécharger et sans Internet. L'atelier est **séparé du moteur ViralAgent** : il ne touche ni au PIN, ni au
tableau de bord, ni aux essais, ni aux réglages.

## Revoir la vidéo
Double-clic sur `atelier\sorties\chat-lion-miroir.mp4` : elle s'ouvre dans le lecteur de Windows.
Les 8 images de contrôle sont dans `atelier\sorties\controle\`.

## Refaire la vidéo
**Double-clic sur `atelier\relancer.cmd`.** Le script refait la vidéo (environ 30 s), puis la contrôle (environ
1 min). Une fenêtre noire affiche l'avancement, et à la fin le message « Appuyez sur une touche ».

Avec une commande (PowerShell) :
```
C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe -X utf8 C:\dev\viral-agent-eco-20261120\atelier\chat_lion_miroir.py
C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe -X utf8 C:\dev\viral-agent-eco-20261120\atelier\controle_video.py
```
Option : `--taille 540x960` produit une version plus légère, si le PC manque de mémoire.

## Ce que font les fichiers
| Fichier | Rôle |
|---|---|
| `chat_lion_miroir.py` | Dessine chaque image (GDI+ de Windows), fabrique le son et encode le MP4 (H.264 + AAC, Media Foundation). |
| `controle_video.py` | Relit le MP4 : pistes, durée, les 420 images une par une, synchronisation du son, 8 images clés. |
| `relancer.cmd` | Fait les deux à la suite, d'un double-clic. |
| `sorties\chat-lion-miroir.mp4` | La vidéo. |
| `sorties\*.mesures.json` | RAM, durée du rendu, réglages du son. |
| `sorties\*.empreintes.json` | Petite empreinte de chaque image, utilisée par le contrôle. |
| `sorties\controle\` | 8 images clés en PNG et le résultat du contrôle (`controle.json`). |
| `PLAN-A3b.md` | Plan pour brancher plus tard l'atelier sur le vrai moteur, sans affaiblir la sécurité. |
| `RAPPORT-A3-PROTO.md` | Rapport de la mission. |

Important : l'atelier est une **preuve technique**. Ce n'est pas une validation officielle ViralAgent. Rien n'est
publié.
