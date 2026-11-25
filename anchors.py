"""A1.2b — Ancres hors journal et anti-retour en arrière.

B : fichier local (chemin INJECTÉ ; l'emplacement réel %LOCALAPPDATA%\\ViralAgent est refusé tant que Billel ne l'a
    pas autorisé ; config\\ est toujours refusé).
C : Journal d'événements Windows, en AJOUT SEUL. A1.2b : UNIQUEMENT une interface et un faux en mémoire ;
    aucun écrivain réel.
Papier : code de secours + génération + identifiant d'installation (8 caractères), écrits par Billel.

GÉNÉRATION : change UNIQUEMENT quand un nouveau code de secours est remis (set, reprise, rebuild, réinstallation
déclarée). SÉQUENCE : change à chaque modification de sécurité (replace, reset-lock, acquittement, ...).
Ni l'une ni l'autre ne diminue (déclencheur SQL + règle « jamais plus bas » pour B et C).
Jamais le sel ni l'empreinte scrypt du PIN dans B ou C (seulement l'enregistrement du CODE DE SECOURS).

Toute modification passe par apply_change : d) « EN ATTENTE » dans B puis C ; e) journal en UNE transaction ;
f) confirmation dans B puis C. Au démarrage, reconcile() termine ou annule une attente, ou signale un mélange.

LIMITE : DÉTECTION, pas PRÉVENTION. Un programme du même compte Windows peut supprimer ou restaurer B et le journal,
inonder C ou y écrire de fausses entrées. Ces actes deviennent des refus et des incidents, jamais une autorisation ;
le dispositif n'est pas inviolable.
"""
import json
import os
from pathlib import Path
import secrets
import time

from stop_lab import Blocked
import recovery_code
import pin_transaction

HERE = Path(__file__).resolve().parent
REAL_B_AUTHORIZED = True      # A1.2c-2 : décision D1 de Billel (raccordement préparé ; aucune écriture réelle en A1.2c-2)
REAL_ESSAI = "console-locale"
_REAL_ARMED = [False]         # armement explicite : posé UNIQUEMENT par configure_pin.main() et pipe_controller.main()
REAL_B_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "ViralAgent"
CONFIG_DIR = HERE / "config"

BLOCKING = frozenset({"anchors not configured", "journal reset", "rollback", "divergence", "C unavailable",
                      "B missing", "anchors lost", "mixed"})
# A1.2c-1 : la reprise normale exige le journal parmi les détenteurs ; « rollback » passe par rebuild (seule porte
# sans journal fiable).
RECOVERABLE = frozenset({None, "C unavailable", "B missing"})
REBUILD_DOORS = frozenset({"journal reset", "rollback"})

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS security_install(id INTEGER PRIMARY KEY CHECK(id=1), install TEXT NOT NULL,
        generation INTEGER NOT NULL CHECK(generation>=1), sequence INTEGER NOT NULL CHECK(sequence>=1),
        anchored INTEGER NOT NULL CHECK(anchored IN (0,1)), created INTEGER NOT NULL)""",
    """CREATE TRIGGER IF NOT EXISTS security_install_never_lower BEFORE UPDATE ON security_install
        WHEN NEW.install<>OLD.install OR NEW.generation<OLD.generation OR NEW.sequence<=OLD.sequence
        BEGIN SELECT RAISE(ABORT,'generation or sequence would decrease'); END""",
    """CREATE TABLE IF NOT EXISTS recovery_registry(generation INTEGER PRIMARY KEY, record TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('ACTIVE','CONSUMED','REVOKED')), created INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS recovery_guard(id INTEGER PRIMARY KEY CHECK(id=1), consecutive INTEGER NOT NULL,
        tier INTEGER NOT NULL, locked_until INTEGER, last_failure INTEGER)""",
    "INSERT OR IGNORE INTO recovery_guard VALUES(1,0,0,NULL,NULL)",
    """CREATE TABLE IF NOT EXISTS recovery_request(id TEXT PRIMARY KEY, install TEXT NOT NULL,
        generation INTEGER NOT NULL, started INTEGER NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('OPEN','CANCELLED','DONE','EXPIRED')))""",
    """CREATE TABLE IF NOT EXISTS anchor_incident(id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER,
        kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', treated INTEGER NOT NULL DEFAULT 0)""",
]

