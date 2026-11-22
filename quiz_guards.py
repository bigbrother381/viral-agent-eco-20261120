"""Input identity, single-use admission and decoded output checks for the isolated GTA quiz."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import ctypes as c
from ctypes import wintypes
import hashlib
import json
import msvcrt
import os
import re
import stat
import struct
import time

from stop_lab import Blocked
from mf_decode import InvalidMedia, H264, stream

MANIFEST = Path(__file__).with_name("MANIFESTE.json")
MANIFEST_SHA = "3ac1d901329ed9c2b2ed9f8845d1f484023232fe243673f74829ad0b4924aada"
POSES = tuple(start+step for start in (0,90,270,390) for step in (0,3,6,9))
NAMES = {i:f"frame-{i:03}.png" for i in POSES}
WIDTH, HEIGHT = 1080, 1920
FIXTURE_ACTION = "ADMIT_SIMULATED_GTA_TRIAL"
CREATE = c.WinDLL("kernel32",use_last_error=True).CreateFileW
CREATE.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,c.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
CREATE.restype = wintypes.HANDLE

def check_path(path):
    for part in (*reversed(path.parents), path):
        if part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise InvalidMedia("redirected path")

@contextmanager
def locked(path):
    """Hold read-only sharing through consumption. Windows refuses writers and renames."""
    path=Path(path).absolute()
    check_path(path)
    handle=CREATE(str(path),0x80000000,1,None,3,0x00200000,None)
    if handle == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    with os.fdopen(msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY),'rb') as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise InvalidMedia("unexpected file identity")
        yield f

def file_sha(f,checkpoint=None):
    f.seek(0)
    digest=hashlib.sha256()
    while chunk:=f.read(256*1024):
        if checkpoint is not None:checkpoint()
        digest.update(chunk)
    result=digest.hexdigest()
    f.seek(0)
    return result

@contextmanager
def pin_poses(directory, manifest, expected_digest):
    directory=Path(directory)
    with ExitStack() as stack:
        doc=stack.enter_context(locked(manifest))
        if file_sha(doc)!=expected_digest:
            raise InvalidMedia("manifest fingerprint changed")
        rows=json.load(doc)["poses"]
        if [r["frame"] for r in rows]!=list(POSES):
            raise InvalidMedia("invalid pose schedule")
        check_path(directory.absolute())
        if {p.name for p in directory.iterdir()}!=set(NAMES.values()):
            raise InvalidMedia("incomplete or unexpected pose set")
        paths={}
        for i,row in zip(POSES,rows,strict=True):
            name=NAMES[i]
            if row["path"]!="frames-a-valider/"+name:
                raise InvalidMedia("unexpected pose name")
            path=directory/name
            f=stack.enter_context(locked(path))
            if file_sha(f)!=row["sha256"] or f.read(16)!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" or f.read(8)!=struct.pack(">II",WIDTH,HEIGHT):
                raise InvalidMedia("incorrect pose "+name)
            paths[i]=path
        yield paths

def binding(cid,attempt,manifest_hash):
    if type(cid) is not int or not re.fullmatch(r"[a-f0-9]{32}",attempt) or not re.fullmatch(r"[a-f0-9]{64}",manifest_hash):
        raise Blocked("invalid attempt identity")
    return dict(cycle=cid,attempt=attempt,manifest=manifest_hash,profile="gta-1080x1920-30-540-noaudio-v1")

def consume_once(engine,cid,attempt,manifest_hash,token,read,*,fixture=False):
    """The durable transaction is committed before any worker can start."""
    from adaptive import checked
    body=binding(cid,attempt,manifest_hash)
    if fixture:
        verify=engine.gate.consume
        action=FIXTURE_ACTION
    else:
        # A1 (B2) : real_render_enabled=false -> refus, même avec un PIN valide. Sinon, l'autorisation par PIN
        # est vérifiée et consommée par le moteur dans CETTE transaction (nonce persistant, cadence, RAM, STOP).
        engine.require_real_render()
        def verify(db,token,action,epoch,body):
            return engine.consume_render_grant(db,token,body,purpose="render",epoch=epoch)
        action="ADMIT_REAL_GTA_TRIAL"
    with engine.safety_tx() as db:
        window,_=engine._window(db,cid)
        checked(engine.p,engine.sample(read),engine.tick())
        with engine.gate.intent:
            epoch=engine.permit(db)
            if window["epoch"]!=epoch:raise Blocked("STOP epoch changed")
            if fixture and (not isinstance(token,(tuple,list)) or len(token)!=2
                    or not isinstance(token[0],dict) or type(token[0].get("expires")) is not int
                    or not time.time()<token[0]["expires"]):
                raise Blocked("expired or malformed authorization")
            db.execute("CREATE TABLE IF NOT EXISTS quiz_admission(attempt TEXT PRIMARY KEY,manifest TEXT NOT NULL,cycle INTEGER NOT NULL,epoch INTEGER NOT NULL,scope TEXT NOT NULL)")
            actor=verify(db,token,action,epoch,body)
            saved=db.execute("INSERT OR IGNORE INTO quiz_admission VALUES(?,?,?,?,?)",(attempt,manifest_hash,cid,epoch,action))
            if saved.rowcount!=1:
                raise Blocked("attempt already consumed")
            # Economy-mode cadence, in the same transaction: a refusal rolls back nonce and admission.
            engine.cadence_admit(db,attempt)
            engine.gate.log(db,actor,epoch,action+"_CONSUMED",detail=attempt)

def boxes(f,start,end):
    while start<end:
        f.seek(start)
        head=f.read(8)
        if len(head)!=8: raise InvalidMedia("truncated MP4 box")
        size,tag=struct.unpack(">I4s",head)
        skip=8
        if size==1:
            ext=f.read(8)
            if len(ext)!=8: raise InvalidMedia("truncated wide box")
            size=struct.unpack(">Q",ext)[0]
            skip=16
        if size==0: size=end-start
        if size<skip or size>end-start: raise InvalidMedia("invalid MP4 box size")
        yield tag,(start+skip,start+size)
        start+=size

def only(f,bounds,tag):
    entries=[span for name,span in boxes(f,*bounds) if name==tag]
    if len(entries)!=1: raise InvalidMedia("expected one "+tag.decode("ascii"))
    return entries[0]

def local_track(f):
    """Confirm a self-contained, single-track ISO file before giving a path to Windows."""
    root=(0,f.seek(0,2))
    start,end=only(f,root,b"ftyp")
    f.seek(start)
    if end-start<8 or f.read(4) not in (b"isom",b"mp41",b"mp42",b"avc1",b"iso2"):
        raise InvalidMedia("unsupported MP4 brand")
    only(f,root,b"mdat")
    mdia=only(f,only(f,only(f,root,b"moov"),b"trak"),b"mdia")
    start,end=only(f,mdia,b"hdlr")
    f.seek(start+8)
    if end-start<12 or f.read(4)!=b"vide":raise InvalidMedia("not a video track")
    minf=only(f,mdia,b"minf")
    start,end=only(f,only(f,minf,b"dinf"),b"dref")
    f.seek(start)
    if end-start!=20 or f.read(20)!=bytes.fromhex("00000000000000010000000c75726c2000000001"):
        raise InvalidMedia("external or ambiguous media reference")
    start,end=only(f,only(f,minf,b"stbl"),b"stsd")
    f.seek(start)
    if f.read(8)!=bytes.fromhex("0000000000000001"):raise InvalidMedia("sample description count")
    desc=list(boxes(f,start+8,end))
    if len(desc)!=1:raise InvalidMedia("unexpected video descriptions")
    return desc[0][0]

# Each tile compares sampled RGB pixels independently. Dense text and check-mark
# regions prevent the large, uniform background from hiding a missing answer.
REGIONS=((0,0,1080,1920,16),(96,346,890,590,6),(104,825,910,1210,6),
         (120,780,880,1270,6),(100,1310,850,1475,8))

def fingerprint(raw,stride):
    if len(raw)!=WIDTH*HEIGHT*4 or abs(stride)!=WIDTH*4:
        raise InvalidMedia("bad decoded surface length")
    tiles=[]
    plane=memoryview(raw)
    for left,top,right,bottom,step in REGIONS:
        for y0 in range(top,bottom,64):
            for x0 in range(left,right,64):
                tile=bytearray()
                for y in range(y0,min(y0+64,bottom),step):
                    base=(y if stride>0 else HEIGHT-1-y)*abs(stride)
                    row=plane[base+4*x0:base+4*min(x0+64,right)]
                    for ch in range(3):
                        tile.extend(row[ch::4*step].tobytes())
                tiles.append(bytes(tile))
    return tuple(tiles)

def visually_matches(frame,reference):
    if not frame or len(frame)!=len(reference): return False
    for a,b in zip(frame,reference):
        if not b or len(a)!=len(b):return False
        if a==b: continue
        if sum(abs(x-y)>36 for x,y in zip(a,b))>len(b)*0.12:
            return False
    return True

def _check_sequence(fmt,rows,reference,checkpoint,codec,size):
    if fmt.codec!=codec or fmt.size!=size or fmt.rate[1]<=0 or fmt.rate[0]!=30*fmt.rate[1]:
        raise InvalidMedia("wrong H.264 profile, dimensions or cadence")
    count=0
    ref=None
    for i,(stamp,duration,visual) in enumerate(rows):
        checkpoint()
        if i>=540: raise InvalidMedia("too many frames")
        pts=round(i*10_000_000/30)
        end=round((i+1)*10_000_000/30)
        if abs(stamp-pts)>1000 or duration<=0 or abs(stamp+duration-end)>1000:
            raise InvalidMedia("incorrect frame timestamp or duration")
        if i in NAMES: ref=reference(i)
        if not visually_matches(visual,ref):
            raise InvalidMedia(f"visual mismatch at frame {i}")
        count=i+1
    if count!=540: raise InvalidMedia("truncated sequence")
    checkpoint()
    return dict(frames=count,width=size[0],height=size[1],fps=30,reveal_frame=270,last_frame=539,audio_tracks=0)

def validate_sequence(fmt,rows,reference,checkpoint):
    return _check_sequence(fmt,rows,reference,checkpoint,H264,(WIDTH,HEIGHT))

def audit_file(path,opened,codecs,evaluate,checkpoint):
    checkpoint()
    if local_track(opened) not in codecs:
        raise InvalidMedia("unexpected MP4 sample entry codec")
    with stream(path) as (fmt,frames):
        proof=evaluate(fmt,frames)
    proof["sha256"]=file_sha(opened,checkpoint)
    checkpoint()
    return proof

@contextmanager
def output_candidate(path):
    from production_failures import WorkerFailure
    if not path.exists():
        raise WorkerFailure("OUTPUT_MISSING")
    with locked(path) as f:
        if os.fstat(f.fileno()).st_size==0:
            raise WorkerFailure("OUTPUT_EMPTY")
        yield f

def validate_mp4(path,opened,poses,checkpoint):
    from h264_native import gd, P, Startup, pixels
    def evaluate(fmt,frames):
        token=P()
        if gd.GdiplusStartup(c.byref(token),c.byref(Startup(1,None,False,False)),None):
            raise InvalidMedia("pose reader unavailable")
        try:
            def decoded():
                for stamp,duration,data,stride in frames:
                    checkpoint()
                    yield stamp,duration,fingerprint(data,stride)
            def reference(i):
                return fingerprint(pixels(poses[i]),WIDTH*4)
            return validate_sequence(fmt,decoded(),reference,checkpoint)
        finally:
            gd.GdiplusShutdown(token)
    return audit_file(path,opened,(b"avc1",b"avc3"),evaluate,checkpoint)

def read_receipt(folder,opened,checkpoint):
    with locked(folder/"decoded.json") as receipt:
        if os.fstat(receipt.fileno()).st_size>4096:
            raise InvalidMedia("oversized receipt")
        row=json.load(receipt)
    if not isinstance(row,dict) or row.get("attempt")!=folder.name or row.get("manifest")!=MANIFEST_SHA:
        raise InvalidMedia("wrong decoder receipt identity")
    proof=row.get("proof")
    if not isinstance(proof,dict) or proof.get("sha256")!=file_sha(opened,checkpoint):
        raise InvalidMedia("fingerprint differs from decoded file")
    check_evidence(proof)
    return proof

def check_evidence(proof):
    required=dict(frames=540,width=WIDTH,height=HEIGHT,fps=30,reveal_frame=270,last_frame=539,audio_tracks=0)
    if (set(proof)!=(set(required)|{"sha256"}) or any(type(proof.get(k))!=int or proof[k]!=v for k,v in required.items())
            or not isinstance(proof["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",proof["sha256"])):
        raise InvalidMedia("incomplete decoder evidence")
def record_output(db,attempt,manifest_hash,proof,*,fixture=False):
    check_evidence(proof)
    scope=FIXTURE_ACTION if fixture else "ADMIT_REAL_GTA_TRIAL"
    if not db.execute("SELECT 1 FROM quiz_admission WHERE attempt=? AND manifest=? AND scope=?",
                      (attempt,manifest_hash,scope)).fetchone():
        raise InvalidMedia("output is not bound to a consumed admission in this scope")
    db.execute("""CREATE TABLE IF NOT EXISTS quiz_output(attempt TEXT PRIMARY KEY,manifest TEXT NOT NULL,
                sha256 TEXT NOT NULL,evidence TEXT NOT NULL)""")
    db.execute("INSERT INTO quiz_output VALUES(?,?,?,?)",
               (attempt,manifest_hash,proof["sha256"],json.dumps(proof,sort_keys=True)))

def install_completion_guards(db):
    db.execute("CREATE TABLE IF NOT EXISTS quiz_admission(attempt TEXT PRIMARY KEY,manifest TEXT NOT NULL,cycle INTEGER NOT NULL,epoch INTEGER NOT NULL,scope TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS quiz_output(attempt TEXT PRIMARY KEY,manifest TEXT NOT NULL,sha256 TEXT NOT NULL,evidence TEXT NOT NULL)")
    verified="""SELECT 1 FROM render_attempt a JOIN quiz_admission g ON g.attempt=a.folder
        JOIN quiz_output o ON o.attempt=a.folder AND o.manifest=g.manifest
        JOIN control c ON c.id=1 AND c.state='RUN' AND c.epoch=g.epoch
        WHERE g.scope='ADMIT_REAL_GTA_TRIAL' AND length(o.sha256)=64
        AND json_extract(o.evidence,'$.sha256')=o.sha256 AND json_extract(o.evidence,'$.frames')=540"""
    for table,field,condition in (
        ("video","task_state","a.task=NEW.id AND g.cycle=NEW.cycle AND NEW.bytes>0 AND NEW.done IS NOT NULL"),
        ("render_attempt","state","a.folder=NEW.folder AND a.task=NEW.task AND EXISTS(SELECT 1 FROM video v WHERE v.id=a.task AND v.task_state='COMPLETE')")):
        for op in ("INSERT","UPDATE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS guarded_{table}_{op} BEFORE {op} ON {table}
                WHEN NEW.{field}='COMPLETE' AND NOT EXISTS({verified} AND {condition})
                BEGIN SELECT RAISE(ABORT,'verified production output required'); END""")
    # Historical rows in this isolated copy may be synthetic; preserve the evidence and timestamps.
    db.execute("""UPDATE video SET task_state='LEGACY_UNVERIFIED' WHERE task_state='COMPLETE'
        AND NOT EXISTS(SELECT 1 FROM render_attempt a JOIN quiz_output o ON o.attempt=a.folder
        JOIN quiz_admission g ON g.attempt=a.folder AND g.scope='ADMIT_REAL_GTA_TRIAL' WHERE a.task=video.id)""")
    db.execute("""UPDATE render_attempt SET state='LEGACY_UNVERIFIED' WHERE state='COMPLETE'
        AND NOT EXISTS(SELECT 1 FROM video v WHERE v.id=render_attempt.task AND v.task_state='COMPLETE')""")
