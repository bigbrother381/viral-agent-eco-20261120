"""Tableau de bord « VIRALAGENT ECO — CENTRE DE CONTRÔLE ». Tout est simulé : moteur, journal, ancres, PIN et réglages de
TEST (dossier temporaire), manifeste et images synthétiques, render_h264 SIMULÉ (aucun encodeur, aucun fichier vidéo),
corbeille et lecteur remplacés par des enregistreurs. Aucune vraie donnée ; tableau_de_bord.main() jamais appelé."""
import ast
import ctypes
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_a2e2
from test_a2e2 import TEST_PIN, WRONG
from adaptive import Engine
import anchors
import eco_mode
import tableau_de_bord as TDB
from stop_lab import Blocked

class Base(test_a2e2.Launcher):
    REAL_ENABLED = False                                   # l'indicateur ne passe à true qu'après le PIN de réarmement
    def setUp(self):
        super().setUp()
        self.recycled, self.opened, self.flag_writes = [], [], []
        self.centre = TDB.Centre(self.e, self.m, library=self.root / "bibliotheque-de-test.json",
                                 recycle=self.recycled.append, opener=self.opened.append)
        real_set = self.centre.set_flag
        def spy(value): self.flag_writes.append(value); real_set(value)
        self.centre.set_flag = spy
        self.renders, self.flag_during = [], []
        self.e.render_h264 = self.fake_render
        self.test_mp4s = []
    def tearDown(self):
        for mp4 in self.test_mp4s: mp4.unlink(missing_ok=True)      # fichiers de TEST retirés avant le contrôle MP4
        super().tearDown()
    def fake_render(self, cid, attempt, token):
        self.flag_during.append(eco_mode.load_flags(self.settings)["real_render_enabled"])
        self.renders.append(attempt)
    def pins(self, *values):
        values = list(values)
        def ask(label):
            if not values: raise AssertionError("PIN demandé en trop : " + label)
            return values.pop(0)
        return ask
    def run_centre(self, ask, timeout=60):
        done = []
        self.assertTrue(self.centre.start(ask, on_done=done.append))
        self.centre.worker.join(timeout); self.assertEqual(len(done), 1); return done[0]
    def state(self):
        with self.e.gate.connection() as db: return self.e.gate.state(db)[0]
    def texts(self): return "\n".join(t for _, t, _ in self.centre.messages)
    def flag(self): return eco_mode.load_flags(self.settings)["real_render_enabled"]

class Start(Base):
    def test_t01_full_path_flag_true_only_during_render_then_false(self):
        self.assertFalse(self.flag())
        code = self.run_centre(self.pins(TEST_PIN, TEST_PIN))
        self.assertEqual(code, 0); self.assertEqual(len(self.renders), 1)
        self.assertEqual(self.flag_during, [True])                                    # true pendant le rendu
        self.assertFalse(self.flag()); self.assertEqual(self.flag_writes[0], True); self.assertIs(self.flag_writes[-1], False)
        self.assertEqual(self.state(), "STOP")                                         # retour en STOP
        lib = self.centre.load_library()["videos"]; self.assertEqual(list(lib), [self.renders[0]])
        self.assertEqual(lib[self.renders[0]]["statut"], "à vérifier")
        self.assertNotIn(TEST_PIN, self.texts()); self.assertNotIn(TEST_PIN, json.dumps(lib))
    def test_t02_wrong_rearm_pin_flag_never_true(self):
        code = self.run_centre(self.pins(WRONG))
        self.assertEqual(code, 1); self.assertNotIn(True, self.flag_writes); self.assertEqual(self.renders, [])
        self.assertIn("PIN refusé", self.texts()); self.assertFalse(self.flag()); self.assertNotIn(WRONG, self.texts())
    def test_t03_precheck_refusal_before_any_pin(self):
        self.C.flood()
        code = self.run_centre(self.pins())                                             # aucun PIN ne doit être demandé
        self.assertEqual(code, 1); self.assertIn("ancres non conformes", self.texts()); self.assertNotIn(True, self.flag_writes)
    def test_t04_only_one_render_at_a_time(self):
        gate = threading.Event()
        def slow(label): gate.wait(5); return TEST_PIN
        self.assertTrue(self.centre.start(slow))
        self.assertFalse(self.centre.start(self.pins()))
        self.assertIn("déjà en cours", self.texts()); gate.set(); self.centre.worker.join(30)