def initialize(db):
    for sql in SCHEMA:
        db.execute(sql)

class AnchorUnavailable(Exception):
    pass

# --- B : fichier local ----------------------------------------------------------------------------------------
class FileAnchorB:
    def __init__(self, path):
        path = Path(path).resolve()
        def inside(d):
            d = d.resolve()
            return path == d or d in path.parents
        if inside(CONFIG_DIR):
            raise Blocked("anchor B: config directory refused")
        if inside(REAL_B_DIR) and not (REAL_B_AUTHORIZED and real_anchors_armed()):
            raise Blocked("anchor B: real location refused until Billel authorizes it and the tool arms it")
        self.path = path
    def read(self):
        """None si absente ; « corrupt » si illisible ; sinon le contenu."""
        if not self.path.exists():
            return None
        data = None
        for attempt in range(5):          # A1.2c-1 : verrou passager de Windows pendant un remplacement atomique
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                break
            except FileNotFoundError:
                return None
            except PermissionError:
                time.sleep(0.02)
            except (OSError, ValueError):
                return "corrupt"
        if data is None:
            return "corrupt"
        if not isinstance(data, dict) or data.get("version") != 1:
            return "corrupt"
        for k in ("current", "pending"):
            if data.get(k) is not None and not valid_state(data[k]):
                return "corrupt"
        return data
    def write(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + "." + secrets.token_hex(4) + ".tmp")
        with open(tmp, "x", encoding="utf-8") as f:
            json.dump(data, f)
        for attempt in range(50):         # A1.2c-1 : lecteur concurrent (verrou passager), jamais d'écriture partielle
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                time.sleep(0.02)
        os.replace(tmp, self.path)

class ReadOnlyAnchorB(FileAnchorB):
    """A2b : ancre B en LECTURE SEULE, pour security_status.py uniquement. Chemin réel autorisé en lecture SANS
    armement ; write() interdit ; aucune création de dossier ; config\\ toujours refusé."""
    def __init__(self, path):
        path = Path(path).resolve()
        d = CONFIG_DIR.resolve()
        if path == d or d in path.parents:
            raise Blocked("anchor B: config directory refused")
        self.path = path
    def write(self, data):
        raise Blocked("anchor B is read-only (security_status)")
# --- C : Journal d'événements (interface + faux en mémoire) -----------------------------------------------------
class EventLogAnchor:
    """Interface de l'ancre C (ajout seul). read() -> liste d'entrées, ou None si C est illisible."""
    def read(self):
        raise NotImplementedError
    def append(self, entry):
        raise NotImplementedError

class MemoryEventLog(EventLogAnchor):
    """FAUX en mémoire pour A1.2b. Aucun accès au vrai Journal d'événements Windows."""
    def __init__(self):
        self.entries, self.available, self.writable = [], True, True
    def read(self):
        return None if not self.available else json.loads(json.dumps(self.entries))
    def append(self, entry):
        if not (self.available and self.writable):
            raise AnchorUnavailable("anchor C unavailable")
        self.entries.append(json.loads(json.dumps(entry)))
    def flood(self):
        """Inondation simulée : la rotation fait disparaître les entrées les plus anciennes (ici, toutes)."""
        self.entries.clear()
    def inject(self, entry):
        """Fausse entrée écrite par un programme du même compte."""
        self.entries.append(json.loads(json.dumps(entry)))

class Anchors:
    def __init__(self, b, c):
        if not isinstance(b, FileAnchorB) or not isinstance(c, EventLogAnchor):
            raise TypeError("anchors: FileAnchorB and EventLogAnchor required")
        self.b, self.c = b, c

def default_anchors():
    """Ancres RÉELLES sans armement : toujours refusées (A1.2b). Voir real_anchors()."""
    raise Blocked("real anchors not authorized: anchor B and the Event Log writer require Billel's decision")

