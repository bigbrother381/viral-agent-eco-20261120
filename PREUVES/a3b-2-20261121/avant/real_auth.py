"""Autorisation sécurisée B2 (phases A1 et A1.1). C'est le MOTEUR qui vérifie ; l'interface n'est jamais une preuve d'identité.

A1  : un PIN par action ; jeton aléatoire (seule l'empreinte en base) lié à tentative, cycle, manifeste, époque,
      instance, réglages, lot fermé de taille 1 ; validité courte sur horloge MONOTONE ; consommé une fois dans la
      transaction d'admission ; annulé par STOP, fermeture, redémarrage ou blocage.
A1.1 H1 : registre du fichier du PIN en base (empreinte + « un PIN a existé ») ; contrôle nommé « pin_store ».
      Fichier supprimé, absent ou modifié hors « replace » -> refus de toute autorisation et de tout réarmement,
      incident journalisé, aucune recréation automatique. « set » refusé si un PIN a déjà existé.
A1.1 M1 : vérification EXCLUSIVE (un seul scrypt à la fois) ; essai RÉSERVÉ dans une transaction BEGIN IMMEDIATE
      (lecture, contrôle du blocage, incrément) AVANT tout scrypt ; 3 essais comptés ou blocage -> refus sans scrypt.
      Un PIN correct ne débloque jamais : seul reset_lock (outil local, contrôleur fermé, après le délai) le peut.
A1.1 M2 : le réarmement après STOP exige une autorisation « arm » délivrée sur PIN.
A1.2b : contrôle nommé « anchors » (ancres B et C, génération et séquence) à la vérification du PIN, à la
      délivrance et à la consommation ; « set » génère le code de secours et refuse toute installation existante
      dans les ancres (R3) ; replace et reset-lock font monter la séquence ; toute action annule une demande de
      reprise ouverte. Voir anchors.py et recovery.py.
Limite : un programme capable de modifier la base peut aussi effacer ou remplacer l'empreinte enregistrée ;
la protection rend un remplacement visible et plus difficile, pas impossible.
"""
import datetime
import hashlib
import re
import secrets
import threading
import uuid

from stop_lab import Blocked
import anchors
import owner_pin
import recovery_code

GRANT_TTL_SECONDS = 120          # horloge monotone du processus
LOCK_AFTER = 3                   # essais comptés avant blocage
LOCK_DELAY_SECONDS = 900         # délai minimum avant réarmement du PIN par l'outil local
A1_MAX_BATCH = 1                 # lots préparés mais limités à 1 vidéo en A1
DIAGNOSTIC_MANIFEST = "diagnostic-h264-control-only"
ARM_MANIFEST = "rearm-after-stop"
_VERIFY_LOCK = threading.Lock()  # M1 : une seule vérification scrypt à la fois dans le contrôleur
NEVER_UNLOCK_BY_CORRECT_PIN = True   # M1 d : un PIN bloqué ne se débloque jamais par une tentative correcte
RESET_FAILURE_RESTARTS_DELAY = True  # un réarmement du PIN refusé relance le délai

def _exclusive():
    return _VERIFY_LOCK

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS pin_guard(id INTEGER PRIMARY KEY CHECK(id=1),
        consecutive INTEGER NOT NULL, locked INTEGER NOT NULL CHECK(locked IN (0,1)), locked_at INTEGER)""",
    "INSERT OR IGNORE INTO pin_guard VALUES(1,0,0,NULL)",
    """CREATE TABLE IF NOT EXISTS pin_registry(id INTEGER PRIMARY KEY CHECK(id=1),
        existed INTEGER NOT NULL CHECK(existed IN (0,1)), store_sha TEXT, configured_at INTEGER)""",
    "INSERT OR IGNORE INTO pin_registry VALUES(1,0,NULL,NULL)",
    """CREATE TABLE IF NOT EXISTS settings_watch(id INTEGER PRIMARY KEY CHECK(id=1),
        real_render_enabled INTEGER NOT NULL, since INTEGER NOT NULL)""",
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
        purpose TEXT NOT NULL CHECK(purpose IN ('render','diagnostic','arm')), batch TEXT NOT NULL REFERENCES grant_batch,
        job_index INTEGER NOT NULL, attempt TEXT NOT NULL, cycle INTEGER, manifest TEXT NOT NULL,
        settings_sha TEXT NOT NULL, epoch INTEGER NOT NULL, instance TEXT NOT NULL, expires_mono REAL NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('ISSUED','CONSUMED','CANCELLED')))""",
]