class Stop(Base):
    def test_s01_stop_at_each_step(self):
        for step in ("pin1", "pin2", "render"):
            with self.subTest(step=step):
                self.renders, self.flag_writes[:] = [], []
                def ask(label, step=step):
                    if step == "pin1" or (step == "pin2" and "autorisation" in label):
                        self.centre.stop().join(15)
                    return TEST_PIN
                if step == "render":
                    def render(cid, attempt, token):
                        self.centre.stop().join(15)
                        raise Blocked("STOP before hardware check")
                    self.e.render_h264 = render
                code = self.run_centre(ask)
                self.assertIn(code, (1, 130)); self.assertFalse(self.flag()); self.assertEqual(self.state(), "STOP")
                self.assertIn("ARRÊTER", self.texts())
                if step != "render": self.assertEqual(self.renders, [])
                self.e.render_h264 = self.fake_render
                self.clock.t += 3 * 86400; self.e.close(); self.boot(False)
                self.centre.engine = self.e; self.e.render_h264 = self.fake_render
    def test_s02_stop_always_available_when_idle(self):
        self.centre.stop().join(15); self.assertEqual(self.state(), "STOP")

class Library(Base):
    def make_video(self, folder_name):
        folder = self.root / folder_name; folder.mkdir()
        mp4 = folder / "trial.mp4"; mp4.write_bytes(b"video de TEST")                  # fichier de TEST (retiré à la fin)
        self.test_mp4s.append(mp4)
        self.centre.add_to_library(mp4, "sha-test")
        return folder_name
    def test_l01_approve_reject_preview_never_touch_security_journal(self):
        key = self.make_video(uuid.uuid4().hex)
        with self.e.gate.connection() as db: before = db.execute("SELECT COUNT(*) FROM event").fetchone()[0]
        self.centre.set_status(key, "approuvée"); self.assertEqual(self.centre.load_library()["videos"][key]["statut"], "approuvée")
        self.centre.set_status(key, "rejetée"); self.assertTrue((self.root / key / "trial.mp4").exists())   # rejeter ne supprime rien
        self.centre.preview(key); self.assertEqual(self.opened, [str(self.root / key / "trial.mp4")])
        with self.e.gate.connection() as db: self.assertEqual(db.execute("SELECT COUNT(*) FROM event").fetchone()[0], before)
        with self.assertRaises(ValueError): self.centre.set_status(key, "publiée")
    def test_l02_delete_double_confirmation_recycle_bin_only(self):
        key = self.make_video(uuid.uuid4().hex)
        for c1, c2 in ((False, False), (True, False), (False, True)):
            with self.assertRaises(PermissionError): self.centre.delete(key, c1, c2)
        self.assertEqual(self.recycled, [])
        self.centre.delete(key, True, True)
        self.assertEqual(self.recycled, [self.root / key / "trial.mp4"])               # corbeille, jamais os.remove
        self.assertTrue((self.root / key / "trial.mp4").exists())
        self.assertEqual(self.centre.load_library()["videos"][key]["statut"], "supprimée (corbeille)")
    def test_l03_delete_refused_on_protected_paths(self):
        proof = self.make_video("d894548ba66a43dba76027caabf70fdf")
        with self.assertRaisesRegex(PermissionError, "protégé"): self.centre.delete(proof, True, True)
        doc = self.centre.load_library()
        for label, path in (("images approuvées", self.root / "approved-frames" / "frame-000.png"),
                            ("journal", self.root / "simulation.sqlite"), ("config", HERE / "config" / "owner_pin.json"),
                            ("preuves", HERE / "PREUVES" / "A2e-3-RAPPORT.md"), ("hors moteur", HERE / "trial.mp4")):
            doc["videos"]["x-" + label] = {"fichier": str(path), "sha256": "", "statut": "à vérifier"}
        self.centre.save_library(doc)
        for label in ("images approuvées", "journal", "config", "preuves", "hors moteur"):
            with self.subTest(label=label), self.assertRaisesRegex(PermissionError, "protégé|hors"):
                self.centre.delete("x-" + label, True, True)
        with self.assertRaises(PermissionError): self.centre.delete("inconnue", True, True)
        self.assertEqual(self.recycled, [])
    def test_l04_recycle_uses_shfileoperation_allowundo(self):
        calls = []
        class Shell:
            def SHFileOperationW(self, ref):
                op = ctypes.cast(ref, ctypes.POINTER(TDB._ShFileOp)).contents
                calls.append((op.wFunc, op.pFrom, op.fFlags)); return 0
        with patch.object(ctypes.windll, "shell32", Shell()):
            TDB.recycle_to_bin(Path("C:/inexistant/trial.mp4"))
        func, pfrom, flags = calls[0]
        self.assertEqual(func, TDB.FO_DELETE); self.assertTrue(flags & TDB.FOF_ALLOWUNDO)
        self.assertEqual(pfrom, str(Path("C:/inexistant/trial.mp4")))

