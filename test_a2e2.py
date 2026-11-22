"""Phase A2e-2 — lanceur render_once.py. Moteur de TEST (journal, ancres B/C, PIN et réglages de test dans un dossier
temporaire), manifeste et 16 images SYNTHÉTIQUES de test (quiz_guards.MANIFEST et MANIFEST_SHA remplacés), mesure
simulée, render_h264 SIMULÉ (aucun encodeur, aucun fichier vidéo). Aucun accès aux vraies données ; render_once.main()
n'est jamais appelé ; faux advapi32 de garde pour tout le module."""
import ast
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_a1_2b import AB, UI, TEST_PIN
from test_a1_auth import WRONG
from test_a1_2c2 import GuardApi
from adaptive import Engine
import anchors
import eco_mode
import eventlog_anchor as EL
import quiz_guards as quiz
import recovery_code
import render_once as RO
from stop_lab import Blocked

_guard = patch.object(EL, "_load_api", lambda: GuardApi())
def setUpModule(): _guard.start()
def tearDownModule(): _guard.stop()
GIB = 2**30

class FakeUI:
    """Billel simulé : PIN saisis dans l'ordre ; toute sortie conservée ; option d'interruption."""
    def __init__(self, pins=(), interrupt_on_prompt=None):
        self.pins, self.out, self.prompts, self.interrupt = list(pins), [], [], interrupt_on_prompt
    def getpass(self, prompt):
        self.prompts.append(prompt)
        if self.interrupt is not None and len(self.prompts) == self.interrupt: raise KeyboardInterrupt
        if not self.pins: raise AssertionError("PIN demandé alors qu'il ne devait pas l'être : " + prompt)
        return self.pins.pop(0)
    def print(self, text=""): self.out.append(str(text))
    def text(self): return "\n".join(self.out + self.prompts)

class Launcher(AB):
    REAL_ENABLED = True
    def setUp(self):
        super().setUp()
        self.install()                                                           # PIN de TEST, ancres de TEST
        frames = self.root / "approved-frames"; frames.mkdir()
        rows = []
        for i in quiz.POSES:                                                     # images SYNTHÉTIQUES de test
            name = quiz.NAMES[i]
            data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 1080, 1920) + b"test-%d" % i
            (frames / name).write_bytes(data)
            rows.append(dict(frame=i, path="frames-a-valider/" + name, sha256=hashlib.sha256(data).hexdigest()))
        self.manifest = self.root / "MANIFESTE-de-test.json"
        self.manifest.write_text(json.dumps(dict(poses=rows)), encoding="utf-8")
        digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        for p in (patch.object(quiz, "MANIFEST", self.manifest), patch.object(quiz, "MANIFEST_SHA", digest),
                  patch.object(RO, "video_sha", lambda path: "sha-simule-de-" + Path(path).name),
                  patch.object(RO, "SAMPLE_EVERY", 5.0)):
            p.start(); self.addCleanup(p.stop)
        self.calls, self.stops, self.renders = [], [], []
    # --- moteur de TEST espionné ; render_h264 SIMULÉ ---
    def factory(self, hook=None):
        def make():
            self.e.close()
            e = Engine(self.root, self.key, initialize=False, clock=self.clock.wall, monotonic=self.clock.tick,
                       settings=self.settings, pin_store=self.pin_store,
                       anchors=anchors.Anchors(anchors.FileAnchorB(self.Bpath), self.C))
            for name in ("issue_arm_grant", "rearm", "new_cycle", "observe", "issue_render_grant", "stop"):
                real = getattr(e, name)
                def spy(*a, _n=name, _r=real, **k):
                    self.calls.append(_n)
                    if hook: hook(_n)
                    return _r(*a, **k)
                setattr(e, name, spy)
            def fake_render(cid, attempt, token):
                self.calls.append("render_h264")
                if hook: hook("render_h264")
                self.renders.append((cid, attempt, token))
            e.render_h264 = fake_render
            self.engine = e
            return e
        return make
    def launch(self, ui, hook=None, argv=("console-locale",)):
        def sleep(s): self.clock.t += s
        code = RO.run(list(argv), engine_factory=self.factory(hook), ui=ui, meter=self.m,
                      clock=lambda: self.clock.t, sleep=sleep)
        self.boot(False)                                                         # pour les vérifications et tearDown
        return code
    def flags(self): return eco_mode.load_flags(self.settings)