def initialize(db):
    for sql in SCHEMA:
        db.execute(sql)
    anchors.initialize(db)

def _sha(data):
    return hashlib.sha256(data).hexdigest()

def ref(token_hash):
    """Référence courte pour les journaux : jamais le jeton, jamais son empreinte complète."""
    return token_hash[:12]

def settings_sha(engine):
    return _sha(b"".join(_sha(p.read_bytes()).encode() for p in (engine.policy_path, engine.settings)))

def cancel_all(db, reason):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='render_grant'").fetchone():
        return db.execute("UPDATE render_grant SET state='CANCELLED' WHERE state='ISSUED'").rowcount
    return 0

def _guard(db):
    return db.execute("SELECT consecutive,locked,locked_at FROM pin_guard WHERE id=1").fetchone()

# --- H1 : registre du fichier du PIN ------------------------------------------------------------------------
def pin_store_status(engine, db):
    """None si conforme ; sinon « not configured », « unregistered », « absent » ou « modified »."""
    reg = db.execute("SELECT existed,store_sha FROM pin_registry WHERE id=1").fetchone()
    path = engine.pin_store
    present = path.exists()
    if not reg["existed"]:
        return "unregistered" if present else "not configured"
    if not present:
        return "absent"
    if _sha(path.read_bytes()) != reg["store_sha"]:
        return "modified"
    return None

def _log(engine, action, detail=""):
    try:
        with engine.gate.tx() as db:
            engine.gate.log(db, "owner-pin", engine.gate.state(db)[1], action, detail=detail)
    except Blocked:
        pass

def require_pin_store(engine):
    """Refus de TOUTE autorisation et de TOUT réarmement si le fichier du PIN n'est pas celui enregistré."""
    with engine.gate.connection() as db:
        status = pin_store_status(engine, db)
    if status == "not configured":
        raise Blocked("owner PIN not configured")
    if status:
        _log(engine, "PIN_STORE_INCIDENT", detail=status)       # journalisé, aucune recréation automatique
        raise Blocked("owner PIN store " + status)

# --- M1 : vérification exclusive, essai réservé atomiquement avant tout scrypt ------------------------------
def _reserve_attempt(engine):
    with engine.safety_tx() as db:                              # BEGIN IMMEDIATE : lecture + contrôle + incrément
        g = _guard(db)
        if g["locked"] or g["consecutive"] >= LOCK_AFTER:
            raise Blocked("owner PIN locked")
        db.execute("UPDATE pin_guard SET consecutive=consecutive+1 WHERE id=1")

def verify_owner_pin(engine, pin, *, allow=()):
    """Vérifie le PIN : ancres conformes, registre conforme, essai réservé, un seul scrypt à la fois, blocage jamais
    levé ici. « allow » : seul l'acquittement de « C indisponible » (outil local) l'utilise."""
    anchors.require(engine, "verify", allow)
    require_pin_store(engine)
    record = owner_pin.load(engine.pin_store)
    with _exclusive():
        _reserve_attempt(engine)                                # refus immédiat sans scrypt si bloqué ou 3 comptés
        ok = owner_pin.verify(record, pin)
        pin = None
        locking = False
        with engine.safety_tx() as db:
            g = _guard(db)
            if ok:
                if not g["locked"]:
                    db.execute("UPDATE pin_guard SET consecutive=0 WHERE id=1")   # remise à zéro seulement si non bloqué
                elif not NEVER_UNLOCK_BY_CORRECT_PIN:
                    db.execute("UPDATE pin_guard SET consecutive=0,locked=0,locked_at=NULL WHERE id=1")
            else:
                locking = g["consecutive"] >= LOCK_AFTER and not g["locked"]
                if locking:
                    db.execute("UPDATE pin_guard SET locked=1,locked_at=? WHERE id=1", (engine.now(db),))
                    cancel_all(db, "PIN locked")
                engine.gate.log(db, "owner-pin", engine.gate.state(db)[1], "PIN_LOCKED" if locking else "PIN_REFUSED",
                                detail=f"consecutive={g['consecutive']}")
            locked_now = bool(_guard(db)["locked"])
    if not ok:
        raise Blocked("owner PIN locked" if locking or locked_now else "owner PIN invalid")
    if locked_now:
        raise Blocked("owner PIN locked")                       # un PIN correct ne débloque jamais

