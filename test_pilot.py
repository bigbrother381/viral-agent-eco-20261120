"""Offline control-panel regressions. SQLite and permissions are those of the real isolated bench."""
from unittest.mock import patch
import sqlite3
from pathlib import Path
import secrets
import sys
import time
import unittest
import uuid

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from pipe_controller import Commands
from pilot import Panel,Engine,Reading,GIB,Blocked

class Clock:
    def __init__(self):self.t=1000
    def wall(self):return 1800000000+self.t
    def tick(self):return self.t

class Meter:
    def __init__(self,clock):
        self.clock=clock;self.ram=2*GIB;self.missing=False;self.offset=0;self.cpu=12;self.busy=10;self.free=50*GIB;self.others=0
    def read(self):
        if self.missing:return None
        return Reading(self.clock.t+self.offset,self.ram,self.cpu,self.busy,self.free,self.others)

class TestCodeUI:
    """A1.2c-1 : interface de TEST de remise du code de secours (tests isolés uniquement)."""
    def show_code(self,code,generation,install):
        import recovery_code;g=recovery_code.groups(code);return g[2],g[5]
    def info(self,text):pass

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.root=HERE/"essais"/uuid.uuid4().hex;self.root.mkdir(parents=True)
        self.clock=Clock();self.m=Meter(self.clock);self.key=secrets.token_bytes(32)
        # A1.1 M2 : le réarmement exige le PIN ; PIN de TEST aléatoire, dans le dossier temporaire du test.
        self.pin="".join(secrets.choice("0123456789") for _ in range(10))
        self.boot(True)
    def boot(self,create):
        self.e=Engine(self.root,self.key,initialize=create,clock=self.clock.wall,monotonic=self.clock.tick,
                      pin_store=self.root/"pin-de-test.json")
        if create:self.e.configure_owner_pin(self.pin,TestCodeUI())
        self.p=Panel(self.e,self.m,True)
    def tearDown(self):
        try:self.p.stop("test-close")
        finally:self.e.close()
        self.assertFalse(list(self.root.rglob("*.mp4")))
    def command(self,cmd):
        self.p.apply(cmd,self.pin if cmd=="arm" else "")
        return self.p.snapshot()
    def confirm(self,kind):
        state=self.command(kind);self.assertEqual(state["pending"],kind)
        self.p.apply("confirm",state["challenge"])
        return self.p.snapshot()
    def armed(self):self.assertEqual(self.confirm("arm")["status"],"Prêt")
    def running(self):
        self.armed()
        self.assertEqual(self.confirm("start")["status"],"Simulation en cours")
    def n(self,sql,args=()):
        with self.e.gate.connection() as db:return db.execute(sql,args).fetchone()[0]
    def test_01_boot_stop_refusal_and_explicit_separate_rearm(self):
        self.assertEqual(self.command("start")["code"],"refused")
        self.assertIn("STOP GLOBAL",self.p.reason)
        self.armed()
        self.assertIsNone(self.p.active)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_02_cancel_and_expire_without_start_or_cycle(self):
        self.armed()
        req=self.command("start")["challenge"]
        self.command("cancel");self.p.apply("confirm",req)
        self.assertEqual(self.p.reason_id,"refused")
        req=self.command("start")["challenge"]
        self.clock.t+=46
        self.p.apply("confirm",req)
        self.assertIn("expirée",self.p.reason)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_03_double_click_consumes_once_and_binds_exact_attempt(self):
        self.armed();req=self.command("start")["challenge"]
        self.p.apply("confirm",req);self.p.apply("confirm",req)
        self.assertEqual(self.p.reason_id,"refused")
        self.assertEqual(self.n("SELECT count(*) FROM quiz_admission WHERE attempt=?",(req,)),1)
        self.assertEqual(self.n("SELECT count(*) FROM render_attempt WHERE folder=?",(req,)),1)
    def test_04_ram_drops_at_confirmation_no_permit_spent(self):
        self.armed();req=self.command("start")["challenge"]
        self.m.ram=700*2**20;self.p.apply("confirm",req)   # A2e-3 : plancher 768 Mio avant lancement
        self.assertIn("768 Mio",self.p.reason)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
        self.assertIsNone(self.p.active)
    def test_05_unavailable_stale_cpu_disk_and_other_encoder(self):
        self.armed()
        # A2e-3 : CPU >= 95 % ; activité disque : plus aucun refus ; réserve disque 1 Gio + prévision + pic.
        for attr,bad,expected in (("missing",True,"indisponible"),("offset",-3,"périmée"),("cpu",95,"CPU 95 %"),
                                  ("free",GIB,"espace disque"),("others",1,"encodeur")):
            with self.subTest(attr=attr):
                old=getattr(self.m,attr);setattr(self.m,attr,bad)
                self.assertIn(expected,self.command("start")["reason"])
                setattr(self.m,attr,old)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_06_pause_requires_new_grant_same_task_no_double_count(self):
        self.running();initial=self.p.active
        self.assertEqual(self.command("pause")["status"],"En pause")
        self.clock.t+=60;self.command("tick");self.assertIsNone(self.p.active)
        # Ecart E1 (mode economique) : la reprise est une nouvelle admission, soumise aux 2 h.
        self.assertIn("deux heures",self.command("start")["reason"])
        self.clock.t+=7200
        self.assertEqual(self.confirm("start")["status"],"Simulation en cours")
        self.assertEqual(initial[1],self.p.active[1]);self.assertNotEqual(initial[2],self.p.active[2])
        self.assertEqual(self.n("SELECT count(*) FROM quiz_admission"),2)
        self.assertEqual(self.p.snapshot()["errors"],0)
    def test_07_stop_invalidates_visible_confirmation(self):
        self.armed();req=self.command("start")["challenge"]
        self.command("stop");self.p.apply("confirm",req)
        self.assertEqual(self.p.snapshot()["status"],"STOP verrouillé")
        self.assertIsNone(self.p.active);self.assertIsNone(self.p.pending)
    def test_08_stop_during_work_and_reboot_remain_locked(self):
        self.running();self.command("stop")
        self.assertEqual(self.n("SELECT count(*) FROM render_attempt WHERE state='RUNNING'"),0)
        self.e.close();self.boot(False)
        self.assertEqual(self.p.snapshot()["status"],"STOP verrouillé")
        self.assertEqual(self.command("start")["code"],"refused")
        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission"),1)
    def test_09_resource_pause_stable_recovery_no_automatic_task(self):
        self.running();self.m.ram=250*2**20   # A2e-3 : arrêt pendant l'encodage sous 300 Mio
        self.assertEqual(self.command("tick")["status"],"En pause")
        self.m.ram=2*GIB
        self.assertEqual(self.command("start")["code"],"refused")
        for i in range(25):
            self.clock.t+=5;self.command("tick")
        self.assertIsNone(self.p.active)
        self.assertEqual(self.p.snapshot()["errors"],0)
        # Ecart E1 (mode economique) : ressources stables, mais la cadence de 2 h s'applique aussi.
        self.assertIn("deux heures",self.command("start")["reason"])
        self.clock.t+=7200
        self.assertEqual(self.confirm("start")["status"],"Simulation en cours")
    def test_10_completed_simulation_enforces_cycle_cap(self):
        self.running();self.clock.t+=19
        self.assertEqual(self.command("tick")["done"],1)
        self.assertIn("plafond",self.command("start")["reason"])
        self.clock.t+=21600
        self.assertEqual(self.confirm("start")["cycle"],2)
    def test_11_first_technical_failure_visible_and_rolls_off_at_24h(self):
        self.running();self.e.report_failure(self.p.active[2],"ENCODER_EXIT")
        view=self.command("tick")
        self.assertEqual(view["errors"],1);self.assertIsNone(self.p.active)
        self.assertIn("non validée",view["reason"])
        self.clock.t+=86400;self.assertEqual(self.p.snapshot()["errors"],0)
    def test_12_stop_latches_before_normal_queue_can_run(self):
        self.armed();bus=Commands(self.e.gate)
        bus.send("start");bus.send("confirm","irrelevant");bus.send("stop")
        self.assertTrue(self.e.gate.latched.is_set())
        first=bus.queue.get_nowait();self.assertEqual(first[3],"stop")
        self.p.apply("stop")
        for i in range(2):self.assertNotEqual(bus.queue.get_nowait()[2],bus.generation)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_17_stop_arriving_during_rearm_cannot_clear_latch(self):
        req=self.command("arm")["challenge"]
        bus=Commands(self.e.gate)
        bus.send("stop")
        self.p.apply("confirm",req)
        self.assertTrue(self.e.gate.latched.is_set())
        self.command("stop")
        bus.acknowledged(bus.generation)
        self.assertEqual(self.p.snapshot()["status"],"STOP verrouillé")
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_18_pose_check_refusal_shows_reason_and_preserves_cycle(self):
        self.armed();req=self.command("start")["challenge"]
        with patch("pilot.ASSETS",self.root/"missing-fixture"):
            self.p.apply("confirm",req)
        self.assertIn("16 poses",self.p.reason)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_13_changed_confirmation_id_is_refused(self):
        self.armed();self.command("start")
        self.p.apply("confirm",uuid.uuid4().hex)
        self.assertEqual(self.p.reason_id,"refused")
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
    def test_14_stale_stats_never_exposed_as_a_live_reading(self):
        self.m.offset=-20
        view=self.p.snapshot()
        self.assertIsNone(view["ram"]);self.assertIsNone(view["cycle"])
        self.assertEqual(view["errors"],0)
    def test_15_local_stop_precedes_open_start_confirmation(self):
        self.armed();req=self.command("start")["challenge"]
        with self.e.gate.tx() as db:
            db.execute("INSERT INTO stop_request(epoch,handled) VALUES(?,0)",(self.e.gate.state(db)[1],))
        self.p.apply("confirm",req)
        self.assertIsNone(self.p.active)
        self.assertEqual(self.n("SELECT COUNT(*) FROM render_attempt"),0)
    def test_16_control_store_loss_fails_closed(self):
        self.armed()
        with patch.object(self.e.gate,"connection",side_effect=sqlite3.OperationalError("fixture unavailable")):
            self.assertEqual(self.p.snapshot()["status"],"Indisponible")
            self.assertTrue(self.e.gate.latched.is_set())
        self.command("start")
        self.assertIsNone(self.p.active)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)

if __name__=="__main__":unittest.main(verbosity=2)

