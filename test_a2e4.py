"""A2e-4 « zéro attente ». Tout est simulé : moteurs, journaux, ancres, PIN et réglages de TEST dans des dossiers
temporaires de la copie ; render_h264 SIMULÉ (aucun encodeur, aucun fichier vidéo). Jamais la vraie configuration,
jamais tableau_de_bord.main() ni render_once.main().
1) cadence : hours_between_cycles 0..24, cycles_per_day 1..12 (volume) ; stages, cycle_max, day_max, 300 s inchangés.
2) réutilisation du cycle : NON appliquée (décision de Billel) — les tests prouvent pourquoi (époque du STOP) et
   comment un cycle interrompu (cas de 04:04) est traité par new_cycle().
3) tableau de bord : indicateur remis à false au démarrage si le verrou du journal est libre ; rien sinon."""
import hashlib
import json
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adaptive
from adaptive import Engine, policy, DAY
import eco_mode
from stop_lab import Blocked
from test_light import BASE, resume
from test_a2e3 import Clock
import test_a2e2
from test_a2e2 import FakeUI, TEST_PIN
from test_a2e2 import setUpModule, tearDownModule            # garde : aucune API réelle du journal d'événements
import tableau_de_bord as TDB

AVANT = HERE / "PREUVES" / "a2e-4-20261121" / "avant"

class Cycles(unittest.TestCase):
    def setUp(self):
        self.root = BASE / uuid.uuid4().hex; self.root.mkdir()
        self.clock = Clock()
        self.e = Engine(self.root, secrets.token_bytes(32), initialize=True, clock=self.clock.wall, monotonic=self.clock.mono)
        resume(self.e); self.addCleanup(lambda: self.e.close())
    def one(self, sql, args=()):
        with self.e.gate.connection() as db: return db.execute(sql, args).fetchone()[0]

class Cadence(Cycles):
    def test_c01_two_cycles_back_to_back_without_waiting(self):
        a = self.e.new_cycle(); b = self.e.new_cycle()                            # aucune avance d'horloge
        self.assertGreater(b, a)
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?", (a,)), 1)  # l'ancien est fermé
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?", (b,)), 0)
    def test_c02_twelve_per_day_then_thirteenth_refused(self):
        for _ in range(12): self.e.new_cycle(); self.clock.t += 60
        with self.assertRaisesRegex(Blocked, "cycle cadence"): self.e.new_cycle()   # recent >= cycles_per_day
        self.assertEqual(self.one("SELECT COUNT(*) FROM cycle"), 12)
        self.clock.t += DAY                                                         # fenêtre glissante de 24 h
        self.e.new_cycle()
    def test_c03_hour_gap_rule_still_in_code(self):
        self.e.p = dict(self.e.p, hours_between_cycles=6)                            # le contrôle d'écart existe toujours
        self.e.new_cycle()
        with self.assertRaisesRegex(Blocked, "cycle cadence"): self.e.new_cycle()
        self.clock.t += 6 * 3600; self.e.new_cycle()
    def test_c04_quotas_unchanged(self):
        cid = self.e.new_cycle()
        self.assertEqual(self.one("SELECT cap FROM cycle WHERE id=?", (cid,)), 1)    # cap = min(cycle_max, palier 1)

class Validator(unittest.TestCase):
    def check(self, **changes):
        conf = json.loads((HERE / "policy.json").read_text(encoding="utf-8")); conf.update(changes)
        path = BASE / f"policy-de-test-{uuid.uuid4().hex}.json"; path.write_text(json.dumps(conf), encoding="utf-8")
        try: return policy(path)
        finally: path.unlink()
    def test_v01_bounds(self):
        for k, bad in (("hours_between_cycles", -1), ("hours_between_cycles", 25), ("hours_between_cycles", 1.5),
                       ("cycles_per_day", 0), ("cycles_per_day", 13)):
            with self.subTest(k=k, v=bad), self.assertRaisesRegex(ValueError, k): self.check(**{k: bad})
        for k, ok in (("hours_between_cycles", 0), ("hours_between_cycles", 24), ("cycles_per_day", 1), ("cycles_per_day", 12)):
            with self.subTest(k=k, v=ok): self.assertEqual(self.check(**{k: ok})[k], ok)
    def test_v02_other_limits_still_refused(self):
        for changes in (dict(queue_limit=0), dict(queue_limit=101), dict(max_storage_bytes=0), dict(max_storage_bytes=10**10 + 1),
                        dict(ram_floor_bytes=768 * 2**20 - 1), dict(cpu_limit=96), dict(stages=[1, 5, 21]), dict(stages=[1, 5]), dict(stages=[5, 1, 20]), dict(stages=[1, 20, 5]),
                        dict(cycle_max=21), dict(day_max=81), dict(min_start_interval_seconds=299)):
            with self.subTest(**{k: str(v) for k, v in changes.items()}), self.assertRaises(ValueError): self.check(**changes)
    def test_v03_policy_file_values(self):
        p = policy(); old = json.loads((AVANT / "policy.json").read_text(encoding="utf-8"))
        self.assertEqual((p["hours_between_cycles"], p["cycles_per_day"]), (0, 12))
        for k, v in old.items():
            if k not in ("hours_between_cycles", "cycles_per_day"):
                with self.subTest(k=k): self.assertEqual(p[k], v)                    # tout le reste inchangé

