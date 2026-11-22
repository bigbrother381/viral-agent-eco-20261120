# VIRAL AGENT V1 — A2e-2 : lanceur local render_once.py — rapport (21/11/2026)

Décideur : Billel (feu vert A2e-2 ; décision : remise automatique de real_render_enabled à false en fin d'essai = OUI) ·
Contre-audit préalable : Terminator · Exécutant : Claude Code
Copie : `C:\dev\viral-agent-eco-20261120` · Preuves : `PREUVES\a2e-2-20261121\` · Référence : A2e-1-RAPPORT.md `5b9df2d8…bb39` (vérifié)

**render_once.py n'a JAMAIS été lancé sur la configuration réelle (premier usage : Billel). Aucun rendu réel ; modes
h264-render-once et h264-check jamais lancés ; Pilotage-A1 et configure_pin.py jamais lancés ; aucun accès au PIN, au
code de secours ni au contenu des données de sécurité ; moteur, Pilotage, encodeur, images et manifeste NON modifiés.
Aucun commit ni push. Sorties dans la copie.**

## 0. État initial
- Référence A2e-1 conforme ; real_render_enabled = false.
- **Écart de méthode signalé** : `render_once.py` a été écrit AVANT le relevé de l'inventaire « avant ». Le relevé l'exclut
  explicitement ; il confirme que rien d'autre n'a bougé depuis A2e-1 (seuls écarts par rapport à l'inventaire A2d : les
  3 tests de la 2e partie d'A2d et les 17 fichiers d'A2e-1 ; 0 disparu).
- Données réelles (métadonnées seulement) : console-locale `0dd44fe6…04f7` ; approved-frames 16 fichiers (SHA combiné
  `90b75141…240b`) ; MANIFESTE.json `3ac1d901…` ; config\ 1 élément, %LOCALAPPDATA%\ViralAgent 2 éléments (01:44:22).

## 1. Fichiers créés (aucun fichier existant modifié)
| Fichier | SHA-256 | Lignes |
|---|---|---|
| render_once.py | `98d1ea709dad2f5cb8a3951b69b40078b6026f7f194c9dbbdc9ae1dad5c8d727` | 160 |
| test_a2e2.py | `5e45c609f4a68fd63e39a4d09af392f9b99d2ea97ad950796b3133067e4f8f18` | 228 |
Inventaire après : 0 modifié, 2 créés, 0 disparu ; 1 764 fichiers sous essais\ (dossiers temporaires de test ; **0 dans
console-locale**).

## 2. render_once.py
Usage (Billel seul, IA fermées, Pilotage-A1 fermé) : `python -IBS render_once.py console-locale`.
- `run(argv, *, engine_factory, ui, meter, clock, sleep)` injectable ; `main()` : refuse tout autre essai,
  `anchors.arm_real_anchors()` puis `anchors.real_anchors("console-locale")`, `WindowsMeter`, `Engine(...,
  initialize=False, anchors=real)` (le verrou OS refuse si un contrôleur tourne).
- Ordre : 1) contrôles préalables AVANT toute saisie (real_render_enabled ; ancres conformes ; fichier du PIN conforme ;
  SHA de MANIFESTE.json = MANIFEST_SHA ; `pin_poses` sur approved-frames) → 2) PIN masqué → `issue_arm_grant` →
  `rearm` → 3) `new_cycle` → 4) `observe` en boucle, RAM affichée toutes les 5 s, abandon après 10 min → 5) second PIN
  masqué → `issue_render_grant(pin, cid, manifest=MANIFEST_SHA)` → 6) `render_h264(cid, tentative, jeton)` une fois →
  7) chemin `essais\console-locale\<tentative>\trial.mp4` et SHA-256 affichés ; rien copié ni publié.
- Ctrl+C → `engine.stop()`, code 130. `finally` : `recovery._flags_false` (real_render_enabled ET
  diagnostic_h264_enabled à false ; n'écrit jamais true) puis `engine.close()`.
- PIN : `getpass` ; jamais affiché, journalisé ni passé en argument ; variables remises à None après usage.
- Codes : 0 vidéo produite · 1 refus/abandon · 2 usage refusé · 130 Ctrl+C.

## 3. Tests (`test_a2e2.py`, 15 tests)
Moteur de TEST réel (journal, ancres B/C, PIN et réglages de test) ; manifeste et 16 images SYNTHÉTIQUES de test
(`quiz_guards.MANIFEST` / `MANIFEST_SHA` remplacés) ; mesure simulée ; `render_h264` SIMULÉ (aucun encodeur, aucun
fichier vidéo ; SHA du MP4 simulé). Aucun accès aux vraies données ; faux advapi32 de garde.
| Exigence | Test | Constat |
|---|---|---|
| Ordre exact, une seule vidéo | a01 | arm → rearm → new_cycle → observe → issue_render_grant → render_h264 ×1 ; jeton 64 hex, tentative 32 hex ; chemin et SHA affichés ; 2 saisies de PIN |
| Indicateur false / ancres / fichier PIN / manifeste / image manquante → refus AVANT toute saisie | p01–p05 | aucun PIN demandé, aucun réarmement, aucun rendu |
| Autre essai | p06 | code 2, moteur jamais ouvert |
| Mauvais PIN au réarmement / à l'autorisation | k01, k02 | refus ; compteur `pin_guard` = 1 ; aucun rendu |
| RAM insuffisante 10 min | r01 | abandon après 600 s ; aucune autorisation ni rendu ; RAM affichée toutes les 5 s |
| Ctrl+C à chaque étape (2 saisies + 6 appels) | i01 | `stop()` appelé, code 130, aucun rendu après, contrôleur en STOP |
| Remise à false dans tous les cas (succès, échec, exception, Ctrl+C) | f01, i01, a01, p01–p05, k01, k02, r01 | false/false à chaque fois |
| L'outil n'écrit jamais true | f02 | |
| PIN de test absent de toutes les sorties | a01, k01, k02, i01, f01 | |
| Aucune suite n'appelle render_once.main() (arbre syntaxique) ; câblage de main() | s01, s02 | |
**Mutations** (`tests\mutations-A2e2.txt`) — **6/6 détectées** : réarmement sauté (a01) ; autorisation sautée (a01) ;
indicateur ignoré (p01) ; RAM ignorée (r01) ; pas de remise à false (a01, f01) ; PIN affiché (a01).

## 4. Régression (une suite à la fois ; `tests\apres-A2e-2\`)
**267/267 réussis** (252 + 15), 0 échoué, 0 ignoré ; « verrous » complets 26/26 (test_25 inclus). RAM libre 408–483 Mio.

## 5. Données réelles, MP4, indicateur
- Données réelles **identiques** avant/après (`etat\donnees-reelles-*.txt`) : console-locale `0dd44fe6…` ; approved-frames
  16 fichiers `90b75141…` ; MANIFESTE.json `3ac1d901…` ; config\ et %LOCALAPPDATA%\ViralAgent inchangés. Aucun contenu lu.
- MP4 : 176 → 187 ; **11 nouveaux, tous synthétiques**, sous essais\ ; 0 dans console-locale, 0 dans output\, 0 hors
  d'essais\, 0 trial.mp4 / encoding-*.mp4.
- real_render_enabled = false, diagnostic_h264_enabled = false. Original, sauvegardes, finalisation, DARKMATTER inchangés.

## 6. Classement
- Aucun 🔴 pour la mission (aucun rendu, aucune donnée réelle touchée, 267/267).
- 🟡 **Avant le premier rendu (Billel)** :
  1. **RAM** : 408–483 Mio libres pendant la campagne, sous le seuil de 1 024 Mio (et 1,25 Gio stables 60 s) : en l'état,
     render_once attendra puis **abandonnera après 10 min sans rendu**. Libérer la mémoire avant de lancer.
  2. **Indicateur** : render_once refuse tant que `real_render_enabled` est false ; c'est à Billel de l'activer
     (eco_config.json), juste avant ; l'outil le remet à false à la fin.
  3. **Chemin réel jamais exécuté** : l'encodage réel (`real_entry` → `encode_original_frames`), la validation de la sortie
     et les mesures WindowsMeter n'ont jamais tourné ; le premier lancement est le premier essai réel. Tout défaut doit
     aboutir à un refus ou à un échec classé (ENCODER_EXIT, OUTPUT_NOT_VALIDATED…), à vérifier lors de ce premier essai.
  4. **Deux mesures** : `main()` ouvre un WindowsMeter pour l'attente, et `render_h264` en ouvre un second ; sans
     conséquence attendue, non mesuré en réel.
- 🟡 V2 : MP4 synthétiques des tests jamais nettoyés.

**STOP.** Contre-audit de Terminator.

---

## Annexe — diff complet (fichiers créés)

### render_once.py
```diff
diff --git a/render_once.py b/render_once.py
new file mode 100644
index 0000000..1c7673a
--- /dev/null
+++ b/render_once.py
@@ -0,0 +1,160 @@
+"""A2e-2 — Lanceur LOCAL d'un rendu réel unique (première vidéo de test). Pilotage-A1 n'est pas modifié.
+
+Usage (Billel SEUL, toutes IA fermées, Pilotage-A1 FERMÉ) :  python -IBS render_once.py console-locale
+Codes de sortie : 0 vidéo produite · 1 refus ou abandon (aucun rendu) · 2 usage refusé · 130 Ctrl+C (STOP).
+
+Ordre strict :
+ 1) contrôles préalables AVANT toute saisie : real_render_enabled, ancres conformes, fichier du PIN conforme,
+    MANIFESTE.json = quiz_guards.MANIFEST_SHA, approved-frames complet (pin_poses en lecture) ;
+ 2) réarmement : PIN saisi masqué -> issue_arm_grant -> rearm (mêmes compteur et blocage) ;
+ 3) cycle : new_cycle() ;
+ 4) attente de ressources stables (observe), RAM affichée toutes les 5 s, abandon propre au bout de 10 min ;
+ 5) autorisation : seconde saisie masquée du PIN -> issue_render_grant (usage unique, 120 s) ;
+ 6) rendu : render_h264(cid, tentative, jeton), UNE seule vidéo ;
+ 7) fin : résultat, chemin du MP4 et son SHA-256 ; rien n'est copié ni publié.
+Ctrl+C : engine.stop() puis sortie propre ; le STOP global (operator_stop.py) reste utilisable depuis une autre console.
+finally : real_render_enabled (et diagnostic_h264_enabled) remis à false — l'outil n'écrit JAMAIS true — puis close().
+Le PIN n'est jamais affiché, journalisé, passé en argument ni conservé (variables effacées après usage ; limite :
+Python ne garantit pas l'effacement en mémoire).
+"""
+from getpass import getpass
+import hashlib
+from pathlib import Path
+import secrets
+import sys
+import time
+
+HERE = Path(__file__).resolve().parent
+sys.path.insert(0, str(HERE))
+ESSAI = "console-locale"
+WAIT_SECONDS = 600
+SHOW_EVERY = 5.0
+SAMPLE_EVERY = 1.0
+
+class Refused(Exception):
+    """Refus avant ou pendant le parcours : aucun rendu."""
+
+class ConsoleUI:
+    def getpass(self, prompt):
+        return getpass(prompt)
+    def print(self, text=""):
+        print(text, flush=True)
+
+def preflight(engine):
+    """1) Contrôles préalables, AVANT toute saisie de PIN. Lecture seule."""
+    import anchors, eco_mode, quiz_guards as quiz, real_auth
+    if not eco_mode.load_flags(engine.settings)["real_render_enabled"]:
+        raise Refused("real_render_enabled est false : activez-le d'abord vous-même (aucun PIN demandé).")
+    with engine.gate.connection() as db:
+        status = anchors.status(engine, db)
+        store = real_auth.pin_store_status(engine, db)
+    if status is not None:
+        raise Refused(f"ancres non conformes ({status}) : rendu refusé (aucun PIN demandé).")
+    if store is not None:
+        raise Refused(f"fichier du PIN non conforme ({store}) : rendu refusé (aucun PIN demandé).")
+    if hashlib.sha256(quiz.MANIFEST.read_bytes()).hexdigest() != quiz.MANIFEST_SHA:
+        raise Refused("MANIFESTE.json différent du manifeste approuvé : rendu refusé.")
+    try:
+        with quiz.pin_poses(engine.root / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA):
+            pass
+    except Exception as error:
+        raise Refused(f"images approuvées incomplètes ou modifiées ({type(error).__name__}) : rendu refusé.")
+
+def ask_pin(ui, prompt):
+    return ui.getpass(prompt)
+
+def wait_resources(engine, cid, meter, ui, clock, sleep):
+    """4) Attente de ressources stables. True si admissible ; False après 10 min (abandon, aucun rendu)."""
+    start = clock(); last_show = None
+    while True:
+        sample = engine.sample(meter.read)
+        if engine.observe(cid, sample):
+            return True
+        now = clock()
+        if last_show is None or now - last_show >= SHOW_EVERY:
+            ram = "inconnue" if sample is None else f"{sample.ram / 2**20:.0f} Mio"
+            ui.print(f"En attente de ressources stables — RAM libre : {ram} ({int(now - start)} s / {WAIT_SECONDS} s)")
+            last_show = now
+        if now - start >= WAIT_SECONDS:
+            return False
+        sleep(SAMPLE_EVERY)
+
+def video_sha(path):
+    """SHA-256 du MP4 produit (lecture seule)."""
+    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
+
+def reset_flags(engine):
+    """Décision de Billel (OUI) : remise à false en fin d'essai. N'écrit JAMAIS true."""
+    import recovery
+    recovery._flags_false(engine)
+
+def run(argv, *, engine_factory, ui, meter, clock=time.monotonic, sleep=time.sleep):
+    if len(argv) != 1 or argv[0] != ESSAI:
+        ui.print("Usage : python -IBS render_once.py console-locale (tout autre essai est refusé)")
+        return 2
+    import quiz_guards as quiz
+    engine = engine_factory()
+    code = 1
+    try:
+        try:
+            preflight(engine)                                                        # 1)
+            ui.print("Contrôles préalables conformes. Réarmement : PIN demandé.")
+            pin = ask_pin(ui, "PIN (réarmement) : ")                                 # 2)
+            token, attempt = engine.issue_arm_grant(pin)
+            pin = None
+            engine.rearm(token, attempt)
+            token = attempt = None
+            cid = engine.new_cycle()                                                 # 3)
+            if not wait_resources(engine, cid, meter, ui, clock, sleep):             # 4)
+                raise Refused("ressources insuffisantes pendant 10 minutes : abandon, aucun rendu.")
+            pin = ask_pin(ui, "PIN (autorisation du rendu) : ")                       # 5)
+            token, attempt = engine.issue_render_grant(pin, cid=cid, manifest=quiz.MANIFEST_SHA)
+            pin = None
+            ui.print("Autorisation délivrée (usage unique). Rendu en cours…")
+            engine.render_h264(cid, attempt, token)                                  # 6) une seule vidéo
+            token = None
+            mp4 = engine.root / attempt / "trial.mp4"                                # 7)
+            ui.print("RENDU TERMINÉ : vidéo de test produite (rien n'est copié ni publié).")
+            ui.print(f"Fichier : {mp4}")
+            ui.print(f"SHA-256 : {video_sha(mp4)}")
+            code = 0
+        except KeyboardInterrupt:
+            pin = token = None
+            ui.print("Ctrl+C : STOP demandé.")
+            try:
+                engine.stop("render-once-ctrl-c")
+            finally:
+                code = 130
+        except Refused as error:
+            ui.print("REFUS : " + str(error))
+        except Exception as error:
+            pin = token = None
+            ui.print(f"REFUS : {type(error).__name__} : {error}")
+    finally:
+        try:
+            reset_flags(engine)
+            ui.print("real_render_enabled remis à false.")
+        finally:
+            engine.close()
+    return code
+
+def main():
+    import anchors
+    from adaptive import Engine
+    if sys.argv[1:] != [ESSAI]:
+        print("Usage : python -IBS render_once.py console-locale (tout autre essai est refusé)")
+        return 2
+    anchors.arm_real_anchors()                       # armement explicite, juste avant la création des ancres
+    real = anchors.real_anchors(ESSAI)
+    from windows_meter import WindowsMeter
+    meter = WindowsMeter()
+    try:
+        # Ouvrir le moteur échoue si un contrôleur (Pilotage-A1) possède déjà le journal : verrou OS.
+        return run([ESSAI], engine_factory=lambda: Engine(HERE / "essais" / ESSAI, secrets.token_bytes(32),
+                                                          initialize=False, anchors=real),
+                   ui=ConsoleUI(), meter=meter)
+    finally:
+        meter.close()
+
+if __name__ == "__main__":
+    sys.exit(main())
```

### test_a2e2.py
```diff
diff --git a/test_a2e2.py b/test_a2e2.py
new file mode 100644
index 0000000..fbbd53c
--- /dev/null
+++ b/test_a2e2.py
@@ -0,0 +1,228 @@
+"""Phase A2e-2 — lanceur render_once.py. Moteur de TEST (journal, ancres B/C, PIN et réglages de test dans un dossier
+temporaire), manifeste et 16 images SYNTHÉTIQUES de test (quiz_guards.MANIFEST et MANIFEST_SHA remplacés), mesure
+simulée, render_h264 SIMULÉ (aucun encodeur, aucun fichier vidéo). Aucun accès aux vraies données ; render_once.main()
+n'est jamais appelé ; faux advapi32 de garde pour tout le module."""
+import ast
+import hashlib
+import json
+from pathlib import Path
+import struct
+import sys
+import unittest
+from unittest.mock import patch
+
+HERE = Path(__file__).resolve().parent
+sys.path.insert(0, str(HERE))
+from test_a1_2b import AB, UI, TEST_PIN
+from test_a1_auth import WRONG
+from test_a1_2c2 import GuardApi
+from adaptive import Engine
+import anchors
+import eco_mode
+import eventlog_anchor as EL
+import quiz_guards as quiz
+import recovery_code
+import render_once as RO
+from stop_lab import Blocked
+
+_guard = patch.object(EL, "_load_api", lambda: GuardApi())
+def setUpModule(): _guard.start()
+def tearDownModule(): _guard.stop()
+GIB = 2**30
+
+class FakeUI:
+    """Billel simulé : PIN saisis dans l'ordre ; toute sortie conservée ; option d'interruption."""
+    def __init__(self, pins=(), interrupt_on_prompt=None):
+        self.pins, self.out, self.prompts, self.interrupt = list(pins), [], [], interrupt_on_prompt
+    def getpass(self, prompt):
+        self.prompts.append(prompt)
+        if self.interrupt is not None and len(self.prompts) == self.interrupt: raise KeyboardInterrupt
+        if not self.pins: raise AssertionError("PIN demandé alors qu'il ne devait pas l'être : " + prompt)
+        return self.pins.pop(0)
+    def print(self, text=""): self.out.append(str(text))
+    def text(self): return "\n".join(self.out + self.prompts)
+
+class Launcher(AB):
+    REAL_ENABLED = True
+    def setUp(self):
+        super().setUp()
+        self.install()                                                           # PIN de TEST, ancres de TEST
+        frames = self.root / "approved-frames"; frames.mkdir()
+        rows = []
+        for i in quiz.POSES:                                                     # images SYNTHÉTIQUES de test
+            name = quiz.NAMES[i]
+            data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 1080, 1920) + b"test-%d" % i
+            (frames / name).write_bytes(data)
+            rows.append(dict(frame=i, path="frames-a-valider/" + name, sha256=hashlib.sha256(data).hexdigest()))
+        self.manifest = self.root / "MANIFESTE-de-test.json"
+        self.manifest.write_text(json.dumps(dict(poses=rows)), encoding="utf-8")
+        digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
+        for p in (patch.object(quiz, "MANIFEST", self.manifest), patch.object(quiz, "MANIFEST_SHA", digest),
+                  patch.object(RO, "video_sha", lambda path: "sha-simule-de-" + Path(path).name),
+                  patch.object(RO, "SAMPLE_EVERY", 5.0)):
+            p.start(); self.addCleanup(p.stop)
+        self.calls, self.stops, self.renders = [], [], []
+    # --- moteur de TEST espionné ; render_h264 SIMULÉ ---
+    def factory(self, hook=None):
+        def make():
+            self.e.close()
+            e = Engine(self.root, self.key, initialize=False, clock=self.clock.wall, monotonic=self.clock.tick,
+                       settings=self.settings, pin_store=self.pin_store,
+                       anchors=anchors.Anchors(anchors.FileAnchorB(self.Bpath), self.C))
+            for name in ("issue_arm_grant", "rearm", "new_cycle", "observe", "issue_render_grant", "stop"):
+                real = getattr(e, name)
+                def spy(*a, _n=name, _r=real, **k):
+                    self.calls.append(_n)
+                    if hook: hook(_n)
+                    return _r(*a, **k)
+                setattr(e, name, spy)
+            def fake_render(cid, attempt, token):
+                self.calls.append("render_h264")
+                if hook: hook("render_h264")
+                self.renders.append((cid, attempt, token))
+            e.render_h264 = fake_render
+            self.engine = e
+            return e
+        return make
+    def launch(self, ui, hook=None, argv=("console-locale",)):
+        def sleep(s): self.clock.t += s
+        code = RO.run(list(argv), engine_factory=self.factory(hook), ui=ui, meter=self.m,
+                      clock=lambda: self.clock.t, sleep=sleep)
+        self.boot(False)                                                         # pour les vérifications et tearDown
+        return code
+    def flags(self): return eco_mode.load_flags(self.settings)
+
+class Order(Launcher):
+    def test_a01_full_path_exact_order_one_render(self):
+        ui = FakeUI([TEST_PIN, TEST_PIN])
+        self.assertEqual(self.launch(ui), 0)
+        core = [c for c in self.calls if c != "observe"]
+        self.assertEqual(core[:5], ["issue_arm_grant", "rearm", "new_cycle", "issue_render_grant", "render_h264"])
+        i = self.calls.index("new_cycle"); j = self.calls.index("issue_render_grant")
+        self.assertIn("observe", self.calls[i:j])                                # observe entre cycle et autorisation
+        self.assertEqual(self.calls.count("render_h264"), 1); self.assertEqual(len(self.renders), 1)
+        cid, attempt, token = self.renders[0]
+        self.assertRegex(attempt, r"^[0-9a-f]{32}$"); self.assertRegex(token, r"^[0-9a-f]{64}$")
+        text = ui.text()
+        self.assertIn("RENDU TERMINÉ", text); self.assertIn(str(self.root / attempt / "trial.mp4"), text)
+        self.assertIn("sha-simule-de-trial.mp4", text)
+        self.assertIs(self.flags()["real_render_enabled"], False)               # décision OUI : remis à false
+        self.assertNotIn(TEST_PIN, text)
+        self.assertEqual(len(ui.prompts), 2)
+        self.assertFalse(list(self.root.rglob("*.mp4")))
+
+class Preflight(Launcher):
+    def refused_before_pin(self, why):
+        ui = FakeUI([])                                                          # aucun PIN ne doit être demandé
+        self.assertEqual(self.launch(ui), 1)
+        self.assertEqual(ui.prompts, []); self.assertNotIn("render_h264", self.calls)
+        self.assertNotIn("issue_arm_grant", self.calls)
+        self.assertIn("REFUS", ui.text()); self.assertIn(why, ui.text())
+        self.assertIs(self.flags()["real_render_enabled"], False)
+    def test_p01_flag_false(self):
+        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = False
+        self.settings.write_text(json.dumps(conf), encoding="utf-8")
+        self.refused_before_pin("real_render_enabled est false")
+    def test_p02_anchors_not_conform(self):
+        self.C.flood(); self.refused_before_pin("ancres non conformes")
+    def test_p03_pin_store_not_conform(self):
+        self.pin_store.write_text(self.pin_store.read_text() + " ", encoding="ascii")
+        self.refused_before_pin("fichier du PIN non conforme")
+    def test_p04_manifest_wrong(self):
+        with patch.object(quiz, "MANIFEST_SHA", "0" * 64): self.refused_before_pin("MANIFESTE.json différent")
+    def test_p05_image_missing(self):
+        (self.root / "approved-frames" / quiz.NAMES[90]).unlink(); self.refused_before_pin("images approuvées")
+    def test_p06_other_essai(self):
+        for argv in (("autre",), (), ("console-locale", "x"), ("../console-locale",)):
+            ui = FakeUI([])
+            self.assertEqual(RO.run(list(argv), engine_factory=lambda: self.fail("moteur ouvert"), ui=ui, meter=self.m), 2)
+            self.assertIn("Usage", ui.text())
+
+class Pins(Launcher):
+    def guard(self):
+        with self.e.gate.connection() as db: return tuple(db.execute("SELECT consecutive,locked FROM pin_guard").fetchone())
+    def test_k01_wrong_pin_at_rearm(self):
+        ui = FakeUI([WRONG])
+        self.assertEqual(self.launch(ui), 1)
+        self.assertEqual(self.guard(), (1, 0)); self.assertNotIn("render_h264", self.calls)
+        self.assertNotIn("new_cycle", self.calls); self.assertIs(self.flags()["real_render_enabled"], False)
+        self.assertNotIn(WRONG, ui.text()); self.assertNotIn(TEST_PIN, ui.text())
+    def test_k02_wrong_pin_at_authorization(self):
+        ui = FakeUI([TEST_PIN, WRONG])
+        self.assertEqual(self.launch(ui), 1)
+        self.assertEqual(self.guard(), (1, 0)); self.assertNotIn("render_h264", self.calls)
+        self.assertIn("issue_render_grant", self.calls); self.assertIs(self.flags()["real_render_enabled"], False)
+        self.assertNotIn(TEST_PIN, ui.text()); self.assertNotIn(WRONG, ui.text())
+
+class Resources(Launcher):
+    def test_r01_ram_too_low_for_10_minutes(self):
+        self.m.ram = int(0.5 * GIB)
+        ui = FakeUI([TEST_PIN, TEST_PIN])
+        start = self.clock.t
+        self.assertEqual(self.launch(ui), 1)
+        self.assertGreaterEqual(self.clock.t - start, RO.WAIT_SECONDS)
+        self.assertNotIn("issue_render_grant", self.calls); self.assertNotIn("render_h264", self.calls)
+        self.assertEqual(len(ui.prompts), 1)                                     # seul le PIN de réarmement
+        self.assertIn("ressources insuffisantes pendant 10 minutes", ui.text())
+        self.assertIn("RAM libre : 512 Mio", ui.text())
+        shows = [l for l in ui.out if l.startswith("En attente")]
+        self.assertGreaterEqual(len(shows), RO.WAIT_SECONDS // 5)                 # affichage toutes les 5 s
+        self.assertIs(self.flags()["real_render_enabled"], False)
+
+class Interrupts(Launcher):
+    def test_i01_ctrl_c_at_each_step(self):
+        steps = ["prompt1", "issue_arm_grant", "rearm", "new_cycle", "observe", "prompt2", "issue_render_grant", "render_h264"]
+        for step in steps:
+            with self.subTest(step=step):
+                self.calls, self.renders = [], []
+                def hook(name, step=step):
+                    if name == step: raise KeyboardInterrupt
+                ui = FakeUI([TEST_PIN, TEST_PIN], interrupt_on_prompt={"prompt1": 1, "prompt2": 2}.get(step))
+                code = self.launch(ui, hook)
+                self.assertEqual(code, 130)
+                self.assertIn("stop", self.calls)
+                after = self.calls[self.calls.index("stop"):]
+                self.assertNotIn("render_h264", after[1:])                        # aucun rendu lancé après le STOP
+                if step != "render_h264": self.assertEqual(self.renders, [])
+                self.assertIs(self.flags()["real_render_enabled"], False)
+                self.assertNotIn(TEST_PIN, ui.text())
+                with self.e.gate.connection() as db: self.assertEqual(db.execute("SELECT state FROM control").fetchone()[0], "STOP")
+                conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
+                self.settings.write_text(json.dumps(conf), encoding="utf-8")       # réglage de TEST réactivé
+                self.clock.t += 3 * 86400                                         # cadence des cycles
+
+class Flags(Launcher):
+    def test_f01_reset_in_every_outcome(self):
+        def boom(name):
+            if name == "new_cycle": raise RuntimeError("panne simulée")
+        for label, ui, hook, expected in (("succès", FakeUI([TEST_PIN, TEST_PIN]), None, 0),
+                                          ("échec PIN", FakeUI([WRONG]), None, 1),
+                                          ("exception", FakeUI([TEST_PIN]), boom, 1)):
+            with self.subTest(label=label):
+                conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
+                conf["diagnostic_h264_enabled"] = True; self.settings.write_text(json.dumps(conf), encoding="utf-8")
+                self.assertEqual(self.launch(ui, hook), expected)
+                f = self.flags(); self.assertIs(f["real_render_enabled"], False); self.assertIs(f["diagnostic_h264_enabled"], False)
+                self.assertNotIn(TEST_PIN, ui.text())
+                self.clock.t += 3 * 86400                                         # cadence des cycles
+    def test_f02_tool_never_writes_true(self):
+        src = (HERE / "render_once.py").read_text(encoding="utf-8")
+        self.assertNotIn("= True", src); self.assertNotIn(": true", src.lower().replace("true)", ""))
+        self.assertIn("recovery._flags_false(engine)", src)
+
+class Static(unittest.TestCase):
+    def test_s01_no_suite_calls_render_once_main(self):
+        for f in sorted(HERE.glob("test_*.py")):
+            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
+                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "main":
+                    owner = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
+                    self.assertNotIn(owner, ("RO", "render_once"), f"{f.name} appelle render_once.main()")
+    def test_s02_main_wiring(self):
+        src = (HERE / "render_once.py").read_text(encoding="utf-8")
+        main = src[src.index("def main("):]
+        self.assertLess(main.index("anchors.arm_real_anchors()"), main.index("anchors.real_anchors(ESSAI)"))
+        self.assertIn('if sys.argv[1:] != [ESSAI]', main); self.assertIn("initialize=False, anchors=real", main)
+        self.assertIn("getpass", src); self.assertNotIn("argv[2]", src)
+
+if __name__ == "__main__":
+    unittest.main(verbosity=2)
```