def arm_real_anchors():
    """A1.2c-2 : armement explicite des ancres réelles. Appelé UNIQUEMENT par configure_pin.main() et
    pipe_controller.main() (mode réel), juste avant la création des ancres. Règle de méthode : un autre code du même
    processus pourrait l'appeler (limite)."""
    _REAL_ARMED[0] = True

def real_anchors_armed():
    return _REAL_ARMED[0] is True

def real_anchors(essai):
    """Ancres RÉELLES : B = %LOCALAPPDATA%\\ViralAgent\\console-locale\\anchor-b.json ; C = journal Application.
    Refus si l'essai n'est pas « console-locale », si REAL_B_AUTHORIZED est faux, ou sans armement explicite.
    Aucune écriture ici : la création d'un objet n'écrit rien."""
    if essai != REAL_ESSAI:
        raise Blocked("real anchors: only the console-locale controller may use them")
    if not REAL_B_AUTHORIZED:
        raise Blocked("real anchors not authorized (REAL_B_AUTHORIZED)")
    if not real_anchors_armed():
        raise Blocked("real anchors not armed: only configure_pin.main() and pipe_controller.main() arm them")
    import eventlog_anchor
    return Anchors(FileAnchorB(REAL_B_DIR / REAL_ESSAI / "anchor-b.json"), eventlog_anchor.WindowsEventLog())

# --- États -------------------------------------------------------------------------------------------------------
def valid_state(st):
    return (isinstance(st, dict) and isinstance(st.get("install"), str) and len(st["install"]) == 32
            and type(st.get("generation")) is int and st["generation"] >= 1
            and type(st.get("sequence")) is int and st["sequence"] >= 1
            and recovery_code.valid_record(st.get("recovery")) and st["recovery"]["generation"] == st["generation"])

def key(st):
    return (st["generation"], st["sequence"])

def same(a, b):
    return (a is not None and b is not None and a["install"] == b["install"] and key(a) == key(b)
            and json.dumps(a["recovery"], sort_keys=True) == json.dumps(b["recovery"], sort_keys=True))

def _state(st):
    return dict(install=st["install"], generation=st["generation"], sequence=st["sequence"], recovery=st["recovery"])

def journal_state(db):
    row = db.execute("SELECT install,generation,sequence,anchored FROM security_install WHERE id=1").fetchone()
    if row is None:
        return None, None
    rec = db.execute("SELECT record FROM recovery_registry WHERE generation=? AND state='ACTIVE'",
                     (row["generation"],)).fetchone()
    st = dict(install=row["install"], generation=row["generation"], sequence=row["sequence"],
              recovery=json.loads(rec["record"]) if rec else None)
    return st, row["anchored"]

def _c_views(entries, install):
    """Dernier état CONFIRMÉ (le plus haut) et attentes ouvertes dans C, pour une installation (ou toutes)."""
    confirmed, pending, closed = [], [], set()
    for e in entries:
        if not isinstance(e, dict) or (install is not None and e.get("install") != install):
            continue
        if e.get("status") in ("confirmed", "pending", "cancelled") and valid_state(e):
            if e["status"] == "confirmed":
                confirmed.append(_state(e)); closed.add((e["install"],) + key(e))
            elif e["status"] == "cancelled":
                closed.add((e["install"],) + key(e))
            else:
                pending.append(_state(e))
    top = max(confirmed, key=key) if confirmed else None
    open_pending = [p for p in pending if (p["install"],) + key(p) not in closed]
    installs = {s["install"] for s in confirmed}
    conflict = top is not None and any(key(s) == key(top) and not same(s, top) for s in confirmed)
    return top, open_pending, installs, conflict