def issue(engine, pin, *, purpose, cid=None, manifest=None):
    """Vérifie le PIN et délivre UNE autorisation. Retourne (jeton, tentative). Le PIN n'est jamais stocké."""
    if purpose not in ("render", "diagnostic", "arm"):
        raise ValueError("purpose")
    anchors.require(engine, "issue")
    with engine.safety_tx() as db:                              # une action intermédiaire annule une demande de reprise
        anchors.cancel_request(engine, db, "issue " + purpose)
    with engine.safety_tx() as db:                              # état avant tout essai : rien n'est compté en STOP
        if purpose == "arm":
            if engine.gate.state(db)[0] != "STOP":
                raise Blocked("Le contrôleur est déjà réarmé.")
        else:
            engine.permit(db)
    verify_owner_pin(engine, pin)
    pin = None
    with engine.safety_tx() as db:
        if purpose == "arm":
            state, epoch = engine.gate.state(db)
            if state != "STOP":
                raise Blocked("Le contrôleur est déjà réarmé.")
            cid, manifest = None, ARM_MANIFEST
        else:
            epoch = engine.permit(db)
            if purpose == "render":
                engine._window(db, cid)                         # cycle ouvert, même époque, fenêtre valide
            else:
                cid, manifest = None, DIAGNOSTIC_MANIFEST
        if _guard(db)["locked"]:
            raise Blocked("owner PIN locked")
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
    ("pin_store",     lambda c: pin_store_status(c["engine"], c["db"]) is None),
    ("anchors",       lambda c: anchors.check_ok(c["engine"], c["db"])),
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

# --- Outil local (configure_pin.py) : configuration, remplacement, réarmement du PIN ------------------------
def _check_set_allowed(engine, declared=None):
    with engine.gate.connection() as db:
        existed = db.execute("SELECT existed FROM pin_registry WHERE id=1").fetchone()[0]
    if existed:
        raise Blocked("a PIN already existed: use replace with the old PIN")
    if engine.pin_store.exists():
        raise Blocked("unregistered PIN store present")
    anchors.set_allowed(engine, declared)       # A1.2b R3 : une ancre existante interdit « set »

def _security_state_for_change(engine):
    with engine.gate.connection() as db:
        J, _ = anchors.journal_state(db)
    if J is None:
        raise Blocked("no security state")
    return dict(J, sequence=J["sequence"] + 1)   # SÉQUENCE : +1 à chaque modification de sécurité

