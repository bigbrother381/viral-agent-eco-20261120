"""Mode économique : cadence 2 h, production séquentielle, faux COMPLETE, RAM et réarmement.
Hors ligne : horloge et RAM fictives (fixture du banc de pilotage), aucun encodeur, aucun fichier vidéo."""
from pathlib import Path
import json
import sqlite3
import sys
import unittest
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_pilot as fixture
from test_pilot import Panel
from adaptive import Engine, policy
from stop_lab import Blocked
import eco_mode as eco
import quiz_guards as quiz
from production_failures import WorkerFailure

GIB=fixture.GIB
MIB=2**20
H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)
HERE=Path(__file__).resolve().parent

class Base(unittest.TestCase):
    def setUp(self):
        self.c=fixture.PilotTests("test_01_boot_stop_refusal_and_explicit_separate_rearm")
        self.c.setUp()
        self.addCleanup(self.c.tearDown)
    # helpers
    def tier(self,n):
        # Raise the cycle cap AND provide a synthetic duration history: without history the engine
        # conservatively caps a fresh cycle at one video, which would hide the 2 h rule behind the cap.
        with self.c.e.gate.tx() as db:
            db.execute("UPDATE tier SET n=?",(n,))
            past=self.c.clock.wall()-2*86400
            cid=db.execute("INSERT INTO cycle(epoch,start,cap,closed) VALUES(0,?,1,1)",(past,)).lastrowid
            db.execute("INSERT INTO video(cycle,at,done,elapsed,bytes,waiting,task_state) VALUES(?,?,?,19,0,0,'SIMULATED_COMPLETE')",(cid,past,past))
    def admissions(self):return self.c.n("SELECT COUNT(*) FROM quiz_admission")
    def cadence(self):
        with self.c.e.gate.connection() as db:
            r=db.execute("SELECT last_start,attempt FROM start_cadence").fetchone()
            return tuple(r) if r else None
    def queue(self):
        with self.c.e.gate.connection() as db:return eco.snapshot(db)
    def finish_running(self):
        self.c.clock.t+=19;self.assertEqual(self.c.command("tick")["status"],"Prêt")
    def control(self):return self.c.n("SELECT state FROM control")