def assess(engine, db):
    """État des ancres. status None = conforme. Lecture seule."""
    J, anchored = journal_state(db)
    a = engine.anchors
    out = dict(J=J, B=None, Bpending=None, Bdata=None, C=None, Cpending=[], c_readable=None, top=J, holders=[])
    if a is None:
        out["status"] = "no install" if J is None else ("anchors not configured" if anchored else "unanchored")
        return out
    braw = a.b.read()
    if braw == "corrupt":
        out["status"] = "divergence"; out["detail"] = "B unreadable"
        return out
    if braw:
        out.update(Bdata=braw, B=braw.get("current"), Bpending=braw.get("pending"))
    entries = a.c.read()
    out["c_readable"] = entries is not None
    install = J["install"] if J else (out["B"]["install"] if out["B"] else None)
    if entries is not None:
        top_c, open_p, installs, conflict = _c_views(entries, install)
        out.update(C=top_c, Cpending=open_p)
        if (install is None and len(installs) > 1) or conflict:
            out["status"] = "divergence"; out["detail"] = "conflicting entries in C"
            return out
    if out["Bpending"] or out["Cpending"]:
        out["status"] = "mixed"; out["detail"] = "pending change not reconciled"
        return out
    conflict_gen = immutable_conflict(db, out["B"], entries, install)
    if conflict_gen is not None:
        out["status"] = "divergence"; out["detail"] = f"recovery record of generation {conflict_gen} changed"
        return out
    present = {k: v for k, v in (("J", J), ("B", out["B"]), ("C", out["C"])) if v}
    if not present:
        out["status"] = "no install"
        return out
    if J is not None and J["recovery"] is None:
        out["status"] = "divergence"; out["detail"] = "journal recovery record missing"
        return out
    top = max(present.values(), key=key)
    out["top"] = top
    for k, v in present.items():
        if key(v) == key(top) and not same(v, top) or v["install"] != top["install"]:
            out["status"] = "divergence"; out["detail"] = "same generation/sequence, different content"
            return out
    out["holders"] = [k for k, v in present.items() if same(v, top)]
    B, C = out["B"], out["C"]
    if J is None:
        status = "journal reset"
    elif "J" not in out["holders"]:
        status = "rollback"
    elif B is None and C is None:
        status = "anchors lost"
    elif B is None:
        status = "B missing"
    elif not same(B, top):
        status = "divergence"; out["detail"] = "B behind the journal"
    elif C is None or not same(C, top):
        status = "C unavailable"
    else:
        status = None
    out["status"] = status
    return out

def immutable_conflict(db, B, entries, install):
    """A1.2c-1 : un enregistrement de code de secours CONFIRMÉ est immuable pour (installation, génération).
    Sources : journal (recovery_registry, tous états), B (état courant), entrées « confirmed » de C.
    Les attentes (pending) et les attentes ANNULÉES sont exclues : une coupure avant e) suivie d'un nouvel essai
    avec un AUTRE enregistrement N+1 reste acceptée. Retourne la génération en conflit, ou None."""
    seen = {}
    def add(rec):
        if not recovery_code.valid_record(rec):
            return None
        canon = json.dumps(rec, sort_keys=True)
        g = rec["generation"]
        if seen.setdefault(g, canon) != canon:
            return g
        return None
    for row in db.execute("SELECT record FROM recovery_registry"):
        g = add(json.loads(row["record"]))
        if g is not None:
            return g
    if B is not None and (install is None or B["install"] == install):
        g = add(B["recovery"])
        if g is not None:
            return g
    for e in entries or []:
        if (isinstance(e, dict) and e.get("status") == "confirmed" and valid_state(e)
                and (install is None or e.get("install") == install)):
            g = add(e["recovery"])
            if g is not None:
                return g
    return None

def require_ui(ui, *methods):
    """A1.2c-1 : aucune création de code de secours sans interface explicite de remise (refus AVANT toute écriture).
    Une interface fictive n'est admise que dans les tests isolés : règle de méthode, pas une garantie."""
    if ui is None or not all(callable(getattr(ui, m, None)) for m in methods):
        raise Blocked("recovery code delivery interface required: nothing written")

def status(engine, db):
    return assess(engine, db)["status"]

def check_ok(engine, db):
    """Contrôle nommé « anchors » (consommation, admission) : refus si un état bloquant est constaté."""
    return status(engine, db) not in BLOCKING

