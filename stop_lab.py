"""Isolated safety model. Contains no network adapter or production credentials."""
import hashlib
import hmac
import json
import msvcrt
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager


KINDS = ("production", "validation", "scheduling", "publication")


class Blocked(Exception):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def synthetic_confirmation(key, action, epoch, content, *, owner="owner-fixture", confirm=True):
    """Test double for a separate authenticator. This function must never ship as owner auth."""
    body = dict(owner=owner, action=action, epoch=epoch, data=content, confirm=confirm,
                nonce=uuid.uuid4().hex, expires=int(time.time())+60)
    signature = hmac.digest(key, canonical(body), "sha256").hex()
    return body, signature


SCHEMA = """
CREATE TABLE IF NOT EXISTS control (
    id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('STOP','RUN')),
    epoch INTEGER NOT NULL CHECK(epoch>=0));
CREATE TABLE IF NOT EXISTS item (
    id INTEGER PRIMARY KEY, media BLOB NOT NULL, settings TEXT NOT NULL,
    level INTEGER NOT NULL, evidence INTEGER NOT NULL, score INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS batch (id TEXT PRIMARY KEY, epoch INTEGER NOT NULL, owner TEXT NOT NULL,
    manifest BLOB NOT NULL, authorized_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approval (
    item INTEGER NOT NULL REFERENCES item, batch TEXT NOT NULL REFERENCES batch,
    epoch INTEGER NOT NULL, snapshot BLOB NOT NULL, active INTEGER NOT NULL,
    PRIMARY KEY(item,batch));
CREATE TABLE IF NOT EXISTS used_nonce (nonce TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS job (
    id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES item, kind TEXT NOT NULL,
    batch TEXT REFERENCES batch, epoch INTEGER NOT NULL, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempt (
    job INTEGER PRIMARY KEY REFERENCES job, item INTEGER NOT NULL, destination TEXT NOT NULL,
    state TEXT NOT NULL, receipt TEXT, UNIQUE(item,destination));
CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY, utc TEXT NOT NULL, actor TEXT NOT NULL, epoch INTEGER NOT NULL,
    action TEXT NOT NULL, job INTEGER, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS job_state ON job(state);
"""