def configure_pin(engine, pin, ui=None, declared=None):
    """« set » : seulement si aucun PIN n'a JAMAIS existé dans ce journal, qu'aucun fichier n'est présent et
    qu'aucune ancre ne connaît d'installation (R3). Génère le code de secours (génération 1, ou génération du papier
    + 1 pour une réinstallation déclarée), affiché une fois et recopié AVANT toute écriture.
    A1.2c-1 : interface de remise du code OBLIGATOIRE (ui=None refusé avant toute écriture)."""
    anchors.require_ui(ui, "show_code", "info")
    if declared is not None:
        paper_install, paper_generation = declared
        if not (isinstance(paper_install, str) and len(paper_install) >= 8 and type(paper_generation) is int
                and paper_generation >= 1):
            raise Blocked("declared reinstall: paper installation id and generation required")
    _check_set_allowed(engine, declared)
    record = owner_pin.make_record(pin)                         # 10 chiffres minimum
    pin = None
    install = secrets.token_hex(16)
    generation = 1 if declared is None else declared[1] + 1
    code = recovery_code.generate()
    crec = recovery_code.make_record(code, generation)
    recovery_code.show_and_confirm(ui, code, generation, install)
    code = None
    st = dict(install=install, generation=generation, sequence=1, recovery=crec)
    def journal(db):
        anchors.cancel_request(engine, db, "set")
        owner_pin.save(engine.pin_store, record)                # écriture atomique, sans écrasement
        now = engine.now(db)
        db.execute("UPDATE pin_registry SET existed=1,store_sha=?,configured_at=? WHERE id=1",
                   (_sha(engine.pin_store.read_bytes()), now))
        engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_CONFIGURED")
        engine.gate.log(db, "owner-recovery", engine.gate.state(db)[1], "RECOVERY_CODE_REGENERATED",
                        detail=f"generation={generation}")
        if declared is not None:
            anchors._incident_in_db(engine, db, "DECLARED_REINSTALL",
                                    f"paper install {declared[0][:8]} generation {declared[1]}", False)
    anchors.apply_change(engine, st, journal, label="declared-reinstall" if declared else "set")

def replace_pin(engine, old_pin, new_pin):
    """« replace » : ancres et registre conformes, ANCIEN PIN vérifié (même compteur, même exclusivité)."""
    verify_owner_pin(engine, old_pin)
    old_pin = None
    record = owner_pin.make_record(new_pin)                     # 10 chiffres minimum
    new_pin = None
    st = _security_state_for_change(engine)
    def journal(db):
        anchors.cancel_request(engine, db, "replace")
        owner_pin.save(engine.pin_store, record, replace=True)
        db.execute("UPDATE pin_registry SET store_sha=?,configured_at=? WHERE id=1",
                   (_sha(engine.pin_store.read_bytes()), engine.now(db)))
        engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_REPLACED")
    anchors.apply_change(engine, st, journal, label="replace")
def reset_lock(engine, pin):
    """Réarmement contrôlé du PIN : outil local, contrôleur fermé, registre conforme, après le délai, avec le PIN.
    Un échec relance le délai. A1.2b : ancres conformes ; un succès fait monter la séquence."""
    anchors.require(engine, "reset-lock")
    with engine.safety_tx() as db:
        anchors.cancel_request(engine, db, "reset-lock")
    require_pin_store(engine)
    record = owner_pin.load(engine.pin_store)
    with engine.safety_tx() as db:
        g = _guard(db)
        if not g["locked"]:
            raise Blocked("PIN not locked")
        if engine.now(db) - (g["locked_at"] or 0) < LOCK_DELAY_SECONDS:
            raise Blocked("PIN lock delay not elapsed")
    with _exclusive():
        ok = owner_pin.verify(record, pin)
    pin = None
    if not ok:
        with engine.safety_tx() as db:
            if RESET_FAILURE_RESTARTS_DELAY:
                db.execute("UPDATE pin_guard SET locked_at=? WHERE id=1", (engine.now(db),))   # nouveau délai
            engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_UNLOCK_REFUSED")
        raise Blocked("owner PIN invalid")
    def journal(db):
        db.execute("UPDATE pin_guard SET consecutive=0,locked=0,locked_at=NULL WHERE id=1")
        engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_UNLOCKED")
    anchors.apply_change(engine, _security_state_for_change(engine), journal, label="reset-lock")