def require_db(engine, db, where):
    s = status(engine, db)
    if s in BLOCKING:
        raise Blocked(f"anchors {s} ({where})")

def require(engine, where, allow=()):
    with engine.gate.connection() as db:
        s = status(engine, db)
    if s in BLOCKING and s not in allow:
        record_incident(engine, s, where)
        raise Blocked(f"anchors {s} ({where})")
    return s

# --- Incidents, demandes ---------------------------------------------------------------------------------------
def _incident_in_db(engine, db, kind, detail, dedupe):
    if dedupe and db.execute("SELECT 1 FROM anchor_incident WHERE kind=? AND treated=0", (kind,)).fetchone():
        return
    at = db.execute("SELECT last FROM clock_guard").fetchone()
    db.execute("INSERT INTO anchor_incident(at,kind,detail) VALUES(?,?,?)", (at[0] if at else None, kind, detail))
    engine.gate.log(db, "anchors", engine.gate.state(db)[1], "SECURITY_INCIDENT", detail=f"{kind} {detail}".strip())

def record_incident(engine, kind, detail="", *, dedupe=True):
    """Incident journalisé (visible dans la ligne « Sécurité ») ; copie best effort dans C."""
    try:
        with engine.gate.tx() as db:
            _incident_in_db(engine, db, kind, detail, dedupe)
    except Blocked:
        pass
    if engine.anchors is not None:
        try:
            engine.anchors.c.append(dict(status="incident", kind=kind))
        except AnchorUnavailable:
            pass

def open_anomalies(db):
    return sorted({r[0] for r in db.execute("SELECT kind FROM anchor_incident WHERE treated=0")})

def cancel_request(engine, db, reason):
    """Toute action intermédiaire annule une demande de reprise ouverte : incident visible."""
    rows = db.execute("SELECT id FROM recovery_request WHERE state='OPEN'").fetchall()
    for r in rows:
        db.execute("UPDATE recovery_request SET state='CANCELLED' WHERE id=?", (r["id"],))
        engine.gate.log(db, "owner-recovery", engine.gate.state(db)[1], "RECOVERY_CANCELLED", detail=reason)
        _incident_in_db(engine, db, "RECOVERY_CANCELLED", reason, False)
    return len(rows)

# --- Modification ancrée : d) attente, e) journal, f) confirmation ---------------------------------------------
def checkpoint(step):
    """Point de coupure simulée (tests). Ne fait rien en production."""

def _b_base(engine):
    braw = engine.anchors.b.read()
    return dict(braw) if isinstance(braw, dict) else dict(version=1, current=None, pending=None, request=None,
                                                            anomalies=[])

def _entry(st, status_, anomalies):
    return dict(_state(st), status=status_, anomalies=list(anomalies))

def write_journal_state(engine, db, st):
    row = db.execute("SELECT 1 FROM security_install WHERE id=1").fetchone()
    now = engine.now(db)
    if row is None:
        db.execute("INSERT INTO security_install VALUES(1,?,?,?,?,?)",
                   (st["install"], st["generation"], st["sequence"], 1 if engine.anchors else 0, now))
    else:
        db.execute("UPDATE security_install SET install=?,generation=?,sequence=? WHERE id=1",
                   (st["install"], st["generation"], st["sequence"]))
    if not db.execute("SELECT 1 FROM recovery_registry WHERE generation=?", (st["generation"],)).fetchone():
        db.execute("UPDATE recovery_registry SET state='REVOKED' WHERE state='ACTIVE'")
        db.execute("INSERT INTO recovery_registry VALUES(?,?,'ACTIVE',?)",
                   (st["generation"], json.dumps(st["recovery"], sort_keys=True), now))

def _strict_pin_incident(engine, kind, digest):
    """Persist a PIN mismatch before reporting it; never print a digest."""
    with engine.gate.tx() as db:
        _incident_in_db(engine, db, kind, digest, False)
    if engine.anchors is not None:
        try:
            engine.anchors.c.append(dict(status="incident", kind=kind))
        except AnchorUnavailable:
            pass