class Gate:
    """One command arbiter per isolated database. Workers cannot send independently."""
    def __init__(self, dbfile, fixture_key, *, initialize=False):
        self.dbfile = dbfile
        self.key = fixture_key
        self.serial = threading.RLock()
        self.intent = threading.Lock()
        self.pending_stops = 0
        self.latched = threading.Event()
        self.latched.set()
        # Windows releases the byte-range lock if the controller process dies.
        # Empty-file locks can cover a byte beyond EOF. Never unlink a live lock file.
        self.instance = open(str(dbfile)+".owner.lock", "a+b")
        self.instance.seek(0)
        try:
            msvcrt.locking(self.instance.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            self.instance.close()
            raise Blocked("A controller already owns this database") from error
        try:
            if initialize:
                with self.connection() as db:
                    db.executescript(SCHEMA)
                    db.execute("INSERT INTO control VALUES (1,'STOP',0)")
            self.stop("supervisor-fixture", boot=True)
        except BaseException:
            self.close()
            raise

    def close(self):
        with self.serial:
            self.latched.set()
            if not self.instance.closed:
                self.instance.seek(0)
                try:
                    msvcrt.locking(self.instance.fileno(), msvcrt.LK_UNLCK, 1)
                finally:
                    self.instance.close()

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.dbfile, timeout=1, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            yield db
        finally:
            db.close()

    @contextmanager
    def tx(self):
        with self.serial:
            if self.instance.closed:
                raise Blocked("Controller no longer owns this database")
            try:
                with self.connection() as db:
                    db.execute("BEGIN IMMEDIATE")
                    try:
                        yield db
                        db.commit()
                    except BaseException:
                        db.rollback()
                        raise
            except sqlite3.Error as error:
                self.latched.set()
                raise Blocked("Control or audit store unavailable") from error

    def state(self, db):
        row = db.execute("SELECT state,epoch FROM control WHERE id=1").fetchone()
        if row is None or row["state"] not in ("RUN", "STOP") or type(row["epoch"]) is not int:
            self.latched.set()
            raise Blocked("Uncertain STOP state")
        return tuple(row)

    @staticmethod
    def log(db, actor, epoch, action, job=None, detail=""):
        db.execute("""INSERT INTO event(utc,actor,epoch,action,job,detail)
                      VALUES(strftime('%Y-%m-%dT%H:%M:%fZ','now'),?,?,?,?,?)""",
                   (actor, epoch, action, job, detail))

    def running(self, db):
        if self.latched.is_set():
            raise Blocked("STOP latch")
        state, epoch = self.state(db)
        if state != "RUN":
            raise Blocked("Stopped")
        return epoch

    def stop(self, actor, *, boot=False):
        # Intention closes admission while this request is waiting for a short critical section.
        with self.intent:
            self.pending_stops += 1
            self.latched.set()
        try:
            with self.tx() as db:
                return self.stop_in_db(db,actor,boot=boot)
        finally:
            with self.intent:
                self.pending_stops -= 1

    def stop_in_db(self,db,actor,*,boot=False):
        state, epoch = self.state(db)
        if state != "STOP" or boot:
            epoch += 1
        db.execute("UPDATE control SET state='STOP',epoch=? WHERE id=1", (epoch,))
        self.log(db, actor, epoch, "BOOT_STOP" if boot else "STOP")
        db.execute("UPDATE approval SET active=0 WHERE active=1")
        changes = {"queued": "cancelled", "working": "interrupted" if boot else "cancel_requested",
                   "sending": "unknown", "sent": "sent", "unknown": "unknown"}
        if boot:
            changes["cancel_requested"] = "interrupted"
        # Snapshot before changing states so no job is classified twice.
        rows = list(db.execute("SELECT id,state FROM job"))
        for row in rows:
            old = row["state"]
            if old not in changes:
                continue
            new = changes[old]
            if new != old:
                db.execute("UPDATE job SET state=? WHERE id=?", (new, row["id"]))
            self.log(db, actor, epoch, "STOP_JOB", row["id"], old+"->"+new)
        db.execute("UPDATE attempt SET state='unknown' WHERE state='sending'")
        return epoch

    def consume(self, db, token, action, epoch, content):
        try:
            body, signature = token
            expected = hmac.digest(self.key, canonical(body), "sha256").hex()
            valid = (hmac.compare_digest(expected, signature)
                     and body["owner"] == "owner-fixture" and body["confirm"] is True
                     and body["epoch"] == epoch and body["action"] == action
                     and body["data"] == content and body["expires"] >= time.time())
        except (TypeError, ValueError, KeyError):
            valid = False
        if not valid:
            raise Blocked("Owner confirmation invalid")
        cursor = db.execute("INSERT OR IGNORE INTO used_nonce VALUES (?)", (body["nonce"],))
        if not cursor.rowcount:
            raise Blocked("Confirmation replayed")
        return body["owner"]

    def resume(self, token):
        with self.serial:
            with self.tx() as db:
                state, epoch = self.state(db)
                if state != "STOP":
                    raise Blocked("Not stopped")
                owner = self.consume(db, token, "REPRISE", epoch, {"restart_jobs":False})
                db.execute("UPDATE control SET state='RUN',epoch=? WHERE id=1", (epoch+1,))
                self.log(db, owner, epoch+1, "REPRISE")
            with self.intent:
                if not self.pending_stops:
                    self.latched.clear()
        return epoch+1

    @staticmethod
    def snapshot(db, item_id):
        row = db.execute("SELECT * FROM item WHERE id=?", (item_id,)).fetchone()
        if row is None or row["level"] != 1 or row["evidence"] != 1:
            raise Blocked("Eligibility or evidence missing")
        return {"id":item_id, "sha256":digest(row["media"]), "settings":json.loads(row["settings"])}

    def approve(self, token, batch, ids, *, after_item=None):
        if not ids or len(ids) != len(set(ids)):
            raise Blocked("Empty or duplicate selection")
        with self.tx() as db:
            epoch = self.running(db)
            entries = [self.snapshot(db, i) for i in sorted(ids)]
            content = {"batch":batch, "items":entries}
            owner = self.consume(db, token, "LOT", epoch, content)
            db.execute("""INSERT INTO batch VALUES(?,?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))""",
                       (batch,epoch,owner,canonical(content)))
            for entry in entries:
                db.execute("INSERT INTO approval VALUES(?,?,?,?,1)",
                           (entry["id"],batch,epoch,canonical(entry)))
                if after_item:
                    after_item(entry["id"])
            self.running(db)
            self.log(db, owner, epoch, "LOT", detail=batch)

    def allowed_item(self, db, item_id, batch, epoch):
        current = self.snapshot(db, item_id)
        row = db.execute("SELECT snapshot FROM approval WHERE item=? AND batch=? AND epoch=? AND active=1",
                         (item_id,batch,epoch)).fetchone()
        if row is None or canonical(current) != row["snapshot"]:
            raise Blocked("Approval missing or stale")
        return current

    def check_validation_source(self,db,item):
        pass  # Standalone catalogue fixtures have no production ledger.

    def enqueue(self, kind, item_id, batch=None):
        if kind not in KINDS:
            raise ValueError("Unknown operation")
        with self.tx() as db:
            epoch = self.running(db)
            if kind=="validation":
                self.check_validation_source(db,item_id)
            if kind in ("scheduling","publication"):
                self.allowed_item(db,item_id,batch,epoch)
            return db.execute("INSERT INTO job(item,kind,batch,epoch,state) VALUES(?,?,?,?,'queued')",
                              (item_id,kind,batch,epoch)).lastrowid

    def start_work(self, job):
        with self.tx() as db:
            epoch = self.running(db)
            changed = db.execute("""UPDATE job SET state='working' WHERE id=? AND epoch=?
                                 AND state='queued' AND kind!='publication'""", (job,epoch))
            if not changed.rowcount:
                raise Blocked("Job unavailable")

    def checkpoint(self, job):
        with self.tx() as db:
            state, epoch = self.state(db)
            row = db.execute("SELECT state,epoch FROM job WHERE id=?", (job,)).fetchone()
            if row and row["state"] == "cancel_requested":
                db.execute("UPDATE job SET state='interrupted' WHERE id=?", (job,))
                self.log(db, "worker-fixture", epoch, "INTERRUPTED", job)
                return False
            return bool(row and row["state"]=="working" and row["epoch"]==epoch
                        and state=="RUN" and not self.latched.is_set())

    def finish_work(self, job):
        with self.tx() as db:
            epoch = self.running(db)
            changed = db.execute("""UPDATE job SET state='complete' WHERE id=? AND epoch=?
                                 AND state='working' AND kind!='publication'""", (job,epoch))
            if not changed.rowcount:
                raise Blocked("Job cannot commit")
            self.log(db,"worker-fixture",epoch,"FINISHED",job)

    def withdraw(self, batch, item_id=None):
        with self.tx() as db:
            _, epoch = self.state(db)
            db.execute("UPDATE approval SET active=0 WHERE batch=? AND (? IS NULL OR item=?)",
                       (batch,item_id,item_id))
            db.execute("""UPDATE job SET state='cancelled' WHERE batch=? AND (? IS NULL OR item=?)
                          AND state='queued'""", (batch,item_id,item_id))
            self.log(db, "owner-fixture", epoch, "WITHDRAW", detail=json.dumps([batch,item_id]))

    def dispatch(self, job, fake_wire, *, before_call=None, before_receipt=None):
        # Only a bounded, nonblocking initiation belongs inside the serial section.
        try:
            with self.serial:
                with self.tx() as db:
                    epoch = self.running(db)
                    row = db.execute("SELECT * FROM job WHERE id=?", (job,)).fetchone()
                    if not row or row["kind"]!="publication" or row["state"]!="queued" or row["epoch"]!=epoch:
                        raise Blocked("Job unavailable")
                    entry = self.allowed_item(db, row["item"], row["batch"], epoch)
                    settings = entry["settings"]
                    destination = canonical([settings["platform"],settings["channel"]]).decode()
                    found = db.execute("INSERT OR IGNORE INTO attempt VALUES(?,?,?,'sending',NULL)",
                                       (job,row["item"],destination))
                    if not found.rowcount:
                        raise Blocked("Duplicate or unresolved attempt")
                    db.execute("UPDATE job SET state='sending' WHERE id=?", (job,))
                    self.log(db, "dispatcher-fixture", epoch, "INTENT", job)
                if before_call:
                    before_call()
                # Intent is already durable. Check both state and exact authorization at the boundary.
                with self.connection() as db:
                    if self.running(db) != epoch:
                        raise Blocked("Epoch changed")
                    self.allowed_item(db, row["item"], row["batch"], epoch)
                if self.latched.is_set():
                    raise Blocked("Priority STOP pending")
                fake_wire.start(job)
            # Events/acks may arrive after STOP. Never block STOP on remote acknowledgement.
            if before_receipt:
                before_receipt()
            self.receipt(job, "fixture-"+str(job))
        except Blocked as denied:
            # The failed admission transaction rolled back. Keep a separate refusal record
            # if the audit store is available. Reporting failure cannot open the gate.
            with self.tx() as db:
                _, epoch = self.state(db)
                self.log(db,"dispatcher-fixture",epoch,"REFUSED",job,str(denied))
            raise
        except sqlite3.Error as error:
            self.latched.set()
            raise Blocked("Cannot verify control") from error

    def receipt(self, job, receipt):
        with self.tx() as db:
            _, epoch = self.state(db)
            row = db.execute("SELECT state FROM attempt WHERE job=?", (job,)).fetchone()
            if not row or row["state"] not in ("sending","unknown"):
                raise Blocked("No unresolved attempt")
            db.execute("UPDATE attempt SET state='sent',receipt=? WHERE job=?", (receipt,job))
            db.execute("UPDATE job SET state='sent' WHERE id=?", (job,))
            self.log(db,"receipt-fixture",epoch,"RECEIPT",job,receipt)
