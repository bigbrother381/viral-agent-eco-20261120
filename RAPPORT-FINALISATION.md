# VIRAL AGENT — Finalisation isolée pour Billel, Akira et Claude

**Décision du 19 novembre 2026.** Le banc peut être relu. Le moteur réel reste verrouillé. Le dernier contrôle SQLite donne STOP et zéro tentative active pour le contrôleur local et pour chacun des 22 journaux de simulation créés ou mis à jour pendant cette mission.

## Point de reprise exact

- Copie isolée hors OneDrive : C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62
- Rapport : C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\RAPPORT-FINALISATION.md
- Liste exhaustive des chemins, des changements et des empreintes : C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\PREUVES-FINALISATION.json
- Copie transportable avec les preuves : C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\FINALISATION-ISOLEE.zip
- Référence lue : C:\dev\VIRAL-AGENT-Sauvegarde-20261119-144336\RAPPORT-REPRISE.md

L’archive de référence, ses 1 018 entrées et les fichiers sources correspondants ont été revérifiés, dont les 40 originaux et la v02. La nouvelle copie part des 156 fichiers du banc de pilotage archivé. Les anciens journaux sont disponibles à l’identique dans la sauvegarde de référence.

## Corrections et preuves

1. Le contrôleur calcule l’admission par les règles du banc, notamment STOP, ressources fraîches, disponibilité du créneau, cycle, budget et poses. La vérification préalable de réservation est annulée en base. La fenêtre exige le booléen explicite du contrôleur pour activer DÉMARRER, affiche le refus et grise le bouton. Le clic et la confirmation revérifient les sécurités. Les deux parcours Windows ont été exécutés séparément.
2. Une interface de vérification de l’identité du propriétaire est préparée. La confirmation fictive est rejetée sur ce chemin. Le futur vérificateur doit authentifier une identité préalablement enrôlée et vérifier une signature couvrant action, version du STOP, tentative, cycle, profil et empreinte du manifeste. Le consommateur prévoit une échéance et un identifiant à usage unique enregistré en transaction. Aucun fournisseur configuré, aucun secret propriétaire créé et aucun accès réel activé. Les essais de succès et de rejeu restent ceux d’un émetteur fictif.
3. Une simulation terminée porte SIMULATED_COMPLETE. Les anciennes lignes terminées sans preuve réelle sont reclassées LEGACY_UNVERIFIED à l’ouverture de leur base copiée. Les insertions et mises à jour vers COMPLETE sont gardées en base. Le chemin prévu exige fichier régulier verrouillé, non vide, décodage complet par le validateur, empreinte recalculée, autorisation de portée réelle et STOP levé pour la même génération. Le reçu et le changement de statut sont consignés dans une transaction. Des codes d’échec distinguent la sortie absente, vide et non validée. Ces garanties concernent les chemins du logiciel et son journal local de confiance.

## Résultats réellement obtenus

- C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\TESTS-FINALISATION.txt — 11 tests ciblés réussis en 3,772 s. Commande : python -IBS -X utf8 test_finalisation.py.
- C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\preuve-boutons.txt — parcours fictif de Pilotage.exe --preuve-ui.
- C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\MESURE.json et C:\Users\FATEN\AppData\Local\Temp\Viral-Agent-finalisation-cd689d62\PILOTAGE-REFUS.png — parcours de Pilotage.exe --preuve-ram. RAM réellement mesurée à 609 Mio, seuil maintenu à 1 024 Mio. Les trois lectures initiales étaient de 656, 654 et 654 Mio. Seuls des contrôles légers ont été exécutés, séquentiellement.
- Les cas négatifs comprennent le changement de RAM à la confirmation, l’autorisation expirée ou rejouée, le fichier absent, vide, tronqué ou contenant des échantillons invalides, la preuve incomplète, la tentative de crédit d’une simulation, et le STOP à l’instant prévu de fin puis la réouverture.
- Aucun encodage ni décodage positif d’un nouveau H.264 1080 × 1920. La gestion effective d’un média correct reste à vérifier en conditions autorisées. Les 18 tests historiques n’ont pas été relancés en bloc.

## Décision à préparer

Billel peut retenir un authentificateur de plateforme avec vérification de l’utilisateur (Windows Hello via WebAuthn) ou une clé de sécurité FIDO2 externe avec vérification de l’utilisateur. Dans les deux cas, prévoir un enrôlement explicite du propriétaire, la conservation de la clé publique et une politique de révocation. Aucun choix n’a été fait en son nom. Le contrôle de propriété de la machine et des fichiers de preuve demeure nécessaire si un autre logiciel peut les modifier.

**Prochaine étape.** Reprendre ici pour relire le contrat d’identité et les preuves avec Billel, Akira et Claude. Le processus d’encodage réel et son validateur supervisé ne sont pas déployés dans cette copie de pilotage. Restent à vérifier ultérieurement le fonctionnement avec un H.264 conforme, la fidélité de la révélation, la consommation et l’interruption effective du pilote. Aucune reprise automatique. Le dossier de travail se trouve sous Temp ; conserver l’archive pour une reprise durable.
