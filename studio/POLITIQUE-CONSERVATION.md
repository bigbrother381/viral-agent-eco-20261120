# Politique de conservation — studio « Léo et sa bande »

Version 1, 21/11/2026. Document seulement : rien n'est encore codé (A3b-6).

1. **Aucune suppression définitive automatique.** Aucun programme du studio n'efface définitivement un fichier.
2. **Vidéos rejetées et en quarantaine** : conservées dans un dossier dédié (`studio\quarantaine\`, `studio\rejetees\`),
   avec un **plafond d'espace** (par défaut 2 Go) et une **alerte au tableau de bord** quand 80 % du plafond est atteint.
3. **Suppression** : uniquement par la **corbeille Windows**, après **confirmation explicite de Billel**,
   comme le bouton SUPPRIMER actuel du tableau de bord. Les chemins protégés (preuves, configuration) restent refusés.
4. **Archivage** : déplacer les vidéos publiées vers un disque externe est **proposé**, jamais imposé.
   Avant tout déplacement, le SHA-256 est relevé ; après le déplacement, il est vérifié.
5. **Répertoire des scénarios** (`repertoire_scenarios.jsonl`) : fichier en **ajout seul**, jamais réécrit.
   Une copie quotidienne est faite avec son SHA (14 copies) ; les plus anciennes sont déplacées, jamais effacées automatiquement.
6. **Deux statuts de publication indépendants** dans la future bibliothèque : `youtube` et `facebook`,
   chacun valant `a_publier`, `publie` (avec date) ou `retire`. Ils évitent les oublis et les doubles publications.