class Order(Launcher):
    def test_a01_full_path_exact_order_one_render(self):
        ui = FakeUI([TEST_PIN, TEST_PIN])
        self.assertEqual(self.launch(ui), 0)
        core = [c for c in self.calls if c != "observe"]
        self.assertEqual(core[:5], ["issue_arm_grant", "rearm", "new_cycle", "issue_render_grant", "render_h264"])
        i = self.calls.index("new_cycle"); j = self.calls.index("issue_render_grant")
        self.assertIn("observe", self.calls[i:j])                                # observe entre cycle et autorisation
        self.assertEqual(self.calls.count("render_h264"), 1); self.assertEqual(len(self.renders), 1)
        cid, attempt, token = self.renders[0]
        self.assertRegex(attempt, r"^[0-9a-f]{32}$"); self.assertRegex(token, r"^[0-9a-f]{64}$")
        text = ui.text()
        self.assertIn("RENDU TERMINÉ", text); self.assertIn(str(self.root / attempt / "trial.mp4"), text)
        self.assertIn("sha-simule-de-trial.mp4", text)
        self.assertIs(self.flags()["real_render_enabled"], False)               # décision OUI : remis à false
        self.assertNotIn(TEST_PIN, text)
        self.assertEqual(len(ui.prompts), 2)
        self.assertFalse(list(self.root.rglob("*.mp4")))

class Preflight(Launcher):
    def refused_before_pin(self, why):
        ui = FakeUI([])                                                          # aucun PIN ne doit être demandé
        self.assertEqual(self.launch(ui), 1)
        self.assertEqual(ui.prompts, []); self.assertNotIn("render_h264", self.calls)
        self.assertNotIn("issue_arm_grant", self.calls)
        self.assertIn("REFUS", ui.text()); self.assertIn(why, ui.text())
        self.assertIs(self.flags()["real_render_enabled"], False)
    def test_p01_flag_false(self):
        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = False
        self.settings.write_text(json.dumps(conf), encoding="utf-8")
        self.refused_before_pin("real_render_enabled est false")
    def test_p02_anchors_not_conform(self):
        self.C.flood(); self.refused_before_pin("ancres non conformes")
    def test_p03_pin_store_not_conform(self):
        self.pin_store.write_text(self.pin_store.read_text() + " ", encoding="ascii")
        self.refused_before_pin("fichier du PIN non conforme")
    def test_p04_manifest_wrong(self):
        with patch.object(quiz, "MANIFEST_SHA", "0" * 64): self.refused_before_pin("MANIFESTE.json différent")
    def test_p05_image_missing(self):
        (self.root / "approved-frames" / quiz.NAMES[90]).unlink(); self.refused_before_pin("images approuvées")
    def test_p06_other_essai(self):
        for argv in (("autre",), (), ("console-locale", "x"), ("../console-locale",)):
            ui = FakeUI([])
            self.assertEqual(RO.run(list(argv), engine_factory=lambda: self.fail("moteur ouvert"), ui=ui, meter=self.m), 2)
            self.assertIn("Usage", ui.text())

class Pins(Launcher):
    def guard(self):
        with self.e.gate.connection() as db: return tuple(db.execute("SELECT consecutive,locked FROM pin_guard").fetchone())
    def test_k01_wrong_pin_at_rearm(self):
        ui = FakeUI([WRONG])
        self.assertEqual(self.launch(ui), 1)
        self.assertEqual(self.guard(), (1, 0)); self.assertNotIn("render_h264", self.calls)
        self.assertNotIn("new_cycle", self.calls); self.assertIs(self.flags()["real_render_enabled"], False)
        self.assertNotIn(WRONG, ui.text()); self.assertNotIn(TEST_PIN, ui.text())
    def test_k02_wrong_pin_at_authorization(self):
        ui = FakeUI([TEST_PIN, WRONG])
        self.assertEqual(self.launch(ui), 1)
        self.assertEqual(self.guard(), (1, 0)); self.assertNotIn("render_h264", self.calls)
        self.assertIn("issue_render_grant", self.calls); self.assertIs(self.flags()["real_render_enabled"], False)
        self.assertNotIn(TEST_PIN, ui.text()); self.assertNotIn(WRONG, ui.text())

