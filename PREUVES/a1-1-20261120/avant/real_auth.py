"""Autorisation sécurisée B2 (phase A1). C'est le MOTEUR qui vérifie ; l'interface n'est jamais une preuve d'identité.

- Un PIN par ACTION d'autorisation ; aucune session.
- Une autorisation = un jeton aléatoire (seule son empreinte SHA-256 est en base), lié à : tentative, cycle, manifeste,
  époque STOP, instance du contrôleur, empreinte des réglages, lot fermé (taille fixée, LIMITÉE À 1 en A1).
- Validité courte mesurée sur l'horloge MONOTONE du processus (une avance de l'horloge Windows ne prolonge rien).
- Consommée une seule fois, dans la transaction d'admission (avec cadence, RAM, STOP, exclusivité).
- STOP GLOBAL, fermeture ou redémarrage du contrôleur, blocage du PIN : toute autorisation non consommée est annulée.
- 3 PIN faux consécutifs : blocage persistant ; réarmement uniquement via configure_pin.py (Billel), après un délai.
"""
import hashlib
import re
import secrets
import uuid

from stop_lab import Blocked
import owner_pin

GRANT_TTL_SECONDS = 120          # horloge monotone du processus
LOCK_AFTER = 3                   # PIN faux consécutifs avant blocage
LOCK_DELAY_SECONDS = 900         # délai minimum avant réarmement par l'outil local
A1_MAX_BATCH = 1                 # lots préparés mais limités à 1 vidéo en A1
DIAGNOSTIC_MANIFEST = "diagnostic-h264-control-only"

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS pin_guard(id INTEGER PRIMARY KEY CHECK(id=1),
        consecutive INTEGER NOT NULL, locked INTEGER NOT NULL CHECK(locked IN (0,1)), locked_at INTEGER)""",
    "INSERT OR IGNORE INTO pin_guard VALUES(1,0,0,NULL)",
    f"""CREATE TABLE IF NOT EXISTS grant_batch(id TEXT PRIMARY KEY,
        size INTEGER NOT NULL CHECK(size BETWEEN 1 AND {A1_MAX_BATCH}),
        closed INTEGER NOT NULL CHECK(closed IN (0,1)), created INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS grant_job(batch TEXT NOT NULL REFERENCES grant_batch, job_index INTEGER NOT NULL,
        attempt TEXT NOT NULL UNIQUE, PRIMARY KEY(batch,job_index))""",
    """CREATE TRIGGER IF NOT EXISTS grant_job_closed_batch BEFORE INSERT ON grant_job
        WHEN (SELECT closed FROM grant_batch WHERE id=NEW.batch)<>0
          OR (SELECT COUNT(*) FROM grant_job WHERE batch=NEW.batch)>=(SELECT size FROM grant_batch WHERE id=NEW.batch)
          OR NEW.job_index NOT BETWEEN 1 AND (SELECT size FROM grant_batch WHERE id=NEW.batch)
        BEGIN SELECT RAISE(ABORT,'batch closed or full'); END""",
    """CREATE TABLE IF NOT EXISTS render_grant(token_hash TEXT PRIMARY KEY,
        purpose TEXT NOT NULL CHECK(purpose IN ('render','diagnostic')), batch TEXT NOT NULL REFERENCES grant_batch,
        job_index INTEGER NOT NULL, attempt TEXT NOT NULL, cycle INTEGER, manifest TEXT NOT NULL,
        settings_sha TEXT NOT NULL, epoch INTEGER NOT NULL, instance TEXT NOT NULL, expires_mono REAL NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('ISSUED','CONSUMED','CANCELLED')))""",
]

def initialize(db):
    for sql in SCHEMA:
        db.execute(sql)

def _sha(data):
    return hashlib.sha256(data).hexdigest()

def ref(token_hash):
    """Référence courte pour les journaux : jamais le jeton, jamais son empreinte complète."""
    return token_hash[:12]

def settings_sha(engine):
    return _sha(b"".join(_sha(p.read_bytes()).encode() for p in (engine.policy_path, engine.settings)))

def cancel_all(db, reason):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='render_grant'").fetchone():
        n = db.execute("UPDATE render_grant SET state='CANCELLED' WHERE state='ISSUED'").rowcount
        return n
    return 0

def _guard(db):
    return db.execute("SELECT consecutive,locked,locked_at FROM pin_guard WHERE id=1").fetchone()

def issue(engine, pin, *, purpose, cid=None, manifest=None):
    """Vérifie le PIN (scrypt) et délivre UNE autorisation. Retourne (jeton, tentative). Le PIN n'est jamais stocké."""
    if purpose not in ("render", "diagnostic"):
        raise ValueError("purpose")
    record = owner_pin.load(engine.pin_store)
    if record is None:
        raise Blocked("owner PIN not configured")
    with engine.safety_tx() as db:
        engine.permit(db)
        if _guard(db)["locked"]:
            raise Blocked("owner PIN locked")
    ok = owner_pin.verify(record, pin)
    pin = None
    if not ok:
        with engine.safety_tx() as db:
            g = _guard(db)
            n = g["consecutive"] + 1
            locking = n >= LOCK_AFTER
            if locking:
                db.execute("UPDATE pin_guard SET consecutive=?,locked=1,locked_at=? WHERE id=1", (n, engine.now(db)))
                cancel_all(db, "PIN locked")
            else:
                db.execute("UPDATE pin_guard SET consecutive=? WHERE id=1", (n,))
            epoch = engine.gate.state(db)[1]
            engine.gate.log(db, "owner-pin", epoch, "PIN_LOCKED" if locking else "PIN_REFUSED",
                            detail=f"consecutive={n}")
        raise Blocked("owner PIN locked" if locking else "owner PIN invalid")
    with engine.safety_tx() as db:
        epoch = engine.permit(db)
        if _guard(db)["locked"]:
            raise Blocked("owner PIN locked")
        db.execute("UPDATE pin_guard SET consecutive=0 WHERE id=1")
        if purpose == "render":
            engine._window(db, cid)                     # cycle ouvert, même époque, fenêtre valide
        else:
            cid, manifest = None, DIAGNOSTIC_MANIFEST
        if not isinstance(manifest, str) or not manifest:
            raise Blocked("manifest required")
        attempt, batch, token = uuid.uuid4().hex, uuid.uuid4().hex, secrets.token_hex(32)
        th = _sha(token.encode())
        db.execute("INSERT INTO grant_batch(id,size,closed,created) VALUES(?,?,0,?)", (batch, A1_MAX_BATCH, engine.now(db)))
        db.execute("INSERT INTO grant_job(batch,job_index,attempt) VALUES(?,1,?)", (batch, attempt))
        db.execute("UPDATE grant_batch SET closed=1 WHERE id=?", (batch,))
        db.execute("""INSERT INTO render_grant(token_hash,purpose,batch,job_index,attempt,cycle,manifest,settings_sha,
                      epoch,instance,expires_mono,state) VALUES(?,?,?,1,?,?,?,?,?,?,?,'ISSUED')""",
                   (th, purpose, batch, attempt, cid, manifest, settings_sha(engine), epoch, engine.instance,
                    engine.tick() + GRANT_TTL_SECONDS))
        engine.gate.log(db, "owner-pin", epoch, "GRANT_ISSUED", detail=f"ref={ref(th)} purpose={purpose} attempt={attempt}")
    return token, attempt

