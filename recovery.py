"""A1.2b — Reprise sécurisée du PIN : recover-start, recover-finish, rebuild, acquittement de « C indisponible ».
A1.2c-1 : la reprise normale exige le journal parmi les détenteurs de l'état le plus haut ; « rollback » ne passe
plus que par rebuild ; rebuild en deux étapes (rebuild-start / rebuild-finish, 900 s) ; génération du papier
vérifiée AVANT scrypt (non comptée) ; aucune création de code de secours sans interface de remise (ui=None refusé).
Fonctions DISTINCTES de set, replace et reset-lock. Réservées à configure_pin.py (Billel, IA fermées, contrôleur
fermé : l'outil ouvre le moteur, ce qui échoue si un contrôleur possède encore la base — verrou OS).
Aucune commande du contrôleur ni de Pilotage n'y mène.

Ordre imposé de recover-finish (invariant : un code écrit sur le papier de Billel reste TOUJOURS valide) :
 a) vérifier l'ancien code (essai réservé en BEGIN IMMEDIATE, compteur recovery_guard séparé, AVANT scrypt) ;
 b) générer le nouveau code, l'afficher une fois, faire recopier les groupes 3 et 6 ;
 c) faire saisir et confirmer le nouveau PIN (10 chiffres minimum) ;
 d) écrire « EN ATTENTE génération N+1 » dans B puis C ;
 e) valider le journal en UNE transaction (ancien code consommé, nouveau enregistré, autorisations annulées, STOP,
    indicateurs à false, nouveau PIN enregistré) ;
 f) confirmer N+1 dans B puis C.
Quel code est valide après une coupure :
 - avant e) (a, b, c, d) : l'ANCIEN code, même si le nouveau a été recopié ; au redémarrage l'attente est annulée ;
 - après e) (e, f) : le NOUVEAU code ; au redémarrage l'écriture des ancres est terminée, STOP maintenu.
 La génération affichée dans la ligne « Sécurité » est celle du code valide (Billel l'écrit à côté de chaque code).
"""
import json
import secrets

from stop_lab import Blocked
import anchors
import eco_mode
import owner_pin
import real_auth
import recovery_code

START_DELAY_SECONDS = 900          # au moins 900 s entre recover-start et recover-finish
REQUEST_TTL_SECONDS = 86400        # une demande plus ancienne est expirée
REBUILD_DELAY_SECONDS = 900        # A1.2c-1 : au moins 900 s entre rebuild-start et rebuild-finish
LOCK_AFTER = 3                     # 3 codes faux comptés -> blocage
DELAYS = (900, 3600, 14400)        # 15 min, puis 1 h, puis 4 h
DECAY_SECONDS = 86400              # retour au premier palier après 24 h sans échec

def _now(engine, db):
    return engine.now(db)          # recul de l'horloge -> rest.Critical -> STOP + cadence_fault (jamais effacé ici)

def _log(engine, db, action, detail=""):
    engine.gate.log(db, "owner-recovery", engine.gate.state(db)[1], action, detail=detail)

def _require_anchors(engine):
    if engine.anchors is None:
        raise Blocked("recovery requires the anchors (not configured)")

# --- Délais progressifs, essai réservé avant scrypt -------------------------------------------------------------
def _reserve(engine):
    """BEGIN IMMEDIATE : blocage, délai, incrément. Refus SANS scrypt pendant un blocage."""
    locked = None
    with engine.safety_tx() as db:
        now = _now(engine, db)
        g = db.execute("SELECT * FROM recovery_guard WHERE id=1").fetchone()
        if g["locked_until"] is not None and now < g["locked_until"]:
            locked = g["locked_until"] - now
        else:
            tier = 0 if g["last_failure"] is not None and now - g["last_failure"] >= DECAY_SECONDS else g["tier"]
            db.execute("UPDATE recovery_guard SET consecutive=consecutive+1,tier=?,locked_until=NULL WHERE id=1", (tier,))
    if locked is not None:
        with engine.safety_tx() as db:
            _log(engine, db, "RECOVERY_LOCKED", detail=f"refused without verification, {locked} s left")
        anchors.record_incident(engine, "RECOVERY_LOCKED", "attempt during lock", dedupe=False)
        raise Blocked("recovery locked")

