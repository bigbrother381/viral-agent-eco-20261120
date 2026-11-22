"""Ten offline acceptance checks. The clock, workload and resource readings are synthetic."""
from pathlib import Path
import json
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

from adaptive import Engine, GIB, Reading, Blocked
from rest_state import ResourcePause, BudgetEnd, Deadline
from test_light import BASE, START, resume, observe_exit
from worker_tree import open_for_wait,wait,close

class Clock:
    def __init__(self):
        self.t=1000
    def mono(self): return self.t
    def wall(self): return START+self.t

def initial(root,clock,key,create):
    return Engine(root,key,initialize=create,clock=clock.wall,monotonic=clock.mono)

def read(clock,ram=2*GIB):
    return Reading(clock.t,ram,15,10,50*GIB,0)

def spawned(root,folder=None):
    limit=time.monotonic()+8
    while time.monotonic()<limit:
        candidates=[folder/"child.pid"] if folder is not None else list(root.glob("*/child.pid"))
        for child in candidates:
            try:
                pids=[int((child.parent/n).read_text()) for n in ("parent.pid","child.pid")]
            except (FileNotFoundError,ValueError):
                continue
            handles=[open_for_wait(0x100000,False,pid) for pid in pids]
            if all(h and wait(h,0)==258 for h in handles):
                return handles,child.parent
            for h in handles:
                if h:close(h)
        time.sleep(.03)
    raise AssertionError("Timed out finding live owned processes")

