"""Durable outcomes for the production supervisor; only trusted worker observations enter here."""
from dataclasses import dataclass
import json
from stop_lab import Blocked, Gate
import rest_state

WINDOW = 86400
END_CYCLE = 20
STOP_ALL = 30
TECHNICAL = frozenset({"ENCODER_EXIT", "INCOMPLETE_OUTPUT", "OUTPUT_IO", "OUTPUT_MISSING", "OUTPUT_EMPTY", "OUTPUT_NOT_VALIDATED"})
SECURITY = frozenset({"SECURITY_FAULT", "UNCLASSIFIED_EXIT", "UNEXPECTED_FILE_IDENTITY"})
CODES = TECHNICAL | SECURITY

class WorkerFailure(Blocked):
    def __init__(self, code):
        if code not in CODES:
            raise ValueError("Unknown worker outcome")
        super().__init__(code)
        self.code = code

@dataclass(frozen=True)
class Outcome:
    action: str
    count: int
    duplicate: bool = False

def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS production_item(
        task INTEGER PRIMARY KEY REFERENCES video, item INTEGER NOT NULL UNIQUE REFERENCES item)""")
    db.execute("""CREATE TABLE IF NOT EXISTS production_failure(
        task INTEGER PRIMARY KEY REFERENCES video, attempt INTEGER NOT NULL UNIQUE REFERENCES render_attempt,
        observed INTEGER NOT NULL, category TEXT NOT NULL CHECK(category IN ('TECHNICAL','SECURITY')),
        code TEXT NOT NULL, total INTEGER NOT NULL, action TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS failure_security_escalation(
        attempt INTEGER PRIMARY KEY REFERENCES render_attempt, observed INTEGER NOT NULL, code TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS failure_window ON production_failure(category,observed)")
    db.execute("""CREATE TRIGGER IF NOT EXISTS terminal_failure BEFORE UPDATE ON video
        WHEN EXISTS(SELECT 1 FROM production_failure f WHERE f.task=OLD.id)
        AND (NEW.task_state<>OLD.task_state OR NEW.done IS NOT NULL OR NEW.waiting<>0)
        BEGIN SELECT RAISE(ABORT,'Failed video is terminal'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS no_failed_retry BEFORE INSERT ON render_attempt
        WHEN EXISTS(SELECT 1 FROM production_failure WHERE task=NEW.task)
        BEGIN SELECT RAISE(ABORT,'Failed video cannot be retried'); END""")

def link_item(db,task):
    existing=db.execute("SELECT item FROM production_item WHERE task=?",(task,)).fetchone()
    if existing is None:
        item=db.execute("INSERT INTO item(media,settings,level,evidence,score) VALUES(?, '{}',3,0,0)",
                        (b"",)).lastrowid
        db.execute("INSERT INTO production_item(task,item) VALUES(?,?)",(task,item))

class ProductionGate(Gate):
    @staticmethod
    def require_complete(db,item):
        row=db.execute("""SELECT 1 FROM production_item p JOIN video v ON v.id=p.task
                    WHERE p.item=? AND v.task_state='COMPLETE' AND v.done IS NOT NULL
                    AND NOT EXISTS(SELECT 1 FROM production_failure f WHERE f.task=v.id)""",(item,)).fetchone()
        if row is None:
            raise Blocked("Production incomplete or not validated")

    @classmethod
    def snapshot(cls,db,item_id):
        cls.require_complete(db,item_id)
        return super().snapshot(db,item_id)

    def check_validation_source(self,db,item):
        self.require_complete(db,item)

def count(db,now):
    return db.execute("""SELECT COUNT(*) FROM production_failure
        WHERE category='TECHNICAL' AND observed>? AND observed<=?""",(now-WINDOW,now)).fetchone()[0]

def register(engine,folder,code):
    """Record one terminal result and its threshold decision in a single SQLite writer transaction."""
    if code not in CODES:
        raise rest_state.Critical("Unknown failure classification")
    with engine.gate.tx() as db:
        attempt=db.execute("""SELECT a.id,a.task,a.state AS attempt_state,v.cycle,v.task_state,v.done
                    FROM render_attempt a JOIN video v ON v.id=a.task WHERE a.folder=?""",(folder,)).fetchone()
        if attempt is None:
            raise Blocked("No registered attempt")
        aid,task=attempt["id"],attempt["task"]
        prior=db.execute("SELECT attempt,code,total,action FROM production_failure WHERE task=?",(task,)).fetchone()
        if prior is not None:
            if prior["attempt"]!=aid:
                raise Blocked("Obsolete attempt")
            escalated=db.execute("SELECT 1 FROM failure_security_escalation WHERE attempt=?",(aid,)).fetchone()
            if escalated:
                return Outcome("GLOBAL_STOP",prior["total"],True)
            if code in SECURITY and prior["code"] in TECHNICAL:
                # A second symptom cannot count twice; a new critical fact still locks STOP.
                now=engine.now(db)
                db.execute("INSERT INTO failure_security_escalation VALUES(?,?,?)",(aid,now,code))
                engine.gate.latched.set()
                epoch=engine.gate.stop_in_db(db,"failure-policy")
                engine.gate.log(db,"production-supervisor",epoch,"SECURITY_ESCALATION",
                                detail=json.dumps({"task":task,"attempt":aid,"code":code,"at":now}))
                rest_state.interrupt_all(db,"critical security escalation")
                return Outcome("GLOBAL_STOP",prior["total"])
            return Outcome(prior["action"],prior["total"],True)
        if attempt["done"] is not None or attempt["task_state"]!="RUNNING" or attempt["attempt_state"]!="RUNNING":
            raise Blocked("Attempt is not running")
        now=engine.now(db)
        category="TECHNICAL" if code in TECHNICAL else "SECURITY"
        total=count(db,now)+(category=="TECHNICAL")
        if category=="SECURITY" or total>=STOP_ALL:
            action="GLOBAL_STOP"
        elif total==END_CYCLE:
            action="END_CYCLE"
        else:
            action="NEXT_TASK"
        cid=attempt["cycle"]
        _,epoch=engine.gate.state(db)
        db.execute("UPDATE video SET task_state=?,waiting=0 WHERE id=?",
                   ("FAILED_"+category,task))
        db.execute("UPDATE render_attempt SET state='FAILED',reason=? WHERE id=?",(code,aid))
        db.execute("INSERT INTO production_failure VALUES(?,?,?,?,?,?,?)",
                   (task,aid,now,category,code,total,action))
        detail={"task":task,"attempt":aid,"cycle":cid,"at":now,"code":code,
                "validation":"NON_VALIDEE","technical_24h":total,"decision":action}
        if action in ("END_CYCLE","GLOBAL_STOP"):
            detail["window_start_exclusive"]=now-WINDOW
            detail["technical_causes"]=dict(db.execute("""SELECT code,COUNT(*) FROM production_failure
                  WHERE category='TECHNICAL' AND observed>? AND observed<=? GROUP BY code""",(now-WINDOW,now)))
        engine.gate.log(db,"production-supervisor",epoch,"PRODUCTION_FAILURE",detail=json.dumps(detail))
        if action=="END_CYCLE":
            engine.close_cycle_in_db(db,cid,"20 technical failures in rolling 24h")
        elif action=="GLOBAL_STOP":
            engine.gate.latched.set()
            engine.gate.stop_in_db(db,"failure-policy")
            rest_state.interrupt_all(db,"critical security error" if category=="SECURITY" else "30 technical failures in rolling 24h")
        return Outcome(action,total)