def _after_failure(engine, why):
    with engine.safety_tx() as db:
        now = _now(engine, db)
        g = db.execute("SELECT * FROM recovery_guard WHERE id=1").fetchone()
        locking = g["consecutive"] >= LOCK_AFTER
        if locking:
            delay = DELAYS[min(g["tier"], len(DELAYS) - 1)]
            db.execute("UPDATE recovery_guard SET consecutive=0,tier=?,locked_until=?,last_failure=? WHERE id=1",
                       (min(g["tier"] + 1, len(DELAYS) - 1), now + delay, now))
            _log(engine, db, "RECOVERY_LOCKED", detail=f"{delay} s")
        else:
            db.execute("UPDATE recovery_guard SET last_failure=? WHERE id=1", (now,))
        _log(engine, db, "RECOVERY_REFUSED", detail=why)
    anchors.record_incident(engine, "RECOVERY_LOCKED" if locking else "RECOVERY_REFUSED", why, dedupe=False)
    raise Blocked("recovery locked" if locking else "recovery code invalid")

def _verify_code(engine, record, code):
    """a) Vérification : faute de frappe détectée sans compter ; sinon essai réservé, scrypt exclusif."""
    try:
        raw = recovery_code.parse(code)
    except ValueError:
        raise Blocked("recovery code typo: nothing counted")
    code = None
    with real_auth._exclusive():
        _reserve(engine)
        ok = recovery_code.verify(record, raw)
    raw = None
    if not ok:
        _after_failure(engine, "wrong code")
    with engine.safety_tx() as db:
        db.execute("UPDATE recovery_guard SET consecutive=0,tier=0,locked_until=NULL WHERE id=1")

# --- Référence : l'enregistrement de la génération la plus haute, tenu par au moins DEUX sources -----------------
def _reference(info):
    """Le code est vérifié contre l'état le plus haut connu, s'il est tenu par au moins deux sources concordantes
    (journal, B, C). Une seule source (par exemple une fausse entrée dans C) ne suffit jamais : déni de service,
    jamais contournement."""
    if "J" not in info["holders"]:                     # A1.2c-1 : reprise normale ancrée sur le journal
        raise Blocked("recovery refused: the journal does not hold the highest state (use rebuild)")
    if len(info["holders"]) < 2:
        raise Blocked("recovery refused: the highest state is held by fewer than two sources")
    return info["top"]

def _paper_generation_ok(expected, paper):
    return type(paper) is int and paper == expected

def _paper_check(engine, ui, expected, label):
    """A1.2c-1 d) : génération recopiée du PAPIER, vérifiée AVANT scrypt. Une non-concordance n'est PAS comptée
    comme un essai (aucune réservation, aucun scrypt)."""
    try:
        paper = int(str(ui.paper_generation()).strip())
    except (TypeError, ValueError):
        paper = None
    if not _paper_generation_ok(expected, paper):
        try:
            with engine.gate.tx() as db:
                _log(engine, db, "RECOVERY_REFUSED", detail=f"{label}: paper generation mismatch (not counted)")
        except Blocked:
            pass
        raise Blocked(f"paper generation mismatch: la génération valide est {expected}")

