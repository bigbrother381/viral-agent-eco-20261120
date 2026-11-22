"""Offline production failures. Uses fresh SQLite stores and no live media or publication."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_rest import BASE, Clock, initial, read, resume, spawned, observe_exit
from adaptive import Blocked,GIB,DAY,SIX_HOURS
import adaptive
import production_failures as faults
import rest_state as rest

class ProductionFailures(unittest.TestCase):
    def setUp(self):
        self.root=BASE/uuid.uuid4().hex
        self.root.mkdir()
        self.key=secrets.token_bytes(32)
        self.clock=Clock()
        self.e=initial(self.root,self.clock,self.key,True)
        resume(self.e)
        self.addCleanup(lambda:self.e.close())
        self.ram=2*GIB
        # Existing validated tier/timing are synthetic prerequisites for exercising hard caps.
        with self.e.gate.tx() as db:
            db.execute("UPDATE tier SET n=20")
            past=self.clock.wall()-2*DAY
            c=db.execute("INSERT INTO cycle(epoch,start,cap,closed) VALUES(0,?,1,1)",(past,)).lastrowid
            # Synthetic history: a simulation is never COMPLETE (finalisation guard, VA-002).
            db.execute("INSERT INTO video(cycle,at,done,elapsed,bytes,waiting,task_state) VALUES(?,?,?,20,1,0,'SIMULATED_COMPLETE')",(c,past,past))
    def sample(self):return read(self.clock,self.ram)
    def rows(self,sql,params=()):
        with self.e.gate.connection() as db:
            return [dict(row) for row in db.execute(sql,params)]
    def one(self,sql,params=()):
        with self.e.gate.connection() as db:
            return db.execute(sql,params).fetchone()[0]
    def count(self):
        with self.e.gate.connection() as db:
            return faults.count(db,self.clock.wall())
    def intent(self,cid):
        folder=uuid.uuid4().hex
        with self.e.gate.tx() as db:
            task=self.e.reserve(db,cid,self.sample())
            faults.link_item(db,task)
            db.execute("INSERT INTO render_attempt(task,folder,state,reason) VALUES(?,?,'RUNNING','')",(task,folder))
        return folder
    def advance(self):
        self.clock.t+=SIX_HOURS
        return self.e.new_cycle()
    def simulated_fail(self,cid):
        return self.e.report_failure(self.intent(cid),"ENCODER_EXIT")
    def tearDown(self):
        self.assertFalse(list(self.root.rglob("*.mp4")))
        proof=dict(test=self._testMethodName,failures=self.rows("SELECT * FROM production_failure ORDER BY observed,task"),
                   diagnostics=self.rows("SELECT epoch,action,detail FROM event WHERE action IN ('PRODUCTION_FAILURE','SECURITY_ESCALATION','STOP','BOOT_STOP')"),
                   closed=self.rows("SELECT cycle,phase,reason FROM resource_state"),state=self.rows("SELECT * FROM control"),
                   sends=self.one("SELECT COUNT(*) FROM attempt"))
        self.assertEqual(proof["sends"],0)
        (self.root/"proof.json").write_text(json.dumps(proof,indent=2),encoding="utf-8")

    def test_01_terminal_rejection_at_review_queue_and_send(self):
        cid=self.e.new_cycle()
        with self.assertRaises(faults.WorkerFailure):
            self.e.run_one(cid,self.sample,"fault-incomplete")
        row=self.rows("SELECT v.id,v.task_state,v.done,v.waiting,p.item FROM video v JOIN production_item p ON v.id=p.task")[0]
        self.assertEqual((row["task_state"],row["done"],row["waiting"]),("FAILED_TECHNICAL",None,0))
        with self.e.gate.tx() as db:
            db.execute("UPDATE item SET level=1,evidence=1 WHERE id=?",(row["item"],))
            epoch=self.e.gate.state(db)[1]
            # Simulate an old stale queued dispatch; the final check must also refuse.
            jid=db.execute("INSERT INTO job(item,kind,batch,epoch,state) VALUES(?,'publication',NULL,?,'queued')",
                           (row["item"],epoch)).lastrowid
        class NoWire:
            def start(_,job):raise AssertionError("No dispatch allowed")
        for kind in ("validation","scheduling","publication"):
            with self.assertRaises(Blocked):self.e.gate.enqueue(kind,row["item"])
        with self.assertRaises(Blocked):self.e.gate.approve(None,"fixture",[row["item"]])
        with self.assertRaises(Blocked):self.e.gate.dispatch(jid,NoWire())
        self.assertEqual(self.count(),1)

    def test_02_next_distinct_video_only_after_stable_resources(self):
        with self.e.gate.tx() as db:db.execute("UPDATE tier SET n=3")
        launches=[]
        native=adaptive.FixtureTree
        import worker_tree
        def choose(folder,mode,ticket=None):
            # A1 (VA-014) : le ticket délivré par le moteur est présenté ; le mode substitué (fictif) reçoit un ticket de test.
            worker_tree.redeem(ticket,folder,mode)
            launches.append(folder.name)
            m="fault-exit" if len(launches)==1 else "short"
            return native(folder,m,ticket=worker_tree.test_ticket(folder,m))
        def read_sensor():
            s=self.sample()
            # Once the first fault is durable, make the next task wait.
            if len(launches)==1 and self.count()==1 and not waits:self.ram=700*2**20;return self.sample()   # A2e-3 : < 768 Mio
            return s
        waits=[]
        def wait_ready(stop,sec):
            self.assertFalse(stop.is_set())
            self.assertEqual(len(launches),1)
            waits.append(sec);self.clock.t+=sec;self.ram=2*GIB
        with patch.object(adaptive,"FixtureTree",side_effect=choose):
            cid,done=self.e.run_cycle(read_sensor,wait_next=wait_ready)
        # VA-009 (decision Billel) : la tentative admise puis echouee consomme l'intervalle de 2 h ;
        # run_cycle attend toujours des ressources stables (120 s) puis s'arrete au lieu d'enchainer.
        self.assertEqual((done,len(launches),sum(waits),self.count()),(0,1,120,1))
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?",(cid,)),1)
        first=self.one("SELECT folder FROM render_attempt")
        self.assertEqual(self.one("SELECT attempt FROM start_cadence"),first)
        # Les videos distinctes suivantes : nouveau cycle (6 h), puis 2 h entre deux admissions.
        self.clock.t+=SIX_HOURS;cid2=self.e.new_cycle()
        with patch.object(adaptive,"FixtureTree",side_effect=choose):
            self.e.run_one(cid2,self.sample,"short")
            with self.assertRaisesRegex(Blocked,"start cadence"):self.e.run_one(cid2,self.sample,"short")
            self.clock.t+=7200
            self.e.run_one(cid2,self.sample,"short")
        self.assertEqual([r["task_state"] for r in self.rows("SELECT task_state FROM video WHERE cycle IN (?,?) ORDER BY id",(cid,cid2))],
                         ["FAILED_TECHNICAL","SIMULATED_COMPLETE","SIMULATED_COMPLETE"])
        self.assertEqual(self.one("SELECT COUNT(DISTINCT task) FROM render_attempt"),3)

    def test_03_ram_pause_in_flight_is_not_a_failure(self):
        cid=self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            f=pool.submit(self.e.run_one,cid,self.sample,"cooperative")
            handles,folder=spawned(self.root)
            self.ram=250*2**20   # A2e-3 : RAM critique pendant l'encodage (< 300 Mio)
            with self.assertRaises(rest.ResourcePause):f.result(8)
            observe_exit(self,handles)
        self.assertEqual(self.count(),0)
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?",(cid,)),"RETRY")
        with self.assertRaises(Blocked):self.e.report_failure(folder.name,"ENCODER_EXIT")
        self.assertEqual(self.count(),0)

    def test_04_cross_20_close_diagnose_preserve_then_next_authorized_cycle(self):
        cid=self.e.new_cycle()
        for _ in range(19):self.assertEqual(self.simulated_fail(cid).action,"NEXT_TASK")
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?",(cid,)),0)
        with self.assertRaisesRegex(Blocked,"END_CYCLE"):
            self.e.run_one(cid,self.sample,"fault-exit")
        self.e.end_cycle(cid)
        self.assertIn("20",self.one("SELECT reason FROM resource_state WHERE cycle=?",(cid,)))
        entries=self.rows("SELECT detail FROM event WHERE action='PRODUCTION_FAILURE' ORDER BY id DESC LIMIT 1")
        d=json.loads(entries[0]["detail"])
        self.assertEqual((d["decision"],d["technical_24h"],d["technical_causes"]),("END_CYCLE",20,{"ENCODER_EXIT":20}))
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample)
        with self.assertRaises(Blocked):self.e.new_cycle()
        self.e.close()
        self.e=initial(self.root,self.clock,self.key,False)
        self.assertEqual(self.count(),20)
        with self.assertRaises(Blocked):self.e.new_cycle()
        resume(self.e)
        cid=self.advance()
        self.assertEqual(self.simulated_fail(cid),faults.Outcome("NEXT_TASK",21))
        self.assertEqual(self.one("SELECT state FROM control"),"RUN")

    def test_05_thirtieth_is_global_durable_even_after_window_expires(self):
        cid=self.e.new_cycle()
        for _ in range(20):self.simulated_fail(cid)
        cid=self.advance()
        for _ in range(9):self.simulated_fail(cid)
        self.assertEqual(self.count(),29)
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?",(cid,)),0)
        with self.assertRaisesRegex(Blocked,"GLOBAL_STOP"):
            self.e.run_one(cid,self.sample,"fault-incomplete")
        self.assertTrue(self.e.gate.latched.is_set())
        self.assertEqual(self.count(),30)
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")
        last=self.one("SELECT folder FROM render_attempt ORDER BY id DESC LIMIT 1")
        self.e.close()
        self.e=initial(self.root,self.clock,self.key,False)
        self.assertEqual(self.count(),30)
        self.assertTrue(self.e.report_failure(last,"INCOMPLETE_OUTPUT").duplicate)
        self.clock.t+=DAY+1
        self.assertEqual(self.count(),0)
        with self.assertRaises(Blocked):self.e.new_cycle()
        self.assertEqual(self.one("SELECT COUNT(*) FROM production_failure WHERE action='GLOBAL_STOP'"),1)

    def test_06_security_fault_immediate_without_spending_technical_budget(self):
        cid=self.e.new_cycle()
        with self.assertRaisesRegex(Blocked,"GLOBAL_STOP"):
            self.e.run_one(cid,self.sample,"fault-security")
        self.assertEqual(self.count(),0)
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?",(cid,)),"FAILED_SECURITY")
        self.assertEqual(self.one("SELECT COUNT(*) FROM approval WHERE active=1"),0)
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample)

    def test_07_duplicate_events_in_parallel_before_and_after_reboot(self):
        cid=self.e.new_cycle()
        folder=self.intent(cid)
        with ThreadPoolExecutor(6) as pool:
            replies=list(pool.map(lambda _:self.e.report_failure(folder,"ENCODER_EXIT"),range(12)))
        self.assertEqual(sum(not x.duplicate for x in replies),1)
        self.e.close()
        self.e=initial(self.root,self.clock,self.key,False)
        self.assertTrue(self.e.report_failure(folder,"ENCODER_EXIT").duplicate)
        self.assertEqual(self.count(),1)
        self.assertEqual(self.one("SELECT COUNT(*) FROM event WHERE action='PRODUCTION_FAILURE'"),1)

    def test_08_rolling_day_excludes_exact_boundary_then_recross_20(self):
        cid=self.e.new_cycle()
        self.simulated_fail(cid)
        self.clock.t+=1
        for _ in range(19):self.simulated_fail(cid)
        self.clock.t+=DAY-1
        self.assertEqual(self.count(),19)
        cid=self.e.new_cycle()
        self.assertEqual(self.simulated_fail(cid).action,"END_CYCLE")
        self.assertEqual(self.count(),20)
        self.clock.t+=1
        self.assertEqual(self.count(),1)

    def test_09_crash_after_transaction_before_ack_and_replay(self):
        self.e.close()
        child=subprocess.run([sys.executable,"-IBS",__file__,"--crash-after-commit",str(self.root)],
                             timeout=12,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(child.returncode,36,child.stderr)
        self.e=initial(self.root,self.clock,self.key,False)
        self.assertEqual(self.count(),20)
        cid=self.one("SELECT MAX(id) FROM cycle")
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?",(cid,)),1)
        self.assertTrue(self.e.report_failure("ack-lost","ENCODER_EXIT").duplicate)
        self.assertEqual(self.one("SELECT COUNT(*) FROM production_failure WHERE action='END_CYCLE'"),1)
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")

    def test_10_no_extra_video_after_20_in_cycle_or_80_in_24h(self):
        for _ in range(4):
            cid=self.e.new_cycle()
            self.clock.t+=60
            for _ in range(20):
                with self.e.gate.tx() as db:
                    t=self.e.reserve(db,cid,self.sample())
                    db.execute("UPDATE video SET done=?,elapsed=20,bytes=1,waiting=0,task_state='SIMULATED_COMPLETE' WHERE id=?",(self.clock.wall(),t))
            with self.assertRaises(rest.BudgetEnd):self.e.run_one(cid,self.sample)
            self.clock.t+=SIX_HOURS-60
        cid=self.e.new_cycle()
        with self.assertRaises(rest.BudgetEnd):self.e.run_one(cid,self.sample)
        self.assertEqual(self.one("SELECT COUNT(*) FROM video WHERE done>?",(self.clock.wall()-DAY,)),80)
        self.assertEqual(self.count(),0)

    def test_11_failed_journal_commit_fails_closed_instead_of_advancing(self):
        cid=self.e.new_cycle()
        with self.e.gate.tx() as db:
            db.execute("""CREATE TRIGGER simulate_journal_unavailable BEFORE INSERT ON production_failure
                        BEGIN SELECT RAISE(ABORT,'Simulated journal failure'); END""")
        with self.assertRaises(Blocked):
            self.e.run_one(cid,self.sample,"fault-exit")
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")
        self.assertEqual(self.count(),0)
        self.assertEqual(self.one("SELECT COUNT(*) FROM video WHERE cycle=? AND done IS NOT NULL",(cid,)),0)
        with self.assertRaises(Blocked):self.e.new_cycle()

    def test_12_multiple_symptoms_one_count_late_security_alert_locks_once(self):
        cid=self.e.new_cycle()
        folder=self.intent(cid)
        self.e.report_failure(folder,"ENCODER_EXIT")
        self.assertTrue(self.e.report_failure(folder,"INCOMPLETE_OUTPUT").duplicate)
        self.assertEqual(self.one("SELECT state FROM control"),"RUN")
        self.assertEqual(self.e.report_failure(folder,"SECURITY_FAULT").action,"GLOBAL_STOP")
        self.assertTrue(self.e.report_failure(folder,"SECURITY_FAULT").duplicate)
        self.assertEqual(self.one("SELECT COUNT(*) FROM event WHERE action='SECURITY_ESCALATION'"),1)
        self.assertEqual(self.count(),1)
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")

    def test_13_critical_alert_with_live_tree_drains_owned_processes(self):
        cid=self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            worker=pool.submit(self.e.run_one,cid,self.sample,"unresponsive")
            handles,folder=spawned(self.root)
            outcome=self.e.report_failure(folder.name,"SECURITY_FAULT")
            self.assertEqual(outcome.action,"GLOBAL_STOP")
            self.assertTrue(self.e.gate.latched.is_set())
            with self.assertRaises(Blocked):worker.result(8)
            observe_exit(self,handles)
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?",(cid,)),"FAILED_SECURITY")
        self.assertEqual(self.one("SELECT state FROM render_attempt"),"FAILED")
        self.assertEqual(self.count(),0)

    def test_14_untrustworthy_clock_blocks_new_cycle_immediately(self):
        self.e.new_cycle()
        self.clock.t-=5
        with self.assertRaises(rest.Critical):self.e.new_cycle()
        self.assertTrue(self.e.gate.latched.is_set())
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")
        self.assertEqual(self.count(),0)


def crash(root):
    clock=Clock()
    e=initial(root,clock,secrets.token_bytes(32),False)
    resume(e)
    cid=e.new_cycle()
    for i in range(20):
        folder="ack-lost" if i==19 else uuid.uuid4().hex
        with e.gate.tx() as db:
            task=e.reserve(db,cid,read(clock))
            faults.link_item(db,task)
            db.execute("INSERT INTO render_attempt(task,folder,state,reason) VALUES(?,?,'RUNNING','')",(task,folder))
        e.report_failure(folder,"ENCODER_EXIT")
    os._exit(36)

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--crash-after-commit":crash(Path(sys.argv[2]))
    else:unittest.main(verbosity=2)
