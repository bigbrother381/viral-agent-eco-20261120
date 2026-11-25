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
    "INSERT OR IGNORE INTO pin_registry(id,existed,store_sha,configured_at) VALUES(1,0,NULL,NULL)",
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
    columns = {row[1] for row in db.execute("PRAGMA table_info(pin_registry)")}
    if "previous_store_sha" not in columns:
        db.execute("ALTER TABLE pin_registry ADD COLUMN previous_store_sha TEXT DEFAULT NULL")
    anchors.initialize(db)
    studio_install_isolated(db)                     # A3b-2 : déclencheurs contrôlés AVANT recréation ; C2/C3 : isolé

def _sha(data):
    return hashlib.sha256(data).hexdigest()

def ref(token_hash):
    """Référence courte pour les journaux : jamais le jeton, jamais son empreinte complète."""
    return token_hash[:12]

def settings_sha(engine):
    return _sha(b"".join(_sha(p.read_bytes()).encode() for p in (engine.policy_path, engine.settings)))

def cancel_all(db, reason):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='render_grant'").fetchone():
        return (db.execute("UPDATE render_grant SET state='CANCELLED' WHERE state='ISSUED'").rowcount
                + studio_cancel_grants(db))         # A3b-2 : jetons du studio annulés aussi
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
    def journal(db, stage_pin, previous_sha):
        anchors.cancel_request(engine, db, "set")
        sha = stage_pin(record)
        now = engine.now(db)
        db.execute("UPDATE pin_registry SET existed=1,store_sha=?,previous_store_sha=?,configured_at=? WHERE id=1",
                   (sha, previous_sha, now))
        engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_CONFIGURED")
        engine.gate.log(db, "owner-recovery", engine.gate.state(db)[1], "RECOVERY_CODE_REGENERATED",
                        detail=f"generation={generation}")
        if declared is not None:
            anchors._incident_in_db(engine, db, "DECLARED_REINSTALL",
                                    f"paper install {declared[0][:8]} generation {declared[1]}", False)
    anchors.apply_change(engine, st, journal, label="declared-reinstall" if declared else "set", pin_change=True)

