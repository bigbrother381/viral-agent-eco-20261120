# VIRAL AGENT V1 — A2a : règles de sécurité des agents (documentaire) — rapport (21/11/2026)

Décideur : Billel (feu vert A2a ; A2b NON autorisée) · Coordinateur : Akira · Préparation : Terminator · Exécutant : Claude Code
Copie : `C:\dev\viral-agent-eco-20261120` · Référence : A1.2c-3-RAPPORT.md `2acc517e…28b8` (vérifié)

**Documentaire uniquement : aucun code modifié, aucun test exécuté, aucun PIN ni code de secours, Pilotage-A1 et
configure_pin jamais lancés, aucune opération sur les ancres ni sur le Journal Windows, aucun commit ni push.
C:\dev\CLAUDE.md et C:\dev\AGENTS.md NON modifiés. A2b non commencée.**

## 0. Phase 0 (lecture seule)
- Référence A1.2c-3 : `2acc517e91866feb7ea8a34cde32ef4cbf92fa08ccddaf6ba2b64efb548928b8` — conforme.
- `CLAUDE.md` et `AGENTS.md` absents de la copie — conforme.
- Inventaire SHA-256 de 14 036 fichiers (`config\` exclu), comparé à la fin d'A1.2c-3 : 0 différent, 0 disparu ; seul
  ajout : PREUVES\A1.2c-3-RAPPORT.md. `config\` et `%LOCALAPPDATA%\ViralAgent` absents.
- REGLES-VIRAL-AGENT.md : UTF-8 sans BOM, fins de ligne LF, 3 544 octets — format conservé.
- La mission n'autorisant aucun sous-dossier de preuves, toutes les preuves sont dans ce seul rapport.

## 1. Empreintes SHA-256
| Fichier | Avant | Après |
|---|---|---|
| REGLES-VIRAL-AGENT.md | `6564057b93fdd79134264e666c396748622ea7b38d7cf75601cb2d11e5124f75` | `9bb733e2e790d3523d31c839edf9c23034db6e4c1eff95f3277eb8605a169a87` |
| CLAUDE.md (copie, créé) | — | `19c10bdac8221fe509b31b28e5c0f79afb0d02b6d374f58bf484cb32061018cf` |
| AGENTS.md (copie, créé) | — | `19c10bdac8221fe509b31b28e5c0f79afb0d02b6d374f58bf484cb32061018cf` |
| C:\dev\CLAUDE.md | `25438eb022dc470c5fe1d2d5c2cc1ed2366b264a08996ec4149b7ca5bd81d2c7` | `25438eb022dc470c5fe1d2d5c2cc1ed2366b264a08996ec4149b7ca5bd81d2c7` |
| C:\dev\AGENTS.md | `25438eb022dc470c5fe1d2d5c2cc1ed2366b264a08996ec4149b7ca5bd81d2c7` | `25438eb022dc470c5fe1d2d5c2cc1ed2366b264a08996ec4149b7ca5bd81d2c7` |

- CLAUDE.md et AGENTS.md de la copie : **identiques entre eux** (True).
- C:\dev\CLAUDE.md et C:\dev\AGENTS.md : **inchangés** (True).
- Les 3 544 premiers octets de REGLES-VIRAL-AGENT.md après modification ont exactement le SHA-256 d'origine
  (`6564057b93fdd79134264e666c396748622ea7b38d7cf75601cb2d11e5124f75`) : **aucune ligne existante n'a changé**, seul l'ajout final.
- La liste des puces est mot pour mot la même dans les trois fichiers.

## 2. Inventaire après
- Fichiers modifiés : REGLES-VIRAL-AGENT.md
- Fichiers créés : AGENTS.md, CLAUDE.md (et ce rapport). PREUVES\A1.2c-3-RAPPORT.md, absent de l'inventaire final d'A1.2c-3 car rédigé juste après lui, existait déjà en phase 0 (constaté) : il n'a pas été touché.
- Fichiers disparus : 0
- Aucun autre fichier touché ; aucun fichier hors de la copie modifié.

## 3. Diff de REGLES-VIRAL-AGENT.md (ajout uniquement, à la fin, après une ligne vide de séparation)
```diff
@@ fin du fichier (après les 3 544 octets d'origine) @@
+
+## Données et actions de sécurité (décision de Billel du 21/11/2026, A2a)
+
+- Intouchables pour toute IA, même sous mission : config\ (dont owner_pin.json) ; essais\console-locale\simulation.sqlite et ses fichiers associés ; %LOCALAPPDATA%\ViralAgent\ ; les entrées « ViralAgent » du Journal d'événements Windows ; le code de secours sous toute forme. Aucune IA ne les lit en brut, ne les copie, ne les modifie, ne les supprime, ne les déplace, ne les restaure ni ne les « répare ».
+- owner_pin.json et toute archive ou sauvegarde pouvant contenir config\ sont des SECRETS : jamais lus, copiés, stagés, archivés ni inclus dans un rapport.
+- Exception des auditeurs : sur mission explicite de Billel uniquement, lecture de l'ÉTAT de sécurité par l'outil security_status.py (prévu en A2b, non encore créé), sans aucune copie des données.
+- Réservé à Billel, toutes IA fermées : configure_pin.py (toutes commandes), l'activation et la désactivation du rendu réel, Pilotage-A1 en usage réel, tout changement de real_render_enabled ou de diagnostic_h264_enabled.
+- Aucune IA ne demande, saisit, mémorise, transmet ou enregistre le PIN ou le code de secours de Billel. Une IA qui reçoit un PIN le signale et ne l'utilise pas.
+- Les tests n'utilisent que des données de TEST, dans des dossiers temporaires de la copie ; jamais le chemin réel des ancres ; jamais configure_pin.main(), pipe_controller.main() ni real_anchors() dans un test.
+- Toute sortie (tests, scripts, mesures) reste dans la copie isolée.
+- Toute anomalie de sécurité est SIGNALÉE à Billel, jamais corrigée d'office.
+- Limite : ces règles guident les agents ; elles n'empêchent rien techniquement.
```

## 4. Texte final intégral — REGLES-VIRAL-AGENT.md
```markdown
# VIRAL AGENT — Règles propres au projet (copie isolée)

Décision de Billel, 20 novembre 2026. Ces règles complètent C:\dev\CLAUDE.md et C:\dev\AGENTS.md
(règles communes) sans les modifier. Lors d'une future intégration, elles iront dans le fichier de
règles propre à VIRAL AGENT, et non dans C:\dev\CLAUDE.md.

## B1 — Contenu original (règle permanente)

- VIRAL AGENT ne télécharge jamais et ne republie jamais de vidéos venant de YouTube, TikTok,
  Instagram ou d'autres créateurs.
- Un élément extérieur ne peut être envisagé qu'à titre exceptionnel, après la validation explicite
  de Billel et la vérification de sa licence, de sa provenance et de ses conditions d'utilisation.
- Toujours interdit :
  - la réutilisation automatique de vidéos tierces ;
  - l'utilisation non autorisée de musique, d'extraits, de logos ou de visuels protégés ;
  - les fausses fuites, les fausses informations, la manipulation de vues ou d'abonnés.

## Sécurité des scripts (VA-013, décision de Billel du 20/11/2026)

- Ne jamais exécuter les scripts du dossier studio du projet original.
  (C:\dev\viral-agent\studio\encode-block-puzzle.py est un encodeur réel sans aucun verrou.)

## Mode économique (provisoire)

- Une vidéo à la fois, file séquentielle, aucun démarrage automatique.
- Au moins 7 200 s entre deux tentatives admises (policy.json `min_start_interval_seconds`).
  Cette valeur ne change qu'après des mesures réelles et une nouvelle autorisation de Billel.
- Profil figé : 1080 × 1920, 30 i/s, 18 s, 540 images.
- Sortie provisoire : C:\dev\viral-agent-eco-20261120\output (simulation uniquement).
  Billel choisira le SSD et la destination des vraies vidéos.

## Gestion du stockage et suppression des vidéos (décision du 20/11/2026, NON implémentée)

Remplace toute politique de suppression précédente. Détail : PREUVES\reprise-20261120\docs\ETUDE-YOUTUBE.md (addendum).

- **A. Après publication** : suppression automatique autorisée **seulement** pour les fichiers vidéo publiés du
  dossier de sortie. Conditions cumulatives : publication et traitement confirmés par YouTube, identifiant enregistré ;
  vidéo disponible ; au moins 10 minutes écoulées ; fiche de provenance complète ; journal fiable. Au moindre doute :
  aucune suppression, signalement à Billel.
- **B. Corbeille** : essai uniquement vers la corbeille de Windows. Suppression définitive seulement sur nouvelle
  autorisation explicite de Billel, jamais automatiquement. Si la corbeille échoue : arrêt, sans suppression définitive
  de secours.
- **C. Nettoyage manuel** : deux commandes (« publiées » ; « tout, y compris non publiées », avec avertissement
  renforcé). Résumé préalable, confirmation en deux temps, corbeille obligatoire, commandes désactivées pendant une
  fabrication, STOP GLOBAL prioritaire, déclenchement par le clic de Billel uniquement, jamais par une IA.
- **D. Protections** : uniquement les fichiers vidéo du dossier de sortie (jamais les provenances, preuves,
  sauvegardes ni DARKMATTER) ; chemin contrôlé, identifiant interne et SHA-256 revérifié juste avant ; refus si le
  fichier est utilisé, hors du dossier autorisé ou de statut incertain ; protection contre les doubles exécutions et
  les interruptions ; journal obligatoire. Reconstruction non garantie au bit près.
- **E. Statut** : non implémenté. Aucune publication YouTube autorisée, aucun nettoyage exécuté. L'implémentation et
  les tests exigent une autorisation distincte.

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
```

## 5. Texte final intégral — CLAUDE.md (copie)
```markdown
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
```

## 6. Texte final intégral — AGENTS.md (copie, identique à CLAUDE.md)
```markdown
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
```

## 7. Remarques
- Le contenu de CLAUDE.md et AGENTS.md suit le TEXTE 2 ; l'emplacement entre crochets a été remplacé par la liste des
  puces du TEXTE 1, de « - Intouchables… » à « - Limite : … », mot pour mot.
- Effet : les agents qui ouvrent la copie lisent désormais ces règles automatiquement. **Limite : ces règles guident
  les agents ; elles n'empêchent rien techniquement.**
- La règle mentionne `security_status.py` (prévu en A2b, NON créé).

**ARRÊT.** Contre-audit indépendant de Terminator avant toute nouvelle décision. A2b reste NON autorisée.