class Cadence(Base):
    def test_c01_repeated_start_clicks_one_admission(self):
        c=self.c;c.armed()
        ids=[c.command("start")["challenge"] for _ in range(5)]
        self.assertEqual(len(set(ids)),5)
        c.p.apply("confirm",ids[0])                      # ancienne demande : refusée
        self.assertIsNone(c.p.active)
        c.command("start");req=c.p.pending["id"]
        for _ in range(4):c.p.apply("confirm",req)       # clics répétés sur Confirmer
        self.assertEqual(self.admissions(),1)
        self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt"),1)
        self.assertEqual(self.cadence()[1],req)
        self.assertEqual(c.p.snapshot()["status"],"Simulation en cours")

    def test_c02_simulated_restart_no_auto_start_state_kept(self):
        c=self.c;self.tier(5);eco.enqueue(c.e,"puzzle-A");eco.enqueue(c.e,"puzzle-B")
        c.running();stamp=self.cadence()
        c.e.close();c.boot(False)                         # redémarrage simulé
        for _ in range(5):c.clock.t+=5;c.command("tick")
        view=c.p.snapshot()
        self.assertEqual(view["status"],"STOP verrouillé");self.assertFalse(view["can_start"])
        self.assertIsNone(c.p.active)
        self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt WHERE state='RUNNING'"),0)
        self.assertEqual(self.cadence(),stamp)            # verrou de cadence conservé
        self.assertEqual([r[2] for r in self.queue()],["QUEUED","QUEUED"])  # file conservée, ordre intact
        c.armed()
        # Refused: the boot closed the cycle, so the stricter existing 6 h cycle rule answers first.
        self.assertIn("heures",c.command("start")["reason"])
        self.assertIsNone(c.p.pending);self.assertEqual(self.admissions(),1)

    def test_c03_clock_moving_back_blocks_and_locks(self):
        c=self.c;self.tier(5);c.running();self.finish_running()
        c.clock.t-=5
        view=c.command("start")
        self.assertFalse(view["can_start"]);self.assertIsNone(c.p.active)
        self.assertEqual(self.control(),"STOP")
        self.assertEqual(self.admissions(),1)
        for _ in range(3):c.clock.t+=H2;c.command("tick")    # aucune reprise automatique
        self.assertIsNone(c.p.active);self.assertEqual(self.control(),"STOP")

    def test_c04_inconsistent_timestamp_blocks_until_verified(self):
        c=self.c;c.armed()
        with c.e.gate.tx() as db:
            db.execute("INSERT INTO start_cadence VALUES(1,?,?)",(c.clock.wall()+3600,"f"*32))
        view=c.command("start")
        self.assertFalse(view["can_start"]);self.assertIsNone(c.p.pending)
        self.assertEqual(self.control(),"STOP")
        self.assertEqual(c.n("SELECT COUNT(*) FROM event WHERE action='STOP' AND actor='incident'"),1)
        c.armed()                                        # réarmement : toujours refusé
        self.assertFalse(c.p.snapshot()["can_start"])
        c.command("start");self.assertIsNone(c.p.pending)
        self.assertEqual(self.admissions(),0)

    def test_c05_interval_not_elapsed_refused(self):
        c=self.c;self.tier(5);c.running();t0=c.clock.t;self.finish_running()
        c.clock.t=t0+H2-1
        view=c.command("start")
        self.assertEqual(view["code"],"refused");self.assertIn("deux heures",c.p.reason)
        self.assertFalse(view["can_start"]);self.assertEqual(self.admissions(),1)

    def test_c06_interval_elapsed_allowed_only_if_other_conditions(self):
        c=self.c;self.tier(5);c.running();t0=c.clock.t;self.finish_running()
        c.clock.t=t0+H2
        c.m.ram=700*MIB                                  # RAM insuffisante : refus même après le délai (A2e-3)
        self.assertIn("768 Mio",c.command("start")["reason"]);self.assertEqual(self.admissions(),1)
        c.m.ram=2*GIB
        self.assertTrue(c.p.snapshot()["can_start"])
        self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
        self.assertEqual(self.admissions(),2)

    def test_c07_admitted_then_failed_counts(self):
        c=self.c;self.tier(5);c.running();t0=c.clock.t
        c.e.report_failure(c.p.active[2],"ENCODER_EXIT");c.command("tick")
        self.assertIsNone(c.p.active)
        c.clock.t=t0+H2-1
        self.assertIn("deux heures",c.command("start")["reason"])
        c.clock.t=t0+H2
        self.assertEqual(c.confirm("start")["status"],"Simulation en cours")

    def test_c08_refused_before_admission_does_not_count(self):
        c=self.c;c.armed()
        c.m.ram=700*MIB
        self.assertIn("768 Mio",c.command("start")["reason"])   # refus à la préparation (A2e-3)
        self.assertIsNone(self.cadence())
        c.m.ram=2*GIB;req=c.command("start")["challenge"]
        c.m.ram=700*MIB;c.p.apply("confirm",req)                # refus à la confirmation (A2e-3)
        self.assertIsNone(self.cadence());self.assertEqual(self.admissions(),0)
        c.m.ram=2*GIB                                           # pas d'attente : rien n'a été admis
        self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
        self.assertIsNotNone(self.cadence())

    def test_c09_no_parallel_production(self):
        c=self.c;c.running()
        with self.assertRaises(Blocked):Engine(c.root,c.key,initialize=False,clock=c.clock.wall,monotonic=c.clock.tick)
        with self.assertRaises(Blocked):
            with c.e.exclusive():pass
        with self.assertRaises(sqlite3.IntegrityError),c.e.gate.connection() as db:
            db.execute("INSERT INTO video(cycle,at,task_state) VALUES(1,0,'QUEUED')")
            db.execute("INSERT INTO render_attempt(task,folder,state,reason) VALUES(last_insert_rowid(),?,'RUNNING','')",(uuid.uuid4().hex,))
        with self.assertRaises(sqlite3.IntegrityError),c.e.gate.connection() as db:
            db.execute("INSERT INTO eco_queue(label,profile,state,created) VALUES('x','{}','RUNNING',0)")
            db.execute("INSERT INTO eco_queue(label,profile,state,created) VALUES('y','{}','RUNNING',0)")
        self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt WHERE state='RUNNING'"),1)

    def test_c10_lock_persists_after_interruption(self):
        # Admissions at T, T+H2, T+6h-100s in one cycle; STOP + reboot; at T+6h the 6 h cycle rule allows a
        # new cycle, so only the persisted H2 lock (last admission 100 s earlier) can refuse (A2e-3 : H2 = 300 s).
        c=self.c;self.tier(5);c.running();t0=c.clock.t;self.finish_running()
        c.clock.t=t0+H2;c.confirm("start");self.finish_running()
        c.clock.t=t0+21500;c.confirm("start");stamp=self.cadence()
        self.assertEqual(self.admissions(),3)
        c.command("stop")                                # interruption
        self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt WHERE state='INTERRUPTED'"),1)
        c.e.close();c.boot(False);c.armed()
        c.clock.t=t0+21600
        self.assertIn("deux heures",c.command("start")["reason"])
        self.assertEqual(self.cadence(),stamp)
        c.clock.t=t0+21500+H2
        self.assertEqual(c.confirm("start")["status"],"Simulation en cours")

    def test_c11_policy_cannot_lower_interval(self):
        p=json.loads((HERE/"policy.json").read_text(encoding="utf-8"))
        self.assertEqual(p["min_start_interval_seconds"],300)   # A2e-3
        bad=self.c.root/"policy-low.json"
        bad.write_text(json.dumps(dict(p,min_start_interval_seconds=299)),encoding="utf-8")
        with self.assertRaises(ValueError):policy(bad)

