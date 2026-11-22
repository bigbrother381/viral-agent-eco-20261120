"""Regression proofs for one isolated Windows copy. No encoder or publication client."""
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import shutil
import struct
import sys
import time
import unittest
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from test_rest import BASE, Clock, initial, read, resume
from stop_lab import Blocked, synthetic_confirmation, canonical
from rest_state import ResourcePause
import quiz_guards as q
from mf_decode import Format, H264, InvalidMedia
from fixture_mp4 import build

ROOT=BASE/("verrous-"+uuid.uuid4().hex)
ROOT.mkdir()
FOLDER=ROOT/"poses"
FOLDER.mkdir()
DOC=ROOT/"test-manifest.json"
sha=lambda b:hashlib.sha256(b).hexdigest()
noop=lambda:None

def chunk(name,body):
    return struct.pack(">I",len(body))+name+body+struct.pack(">I",zlib.crc32(name+body))

def png(i):
    row=b"\0"+bytes([i])*1080
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1080,1920,8,0,0,0,0))+chunk(b"IDAT",zlib.compress(row*1920))+chunk(b"IEND",b"")

records=[]
for seq,i in enumerate(q.POSES):
    p=FOLDER/q.NAMES[i]
    p.write_bytes(png(seq))
    records.append(dict(frame=i,path="frames-a-valider/"+p.name,sha256=sha(p.read_bytes())))
DOC.write_text(json.dumps(dict(poses=records)))
DIGEST=sha(DOC.read_bytes())
CODEC_JPEG="47504a4d-0000-0010-8000-00aa00389b71"
COLORS=[15,90,170,246]
JPG=[(HERE/f"card-{i}.jpg").read_bytes() for i in range(4)]

def scene(i):
    return int(i>=90)+int(i>=270)+int(i>=390)

def ref(i):
    return (bytes([COLORS[scene(i)]])*3,)

def virtual_rows(n=540,override=None):
    for i in range(n):
        t=round(i*10_000_000/30)
        row=(t,round((i+1)*10_000_000/30)-t,ref(i))
        yield override(i,row) if override else row

def contract(n=540,override=None,fmt=None,checkpoint=noop):
    return q.validate_sequence(fmt or Format(H264,(1080,1920),(30,1)),virtual_rows(n,override),ref,checkpoint)

def tiny_file(name,sequence=range(540),audio=False):
    target=ROOT/name
    target.write_bytes(build([JPG[scene(i)] for i in sequence],extra_audio=audio))
    return target

def audit_tiny(path):
    def analyze(fmt,frames):
        return q._check_sequence(fmt,((t,d,(raw[:3],)) for t,d,raw,stride in frames),
                                 ref,noop,CODEC_JPEG,(16,16))
    with q.locked(path) as f:return q.audit_file(path,f,(b"jpeg",),analyze,noop)

class Poses(unittest.TestCase):
    def test_01_sixteen_hashed_poses_are_read_locked(self):
        with q.pin_poses(FOLDER,DOC,DIGEST) as poses:
            self.assertEqual(tuple(poses),q.POSES)
            with self.assertRaises(PermissionError):poses[270].open("r+b").close()

    def test_02_missing_each_pose_refused(self):
        for i in q.POSES:
            with self.subTest(i=i):
                pose=FOLDER/q.NAMES[i]; other=ROOT/(pose.name+".reserved")
                pose.rename(other)
                try:
                    with self.assertRaises(InvalidMedia),q.pin_poses(FOLDER,DOC,DIGEST): pass
                finally:other.rename(pose)

    def test_03_modified_each_pose_refused(self):
        for i in q.POSES:
            with self.subTest(i=i):
                p=FOLDER/q.NAMES[i]; prev=p.read_bytes()
                p.write_bytes(prev+b"changed")
                try:
                    with self.assertRaises(InvalidMedia),q.pin_poses(FOLDER,DOC,DIGEST): pass
                finally:p.write_bytes(prev)

    def test_04_changed_manifest_extra_pose_and_redirected_names(self):
        bad=ROOT/"replacement.json"
        bad.write_bytes(DOC.read_bytes()+b" ")
        with self.assertRaises(InvalidMedia),q.pin_poses(FOLDER,bad,DIGEST): pass
        a=[dict(r) for r in records]; a[0]["path"]="../elsewhere.png"
        bad.write_text(json.dumps(dict(poses=a)))
        with self.assertRaises(InvalidMedia),q.pin_poses(FOLDER,bad,sha(bad.read_bytes())): pass
        extra=FOLDER/"frame-269.png";extra.write_bytes(b"synthetic")
        try:
            with self.assertRaises(InvalidMedia),q.pin_poses(FOLDER,DOC,DIGEST): pass
        finally:extra.rename(ROOT/"extra-pose-witness.png")

