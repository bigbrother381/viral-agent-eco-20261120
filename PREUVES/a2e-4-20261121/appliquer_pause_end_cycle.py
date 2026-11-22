"""A2e-4, décision de Billel (21/11) : pause fixe de 6 h après une décision END_CYCLE (20 échecs techniques).
Lecture seule de production_failure dans la transaction de new_cycle_in_db ; constante SIX_HOURS (non réglable).
Ajoute aussi les tests correspondants dans test_a2e4.py. Remplacements exacts et comptés."""
import os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[2])
def rep(f, a, b, n=1):
    p = Path(f); t = p.read_text(encoding="utf-8")
    assert t.count(a) == n, (f, a[:70], t.count(a)); p.write_text(t.replace(a, b), encoding="utf-8")

rep("adaptive.py",
    '            raise Blocked("cycle cadence")\n',
    '            raise Blocked("cycle cadence")\n'
    '        # A2e-4 (Billel) : la cadence est un volume (0 h), MAIS une série de 20 échecs techniques (END_CYCLE) impose\n'
    '        # toujours une pause FIXE de 6 h avant tout nouveau cycle. Lecture seule ; non réglable par policy.json.\n'
    '        ended = db.execute("SELECT MAX(observed) FROM production_failure WHERE action=\'END_CYCLE\'").fetchone()[0]\n'
    '        if ended is not None and now-ended < SIX_HOURS:\n'
    '            raise Blocked("cycle cadence after END_CYCLE: 6 h pause after 20 technical failures")\n')

rep("test_a2e4.py", "class Chained(test_a2e2.Launcher):",
'''import test_failures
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

class Chained(test_a2e2.Launcher):''')
print("ok")