# --- H1 d : historique affiché (aucune valeur secrète) --------------------------------------------------------
def _date(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d/%m/%Y à %H:%M") if ts else "?"

def watch_settings(engine):
    """Journalise tout changement de real_render_enabled (lecture seule si inchangé)."""
    import eco_mode
    enabled = 1 if eco_mode.load_flags(engine.settings)["real_render_enabled"] else 0
    with engine.gate.connection() as db:
        row = db.execute("SELECT real_render_enabled,since FROM settings_watch WHERE id=1").fetchone()
    if row is not None and row["real_render_enabled"] == enabled:
        return enabled, row["since"]
    with engine.gate.tx() as db:
        now = engine.now(db)
        db.execute("INSERT OR REPLACE INTO settings_watch VALUES(1,?,?)", (enabled, now))
        engine.gate.log(db, "settings-watch", engine.gate.state(db)[1],
                        "REAL_RENDER_ENABLED" if enabled else ("REAL_RENDER_DISABLED" if row is not None else "REAL_RENDER_RECORDED"))
    return enabled, now

def security_summary(engine):
    """Texte affiché dans Pilotage-A1. Jamais le PIN, jamais une empreinte, jamais un jeton."""
    with engine.gate.connection() as db:
        status = pin_store_status(engine, db)
        reg = db.execute("SELECT configured_at FROM pin_registry WHERE id=1").fetchone()
        locked = _guard(db)["locked"]
    enabled, since = watch_settings(engine)
    if status in ("absent", "modified", "unregistered"):
        pin_txt = "INCIDENT : fichier du PIN " + {"absent": "supprimé ou absent", "modified": "modifié",
                                                   "unregistered": "non enregistré"}[status] + " — autorisations et réarmement refusés"
    elif status == "not configured":
        pin_txt = "Aucun PIN configuré"
    else:
        pin_txt = "PIN configuré le " + _date(reg["configured_at"]) + (" (BLOQUÉ)" if locked else "")
    render_txt = ("rendu réel ACTIVÉ le " if enabled else "rendu réel désactivé (constaté le ") + _date(since) + ("" if enabled else ")")
    anchor_txt, anchor_incident = anchor_summary(engine)
    return dict(text=pin_txt + " ; " + render_txt + " ; " + anchor_txt,
                incident=status in ("absent", "modified", "unregistered") or anchor_incident)

ANCHOR_TEXT = {
    "anchors not configured": "ancres non configurées",
    "journal reset": "journal réinitialisé alors qu'une installation existe",
    "rollback": "RETOUR EN ARRIÈRE détecté (non acquittable : reprise avec le code courant)",
    "divergence": "divergence entre le journal et les ancres",
    "C unavailable": "ancre C indisponible (acquittement par l'outil local avec la génération du papier)",
    "B missing": "ancre B absente",
    "anchors lost": "ancres B et C absentes",
    "mixed": "modification interrompue non résolue",
}

def anchor_summary(engine):
    """Ligne « Sécurité » (A1.2b) : génération du code de secours VALIDE, incidents, demande de reprise.
    Jamais de code, jamais d'empreinte."""
    with engine.gate.connection() as db:
        info = anchors.assess(engine, db)
        incidents = db.execute("SELECT COUNT(*) FROM anchor_incident WHERE treated=0").fetchone()[0]
        req = db.execute("SELECT COUNT(*) FROM recovery_request WHERE state='OPEN'").fetchone()[0]
        last = anchors.last_reconcile(db)
        rebuilt = db.execute("SELECT at FROM anchor_incident WHERE kind='JOURNAL_REBUILT' ORDER BY id DESC LIMIT 1").fetchone()
    s = info["status"]
    if s in anchors.BLOCKING:
        txt = "INCIDENT ancres : " + ANCHOR_TEXT[s] + " — tout est refusé"
    elif info["J"] is not None:
        txt = f"code de secours valide : génération {info['J']['generation']}"
        if s == "unanchored":
            txt += " (ancres non configurées)"
    else:
        txt = "aucune installation de sécurité"
    if req:
        txt += " ; DEMANDE DE REPRISE OUVERTE"
    if incidents:
        txt += f" ; {incidents} incident(s) de sécurité non traité(s)"
    if last:
        txt += " ; dernière modification interrompue : " + last.split(" : ", 1)[-1]
    if rebuilt:   # A1.2c-1 : incident majeur, persistant (jamais effacé de la ligne « Sécurité »)
        txt += " ; INCIDENT MAJEUR : journal reconstruit le " + _date(rebuilt["at"])
    return txt, s in anchors.BLOCKING or bool(req) or bool(rebuilt)
