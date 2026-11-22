"""Windows only. All workers are synthetic; all created evidence is retained."""
import hashlib
import json
from pathlib import Path
import os
import secrets
import subprocess
import sys
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
def offline(event,_):
    if event.startswith("socket."):
        raise PermissionError("offline")
sys.addaudithook(offline)
from adaptive import Blocked, Engine, GIB, POLICY, Reading, checked, policy
from stop_lab import synthetic_confirmation
from worker_tree import open_for_wait, wait, close

BASE = Path(__file__).resolve().parent / "essais"
BASE.mkdir(exist_ok=True)
START = 1_800_000_000

def good():
    return Reading(time.monotonic(),2*GIB,18,8,100*GIB,0)

def resume(e):
    with e.gate.connection() as db:
        _,epoch = e.gate.state(db)
    token = synthetic_confirmation(e.gate.key,"REPRISE",epoch,{"restart_jobs":False})
    e.gate.resume(token)
    return token

def evidence_token(e,cid,next_tier):
    with e.gate.connection() as db:
        _,epoch = e.gate.state(db)
        tier = db.execute("SELECT n FROM tier").fetchone()[0]
        rows = [tuple(r) for r in db.execute("SELECT id,done,elapsed,bytes FROM video WHERE cycle=? ORDER BY id",(cid,))]
    h = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    return synthetic_confirmation(e.gate.key,"VALIDATE_FIXTURE_TIER",epoch,
                                  {"from":tier,"to":next_tier,"cycle":cid,"evidence":h})

def locate(root):
    until=time.monotonic()+8
    while time.monotonic()<until:
        for child_pid in root.glob("*/child.pid"):
            try:
                child = int(child_pid.read_text())
                parent = int((child_pid.parent/"parent.pid").read_text())
                handles = []
                for pid in (parent,child):
                    h = open_for_wait(0x100000,False,pid)
                    if not h:
                        for handle in handles:
                            close(handle)
                        raise RuntimeError("Fixture process could not be observed alive")
                    handles.append(h)
                return handles,child_pid.parent
            except (FileNotFoundError,ValueError):
                continue
        time.sleep(0.02)
    raise RuntimeError("Fixture tree did not start")

def observe_exit(case,handles):
    try:
        for handle in handles:
            case.assertEqual(wait(handle,5000),0)
    finally:
        for handle in handles:
            close(handle)

class Base(unittest.TestCase):
    def setUp(self):
        self.root = BASE/uuid.uuid4().hex
        self.root.mkdir()
        self.wall = START
        self.key = secrets.token_bytes(32)
        self.e = Engine(self.root,self.key,initialize=True,clock=lambda:self.wall)
        self.addCleanup(lambda:self.e.close())

    def value(self,sql):
        with self.e.gate.connection() as db:
            return db.execute(sql).fetchone()[0]

    def restart(self):
        self.e.close()
        self.e = Engine(self.root,self.key,initialize=False,clock=lambda:self.wall)

