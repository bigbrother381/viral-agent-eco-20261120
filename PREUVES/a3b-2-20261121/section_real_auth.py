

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

def consume_studio(engine, db, token, *, purpose, subject, binding, epoch):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise Blocked("authorization absent or malformed")
    th = _sha(token.encode())
    row = db.execute("SELECT * FROM studio_grant WHERE token_hash=?", (th,)).fetchone()
    ctx = dict(row=row, purpose=purpose, subject=subject, binding=binding, epoch=epoch, engine=engine, db=db)
    for name, check in STUDIO_CHECKS:
        if not check(ctx):
            raise Blocked("authorization refused: " + name)
    if db.execute("UPDATE studio_grant SET state='CONSUMED' WHERE token_hash=? AND state='ISSUED'", (th,)).rowcount != 1:
        raise Blocked("authorization already used")
    engine.gate.log(db, "owner-pin", epoch, "GRANT_CONSUMED", detail=f"ref={ref(th)} purpose={purpose}")
    return th

# --- répertoire : ajout seul, empreinte journalisée et ancrée, écriture récupérable ---------------------------------
def _repertoire_lines(engine):
    F = studio_formats()
    raw = _read_repertoire(engine)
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
    st = _security_state_for_change(engine)
    def journal(db):
        _studio_ready(engine, db)
        epoch = engine.permit(db)
        th = consume_studio(engine, db, token, purpose="approve-kit", subject=kit_sha, binding={"kit_sha": kit_sha}, epoch=epoch)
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
                            binding={"kit_sha": kit_sha, "max_videos": n}, epoch=epoch2)
        t = engine.now(db)
        if not cree <= t < expire:
            raise Blocked("studio: lot expired or not yet valid")
        db.execute("""INSERT INTO lot_authorization(lot_sha,kit_sha,grant_hash,sequence,epoch,cree,expire,max_videos,restant)
                      VALUES(?,?,?,?,?,?,?,?,?)""", (lot_sha, kit_sha, th, sequence, epoch2, cree, expire, n, n))
        for ep_sha in lot["episodes"]:
            db.execute("INSERT INTO lot_episode(lot_sha,episode_sha,scenario_id) VALUES(?,?,?)", (lot_sha, ep_sha, scenarios[ep_sha]))
        engine.gate.log(db, "studio", epoch2, "LOT_AUTHORIZED",
                        detail=f"lot={lot_sha} kit={kit_sha} max={n} sequence={sequence}")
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