# --- recover-start ---------------------------------------------------------------------------------------------
def recover_start(engine):
    _require_anchors(engine)
    with engine.gate.connection() as db:
        info = anchors.assess(engine, db)
    if info["J"] is None:
        raise Blocked("no journal installation: use rebuild")
    if info["status"] not in anchors.RECOVERABLE:
        anchors.record_incident(engine, info["status"], "recover-start")
        raise Blocked(f"recovery refused: anchors {info['status']}")
    top = _reference(info)
    with engine.safety_tx() as db:
        now = _now(engine, db)
        g = db.execute("SELECT locked_until FROM recovery_guard WHERE id=1").fetchone()
        if g["locked_until"] is not None and now < g["locked_until"]:
            _log(engine, db, "RECOVERY_LOCKED", detail="start refused during lock")
            locked = True
        else:
            locked = False
            anchors.cancel_request(engine, db, "new recover-start")
            rid = secrets.token_hex(16)
            db.execute("INSERT INTO recovery_request VALUES(?,?,?,?,'OPEN')", (rid, top["install"], top["generation"], now))
            _log(engine, db, "RECOVERY_STARTED", detail=f"request={rid[:8]} generation={top['generation']}")
            anchors._incident_in_db(engine, db, "RECOVERY_STARTED", f"request={rid[:8]}", False)
    if locked:
        raise Blocked("recovery locked")
    base = anchors._b_base(engine)
    if base.get("current") is not None:
        engine.anchors.b.write(dict(base, request=dict(id=rid, install=top["install"], generation=top["generation"],
                                                       started=now)))
    try:
        engine.anchors.c.append(dict(status="request", install=top["install"], generation=top["generation"],
                                     request=rid))
    except anchors.AnchorUnavailable:
        pass
    return rid

def open_request(engine):
    """Identifiant de la demande ouverte (lu par l'outil local), ou None."""
    with engine.gate.connection() as db:
        row = db.execute("SELECT id FROM recovery_request WHERE state='OPEN'").fetchone()
    return row["id"] if row else None

# --- Effets communs (journal, UNE transaction) -------------------------------------------------------------------
def _flags_false(engine):
    """real_render_enabled et diagnostic_h264_enabled repassent à false. L'outil n'écrit JAMAIS true."""
    conf = json.loads(engine.settings.read_text(encoding="utf-8"))
    if conf.get("real_render_enabled") is False and conf.get("diagnostic_h264_enabled") is False:
        return
    conf["real_render_enabled"] = False
    conf["diagnostic_h264_enabled"] = False
    tmp = engine.settings.with_name(engine.settings.name + "." + secrets.token_hex(4) + ".tmp")
    with open(tmp, "x", encoding="utf-8") as f:
        json.dump(conf, f, indent=2)
    import os
    os.replace(tmp, engine.settings)
    assert eco_mode.load_flags(engine.settings)["real_render_enabled"] is False

def _new_secret_material(engine, ui, generation, install):
    """b) nouveau code affiché une fois et recopié (groupes 3 et 6) ; c) nouveau PIN (>= 10 chiffres)."""
    code = recovery_code.generate()
    record = recovery_code.make_record(code, generation)
    recovery_code.show_and_confirm(ui, code, generation, install)
    code = None
    anchors.checkpoint("b")
    ui.info("Le NOUVEAU code n'est PAS encore valide : conservez l'ANCIEN jusqu'au message « REPRISE TERMINÉE ».")
    pin_record = owner_pin.make_record(ui.new_pin())        # ValueError : moins de 10 chiffres
    anchors.checkpoint("c")
    return record, pin_record

def _journal_effects(engine, db, pin_record, label, stage_pin, previous_sha, request_id=None):
    if request_id:
        db.execute("UPDATE recovery_request SET state='DONE' WHERE id=?", (request_id,))
    anchors.cancel_request(engine, db, label)
    db.execute("UPDATE recovery_registry SET state='CONSUMED' WHERE state='ACTIVE'")      # ancien code consommé
    real_auth.cancel_all(db, label)                                                       # autorisations annulées
    engine.gate.stop_in_db(db, "owner-recovery")                                          # STOP
    _flags_false(engine)                                                                  # indicateurs à false
    sha = stage_pin(pin_record, replace=True)
    db.execute("UPDATE pin_registry SET existed=1,store_sha=?,previous_store_sha=?,configured_at=? WHERE id=1",
               (sha, previous_sha, engine.now(db)))
    db.execute("UPDATE pin_guard SET consecutive=0,locked=0,locked_at=NULL WHERE id=1")   # nouveau PIN
    _log(engine, db, "RECOVERY_DONE", detail=label)
    _log(engine, db, "RECOVERY_CODE_REGENERATED")
    # cadence_fault et start_cadence ne sont JAMAIS touchés ; aucune autorisation n'est délivrée ; rien n'est réarmé.