class AStop(Base):
    def stop_trial(self,mode):
        resume(self.e)
        cid = self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            work = pool.submit(self.e.run_one,cid,good,mode)
            handles,folder = locate(self.root)
            self.e.stop()
            observe_exit(self,handles)
            with self.assertRaises(Blocked):
                work.result(3)
        self.assertEqual(self.value("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
        self.assertEqual(self.value("SELECT state FROM control"),"STOP")
        return folder

    def test_01_cooperative_stop_of_parent_and_child(self):
        folder=self.stop_trial("cooperative")
        self.assertEqual(self.e.last_disposition,"cooperative")
        self.assertTrue(all((folder/name).is_file() for name in ("parent.finished","child.finished")))

    def test_02_escalation_only_for_the_owned_job(self):
        self.stop_trial("unresponsive")
        self.assertEqual(self.e.last_disposition,"forced")

    def test_03_unknown_stop_during_execution(self):
        resume(self.e)
        cid = self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            work = pool.submit(self.e.run_one,cid,good,"unresponsive")
            handles,_ = locate(self.root)
            with self.e.gate.tx() as db:
                db.execute("ALTER TABLE control RENAME TO unavailable_control")
            with self.assertRaises(Blocked):
                work.result(6)
            observe_exit(self,handles)
        with self.assertRaises(Blocked):
            self.e.new_cycle()
        self.assertEqual(self.value("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)

    def test_04_controller_crash_kills_descendants_restart_requires_new_confirmation(self):
        self.e.close()
        proc = subprocess.Popen([sys.executable,"-IBS",__file__,"--crash-fixture",str(self.root)],
                                close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            handles,_ = locate(self.root)
            (self.root/"simulate-crash").touch(exist_ok=False)
            self.assertEqual(proc.wait(timeout=9),37)
            observe_exit(self,handles)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=4)
        self.restart()
        self.assertEqual(self.value("SELECT state FROM control"),"STOP")
        with self.assertRaises(Blocked):
            self.e.new_cycle()
        with self.assertRaises(Blocked):
            self.e.gate.resume(({},b"x"))
        old=resume(self.e)
        self.e.stop()
        with self.assertRaises(Blocked):
            self.e.gate.resume(old)
        self.assertEqual(self.value("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)

    def test_05_boot_stop_and_no_worker_before_resume(self):
        with self.assertRaises(Blocked):
            self.e.new_cycle()
        self.assertFalse(list(self.root.glob("*/parent.pid")))
        self.assertEqual(self.value("SELECT state FROM control"),"STOP")

    def test_06_sensor_loss_or_critical_ram_stops_entire_tree(self):
        for failure in ("expired","ram","external"):
            with self.subTest(failure=failure):
                resume(self.e)
                self.wall += 21600
                cid=self.e.new_cycle()
                bad=threading.Event()
                def read():
                    s=good()
                    if not bad.is_set():
                        return s
                    if failure=="expired":
                        return replace(s,monotonic=time.monotonic()-5)
                    return replace(s,ram=GIB-1) if failure=="ram" else replace(s,other_encoders=1)
                with ThreadPoolExecutor(1) as pool:
                    work=pool.submit(self.e.run_one,cid,read,"unresponsive")
                    # Ignore retained evidence from earlier iterations.
                    end=time.monotonic()+8
                    while time.monotonic()<end:
                        current=[p for p in self.root.glob("*/child.pid") if not (p.parent/"stop.signal").exists()]
                        if current:
                            break
                        time.sleep(.03)
                    self.assertTrue(current)
                    handles=[open_for_wait(0x100000,False,int((current[0].parent/n).read_text())) for n in ("child.pid","parent.pid")]
                    bad.set()
                    with self.assertRaises(Blocked):
                        work.result(6)
                    observe_exit(self,handles)
                with self.assertRaises(Blocked):
                    self.e.run_one(cid,good)
                self.e.stop()

    def test_06b_external_local_stop_command_persists_and_drains(self):
        resume(self.e)
        cid=self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            work=pool.submit(self.e.run_one,cid,good,"unresponsive")
            handles,_=locate(self.root)
            command=Path(__file__).with_name("operator_stop.py")
            result=subprocess.run([sys.executable,"-IBS",str(command),self.root.name],
                                  capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            with self.assertRaises(Blocked):
                work.result(7)
            observe_exit(self,handles)
        until=time.monotonic()+4
        while not self.value("SELECT handled FROM stop_request") and time.monotonic()<until:
            time.sleep(.05)
        self.assertEqual(self.value("SELECT handled FROM stop_request"),1)
        self.assertEqual(self.value("SELECT state FROM control"),"STOP")
        self.assertEqual(self.value("SELECT COUNT(*) FROM event WHERE action='ENCODER_TREE_DRAINED'"),1)
        self.restart()
        with self.assertRaises(Blocked):
            self.e.new_cycle()

class BPolicy(Base):
    def setUp(self):
        super().setUp()
        resume(self.e)

    def accept(self,cid,n):
        self.e.authorize_fixture_tier(n,cid,evidence_token(self.e,cid,n))

    def planned(self,cid,s=None):
        # Exercise the same admission ledger with a synthetic duration and size.
        with self.e.gate.tx() as db:
            job=self.e.reserve(db,cid,s or good())
            db.execute("UPDATE video SET done=?,elapsed=60,bytes=1000 WHERE id=?",(self.wall,job))
            return job

    def approve_levels(self):
        cid=self.e.new_cycle()
        self.planned(cid)
        self.accept(cid,5)
        self.wall+=21600
        cid=self.e.new_cycle()
        for _ in range(5):
            self.planned(cid)
        self.accept(cid,20)
        self.wall+=21600

    def test_07_tier_one_one_worker_and_no_automatic_promotion(self):
        cid,count=self.e.run_cycle(good)
        self.assertEqual(count,1)
        self.assertEqual(self.value("SELECT n FROM tier"),1)
        self.assertEqual(self.value("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),1)
        with self.assertRaises(Blocked):
            self.accept(cid,20)
        with self.assertRaises(Blocked):
            self.e.authorize_fixture_tier(5,cid,({},b"x"))
        self.accept(cid,5)
        with self.assertRaises(Blocked):
            self.e.run_one(cid,good)

    def test_08_five_then_twenty_only_with_evidence_and_confirmation(self):
        cid=self.e.new_cycle()
        with self.assertRaises(Blocked):
            self.accept(cid,5)
        self.planned(cid)
        self.accept(cid,5)
        self.wall+=21600
        cid=self.e.new_cycle()
        for _ in range(4):
            self.planned(cid)
        with self.assertRaises(Blocked):
            self.accept(cid,20)
        self.planned(cid)
        self.accept(cid,20)
        self.wall+=21600
        cid=self.e.new_cycle()
        for _ in range(20):
            self.planned(cid)
        with self.assertRaises(Blocked):
            self.planned(cid)
        self.assertEqual(self.value("SELECT MAX(cap) FROM cycle"),20)

    def test_09_four_cycles_80_completions_rolling_no_catchup(self):
        self.approve_levels()
        self.wall+=86400
        for _ in range(4):
            cid=self.e.new_cycle()
            self.wall+=3600
            for _ in range(20):
                self.planned(cid)
            self.wall+=17999
            with self.assertRaises(Blocked):
                self.e.new_cycle()
            self.wall+=1
        cid=self.e.new_cycle()  # first batch finished an hour after its cycle began
        with self.assertRaises(Blocked):
            self.planned(cid)
        self.wall+=4*86400
        self.e.new_cycle()
        with self.assertRaises(Blocked):
            self.e.new_cycle()

    def test_10_downgrade_is_monotonic_and_queue_and_disk_bound_admission(self):
        self.approve_levels()
        cid=self.e.new_cycle()
        self.planned(cid,replace(good(),cpu=60))
        self.planned(cid)
        self.assertEqual(self.value("SELECT cap FROM cycle ORDER BY id DESC"),5)
        self.wall+=21600
        cid=self.e.new_cycle()
        self.planned(cid,replace(good(),ram=int(GIB*1.1)))
        with self.assertRaises(Blocked):
            self.planned(cid)
        self.wall+=21600
        cid=self.e.new_cycle()
        p=self.e.p
        disk=p["free_disk_floor_bytes"]+p["temporary_peak_bytes"]+p["forecast_bytes_per_video"]
        self.planned(cid,replace(good(),free=disk))
        with self.assertRaises(Blocked):
            self.planned(cid)
        self.wall+=21600
        cid=self.e.new_cycle()
        p["queue_limit"]=1
        with self.assertRaises(Blocked):
            self.planned(cid)

    def test_11_stale_invalid_or_critical_readings_and_clock(self):
        s=good()
        for params in ({"cpu":85},{"cpu":float("nan")},{"busy":90},{"ram":GIB-1},{"free":100},
                       {"other_encoders":1},{"other_encoders":False},{"monotonic":time.monotonic()+10}):
            with self.subTest(params=params),self.assertRaises(Blocked):
                checked(self.e.p,replace(s,**params))
        with self.assertRaises(Blocked):
            checked(self.e.p,None)
        cid=self.e.new_cycle()
        self.wall-=1
        with self.assertRaises(Blocked):
            self.planned(cid)

    def test_12_radar_encoder_mutually_exclusive_and_two_workers(self):
        cid=self.e.new_cycle()
        with self.e.radar_on_demand(),self.assertRaises(Blocked):
            self.e.run_one(cid,good)
        with ThreadPoolExecutor(1) as pool:
            work=pool.submit(self.e.run_one,cid,good,"cooperative")
            handles,_=locate(self.root)
            with self.assertRaises(Blocked):
                with self.e.radar_on_demand():
                    pass
            with self.assertRaises(Blocked):
                self.e.run_one(cid,good)
            self.e.stop()
            with self.assertRaises(Blocked):
                work.result(3)
            observe_exit(self,handles)

    def test_12b_two_independent_controllers_share_the_windows_slot(self):
        other=BASE/uuid.uuid4().hex
        other.mkdir()
        def probe():
            result=subprocess.run([sys.executable,"-IBS",__file__,"--try-slot",str(other)],
                                  capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            return result.stdout.strip()
        with self.e.radar_on_demand():
            self.assertEqual(probe(),"BUSY")
        self.assertEqual(probe(),"AVAILABLE")

    def test_13_config_lower_caps_and_unsafe_values(self):
        config=json.loads(POLICY.read_text())
        path=self.root/"policy-local.json"
        config.update(cycle_max=3,day_max=6)
        path.write_text(json.dumps(config))
        self.e.close()
        self.e=Engine(self.root,self.key,initialize=False,clock=lambda:self.wall,config=path)
        resume(self.e)
        self.approve_configured_trial()
        for k,v in (("cycle_max",21),("day_max",81),("ram_floor_bytes",GIB-1),("hours_between_cycles",1)):
            path.write_text(json.dumps(dict(config,**{k:v})))
            with self.assertRaises(ValueError):
                policy(path)

    def approve_configured_trial(self):
        cid=self.e.new_cycle()
        self.planned(cid)
        self.accept(cid,5)
        for expected in (3,2):
            self.wall+=21600
            cid=self.e.new_cycle()
            for _ in range(expected):
                self.planned(cid)
            with self.assertRaises(Blocked):
                self.planned(cid)

    def test_14_failed_probe_ends_cycle_and_no_recovery_burst(self):
        cid,n=self.e.run_cycle(lambda:None)
        self.assertEqual(n,0)
        self.assertFalse(list(self.root.glob("*/parent.pid")))
        with self.assertRaises(Blocked):
            self.e.run_one(cid,good)
        self.wall+=8*86400
        self.e.new_cycle()
        with self.assertRaises(Blocked):
            self.e.new_cycle()

def crash_fixture(root):
    e=Engine(root,secrets.token_bytes(32),initialize=False,clock=lambda:START)
    resume(e)
    cid=e.new_cycle()
    def crash():
        while not (root/"simulate-crash").is_file():
            time.sleep(.02)
        os._exit(37)
    threading.Thread(target=crash,daemon=True).start()
    e.run_one(cid,good,"unresponsive")

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--crash-fixture":
        crash_fixture(Path(sys.argv[2]))
    elif len(sys.argv)==3 and sys.argv[1]=="--try-slot":
        root=Path(sys.argv[2])
        e=Engine(root,secrets.token_bytes(32),initialize=not (root/"simulation.sqlite").exists(),clock=lambda:START)
        try:
            resume(e)
            try:
                with e.radar_on_demand():
                    print("AVAILABLE")
            except Blocked:
                print("BUSY")
        finally:
            e.close()
    else:
        unittest.main(verbosity=2)
