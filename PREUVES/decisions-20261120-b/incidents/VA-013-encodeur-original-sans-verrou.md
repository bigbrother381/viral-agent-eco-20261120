# VA-013 — Encodeur réel sans aucun verrou dans le projet original (prévention)

| Champ | Valeur |
|---|---|
| Identifiant | VA-013 |
| Date | 2026-11-20 |
| Projet | VIRAL AGENT (projet original C:\dev\viral-agent, dossier studio) |
| Gravité (évaluation Claude Code) | Élevée en cas d'exécution sur ce PC ; aucune exécution constatée |
| Statut | Ouvert. Prévention par une règle écrite. Original non modifié. |

## Symptômes
Le script `C:\dev\viral-agent\studio\encode-block-puzzle.py` encode directement une vidéo réelle, sans passer par aucune
des protections du banc.

## Faits confirmés (lecture seule, aucune exécution)
- SHA-256 `c971040b6d9ea708bb0c40647556b39eb67facb7ec9c7997fe8a9b43f9869f11`, 4 636 octets, modifié le 18/11/2026 à
  16:39:51. Identique à l'entrée de l'inventaire de la sauvegarde.
- Le script ouvre directement un encodeur Media Foundation (ligne 54) et écrit 540 images (ligne 59) en
  1080 × 1920, 30 i/s, 4,5 Mbit/s, vers `output\can-you-spot-the-missing-block-v02.mp4` (ligne 51). Il refuse seulement
  si ce fichier existe déjà (ligne 52).
- **Aucun** contrôle : ni autorisation du propriétaire, ni STOP GLOBAL, ni seuil de RAM, ni cadence, ni verrou
  d'exclusivité, ni validation de la sortie.
- Le même dossier contient `render-block-puzzle.ps1` (5 518 octets), qui fabrique les images. Il n'a pas été analysé
  en détail dans cette mission.
- C'est la version qui a produit la vidéo v02 (provenance du 18/11/2026).
- Les versions supervisées (260ee149…, fa8c5dc5…) n'existent que dans l'archive de sauvegarde ; aucune n'est dans la
  copie isolée.

## Hypothèses
- Une exécution aujourd'hui, avec 473 à 555 Mio disponibles, pourrait saturer la mémoire du PC (VA-003). Non vérifié,
  et à ne pas vérifier.
- Un agent ou un utilisateur pourrait lancer ce script par erreur, en le prenant pour la version supervisée.

## Correction
Aucune modification de l'original (interdite). Prévention : règle ajoutée dans
`C:\dev\viral-agent-eco-20261120\REGLES-VIRAL-AGENT.md` : « Ne jamais exécuter les scripts du dossier studio du projet
original. » Une protection technique (déplacement, renommage ou verrou) relèverait d'une décision de Billel.

## Preuves
- PREUVES\reprise-20261120\etat\TEST25-ET-ENCODEURS.md (comparaison des trois versions)
- PREUVES\decisions-20261120-b\diffs\REGLES-VIRAL-AGENT.md.AVANT (règles avant l'ajout)