class CycleReuse(Cycles):
    """Point 2 non appliqué (décision de Billel) : pourquoi, et traitement d'un cycle interrompu (cas de 04:04)."""
    def test_r01_previous_epoch_cycle_unusable_after_stop_and_rearm(self):
        cid = self.e.new_cycle()
        self.e.stop("test"); resume(self.e)                                         # STOP puis réarmement : nouvelle époque
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?", (cid,)), 1)       # 1re protection : fermé par le STOP
        with self.e.gate.connection() as db: epoch = self.e.gate.state(db)[1]
        self.assertNotEqual(self.one("SELECT epoch FROM cycle WHERE id=?", (cid,)), epoch)  # 2e protection : autre époque
        with self.e.gate.connection() as db, self.assertRaisesRegex(Blocked, "closed cycle or expired authorization"):
            self.e._window(db, cid)
    def test_r02_interrupted_cycle_closed_by_stop_and_counted_in_cycles_per_day(self):
        old = self.e.new_cycle()
        # fixture de TEST : une tentative interrompue (RETRY) dans le journal TEMPORAIRE, comme un arrêt sur ressources
        with self.e.gate.tx() as db:
            db.execute("INSERT INTO video(cycle,at,task_state) VALUES(?,?,'RETRY')", (old, self.e.now(db)))
        self.e.stop("test")                                                         # STOP : interrupt_all
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?", (old,)), 1)       # cycle fermé par le STOP
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (old,)), "INTERRUPTED")
        resume(self.e); self.clock.t += 300
        new = self.e.new_cycle()                                                    # aucune attente horaire
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (old,)), "INTERRUPTED")  # inchangé
        self.assertEqual(self.one("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"), 0)   # pas compté dans day_max
        with self.e.gate.connection() as db:
            recent = db.execute("SELECT COUNT(*) FROM cycle WHERE start>?", (self.e.now(db) - DAY,)).fetchone()[0]
        self.assertEqual(recent, 2)                                                  # compté dans les 12 cycles du jour
        self.assertNotEqual(old, new)
    def test_r04_epoch_alone_still_refuses_a_reopened_old_cycle(self):
        cid = self.e.new_cycle()
        self.e.stop("test"); resume(self.e)
        with self.e.gate.tx() as db:                                                # fixture de TEST : 1re protection
            db.execute("UPDATE cycle SET closed=0 WHERE id=?", (cid,))              # neutralisée dans le journal TEMPORAIRE
        with self.e.gate.connection() as db, self.assertRaisesRegex(Blocked, "closed cycle or expired authorization"):
            self.e._window(db, cid)                                                 # 2e protection : l'époque
    def test_r03_render_once_unchanged(self):
        self.assertEqual(hashlib.sha256((HERE / "render_once.py").read_bytes()).hexdigest(),
                         hashlib.sha256((AVANT / "render_once.py").read_bytes()).hexdigest())
        self.assertEqual((HERE / "render_once.py").read_text(encoding="utf-8").count("engine.new_cycle()"), 1)

