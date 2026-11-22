# VIRAL AGENT V1 — A2d : restauration de l'encodeur fa8c et test_25 — rapport (21/11/2026)

Décideur : Billel (feu vert A2d ; décision sur les anomalies de phase 0) · Coordinateur : Akira · Audit A2d : Terminator
(aucun 🔴) · Exécutant : Claude Code
Copie : `C:\dev\viral-agent-eco-20261120` · Preuves : `PREUVES\a2d-20261121\` · Référence : A2b-RAPPORT.md `873d4b9c…084a` (vérifié)

**Aucun rendu réel : real_render_enabled = false ; modes h264-render-once et h264-check JAMAIS lancés ; aucun MP4 produit
par un encodeur. Encodeur de l'original jamais lancé. Aucun accès au PIN, au code de secours, à config\ ni aux ancres
réelles ; configure_pin.py et Pilotage-A1 jamais lancés ; aucune écriture dans le Journal. MANIFESTE.json et
approved-frames NON restaurés. Aucun commit ni push. Toutes les sorties dans la copie.**

## 0. Phase 0 et anomalies (STOP, puis décision de Billel)
- Conformes : référence A2b ; indicateurs false ; encode-block-puzzle.py absent ; zip `4a8cac97…b963`.
- Anomalie 1 signalée : config\ (1 élément), %LOCALAPPDATA%\ViralAgent (2 éléments) et le journal console-locale
  (`cec8c37c…` → `0dd44fe6…`) modifiés à 01:44:22, après A2b. **Décision de Billel** : c'est lui (étape A2c :
  configure_pin.py set puis security_status.py, IA fermées, Pilotage-A1 non lancé). Nouvel état de référence ; données
  RÉELLES et INTOUCHABLES : seuls SHA du journal, nombre d'éléments et dates relevés, avant et après.
- Anomalie 2 signalée : 143 .mp4 préexistants (fichiers synthétiques de test). **Décision : option (a)** — aucun MP4
  produit par un encodeur ou un rendu réel ; tout nouveau MP4 doit être un fichier synthétique de test sous essais\.

## 1. Restauration de l'encodeur
- Extraction depuis `VIRAL-AGENT-INTEGRAL.zip`, entrée `Viral-Agent-verrous-byq4a9q2/encode-block-puzzle.py`, zip ouvert en
  lecture seule par un script conservé (`extraire_encodeur.py`), dans `PREUVES\a2d-20261121\extraction-temporaire\`,
  **supprimé ensuite**.
- SHA de l'entrée (en mémoire) = SHA du fichier extrait = SHA du fichier copié à la racine =
  **`fa8c5dc5135df7e96aea559f2d3d146f9e34fd8b992171fd496c3fba4bc4969e`** (4 762 octets). Contenu non modifié.
- Zip : `4a8cac97a1bfc48ee558f48da0a24a694f3837ea1afd6d2c6174772c52ddb963` avant et après, date inchangée (19/11 14:43:39).
- Relecture du code avant toute exécution : `h264-validate-output` → `validation_entry()` : ni écrivain, ni encodeur
  (seule une validation d'un `trial.mp4` existant) ; sans `approved-frames` ni manifeste → `SystemExit(71)` ;
  `decoded.json` n'est écrit qu'après une validation réussie.

## 2. test_25 (test_quiz_guards.py, plan A1.2a § 8)
Diff (seul test_25 modifié, +5 −1 ; SHA `56da3abe…43b2` → `1d93aa83…da5d`) :
```diff
     def test_25_production_decoder_worker_rejects_unapproved_inputs(self):
+        import worker_tree
         from worker_tree import FixtureTree
         folder=self.root/uuid.uuid4().hex;folder.mkdir()
         (folder/"one-shot-trial").touch()
