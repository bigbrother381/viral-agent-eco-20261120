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
- Cadence des cycles (A2e-4, décision de Billel du 21/11/2026, remplace l'ancienne règle des 6 h entre cycles) :
  0 h entre deux cycles et 12 cycles au plus par 24 h (policy.json `hours_between_cycles` = 0, `cycles_per_day` = 12),
  300 s au moins entre deux démarrages admis, et pause FIXE de 6 h avant tout nouveau cycle après une décision
  END_CYCLE (20 échecs techniques sur 24 h glissantes ; non réglable par policy.json).
- Au moins 300 s entre deux tentatives admises (policy.json `min_start_interval_seconds`), décision de Billel du
  21/11/2026 (A2e-3, auparavant 7 200 s). L'anti-rejeu ne dépend pas de ce délai : il repose sur les autorisations à
  usage unique (PIN, 120 s). Cette valeur ne change qu'avec une nouvelle autorisation de Billel.
- Ressources (A2e-3, décision de Billel du 21/11/2026) : avant lancement, refus si RAM < 768 Mio, CPU >= 95 % sur une
  fenêtre stable, espace libre < 1 Gio + prévision + pic temporaire, ou autre encodeur actif ; pendant l'encodage,
  aucun arrêt pour la charge CPU ni l'activité disque, arrêt propre si RAM < 300 Mio (seuil PROVISOIRE), réserve
  disque entamée, erreur d'écriture, autre encodeur, STOP. L'activité disque n'est jamais un motif de refus.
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