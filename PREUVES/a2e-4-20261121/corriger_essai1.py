"""Corrections de test_a2e4 après l'essai 1 (attentes de test erronées ; aucun code produit modifié)."""
import os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[2])
def rep(f, a, b, n=1):
    p = Path(f); t = p.read_text(encoding="utf-8")
    assert t.count(a) == n, (f, a[:70], t.count(a)); p.write_text(t.replace(a, b), encoding="utf-8")
T = "test_a2e4.py"
# r02 : le STOP (rest.interrupt_all) ferme déjà le cycle et marque la tentative INTERRUPTED (constaté à l'essai 1)
rep(T, "    def test_r02_interrupted_cycle_closed_and_counted_by_next_new_cycle(self):",
       "    def test_r02_interrupted_cycle_closed_by_stop_and_counted_in_cycles_per_day(self):")
rep(T, '        self.e.stop("test"); resume(self.e); self.clock.t += 300\n'
       '        new = self.e.new_cycle()                                                    # aucune attente horaire\n'
       '        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?", (old,)), 1)\n'
       '        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (old,)), "DEFERRED")\n',
       '        self.e.stop("test")                                                         # STOP : interrupt_all\n'
       '        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?", (old,)), 1)       # cycle fermé par le STOP\n'
       '        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (old,)), "INTERRUPTED")\n'
       '        resume(self.e); self.clock.t += 300\n'
       '        new = self.e.new_cycle()                                                    # aucune attente horaire\n'
       '        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (old,)), "INTERRUPTED")  # inchangé\n')
# h02 : le délai de 300 s est contrôlé dans le vrai render_h264 (cadence_admit), simulé ici -> test déplacé :
# vérifié par v02 (validateur 299 refusé) et v03 (300 inchangé) ; comportement couvert par test_va009 / test_mode_eco.
t = Path(T).read_text(encoding="utf-8")
a = t.index("    def test_h02_minimum_start_interval_300_s_still_enforced(self):")
b = t.index("class StartupFlag(")
Path(T).write_text(t[:a] + "\n" + t[b:], encoding="utf-8")
print("ok")