# Chaque contrôle est nommé et indépendant (tests par mutation). Tous échouent en sécurité si la ligne est absente.
def _row(c): return c["row"] is not None
CHECKS = [
    ("exists",        lambda c: _row(c)),
    ("state",         lambda c: _row(c) and c["row"]["state"] == "ISSUED"),
    ("purpose",       lambda c: _row(c) and c["row"]["purpose"] == c["purpose"]),
    ("instance",      lambda c: _row(c) and c["row"]["instance"] == c["engine"].instance),
    ("fresh",         lambda c: _row(c) and c["engine"].tick() < c["row"]["expires_mono"]),
    ("attempt",       lambda c: _row(c) and c["row"]["attempt"] == c["binding"].get("attempt")),
    ("cycle",         lambda c: _row(c) and c["row"]["cycle"] == c["binding"].get("cycle")),
    ("manifest",      lambda c: _row(c) and c["row"]["manifest"] == c["binding"].get("manifest")),
    ("settings",      lambda c: _row(c) and c["row"]["settings_sha"] == settings_sha(c["engine"])),
    ("epoch",         lambda c: _row(c) and c["row"]["epoch"] == c["epoch"]),
    ("batch",         lambda c: _row(c) and c["row"]["size"] == A1_MAX_BATCH and c["row"]["closed"] == 1
                                and c["row"]["job_attempt"] == c["row"]["attempt"]),
    ("pin_not_locked", lambda c: _guard(c["db"])["locked"] == 0),
]

def _mark_consumed(db, th):
    return db.execute("UPDATE render_grant SET state='CONSUMED' WHERE token_hash=? AND state='ISSUED'", (th,)).rowcount

def consume(engine, db, token, binding, *, purpose, epoch):
    """À appeler DANS la transaction d'admission. Toute exception annule la transaction : rien n'est consommé."""
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token) or not isinstance(binding, dict):
        raise Blocked("authorization absent or malformed")
    th = _sha(token.encode())
    row = db.execute("""SELECT g.*, b.size, b.closed, j.attempt AS job_attempt FROM render_grant g
                        LEFT JOIN grant_batch b ON b.id=g.batch
                        LEFT JOIN grant_job j ON j.batch=g.batch AND j.job_index=g.job_index
                        WHERE g.token_hash=?""", (th,)).fetchone()
    ctx = dict(row=row, binding=binding, purpose=purpose, epoch=epoch, engine=engine, db=db)
    for name, check in CHECKS:
        if not check(ctx):
            raise Blocked("authorization refused: " + name)
    if _mark_consumed(db, th) != 1:
        raise Blocked("authorization already used")
    engine.gate.log(db, "owner-pin", epoch, "GRANT_CONSUMED", detail=f"ref={ref(th)} purpose={purpose}")
    return "owner-pin"

def reset_lock(engine, pin):
    """Réarmement contrôlé : uniquement depuis configure_pin.py (Billel), contrôleur fermé, après le délai, avec le PIN."""
    record = owner_pin.load(engine.pin_store)
    if record is None:
        raise Blocked("owner PIN not configured")
    with engine.safety_tx() as db:
        g = _guard(db)
        if not g["locked"]:
            raise Blocked("PIN not locked")
        if engine.now(db) - (g["locked_at"] or 0) < LOCK_DELAY_SECONDS:
            raise Blocked("PIN lock delay not elapsed")
    ok = owner_pin.verify(record, pin)
    pin = None
    if not ok:
        raise Blocked("owner PIN invalid")
    with engine.safety_tx() as db:
        db.execute("UPDATE pin_guard SET consecutive=0,locked=0,locked_at=NULL WHERE id=1")
        engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_UNLOCKED")