def apply_change(engine, st, journal_fn, *, label, pin_change=False):
    """Write anchors, commit the journal, then publish a staged PIN if requested."""
    with engine.gate.serial:
        return _apply_change_locked(engine, st, journal_fn, label=label, pin_change=pin_change)


def _apply_change_locked(engine, st, journal_fn, *, label, pin_change):
    a = engine.anchors
    with engine.gate.connection() as db:
        anomalies = open_anomalies(db)
        previous_sha = None
        if pin_change:
            row = db.execute("SELECT existed,store_sha FROM pin_registry WHERE id=1").fetchone()
            if row is None:
                raise Blocked("PIN registry absent")
            pin_transaction._validate_registry(row["existed"], row["store_sha"])
            previous_sha = row["store_sha"] if row["existed"] else None
    staged_sha = None

    def stage_pin(record, *, replace=False):
        nonlocal staged_sha
        if staged_sha is not None:
            raise Blocked("PIN already staged in this change")
        staged_sha = pin_transaction.stage(engine.pin_store, record, replace=replace)
        return staged_sha

    committed = False
    try:
        if a is not None:
            base = _b_base(engine)
            if base.get("pending"):
                raise Blocked("anchors: a pending change must be reconciled first")
            a.b.write(dict(base, pending=_state(st), anomalies=anomalies))
            checkpoint("d-B")
            a.c.append(_entry(st, "pending", anomalies))
        checkpoint("d")
        with engine.safety_tx() as db:
            if pin_change:
                journal_fn(db, stage_pin, previous_sha)
                if staged_sha is None:
                    raise Blocked("PIN change did not stage a PIN")
            else:
                journal_fn(db)
            write_journal_state(engine, db, st)
            engine.gate.log(db, "anchors", engine.gate.state(db)[1], "SECURITY_STATE",
                            detail=f"{label} generation={st['generation']} sequence={st['sequence']}")
            anomalies = open_anomalies(db)
        committed = True
        if pin_change:
            pin_transaction.reconcile_registry(
                engine, required=True, previous_sha=previous_sha,
                on_incident=lambda kind, digest: _strict_pin_incident(engine, kind, digest))
        checkpoint("e")
    except Exception:
        if not committed:
            try:
                if staged_sha is not None:
                    pin_transaction.abort_pending(engine, staged_sha)
            finally:
                if a is not None:
                    _cancel_pending(engine, st)
        raise
    if a is not None:
        base = _b_base(engine)
        a.b.write(dict(base, current=_state(st), pending=None, anomalies=anomalies))
        checkpoint("f-B")
        try:
            a.c.append(_entry(st, "confirmed", anomalies))
        except AnchorUnavailable:
            record_incident(engine, "C unavailable", label)
    checkpoint("f")


def _cancel_pending(engine, st):
    a = engine.anchors
    try:
        a.c.append(_entry(st, "cancelled", []))           # annulation : C d'abord, puis B
    except AnchorUnavailable:
        pass
    try:
        base = _b_base(engine)
        if base.get("pending") and same(base["pending"], st):
            a.b.write(dict(base, pending=None))
    except OSError:
        pass

