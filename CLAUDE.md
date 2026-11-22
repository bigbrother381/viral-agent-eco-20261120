# VIRAL AGENT — copie isolée C:\dev\viral-agent-eco-20261120

Ce fichier est lu automatiquement par les agents IA qui travaillent dans ce dossier.
Il complète les règles communes de C:\dev\CLAUDE.md et C:\dev\AGENTS.md, sans les modifier ni les remplacer.

Avant toute action, lire aussi REGLES-VIRAL-AGENT.md (règles propres au projet : contenu original B1, sécurité des scripts, mode économique, stockage).
En cas de doute ou de contradiction : STOP et demander à Billel.

## Données et actions de sécurité (décision de Billel du 21/11/2026, A2a)
- Intouchables pour toute IA, même sous mission : config\ (dont owner_pin.json) ; essais\console-locale\simulation.sqlite et ses fichiers associés ; %LOCALAPPDATA%\ViralAgent\ ; les entrées « ViralAgent » du Journal d'événements Windows ; le code de secours sous toute forme. Aucune IA ne les lit en brut, ne les copie, ne les modifie, ne les supprime, ne les déplace, ne les restaure ni ne les « répare ».
- owner_pin.json et toute archive ou sauvegarde pouvant contenir config\ sont des SECRETS : jamais lus, copiés, stagés, archivés ni inclus dans un rapport.
- Exception des auditeurs : sur mission explicite de Billel uniquement, lecture de l'ÉTAT de sécurité par l'outil security_status.py (prévu en A2b, non encore créé), sans aucune copie des données.
- Réservé à Billel, toutes IA fermées : configure_pin.py (toutes commandes), l'activation et la désactivation du rendu réel, Pilotage-A1 en usage réel, tout changement de real_render_enabled ou de diagnostic_h264_enabled.
- Aucune IA ne demande, saisit, mémorise, transmet ou enregistre le PIN ou le code de secours de Billel. Une IA qui reçoit un PIN le signale et ne l'utilise pas.
- Les tests n'utilisent que des données de TEST, dans des dossiers temporaires de la copie ; jamais le chemin réel des ancres ; jamais configure_pin.main(), pipe_controller.main() ni real_anchors() dans un test.
- Toute sortie (tests, scripts, mesures) reste dans la copie isolée.
- Toute anomalie de sécurité est SIGNALÉE à Billel, jamais corrigée d'office.
- Limite : ces règles guident les agents ; elles n'empêchent rien techniquement.