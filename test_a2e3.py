"""Phase A2e-3 « ÉCO PERFORMANCE ÉQUILIBRÉE » (décision de Billel du 21/11/2026). Tout est simulé : mesures fictives,
travailleur synthétique, encodage remplacé par un faux (aucun encodeur Media Foundation, aucun fichier vidéo), moteur et
données de TEST. Aucun accès aux vraies données ; aucun main() appelé."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import secrets
import sys
import time
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adaptive
from adaptive import Engine, Reading, checked, policy
import production_failures as failures
import real_auth
import rest_state as rest
from stop_lab import Blocked
import windows_meter
from test_light import BASE, START, resume, observe_exit
from test_rest import spawned
import test_a1_auth
from test_a1_auth import TEST_PIN
import test_a2e2

MIB, GIB = 2**20, 2**30
P = policy()

def reading(now=0.0, ram=2*GIB, cpu=10, busy=10, free=50*GIB, others=0):
    return Reading(now, ram, cpu, busy, free, others)

def load_encoder():
    spec = importlib.util.spec_from_file_location("encodeur_a2e3", HERE / "encode-block-puzzle.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)   # n'exécute pas main()
    return mod

# --- 1. Réglages -----------------------------------------------------------------------------------------------------
class Policy(unittest.TestCase):
    def test_k01_new_values_and_validator(self):
        self.assertEqual((P["ram_floor_bytes"], P["ram_critical_bytes"], P["cpu_limit"], P["free_disk_floor_bytes"],
                          P["resume_ram_bytes"], P["stable_seconds"], P["min_start_interval_seconds"]),
                         (768*MIB, 300*MIB, 95, GIB, 768*MIB, 15, 300))
        self.assertNotIn("disk_busy_limit", P); self.assertNotIn("resume_disk_busy_percent", P)
        self.assertEqual(P["retry_seconds"], 120)                                       # reprise 120 s inchangée
        raw = json.loads((HERE / "policy.json").read_text(encoding="utf-8"))
        tmp = BASE / ("politique-" + uuid.uuid4().hex + ".json")
        try:
            for key, bad in (("min_start_interval_seconds", 299), ("ram_floor_bytes", 768*MIB-1), ("cpu_limit", 96),
                             ("free_disk_floor_bytes", GIB-1), ("ram_critical_bytes", 300*MIB-1),
                             ("ram_critical_bytes", 768*MIB), ("resume_ram_bytes", 768*MIB-1)):
                with self.subTest(key=key, bad=bad):
                    tmp.write_text(json.dumps(dict(raw, **{key: bad})), encoding="utf-8")
                    with self.assertRaises(ValueError): policy(tmp)
        finally:
            tmp.unlink(missing_ok=True)

# --- 2. checked() : avant lancement / pendant l'encodage --------------------------------------------------------------
class Checked(unittest.TestCase):
    def ok(self, s, phase): return checked(P, s, 0.0, phase=phase)
    def refused(self, s, phase, text):
        with self.assertRaisesRegex(rest.ResourcePause, text): self.ok(s, phase)
    def test_c01_cpu(self):
        self.ok(reading(cpu=85), "admission"); self.ok(reading(cpu=94.9), "admission")
        self.refused(reading(cpu=95), "admission", r"^CPU 95 % >= 95 % \(avant lancement\)$")
        self.refused(reading(cpu=100), "admission", r"CPU 100 %")
        for cpu in (85, 95, 100): self.ok(reading(cpu=cpu), "encoding")                 # aucun arrêt pendant l'encodage
    def test_c02_cpu_stable_window_not_an_isolated_peak(self):
        hist = []
        r = windows_meter.aggregate([reading(cpu=100)], hist); self.assertEqual(r.cpu, 100)   # mesure unique
        r = windows_meter.aggregate([reading(cpu=60), reading(cpu=100)], hist); self.assertEqual(r.cpu, 60)
        self.ok(r, "admission")                                                            # pic isolé : admis
        hist = []
        for _ in range(5): r = windows_meter.aggregate([reading(cpu=96)], hist)
        self.assertEqual(r.cpu, 96); self.refused(r, "admission", "CPU 96 %")              # charge SOUTENUE : refus
        self.assertIsNone(windows_meter.aggregate([reading(), None], hist)); self.assertEqual(hist, [])
    def test_c03_disk_activity_never_refused(self):
        self.ok(reading(busy=100), "admission"); self.ok(reading(busy=100), "encoding")
    def test_c04_ram(self):
        self.ok(reading(ram=900*MIB), "admission")
        self.refused(reading(ram=700*MIB), "admission", r"^RAM 700 Mio < 768 Mio \(avant lancement\)$")
        self.ok(reading(ram=400*MIB), "encoding")
        self.refused(reading(ram=250*MIB), "encoding", r"^RAM 250 Mio < 300 Mio \(encodage\)$")
        self.refused(reading(ram=280*MIB), "encoding", r"RAM 280 Mio < 300 Mio \(encodage\)")
    def test_c05_disk_space_reserve(self):
        need = GIB + P["temporary_peak_bytes"] + P["forecast_bytes_per_video"]
        self.ok(reading(free=need), "admission")
        self.refused(reading(free=need-1), "admission", r"espace disque .* < réserve .* \(avant lancement\)")
        self.ok(reading(free=GIB), "encoding")
        self.refused(reading(free=GIB-1), "encoding", r"espace disque .* < réserve 1024 Mio \(encodage\)")
    def test_c06_other_encoder_and_telemetry_unchanged(self):
        for ph, label in (("admission", "avant lancement"), ("encoding", "encodage")):
            self.refused(reading(others=1), ph, rf"autre encodeur actif \(1\) \({label}\)")
            self.refused(None, ph, rf"télémétrie indisponible \({label}\)")
            self.refused(reading(now=-5.0), ph, rf"télémétrie invalide ou périmée \({label}\)")
            self.refused(reading(cpu=float("nan")), ph, "télémétrie invalide")

# --- 3. Moteur : encodage synthétique en cours ------------------------------------------------------------------------
class Clock:
    def __init__(self): self.t = 1000
    def mono(self): return self.t
    def wall(self): return START + self.t

class Encoding(unittest.TestCase):
    def setUp(self):
        self.root = BASE / uuid.uuid4().hex; self.root.mkdir()
        self.clock = Clock(); self.values = dict(ram=2*GIB, cpu=10, busy=10, free=50*GIB)
        self.e = Engine(self.root, secrets.token_bytes(32), initialize=True, clock=self.clock.wall, monotonic=self.clock.mono)
        resume(self.e); self.addCleanup(self.e.close)
    def sample(self): return Reading(self.clock.t, self.values["ram"], self.values["cpu"], self.values["busy"], self.values["free"], 0)
    def one(self, sql, args=()):
        with self.e.gate.connection() as db: return db.execute(sql, args).fetchone()[0]
    def test_e01_cpu_disk_and_ram_400_continue_ram_250_stops_cleanly(self):
        cid = self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            f = pool.submit(self.e.run_one, cid, self.sample, "cooperative")
            handles, folder = spawned(self.root)
            self.values.update(cpu=100, busy=100, ram=400*MIB)                     # charge du rendu lui-même
            time.sleep(1.5)
            self.assertFalse(f.done())                                              # aucun arrêt CPU / disque / 400 Mio
            self.values["ram"] = 250*MIB                                            # RAM critique
            with self.assertRaisesRegex(rest.ResourcePause, r"RAM 250 Mio < 300 Mio \(encodage\)"): f.result(8)
            observe_exit(self, handles)
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (cid,)), "RETRY")   # arrêt propre
        self.assertEqual(self.one("SELECT reason FROM render_attempt"), "RAM 250 Mio < 300 Mio (encodage)")
        self.assertEqual(self.one("SELECT detail FROM event WHERE action='PAUSE' ORDER BY rowid DESC LIMIT 1"),
                         "RAM 250 Mio < 300 Mio (encodage)")                         # journalisé, sans secret
    def test_e02_disk_reserve_threatened_during_encoding_stops(self):
        cid = self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            f = pool.submit(self.e.run_one, cid, self.sample, "cooperative")
            handles, folder = spawned(self.root)
            self.values["free"] = GIB - 1
            with self.assertRaisesRegex(rest.ResourcePause, r"espace disque .* \(encodage\)"): f.result(8)
            observe_exit(self, handles)
    def test_e03_min_ram_recorded_on_success(self):
        cid = self.e.new_cycle()
        self.values["ram"] = 900*MIB
        self.e.run_one(cid, self.sample, "short")
        self.assertEqual(self.e.encoding_min_ram, 900*MIB)
        self.assertEqual(self.one("SELECT detail FROM event WHERE action='ENCODING_RAM_MIN'"), "900 Mio")
    def test_e04_interval_300s_and_clock_back(self):
        with self.e.gate.tx() as db:                                                # plafond > 1 et historique de durée
            db.execute("UPDATE tier SET n=3"); past = self.clock.wall() - 2*86400
            old = db.execute("INSERT INTO cycle(epoch,start,cap,closed) VALUES(0,?,1,1)", (past,)).lastrowid
            db.execute("INSERT INTO video(cycle,at,done,elapsed,bytes,waiting,task_state) VALUES(?,?,?,19,0,0,'SIMULATED_COMPLETE')", (old, past, past))
        cid = self.e.new_cycle()
        self.e.run_one(cid, self.sample, "short")
        self.clock.t += 240                                                         # 4 min : refus
        with self.assertRaisesRegex(Blocked, "start cadence"): self.e.run_one(cid, self.sample, "short")
        self.clock.t += 60                                                          # 5 min : admis
        self.e.run_one(cid, self.sample, "short")
        self.clock.t -= 50                                                          # recul d'horloge : toujours détecté
        with self.assertRaises(rest.Critical): self.e.run_one(cid, self.sample, "short")
        self.assertEqual(self.one("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"), 1)

# --- 4. Encodeur : point de contrôle et échec d'allocation (encodage remplacé par un faux) ----------------------------
class FakeMeter:
    def __init__(self, **kw): self.kw = kw
    def read(self): return reading(now=time.monotonic(), **self.kw)
    def close(self): pass

class Encoder(unittest.TestCase):
    def setUp(self):
        self.enc = load_encoder()
        self.folder = BASE / uuid.uuid4().hex / uuid.uuid4().hex; self.folder.mkdir(parents=True)
    def cause(self):
        return json.loads((self.folder / "resource-stop.json").read_text(encoding="utf-8"))
    def checkpoint(self, **kw):
        self.enc.resource_checkpoint(self.folder, P, FakeMeter(**kw), adaptive.checked)
    def test_n01_checkpoint_encoding_phase(self):
        self.checkpoint(cpu=100, busy=100, ram=400*MIB)                             # continue
        with self.assertRaises(SystemExit) as cm: self.checkpoint(ram=250*MIB)
        self.assertEqual(cm.exception.code, 70)
        self.assertEqual(self.cause(), {"cause": "ressources", "detail": "RAM 250 Mio < 300 Mio (encodage)"})
    def test_n02_checkpoint_disk_reserve_and_stop_signal(self):
        with self.assertRaises(SystemExit): self.checkpoint(free=GIB-1)
        self.assertIn("espace disque", self.cause()["detail"])
        (self.folder / "stop.signal").touch()
        with self.assertRaises(InterruptedError): self.checkpoint()
    def run_entry(self, error):
        def fake_encode(frames, output, checkpoint):
            checkpoint(); raise error
        with patch("h264_native.require_render_authorization", lambda *a: None), \
             patch("h264_native.encode_original_frames", fake_encode), \
             patch("windows_meter.WindowsMeter", lambda: FakeMeter()):
            self.enc.real_entry(self.folder)
    def test_n03_allocation_failure_clean_stop(self):
        for error, detail in ((MemoryError(), "échec d'allocation mémoire (encodage)"),
                              (OSError("HRESULT 0x8007000E"), "E_OUTOFMEMORY (encodage)")):
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(SystemExit) as cm: self.run_entry(error)
                self.assertEqual(cm.exception.code, 70)
                self.assertEqual(self.cause(), {"cause": "allocation", "detail": detail})
                self.assertFalse((self.folder / "trial.mp4").exists())             # aucun trial.mp4
                (self.folder / "resource-stop.json").unlink()
    def test_n04_write_error_still_stops_same_classification(self):
        with self.assertRaises(OSError): self.run_entry(OSError("disque plein"))   # arrêt inchangé (même classement)
        self.assertEqual(self.cause()["cause"], "écriture")
    def test_n05_engine_classifies_resource_exit_as_technical(self):
        self.assertEqual(self.enc.RESOURCE_EXIT, 70)
        self.assertIn("ENCODER_EXIT", failures.TECHNICAL)

# --- 5. Anti-rejeu : jeton à usage unique, indépendant du délai -------------------------------------------------------
class Replay(test_a1_auth.Base):
    REAL_ENABLED = True
    def test_a01_replayed_token_refused_even_after_5_minutes(self):
        cid, token, attempt = self.ready_render()
        self.admit(cid, attempt, token); self.assertEqual(self.state_of(token), "CONSUMED")
        self.clock.t += 301
        with self.assertRaises(Blocked): self.admit(cid, attempt, token)
        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission WHERE attempt=?", (attempt,)), 1)
    def ready_render(self):
        self.set_pin(); cid = self.cycle(); token, attempt = self.grant(cid); return cid, token, attempt

# --- 6. Lanceur : causes affichées, RAM minimale, indicateur remis à false --------------------------------------------
class LauncherCauses(test_a2e2.Launcher):
    def test_l01_allocation_cause_displayed_flag_reset(self):
        def render_fail(cid, attempt, token):
            folder = self.root / attempt; folder.mkdir()
            (folder / "resource-stop.json").write_text(json.dumps({"cause": "allocation", "detail": "E_OUTOFMEMORY (encodage)"}), encoding="utf-8")
            raise failures.WorkerFailure("ENCODER_EXIT")
        ui = test_a2e2.FakeUI([TEST_PIN, TEST_PIN])
        orig = self.factory
        def factory(hook=None):
            make = orig(hook)
            def build():
                e = make(); e.render_h264 = render_fail; return e
            return build
        with patch.object(self, "factory", factory): code = self.launch(ui)
        self.assertEqual(code, 1)
        self.assertIn("Cause précise (encodeur) : allocation : E_OUTOFMEMORY (encodage)", ui.text())
        self.assertIs(self.flags()["real_render_enabled"], False)
        self.assertNotIn(TEST_PIN, ui.text())
        self.assertFalse(list(self.root.rglob("trial.mp4")))
    def test_l02_success_shows_min_ram(self):
        ui = test_a2e2.FakeUI([TEST_PIN, TEST_PIN])
        orig = self.factory
        def factory(hook=None):
            make = orig(hook)
            def build():
                e = make(); real = e.render_h264
                def render(cid, attempt, token):
                    real(cid, attempt, token); e.encoding_min_ram = 900*MIB
                e.render_h264 = render; return e
            return build
        with patch.object(self, "factory", factory): self.assertEqual(self.launch(ui), 0)
        self.assertIn("RAM minimale mesurée pendant l'encodage : 900 Mio", ui.text())
    def test_l03_engine_cause_displayed(self):
        ui = test_a2e2.FakeUI([TEST_PIN, TEST_PIN])
        orig = self.factory
        def factory(hook=None):
            make = orig(hook)
            def build():
                e = make()
                def render(cid, attempt, token): raise rest.ResourcePause("RAM 280 Mio < 300 Mio (encodage)")
                e.render_h264 = render; return e
            return build
        with patch.object(self, "factory", factory): self.assertEqual(self.launch(ui), 1)
        self.assertIn("RAM 280 Mio < 300 Mio (encodage)", ui.text())
        self.assertIs(self.flags()["real_render_enabled"], False)

if __name__ == "__main__":
    unittest.main(verbosity=2)