def reconcile(engine):
    """Au démarrage : termine une attente validée par le journal, annule une attente non validée, ou signale un
    mélange (STOP maintenu, incident, aucune action automatique). Retourne une description, ou None."""
    a = engine.anchors
    if a is None:
        return None
    with engine.gate.connection() as db:
        J, _ = journal_state(db)
        anomalies = open_anomalies(db)
    braw = a.b.read()
    if braw == "corrupt":
        return None                       # classé « divergence » par assess
    entries = a.c.read()
    Bp = braw.get("pending") if braw else None
    Bc = braw.get("current") if braw else None
    install = (J or Bc or Bp or {}).get("install")
    Cp = _c_views(entries, install)[1] if entries is not None else []
    if Bp:
        if J is not None and same(J, Bp):
            a.b.write(dict(braw, current=Bp, pending=None, anomalies=anomalies))
            try:
                a.c.append(_entry(Bp, "confirmed", anomalies))
            except AnchorUnavailable:
                pass
            return f"PENDING_FINISHED generation={Bp['generation']} : le NOUVEAU code est valide"
        same_install = all(x is None or x["install"] == Bp["install"] for x in (J, Bc))
        if same_install and (J is None or key(J) < key(Bp)) and (Bc is None or key(Bc) < key(Bp)):
            # Le journal n'a pas atteint l'état en attente : on annule (C d'abord, puis B).
            if any(same(p, Bp) for p in Cp):
                try:
                    a.c.append(_entry(Bp, "cancelled", []))
                except AnchorUnavailable:
                    pass
            a.b.write(dict(braw, pending=None))
            return f"PENDING_CANCELLED generation={Bp['generation']} : l'ANCIEN code reste valide"
        return "MIXED"
    if Cp:
        if len(Cp) == 1 and J is not None and Bc is not None and same(J, Cp[0]) and same(Bc, Cp[0]):
            try:
                a.c.append(_entry(Cp[0], "confirmed", anomalies))
            except AnchorUnavailable:
                pass
            return f"PENDING_FINISHED generation={Cp[0]['generation']} : le NOUVEAU code est valide"
        return "MIXED"
    return None

def startup(engine):
    """Reconcile anchors, then a committed PIN stage, before any authorization."""
    if engine.anchors is None:
        return
    outcome = reconcile(engine)
    if outcome == "MIXED":
        record_incident(engine, "mixed", "startup")
    elif outcome:
        try:
            with engine.gate.tx() as db:
                engine.gate.log(db, "anchors", engine.gate.state(db)[1], "ANCHOR_" + outcome.split(" ")[0],
                                detail=outcome)
        except Blocked:
            pass
    with engine.gate.connection() as db:
        info = assess(engine, db)
        anomalies = open_anomalies(db)
    s = info["status"]
    if s is None and info["J"] is not None:
        try:
            pin_transaction.reconcile_registry(
                engine, on_incident=lambda kind, digest: _strict_pin_incident(engine, kind, digest))
        except pin_transaction.PinTransactionError as error:
            with engine.gate.tx() as db:
                _incident_in_db(engine, db, "PIN_STAGING_BLOCKED", "startup", False)
            raise Blocked("PIN staging requires manual review") from error
        try:
            engine.anchors.c.append(_entry(info["J"], "confirmed", anomalies))
        except AnchorUnavailable:
            pass
    elif s in BLOCKING:
        record_incident(engine, s, "startup")


def last_reconcile(db):
    row = db.execute("""SELECT detail FROM event WHERE actor='anchors' AND action IN
                        ('ANCHOR_PENDING_FINISHED','ANCHOR_PENDING_CANCELLED') ORDER BY rowid DESC LIMIT 1""").fetchone()
    return row["detail"] if row else None

def next_state(engine, db, *, recovery=None, base=None):
    """Nouvel état : à partir du plus haut connu ; génération +1 seulement avec un nouveau code de secours."""
    info = assess(engine, db)
    top = base or info["top"]
    if top is None:
        raise Blocked("no security state")
    gen = top["generation"] + (1 if recovery is not None else 0)
    rec = dict(recovery, generation=gen) if recovery is not None else top["recovery"]
    return dict(install=top["install"], generation=gen, sequence=top["sequence"] + 1, recovery=rec)

def set_allowed(engine, declared=None):
    """R3 : un journal neuf avec une ancre existante n'est JAMAIS une première installation."""
    if engine.anchors is None:
        return
    with engine.gate.connection() as db:
        info = assess(engine, db)
    if info["status"] == "mixed":
        raise Blocked("anchors mixed: reconcile first")
    if info["status"] == "divergence":
        raise Blocked("anchors divergence")
    entries = engine.anchors.c.read()
    in_c = entries is not None and bool(_c_views(entries, None)[2])
    if info["J"] is not None or info["B"] is not None or in_c:
        raise Blocked("an installation exists in the anchors: set refused (use rebuild with the recovery code)")
    if entries is None and declared is None:
        raise Blocked("anchor C unavailable: a first installation cannot be proven; declared reinstall required")
