"""Offline regressions of the new boundaries; no encoder or real owner provider."""
from pathlib import Path
import sqlite3
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_pilot as fixture
import quiz_guards as quiz
import owner_auth
from production_failures import WorkerFailure
from stop_lab import Blocked,synthetic_confirmation,canonical
import hashlib,hmac,time,uuid
from h264_native import require_render_authorization

class Finalisation(unittest.TestCase):
    def setUp(self):
        self.case=fixture.PilotTests("test_01_boot_stop_refusal_and_explicit_separate_rearm")
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.p=self.case.p
    def test_admission_stop_ram_and_healthy(self):
        c=self.case
        self.assertFalse(self.p.snapshot()["can_start"])
        self.assertIn("STOP",self.p.snapshot()["admission_reason"])
        c.armed()
        c.m.ram=700*2**20   # A2e-3 : plancher 768 Mio
        self.assertFalse(self.p.snapshot()["can_start"])
        self.assertIn("RAM",self.p.snapshot()["admission_reason"])
        c.m.ram=2*fixture.GIB
        self.assertTrue(self.p.snapshot()["can_start"])
        self.assertEqual(c.n("SELECT COUNT(*) FROM cycle"),0)
    def test_ram_change_at_confirmation(self):self.case.test_04_ram_drops_at_confirmation_no_permit_spent()
    def test_replay_and_expiry(self):
        c=self.case;c.armed()
        req=c.command("start")["challenge"];c.clock.t+=46;self.p.apply("confirm",req)
        self.assertIsNone(self.p.active)
        req=c.command("start")["challenge"];self.p.apply("confirm",req);self.p.apply("confirm",req)
        self.assertEqual(self.p.reason_id,"refused")
        self.assertEqual(c.n("SELECT count(*) FROM quiz_admission"),1)
    def test_real_identity_unavailable(self):
        with self.assertRaises(PermissionError):require_render_authorization()
        for token in [({"owner":"owner-fixture"}, "fixture"), owner_auth.OwnerAssertion(b"unverified")]:
            with self.assertRaises(Blocked):owner_auth.consume_real(None,token,"ADMIT_REAL_GTA_TRIAL",1,{})
    def test_signed_grant_expiration_and_replay(self):
        c=self.case;c.armed();cid=c.e.new_cycle();attempt=uuid.uuid4().hex
        with c.e.gate.connection() as db:_,epoch=c.e.gate.state(db)
        from pilot import DIGEST
        token=synthetic_confirmation(c.key,quiz.FIXTURE_ACTION,epoch,quiz.binding(cid,attempt,DIGEST))
        stale=dict(token[0],expires=int(time.time())-1)
        signed=(stale,hmac.digest(c.key,canonical(stale),"sha256").hex())
        def consume(value):quiz.consume_once(c.e,cid,attempt,DIGEST,value,c.m.read,fixture=True)
        with self.assertRaises(Blocked):consume(signed)
        consume(token)
        with self.assertRaises(Blocked):consume(token)
        self.assertEqual(c.n("SELECT count(*) FROM quiz_admission"),1)
    def test_incomplete_evidence_and_hash_rejected(self):
        c=self.case;c.running()
        proof=dict(frames=540,width=1080,height=1920,fps=30,audio_tracks=0,last_frame=539,reveal_frame=270)
        for invalid in (proof,dict(proof,sha256="short"),dict(proof,sha256="0"*64,frames=539)):
            with self.assertRaises(quiz.InvalidMedia):quiz.check_evidence(invalid)
        with c.e.gate.connection() as db,self.assertRaises(quiz.InvalidMedia):
            quiz.record_output(db,self.p.active[2],quiz.MANIFEST_SHA,dict(proof,sha256="0"*64))
        self.assertEqual(c.n("SELECT COUNT(*) FROM quiz_output"),0)
    def test_simulated_end_is_never_complete(self):
        c=self.case;c.running();c.clock.t+=19;c.command("tick")
        self.assertEqual(c.n("SELECT task_state FROM video"),"SIMULATED_COMPLETE")
        self.assertEqual(c.n("SELECT state FROM render_attempt"),"SIMULATED_COMPLETE")
        self.assertEqual(c.n("SELECT count(*) FROM quiz_output"),0)
    def test_no_complete_even_with_nonzero_size(self):
        c=self.case;c.running()
        with c.e.gate.connection() as db:
            for sql in ["UPDATE video SET bytes=99,done=1,task_state='COMPLETE'", "UPDATE render_attempt SET state='COMPLETE'"]:
                with self.assertRaises(sqlite3.IntegrityError):db.execute(sql)
        self.assertEqual(c.n("SELECT task_state FROM video"),"RUNNING")
    def test_invalid_outputs(self):
        c=self.case;p=c.root/"temoin.bin"
        with self.assertRaisesRegex(WorkerFailure,"OUTPUT_MISSING"),quiz.output_candidate(p):pass
        p.write_bytes(b"")
        with self.assertRaisesRegex(WorkerFailure,"OUTPUT_EMPTY"),quiz.output_candidate(p):pass
        for payload in [b"ftyp", (Path(__file__).parent/"temoins/corrompu-avc.bin").read_bytes()]:
            p.write_bytes(payload)
            with quiz.output_candidate(p) as opened,self.assertRaises((ValueError,OSError)):
                quiz.validate_mp4(p,opened,{},lambda:None)
    def test_durable_explicit_failure(self):
        c=self.case;c.running();c.e.report_failure(self.p.active[2],"OUTPUT_EMPTY");c.command("tick")
        self.assertEqual(c.n("SELECT code FROM production_failure"),"OUTPUT_EMPTY")
        self.assertEqual(c.n("SELECT state FROM render_attempt"),"FAILED")
        self.assertEqual(c.n("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
    def test_stop_at_completion_boundary_and_reopen(self):
        c=self.case;c.running();c.clock.t+=18
        c.command("stop");c.command("tick")
        self.assertEqual(c.n("SELECT COUNT(*) FROM video WHERE done IS NOT NULL"),0)
        c.e.close();c.boot(False)
        self.assertEqual(c.p.snapshot()["status"],"STOP verrouillé")
        self.assertFalse(c.p.snapshot()["can_start"])
        self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt WHERE state='RUNNING'"),0)

if __name__=="__main__":unittest.main(verbosity=2)