class Rest(unittest.TestCase):
    def setUp(self):
        self.root=BASE/uuid.uuid4().hex
        self.root.mkdir()
        self.key=secrets.token_bytes(32)
        self.clock=Clock()
        self.e=initial(self.root,self.clock,self.key,True)
        resume(self.e)
        self.addCleanup(lambda:self.e.close())
        self.cid=None
        self.ram=2*GIB

    def sample(self):return read(self.clock,self.ram)
    def cycle(self):
        self.cid=self.e.new_cycle()
        return self.cid
    def scalar(self,sql,params=()):
        with self.e.gate.connection() as db:
            return db.execute(sql,params).fetchone()[0]
    def paused(self):
        self.ram=GIB-1
        with self.assertRaises(ResourcePause):self.e.run_one(self.cid,self.sample)
        self.assertEqual(self.scalar("SELECT phase FROM resource_state WHERE cycle=?",(self.cid,)),"PAUSE")
    def stable(self):
        self.ram=2*GIB
        for _ in range(25):
            self.clock.t+=5
            if self.e.observe(self.cid,self.sample()):return
        self.fail("Stable measurements did not release the resource pause")
    def trace(self):
        with self.e.gate.connection() as db:
            events=[dict(row) for row in db.execute("SELECT action,detail FROM event ORDER BY id")]
            states=[dict(row) for row in db.execute("SELECT id,task_state,done FROM video ORDER BY id")]
            attempts=[dict(row) for row in db.execute("SELECT task,folder,state,reason FROM render_attempt ORDER BY id")]
        (self.root/"proof.json").write_text(json.dumps(dict(test=self._testMethodName,events=events,
                    tasks=states,attempts=attempts),indent=2),encoding="utf-8")
    def tearDown(self):
        self.assertEqual(list(self.root.rglob("*.mp4")),[])
        self.trace()

    def test_01_low_ram_pauses_new_work(self):
        self.cycle();self.paused()
        self.assertEqual(self.scalar("SELECT state FROM control"),"RUN")
        self.assertFalse(list(self.root.glob("*/parent.pid")))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
        with self.e.radar_on_demand():
            with self.assertRaises(Blocked):self.e.run_one(self.cid,self.sample)

    def test_02_automatic_resume_after_stability_and_retry_delay(self):
        self.ram=GIB-1
        waits=[]
        def sleep(stop,seconds):
            self.assertFalse(stop.is_set())
            self.assertEqual(seconds,5)
            waits.append(seconds);self.clock.t+=seconds
            self.ram=2*GIB
        _,done=self.e.run_cycle(self.sample,wait_next=sleep)
        self.assertEqual(done,1)
        self.assertEqual(sum(waits),120)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM event WHERE action='RESOURCE_RESUME'"),1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM event WHERE action='REPRISE'"),1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM render_attempt"),1)

    def test_03_fluctuations_repeated_stamps_and_gaps(self):
        self.cycle();self.paused()
        cutoff=self.e.p["resume_ram_bytes"]
        for i in range(64):
            self.clock.t+=5
            self.ram=cutoff if i%3 else cutoff-1
            self.assertFalse(self.e.observe(self.cid,self.sample()))
        self.ram=cutoff
        for _ in range(9):
            self.clock.t+=5
            self.assertFalse(self.e.observe(self.cid,self.sample()))
        self.clock.t+=20
        self.assertFalse(self.e.observe(self.cid,self.sample()))
        for _ in range(30):
            self.assertFalse(self.e.observe(self.cid,self.sample()))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM render_attempt"),0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM event WHERE action='PAUSE'"),1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM event WHERE action='RESOURCE_RESUME'"),0)

    def test_04_global_stop_wakes_paused_cycle_no_auto_resume(self):
        self.ram=GIB-1
        asleep=threading.Event()
        def sleep(stop,delay):
            asleep.set()
            self.assertTrue(stop.wait(5))
        with ThreadPoolExecutor(1) as pool:
            result=pool.submit(self.e.run_cycle,self.sample,wait_next=sleep)
            self.assertTrue(asleep.wait(3))
            self.e.stop()
            self.clock.t+=600
            self.ram=2*GIB
            cid,done=result.result(4)
        self.assertEqual(done,0)
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample)
        self.assertEqual(self.scalar("SELECT state FROM control"),"STOP")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM event WHERE action='RESOURCE_RESUME'"),0)

    def test_05_controller_crash_drains_tree_persists_interruption(self):
        self.e.close()
        child=subprocess.Popen([sys.executable,"-IBS",__file__,"--crash",str(self.root)],
                               close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            handles,_=spawned(self.root)
            (self.root/"crash-now").touch(exist_ok=False)
            self.assertEqual(child.wait(8),42)
            observe_exit(self,handles)
        finally:
            if child.poll() is None:
                child.terminate();child.wait(4)
        self.e=initial(self.root,self.clock,self.key,False)
        self.assertEqual(self.scalar("SELECT state FROM control"),"STOP")
        self.assertEqual(self.scalar("SELECT task_state FROM video"),"INTERRUPTED")
        self.assertEqual(self.scalar("SELECT state FROM render_attempt"),"INTERRUPTED")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
        with self.assertRaises(Blocked):self.e.new_cycle()

    def test_06_restart_during_pause_and_old_cycle_stays_closed(self):
        self.cycle();self.paused()
        self.e.close()
        self.e=initial(self.root,self.clock,self.key,False)
        self.clock.t+=86400;self.ram=2*GIB
        self.assertEqual(self.scalar("SELECT state FROM control"),"STOP")
        with self.assertRaises(Blocked):self.e.run_one(self.cid,self.sample)
        with self.assertRaises(Blocked):self.e.gate.resume(({},b"wrong"))
        resume(self.e)
        with self.assertRaises(Blocked):self.e.run_one(self.cid,self.sample)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video"),0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM event WHERE action='RESOURCE_RESUME'"),0)

    def test_07_multiple_pauses_one_task_three_distinct_attempts(self):
        self.cycle()
        saved=[]
        for index in range(2):
            with ThreadPoolExecutor(1) as pool:
                work=pool.submit(self.e.run_one,self.cid,self.sample,"cooperative")
                limit=time.monotonic()+6
                while time.monotonic()<limit:
                    with self.e.gate.connection() as db:
                        row=db.execute("SELECT folder FROM render_attempt WHERE state='RUNNING'").fetchone()
                    if row:break
                    time.sleep(.02)
                self.assertIsNotNone(row)
                handles,folder=spawned(self.root,self.root/row[0])
                part=folder/"synthetic.partial"
                part.write_bytes(("unusable interrupted fixture "+str(index)).encode())
                saved.append((part,part.read_bytes()))
                self.ram=GIB-1
                with self.assertRaises(ResourcePause):work.result(6)
                observe_exit(self,handles)
            self.assertEqual(self.scalar("SELECT task_state FROM video"),"RETRY")
            self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
            self.stable()
        self.e.run_one(self.cid,self.sample)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video"),1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE task_state='COMPLETE' AND done IS NOT NULL"),1)
        self.assertEqual(self.scalar("SELECT COUNT(DISTINCT folder) FROM render_attempt"),3)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM render_attempt WHERE state='INTERRUPTED'"),2)
        self.assertTrue(all(p.read_bytes()==data for p,data in saved))

    def test_08_unknown_measures_block_and_uncertain_control_is_stop(self):
        self.cycle()
        for s in (None,replace(self.sample(),cpu=float("nan")),replace(self.sample(),ram=None),
                  replace(self.sample(),monotonic=self.clock.t-30),replace(self.sample(),busy=90)):
            with self.assertRaises(ResourcePause):self.e.run_one(self.cid,lambda:s)
        self.assertEqual(self.scalar("SELECT phase FROM resource_state"),"PAUSE")
        self.assertFalse(list(self.root.glob("*/parent.pid")))
        with self.e.gate.tx() as db:
            db.execute("ALTER TABLE control RENAME TO unavailable_control")
        try:
            with self.assertRaises(Blocked):self.e.run_one(self.cid,self.sample)
            self.assertTrue(self.e.gate.latched.is_set())
        finally:
            with self.e.gate.connection() as db:
                db.execute("ALTER TABLE unavailable_control RENAME TO control")
        with self.assertRaises(Blocked):self.e.run_one(self.cid,self.sample)
        self.assertTrue(self.e.gate.latched.is_set())

    def test_09_capacity_time_window_and_no_catchup(self):
        with self.e.gate.tx() as db:
            # Prevalidated synthetic tier and historical timing. No real promotion or file.
            db.execute("UPDATE tier SET n=20")
            past=self.clock.wall()-2*86400
            c=db.execute("INSERT INTO cycle(epoch,start,cap,closed) VALUES(0,?,1,1)",(past,)).lastrowid
            db.execute("INSERT INTO video(cycle,at,done,elapsed,bytes,waiting,task_state) VALUES(?,?,?,30,1,0,'COMPLETE')",(c,past,past))
        for k in range(4):
            self.cycle()
            self.clock.t+=60
            for _ in range(20):
                with self.e.gate.tx() as db:
                    ticket=self.e.reserve(db,self.cid,self.sample())
                    db.execute("UPDATE video SET done=?,elapsed=30,bytes=1,waiting=0,task_state='COMPLETE' WHERE id=?",(self.clock.wall(),ticket))
            with self.assertRaises(BudgetEnd):self.e.run_one(self.cid,self.sample)
            self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE cycle=? AND done IS NOT NULL",(self.cid,)),20)
            self.clock.t+=21600-60
        self.cycle()
        with self.assertRaises(BudgetEnd):self.e.run_one(self.cid,self.sample)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE done>?",(self.clock.wall()-86400,)),80)
        self.clock.t+=3*86400
        self.cycle()
        with self.assertRaises(Blocked):self.e.new_cycle()
        self.clock.t+=21600-1
        with self.assertRaises(Deadline):self.e.run_one(self.cid,self.sample)
        self.assertFalse(list(self.root.glob("*/parent.pid")))

    def test_10_critical_resources_abort_uncooperative_parent_and_child(self):
        for reason in ("cpu","disk","space"):
            self.clock.t+=21600
            self.cycle()
            fail=threading.Event()
            def sensor():
                s=self.sample()
                if not fail.is_set():return s
                return replace(s,**{"cpu":{"cpu":85},"disk":{"busy":90},"space":{"free":0}}[reason])
            with ThreadPoolExecutor(1) as pool:
                fut=pool.submit(self.e.run_one,self.cid,sensor,"unresponsive")
                limit=time.monotonic()+6
                row=None
                while time.monotonic()<limit:
                    with self.e.gate.connection() as db:
                        row=db.execute("SELECT folder FROM render_attempt WHERE state='RUNNING'").fetchone()
                    if row:break
                    time.sleep(.02)
                self.assertIsNotNone(row)
                handles,_=spawned(self.root,self.root/row[0]);fail.set()
                with self.assertRaises(ResourcePause):fut.result(6)
                observe_exit(self,handles)
            self.assertEqual(self.e.last_disposition,"forced")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)

def crash(root):
    clock=Clock();e=initial(root,clock,secrets.token_bytes(32),False)
    resume(e);cid=e.new_cycle()
    def exit_on_signal():
        while not (root/"crash-now").exists():time.sleep(.02)
        os._exit(42)
    threading.Thread(target=exit_on_signal,daemon=True).start()
    e.run_one(cid,lambda:read(clock),"unresponsive")

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--crash":crash(Path(sys.argv[2]))
    else:unittest.main(verbosity=2)
