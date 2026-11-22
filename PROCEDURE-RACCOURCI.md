# PROCÉDURE — Raccourci du Bureau « VIRALAGENT ECO »

À faire **par Billel uniquement**. Aucune IA ne crée ce raccourci : il est placé hors de la copie (sur le Bureau).

## Avant
- Toutes les IA fermées (Claude Code, Codex, Astra…), Pilotage-A1 fermé, aucune fenêtre `render_once` ouverte.
- Le tableau de bord est le **seul** propriétaire du journal : s'il est déjà utilisé, il affiche
  « Le journal est déjà utilisé par une autre fenêtre… » et ne s'ouvre pas.

## Créer le raccourci (2 minutes)
1. Clic droit sur le Bureau → **Nouveau** → **Raccourci**.
2. Dans « Entrez l'emplacement de l'élément », coller exactement (une seule ligne) :

   ```
   "C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe" -IBS -X utf8 "C:\dev\viral-agent-eco-20261120\ViralAgent.pyw"
   ```
3. **Suivant** → nom : `VIRALAGENT ECO` → **Terminer**.
4. (Facultatif) Clic droit sur le raccourci → **Propriétés** → « Démarrer dans » :
   `C:\dev\viral-agent-eco-20261120`.

`pythonw.exe` lance l'application **sans console**. Les options `-IBS -X utf8` sont celles des tests (mode isolé,
aucun fichier `.pyc` écrit, encodage UTF-8).

## Vérifier
- Double-clic : la fenêtre « VIRALAGENT ECO — CENTRE DE CONTRÔLE » s'ouvre.
- ⏸ PAUSE, 📦 LOT DE 5 et 📤 PUBLIER sont grisés (survol = explication).
- Zone ÉTAT : CPU, RAM, disque toutes les 2 secondes ; ligne « Sécurité : … ».
- Fermer la fenêtre remet toujours `real_render_enabled` à false et le moteur en STOP.

## Ne jamais
- Saisir le PIN ailleurs que dans la fenêtre masquée du tableau de bord.
- Lancer le tableau de bord en même temps que Pilotage-A1.
- Premier rendu réel depuis le tableau de bord : **seulement après la contre-audit de Terminator**.