-        tree=FixtureTree(folder,"h264-validate-output")
+        # A2d (plan A1.2a § 8) : garanties VA-014 conservées, puis ticket « engine » lié au dossier unique du test.
+        with self.assertRaises(ValueError):worker_tree.test_ticket(folder,"h264-validate-output")
+        with self.assertRaisesRegex(PermissionError,"required"):FixtureTree(folder,"h264-validate-output")
+        tree=FixtureTree(folder,"h264-validate-output",ticket=worker_tree.engine_ticket(folder,"h264-validate-output",folder.name))
```
Assertions existantes inchangées (processus terminé, code 71, aucun decoded.json). Identité de tentative :
`folder.name` (32 caractères hexadécimaux, dossier unique du test).
**Résultat : test_25 EXÉCUTÉ et RÉUSSI** — seul (`tests\test_25-seul.txt`, 0,6 s, aucun MP4 créé) et dans la suite
« verrous » complète (26/26).

## 3. Régression (une suite à la fois ; `tests\apres-A2d\`)
| Suite | Lancés | Réussis | Durée | RAM libre avant → après |
|---|---|---|---|---|
| Pilotage | 18 | 18 | 16,4 s | 329 → 381 Mio |
| Finalisation | 11 | 11 | 8,6 s | 379 → 395 Mio |
| « Échecs » | 14 | 14 | 11,6 s | 397 → 393 Mio |
| **« Verrous » COMPLETS (test_25 inclus)** | **26** | **26** | 7,3 s | 395 → 402 Mio |
| VA-001 | 2 | 2 | 2,7 s | 403 → 406 Mio |
| Mode économique | 20 | 20 | 21,4 s | 406 → 408 Mio |
| VA-009 | 12 | 12 | 5,8 s | 409 → 401 Mio |
| E1 PAUSE | 5 | 5 | 7,8 s | 403 → 411 Mio |
| A1 | 24 | **23** | 19,3 s | 411 → 411 Mio |
| A1.1 | 13 | 13 | 10,2 s | 412 → 418 Mio |
| A1.2b | 47 | 47 | 45,4 s | 418 → 472 Mio |
| A1.2c-1 | 19 | 19 | 36,7 s | 472 → 470 Mio |
| A1.2c-2 | 14 | **13** | 2,7 s | 470 → 463 Mio |
| A1.2c-3 | 17 | 17 | 4,8 s | 463 → 468 Mio |
| A2b | 10 | **9** | 5,0 s | 469 → 462 Mio |
**Total : 252 lancés, 249 réussis, 3 ÉCHOUÉS, 0 ignoré.** RAM libre 329–472 Mio, nettement sous le seuil de 1 024 Mio
exigé avant tout rendu réel.

### Les 3 échecs — anomalie à décider par Billel (non corrigée)
| Test | Assertion en échec |
|---|---|
| test_a1_auth.py `test_t04_injected_stdin_commands_without_pin_script_launched_controller` (l. 119) | `assertFalse(owner_pin.DEFAULT_STORE.exists())` — « aucun PIN personnel n'est configuré » |
| test_a1_2c2.py `test_r02_same_real_anchors_no_write` (l. 197) | `assertFalse(before)` — %LOCALAPPDATA%\ViralAgent ne doit pas exister |
| test_a2b.py `test_s09_readonly_anchor_b` (l. 162) | `assertFalse(anchors.REAL_B_DIR.exists())` |
Cause : ces trois tests supposaient qu'AUCUNE configuration réelle n'existe (simple test d'existence d'un chemin, aucun
contenu lu). Depuis la configuration réelle de Billel (01:44:22), c'est faux. **Ce ne sont pas des régressions d'A2d**
(A2d n'a touché ni ces fichiers ni ces données). Conséquence : dans t04, la suite du test (contrôleur `--ui-fixture`
lancé par script, commandes injectées) **n'a pas été exécutée** ; elle reste non vérifiée tant que le test n'est pas adapté.
Proposition (à autoriser) : remplacer ces trois « absence » par « état INCHANGÉ pendant le test » (existence, nombre
d'éléments et dates relevés avant et après, sans lecture du contenu). Fichiers concernés : test_a1_auth.py,
test_a1_2c2.py, test_a2b.py — hors des fichiers autorisés en A2d.

## 4. MP4 (option a)
- Avant : 143 ; après : 154 ; **11 nouveaux, tous sous essais\** (10 dans des dossiers `essais\verrous-*`, 1 dans
  `essais\<test>\<tentative>\`).
- Noms : positive-fixture, audio-fixture, external-fixture, witness-input, damaged-samples, truncated, wrong-codec,
  wrong-269, wrong-270, wrong-539 (créés par `tiny_file()` de test_quiz_guards.py, à partir de fixture_mp4.py) et
  `fixture.mp4` (copie de witness-input.mp4, test_quiz_guards.py l. 298) — **tous synthétiques**.
- **0 trial.mp4 ou encoding-*.mp4 ; 0 dans output\ ; 0 hors d'essais\.** Inventaires : `etat\mp4-avant.txt`, `etat\mp4-apres.txt`.

## 5. Données réelles et intégrité
- `essais\console-locale\simulation.sqlite` : `0dd44fe6…04f7` avant ET après ; config\ : 1 élément, créé et modifié
  2026-11-21T01:44:22, avant et après ; %LOCALAPPDATA%\ViralAgent : 2 éléments, mêmes dates, avant et après
  (`etat\donnees-reelles-avant.txt` / `-apres.txt` : **identiques**). Aucun contenu lu.
- Journal Windows : non lu (décision de Billel).
- eco_config.json identique (false/false) ; MANIFESTE.json et approved-frames absents (non restaurés).
- Inventaire (config\ exclu) : modifié test_quiz_guards.py ; créé encode-block-puzzle.py ; 1 058 fichiers sous essais\
  (dossiers temporaires de test) ; 0 disparu. Original, sauvegarde (zip inclus), finalisation, DARKMATTER inchangés ;
  C:\dev\CLAUDE.md / AGENTS.md `25438eb0…`.

## 6. Classement
- 🔴 **Bloquant pour déclarer la régression complète** : 3 tests en échec (§ 3). Scénario concret : t04 ne vérifie plus
  qu'un contrôleur lancé par script avec des commandes injectées ne délivre aucune autorisation — cette garantie n'est
  plus prouvée par la campagne. Aucun danger créé, mais une preuve manquante. Correction proposée, non appliquée :
  attente de l'accord de Billel.
- 🟡 V2 : RAM libre très basse (≈ 330–470 Mio) ; un rendu réel serait refusé en l'état (seuil 1 024 Mio).
- 🟡 V2 : la suite « verrous » crée des MP4 synthétiques à chaque passage (≈ 11), jamais nettoyés.

**STOP.** Contre-audit de Terminator. Accord de Billel requis pour l'adaptation des 3 tests.

---

## 7. Complément (décision de Billel) : correction des 3 tests et nouvelle régression
**Contre-audit Terminator** : A2d conforme ; les 3 échecs ne sont pas des régressions. **Autorisation de Billel** :
corriger UNIQUEMENT ces 3 tests ; aucune autre ligne ; aucun accès au contenu de config\, de %LOCALAPPDATA%\ViralAgent,
du journal console-locale ni du Journal Windows ; t04 reste en mode `--ui-fixture`.

**Corrections** (copies « avant » : `avant-correction-3-tests\`) :
- t04 (test_a1_auth.py) : « config\owner_pin.json absent » → **état de config\ INCHANGÉ** pendant le test (existence,
  nombre d'éléments, dates de modification ; aucun contenu lu) ; message attendu « Aucun PIN » **ou** « fichier du PIN
  non enregistré » ; vérifications essentielles conservées : **STOP verrouillé, real_authorization False**, aucune
  demande en attente. Le contrôleur reste en `--ui-fixture` (journal de test).
  Note : en mode `--ui-fixture`, le moteur garde le chemin par défaut du fichier du PIN ; avec un journal de test neuf,
  `pin_store_status` ne teste que son **existence** (« non enregistré ») et le refus intervient avant tout
  `owner_pin.load` : le contenu n'est jamais lu (code inchangé, constat).
- r02 (test_a1_2c2.py) et s09 (test_a2b.py) : « %LOCALAPPDATA%\ViralAgent absent » → **état INCHANGÉ** (même relevé).
- Lignes : test_a1_auth.py +6 −2 ; test_a1_2c2.py +3 −2 ; test_a2b.py +3 −1. Aucun autre fichier modifié depuis la
  première partie (contrôle SHA, hors essais\ : uniquement ces 3 fichiers).

### test_a1_auth.py (`8056e3880eb9f8f2a583e7ffa53081e78f36e2cfbbad33af322dd4a3f251cc5a` → `19c4b565208deb089f5222f2bc293672f3b4a36d71ebf449cbb2871078954a54`)
```diff
diff --git a/C:/dev/viral-agent-eco-20261120/PREUVES/a2d-20261121/avant-correction-3-tests/test_a1_auth.py "b/C:\\dev\\viral-agent-eco-20261120\\test_a1_auth.py"
index e33040c..faf1423 100644
--- a/C:/dev/viral-agent-eco-20261120/PREUVES/a2d-20261121/avant-correction-3-tests/test_a1_auth.py
+++ "b/C:\\dev\\viral-agent-eco-20261120\\test_a1_auth.py"
@@ -116,7 +116,10 @@ class PinAndController(Base):
 
     def test_t04_injected_stdin_commands_without_pin_script_launched_controller(self):
         """Contrôleur lancé directement par un script, commandes injectées sur l'entrée : aucune autorisation."""
