# RAPPORT — A2e-3 PARTIE B « VIRALAGENT ECO — CENTRE DE CONTRÔLE »

Copie : `C:\dev\viral-agent-eco-20261120` — 21/11/2026 — exécutant : Claude Code — décideur : Billel.

**Résumé : tableau de bord livré et testé en MODE SIMULÉ uniquement. 19/19 tests du tableau de bord, régression
complète 306/306 (18 suites, une à la fois), mutations 7/7 (tableau de bord) + 5/5 (A2e-3 rejouées). Interface :
40,2 Mio max (objectif < 60 Mio). AUCUN rendu réel, AUCUNE publication, AUCUN réseau. ViralAgent.pyw, render_once,
l'encodeur, Pilotage-A1 et configure_pin jamais lancés sur la configuration réelle. Aucun accès au PIN, au code de
secours ni au contenu des données de sécurité. Données réelles identiques, dossier d894548… INTACT,
real_render_enabled = false. Aucun commit ni push. Premier rendu réel depuis le tableau de bord : APRÈS contre-audit
de Terminator.**

## 1. Fichiers (partie B)
| Fichier | Action | SHA-256 | Taille |
|---|---|---|---|
| tableau_de_bord.py | créé | df07bb96a7bb47118356326058f58fb2f6f9d0bc61224a11055de9c6774f9c92 | 32 531 |
| ViralAgent.pyw | créé | 17750e40f10472aebaed461030480842862e61cb40cf032c609b7ef53c480e85 | 361 |
| bibliotheque.json | créé (vide) | b34c8380c5cc69ee4c3727186a3c72b41afce3e545e46a28ce817a45c06ddb7a | 35 |
| test_tableau_de_bord.py | créé | 4648ce9ebaee8f4b0d0e765142f375f30bdce2b78207bca4ddc3b41c3e6f2560 | 17 085 |
| PROCEDURE-RACCOURCI.md | créé | 4d72c77c83c31e8d5e0faafb5c537ab01ced6a5cac65f683438387dd8526f80c | 1 779 |
| encode-block-puzzle.py | modifié (progress.json SEULEMENT) | 93f7eaf4… → 5cd6f4e70e665e50007ff5740d315d216aef18181b721741e10482ee246924e3 | 7 597 |