class Output(unittest.TestCase):
    def test_05_native_mp4_decoder_reads_540_synthetic_jpeg_samples_and_sha(self):
        path=tiny_file("positive-fixture.mp4")
        proof=audit_tiny(path)
        self.assertEqual((proof["frames"],proof["width"],proof["height"]),(540,16,16))
        self.assertEqual(proof["sha256"],sha(path.read_bytes()))
        (ROOT/"decode-witness.json").write_text(json.dumps(proof,indent=2))

    def test_06_native_decoder_rejects_shifted_reveal_or_absent_last_card(self):
        for at,sub in [(269,270),(270,269),(539,389)]:
            sequence=list(range(540));sequence[at]=sub
            with self.subTest(frame=at):
                with self.assertRaisesRegex(InvalidMedia,f"frame {at}"):
                    audit_tiny(tiny_file(f"wrong-{at}.mp4",sequence))

    def test_07_extra_audio_track_and_external_references_rejected_before_decode(self):
        path=tiny_file("audio-fixture.mp4",range(2),audio=True)
        with self.assertRaises(InvalidMedia):audit_tiny(path)
        path=tiny_file("external-fixture.mp4",range(2))
        path.write_bytes(path.read_bytes().replace(b"url "+bytes.fromhex("00000001"),b"url "+bytes(4)))
        with self.assertRaises(InvalidMedia):audit_tiny(path)

    def test_08_truncated_container_and_corrupt_sample_rejected(self):
        p=tiny_file("truncated.mp4",range(2))
        p.write_bytes(p.read_bytes()[:-1])
        with self.assertRaises((OSError,InvalidMedia)):audit_tiny(p)
        p=tiny_file("damaged-samples.mp4")
        s=p.read_bytes()
        p.write_bytes(s.replace(JPG[2],bytes(len(JPG[2]))))
        with self.assertRaises((OSError,InvalidMedia)):audit_tiny(p)

    def test_09_real_entry_refuses_mjpeg_even_with_valid_synthetic_receipt(self):
        path=tiny_file("wrong-codec.mp4",range(2))
        with q.locked(path) as f,self.assertRaises(InvalidMedia):
            q.validate_mp4(path,f,{},noop)

    def test_10_full_profile_checks_540_and_visuals_at_269_270_389_390_539(self):
        result=contract()
        self.assertEqual((result["frames"],result["last_frame"],result["audio_tracks"]),(540,539,0))
        for i in (269,270,389,390,539):
            with self.subTest(i=i),self.assertRaisesRegex(InvalidMedia,f"frame {i}"):
                contract(override=lambda n,r:r[:2]+((bytes([255-COLORS[scene(n)]])*3,),) if n==i else r)

    def test_11_frame_count_dimensions_and_rate(self):
        for n in (539,541):
            with self.subTest(n=n),self.assertRaises(InvalidMedia):contract(n)
        for fmt in (Format(H264,(1920,1080),(30,1)),Format(H264,(1080,1920),(30000,1001)),
                    Format(CODEC_JPEG,(1080,1920),(30,1))):
            with self.subTest(fmt=fmt),self.assertRaises(InvalidMedia):contract(fmt=fmt)

    def test_12_irregular_timestamps_and_wrong_final_duration(self):
        with self.assertRaises(InvalidMedia):contract(override=lambda i,r:(r[0]+10000,r[1],r[2]) if i==270 else r)
        with self.assertRaises(InvalidMedia):contract(override=lambda i,r:(r[0],r[1]*2,r[2]) if i==539 else r)

    def test_13_visual_comparator_detects_local_removed_mark_and_orientation(self):
        blank=bytes(1080*1920*4)
        data=bytearray(blank)
        for y in range(1080,1112):
            k=(y*1080+800)*4;data[k:k+128]=bytes([255])*128
        intended=q.fingerprint(data,4320)
        self.assertTrue(q.visually_matches(intended,intended))
        self.assertFalse(q.visually_matches(q.fingerprint(blank,4320),intended))
        self.assertFalse(q.visually_matches(q.fingerprint(data,-4320),intended))

    def test_14_stop_during_validation_yields_no_evidence(self):
        calls=0
        def stop():
            nonlocal calls
            calls+=1
            if calls==270:raise Blocked("STOP fixture")
        with self.assertRaises(Blocked):contract(checkpoint=stop)