class Resources(Launcher):
    def test_r01_ram_too_low_for_10_minutes(self):
        self.m.ram = int(0.5 * GIB)
        ui = FakeUI([TEST_PIN, TEST_PIN])
        start = self.clock.t
        self.assertEqual(self.launch(ui), 1)
        self.assertGreaterEqual(self.clock.t - start, RO.WAIT_SECONDS)
        self.assertNotIn("issue_render_grant", self.calls); self.assertNotIn("render_h264", self.calls)
        self.assertEqual(len(ui.prompts), 1)                                     # seul le PIN de réarmement
        self.assertIn("ressources insuffisantes pendant 10 minutes", ui.text())
        self.assertIn("RAM libre : 512 Mio", ui.text())
        shows = [l for l in ui.out if l.startswith("En attente")]
        self.assertGreaterEqual(len(shows), RO.WAIT_SECONDS // 5)                 # affichage toutes les 5 s
        self.assertIs(self.flags()["real_render_enabled"], False)

class Interrupts(Launcher):
    def test_i01_ctrl_c_at_each_step(self):
        steps = ["prompt1", "issue_arm_grant", "rearm", "new_cycle", "observe", "prompt2", "issue_render_grant", "render_h264"]
        for step in steps:
            with self.subTest(step=step):
                self.calls, self.renders = [], []
                def hook(name, step=step):
                    if name == step: raise KeyboardInterrupt
                ui = FakeUI([TEST_PIN, TEST_PIN], interrupt_on_prompt={"prompt1": 1, "prompt2": 2}.get(step))
                code = self.launch(ui, hook)
                self.assertEqual(code, 130)
                self.assertIn("stop", self.calls)
                after = self.calls[self.calls.index("stop"):]
                self.assertNotIn("render_h264", after[1:])                        # aucun rendu lancé après le STOP
                if step != "render_h264": self.assertEqual(self.renders, [])
                self.assertIs(self.flags()["real_render_enabled"], False)
                self.assertNotIn(TEST_PIN, ui.text())
                with self.e.gate.connection() as db: self.assertEqual(db.execute("SELECT state FROM control").fetchone()[0], "STOP")
                conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
                self.settings.write_text(json.dumps(conf), encoding="utf-8")       # réglage de TEST réactivé
                self.clock.t += 3 * 86400                                         # cadence des cycles

class Flags(Launcher):
    def test_f01_reset_in_every_outcome(self):
        def boom(name):
            if name == "new_cycle": raise RuntimeError("panne simulée")
        for label, ui, hook, expected in (("succès", FakeUI([TEST_PIN, TEST_PIN]), None, 0),
                                          ("échec PIN", FakeUI([WRONG]), None, 1),
                                          ("exception", FakeUI([TEST_PIN]), boom, 1)):
            with self.subTest(label=label):
                conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
                conf["diagnostic_h264_enabled"] = True; self.settings.write_text(json.dumps(conf), encoding="utf-8")
                self.assertEqual(self.launch(ui, hook), expected)
                f = self.flags(); self.assertIs(f["real_render_enabled"], False); self.assertIs(f["diagnostic_h264_enabled"], False)
                self.assertNotIn(TEST_PIN, ui.text())
                self.clock.t += 3 * 86400                                         # cadence des cycles
    def test_f02_tool_never_writes_true(self):
        src = (HERE / "render_once.py").read_text(encoding="utf-8")
        self.assertNotIn("= True", src); self.assertNotIn(": true", src.lower().replace("true)", ""))
        self.assertIn("recovery._flags_false(engine)", src)

class Static(unittest.TestCase):
    def test_s01_no_suite_calls_render_once_main(self):
        for f in sorted(HERE.glob("test_*.py")):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "main":
                    owner = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
                    self.assertNotIn(owner, ("RO", "render_once"), f"{f.name} appelle render_once.main()")
    def test_s02_main_wiring(self):
        src = (HERE / "render_once.py").read_text(encoding="utf-8")
        main = src[src.index("def main("):]
        self.assertLess(main.index("anchors.arm_real_anchors()"), main.index("anchors.real_anchors(ESSAI)"))
        self.assertIn('if sys.argv[1:] != [ESSAI]', main); self.assertIn("initialize=False, anchors=real", main)
        self.assertIn("getpass", src); self.assertNotIn("argv[2]", src)

if __name__ == "__main__":
    unittest.main(verbosity=2)
