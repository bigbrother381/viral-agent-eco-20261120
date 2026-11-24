# ViralAgent ECO (copie isolée `viral-agent-eco-20261120`)

Création et montage automatique de vidéos originales en lots (animations, scénarios, épisodes), avec un
mode économique et un rendu réel verrouillé par PIN propriétaire.

## Principes
- **Contenu original (règle B1)** : aucun téléchargement ni republication de vidéos YouTube, TikTok, Instagram
  ou d'autres créateurs. Détails : `REGLES-VIRAL-AGENT.md`.
- **Mode économique** : une vidéo à la fois, file séquentielle, aucun démarrage automatique ; profil 1080×1920,
  30 i/s, 18 s. Cadence et ressources : `policy.json`, `eco_config.json`.
- **Sécurité** : rendu réel désactivé par défaut (`real_render_enabled`), autorisations à usage unique. Voir `SECURITE.md`.

## Organisation
| Élément | Rôle |
|---|---|
| `pilot.py`, `pipe_controller.py`, `eco_mode.py`, `adaptive.py` | Pilotage, contrôleur et mode économique |
| `owner_auth.py`, `real_auth.py`, `recovery*.py`, `anchors.py` | Authentification propriétaire et reprise |
| `studio/` | Formats d'épisodes, scénarios, exemples |
| `atelier/` | Moteur de rendu expérimental et contrôle vidéo |
| `test_*.py` | Tests (Windows) ; `studio/verifier.cmd` |
| `PREUVES/` | Journal de preuves et rapports par étape |
| `PROGRESSION.md` | État d'avancement et reprise |

## Statut
Banc de test relu, moteur réel verrouillé. Suite : voir `PROGRESSION.md` (étape A3e).

## Prérequis
Windows (Media Foundation), Python 3.13. Les secrets (`config/`) ne font pas partie du dépôt.