-        self.assertFalse(owner_pin.DEFAULT_STORE.exists())          # aucun PIN personnel n'est configuré
+        # A2d : une configuration réelle peut exister ; son état (existence, nombre d'éléments, dates) doit rester
+        # INCHANGÉ pendant le test, sans lecture de contenu. Le contrôleur reste en mode --ui-fixture.
+        etat = lambda p: (p.exists(), len(list(p.rglob("*"))) if p.is_dir() else None, sorted(x.stat().st_mtime_ns for x in [p, *p.rglob("*")]) if p.exists() else None)
+        config_avant = etat(owner_pin.DEFAULT_STORE.parent)
         py = sys.executable
         proc = subprocess.Popen([py, "-IBS", "-X", "utf8", str(HERE / "pipe_controller.py"), "--ui-fixture"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
@@ -140,13 +143,14 @@ class PinAndController(Base):
             send("authorize")                                       # sans PIN
             send("arm")                                             # A1.1 M2 : réarmement sans PIN
             send("arm " + WRONG)                                    # réarmement avec un PIN, aucun PIN configuré
-            v = view(lambda v: "Aucun PIN" in v["reason"])
+            v = view(lambda v: "Aucun PIN" in v["reason"] or "fichier du PIN non enregistré" in v["reason"])
             send("confirm " + "0" * 32)                             # confirmation inventée
             time.sleep(1.5)
             v = view(lambda v: True)
             self.assertEqual(v["status"], "STOP verrouillé"); self.assertFalse(v["real_authorization"])
             self.assertEqual(v["pending"], "")
             send("close"); proc.wait(15)
+            self.assertEqual(etat(owner_pin.DEFAULT_STORE.parent), config_avant)   # config\ inchangé
         finally:
             if proc.poll() is None: proc.kill()
             for s in (proc.stdin, proc.stdout):
```

### test_a1_2c2.py (`6f6a9d3b6f2e57c84c3d9ae749bf52a232367ccf2df9def233da9f43c4867bd2` → `4292b863dcc4f1629d6eb03885eed98820d96818e63f3d5e29f80c3d7e293187`)
```diff
diff --git a/C:/dev/viral-agent-eco-20261120/PREUVES/a2d-20261121/avant-correction-3-tests/test_a1_2c2.py "b/C:\\dev\\viral-agent-eco-20261120\\test_a1_2c2.py"
index 1b0cb24..d6c0556 100644
--- a/C:/dev/viral-agent-eco-20261120/PREUVES/a2d-20261121/avant-correction-3-tests/test_a1_2c2.py
+++ "b/C:\\dev\\viral-agent-eco-20261120\\test_a1_2c2.py"
@@ -188,13 +188,14 @@ class RealAnchors(unittest.TestCase):
             with patch.object(anchors, "REAL_B_AUTHORIZED", False):
                 with self.assertRaisesRegex(Blocked, "REAL_B_AUTHORIZED"): anchors.real_anchors("console-locale")
     def test_r02_same_real_anchors_no_write(self):
-        before = anchors.REAL_B_DIR.exists()
+        etat = lambda p: (p.exists(), len(list(p.rglob("*"))) if p.is_dir() else None, sorted(x.stat().st_mtime_ns for x in [p, *p.rglob("*")]) if p.exists() else None)   # A2d : existence, nombre d'éléments, dates (aucun contenu lu)
+        before = etat(anchors.REAL_B_DIR)
         with Armed():
             a1, a2 = anchors.real_anchors("console-locale"), anchors.real_anchors("console-locale")
         expected = Path(os.environ["LOCALAPPDATA"]) / "ViralAgent" / "console-locale" / "anchor-b.json"
         self.assertEqual(a1.b.path, expected.resolve()); self.assertEqual(a1.b.path, a2.b.path)
         self.assertIsInstance(a1.c, EL.WindowsEventLog); self.assertIsInstance(a2.c, EL.WindowsEventLog)
-        self.assertEqual(anchors.REAL_B_DIR.exists(), before); self.assertFalse(before)       # rien créé
+        self.assertEqual(etat(anchors.REAL_B_DIR), before)                                     # état inchangé
         self.assertFalse(anchors.real_anchors_armed())
     def test_r03_main_functions_wired_statically(self):
         cp = (HERE / "configure_pin.py").read_text(encoding="utf-8")
```

### test_a2b.py (`d291c1d1be96fd455fa2da98b6771f17f716cf7c5a6a51c1e4eb47bf3986d622` → `6d78192f63c15523b0e5ad63bbe5a6ddd29716ef657ba0c072f1a1bf6661daa5`)
```diff
diff --git a/C:/dev/viral-agent-eco-20261120/PREUVES/a2d-20261121/avant-correction-3-tests/test_a2b.py "b/C:\\dev\\viral-agent-eco-20261120\\test_a2b.py"
index 2425e3a..6f57917 100644
--- a/C:/dev/viral-agent-eco-20261120/PREUVES/a2d-20261121/avant-correction-3-tests/test_a2b.py
+++ "b/C:\\dev\\viral-agent-eco-20261120\\test_a2b.py"
@@ -152,6 +152,8 @@ class Status(AB):
             self.assertEqual(SS.main(argv, root=self.root, out=out.append), 2); self.assertIn("Usage", out[0])
 
     def test_s09_readonly_anchor_b(self):
+        etat = lambda p: (p.exists(), len(list(p.rglob("*"))) if p.is_dir() else None, sorted(x.stat().st_mtime_ns for x in [p, *p.rglob("*")]) if p.exists() else None)   # A2d : existence, nombre d'éléments, dates (aucun contenu lu)
+        reel_avant = etat(anchors.REAL_B_DIR)
         b = anchors.ReadOnlyAnchorB(self.Bpath)
         with self.assertRaisesRegex(Blocked, "read-only"): b.write({"x": 1})
         self.assertFalse(self.Bpath.exists())
@@ -159,7 +161,7 @@ class Status(AB):
         self.assertFalse(anchors.real_anchors_armed())
         with self.assertRaisesRegex(Blocked, "read-only"): real.write({"x": 1})
         with self.assertRaisesRegex(Blocked, "config"): anchors.ReadOnlyAnchorB(HERE / "config" / "b.json")
-        self.assertFalse(anchors.REAL_B_DIR.exists())
+        self.assertEqual(etat(anchors.REAL_B_DIR), reel_avant)                                  # état inchangé
         with self.assertRaises(Blocked): anchors.Anchors(b, self.C).b.write({})
 
     def test_s10_tool_never_uses_engine_or_writers(self):
```

**Nouvelle régression** (`tests\apres-correction-3-tests\`, une suite à la fois) — **252/252 réussis, 0 échoué,
0 ignoré**, dont « verrous » complets 26/26 (test_25 inclus), A1 24/24, A1.2c-2 14/14, A2b 10/10. RAM libre 326–520 Mio
(sous le seuil de 1 024 Mio exigé avant tout rendu réel).

**MP4 (option a)** : avant 154, après 165 ; **11 nouveaux, tous synthétiques** (mêmes noms qu'en § 4 : fixtures de
test_quiz_guards.py / fixture_mp4.py) ; **0 hors d'essais\ ; 0 dans output\ ; 0 trial.mp4 ou encoding-*.mp4**
(`etat\mp4-avant-2.txt`, `etat\mp4-apres-2.txt`).

**Données réelles** : console-locale `0dd44fe6…04f7` ; config\ 1 élément ; %LOCALAPPDATA%\ViralAgent 2 éléments ;
dates 2026-11-21T01:44:22 — **identiques** avant et après cette campagne ET identiques à la première photo A2d
(`etat\donnees-reelles-avant-2.txt` / `-apres-2.txt`). Aucun contenu lu ; Journal Windows non lu.

**Classement mis à jour** : le 🔴 du § 6 est **levé** (252/252, t04 de nouveau exécuté en entier). Restent 🟡 V2 :
RAM libre basse ; MP4 synthétiques non nettoyés.

**STOP.** Contre-audit de Terminator.