class Sequential(Base):
    def test_s01_fifo_one_at_a_time_no_auto_start_no_file(self):
        c=self.c;self.tier(5)
        for name in ("A","B","C"):eco.enqueue(c.e,name)
        c.armed()
        for _ in range(10):c.clock.t+=600;c.command("tick")      # aucune file ne démarre seule
        self.assertIsNone(c.p.active);self.assertEqual(self.admissions(),0)
        t0=c.clock.t;self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
        self.assertEqual([r[2] for r in self.queue()],["RUNNING","QUEUED","QUEUED"])
        self.finish_running()
        self.assertEqual([r[2] for r in self.queue()],["SIMULATED_DONE","QUEUED","QUEUED"])
        for _ in range(6):c.clock.t+=3*3600;c.command("tick")    # aucun rattrapage automatique
        self.assertIsNone(c.p.active);self.assertEqual(self.admissions(),1)
        self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
        self.assertEqual([r[1] for r in self.queue() if r[2]=="RUNNING"],["B"])
        self.assertEqual(list((HERE/"output").iterdir()),[])        # aucune sortie simulée
        self.assertEqual(c.n("SELECT COUNT(*) FROM video WHERE task_state='COMPLETE'"),0)

    def test_s02_failure_marks_item_no_chained_launch(self):
        c=self.c;self.tier(5);eco.enqueue(c.e,"A");eco.enqueue(c.e,"B")
        c.running();c.e.report_failure(c.p.active[2],"ENCODER_EXIT")
        for _ in range(20):c.clock.t+=600;c.command("tick")
        self.assertIsNone(c.p.active);self.assertEqual(self.admissions(),1)
        self.assertEqual([r[2] for r in self.queue()],["FAILED","QUEUED"])

    def test_s03_stop_and_pause_requeue_head_without_restart(self):
        c=self.c;self.tier(5);eco.enqueue(c.e,"A");eco.enqueue(c.e,"B")
        c.running();c.command("pause")
        self.assertEqual([r[2] for r in self.queue()],["QUEUED","QUEUED"])
        c.clock.t+=H2;c.confirm("start")
        self.assertEqual([r[1] for r in self.queue() if r[2]=="RUNNING"],["A"])
        c.command("stop")
        self.assertEqual([r[2] for r in self.queue()],["QUEUED","QUEUED"])
        self.assertEqual(c.p.snapshot()["status"],"STOP verrouillé")
        for _ in range(5):c.clock.t+=H2;c.command("tick")
        self.assertIsNone(c.p.active)

    def test_s04_config_profile_and_output(self):
        conf=eco.load_config()
        self.assertEqual(conf["video"],dict(width=1080,height=1920,fps=30,seconds=18,frames=540))
        self.assertEqual(Path(conf["output_dir"]).resolve(),(HERE/"output").resolve())
        self.assertEqual((quiz.WIDTH,quiz.HEIGHT),(1080,1920))
        base=json.loads((HERE/"eco_config.json").read_text(encoding="utf-8"))
        for change in (dict(video=dict(base["video"],width=720)),dict(video=dict(base["video"],frames=539)),
                       dict(output_dir=r"C:\Users\Public\AppData\Local\Temp\out"),dict(parallel_renders=2),
                       dict(simulation_only=False)):
            bad=self.c.root/("conf-"+uuid.uuid4().hex+".json")
            bad.write_text(json.dumps(dict(base,**change)),encoding="utf-8")
            with self.subTest(change=change),self.assertRaises(ValueError):eco.load_config(bad)