Aucun autre fichier de la racine modifié (comparaison des empreintes de la racine avec la fin de la partie A :
seules les 6 lignes ci-dessus diffèrent). Fichiers de sécurité (adaptive, real_auth, anchors, recovery, eco_mode,
render_once, h264_native, policy.json…) inchangés. Diffs : `PREUVES\tdb-20261121\diffs\`. Copie « avant » de
l'encodeur : `PREUVES\tdb-20261121\avant\`.

Encodeur : `progress_writer(folder)` écrit `progress.json` `{"frame","total":540}` (tmp + os.replace) à l'image 0
puis toutes les 10 images et à 540 ; appelé APRÈS `resource_checkpoint` à chaque point de contrôle ; erreur
d'écriture ignorée (sans effet sur l'encodage ni sur la classification des sorties). Comptage : 4 points de contrôle
avant la boucle puis 2 par image (vérifié contre h264_native, test p03).

## 2. Fonctions
| Bouton | État | Comportement |
|---|---|---|
| ▶ DÉMARRER | opérationnel (simulé) | contrôles préalables (ancres, PIN posé, manifeste, images) → PIN de réarmement (fenêtre masquée `show="*"`) → `real_auth.verify_owner_pin` → SEULEMENT alors `real_render_enabled=true` (journalisé via watch_settings) → `render_once.run()` (même séquence, aucune deuxième logique de rendu ; re-vérification par issue_arm_grant, PIN d'autorisation) → indicateur false dans TOUS les cas (`finally`) et moteur remis en STOP. Un seul rendu à la fois. |
| ■ ARRÊTER | opérationnel | toujours actif ; `engine.stop()` dans un fil séparé ; interrompt aussi une saisie de PIN en attente. |
| ⏸ PAUSE | grisé | infobulle « Non disponible : utilisez ARRÊTER ». |
| PROGRESSION | opérationnel | lit le `progress.json` le plus récent : barre %, image/540, écoulé, reste estimé. |
| 📊 ÉTAT | opérationnel | CPU, RAM, activité disque toutes les 2 s (fil séparé), état moteur, ligne `security_summary`. |
| 📜 HISTORIQUE | opérationnel, lecture seule | tentative (8 caractères), résultat, durée, cause (resource-stop.json) ; aucun jeton, empreinte ou secret. |
| 🎬 BIBLIOTHÈQUE : 👀 APERÇU / ✅ / ❌ | opérationnel | `os.startfile` ; statuts dans `bibliotheque.json` uniquement (jamais le journal de sécurité) ; REJETER ne supprime rien. |
| 🗑 SUPPRIMER | opérationnel | double confirmation ; uniquement `essais\console-locale\<32 hex>\trial.mp4` de la bibliothèque ; refus pour d894548…, approved-frames, journal, config, PREUVES, tout chemin hors moteur ; CORBEILLE de Windows (SHFileOperationW + FOF_ALLOWUNDO), jamais de suppression définitive. |
| 📦 LOT DE 5 | grisé | « Bientôt : nécessite plusieurs contenus approuvés ». |
| 📤 PUBLIER | grisé | « Publication non configurée » ; aucun code réseau. |
| ⚙ PARAMÈTRES | lecture seule | valeurs de policy.json avec explication simple. |
| MESSAGES | opérationnel | Information / Avertissement / Erreur, avec cause, valeurs et action recommandée ; jamais de PIN. |

Verrou : le tableau de bord ouvre le moteur (verrou OS du journal) ; si le verrou est pris → message « Le journal est
déjà utilisé par une autre fenêtre (Pilotage-A1, render_once…) » et aucune ouverture (test k01).
Fermeture de la fenêtre : ARRÊTER si un rendu tourne, indicateur false, moteur fermé.

## 3. Tests
- `test_tableau_de_bord.py` : essai 1 = 6 échecs (nettoyage des MP4 de test après le contrôle de fin ; sélection perdue
  après rafraîchissement ; validation du PIN par `<Return>` sur fenêtre cachée ; appel Tk depuis le fil de travail).
  Corrigés (`corriger_essai1.py`, remplacements exacts) ; essai 2 : **19/19 OK**. Sorties brutes : `tests\essai-1…`,
  `tests\essai-2…`.
  Couverture : t01 parcours complet (true pendant, false après, STOP, bibliothèque « à vérifier », PIN absent des
  messages/bibliothèque) ; t02 mauvais PIN → jamais true ; t03 refus avant tout PIN ; t04 un seul rendu ; s01 ARRÊTER à
  chaque étape (PIN 1, PIN 2, rendu) ; s02 ARRÊTER au repos ; l01–l04 bibliothèque, double confirmation, chemins
  protégés, SHFileOperationW + FOF_ALLOWUNDO ; p01–p03 progression ; u01–u04 interface (boutons, infobulles,
  paramètres, PIN masqué, réactivité < 0,3 s pendant un rendu simulé, fermeture pendant rendu → false + STOP) ; k01 verrou ;
  x01 aucune suite n'appelle main(), aucun module réseau.
- **Régression complète, une suite à la fois : 306/306, 0 échec, 0 ignoré** (18 suites, test_25 inclus ; RAM libre
  590–664 Mio). `tests\regression-complete\RESUME.txt` (c75af2ff…).
- **Mutations tableau de bord 7/7 détectées** (`tests\mutations-tdb.txt`, f007c049…) : indicateur non remis à false ;
  indicateur true avant vérification du PIN ; fermeture sans false ni ARRÊTER ; simple confirmation ; d894548
  supprimable ; suppression sans FOF_ALLOWUNDO ; PIN affiché en clair.
- Mutations A2e-3 rejouées : 5/5 (`tests\mutations-a2e3-rejeu.txt`).
- Note : message Tk « invalid command name …_tick » pendant une mutation (minuterie après destruction de la fenêtre
  d'un test volontairement cassé) ; sans effet.

## 4. RAM de l'interface et capture
`mesure_et_capture.py` (centre FACTICE, données de démonstration, aucun moteur ni journal) :
avant interface 27,3 Mio ; **interface 40,1 Mio, max 40,2 Mio sur 12 s** ; pic processus 51,7 Mio ; privé 24,4 Mio →
**sous l'objectif de 60 Mio** (`mesure-ram-interface.json`, b2ee0040…). Limite : le moteur réel (SQLite, mesures
Windows) ajoutera un peu de mémoire ; à mesurer lors du premier lancement par Billel.
Capture : `capture-tableau-de-bord-simule.png` (6e3278a3…, 1056×739, PrintWindow) — mode simulé, aucune vraie donnée.

## 5. Données réelles, MP4, indicateur
Comparaison avec la fin de la partie A (`etat\` vs `a2e-3-20261121\etat\`) : **identiques** — journal console-locale
`a7f4c20c…`, approved-frames 16 (`90b75141…`), MANIFESTE `3ac1d901…`, config\ (1 élément, 01:44:22),
%LOCALAPPDATA%\ViralAgent (2 éléments). **Dossier d894548… intact** (encoding-cc14…mp4 `1e678d51…` 168 120 o,
one-shot-trial, stop.signal). **real_render_enabled = false.**
Écart de méthode corrigé : ma première version du script d'état calculait l'empreinte combinée en minuscules et
comptait ViralAgent sans récursion, d'où deux écarts apparents ; aligné sur la méthode de la partie A, identique.
MP4 : 11 nouveaux, tous synthétiques des tests (essais\verrous-…, fixtures) ; 0 retiré ; aucun trial.mp4 ni
encoding-*.mp4 nouveau ; seul MP4 de console-locale = celui du dossier de preuve. Des `progress.json` de TEST existent
dans les dossiers temporaires de test sous essais\ (aucun dans console-locale).

## 6. Risques résiduels
1. Jamais exécuté sur la configuration réelle (par mission) : premier lancement réel = Billel, après contre-audit Terminator.
2. Python ne garantit pas l'effacement du PIN en mémoire (chaîne immuable) ; le PIN n'est ni affiché, ni journalisé, ni conservé dans un attribut.
3. Le tableau de bord écrit `real_render_enabled` (true puis false) : si le processus est tué brutalement pendant un rendu, l'indicateur peut rester true. Aucune remise à false automatique au démarrage suivant n'a été ajoutée ni testée dans cette mission (non vérifié). Une autorisation reste exigée (PIN + jeton à usage unique). À examiner par Terminator.
4. RAM critique 300 Mio toujours provisoire (partie A).
5. Progression estimée linéairement ; « reste » indicatif.
6. Raccourci du Bureau : à créer par Billel (`PROCEDURE-RACCOURCI.md`) ; aucune IA n'écrit hors de la copie.

## 7. Rapports
- `PREUVES\A2e-3-RAPPORT.md` : 222e93c6ec372e45f0203fb8a0d9ad7f18f22d682a0c4f8fb3c827024407c8f1 (67 345 o).
- Ce rapport : SHA dans le message de fin (un fichier ne peut contenir sa propre empreinte).

STOP.