# --- recover-finish ----------------------------------------------------------------------------------------------
def _request_valid(req, top, bdata):
    """Demande ouverte, liée à l'installation, à la génération courante et à l'identifiant inscrit dans B."""
    breq = bdata.get("request") or {}
    return (req is not None and req["state"] == "OPEN" and req["install"] == top["install"]
            and req["generation"] == top["generation"]
            and (bdata.get("current") is None or breq.get("id") == req["id"]))

def recover_finish(engine, request_id, code, ui):
    anchors.require_ui(ui, "show_code", "new_pin", "info", "paper_generation")   # A1.2c-1 : avant toute écriture
    _require_anchors(engine)
    with engine.gate.connection() as db:
        info = anchors.assess(engine, db)
        req = db.execute("SELECT * FROM recovery_request WHERE id=?", (str(request_id),)).fetchone()
    if info["J"] is None:
        raise Blocked("no journal installation: use rebuild")
    if info["status"] not in anchors.RECOVERABLE:
        anchors.record_incident(engine, info["status"], "recover-finish")
        raise Blocked(f"recovery refused: anchors {info['status']}")
    top = _reference(info)
    if not _request_valid(req, top, info["Bdata"] or {}):
        anchors.record_incident(engine, "RECOVERY_REFUSED", "request replayed, foreign or cancelled", dedupe=False)
        raise Blocked("recovery request invalid (replayed, foreign, cancelled or unknown)")
    with engine.safety_tx() as db:
        age = _now(engine, db) - req["started"]
        if age > REQUEST_TTL_SECONDS:
            db.execute("UPDATE recovery_request SET state='EXPIRED' WHERE id=?", (req["id"],))
            _log(engine, db, "RECOVERY_REFUSED", detail="request expired")
    if age > REQUEST_TTL_SECONDS:
        raise Blocked("recovery request expired")
    if age < START_DELAY_SECONDS:
        raise Blocked("recovery delay not elapsed")
    _paper_check(engine, ui, top["generation"], "recover-finish")                      # avant scrypt, non compté
    _verify_code(engine, top["recovery"], code)                                        # a)
    code = None
    anchors.checkpoint("a")
    gen = top["generation"] + 1
    record, pin_record = _new_secret_material(engine, ui, gen, top["install"])         # b) c)
    st = dict(install=top["install"], generation=gen, sequence=top["sequence"] + 1, recovery=record)
    anchors.apply_change(engine, st, lambda db, stage_pin, previous_sha: _journal_effects(engine, db, pin_record, "recover-finish", stage_pin, previous_sha, req["id"]),
                         label="recover-finish", pin_change=True)                                      # d) e) f)
    ui.info(f"REPRISE TERMINÉE : seul le NOUVEAU code (génération {gen}) est valide ; l'ancien est invalide. "
            "Le contrôleur reste en STOP ; real_render_enabled=false.")
    return gen