def replace_pin(engine, old_pin, new_pin):
    """« replace » : ancres et registre conformes, ANCIEN PIN vérifié (même compteur, même exclusivité)."""
    verify_owner_pin(engine, old_pin)
    old_pin = None
    record = owner_pin.make_record(new_pin)                     # 10 chiffres minimum
    new_pin = None
    st = _security_state_for_change(engine)
    def journal(db, stage_pin, previous_sha):
        anchors.cancel_request(engine, db, "replace")
        sha = stage_pin(record, replace=True)
        db.execute("UPDATE pin_registry SET store_sha=?,previous_store_sha=?,configured_at=? WHERE id=1",
                   (sha, previous_sha, engine.now(db)))
        engine.gate.log(db, "owner-pin-tool", engine.gate.state(db)[1], "PIN_REPLACED")
    anchors.apply_change(engine, st, journal, label="replace", pin_change=True)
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
    studio_txt = studio_summary(engine)          # A3b-2-CORRECTIFS : défaut du studio visible au tableau de bord
    return dict(text=pin_txt + " ; " + render_txt + " ; " + anchor_txt + (" ; " + studio_txt if studio_txt else ""),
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


# =====================================================================================================================
# A3b-2 — STUDIO : approbation du KIT et autorisation des LOTS par PIN (aucun rendu, aucune publication automatique)
# - Jetons PIN à part (table studio_grant) : mêmes contrôles que render_grant (usage unique, 120 s, instance, époque,
#   réglages, PIN non bloqué, fichier du PIN, ancres). render_grant et ses purposes ne sont pas modifiés.
# - Tables kit_approval / lot_authorization / lot_episode protégées par déclencheurs ; aucune suppression.
# - Chaque approbation, autorisation, révocation et ajout au répertoire fait monter la SÉQUENCE de sécurité par
#   anchors.apply_change (B puis C en attente, journal en une transaction, confirmation B puis C).
# - Tout STOP révoque les lots (rest_state.interrupt_all) ; le lot est aussi lié à l'époque.
# - Les vérificateurs sont ceux de studio\formats.py (lecture seule), dont l'empreinte est fixée ci-dessous.
# Limite (identique aux ancres) : DÉTECTION, pas prévention, face à un programme du même compte Windows.
# =====================================================================================================================
import importlib.util as _ilu
import json as _json
import os as _os
from pathlib import Path as _Path
import sqlite3 as _sqlite3

STUDIO_PURPOSES = ("approve-kit", "authorize-lot")
STUDIO_FORMATS = _Path(__file__).resolve().parent / "studio" / "formats.py"
STUDIO_FORMATS_SHA = "810df37466205646275d1e9ee9287993e8c31f4e415d1d4d30d94b1a274d17b9"
REPERTOIRE_NAME = "repertoire_scenarios.jsonl"
PLATEFORMES = ("youtube_shorts", "facebook_reels")
EMPTY_SHA = hashlib.sha256(b"").hexdigest()
LOT_MAX, LOT_MAX_SECONDS = 40, 12 * 3600

STUDIO_TABLES = [
    """CREATE TABLE IF NOT EXISTS studio_grant(token_hash TEXT PRIMARY KEY,
        purpose TEXT NOT NULL CHECK(purpose IN ('approve-kit','authorize-lot')), subject TEXT NOT NULL,
        binding TEXT NOT NULL, settings_sha TEXT NOT NULL, epoch INTEGER NOT NULL, instance TEXT NOT NULL,
        expires_mono REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('ISSUED','CONSUMED','CANCELLED')))""",
    """CREATE TABLE IF NOT EXISTS kit_approval(kit_sha TEXT PRIMARY KEY, grant_hash TEXT NOT NULL UNIQUE,
        sequence INTEGER NOT NULL UNIQUE, epoch INTEGER NOT NULL, at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS lot_authorization(lot_sha TEXT PRIMARY KEY, kit_sha TEXT NOT NULL,
        grant_hash TEXT NOT NULL UNIQUE, sequence INTEGER NOT NULL UNIQUE, epoch INTEGER NOT NULL,
        cree INTEGER NOT NULL, expire INTEGER NOT NULL, max_videos INTEGER NOT NULL CHECK(max_videos BETWEEN 1 AND 40),
        restant INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)),
        revoke_anchored INTEGER NOT NULL DEFAULT 1 CHECK(revoke_anchored IN (0,1)),
        CHECK(expire > cree AND expire - cree <= 43200), CHECK(restant BETWEEN 0 AND max_videos))""",
    """CREATE TABLE IF NOT EXISTS lot_episode(lot_sha TEXT NOT NULL, episode_sha TEXT NOT NULL,
        scenario_id TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0 CHECK(consumed IN (0,1)),
        PRIMARY KEY(lot_sha, episode_sha))""",
    """CREATE TABLE IF NOT EXISTS repertoire_state(id INTEGER PRIMARY KEY CHECK(id=1), sha TEXT NOT NULL,
        length INTEGER NOT NULL, sequence INTEGER NOT NULL)""",
    f"INSERT OR IGNORE INTO repertoire_state VALUES(1,'{EMPTY_SHA}',0,0)",
    """CREATE TABLE IF NOT EXISTS repertoire_log(id INTEGER PRIMARY KEY, old_sha TEXT NOT NULL, old_length INTEGER NOT NULL,
        new_sha TEXT NOT NULL, new_length INTEGER NOT NULL, label TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('PENDING','CONFIRMED','CANCELLED')))""",
    """CREATE TABLE IF NOT EXISTS publication(episode_sha TEXT NOT NULL,
        plateforme TEXT NOT NULL CHECK(plateforme IN ('youtube_shorts','facebook_reels')),
        etat TEXT NOT NULL CHECK(etat IN ('publie')), confirme_le INTEGER NOT NULL, PRIMARY KEY(episode_sha, plateforme))""",
    """CREATE TABLE IF NOT EXISTS studio_fault(id INTEGER PRIMARY KEY, at TEXT NOT NULL, reason TEXT NOT NULL)""",
]
_IMMUTABLE = "BEGIN SELECT RAISE(ABORT,'studio: immutable row'); END"
STUDIO_TRIGGERS = {
    "studio_kit_insert": """CREATE TRIGGER studio_kit_insert BEFORE INSERT ON kit_approval
        WHEN NOT EXISTS(SELECT 1 FROM studio_grant g WHERE g.token_hash=NEW.grant_hash AND g.purpose='approve-kit'
                        AND g.subject=NEW.kit_sha AND g.state='CONSUMED')
        BEGIN SELECT RAISE(ABORT,'studio: kit approval requires a consumed PIN grant'); END""",
    "studio_kit_update": f"CREATE TRIGGER studio_kit_update BEFORE UPDATE ON kit_approval {_IMMUTABLE}",
    "studio_kit_delete": f"CREATE TRIGGER studio_kit_delete BEFORE DELETE ON kit_approval {_IMMUTABLE}",
    "studio_lot_insert": """CREATE TRIGGER studio_lot_insert BEFORE INSERT ON lot_authorization
        WHEN NOT EXISTS(SELECT 1 FROM studio_grant g WHERE g.token_hash=NEW.grant_hash AND g.purpose='authorize-lot'
                        AND g.subject=NEW.lot_sha AND g.state='CONSUMED')
          OR NOT EXISTS(SELECT 1 FROM kit_approval k WHERE k.kit_sha=NEW.kit_sha)
          OR NEW.revoked<>0 OR NEW.revoke_anchored<>1 OR NEW.restant<>NEW.max_videos
        BEGIN SELECT RAISE(ABORT,'studio: lot authorization requires a consumed PIN grant and an approved kit'); END""",
    "studio_lot_update": """CREATE TRIGGER studio_lot_update BEFORE UPDATE ON lot_authorization
        WHEN NEW.lot_sha<>OLD.lot_sha OR NEW.kit_sha<>OLD.kit_sha OR NEW.grant_hash<>OLD.grant_hash
          OR NEW.sequence<>OLD.sequence OR NEW.epoch<>OLD.epoch OR NEW.cree<>OLD.cree OR NEW.expire<>OLD.expire
          OR NEW.max_videos<>OLD.max_videos OR NEW.revoked<OLD.revoked OR NEW.restant>OLD.restant
          OR NEW.restant<OLD.restant-1 OR (NEW.restant<OLD.restant AND OLD.revoked<>0)
          OR (NEW.revoke_anchored<OLD.revoke_anchored AND NOT (OLD.revoked=0 AND NEW.revoked=1))
          OR (NEW.revoke_anchored>OLD.revoke_anchored AND NEW.revoked=0)
        BEGIN SELECT RAISE(ABORT,'studio: forbidden lot change'); END""",
    "studio_lot_delete": f"CREATE TRIGGER studio_lot_delete BEFORE DELETE ON lot_authorization {_IMMUTABLE}",
    "studio_episode_insert": """CREATE TRIGGER studio_episode_insert BEFORE INSERT ON lot_episode
        WHEN NEW.consumed<>0
          OR NOT EXISTS(SELECT 1 FROM lot_authorization l WHERE l.lot_sha=NEW.lot_sha AND l.revoked=0 AND l.restant=l.max_videos)
          OR (SELECT COUNT(*) FROM lot_episode e WHERE e.lot_sha=NEW.lot_sha)
             >= (SELECT max_videos FROM lot_authorization l WHERE l.lot_sha=NEW.lot_sha)
        BEGIN SELECT RAISE(ABORT,'studio: lot episode outside an authorization'); END""",
    "studio_episode_update": """CREATE TRIGGER studio_episode_update BEFORE UPDATE ON lot_episode
        WHEN NOT (OLD.consumed=0 AND NEW.consumed=1 AND NEW.lot_sha=OLD.lot_sha AND NEW.episode_sha=OLD.episode_sha
                  AND NEW.scenario_id=OLD.scenario_id)
          OR EXISTS(SELECT 1 FROM lot_authorization l WHERE l.lot_sha=OLD.lot_sha AND (l.revoked<>0 OR l.restant<1))
        BEGIN SELECT RAISE(ABORT,'studio: forbidden lot episode change'); END""",
    "studio_episode_delete": f"CREATE TRIGGER studio_episode_delete BEFORE DELETE ON lot_episode {_IMMUTABLE}",
    "studio_publication_insert": """CREATE TRIGGER studio_publication_insert BEFORE INSERT ON publication
        WHEN NOT EXISTS(SELECT 1 FROM lot_episode e WHERE e.episode_sha=NEW.episode_sha AND e.consumed=1)
        BEGIN SELECT RAISE(ABORT,'studio: publication requires a produced episode'); END""",
    "studio_publication_update": f"CREATE TRIGGER studio_publication_update BEFORE UPDATE ON publication {_IMMUTABLE}",
    "studio_publication_delete": f"CREATE TRIGGER studio_publication_delete BEFORE DELETE ON publication {_IMMUTABLE}",
    "studio_repertoire_update": """CREATE TRIGGER studio_repertoire_update BEFORE UPDATE ON repertoire_state
        WHEN NEW.sequence<=OLD.sequence OR NEW.length<=OLD.length
        BEGIN SELECT RAISE(ABORT,'studio: repertoire state only grows'); END""",
    "studio_repertoire_log_delete": f"CREATE TRIGGER studio_repertoire_log_delete BEFORE DELETE ON repertoire_log {_IMMUTABLE}",
    "studio_fault_update": f"CREATE TRIGGER studio_fault_update BEFORE UPDATE ON studio_fault {_IMMUTABLE}",
    "studio_fault_delete": f"CREATE TRIGGER studio_fault_delete BEFORE DELETE ON studio_fault {_IMMUTABLE}",
}

def _expected_trigger_sql():
    """Texte exact tel que SQLite le conserve (calculé dans une base en mémoire, jamais supposé)."""
    mem = _sqlite3.connect(":memory:")
    try:
        for sql in STUDIO_TABLES: mem.execute(sql)
        for sql in STUDIO_TRIGGERS.values(): mem.execute(sql)
        return dict(mem.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'").fetchall())
    finally:
        mem.close()

def _trigger_problems(db):
    expected = _expected_trigger_sql()
    found = dict(db.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'studio_%'").fetchall())
    return [f"déclencheur {n} {'absent' if n not in found else 'modifié'}" for n in sorted(expected)
            if found.get(n) != expected[n]] + [f"déclencheur inconnu {n}" for n in sorted(set(found) - set(expected))]

def _record_fault(db, reason):
    db.execute("INSERT INTO studio_fault(at, reason) VALUES(strftime('%Y-%m-%dT%H:%M:%SZ','now'), ?)", (reason,))
    db.execute("""INSERT INTO event(utc,actor,epoch,action,job,detail)
                  VALUES(strftime('%Y-%m-%dT%H:%M:%fZ','now'),'studio',(SELECT epoch FROM control WHERE id=1),
                  'STUDIO_FAULT',NULL,?)""", (reason,))

def studio_install(db):
    """Appelé par initialize() : CONTRÔLE les déclencheurs existants AVANT de recréer ceux qui manquent.
    Un déclencheur supprimé ou modifié laisse une trace permanente (studio_fault) : le studio reste bloqué."""
    existed = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kit_approval'").fetchone()
    problems = _trigger_problems(db) if existed else []
    for sql in STUDIO_TABLES:
        db.execute(sql)
    expected = _expected_trigger_sql()
    for name, sql in STUDIO_TRIGGERS.items():
        current = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if current is not None and current[0] != expected[name]:
            db.execute(f"DROP TRIGGER {name}")
            current = None
        if current is None:
            db.execute(sql)
    for p in problems:
        _record_fault(db, p)

def studio_cancel_grants(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_grant'").fetchone():
        return db.execute("UPDATE studio_grant SET state='CANCELLED' WHERE state='ISSUED'").rowcount
    return 0

def revoke_lots(db, reason):
    """Appelé par rest_state.interrupt_all (tout STOP, incident, démarrage) : aucun rendu suivant sur ces lots."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lot_authorization'").fetchone():
        return 0
    lots = [r[0] for r in db.execute("SELECT lot_sha FROM lot_authorization WHERE revoked=0")]
    if lots:
        db.execute("UPDATE lot_authorization SET revoked=1, revoke_anchored=0 WHERE revoked=0")
        db.execute("""INSERT INTO event(utc,actor,epoch,action,job,detail)
                      VALUES(strftime('%Y-%m-%dT%H:%M:%fZ','now'),'studio',(SELECT epoch FROM control WHERE id=1),
                      'LOT_REVOKED',NULL,?)""", (f"lots={','.join(sorted(lots))} raison={reason}",))
    return len(lots)

# --- vérificateurs du studio (lecture seule, empreinte fixée) -------------------------------------------------------
def studio_formats():
    raw = STUDIO_FORMATS.read_bytes()
    if _sha(raw) != STUDIO_FORMATS_SHA:
        raise Blocked("studio: formats.py differs from the approved version")
    spec = _ilu.spec_from_loader("studio_formats_a3b2", loader=None)
    mod = _ilu.module_from_spec(spec)
    exec(compile(raw, str(STUDIO_FORMATS), "exec"), mod.__dict__)
    return mod

def _utc(seconds):
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc)

def _utc_text(seconds):
    return _utc(seconds).strftime("%Y-%m-%dT%H:%M:%SZ")

def _epoch_of(text):
    return int(datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp())

def _concordance(engine, db):
    """Chaque ligne protégée doit correspondre à un événement journalisé et à une séquence ancrée."""
    problems = _trigger_problems(db)
    J, _ = anchors.journal_state(db)
    top = J["sequence"] if J else 0
    def has_event(action, detail):
        return db.execute("SELECT 1 FROM event WHERE action=? AND detail=?", (action, detail)).fetchone() is not None
    for r in db.execute("SELECT * FROM kit_approval"):
        if r["sequence"] > top or not has_event("KIT_APPROVED", f"kit={r['kit_sha']} sequence={r['sequence']}"):
            problems.append(f"approbation de kit sans trace ancrée : {r['kit_sha'][:12]}")
    for r in db.execute("SELECT * FROM lot_authorization"):
        detail = f"lot={r['lot_sha']} kit={r['kit_sha']} max={r['max_videos']} sequence={r['sequence']}"
        if r["sequence"] > top or not has_event("LOT_AUTHORIZED", detail):
            problems.append(f"autorisation de lot sans trace ancrée : {r['lot_sha'][:12]}")
        n = db.execute("SELECT COUNT(*) FROM lot_episode WHERE lot_sha=?", (r["lot_sha"],)).fetchone()[0]
        if n != r["max_videos"]:
            problems.append(f"lot {r['lot_sha'][:12]} : {n} épisodes pour {r['max_videos']} places")
    for r in db.execute("SELECT lot_sha FROM lot_episode WHERE lot_sha NOT IN (SELECT lot_sha FROM lot_authorization)"):
        problems.append(f"épisode rattaché à un lot inconnu : {r[0][:12]}")
    st = db.execute("SELECT sha,length,sequence FROM repertoire_state WHERE id=1").fetchone()
    if st["length"] and (st["sequence"] > top or not has_event(
            "REPERTOIRE_AJOUT", f"sha={st['sha']} longueur={st['length']} sequence={st['sequence']}")):
        problems.append("état du répertoire sans trace ancrée")
    return problems

def _read_repertoire(engine):
    path = engine.root / REPERTOIRE_NAME
    return path.read_bytes() if path.exists() else b""

def _rep_checkpoint(step):
    """Point de coupure simulée (tests). Ne fait rien en production."""

def _truncate(engine, length):
    path = engine.root / REPERTOIRE_NAME
    with open(path, "r+b") as f:
        f.truncate(length); f.flush(); _os.fsync(f.fileno())

def reconcile_repertoire(engine):
    """Après une interruption : un ajout non confirmé est retiré (rien n'est accepté silencieusement, rien n'est
    perdu de ce qui était confirmé, rien n'est dupliqué). Un état inexplicable bloque le studio."""
    with engine.gate.tx() as db:
        st = db.execute("SELECT sha,length FROM repertoire_state WHERE id=1").fetchone()
        for p in db.execute("SELECT * FROM repertoire_log WHERE state='PENDING' ORDER BY id").fetchall():
            cur = _read_repertoire(engine)
            if (_sha(cur), len(cur)) == (p["new_sha"], p["new_length"]) and p["old_sha"] == st["sha"]:
                _truncate(engine, p["old_length"])
                cur = _read_repertoire(engine)
            if (_sha(cur), len(cur)) == (p["old_sha"], p["old_length"]):
                db.execute("UPDATE repertoire_log SET state='CANCELLED' WHERE id=?", (p["id"],))
                engine.gate.log(db, "studio", engine.gate.state(db)[1], "REPERTOIRE_ANNULE",
                                detail=f"ajout non confirmé retiré : {p['label']}")
            else:
                _record_fault(db, f"répertoire incohérent après interruption ({p['label']})")
        cur = _read_repertoire(engine)
        if (_sha(cur), len(cur)) != (st["sha"], st["length"]):
            _record_fault(db, "répertoire réécrit (empreinte ou longueur différente du journal)")

def anchor_revocations(engine):
    """Ancre (B puis C) les révocations faites par un STOP. Une révocation est effective dès le STOP ; l'ancrage
    rend un retour en arrière du journal détectable."""
    if engine.anchors is None:
        return False
    with engine.gate.connection() as db:
        lots = [r[0] for r in db.execute("SELECT lot_sha FROM lot_authorization WHERE revoked=1 AND revoke_anchored=0")]
    if not lots:
        return False
    st = _security_state_for_change(engine)
    def journal(db):
        db.execute("UPDATE lot_authorization SET revoke_anchored=1 WHERE revoked=1 AND revoke_anchored=0")
        engine.gate.log(db, "studio", engine.gate.state(db)[1], "LOT_REVOKED",
                        detail=f"lots={','.join(sorted(lots))} ancrage sequence={st['sequence']}")
    anchors.apply_change(engine, st, journal, label="lot-revoked")
    return True

def studio_startup(engine):
    """Au démarrage du moteur : répertoire (reprise), révocations à ancrer, concordance journal/déclencheurs."""
    with engine.gate.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kit_approval'").fetchone():
            return
        used = db.execute("SELECT (SELECT COUNT(*) FROM kit_approval)+(SELECT COUNT(*) FROM repertoire_log)").fetchone()[0]
    if not used and engine.anchors is None:
        return
    reconcile_repertoire(engine)
    try:
        anchor_revocations(engine)
    except Exception as error:                      # révocation effective ; ancrage retenté à la prochaine opération
        with engine.gate.tx() as db:
            engine.gate.log(db, "studio", engine.gate.state(db)[1], "LOT_REVOKED_ANCRAGE_EN_ATTENTE", detail=type(error).__name__)
    with engine.gate.tx() as db:
        for p in _concordance(engine, db):
            if not db.execute("SELECT 1 FROM studio_fault WHERE reason=?", (p,)).fetchone():
                _record_fault(db, p)

def _studio_ready(engine, db):
    """Préalable de TOUTE opération du studio. Refus au moindre doute (jamais d'autorisation par défaut)."""
    if memory_fault(engine):
        raise Blocked("studio blocked: " + memory_fault(engine))
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kit_approval'").fetchone():
        raise Blocked("studio blocked: studio not installed")
    if engine.anchors is None:
        raise Blocked("studio: anchors B and C required")
    if not anchors.check_ok(engine, db):
        raise Blocked("studio: anchors not conforming")
    fault = db.execute("SELECT reason FROM studio_fault ORDER BY id LIMIT 1").fetchone()
    if fault:
        raise Blocked("studio blocked: " + fault[0])
    if db.execute("SELECT 1 FROM repertoire_log WHERE state='PENDING'").fetchone():
        raise Blocked("studio: interrupted repertoire write must be reconciled")
    if db.execute("SELECT 1 FROM lot_authorization WHERE revoked=1 AND revoke_anchored=0").fetchone():
        raise Blocked("studio: revocation not yet anchored")
    problems = _concordance(engine, db)
    if problems:
        raise Blocked("studio concordance: " + problems[0])

def _ready(engine):
    """_studio_ready dans sa propre transaction ; un défaut constaté est enregistré (studio_fault)."""
    try:
        anchor_revocations(engine)
    except Exception:
        pass
    with engine.gate.tx() as db:
        try:
            _studio_ready(engine, db)
        except Blocked as error:
            if str(error).startswith("studio concordance: "):
                _record_fault(db, str(error)[len("studio concordance: "):])
            failure = error
        else:
            return
    raise failure

# --- jetons PIN du studio ---------------------------------------------------------------------------------------------
def _binding_text(binding):
    return _json.dumps(binding, sort_keys=True, separators=(",", ":"))

def issue_studio(engine, pin, *, purpose, subject, binding):
    """Vérifie le PIN (même vérification exclusive, même compteur, même blocage) et délivre UNE autorisation studio."""
    if purpose not in STUDIO_PURPOSES:
        raise ValueError("purpose")
    if not isinstance(subject, str) or not re.fullmatch(r"[0-9a-f]{64}", subject) or not isinstance(binding, dict):
        raise ValueError("subject")
    anchors.require(engine, "issue")
    _ready(engine)
    with engine.safety_tx() as db:
        anchors.cancel_request(engine, db, "issue " + purpose)
        engine.permit(db)
    verify_owner_pin(engine, pin)
    pin = None
    with engine.safety_tx() as db:
        epoch = engine.permit(db)
        if _guard(db)["locked"]:
            raise Blocked("owner PIN locked")
        token = secrets.token_hex(32); th = _sha(token.encode())
        db.execute("""INSERT INTO studio_grant(token_hash,purpose,subject,binding,settings_sha,epoch,instance,expires_mono,state)
                      VALUES(?,?,?,?,?,?,?,?,'ISSUED')""",
                   (th, purpose, subject, _binding_text(binding), settings_sha(engine), epoch, engine.instance,
                    engine.tick() + GRANT_TTL_SECONDS))
        engine.gate.log(db, "owner-pin", epoch, "GRANT_ISSUED", detail=f"ref={ref(th)} purpose={purpose}")
    return token

STUDIO_CHECKS = [
    ("exists",         lambda c: _row(c)),
    ("state",          lambda c: _row(c) and c["row"]["state"] == "ISSUED"),
    ("purpose",        lambda c: _row(c) and c["row"]["purpose"] == c["purpose"]),
    ("instance",       lambda c: _row(c) and c["row"]["instance"] == c["engine"].instance),
    ("fresh",          lambda c: _row(c) and c["engine"].tick() < c["row"]["expires_mono"]),
    ("subject",        lambda c: _row(c) and c["row"]["subject"] == c["subject"]),
    ("binding",        lambda c: _row(c) and c["row"]["binding"] == _binding_text(c["binding"])),
    ("settings",       lambda c: _row(c) and c["row"]["settings_sha"] == settings_sha(c["engine"])),
    ("epoch",          lambda c: _row(c) and c["row"]["epoch"] == c["epoch"]),
    ("pin_not_locked", lambda c: _guard(c["db"])["locked"] == 0),
    ("pin_store",      lambda c: pin_store_status(c["engine"], c["db"]) is None),
    ("anchors",        lambda c: anchors.check_ok(c["engine"], c["db"])),
]

def consume_studio(engine, db, token, *, purpose, subject, binding, epoch, consume=True, anchors_prechecked=False):
    """consume=False : contrôle seul (préalable). anchors_prechecked=True : appelé DANS anchors.apply_change, où B et C
    sont volontairement « en attente » ; le contrôle « anchors » a été fait juste avant par le préalable."""
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise Blocked("authorization absent or malformed")
    th = _sha(token.encode())
    row = db.execute("SELECT * FROM studio_grant WHERE token_hash=?", (th,)).fetchone()
    ctx = dict(row=row, purpose=purpose, subject=subject, binding=binding, epoch=epoch, engine=engine, db=db)
    for name, check in STUDIO_CHECKS:
        if name == "anchors" and anchors_prechecked:
            continue
        if not check(ctx):
            raise Blocked("authorization refused: " + name)
    if not consume:
        return th
    if db.execute("UPDATE studio_grant SET state='CONSUMED' WHERE token_hash=? AND state='ISSUED'", (th,)).rowcount != 1:
        raise Blocked("authorization already used")
    engine.gate.log(db, "owner-pin", epoch, "GRANT_CONSUMED", detail=f"ref={ref(th)} purpose={purpose}")
    return th

def precheck_studio(engine, token, **kw):
    """Tous les contrôles du jeton (dont « anchors »), sans le consommer, juste avant la transaction ancrée."""
    with engine.safety_tx() as db:
        _studio_ready(engine, db)
        consume_studio(engine, db, token, epoch=engine.permit(db), consume=False, **kw)

# --- répertoire : ajout seul, empreinte journalisée et ancrée, écriture récupérable ---------------------------------
def _repertoire_lines(engine):
    """Le répertoire n'est LU qu'après contrôle de son empreinte et de sa longueur contre le journal."""
    F = studio_formats()
    raw = _read_repertoire(engine)
    with engine.gate.tx() as db:
        st = db.execute("SELECT sha,length FROM repertoire_state WHERE id=1").fetchone()
        failed = (_sha(raw), len(raw)) != (st["sha"], st["length"])
        if failed:
            _record_fault(db, "répertoire réécrit (empreinte ou longueur différente du journal)")
    if failed:
        raise Blocked("studio: repertoire rewritten")
    return raw, F.lire_repertoire(raw)

def _latest(lines, scenario_id):
    last = None
    for line in lines:
        if line["id"] == scenario_id:
            last = line
    return last

def append_repertoire(engine, new_lines, label, extra=None):
    """new_lines : octets canoniques déjà vérifiés. extra(db, sequence) s'exécute dans LA MÊME transaction ancrée."""
    F = studio_formats()
    path = engine.root / REPERTOIRE_NAME
    with engine.safety_tx() as db:
        _studio_ready(engine, db)
        st = db.execute("SELECT sha,length FROM repertoire_state WHERE id=1").fetchone()
        old = _read_repertoire(engine)
        if (_sha(old), len(old)) != (st["sha"], st["length"]):
            _record_fault(db, "répertoire réécrit (empreinte ou longueur différente du journal)")
            raise Blocked("studio: repertoire rewritten")
        added = b"".join(bytes(line) + b"\n" for line in new_lines)
        new = old + added
        F.verifier_ajout_seul(old, new)
        log_id = db.execute("""INSERT INTO repertoire_log(old_sha,old_length,new_sha,new_length,label,state)
                               VALUES(?,?,?,?,?,'PENDING')""", (_sha(old), len(old), _sha(new), len(new), label)).lastrowid
    _rep_checkpoint("pending")
    with open(path, "ab") as f:
        f.write(added); f.flush(); _os.fsync(f.fileno())
    _rep_checkpoint("written")
    state = _security_state_for_change(engine)
    def journal(db):
        if extra is not None:
            extra(db, state["sequence"])
        cur = _read_repertoire(engine)
        if (_sha(cur), len(cur)) != (_sha(new), len(new)):
            raise Blocked("studio: repertoire changed during the write")
        if db.execute("UPDATE repertoire_log SET state='CONFIRMED' WHERE id=? AND state='PENDING'", (log_id,)).rowcount != 1:
            raise Blocked("studio: repertoire write not pending")
        db.execute("UPDATE repertoire_state SET sha=?, length=?, sequence=? WHERE id=1", (_sha(new), len(new), state["sequence"]))
        engine.gate.log(db, "studio", engine.gate.state(db)[1], "REPERTOIRE_AJOUT",
                        detail=f"sha={_sha(new)} longueur={len(new)} sequence={state['sequence']}")
    try:
        anchors.apply_change(engine, state, journal, label=label)
    except Exception:
        reconcile_repertoire(engine)          # erreur ordinaire : l'ajout non confirmé est retiré tout de suite
        raise
    return _sha(new)

def _stamped(line, now):
    """La date d'une ligne vient de l'HORLOGE DU MOTEUR, jamais du fichier fourni."""
    return dict(line, cree_le=_utc_text(now))

def add_scenarios(engine, lines):
    """Ajoute des scénarios « propose ». Seul le verdict de nouveauté « ok » est accepté (quarantaine = refus ici)."""
    F = studio_formats()
    with engine.safety_tx() as db:
        _studio_ready(engine, db)
        now = engine.now(db)
    raw, _ = _repertoire_lines(engine)
    out, acc = [], raw
    for line in lines:
        d = F.verifier_ligne_repertoire(bytes(line))
        if d["statut"] != "propose":
            raise Blocked("studio: a new scenario must be 'propose'")
        cand = F.canonique(_stamped(d, now))
        verdict, raisons = F.verifier_nouveaute(cand, acc, _utc(now))
        if verdict != "ok":
            raise Blocked(f"studio: scenario {d['id']} {verdict}: {raisons}")
        out.append(cand); acc = acc + cand + b"\n"
    return append_repertoire(engine, out, label="ajout-scenarios")

def _status_line(F, lines_raw, scenario_id, statut, now):
    last = _latest(F.lire_repertoire(lines_raw), scenario_id)
    if last is None:
        raise Blocked(f"studio: unknown scenario {scenario_id}")
    line = F.canonique(_stamped(dict(last, statut=statut), now))
    F.verifier_changement_statut(line, lines_raw)
    return line

def reject_scenario(engine, scenario_id):
    F = studio_formats()
    with engine.safety_tx() as db:
        _studio_ready(engine, db)
        now = engine.now(db)
    raw, _ = _repertoire_lines(engine)
    return append_repertoire(engine, [_status_line(F, raw, scenario_id, "rejete", now)], label=f"rejet {scenario_id}")

def mark_produced(engine, *args, **kwargs):
    """« produit » : réservé à la validation EFFECTIVE d'une vidéo par le moteur (phase future, A3b-5). Refus ici."""
    raise Blocked("studio: 'produit' requires a validated video (future phase)")

# --- approbation du kit et autorisation d'un lot ---------------------------------------------------------------------
def approve_kit(engine, token, kit_bytes):
    F = studio_formats()
    F.verifier_kit(bytes(kit_bytes))
    kit_sha = _sha(bytes(kit_bytes))
    _ready(engine)
    with engine.gate.connection() as db:
        if db.execute("SELECT 1 FROM kit_approval WHERE kit_sha=?", (kit_sha,)).fetchone():
            raise Blocked("studio: kit already approved")
    precheck_studio(engine, token, purpose="approve-kit", subject=kit_sha, binding={"kit_sha": kit_sha})
    st = _security_state_for_change(engine)
    def journal(db):
        epoch = engine.permit(db)
        th = consume_studio(engine, db, token, purpose="approve-kit", subject=kit_sha, binding={"kit_sha": kit_sha},
                            epoch=epoch, anchors_prechecked=True)
        db.execute("INSERT INTO kit_approval VALUES(?,?,?,?,?)", (kit_sha, th, st["sequence"], epoch, engine.now(db)))
        engine.gate.log(db, "studio", epoch, "KIT_APPROVED", detail=f"kit={kit_sha} sequence={st['sequence']}")
    anchors.apply_change(engine, st, journal, label=f"approve-kit {kit_sha[:12]}")
    return kit_sha

def lot_binding(lot_bytes):
    """Ce que le jeton PIN « authorize-lot » couvre : le lot exact, son kit et son nombre de vidéos."""
    lot = _json.loads(bytes(lot_bytes))
    return _sha(bytes(lot_bytes)), {"kit_sha": lot["kit_sha"], "max_videos": lot["max_videos"]}

def authorize_lot(engine, token, lot_bytes, episodes, scenarios, kit_bytes):
    """episodes : {sha: octets} pour TOUS les épisodes de la liste fermée ; scenarios : {sha épisode: id scénario}."""
    F = studio_formats()
    lot_bytes, kit_bytes = bytes(lot_bytes), bytes(kit_bytes)
    kit_sha, lot_sha = _sha(kit_bytes), _sha(lot_bytes)
    _ready(engine)
    with engine.safety_tx() as db:
        _studio_ready(engine, db)
        epoch = engine.permit(db); now = engine.now(db)
        if not db.execute("SELECT 1 FROM kit_approval WHERE kit_sha=?", (kit_sha,)).fetchone():
            raise Blocked("studio: kit not approved")
        if db.execute("SELECT 1 FROM lot_authorization WHERE lot_sha=?", (lot_sha,)).fetchone():
            raise Blocked("studio: lot already authorized")
    lot = F.verifier_lot(lot_bytes, kit_sha, _utc(now))
    if len(lot["episodes"]) > LOT_MAX:
        raise Blocked("studio: more than 40 episodes")
    provided = {k: bytes(v) for k, v in episodes.items()}
    if set(provided) != set(lot["episodes"]) or any(_sha(v) != k for k, v in provided.items()):
        raise Blocked("studio: episodes do not match the closed list")
    if set(scenarios) != set(lot["episodes"]) or len(set(scenarios.values())) != len(scenarios):
        raise Blocked("studio: one distinct scenario per episode required")
    raw, _ = _repertoire_lines(engine)
    lines, acc = [], raw
    for ep_sha in lot["episodes"]:
        F.verifier_episode_dans_lot(lot_bytes, provided[ep_sha], kit_bytes, _utc(now))     # verdict « ok » exigé
        e, k = F.verifier_episode(provided[ep_sha], kit_bytes)
        last = _latest(F.lire_repertoire(acc), scenarios[ep_sha])
        if last is None or last["statut"] != "propose":
            raise Blocked(f"studio: scenario {scenarios[ep_sha]} is not 'propose'")
        if last["signature_structure"] != F.signature_structure(e, k):
            raise Blocked(f"studio: scenario {scenarios[ep_sha]} does not match its episode")
        line = _status_line(F, acc, scenarios[ep_sha], "reserve", now)
        lines.append(line); acc = acc + line + b"\n"
    cree, expire = _epoch_of(lot["cree_le"]), _epoch_of(lot["expire_le"])
    n = len(lot["episodes"])
    def extra(db, sequence):
        epoch2 = engine.permit(db)
        if epoch2 != epoch:
            raise Blocked("studio: STOP epoch changed")
        th = consume_studio(engine, db, token, purpose="authorize-lot", subject=lot_sha,
                            binding={"kit_sha": kit_sha, "max_videos": n}, epoch=epoch2, anchors_prechecked=True)
        t = engine.now(db)
        if not cree <= t < expire:
            raise Blocked("studio: lot expired or not yet valid")
        db.execute("""INSERT INTO lot_authorization(lot_sha,kit_sha,grant_hash,sequence,epoch,cree,expire,max_videos,restant)
                      VALUES(?,?,?,?,?,?,?,?,?)""", (lot_sha, kit_sha, th, sequence, epoch2, cree, expire, n, n))
        for ep_sha in lot["episodes"]:
            db.execute("INSERT INTO lot_episode(lot_sha,episode_sha,scenario_id) VALUES(?,?,?)", (lot_sha, ep_sha, scenarios[ep_sha]))
        engine.gate.log(db, "studio", epoch2, "LOT_AUTHORIZED",
                        detail=f"lot={lot_sha} kit={kit_sha} max={n} sequence={sequence}")
    precheck_studio(engine, token, purpose="authorize-lot", subject=lot_sha, binding={"kit_sha": kit_sha, "max_videos": n})
    append_repertoire(engine, lines, label=f"authorize-lot {lot_sha[:12]}", extra=extra)
    return lot_sha

def consume_lot_place(engine, db, lot_sha, episode_sha):
    """Place UNIQUE d'un épisode, à appeler DANS la future transaction d'admission (A3b-5). Aucun rendu ici."""
    _studio_ready(engine, db)
    epoch = engine.permit(db)
    now = engine.now(db)                                   # horloge du moteur ; retour en arrière -> Critical
    lot = db.execute("SELECT * FROM lot_authorization WHERE lot_sha=?", (lot_sha,)).fetchone()
    if lot is None:
        raise Blocked("studio: unknown lot")
    if lot["revoked"]:
        raise Blocked("studio: lot revoked by STOP")
    if lot["epoch"] != epoch:
        raise Blocked("studio: lot from another STOP epoch")
    if not lot["cree"] <= now < lot["expire"]:
        raise Blocked("studio: lot expired or not yet valid")
    if lot["restant"] < 1:
        raise Blocked("studio: no place left in the lot")
    if db.execute("""UPDATE lot_episode SET consumed=1 WHERE lot_sha=? AND episode_sha=? AND consumed=0""",
                  (lot_sha, episode_sha)).rowcount != 1:
        raise Blocked("studio: episode outside the lot or already consumed")
    if db.execute("UPDATE lot_authorization SET restant=restant-1 WHERE lot_sha=? AND restant>0 AND revoked=0",
                  (lot_sha,)).rowcount != 1:
        raise Blocked("studio: place not available")
    engine.gate.log(db, "studio", epoch, "LOT_PLACE_CONSUMED", detail=f"lot={lot_sha} episode={episode_sha}")
    return lot["restant"] - 1

def confirm_publication(engine, scenario_id, episode_sha, plateforme, confirmation):
    """« publie » : UNIQUEMENT sur confirmation explicite de Billel, plateforme par plateforme (aucune publication
    automatique ; le moteur ne publie rien, il enregistre ce que Billel déclare avoir publié)."""
    if plateforme not in PLATEFORMES:
        raise Blocked("studio: unknown platform")
    expected = f"JE CONFIRME AVOIR PUBLIE {episode_sha[:12]} SUR {plateforme}"
    if confirmation != expected:
        raise Blocked("studio: explicit confirmation by Billel required")
    F = studio_formats()
    with engine.safety_tx() as db:
        _studio_ready(engine, db)
        now = engine.now(db)
        if not db.execute("SELECT 1 FROM lot_episode WHERE episode_sha=? AND scenario_id=? AND consumed=1",
                          (episode_sha, scenario_id)).fetchone():
            raise Blocked("studio: episode not produced")
    raw, lines = _repertoire_lines(engine)
    last = _latest(lines, scenario_id)
    if last is None or last["statut"] not in ("produit", "publie"):
        raise Blocked("studio: scenario not 'produit'")
    new_lines = [] if last["statut"] == "publie" else [_status_line(F, raw, scenario_id, "publie", now)]
    def extra(db, sequence):
        db.execute("INSERT INTO publication VALUES(?,?, 'publie', ?)", (episode_sha, plateforme, engine.now(db)))
        engine.gate.log(db, "studio", engine.gate.state(db)[1], "PUBLICATION_CONFIRMEE",
                        detail=f"episode={episode_sha} plateforme={plateforme}")
    if new_lines:
        return append_repertoire(engine, new_lines, label=f"publie {scenario_id} {plateforme}", extra=extra)
    st = _security_state_for_change(engine)
    anchors.apply_change(engine, st, lambda db: extra(db, st["sequence"]), label=f"publie {scenario_id} {plateforme}")

# --- A3b-2-CORRECTIFS : isolement du studio (C1, C2) et sauvegarde avant installation (C3) ----------------------------
import sqlite3 as _sqlite3b
_MEMORY_FAULTS = {}        # journal -> raison : défaut du studio gardé EN MÉMOIRE quand la base ne peut pas l'enregistrer
_INSTALL_BLOCKED = set()   # journaux dont la sauvegarde préalable a échoué : AUCUNE table du studio n'y est créée
BACKUP_DIR = "sauvegardes"

def _norm(path):
    return _os.path.normcase(_os.path.abspath(str(path)))

def _db_key(db):
    try:
        return _norm(db.execute("PRAGMA database_list").fetchone()[2])
    except Exception:
        return "*"                                          # base illisible : bloque le studio de tout le processus

def _engine_key(engine):
    return _norm(engine.root / "simulation.sqlite")

def memory_fault(engine):
    return _MEMORY_FAULTS.get(_engine_key(engine)) or _MEMORY_FAULTS.get("*")

def _memory_fault_db(db, reason):
    _MEMORY_FAULTS.setdefault(_db_key(db), reason)

def revoke_lots_isolated(db, reason):
    """C1 : appelé DANS la transaction du STOP. Un échec du studio est confiné à un SAVEPOINT : le STOP est toujours
    validé. Le lot reste de toute façon inutilisable (époque +1). Défaut enregistré, sinon gardé en mémoire."""
    try:
        db.execute("SAVEPOINT studio_revoke")
    except Exception as error:
        _memory_fault_db(db, f"révocation des lots impossible ({type(error).__name__})")
        return
    try:
        revoke_lots(db, reason)
        db.execute("RELEASE studio_revoke")
        return
    except Exception as error:
        failure = (f"révocation des lots en échec ({type(error).__name__}) : anciens lots inutilisables (époque), "
                   "décision de Billel requise")
        try:
            db.execute("ROLLBACK TO studio_revoke"); db.execute("RELEASE studio_revoke")
        except Exception:
            pass
    try:
        db.execute("SAVEPOINT studio_fault_sp")
        _record_fault(db, failure)
        db.execute("RELEASE studio_fault_sp")
    except Exception:
        try:
            db.execute("ROLLBACK TO studio_fault_sp"); db.execute("RELEASE studio_fault_sp")
        except Exception:
            pass
        _memory_fault_db(db, failure)

def studio_startup_failed(engine, error):
    """C2 : une erreur du studio au démarrage bloque le STUDIO seul ; le quiz démarre normalement."""
    reason = f"démarrage du studio en échec ({type(error).__name__}) : studio bloqué, quiz non affecté"
    try:
        with engine.gate.tx() as db:
            _record_fault(db, reason)
    except Exception:
        _MEMORY_FAULTS.setdefault(_engine_key(engine), reason)

def studio_install_isolated(db):
    """C2/C3 : installation du studio confinée à un SAVEPOINT ; jamais si la sauvegarde préalable a échoué."""
    key = _db_key(db)
    if key in _INSTALL_BLOCKED:
        return
    try:
        db.execute("SAVEPOINT studio_install")
    except Exception as error:
        _MEMORY_FAULTS.setdefault(key, f"installation du studio impossible ({type(error).__name__})")
        return
    try:
        studio_install(db)
        db.execute("RELEASE studio_install")
    except Exception as error:
        try:
            db.execute("ROLLBACK TO studio_install"); db.execute("RELEASE studio_install")
        except Exception:
            pass
        _MEMORY_FAULTS.setdefault(key, f"installation du studio en échec ({type(error).__name__}) : studio bloqué")

def _backup(source, target):
    source.backup(target)

def _verify_backup(source, dest):
    """Copie vérifiée : PRAGMA integrity_check = ok et même nombre de lignes pour chaque table."""
    check = _sqlite3b.connect(f"file:{dest.as_posix()}?mode=ro", uri=True)
    try:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            return False
        tables = [r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        if tables != [r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]:
            return False
        for t in tables:
            q = f'SELECT COUNT(*) FROM "{t}"'
            if source.execute(q).fetchone()[0] != check.execute(q).fetchone()[0]:
                return False
        return True
    finally:
        check.close()

def studio_backup(engine, initialize):
    """C3 : au PREMIER démarrage qui installerait le studio dans un journal EXISTANT, copie vérifiée du journal
    AVANT toute création (API de sauvegarde SQLite). Échec -> studio non installé et bloqué ; moteur démarré.
    La copie n'est jamais supprimée automatiquement. Les défauts en mémoire d'un démarrage précédent sont effacés ici."""
    key = _engine_key(engine)
    _MEMORY_FAULTS.pop(key, None); _MEMORY_FAULTS.pop("*", None); _INSTALL_BLOCKED.discard(key)
    if initialize:
        return None
    try:
        with engine.gate.connection() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kit_approval'").fetchone():
                return None                                   # studio déjà installé : aucune nouvelle copie
            folder = engine.root / BACKUP_DIR
            folder.mkdir(exist_ok=True)
            dest = folder / ("simulation-avant-studio-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + ".sqlite")
            if dest.exists():
                raise FileExistsError(dest.name)
            target = _sqlite3b.connect(str(dest))
            try:
                _backup(db, target)
            finally:
                target.close()
            if not _verify_backup(db, dest):
                raise ValueError("copie non vérifiée")
        return dest
    except Exception as error:
        _INSTALL_BLOCKED.add(key)
        _MEMORY_FAULTS[key] = (f"sauvegarde du journal avant installation du studio en échec ({type(error).__name__}) : "
                               "studio non installé")
        return None

def studio_summary(engine):
    """Ligne « Sécurité » du tableau de bord : état du studio (jamais de secret)."""
    reason = memory_fault(engine)
    if reason is None:
        try:
            with engine.gate.connection() as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_fault'").fetchone():
                    row = db.execute("SELECT reason FROM studio_fault ORDER BY id LIMIT 1").fetchone()
                    reason = row[0] if row else None
        except Exception as error:
            reason = f"état du studio illisible ({type(error).__name__})"
    return None if reason is None else f"STUDIO BLOQUÉ : {reason} (le quiz n'est pas affecté)"
