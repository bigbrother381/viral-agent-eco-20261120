# VIRAL AGENT V1 — A2e-1 : installation du manifeste et des 16 images approuvées — rapport (21/11/2026)

Décideur : Billel (approbation éditoriale B1 du quiz « Vice City or Leonida: Which One Is the State? » pour un PREMIER
RENDU DE TEST, sans publication ; feu vert A2e-1) · Audit A2e : Terminator · Exécutant : Claude Code
Copie : `C:\dev\viral-agent-eco-20261120` · Preuves : `PREUVES\a2e-1-20261121\` · Référence : A2d-RAPPORT.md `df5fde1d…a90b` (vérifié)

**Aucun rendu : real_render_enabled = false ; h264-render-once et h264-check jamais lancés ; Pilotage-A1 jamais lancé ;
configure_pin.py jamais lancé ; aucun accès au PIN, au code de secours ni au contenu des données de sécurité. Images et
manifeste copiés À L'IDENTIQUE ; aucune autre image. Aucun commit ni push. Sorties dans la copie.**

## 0. Phase 0 (lecture seule)
- Référence A2d `df5fde1d…` et zip `4a8cac97a1bfc48ee558f48da0a24a694f3837ea1afd6d2c6174772c52ddb963` conformes.
- MANIFESTE.json absent de la racine ; `essais\console-locale\approved-frames` absent.
- real_render_enabled = false, diagnostic_h264_enabled = false.
- Données réelles (`etat\donnees-reelles-avant.txt`) : console-locale `0dd44fe6…04f7` (contenu : simulation.sqlite,
  .owner.lock) ; config\ 1 élément, créé/modifié 2026-11-21T01:44:22 ; %LOCALAPPDATA%\ViralAgent 2 éléments, mêmes dates.
- Emplacements exigés par le moteur, vérifiés dans le code : `quiz_guards.MANIFEST = <copie>\MANIFESTE.json` ;
  `MANIFEST_SHA = 3ac1d901…` ; `pin_poses` exige EXACTEMENT les 16 noms de `quiz_guards.NAMES`, chacun au SHA du
  manifeste, PNG 1080×1920 ; le rendu réel lit `<dossier de tentative>\..\approved-frames` (= console-locale\approved-frames).

## 1. Extraction et installation
- Script en lecture seule `extraire_images.py` : zip ouvert en lecture, entrées
  `Viral-Agent-GTA6-preparation-mwnadm43/MANIFESTE.json` et `…/frames-a-valider/frame-NNN.png`, extraites dans
  `PREUVES\a2e-1-20261121\extraction-temporaire\` (**supprimé ensuite**). Zip identique avant/après (SHA et date 2026-11-19T14:43:39).
- Copie à l'identique vers `MANIFESTE.json` (racine) et `essais\console-locale\approved-frames\` (16 fichiers).

| Fichier | SHA attendu (manifeste) | SHA installé | Résultat |
|---|---|---|---|
| MANIFESTE.json | `3ac1d901329ed9c2b2ed9f8845d1f484023232fe243673f74829ad0b4924aada` (= quiz_guards.MANIFEST_SHA) | `3ac1d901329ed9c2b2ed9f8845d1f484023232fe243673f74829ad0b4924aada` | identique |
| frame-000.png | `f57d7c1a6f882bd7dcf30b3d1896bde3bcadfcf27615d6b0212fec81f4b8f3dd` | `f57d7c1a6f882bd7dcf30b3d1896bde3bcadfcf27615d6b0212fec81f4b8f3dd` | identique |
| frame-003.png | `802c3a2dde04c33c28612c21886cdf4aa15e034fbce9741254158dcbc5d9b056` | `802c3a2dde04c33c28612c21886cdf4aa15e034fbce9741254158dcbc5d9b056` | identique |
| frame-006.png | `71179e75c36b8b10d1e20f71afa372e95b15322b644251ea78f5ae71830e230e` | `71179e75c36b8b10d1e20f71afa372e95b15322b644251ea78f5ae71830e230e` | identique |
| frame-009.png | `26e2b9265ff67d3bba81150f8a865aa034d72b48493876bd737513cf6627f81b` | `26e2b9265ff67d3bba81150f8a865aa034d72b48493876bd737513cf6627f81b` | identique |
| frame-090.png | `5199f623fd9c5f5e7ecfe43ab0113a544038075e3afa28cb34c6dd0417274309` | `5199f623fd9c5f5e7ecfe43ab0113a544038075e3afa28cb34c6dd0417274309` | identique |
| frame-093.png | `374284c34b4a877a8a097efeb27cb12b6c81307883a602e561c65b08bbe60cbf` | `374284c34b4a877a8a097efeb27cb12b6c81307883a602e561c65b08bbe60cbf` | identique |
| frame-096.png | `7f015c379addfea8d476a720cd19524db4b81d0f6788cfc402c75b0bc19a7157` | `7f015c379addfea8d476a720cd19524db4b81d0f6788cfc402c75b0bc19a7157` | identique |
| frame-099.png | `9cc4652126b63642453a5cf4ff596666addbbb173756e89937ab2982d83ca912` | `9cc4652126b63642453a5cf4ff596666addbbb173756e89937ab2982d83ca912` | identique |
| frame-270.png | `ad5d9d9d9bfce4a1395ce350eca7f12e145a344fe4f952930ca5a101c2413163` | `ad5d9d9d9bfce4a1395ce350eca7f12e145a344fe4f952930ca5a101c2413163` | identique |
| frame-273.png | `05131b9cafc6f6d376be16d543e64a1caa9b03a756964a7acd23d2fc981335f4` | `05131b9cafc6f6d376be16d543e64a1caa9b03a756964a7acd23d2fc981335f4` | identique |
| frame-276.png | `3696812f738b2c9974f85a9896c951ddf93d1b9219d2e31ac26d8c72dad9e950` | `3696812f738b2c9974f85a9896c951ddf93d1b9219d2e31ac26d8c72dad9e950` | identique |
| frame-279.png | `2839fa6647e8012c6a4a897d8c5fe6545e5c6abd4bc445526a64170c0936ffe0` | `2839fa6647e8012c6a4a897d8c5fe6545e5c6abd4bc445526a64170c0936ffe0` | identique |
| frame-390.png | `ada9c47e5016b24b8c93d5fb5b85aa52a10227c4ee401cddae6495ef9fb8711b` | `ada9c47e5016b24b8c93d5fb5b85aa52a10227c4ee401cddae6495ef9fb8711b` | identique |
| frame-393.png | `d8eadcb1819b719aeea66f03505f4aeaa2bb176c6a938960bbb515ec4f9f4211` | `d8eadcb1819b719aeea66f03505f4aeaa2bb176c6a938960bbb515ec4f9f4211` | identique |
| frame-396.png | `56a59e22622cecf9a3b1f93562a5f870aa5b1531239da1627bbf965106f5aa73` | `56a59e22622cecf9a3b1f93562a5f870aa5b1531239da1627bbf965106f5aa73` | identique |
| frame-399.png | `9df67fe36505b4c96bc42e3a9824897de0517c636df5399bc4dd821595f5623e` | `9df67fe36505b4c96bc42e3a9824897de0517c636df5399bc4dd821595f5623e` | identique |

SHA zip = SHA manifeste pour les 16 images (`tests\extraction.txt`) ; SHA installé = SHA manifeste (`tests\installation.txt`).
`approved-frames` contient EXACTEMENT 16 éléments, les 16 noms attendus, rien d'autre.

## 2. Contrôle à blanc sans rendu (`tests\controle-pin-poses.txt`)
`quiz_guards.pin_poses(essais\console-locale\approved-frames, MANIFESTE.json, MANIFEST_SHA)` en lecture seule :
**RÉUSSI** — 16 poses verrouillées (0, 3, 6, 9, 90, 93, 96, 99, 270, 273, 276, 279, 390, 393, 396, 399) ; noms = NAMES ;
les 17 fichiers ont le même SHA avant et après le contrôle. Aucun moteur, aucun encodeur, aucun écrivain.

## 3. Régression (une suite à la fois ; `tests\apres-A2e-1\`)
**252/252 réussis, 0 échoué, 0 ignoré**, dont « verrous » complets 26/26 (test_25 inclus). RAM libre 457–512 Mio.

## 4. MP4 (option a) et données réelles
- MP4 : 165 → 176 ; **11 nouveaux, tous synthétiques** (fixtures de test_quiz_guards.py / fixture_mp4.py, mêmes noms qu'en
  A2d), tous dans des dossiers temporaires sous essais\ ; **0 dans console-locale, 0 dans output\, 0 hors d'essais\,
  0 trial.mp4 / encoding-*.mp4**.
- console-locale : `0dd44fe6…04f7` **inchangé** (contenu lu : aucun ; seul ajout dans le dossier : `approved-frames`,
  autorisé) ; config\ et %LOCALAPPDATA%\ViralAgent : nombre d'éléments et dates **inchangés**.
- real_render_enabled = false ; diagnostic_h264_enabled = false.
- Inventaire : aucun fichier existant modifié par A2e-1 (les 3 tests différents de l'inventaire A2d sont ceux de la
  2e partie d'A2d, déjà rapportés) ; ajouts : MANIFESTE.json et les 16 images ; 0 disparu. Original, sauvegardes
  (zip inclus), finalisation, DARKMATTER inchangés ; C:\dev\CLAUDE.md / AGENTS.md `25438eb0…`.

## 5. Classement
- Aucun 🔴.
- 🟡 **Avant le premier rendu** : RAM libre ≈ 457–512 Mio, **sous le seuil de 1 024 Mio** exigé avant d'admettre un
  rendu (et 1,25 Gio stables pendant 60 s) ; le rendu sera refusé tant que la mémoire n'est pas libérée.
- 🟡 V2 : les images installées dans console-locale ne sont pas protégées contre une modification par un programme du
  même compte ; `pin_poses` le détectera (SHA) et refusera le rendu — détection, pas protection.
- 🟡 V2 : MP4 synthétiques des tests jamais nettoyés.

**STOP.** Contre-audit de Terminator.