# --- rebuild en deux étapes (A1.2c-1) : SEULE porte sans journal fiable ------------------------------------------
# Portes : « journal reset » (journal perdu) ou « rollback » (journal en dessous de B + C). B ET C doivent tenir l'état
# le plus haut. La demande vit dans B (champ « rebuild_request », distinct de « pending ») et dans C ; elle n'utilise
# ni « pending » ni la réconciliation A1.2b. Pas de paliers : délai de 900 s, usage unique (la demande est consommée
# AVANT scrypt) et incident par échec. LIMITE : rebuild reste falsifiable par un programme du même compte capable
# d'écrire B et C ; le délai n'est pas une authentification.
def _rebuild_info(engine):
    _require_anchors(engine)
    with engine.gate.connection() as db:
        info = anchors.assess(engine, db)
    if info["status"] not in anchors.REBUILD_DOORS:
        raise Blocked(f"rebuild refused: anchors {info['status']}")
    if not {"B", "C"} <= set(info["holders"]):
        raise Blocked("rebuild refused: B and C must both hold the highest state")
    return info

def _c_has_rebuild_request(engine, rid):
    entries = engine.anchors.c.read() or []
    return any(isinstance(e, dict) and e.get("status") == "rebuild-request" and e.get("request") == rid for e in entries)

def rebuild_start(engine):
    info = _rebuild_info(engine)
    top = info["top"]
    base = anchors._b_base(engine)
    old = base.get("rebuild_request")
    with engine.safety_tx() as db:
        now = _now(engine, db)
        if old and old.get("state") == "OPEN":
            _log(engine, db, "REBUILD_CANCELLED", detail="new rebuild-start")
            anchors._incident_in_db(engine, db, "REBUILD_CANCELLED", "new rebuild-start", False)
        rid = secrets.token_hex(16)
        _log(engine, db, "REBUILD_STARTED", detail=f"request={rid[:8]} generation={top['generation']}")
        anchors._incident_in_db(engine, db, "REBUILD_STARTED", f"request={rid[:8]}", False)
    engine.anchors.b.write(dict(base, rebuild_request=dict(id=rid, install=top["install"],
                                                           generation=top["generation"], started=now, state="OPEN")))
    engine.anchors.c.append(dict(status="rebuild-request", install=top["install"], generation=top["generation"],
                                 request=rid))
    return rid

def open_rebuild_request(engine):
    """Identifiant de la demande de reconstruction ouverte dans B (lu par l'outil local), ou None."""
    braw = engine.anchors.b.read() if engine.anchors else None
    req = braw.get("rebuild_request") if isinstance(braw, dict) else None
    return req["id"] if isinstance(req, dict) and req.get("state") == "OPEN" else None

def _rebuild_refused(engine, why):
    try:
        with engine.gate.tx() as db:
            _log(engine, db, "REBUILD_REFUSED", detail=why)
    except Blocked:
        pass
    anchors.record_incident(engine, "REBUILD_REFUSED", why, dedupe=False)

def _rebuild_request_valid(req, rid, top):
    return (isinstance(req, dict) and req.get("state") == "OPEN" and req.get("id") == rid
            and req.get("install") == top["install"] and req.get("generation") == top["generation"]
            and type(req.get("started")) is int)

