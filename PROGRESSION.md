# PROGRESSION — MISSION FINALE (ViralAgent ECO, fabrication de lots de vidéos)

Tenu par Claude Code. Une ligne par étape terminée. Si la session est coupée, reprendre d'ici.

## État au démarrage (21/11/2026, ~15:30 heure de Paris)
- Jauge au démarrage : **hebdomadaire 97 %** (réinitialisation le 27/11/2026 à 05:00 UTC), limite 5 h 36 %.
  → Trop proche de 99 % pour commencer un bloc de développement sans risque de coupure au milieu d'une
  modification. **Aucune modification du moteur n'a été faite.**
- Dernier état validé : `RAPPORT-A3b-2-CORRECTIFS.md` (8151b364…), régression 386/386, `studio\verifier.cmd` vert.
- `real_render_enabled` = false. Aucun rendu, aucun commit, aucun push.

## Étapes
| # | Étape | Fichiers modifiés | Tests | Jauge |
|---|---|---|---|---|
| 0 | Inventaire en lecture seule (scénarios, épisodes, documents) | aucun (création de PROGRESSION.md seulement) | — | 97 % |

## Constat à faire trancher par Billel AVANT A3e
- La copie ne contient que **3 scénarios** (`studio\exemples\repertoire_scenarios.jsonl` : s-0001 à s-0003) et
  **3 épisodes** (`ep-roi-du-miroir`, `ep-echange-de-voix`, `ep-couronne-en-fuite`), pas les **50 scénarios**
  annoncés.
- Où sont les 50 scénarios ? Si Terminator ou Akira les ont rédigés, il faut les déposer dans la copie, par exemple
  dans `studio\scenarios\`, au format des lignes du répertoire.
- Avec 3 scénarios seulement, un lot de 5 vidéos **distinctes** n'est pas possible : le vérificateur de nouveauté
  refuse les structures identiques sur 60 jours.

## Plan proposé (blocs, dans l'ordre ; un rapport court par bloc)
1. **A3e — Épisodes** : convertir chaque scénario du répertoire en `episode.json` valide (studio\formats.py v2), avec
   les gestes, bulles et sons du kit. Refus des doublons (signature de structure, nouveauté).
   - Fichier nouveau : `studio\generer_episodes.py`, plus ses tests.
2. **A3b-4/5 — Rendu générique** : généraliser `atelier\chat_lion_miroir.py` en moteur de rendu piloté par
   `episode.json` (personnages, décor, gestes, bulles, sons synthétisés), avec la même relecture
   (`atelier\controle_video.py`).
   - Branchement au moteur sécurisé : place de lot consommée (`consume_lot_place`), `real_render_enabled` et PIN
     inchangés.
3. **A3b-3 — Validation** : contrôle vidéo à durée variable, à partir des empreintes enregistrées au rendu (déjà
   démontré par l'atelier), avant de passer « produit ».
4. **A3b-6 — Interface minimale** : choisir les épisodes, autoriser le lot (PIN), démarrer, arrêter, voir
   l'avancement, ouvrir les MP4 (tableau de bord existant).
5. **A3b-7** : tests isolés, puis **STOP** et rapport pour le feu vert de Billel avant le premier lot réel de
   5 vidéos.
- **Gaming** : seulement un emplacement d'architecture (sources vidéo locales enregistrées par Billel), sans
  téléchargement. À traiter après les animations.

## Phrase exacte pour reprendre (après la réinitialisation du 27/11, ou avec plus de jauge)
« Reprends la MISSION FINALE depuis PROGRESSION.md, étape 1 (A3e). Les 50 scénarios sont dans <emplacement>
(ou : travaille avec les 3 scénarios existants et prépare la génération). »