class Admission(unittest.TestCase):
    def setUp(self):
        self.root=BASE/uuid.uuid4().hex
        self.root.mkdir()
        self.key=secrets.token_bytes(32);self.clock=Clock()
        self.e=initial(self.root,self.clock,self.key,True)
        self.addCleanup(lambda:self.e.close())
        self.addCleanup(lambda:self.e.stop("end-of-quiz-test"))
        resume(self.e)
        self.cid=self.e.new_cycle(); self.attempt=uuid.uuid4().hex
        self.ram=2*1024**3
    def token(self,attempt=None,digest=DIGEST):
        with self.e.gate.connection() as db:_,epoch=self.e.gate.state(db)
        return synthetic_confirmation(self.key,q.FIXTURE_ACTION,epoch,q.binding(self.cid,attempt or self.attempt,digest))
    def admit(self,token,attempt=None):
        self.e.admit_quiz_fixture(self.cid,attempt or self.attempt,token,lambda:read(self.clock,self.ram),FOLDER,DOC,DIGEST)
    def test_15_first_grant_durable_before_launch_replay_and_reissue_blocked(self):
        token=self.token();self.admit(token)
        with self.assertRaises(Blocked):self.admit(token)
        with self.assertRaises(Blocked):self.admit(self.token())
        self.e.close();self.e=initial(self.root,self.clock,self.key,False)
        with self.e.gate.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM quiz_admission WHERE attempt=?",(self.attempt,)).fetchone()[0],1)
            self.assertEqual(self.e.gate.state(db)[0],"STOP")
        with self.assertRaises(Blocked):self.admit(token)
        resume(self.e)
        self.clock.t+=21601;self.cid=self.e.new_cycle()
        with self.assertRaises(Blocked):self.admit(token)
        with self.assertRaises(Blocked):self.admit(self.token())
    def test_16_expired_even_after_restart_and_forgery(self):
        body,_=self.token()
        body["expires"]=int(time.time())-10
        expired=(body,hmac.digest(self.key,canonical(body),"sha256").hex())
        with self.assertRaises(Blocked):self.admit(expired)
        with self.assertRaises(Blocked):self.admit((self.token()[0],"0"*64))
        self.e.close();self.e=initial(self.root,self.clock,self.key,False)
        resume(self.e);self.clock.t+=21601;self.cid=self.e.new_cycle()
        with self.assertRaises(Blocked):self.admit(expired)
    def test_17_wrong_attempt_manifest_and_scope(self):
        token=self.token()
        with self.assertRaises(Blocked):self.admit(token,uuid.uuid4().hex)
        with self.assertRaises(Blocked):self.admit(self.token(digest="a"*64))
        body,_=token;body["action"]="ADMIT_REAL_GTA_TRIAL"
        with self.assertRaises(Blocked):self.admit((body,hmac.digest(self.key,canonical(body),"sha256").hex()))
    def test_18_parallel_claims_only_one_acceptance(self):
        token=self.token()
        def claim(i):
            try:self.admit(token);return 1
            except Blocked:return 0
        with ThreadPoolExecutor(max_workers=6) as workers:self.assertEqual(sum(workers.map(claim,range(12))),1)
        with self.e.gate.connection() as db:self.assertEqual(db.execute("SELECT count(*) FROM quiz_admission").fetchone()[0],1)
    def test_19_stop_and_low_ram_block_admission(self):
        token=self.token()
        self.ram=700*1024**2   # A2e-3 : plancher 768 Mio
        with self.assertRaises(ResourcePause):self.admit(token)
        self.e.stop()
        self.ram=2*1024**3
        with self.assertRaises(Blocked):self.admit(token)
        with self.e.gate.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM used_nonce WHERE nonce=?",(token[0]["nonce"],)).fetchone()[0],0)
    def test_20_official_render_refuses_fixture_credentials(self):
        with self.assertRaises(PermissionError):self.e.render_h264(self.cid,self.attempt,self.token())
        self.assertEqual(list(self.root.rglob("*.mp4")),[])
    def test_21_evidence_commit_binding_and_atomic_rollback(self):
        self.admit(self.token())
        proof=contract()
        proof["sha256"]=sha(b"simulated coded bytes")
        with self.e.gate.tx() as db:
            with self.assertRaises(InvalidMedia):q.record_output(db,self.attempt,DIGEST,proof)
            with self.assertRaises(InvalidMedia):q.record_output(db,uuid.uuid4().hex,DIGEST,proof,fixture=True)
            with self.assertRaises(InvalidMedia):q.record_output(db,self.attempt,DIGEST,dict(proof,frames=539),fixture=True)
        with self.assertRaises(RuntimeError),self.e.gate.tx() as db:
            q.record_output(db,self.attempt,DIGEST,proof,fixture=True)
            raise RuntimeError("simulated failure before commit")
        with self.e.gate.tx() as db:q.record_output(db,self.attempt,DIGEST,proof,fixture=True)
        with self.e.gate.connection() as db:
            self.assertEqual(tuple(db.execute("SELECT manifest,sha256 FROM quiz_output").fetchone()),(DIGEST,proof["sha256"]))

    def test_22_missing_pose_rejected_before_nonce_is_spent(self):
        token=self.token()
        src=FOLDER/q.NAMES[270]
        temp=ROOT/"held-reveal.png"
        src.rename(temp)
        try:
            with self.assertRaises(InvalidMedia):self.admit(token)
        finally:temp.rename(src)
        with self.e.gate.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM used_nonce WHERE nonce=?",(token[0]["nonce"],)).fetchone()[0],0)

    def test_23_abrupt_process_exit_after_consumption(self):
        store=BASE/uuid.uuid4().hex;store.mkdir()
        script=("import os,secrets,sys;from pathlib import Path;"
                "sys.path.insert(0,str(Path.cwd()));from test_rest import Clock,initial,resume,read;"
                "from stop_lab import synthetic_confirmation;import quiz_guards as q;"
                "root,attempt,assets,doc,sha=sys.argv[1:];clock=Clock();"
                "key=secrets.token_bytes(32);e=initial(Path(root),clock,key,True);epoch=resume(e)[0]['epoch']+1;"
                "cid=e.new_cycle();grant=synthetic_confirmation(key,q.FIXTURE_ACTION,epoch,q.binding(cid,attempt,sha));"
                "e.admit_quiz_fixture(cid,attempt,grant,lambda:read(clock),Path(assets),Path(doc),sha);os._exit(0)")
        subprocess.run([sys.executable,"-IBS","-c",script,str(store),self.attempt,str(FOLDER),str(DOC),DIGEST],
                       check=True,cwd=HERE,timeout=20,capture_output=True)
        reopened=initial(store,self.clock,self.key,False)
        try:
            with reopened.gate.connection() as db:
                self.assertEqual(reopened.gate.state(db)[0],"STOP")
                self.assertEqual(db.execute("SELECT count(*) FROM quiz_admission WHERE attempt=?",(self.attempt,)).fetchone()[0],1)
        finally:reopened.close()

    def test_24_supervised_native_fixture_decoder_stops_midstream(self):
        from worker_tree import FixtureTree
        folder=self.root/uuid.uuid4().hex;folder.mkdir()
        (folder/"control-only").touch()
        shutil.copyfile(tiny_file("witness-input.mp4"),folder/"fixture.mp4")
        from worker_tree import test_ticket   # A1 (VA-014) : mode fictif (décodeur témoin), ticket de test autorisé
        tree=FixtureTree(folder,"h264-check-decode-fixture",ticket=test_ticket(folder,"h264-check-decode-fixture"))
        try:
            deadline=time.monotonic()+10
            while not (folder/"decoded-first-frame").exists() and time.monotonic()<deadline and tree.count():
                time.sleep(.02)
            self.assertTrue((folder/"decoded-first-frame").is_file())
            self.assertIn(tree.cancel(),("cooperative","forced"))
            self.assertEqual(tree.count(),0)
            self.assertFalse((folder/"decoded-all").exists())
            self.assertFalse((folder/"decoded.json").exists())
        finally:
            if tree.count():tree.cancel()
            tree.close()

    def test_25_production_decoder_worker_rejects_unapproved_inputs(self):
        import worker_tree
        from worker_tree import FixtureTree
        folder=self.root/uuid.uuid4().hex;folder.mkdir()
        (folder/"one-shot-trial").touch()
        # A2d (plan A1.2a § 8) : garanties VA-014 conservées, puis ticket « engine » lié au dossier unique du test.
        with self.assertRaises(ValueError):worker_tree.test_ticket(folder,"h264-validate-output")
        with self.assertRaisesRegex(PermissionError,"required"):FixtureTree(folder,"h264-validate-output")
        tree=FixtureTree(folder,"h264-validate-output",ticket=worker_tree.engine_ticket(folder,"h264-validate-output",folder.name))
        try:
            deadline=time.monotonic()+8
            while tree.count() and time.monotonic()<deadline:time.sleep(.02)
            self.assertEqual(tree.count(),0)
            self.assertEqual(tree.return_code(),71)
            self.assertFalse((folder/"decoded.json").exists())
        finally:
            if tree.count():tree.cancel()
            tree.close()

    def test_26_supervisor_checks_receipt_identity_digest_and_content(self):
        folder=self.root/self.attempt;folder.mkdir()
        target=folder/"example.bin";target.write_bytes(b"fictitious input")
        proof=dict(contract(),sha256=sha(target.read_bytes()))
        receipt=dict(attempt=self.attempt,manifest=q.MANIFEST_SHA,proof=proof)
        p=folder/"decoded.json"
        with q.locked(target) as held:
            p.write_text(json.dumps(receipt))
            self.assertEqual(q.read_receipt(folder,held,noop),proof)
            for bad in (dict(receipt,attempt="other"),dict(receipt,manifest="changed"),
                        dict(receipt,proof=dict(proof,frames=0)),dict(receipt,proof=dict(proof,sha256="0"*64))):
                p.write_text(json.dumps(bad))
                with self.assertRaises(InvalidMedia):q.read_receipt(folder,held,noop)

if __name__=="__main__":unittest.main(verbosity=2)