class FakeComplete(Base):
    def test_f01_simulation_never_complete_and_fake_complete_refused(self):
        c=self.c;c.running();self.finish_running()
        self.assertEqual(c.n("SELECT task_state FROM video"),"SIMULATED_COMPLETE")
        with c.e.gate.connection() as db:
            for sql,args in (("UPDATE video SET task_state='COMPLETE',bytes=1000",()),
                             ("UPDATE render_attempt SET state='COMPLETE'",()),
                             ("INSERT INTO video(cycle,at,done,bytes,task_state) VALUES(1,0,1,99,'COMPLETE')",())):
                with self.subTest(sql=sql),self.assertRaises(sqlite3.IntegrityError):db.execute(sql,args)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE eco_queue SET state='COMPLETE'") if db.execute("SELECT COUNT(*) FROM eco_queue").fetchone()[0] else \
                db.execute("INSERT INTO eco_queue(label,profile,state,created) VALUES('x','{}','COMPLETE',0)")
        self.assertEqual(c.n("SELECT COUNT(*) FROM quiz_output"),0)

    def test_f02_fake_file_is_not_a_valid_mp4(self):
        p=self.c.root/"faux-rendu.bin"
        for payload in (b"",b"ftyp",b"\x00\x00\x00\x18ftypisom"+b"\x00"*64):
            p.write_bytes(payload)
            with self.subTest(size=len(payload)):
                if not payload:
                    with self.assertRaisesRegex(WorkerFailure,"OUTPUT_EMPTY"),quiz.output_candidate(p):pass
                else:
                    with quiz.output_candidate(p) as opened,self.assertRaises((ValueError,OSError)):
                        quiz.validate_mp4(p,opened,{},lambda:None)

class RamAndRearm(Base):
    def test_r01_ram_floor_boundary(self):
        c=self.c;c.armed()
        c.m.ram=768*MIB-1   # A2e-3 : plancher 768 Mio avant lancement
        self.assertFalse(c.p.snapshot()["can_start"]);self.assertIn("768 Mio",c.command("start")["reason"])
        c.m.ram=768*MIB
        self.assertTrue(c.p.snapshot()["can_start"])

    def phase(self):return self.c.n("SELECT phase FROM resource_state ORDER BY cycle DESC LIMIT 1")

    def test_r02_rearm_needs_125_gib_stable_60s_and_120s_after_pause(self):
        c=self.c;c.running()
        c.m.ram=250*MIB;self.assertEqual(c.command("tick")["status"],"En pause");paused=c.clock.t   # A2e-3 : < 300 Mio
        c.m.ram=768*MIB-1                                  # au-dessus du seuil critique, sous le seuil de reprise
        for _ in range(60):c.clock.t+=5;c.command("tick")
        self.assertEqual(self.phase(),"PAUSE")
        c.m.ram=768*MIB                                    # A2e-3 : reprise dès 768 Mio stables pendant 15 s
        c.clock.t+=5;c.command("tick");first=c.clock.t        # premier échantillon stable
        while c.clock.t-first<10:c.clock.t+=5;c.command("tick")
        self.assertEqual(self.phase(),"PAUSE")               # 10 s stables : insuffisant
        c.clock.t+=5;c.command("tick")
        self.assertEqual(self.phase(),"REPRISE")             # 15 s stables et >120 s depuis la pause
        self.assertGreaterEqual(c.clock.t-paused,120)
        self.assertIsNone(c.p.active)                        # aucune reprise automatique

    def test_r03_stable_early_still_waits_120s(self):
        c=self.c;c.running()
        c.m.ram=250*MIB;c.command("tick");paused=c.clock.t   # A2e-3 : < 300 Mio pendant l'encodage
        c.m.ram=2*GIB
        while c.clock.t-paused<115:c.clock.t+=5;c.command("tick")
        self.assertEqual(self.phase(),"PAUSE")               # stable depuis >15 s mais <120 s
        while c.clock.t-paused<125:c.clock.t+=5;c.command("tick")
        self.assertEqual(self.phase(),"REPRISE")
        self.assertIsNone(c.p.active)

if __name__=="__main__":unittest.main(verbosity=2)