class Progress(Base):
    def test_p01_progress_read_from_progress_json(self):
        folder = self.root / uuid.uuid4().hex; folder.mkdir()
        (folder / "progress.json").write_text(json.dumps({"frame": 270, "total": 540}), encoding="utf-8")
        gate = threading.Event(); self.centre.worker = threading.Thread(target=gate.wait, args=(5,)); self.centre.worker.start()
        self.centre.started_at = time.monotonic() - 30
        p = self.centre.progress(); gate.set(); self.centre.worker.join()
        self.assertEqual((p["frame"], p["total"]), (270, 540)); self.assertAlmostEqual(p["percent"], 50.0)
        self.assertAlmostEqual(p["remaining"], p["elapsed"], delta=1)
    def test_p02_encoder_writes_progress_every_10_frames(self):
        spec = importlib.util.spec_from_file_location("encodeur_tdb", HERE / "encode-block-puzzle.py")
        enc = importlib.util.module_from_spec(spec); spec.loader.exec_module(enc)
        folder = self.root / uuid.uuid4().hex; folder.mkdir()
        tick = enc.progress_writer(folder); seen = []
        for call in range(enc.PRE_LOOP_CHECKPOINTS + 2 * 540 + 2):
            tick()
            try: seen.append(json.loads((folder / "progress.json").read_text(encoding="utf-8"))["frame"])
            except FileNotFoundError: pass
        frames = sorted(set(seen))
        self.assertEqual(frames[0], 0); self.assertEqual(frames[-1], 540)
        self.assertTrue(all(b - a == 10 for a, b in zip(frames, frames[1:]) if b != 540))
    def test_p03_checkpoint_counts_match_h264_native(self):
        src = (HERE / "h264_native.py").read_text(encoding="utf-8")
        enc = src[src.index("def encode_original_frames"):]
        loop = enc[enc.index("for i in range(540):"):enc.index("        checkpoint()\n        check(call(writer,11))")]
        sink = src[src.index("def sink_writer"):src.index("def inspect_pipeline")]
        before = enc[:enc.index("for i in range(540):")]
        self.assertEqual(sink.count("checkpoint()"), 2); self.assertEqual(before.count("checkpoint()"), 2)
        self.assertEqual(loop.count("checkpoint()"), 2)                                 # 4 avant la boucle, 2 par image

