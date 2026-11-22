"""VA-009 : run_one / run_cycle doivent passer par le contrôle central d'admission (cadence, RAM, STOP,
production unique, limites de cycle).

Précision de Billel (20/11/2026) : aucun composant restauré n'est utilisé ici. Le travailleur est un
REMPLAÇANT FICTIF en mémoire (FakeTree), défini uniquement dans ce fichier : il ne lance aucun processus,
n'utilise ni synthetic_worker.py, ni fixture_decoder_worker.py, ni encode-block-puzzle.py, ni MANIFESTE.json.
Garde-fou : toute création de processus Windows par worker_tree fait échouer le test.
Horloge et RAM fictives ; aucun encodeur, aucun média."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import secrets
import sys
import time
import unittest
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_rest import BASE, Clock, initial, read, resume
from adaptive import Blocked, GIB, DAY, SIX_HOURS
import adaptive
import production_failures as faults
import rest_state as rest
import worker_tree
from stop_lab import synthetic_confirmation

H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)

class FakeTree:
    """Remplaçant fictif de worker_tree.FixtureTree : mêmes méthodes, aucun processus.
    short : se termine après deux observations ; cooperative : tourne jusqu'à stop.signal ;
    fault-exit : code 70 ; fault-incomplete : code 0 sans marqueurs (sortie incomplète)."""
    instances=[]
    def __init__(self,folder,mode,ticket=None):
        if mode not in ("short","cooperative","fault-exit","fault-incomplete"):
            raise ValueError("Unknown fake fixture")
        worker_tree.redeem(ticket,folder,mode)   # A1 (VA-014) : même exigence de ticket que FixtureTree
        self.folder,self.mode,self.pid,self.closed=folder,mode,0,False
        self.calls,self.code,self.alive=0,None,True
        if mode in ("short","cooperative"):
            for who in ("parent","child"):(folder/(who+".pid")).write_text("fake",encoding="ascii")
        else:
            self.alive=False;self.code=70 if mode=="fault-exit" else 0
        FakeTree.instances.append(self)
    def _finish(self):
        for who in ("parent","child"):(self.folder/(who+".finished")).touch()
        self.alive=False;self.code=0
    def count(self):
        if self.alive:
            if self.mode=="short":
                self.calls+=1
                if self.calls>=2:self._finish()
            elif (self.folder/"stop.signal").exists():self._finish()
        return 1 if self.alive else 0
    def return_code(self):return 259 if self.code is None else self.code
    def cancel(self):
        (self.folder/"stop.signal").touch()
        if self.alive:self._finish()
        return "cooperative"
    def close(self):self.closed=True

def no_real_process(*args,**kwargs):
    raise AssertionError("Création de processus interdite dans test_va009 (remplaçant fictif obligatoire)")

class EnginePaths(unittest.TestCase):
    def setUp(self):
        FakeTree.instances=[]
        p1=patch.object(adaptive,"FixtureTree",FakeTree);p2=patch.object(worker_tree,"create",no_real_process)
        p1.start();p2.start();self.addCleanup(p1.stop);self.addCleanup(p2.stop)
        self.root=BASE/uuid.uuid4().hex;self.root.mkdir()
        self.key=secrets.token_bytes(32);self.clock=Clock()
        self.e=initial(self.root,self.clock,self.key,True);resume(self.e)
        self.addCleanup(lambda:self.e.close())
        self.ram=2*GIB
        with self.e.gate.tx() as db:   # palier 5 + historique synthétique : le plafond ne masque pas la cadence
            db.execute("UPDATE tier SET n=5")
            past=self.clock.wall()-2*DAY
            c=db.execute("INSERT INTO cycle(epoch,start,cap,closed) VALUES(0,?,1,1)",(past,)).lastrowid
            db.execute("INSERT INTO video(cycle,at,done,elapsed,bytes,waiting,task_state) VALUES(?,?,?,20,1,0,'SIMULATED_COMPLETE')",(c,past,past))
    def tearDown(self):
        self.assertFalse(list(self.root.rglob("*.mp4")))
        self.assertTrue(all(not t.alive and t.closed for t in FakeTree.instances))   # aucun travailleur fictif orphelin
    def sample(self):return read(self.clock,self.ram)
    def one(self,sql,args=()):
        with self.e.gate.connection() as db:return db.execute(sql,args).fetchone()[0]
    def cadence(self):
        with self.e.gate.connection() as db:
            r=db.execute("SELECT last_start,attempt FROM start_cadence").fetchone()
            return tuple(r) if r else None
    def attempts(self):return self.one("SELECT COUNT(*) FROM render_attempt")
    def started(self):
        limit=time.monotonic()+8
        while time.monotonic()<limit:
            if FakeTree.instances:return FakeTree.instances[-1]
            time.sleep(.02)
        raise AssertionError("Le travailleur fictif n'a pas démarré")
    def verify(self):
        with self.e.gate.connection() as db:_,epoch=self.e.gate.state(db)
        self.e.verify_cadence(synthetic_confirmation(self.key,"VERIFY_CADENCE",epoch,{"restart_jobs":False}))

    # --- garde-fou ---
    def test_v00_fake_worker_only_no_real_process(self):
        with self.assertRaises(AssertionError):   # ticket valide -> le vrai chemin atteint la création, bloquée par le garde-fou
            worker_tree.FixtureTree(self.root,"short",ticket=worker_tree.test_ticket(self.root,"short"))
        cid=self.e.new_cycle();self.e.run_one(cid,self.sample,"short")
        self.assertEqual(len(FakeTree.instances),1)
        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?",(cid,)),"SIMULATED_COMPLETE")

    # --- cadence ---
    def test_v01_run_one_admission_consumes_interval(self):
        cid=self.e.new_cycle()
        self.e.run_one(cid,self.sample,"short")
        stamp=self.cadence();self.assertIsNotNone(stamp)
        self.clock.t+=H2-1
        with self.assertRaisesRegex(Blocked,"start cadence"):self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),1);self.assertEqual(self.cadence(),stamp)
        self.assertEqual(self.one("SELECT COUNT(*) FROM video WHERE cycle=?",(cid,)),1)
        self.clock.t+=1
        self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),2)

    def test_v02_admitted_then_failed_consumes_interval(self):
        cid=self.e.new_cycle()
        with self.assertRaises(faults.WorkerFailure):self.e.run_one(cid,self.sample,"fault-exit")
        stamp=self.cadence();self.assertIsNotNone(stamp)
        with self.assertRaisesRegex(Blocked,"start cadence"):self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.cadence(),stamp);self.assertEqual(self.attempts(),1)
        self.assertEqual(self.one("SELECT code FROM production_failure"),"ENCODER_EXIT")

    def test_v03_refusals_before_admission_do_not_consume(self):
        cid=self.e.new_cycle()
        self.ram=700*2**20                                   # RAM (A2e-3 : < 768 Mio)
        with self.assertRaises(rest.ResourcePause):self.e.run_one(cid,self.sample,"short")
        self.assertIsNone(self.cadence());self.assertEqual(self.attempts(),0)
        self.e.stop("test");self.ram=2*GIB                    # STOP GLOBAL
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample,"short")
        self.assertIsNone(self.cadence());self.assertEqual(self.attempts(),0)
        resume(self.e);self.clock.t+=SIX_HOURS;cid=self.e.new_cycle()
        with self.e.gate.tx() as db:db.execute("UPDATE cycle SET cap=0 WHERE id=?",(cid,))   # limite de cycle
        with self.assertRaises(rest.BudgetEnd):self.e.run_one(cid,self.sample,"short")
        self.assertIsNone(self.cadence());self.assertEqual(self.attempts(),0)
        self.assertEqual(FakeTree.instances,[])               # aucun travailleur, même fictif

    def test_v04_run_cycle_no_chained_starts(self):
        cid,done=self.e.run_cycle(self.sample,wait_next=lambda stop,sec:None)
        self.assertEqual((done,len(FakeTree.instances)),(1,1))   # une seule vidéo admise, pas d'enchaînement
        self.assertEqual(self.attempts(),1)
        self.assertEqual(self.one("SELECT closed FROM cycle WHERE id=?",(cid,)),1)

    def test_v05_failure_in_run_cycle_no_chained_retry(self):
        real_init=FakeTree.__init__
        def first_fails(tree,folder,mode,ticket=None):
            worker_tree.redeem(ticket,folder,mode)
            real_init(tree,folder,"fault-exit",ticket=worker_tree.test_ticket(folder,"fault-exit"))
        with patch.object(FakeTree,"__init__",first_fails):
            cid,done=self.e.run_cycle(self.sample,wait_next=lambda stop,sec:None)
        self.assertEqual((done,len(FakeTree.instances)),(0,1))
        self.assertEqual(self.one("SELECT COUNT(*) FROM production_failure"),1)

    # --- production unique ---
    def test_v06_no_parallel_production(self):
        cid=self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            work=pool.submit(self.e.run_one,cid,self.sample,"cooperative")
            tree=self.started()
            self.clock.t+=H2                                 # même avec l'intervalle écoulé
            with self.assertRaises(Blocked):self.e.run_one(cid,self.sample,"short")
            with self.assertRaises(Blocked):initial(self.root,self.clock,self.key,False)
            self.e.stop("test")
            with self.assertRaises(Blocked):work.result(10)
        self.assertFalse(tree.alive);self.assertTrue((tree.folder/"stop.signal").exists())
        self.assertEqual(self.attempts(),1)
        self.assertEqual(self.one("SELECT COUNT(*) FROM render_attempt WHERE state='RUNNING'"),0)

    # --- interruption, redémarrage ---
    def test_v07_lock_persists_after_interruption_and_reboot(self):
        cid=self.e.new_cycle()
        with ThreadPoolExecutor(1) as pool:
            work=pool.submit(self.e.run_one,cid,self.sample,"cooperative")
            self.started()
            self.e.stop("interruption")
            with self.assertRaises(Blocked):work.result(10)
        stamp=self.cadence();self.assertIsNotNone(stamp)
        self.assertEqual(self.one("SELECT state FROM render_attempt"),"INTERRUPTED")
        self.e.close();self.e=initial(self.root,self.clock,self.key,False)
        with self.e.gate.connection() as db:self.assertEqual(self.e.gate.state(db)[0],"STOP")
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample,"short")   # aucun démarrage automatique
        resume(self.e)
        self.clock.t+=SIX_HOURS-60
        self.e.new_cycle()                                   # A2e-4 (Billel) : plus de règle des 6 h entre cycles
        self.assertEqual(self.cadence(),stamp)
        self.clock.t+=60;cid=self.e.new_cycle()
        self.e.run_one(cid,self.sample,"short")              # > 2 h : admis
        self.assertNotEqual(self.cadence(),stamp)

    # --- horloge ---
    def test_v08_clock_back_blocks_until_verified(self):
        cid=self.e.new_cycle();self.e.run_one(cid,self.sample,"short");stamp=self.cadence()
        self.clock.t-=5                                      # l'horloge recule
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample,"short")
        self.assertTrue(self.e.gate.latched.is_set())
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")
        self.assertEqual(self.cadence(),stamp);self.assertEqual(self.attempts(),1)
        self.assertEqual(self.one("SELECT reason FROM cadence_fault WHERE cleared=0"),"clock moved back")
        self.clock.t+=SIX_HOURS+5;resume(self.e);cid=self.e.new_cycle()      # horloge revenue, réarmé
        with self.assertRaisesRegex(Blocked,"awaiting verification"):self.e.run_one(cid,self.sample,"short")
        self.e.close();self.e=initial(self.root,self.clock,self.key,False)      # redémarrage
        self.assertEqual(self.one("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"),1)
        resume(self.e);self.clock.t+=SIX_HOURS;cid=self.e.new_cycle()
        with self.assertRaisesRegex(Blocked,"awaiting verification"):self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),1)
        self.verify_then_admit(attempts_before=1)

    def verify_then_admit(self,attempts_before):
        with self.assertRaisesRegex(Blocked,"requires STOP"):self.verify()
        self.e.stop("verification");self.verify()
        self.assertEqual(self.one("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"),0)
        self.assertEqual(self.cadence()[1],"verification")
        resume(self.e);self.clock.t+=SIX_HOURS;cid=self.e.new_cycle()
        self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),attempts_before+1)

    def test_v09_inconsistent_cadence_timestamp_blocks_until_verified(self):
        cid=self.e.new_cycle()
        with self.e.gate.tx() as db:
            db.execute("INSERT INTO start_cadence VALUES(1,?,?)",(self.clock.wall()+3600,"f"*32))
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.one("SELECT state FROM control"),"STOP")
        resume(self.e);self.clock.t+=SIX_HOURS;cid=self.e.new_cycle()   # le temps a « effacé » l'incohérence
        with self.assertRaisesRegex(Blocked,"awaiting verification"):self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),0)
        self.verify_then_admit(attempts_before=0)

    def test_v11_verification_restarts_interval(self):
        cid=self.e.new_cycle()
        with self.e.gate.tx() as db:
            db.execute("INSERT INTO start_cadence VALUES(1,?,?)",(self.clock.wall()+60,"f"*32))
        with self.assertRaises(Blocked):self.e.run_one(cid,self.sample,"short")
        self.clock.t+=SIX_HOURS
        self.verify();verified=self.cadence()[0]
        resume(self.e);cid=self.e.new_cycle()
        with self.assertRaisesRegex(Blocked,"start cadence"):self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),0)
        self.clock.t+=H2
        self.e.run_one(cid,self.sample,"short")
        self.assertEqual(self.attempts(),1);self.assertGreaterEqual(self.cadence()[0]-verified,H2)
        self.e.stop("x")
        with self.assertRaisesRegex(Blocked,"no cadence fault"):self.verify()

    # --- route réelle ---
    def test_v10_real_route_stays_locked_and_untouched(self):
        cid=self.e.new_cycle()
        with self.assertRaises(PermissionError):self.e.render_h264(cid,uuid.uuid4().hex,None)
        self.assertIsNone(self.cadence());self.assertEqual(self.attempts(),0)
        self.assertEqual(FakeTree.instances,[])

if __name__=="__main__":unittest.main(verbosity=2)