import test_failures
class EndCyclePause(unittest.TestCase):
    """Décision de Billel : 20 échecs techniques (END_CYCLE) -> pause fixe de 6 h avant tout nouveau cycle."""
    setUp = test_failures.ProductionFailures.setUp                                 # journal TEMPORAIRE, palier synthétique
    sample = test_failures.ProductionFailures.sample
    intent = test_failures.ProductionFailures.intent
    simulated_fail = test_failures.ProductionFailures.simulated_fail
    def test_e01_six_hour_pause_after_end_cycle(self):
        cid = self.e.new_cycle()
        actions = [self.simulated_fail(cid).action for _ in range(20)]
        self.assertEqual(actions[-1], "END_CYCLE"); self.assertEqual(set(actions[:-1]), {"NEXT_TASK"})
        with self.assertRaisesRegex(Blocked, "after END_CYCLE"): self.e.new_cycle()
        self.clock.t += adaptive.SIX_HOURS - 1
        with self.assertRaisesRegex(Blocked, "after END_CYCLE"): self.e.new_cycle()
        self.clock.t += 1; self.e.new_cycle()                                       # 6 h écoulées : accepté
    def test_e02_fewer_failures_no_pause(self):
        cid = self.e.new_cycle()
        for _ in range(19): self.assertEqual(self.simulated_fail(cid).action, "NEXT_TASK")
        self.e.new_cycle()                                                          # 19 échecs : aucune pause
    def test_e03_pause_not_configurable(self):
        cid = self.e.new_cycle()
        for _ in range(20): self.simulated_fail(cid)
        self.e.p = dict(self.e.p, hours_between_cycles=0, cycles_per_day=12)
        with self.assertRaisesRegex(Blocked, "after END_CYCLE"): self.e.new_cycle()

class Chained(test_a2e2.Launcher):
    """Le refus du 21/11 à 09:52 (« cycle cadence ») : deux essais à 5 min d'écart sont désormais acceptés."""
    def enable(self):
        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
        self.settings.write_text(json.dumps(conf), encoding="utf-8")                # réglage de TEST
    def test_h01_two_trials_five_minutes_apart(self):
        self.assertEqual(self.launch(FakeUI([TEST_PIN, TEST_PIN])), 0)
        self.clock.t += 301; self.enable()
        ui = FakeUI([TEST_PIN, TEST_PIN])
        self.assertEqual(self.launch(ui), 0, ui.text())
        self.assertNotIn("cycle cadence", ui.text()); self.assertEqual(len(self.renders), 2)
        self.assertFalse(self.flags()["real_render_enabled"])

class StartupFlag(test_a2e2.Launcher):
    def set_flag(self, value):
        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = value
        self.settings.write_text(json.dumps(conf), encoding="utf-8")
    def factory_plain(self):
        return lambda: Engine(self.root, self.key, initialize=False, clock=self.clock.wall, monotonic=self.clock.tick,
                              settings=self.settings, pin_store=self.pin_store)
    def test_i01_true_and_lock_free_becomes_false(self):
        self.set_flag(True); self.e.close()                                         # verrou libre
        engine, error, reset = TDB.open_and_reset(self.factory_plain())
        try:
            self.assertIsNone(error); self.assertTrue(reset)
            self.assertFalse(eco_mode.load_flags(self.settings)["real_render_enabled"])
        finally:
            engine.close()
        self.boot(False)
    def test_i02_true_and_lock_taken_untouched(self):
        self.set_flag(True); before = self.settings.read_bytes()                    # self.e détient le verrou
        engine, error, reset = TDB.open_and_reset(self.factory_plain())
        self.assertIsNone(engine); self.assertIn("déjà utilisé", error); self.assertFalse(reset)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertTrue(eco_mode.load_flags(self.settings)["real_render_enabled"])
    def test_i03_false_untouched(self):
        self.set_flag(False); before = self.settings.read_bytes(); self.e.close()
        engine, error, reset = TDB.open_and_reset(self.factory_plain())
        try:
            self.assertFalse(reset); self.assertEqual(self.settings.read_bytes(), before)  # rien n'est écrit
        finally:
            engine.close()
        self.boot(False)
    def test_i04_main_uses_it_and_shows_message(self):
        src = (HERE / "tableau_de_bord.py").read_text(encoding="utf-8")
        main = src[src.index("def main():"):]
        self.assertIn("open_and_reset(", main); self.assertNotIn("open_engine(", main)
        self.assertIn("indicateur remis à false au démarrage", main)

if __name__ == "__main__":
    unittest.main(verbosity=2)