class Interface(Base):
    def make(self, ask=None):
        import tkinter as tk
        self.tk_root = tk.Tk(); self.tk_root.withdraw()
        self.d = TDB.Dashboard(self.tk_root, self.centre, ask_pin=ask or self.pins())
        self.tk_root.update()
        return self.d
    def close(self):
        if not self.d.closed: self.d.on_close()
        self.boot(False)
    def test_u01_open_buttons_tooltips_params_close(self):
        d = self.make()
        self.assertEqual(str(d.b_start["state"]), "normal"); self.assertEqual(str(d.b_stop["state"]), "normal")
        for b, text in ((d.b_pause, "Non disponible : utilisez ARRÊTER"), (d.b_batch, "Bientôt"), (d.b_publish, "Publication non configurée")):
            self.assertEqual(str(b["state"]), "disabled"); self.assertIn(text, d.tooltips[b])
        d.on_params(); self.tk_root.update(); self.assertTrue(d.params_window.winfo_exists())
        names = [n for n, _, _ in self.centre.parameters()]
        self.assertIn("RAM pendant l'encodage", names); self.assertIn("Activité disque", names)
        self.close(); self.assertFalse(self.flag())
    def test_u02_pin_dialog_masked_never_shown(self):
        d = self.make()
        slot = {"pin": None, "done": threading.Event()}
        d._show_pin_dialog("PIN de réarmement", slot); self.tk_root.update()
        self.assertEqual(str(d.pin_entry["show"]), "*")
        d.pin_entry.insert(0, TEST_PIN); d.pin_ok.invoke(); self.tk_root.update()
        self.assertEqual(slot["pin"], TEST_PIN); self.assertTrue(slot["done"].is_set())
        self.assertNotIn(TEST_PIN, "\n".join(d.l_msg.get(0, "end")))
        self.close()
    def test_u03_responsive_during_simulated_render_and_close_resets_flag(self):
        release = threading.Event()
        def slow_render(cid, attempt, token):
            self.flag_during.append(self.flag())
            while not self.e.gate.latched.is_set() and not release.is_set(): time.sleep(0.05)
            raise Blocked("STOP before completion")
        self.e.render_h264 = slow_render
        d = self.make(ask=self.pins(TEST_PIN, TEST_PIN))
        d.on_start(); worst = 0.0; end = time.monotonic() + 6
        while time.monotonic() < end and not self.flag_during:
            t0 = time.monotonic(); self.tk_root.update(); worst = max(worst, time.monotonic() - t0); time.sleep(0.02)
        self.assertEqual(self.flag_during, [True])                                       # rendu simulé en cours
        for _ in range(20):
            t0 = time.monotonic(); self.tk_root.update(); worst = max(worst, time.monotonic() - t0); time.sleep(0.02)
        self.assertLess(worst, 0.3)                                                      # l'interface ne se bloque pas
        self.assertEqual(str(d.b_start["state"]), "disabled")
        d.on_close()                                                                     # fermeture pendant le rendu
        self.assertFalse(self.flag()); self.assertFalse(self.centre.busy)
        self.boot(False); self.assertEqual(self.state(), "STOP")
    def test_u04_library_buttons_delete_with_double_confirmation(self):
        folder = self.root / uuid.uuid4().hex; folder.mkdir(); mp4 = folder / "trial.mp4"; mp4.write_bytes(b"TEST")
        self.test_mp4s.append(mp4)
        self.centre.add_to_library(mp4, "sha"); d = self.make()
        d.t_lib.selection_set(folder.name)
        d.on_library("approve"); self.assertEqual(self.centre.load_library()["videos"][folder.name]["statut"], "approuvée")
        answers = iter([True, False]); d.on_library("delete", confirm=lambda text: next(answers))
        self.assertEqual(self.recycled, []); self.assertIn("PermissionError", self.texts())
        answers = iter([True, True]); d.on_library("delete", confirm=lambda text: next(answers))
        self.assertEqual(self.recycled, [mp4])
        self.close()

class Lock(Base):
    def test_k01_refused_if_journal_already_owned(self):
        engine, error = TDB.open_engine(lambda: Engine(self.root, self.key, initialize=False, clock=self.clock.wall,
                                                       monotonic=self.clock.tick, settings=self.settings, pin_store=self.pin_store))
        self.assertIsNone(engine); self.assertIn("déjà utilisé", error)

class Static(unittest.TestCase):
    def test_x01_no_suite_calls_dashboard_main_and_no_network(self):
        for f in sorted(HERE.glob("test_*.py")):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "main":
                    owner = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
                    self.assertNotIn(owner, ("TDB", "tableau_de_bord"), f.name)
        src = (HERE / "tableau_de_bord.py").read_text(encoding="utf-8")
        for net in ("socket", "urllib", "http.client", "requests", "smtplib"):
            self.assertNotIn("import " + net, src)
        main = src[src.index("def main("):]
        self.assertLess(main.index("anchors.arm_real_anchors()"), main.index("anchors.real_anchors(ESSAI)"))
        self.assertIn("render_once", src); self.assertNotIn("render_h264(", src)        # aucune 2e logique de rendu

if __name__ == "__main__":
    unittest.main(verbosity=2)
