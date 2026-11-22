"""Observation (précision 2 de Billel) : ce que devient une vidéo en PAUSE pendant l'intervalle de 2 h.
Ces tests DÉCRIVENT le comportement réel actuel ; ils ne le modifient pas. Banc du panneau, horloge et RAM
fictives, simulation sans processus ni média."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_pilot as fixture
import eco_mode as eco

GIB=fixture.GIB
H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)

class PauseDuringInterval(unittest.TestCase):
    def setUp(self):
        self.c=fixture.PilotTests("test_01_boot_stop_refusal_and_explicit_separate_rearm")
        self.c.setUp();self.addCleanup(self.c.tearDown)
        eco.enqueue(self.c.e,"puzzle-A")
    def video(self,vid):
        with self.c.e.gate.connection() as db:
            return tuple(db.execute("SELECT cycle,task_state,done FROM video WHERE id=?",(vid,)).fetchone())
    def queue(self):
        with self.c.e.gate.connection() as db:return eco.snapshot(db)

    def test_p1_manual_pause_waits_as_retry_then_same_video_resumes(self):
        c=self.c;c.running();cid,task,first,_=c.p.active
        c.command("pause")
        self.assertEqual(self.video(task),(cid,"RETRY",None))              # en attente, non terminée
        self.assertEqual(c.n("SELECT state FROM render_attempt WHERE folder=?",(first,)),"INTERRUPTED")
        self.assertEqual([q[2] for q in self.queue()],["QUEUED"])          # remise en tête de file
        self.assertEqual(c.p.snapshot()["status"],"En pause")
        for _ in range(5):c.clock.t+=50;c.command("tick")                  # 250 s (< H2) : rien ne repart seul
        self.assertIsNone(c.p.active);self.assertEqual(self.video(task)[1],"RETRY")
        self.assertIn("deux heures",c.command("start")["reason"])
        c.clock.t+=H2-250
        view=c.confirm("start")
        self.assertEqual(view["status"],"Simulation en cours")
        self.assertEqual(c.p.active[1],task)                                # MÊME vidéo (même ligne video)
        self.assertNotEqual(c.p.active[2],first)                            # nouvelle tentative
        self.assertEqual(view["progress"],0)                                # la simulation repart de zéro
        self.assertEqual(self.queue()[0][2:4],("RUNNING",task))

    def test_p2_pause_outliving_6h_cycle_window_video_deferred_new_video_created(self):
        c=self.c;c.running();cid,task,_,_=c.p.active
        c.m.ram=250*2**20;self.assertEqual(c.command("tick")["status"],"En pause")   # pause ressources (A2e-3 : < 300 Mio)
        for _ in range(70):c.clock.t+=300;c.command("tick")                     # RAM basse pendant ~5 h 50
        self.assertEqual(self.video(task)[1],"RETRY")
        c.m.ram=2*GIB;c.clock.t+=600;c.command("tick")                         # fenêtre de 6 h dépassée
        view=c.confirm("start")
        self.assertEqual(view["status"],"Simulation en cours")
        new_cid,new_task,_,_=c.p.active
        self.assertNotEqual(new_task,task);self.assertNotEqual(new_cid,cid)
        self.assertEqual(self.video(task),(cid,"DEFERRED",None))           # l'ancienne vidéo : reportée, jamais reprise
        self.assertEqual(self.queue()[0][2:4],("RUNNING",new_task))         # l'élément de file suit la nouvelle vidéo

    def test_p3_stop_during_interval_video_interrupted_for_good(self):
        c=self.c;c.running();cid,task,_,_=c.p.active
        c.command("pause");c.clock.t+=600;c.command("stop")
        self.assertEqual(self.video(task),(cid,"INTERRUPTED",None))
        self.assertEqual(c.n("SELECT closed FROM cycle WHERE id=?",(cid,)),1)
        self.assertEqual([q[2] for q in self.queue()],["QUEUED"])
        c.armed();c.clock.t+=21600
        c.confirm("start")
        self.assertNotEqual(c.p.active[1],task)                             # nouvelle vidéo, l'ancienne n'est pas reprise
        self.assertEqual(self.video(task)[1],"INTERRUPTED")

    def test_p4_reboot_during_interval_same_as_stop(self):
        c=self.c;c.running();cid,task,_,_=c.p.active
        c.command("pause");c.e.close();c.boot(False)
        self.assertEqual(self.video(task),(cid,"INTERRUPTED",None))
        self.assertEqual(c.p.snapshot()["status"],"STOP verrouillé")
        self.assertEqual([q[2] for q in self.queue()],["QUEUED"])

    def test_p5_resource_pause_recovers_but_still_waits_2h(self):
        c=self.c;c.running();cid,task,_,_=c.p.active
        c.m.ram=250*2**20;c.command("tick")   # A2e-3 : < 300 Mio pendant l'encodage
        c.m.ram=2*GIB
        for _ in range(30):c.clock.t+=5;c.command("tick")                  # ressources stables, phase REPRISE
        self.assertEqual(c.n("SELECT phase FROM resource_state WHERE cycle=?",(cid,)),"REPRISE")
        self.assertIsNone(c.p.active)
        self.assertIn("deux heures",c.command("start")["reason"])
        c.clock.t+=H2
        c.confirm("start");self.assertEqual(c.p.active[1],task)            # même vidéo, dans la fenêtre

if __name__=="__main__":unittest.main(verbosity=2)