def rebuild_finish(engine, request_id, code, ui):
    """Reconstruction EXPLICITE (jamais silencieuse, jamais par « set »), au moins 900 s après rebuild-start, avec le
    code de secours vérifié contre l'état tenu par B ET C, et la génération recopiée du papier."""
    anchors.require_ui(ui, "show_code", "new_pin", "info", "paper_generation")   # avant toute écriture
    info = _rebuild_info(engine)
    top = info["top"]
    req = (info["Bdata"] or {}).get("rebuild_request")
    if not (_rebuild_request_valid(req, request_id, top) and _c_has_rebuild_request(engine, request_id)):
        _rebuild_refused(engine, "request replayed, foreign, used or unknown")
        raise Blocked("rebuild request invalid (replayed, foreign, used or unknown)")
    with engine.safety_tx() as db:
        age = _now(engine, db) - req["started"]
    if age > REQUEST_TTL_SECONDS:
        base = anchors._b_base(engine)
        engine.anchors.b.write(dict(base, rebuild_request=dict(req, state="EXPIRED")))
        _rebuild_refused(engine, "request expired")
        raise Blocked("rebuild request expired")
    if age < REBUILD_DELAY_SECONDS:
        raise Blocked("rebuild delay not elapsed")
    _paper_check(engine, ui, top["generation"], "rebuild-finish")                      # avant scrypt, non compté
    try:
        raw = recovery_code.parse(code)
    except ValueError:
        raise Blocked("recovery code typo: nothing counted")
    code = None
    with real_auth._exclusive():                                                       # essai réservé avant scrypt :
        base = anchors._b_base(engine)                                                 # la demande est consommée
        cur = base.get("rebuild_request")
        if not _rebuild_request_valid(cur, request_id, top):
            raise Blocked("rebuild request invalid (replayed, foreign, used or unknown)")
        engine.anchors.b.write(dict(base, rebuild_request=dict(cur, state="USED")))
        ok = recovery_code.verify(top["recovery"], raw)
    raw = None
    if not ok:
        _rebuild_refused(engine, "wrong code (request consumed)")
        raise Blocked("recovery code invalid (rebuild request consumed: start again)")
    anchors.checkpoint("a")
    gen = top["generation"] + 1
    record, pin_record = _new_secret_material(engine, ui, gen, top["install"])         # b) c)
    st = dict(install=top["install"], generation=gen, sequence=top["sequence"] + 1, recovery=record)
    def journal(db, stage_pin, previous_sha):
        _journal_effects(engine, db, pin_record, "rebuild-finish", stage_pin, previous_sha)
        anchors._incident_in_db(engine, db, "JOURNAL_REBUILT",
                                f"{info['status']} -> generation {gen} (from {top['generation']})", False)
    anchors.apply_change(engine, st, journal, label="rebuild-finish", pin_change=True)                 # d) e) f)
    ui.info(f"RECONSTRUCTION TERMINÉE : seul le NOUVEAU code (génération {gen}) est valide. "
            "Incident majeur JOURNAL_REBUILT consigné.")
    return gen

# --- Acquittement de « C indisponible » ----------------------------------------------------------------------------
def _generation_matches(journal_generation, paper_generation):
    return type(paper_generation) is int and paper_generation == journal_generation

def acknowledge(engine, pin, paper_generation):
    """Seul « C indisponible » s'acquitte : B et journal concordants, contrôleur fermé (outil), PIN vérifié,
    génération recopiée du PAPIER identique. Un retour en arrière ne s'acquitte JAMAIS. C est réécrite à la
    génération et à la séquence les plus hautes connues (+1 en séquence), jamais plus bas. L'incident est marqué
    « traité » mais reste dans l'historique."""
    _require_anchors(engine)
    with engine.gate.connection() as db:
        info = anchors.assess(engine, db)
    if info["status"] != "C unavailable":
        raise Blocked(f"acknowledge refused: anchors {info['status']}")
    if not info["c_readable"]:
        raise Blocked("acknowledge refused: anchor C is not readable")
    real_auth.verify_owner_pin(engine, pin, allow=("C unavailable",))
    pin = None
    J = info["J"]
    if not _generation_matches(J["generation"], paper_generation):
        anchors.record_incident(engine, "ACK_REFUSED", "paper generation mismatch", dedupe=False)
        raise Blocked("acknowledge refused: paper generation does not match")
    st = dict(J, sequence=J["sequence"] + 1)
    def journal(db):
        anchors.cancel_request(engine, db, "acknowledge")
        anchors._incident_in_db(engine, db, "C unavailable", "acknowledge", True)   # toujours dans l'historique
        db.execute("UPDATE anchor_incident SET treated=1 WHERE kind='C unavailable' AND treated=0")
        _log(engine, db, "ANCHOR_C_ACKNOWLEDGED", detail=f"generation={J['generation']}")
    anchors.apply_change(engine, st, journal, label="acknowledge")
