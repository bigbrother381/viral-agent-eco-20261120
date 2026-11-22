"""Correction du 20/11/2026 : ordre plafond / budget dans l'aperçu d'admission. Hors ligne, données fictives."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_pilot as fixture

class OrdrePlafondBudget(unittest.TestCase):
    def setUp(self):
        self.c=fixture.PilotTests("test_01_boot_stop_refusal_and_explicit_separate_rearm")
        self.c.setUp()
        self.addCleanup(self.c.tearDown)

    def test_cap_message_when_cap_blocks(self):
        c=self.c;c.running();c.clock.t+=19
        self.assertEqual(c.command("tick")["done"],1)
        view=c.command("start")
        self.assertEqual(view["code"],"refused")
        self.assertEqual(c.p.reason,"Le plafond du cycle est atteint.")
        self.assertFalse(view["can_start"])
        self.assertEqual(view["admission_reason"],"Le plafond du cycle est atteint.")
        self.assertIsNone(c.p.active)

    def test_budget_message_when_budget_blocks(self):
        # Un échec technique occupe la seule place du cycle sans le compléter :
        # done=0 < plafond=1, c'est donc bien le budget qui bloque.
        c=self.c;c.running();c.e.report_failure(c.p.active[2],"ENCODER_EXIT")
        c.command("tick");self.assertIsNone(c.p.active)
        self.assertEqual(c.n("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
        self.assertEqual(c.n("SELECT cap FROM cycle"),1)
        view=c.command("start")
        self.assertEqual(view["code"],"refused")
        self.assertEqual(c.p.reason,"Le budget du cycle est atteint.")
        self.assertFalse(view["can_start"])
        self.assertEqual(view["admission_reason"],"Le budget du cycle est atteint.")
        self.assertIsNone(c.p.active)
        self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt"),1)

if __name__=="__main__":unittest.main(verbosity=2)
