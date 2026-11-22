"""Offline controller. The launch surface accepts only the bundled fake encoder."""
from contextlib import contextmanager, ExitStack
import quiz_guards as quiz
from dataclasses import dataclass
import json
import math
from pathlib import Path
import threading
import time
import uuid

from stop_lab import Gate, Blocked, digest
import rest_state as rest
import production_failures as failures
import stat
from worker_tree import BusyActivity, FixtureTree, study_activity
import worker_tree
import eco_mode as eco
import owner_pin
import real_auth
import anchors as anchor_check   # A1.2b
import secrets

CADENCE_DDL = """CREATE TABLE IF NOT EXISTS start_cadence(
    id INTEGER PRIMARY KEY CHECK(id=1), last_start INTEGER NOT NULL, attempt TEXT NOT NULL)"""
CADENCE_FAULT_DDL = """CREATE TABLE IF NOT EXISTS cadence_fault(
    id INTEGER PRIMARY KEY, at INTEGER, reason TEXT NOT NULL, cleared INTEGER NOT NULL DEFAULT 0)"""

GIB = 1024**3
MIB = 1024**2
DAY = 86400
SIX_HOURS = 21600
POLICY = Path(__file__).with_name("policy.json")
DDL = """
CREATE TABLE tier(id INTEGER PRIMARY KEY CHECK(id=1),n INTEGER NOT NULL);
INSERT INTO tier VALUES(1,1);
CREATE TABLE stop_request(epoch INTEGER PRIMARY KEY,handled INTEGER NOT NULL);
CREATE TABLE clock_guard(id INTEGER PRIMARY KEY CHECK(id=1),last INTEGER NOT NULL);
INSERT INTO clock_guard VALUES(1,0);
CREATE TABLE cycle(id INTEGER PRIMARY KEY,epoch INTEGER,start INTEGER,cap INTEGER,closed INTEGER DEFAULT 0);
CREATE TABLE video(id INTEGER PRIMARY KEY,cycle INTEGER REFERENCES cycle,at INTEGER,done INTEGER,
    elapsed REAL,bytes INTEGER,waiting INTEGER DEFAULT 1);
CREATE INDEX video_done ON video(done);
CREATE INDEX video_cycle ON video(cycle);
CREATE INDEX cycle_start ON cycle(start);
"""

def policy(path=POLICY):
    p = json.loads(Path(path).read_text(encoding="utf-8"))
    def integer(key, low, high):
        if type(p.get(key)) is not int or not low <= p[key] <= high:
            raise ValueError(key)
    for k, lo, hi in (("cycle_max",1,20),("day_max",1,80),("hours_between_cycles",0,24),
                      ("cycles_per_day",1,12),("queue_limit",1,100),("max_storage_bytes",1,10**10),   # A2e-4 : cadence = volume (Billel)
                      ("ram_floor_bytes",768*MIB,2**60),("free_disk_floor_bytes",GIB,2**60),
                      ("cpu_limit",1,95),("sample_max_age_seconds",1,2),
                      ("forecast_bytes_per_video",1,2**40),("temporary_peak_bytes",1,2**40)):
        integer(k,lo,hi)
    if p["stages"] != [1,5,20] or any(type(i) is not int for i in p["stages"]):
        raise ValueError("stages")
    period = p["monitor_period_seconds"]
    if type(period) not in (float,int) or not 0.05 <= period <= 0.5:
        raise ValueError("monitor_period_seconds")
    # A2e-3 (décision de Billel du 21/11/2026) : RAM critique pendant l'encodage (seuil PROVISOIRE, jamais sous 300 Mio) ;
    # reprise dès le plancher retrouvé ; l'activité disque n'est plus un motif de refus (aucune clé disque).
    integer("ram_critical_bytes",300*MIB,p["ram_floor_bytes"]-1)
    integer("resume_ram_bytes",p["ram_floor_bytes"],2**60)
    integer("resume_cpu_percent",1,p["cpu_limit"]-1)
    integer("resume_disk_margin_bytes",1,2**40)
    integer("rest_sample_seconds",1,10)
    integer("stable_seconds",2*p["rest_sample_seconds"],3600)
    integer("retry_seconds",p["stable_seconds"],86400)
    # Mode économique : au moins 300 s entre deux tentatives admises (décision de Billel du 21/11/2026) ; jamais moins.
    # L'anti-rejeu ne dépend PAS de ce délai : il repose sur les autorisations à usage unique (real_auth.consume).
    integer("min_start_interval_seconds",300,86400)
    return p

@dataclass(frozen=True)
class Reading:
    monotonic: float
    ram: int
    cpu: float
    busy: float
    free: int
    other_encoders: int

PHASES = {"admission": "avant lancement", "encoding": "encodage"}

def _mio(n):
    return f"{n/MIB:.0f} Mio"

def checked(p,s,now=None,phase="admission"):
    """Contrôle des ressources (A2e-3, décision de Billel du 21/11/2026). Chaque refus donne la CAUSE, la PHASE et les
    VALEURS mesurées (aucun secret).
    - « admission » (avant lancement) : RAM >= ram_floor_bytes ; CPU < cpu_limit (la mesure Windows fournit une fenêtre
      stable, pas un pic isolé) ; espace libre >= réserve + prévision + pic temporaire ; aucun autre encodeur.
    - « encoding » (pendant l'encodage) : AUCUN arrêt pour la charge CPU ; arrêt si RAM < ram_critical_bytes ou si la
      réserve d'espace disque est entamée ; autre encodeur et télémétrie inchangés.
    L'activité disque (% busy) n'est jamais un motif de refus."""
    label = PHASES[phase]
    if now is None: now=time.monotonic()
    if not isinstance(s,Reading):
        raise rest.ResourcePause(f"télémétrie indisponible ({label})")
    if (type(s.monotonic) not in (int,float) or not 0<=now-s.monotonic<=p["sample_max_age_seconds"]
        or type(s.ram) is not int or s.ram<0 or type(s.free) is not int or s.free<0
        or type(s.other_encoders) is not int or s.other_encoders<0
        or any(type(x) not in (int,float) or not 0<=x<=100 for x in (s.cpu,s.busy))):
        raise rest.ResourcePause(f"télémétrie invalide ou périmée ({label})")
    if phase=="admission":
        if s.ram<p["ram_floor_bytes"]:
            raise rest.ResourcePause(f"RAM {_mio(s.ram)} < {_mio(p['ram_floor_bytes'])} ({label})")
        if s.cpu>=p["cpu_limit"]:
            raise rest.ResourcePause(f"CPU {s.cpu:.0f} % >= {p['cpu_limit']} % ({label})")
        need=p["free_disk_floor_bytes"]+p["temporary_peak_bytes"]+p["forecast_bytes_per_video"]
        if s.free<need:
            raise rest.ResourcePause(f"espace disque {_mio(s.free)} < réserve {_mio(need)} ({label})")
    else:
        if s.ram<p["ram_critical_bytes"]:
            raise rest.ResourcePause(f"RAM {_mio(s.ram)} < {_mio(p['ram_critical_bytes'])} ({label})")
        if s.free<p["free_disk_floor_bytes"]:
            raise rest.ResourcePause(f"espace disque {_mio(s.free)} < réserve {_mio(p['free_disk_floor_bytes'])} ({label})")
    if s.other_encoders:
        raise rest.ResourcePause(f"autre encodeur actif ({s.other_encoders}) ({label})")
    return s

class Engine:
    def __init__(self, root, key, *, initialize, clock=time.time, config=POLICY, monotonic=time.monotonic,
                 settings=None, pin_store=None, anchors=None):
        self.p = policy(config)
        self.policy_path = Path(config)
        self.settings = Path(settings or eco.CONFIG)                 # A1 : real_render_enabled, diagnostic_h264_enabled
        self.pin_store = Path(pin_store or owner_pin.DEFAULT_STORE)  # A1 : empreinte scrypt du PIN (jamais le PIN)
        # A1.2b : ancres B et C INJECTÉES (anchors.Anchors). Aucune ancre réelle par défaut (décision de Billel).
        self.anchors = anchors
        self.instance = secrets.token_hex(16)                        # A1 : une autorisation ne survit pas au redémarrage
        self.clock = clock
        self.tick = monotonic
        self._cadence_fault = None
        self.root = Path(root).resolve(strict=True)
        if self.root.parent != Path(__file__).resolve().parent/"essais":
            raise ValueError("Isolated study directory required")
        self.slot = threading.Lock()
        self.gate = failures.ProductionGate(str(self.root/"simulation.sqlite"),key,initialize=initialize)
        real_auth.studio_backup(self, initialize)   # A3b-2 C3 : copie vérifiée du journal AVANT d'installer le studio
        try:
            if initialize:
                with self.gate.connection() as db:
                    db.executescript(DDL)
            with self.gate.tx() as db:
                rest.initialize(db)
                failures.initialize(db)
                quiz.install_completion_guards(db)
                eco.initialize(db)
                db.execute(CADENCE_DDL)
                db.execute(CADENCE_FAULT_DDL)
                real_auth.initialize(db)
                rest.interrupt_all(db,"controller startup")   # annule aussi toute autorisation non consommée
                # At most one live render attempt in the whole store (one video at a time).
                db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_running_attempt ON render_attempt(state) WHERE state='RUNNING'")
        except BaseException:
            self.gate.close()
            raise

        try:
            real_auth.watch_settings(self)   # A1.1 : tout changement de real_render_enabled est journalisé
            anchor_check.startup(self)       # A1.2b : réconciliation, renouvellement de C, incident si bloquant
            try:                             # A3b-2 C2 : SEUL le studio est isolé ; anchor_check.startup reste au-dessus
                real_auth.studio_startup(self)
            except Exception as error:
                real_auth.studio_startup_failed(self, error)
        except Exception:
            self.gate.close()
            raise
        self.recovery = {}
        self.halt_watcher = threading.Event()
        self.watcher = threading.Thread(target=self.watch_requests,daemon=True)
        self.watcher.start()

    def close(self):
        try:   # A1 : fermeture du contrôleur -> autorisations non consommées annulées
            with self.gate.tx() as db:
                real_auth.cancel_all(db, "controller closed")
        except Blocked:
            pass   # base illisible : l'instance change de toute façon au prochain démarrage
        self.halt_watcher.set()
        self.watcher.join(9)
        self.gate.close()

    def permit(self,db):
        epoch = self.gate.running(db)
        if db.execute("SELECT 1 FROM stop_request WHERE handled=0 LIMIT 1").fetchone():
            raise Blocked("local STOP requested")
        return epoch

    def watch_requests(self):
        while not self.halt_watcher.wait(0.15 if self.slot.locked() else 1.0):
            try:
                with self.gate.connection() as db:
                    pending = db.execute("SELECT MAX(epoch) FROM stop_request WHERE handled=0").fetchone()[0]
                if pending is not None:
                    self.stop("local-stop-command")
                    with self.gate.tx() as db:
                        db.execute("UPDATE stop_request SET handled=1 WHERE epoch<=?",(pending,))
            except Exception:
                self.gate.latched.set()
                # Unknown request or DB state inhibits the monitored worker and new admission.
                return

    def now(self, db):
        v = self.clock()
        if type(v) not in (int,float) or not math.isfinite(v) or v <= 0:
            raise rest.Critical("clock unknown")
        now = int(v)
        if now < db.execute("SELECT last FROM clock_guard").fetchone()[0]:
            self._cadence_fault = "clock moved back"   # persisted by lock_incident, cleared only by verify_cadence
            raise rest.Critical("clock moved back")
        db.execute("UPDATE clock_guard SET last=?",(now,))
        return now

    def cadence_check(self, db, now):
        """Refuse a new admission less than min_start_interval_seconds after the last admitted one.
        A stored start later than the trusted clock is an inconsistency: critical, no start until verified."""
        if db.execute("SELECT 1 FROM cadence_fault WHERE cleared=0 LIMIT 1").fetchone():
            raise Blocked("start cadence awaiting verification")
        row = db.execute("SELECT last_start FROM start_cadence WHERE id=1").fetchone()
        if row is None:
            return
        last = row[0]
        if type(last) is not int or last <= 0 or last > now:
            self._cadence_fault = "start cadence timestamp inconsistent"
            raise rest.Critical("start cadence timestamp inconsistent")
        if now - last < self.p["min_start_interval_seconds"]:
            raise Blocked("start cadence")

    def cadence_admit(self, db, attempt):
        """Central admission control, called inside the admission transaction of EVERY start path
        (panel/consume_once, real route/consume_once, run_one/run_cycle/_run_one). STOP, trusted clock,
        consistent cadence stamp. An admitted attempt counts; a refused one rolls back and never counts."""
        self.permit(db)
        anchor_check.require_db(self, db, "cadence")   # A1.2b : état des ancres conforme
        now = self.now(db)
        self.cadence_check(db, now)
        db.execute("INSERT OR REPLACE INTO start_cadence(id,last_start,attempt) VALUES(1,?,?)", (now, attempt))
        self.gate.log(db, "eco-cadence", self.gate.state(db)[1], "START_ADMITTED", detail=attempt)

    def verify_cadence(self, token):
        """Explicit owner verification after a clock or cadence-stamp incident. Only while STOPped.
        Clears the durable fault and restarts the 2 h interval from now (conservative)."""
        with self.gate.tx() as db:
            state, epoch = self.gate.state(db)
            if state != "STOP":
                raise Blocked("cadence verification requires STOP")
            if not db.execute("SELECT 1 FROM cadence_fault WHERE cleared=0").fetchone():
                raise Blocked("no cadence fault to verify")
            owner = self.gate.consume(db, token, "VERIFY_CADENCE", epoch, {"restart_jobs": False})
            now = self.now(db)
            db.execute("UPDATE cadence_fault SET cleared=1 WHERE cleared=0")
            db.execute("INSERT OR REPLACE INTO start_cadence(id,last_start,attempt) VALUES(1,?,'verification')", (now,))
            self.gate.log(db, owner, epoch, "CADENCE_VERIFIED")

    @contextmanager
    def safety_tx(self):
        try:
            with self.gate.tx() as db:
                yield db
        except rest.Critical as error:
            self.lock_incident(str(error))
            raise

    def new_cycle(self):
        with self.safety_tx() as db:
            cid=self.new_cycle_in_db(db)
        self.recovery.clear()
        return cid

    def new_cycle_in_db(self,db):
        epoch = self.permit(db)
        now = self.now(db)
        recent,last = db.execute("SELECT COUNT(*),MAX(start) FROM cycle WHERE start>?",(now-DAY,)).fetchone()
        if recent >= self.p["cycles_per_day"] or (last is not None and now-last < self.p["hours_between_cycles"]*3600):
            raise Blocked("cycle cadence")
        # A2e-4 (Billel) : la cadence est un volume (0 h), MAIS une série de 20 échecs techniques (END_CYCLE) impose
        # toujours une pause FIXE de 6 h avant tout nouveau cycle. Lecture seule ; non réglable par policy.json.
        ended = db.execute("SELECT MAX(observed) FROM production_failure WHERE action='END_CYCLE'").fetchone()[0]
        if ended is not None and now-ended < SIX_HOURS:
            raise Blocked("cycle cadence after END_CYCLE: 6 h pause after 20 technical failures")
        if db.execute("SELECT 1 FROM video WHERE task_state='RUNNING' LIMIT 1").fetchone():
            raise Blocked("preceding worker has not drained")
        db.execute("UPDATE video SET task_state='DEFERRED' WHERE task_state='RETRY' AND done IS NULL")
        db.execute("UPDATE resource_state SET phase='CLOSED',reason='window replaced' WHERE phase IN ('READY','REPRISE','PAUSE')")
        db.execute("UPDATE cycle SET closed=1 WHERE closed=0")
        tier = db.execute("SELECT n FROM tier").fetchone()[0]
        cid=db.execute("INSERT INTO cycle(epoch,start,cap) VALUES(?,?,?)",
                       (epoch,now,min(self.p["cycle_max"],tier))).lastrowid
        db.execute("INSERT INTO resource_state VALUES(?,?,?,?)",(cid,"READY","new cycle",epoch))
        return cid

    def authorize_fixture_tier(self, next_tier, cycle_id, token):
        """Only synthetic trials. The owner token names the exact completed trial."""
        with self.gate.tx() as db:
            epoch = self.permit(db)
            tier = db.execute("SELECT n FROM tier").fetchone()[0]
            row = db.execute("SELECT cap,epoch,closed FROM cycle WHERE id=?",(cycle_id,)).fetchone()
            results = [tuple(r) for r in db.execute("SELECT id,done,elapsed,bytes FROM video WHERE cycle=? ORDER BY id",(cycle_id,))]
            if (type(next_tier) is not int or (tier,next_tier) not in ((1,5),(5,20))
                    or not row or row["cap"]!=tier or row["epoch"]!=epoch or len(results)!=tier
                    or any(d is None or not t or not b for _,d,t,b in results)):
                raise Blocked("preceding trial evidence incomplete")
            evidence = digest(json.dumps(results).encode())
            body = {"from":tier,"to":next_tier,"cycle":cycle_id,"evidence":evidence}
            actor = self.gate.consume(db,token,"VALIDATE_FIXTURE_TIER",epoch,body)
            db.execute("UPDATE tier SET n=?",(next_tier,))
            self.gate.log(db,actor,epoch,"FIXTURE_TIER_ACCEPTED",detail=json.dumps(body))

    @contextmanager
    def exclusive(self):
        if not self.slot.acquire(blocking=False):
            raise Blocked("radar or encoder already active")
        try:
            with study_activity():
                yield
        except BusyActivity as error:
            raise Blocked(str(error)) from error
        finally:
            self.slot.release()

    @contextmanager
    def radar_on_demand(self):
        with self.exclusive():
            with self.gate.tx() as db:
                self.permit(db)
            yield  # Local synthetic operation only; no network adapter.

    def _window(self, db, cid):
        epoch = self.permit(db)
        now = self.now(db)
        row = db.execute("SELECT * FROM cycle WHERE id=?",(cid,)).fetchone()
        if not row or row["closed"] or row["epoch"]!=epoch:
            raise Blocked("closed cycle or expired authorization")
        if now >= row["start"]+SIX_HOURS:
            raise rest.Deadline("cycle time elapsed")
        return row,now

    def reserve(self, db, cid, s):
        row,now = self._window(db,cid)
        p = self.p
        checked(p,s,self.tick())
        retry = db.execute("SELECT id FROM video WHERE cycle=? AND task_state='RETRY' AND done IS NULL ORDER BY id LIMIT 1",(cid,)).fetchone()
        count = db.execute("SELECT COUNT(*) FROM video WHERE cycle=? AND task_state!='RETRY'",(cid,)).fetchone()[0]
        daily = db.execute("SELECT COUNT(*) FROM video WHERE done>?",(now-DAY,)).fetchone()[0]
        pending,used = db.execute("SELECT COALESCE(SUM(waiting),0),COALESCE(SUM(bytes),0) FROM video WHERE done IS NOT NULL").fetchone()
        history = [r[0] for r in db.execute("SELECT elapsed FROM video WHERE done IS NOT NULL ORDER BY id DESC LIMIT 20")]
        if s.ram < 1.25*p["ram_floor_bytes"] or s.cpu>=70 or s.busy>=75:
            resource_cap = 1
        elif s.ram < 1.5*p["ram_floor_bytes"] or s.cpu>=55 or s.busy>=60:
            resource_cap = 5
        else:
            resource_cap = p["cycle_max"]
        # A conservative time estimate for this prototype: slowest of up to 20 recent completions.
        seconds_left = row["start"]+SIX_HOURS-now
        time_slots = int(seconds_left//max(history)) if history else 1
        if time_slots<1:
            raise rest.Deadline("estimated time exceeds remaining cycle budget")
        bytes_per = p["forecast_bytes_per_video"]
        free_slots = (s.free-p["free_disk_floor_bytes"]-p["temporary_peak_bytes"])//bytes_per
        stock_slots = (p["max_storage_bytes"]-used)//bytes_per
        room = min(p["day_max"]-daily,p["queue_limit"]-pending,time_slots,free_slots,stock_slots)
        cap = max(0,min(row["cap"],resource_cap,count+room))
        if count>=cap:
            raise rest.BudgetEnd("cycle budget exhausted")
        db.execute("UPDATE cycle SET cap=? WHERE id=?",(cap,cid))
        if retry:
            db.execute("UPDATE video SET task_state='RUNNING' WHERE id=?",(retry[0],))
            return retry[0]
        return db.execute("INSERT INTO video(cycle,at,task_state) VALUES(?,?,'RUNNING')",(cid,now)).lastrowid

    def close_cycle_in_db(self,db,cid,reason):
        db.execute("UPDATE cycle SET closed=1 WHERE id=?",(cid,))
        db.execute("UPDATE video SET task_state='DEFERRED' WHERE cycle=? AND done IS NULL AND task_state IN ('RETRY','QUEUED')",(cid,))
        db.execute("UPDATE resource_state SET phase='CLOSED',reason=? WHERE cycle=? AND phase NOT IN ('STOP','CLOSED')",(reason,cid))
        self.recovery.pop(cid,None)

    def end_cycle(self,cid,reason="cycle complete"):
        with self.gate.tx() as db:
            self.close_cycle_in_db(db,cid,reason)

    def report_failure(self,folder,code):
        try:
            return failures.register(self,folder,code)
        except rest.Critical as error:
            self.lock_incident(str(error))
            raise

    def stop(self, actor="operator-fixture"):
        self.gate.stop(actor)
        # A successful return means the worker has finished draining the entire job.
        if not self.slot.acquire(timeout=8):
            raise Blocked("STOP latched, drain unconfirmed")
        self.slot.release()
        with self.gate.tx() as db:
            rest.interrupt_all(db,"global STOP")
        try:
            real_auth.anchor_revocations(self)   # A3b-2 : révocation déjà effective ; ancrage B/C
        except Exception:
            pass                                  # retenté avant toute opération du studio

    # --- A3b-2 : studio (kit approuvé et lots autorisés par PIN ; AUCUN rendu, AUCUNE publication) ---------------
    def issue_studio_grant(self, pin, *, purpose, subject, binding):
        return real_auth.issue_studio(self, pin, purpose=purpose, subject=subject, binding=binding)
    def approve_kit(self, token, kit_bytes):
        return real_auth.approve_kit(self, token, kit_bytes)
    def authorize_lot(self, token, lot_bytes, episodes, scenarios, kit_bytes):
        return real_auth.authorize_lot(self, token, lot_bytes, episodes, scenarios, kit_bytes)
    def add_scenarios(self, lines):
        return real_auth.add_scenarios(self, lines)
    def reject_scenario(self, scenario_id):
        return real_auth.reject_scenario(self, scenario_id)
    def consume_lot_place(self, lot_sha, episode_sha):
        """Préparé pour la future admission (A3b-5) : consomme UNE place, sans lancer de rendu."""
        with self.safety_tx() as db:
            return real_auth.consume_lot_place(self, db, lot_sha, episode_sha)
    def confirm_publication(self, scenario_id, episode_sha, plateforme, confirmation):
        return real_auth.confirm_publication(self, scenario_id, episode_sha, plateforme, confirmation)

    # --- A1 : autorisation sécurisée (B2) ---------------------------------------------------------------------
    def issue_render_grant(self, pin, *, cid=None, manifest=None, purpose="render"):
        """Un PIN par action. Retourne (jeton, tentative). Aucune session."""
        return real_auth.issue(self, pin, purpose=purpose, cid=cid, manifest=manifest)

    def consume_render_grant(self, db, token, binding, *, purpose="render", epoch):
        return real_auth.consume(self, db, token, binding, purpose=purpose, epoch=epoch)

    def require_real_render(self):
        """real_render_enabled=false (défaut) -> refus, même avec un PIN valide."""
        from h264_native import require_render_authorization
        require_render_authorization(self.settings)

    def reset_pin_lock(self, pin):
        """Réservé à configure_pin.py (Billel). Aucune commande du contrôleur n'y mène."""
        real_auth.reset_lock(self, pin)

    # --- A1.1 ---------------------------------------------------------------------------------------------------
    def replace_owner_pin(self, old_pin, new_pin):
        """Réservé à configure_pin.py « replace » (Billel), avec l'ancien PIN."""
        real_auth.replace_pin(self, old_pin, new_pin)

    def issue_arm_grant(self, pin):
        """M2 : le réarmement après STOP exige le PIN (même vérification exclusive, même compteur)."""
        return real_auth.issue(self, pin, purpose="arm")

    def rearm(self, token, attempt):
        """M2 : consomme l'autorisation « arm » puis réarme. Aucun démarrage automatique."""
        from stop_lab import synthetic_confirmation
        anchor_check.require(self, "rearm")                    # A1.2b
        with self.safety_tx() as db:
            state, epoch = self.gate.state(db)
            if state != "STOP":
                raise Blocked("Le contrôleur est déjà réarmé.")
            self.consume_render_grant(db, token, dict(attempt=attempt, cycle=None, manifest=real_auth.ARM_MANIFEST),
                                      purpose="arm", epoch=epoch)
        # Le jeton REPRISE interne n'est fabriqué qu'APRÈS la consommation de l'autorisation vérifiée sur PIN.
        return self.gate.resume(synthetic_confirmation(self.gate.key, "REPRISE", epoch, {"restart_jobs": False}))

    def security_summary(self):
        return real_auth.security_summary(self)

    # --- A1.2b : reprise (réservée à configure_pin.py, contrôleur fermé ; aucune commande du contrôleur) --------
    def configure_owner_pin(self, pin, ui=None, declared=None):
        """« set » (ou réinstallation déclarée). Refusé si une installation existe dans le journal ou les ancres."""
        real_auth.configure_pin(self, pin, ui, declared)

    def recover_start(self):
        import recovery
        return recovery.recover_start(self)

    def recover_finish(self, request_id, code, ui):
        import recovery
        return recovery.recover_finish(self, request_id, code, ui)

    def rebuild_start(self):
        import recovery
        return recovery.rebuild_start(self)

    def rebuild_finish(self, request_id, code, ui):
        import recovery
        return recovery.rebuild_finish(self, request_id, code, ui)

    def acknowledge_anchor_c(self, pin, paper_generation):
        import recovery
        recovery.acknowledge(self, pin, paper_generation)

    def inspect_h264(self,mode="h264-check",token=None,attempt=None,reading=None):
        """VA-012 (A1) : désactivé par défaut. Si réactivé : RAM vérifiée au démarrage, autorisation par PIN
        (but « diagnostic », hors cadence), STOP et exclusivité conservés, ticket de lancement délivré par le moteur."""
        if not eco.load_flags(self.settings)["diagnostic_h264_enabled"]:
            raise Blocked("H.264 diagnostic disabled")
        if mode not in ("h264-check","h264-stubborn-child"):
            raise Blocked("Real render locked")
        anchor_check.require(self, "diagnostic")              # A1.2b
        checked(self.p,self.sample(reading) if reading else None,self.tick())   # RAM et télémétrie au démarrage
        with self.exclusive():
            folder=self.root/(attempt if isinstance(attempt,str) and len(attempt)==32 else uuid.uuid4().hex)
            tree=None
            try:
                with self.gate.tx() as db:
                    epoch=self.permit(db)
                    self.consume_render_grant(db,token,dict(attempt=attempt,cycle=None,manifest=real_auth.DIAGNOSTIC_MANIFEST),
                                              purpose="diagnostic",epoch=epoch)
                    with self.gate.intent:
                        if self.gate.latched.is_set():
                            raise Blocked("STOP before H.264 startup")
                        folder.mkdir()
                        (folder/"control-only").touch(exist_ok=False)
                        tree=FixtureTree(folder,mode,ticket=worker_tree.engine_ticket(folder,mode,folder.name))
                    self.gate.log(db,"h264-supervisor",epoch,"CONTROL_PROCESS_STARTED",detail=folder.name)
                while True:
                    with self.gate.tx() as db:
                        if self.permit(db)!=epoch:
                            raise Blocked("H.264 admission expired")
                    if not tree.count():
                        raise Blocked("H.264 diagnostic ended")
                    self.gate.latched.wait(self.p["monitor_period_seconds"])
            finally:
                if tree is not None:
                    try:
                        self.last_disposition=tree.cancel()
                        with self.gate.tx() as db:
                            self.gate.log(db,"h264-supervisor",epoch,"CONTROL_TREE_DRAINED",
                                          detail=self.last_disposition)
                    finally:
                        tree.close()

    def admit_quiz_fixture(self,cid,attempt,token,read,frames,manifest,digest):
        """Admission rehearsal. This route has no encoder and cannot issue a real grant."""
        with self.exclusive():
            if not self.observe(cid,self.sample(read)):
                raise rest.ResourcePause("admission paused")
            with quiz.pin_poses(frames,manifest,digest):
                quiz.consume_once(self,cid,attempt,digest,token,read,fixture=True)

    def render_h264(self,cid,attempt=None,token=None):
        """One-shot real route. Both supervisor and worker require a real owner grant."""
        from windows_meter import WindowsMeter
        self.require_real_render()   # A1 : real_render_enabled=false -> refus avant toute mesure ou admission
        meter=WindowsMeter()
        try:
            until=time.monotonic()+2.5
            while meter.read() is None and time.monotonic()<until:
                if self.gate.latched.wait(.04):
                    raise Blocked("STOP before hardware check")
            with self.exclusive():
                return self._run_one(cid,meter.read,"h264-render-once",meter=meter,attempt=attempt,token=token)
        finally:
            meter.close()

    def run_one(self,cid,reading,mode="short"):
        if mode.startswith("h264"):
            raise Blocked("Real render locked; use zero-frame diagnostic")
        with self.exclusive():
            return self._run_one(cid,reading,mode)

    def _park(self,db,cid,reason):
        state=db.execute("SELECT phase FROM resource_state WHERE cycle=?",(cid,)).fetchone()
        if not state or state[0] not in ("READY","REPRISE","PAUSE"):
            raise rest.Critical("unrecognized resource state")
        if state[0]!="PAUSE":
            self.recovery[cid]=rest.Recovery(self.tick())
            db.execute("UPDATE resource_state SET phase='PAUSE',reason=? WHERE cycle=?",(reason,cid))
            self.gate.log(db,"resources",self.gate.state(db)[1],"PAUSE",detail=reason)
        return self.recovery[cid]

    def observe(self,cid,sample):
        """Observe once. This path has no access to the owner's resume function."""
        with self.safety_tx() as db:
            row,_=self._window(db,cid)
            counted=db.execute("SELECT COUNT(*) FROM video WHERE cycle=? AND done IS NOT NULL",(cid,)).fetchone()[0]
            if counted>=row["cap"]:
                raise rest.BudgetEnd("cycle cap reached")
            phase=db.execute("SELECT phase FROM resource_state WHERE cycle=?",(cid,)).fetchone()[0]
            try:
                checked(self.p,sample,self.tick())
            except rest.ResourcePause as err:
                window=self._park(db,cid,str(err))
                window.stable_since=window.last_sample=None
                return False
            if phase in ("READY","REPRISE"):
                return True
            if phase!="PAUSE" or cid not in self.recovery:
                raise rest.Critical("unknown recovery state")
            p=self.p
            strong=(sample.ram>=p["resume_ram_bytes"] and sample.cpu<=p["resume_cpu_percent"] and
                    sample.free>=p["free_disk_floor_bytes"]+p["forecast_bytes_per_video"]+
                                 p["temporary_peak_bytes"]+p["resume_disk_margin_bytes"])
            if not self.recovery[cid].observe(sample.monotonic,strong,now=self.tick(),
                    stable_seconds=p["stable_seconds"],retry_seconds=p["retry_seconds"],
                    max_gap=p["rest_sample_seconds"]+p["sample_max_age_seconds"]):
                return False
            # Serialize the admission decision with a local STOP being requested.
            with self.gate.intent:
                self.permit(db)
                db.execute("UPDATE resource_state SET phase='REPRISE',reason='stable resources' WHERE cycle=?",(cid,))
                self.gate.log(db,"resources",row["epoch"],"RESOURCE_RESUME",detail=str(cid))
                self.recovery.pop(cid,None)
            return True

    @staticmethod
    def sample(reading):
        try:
            return reading()
        except (OSError,ValueError,RuntimeError):
            return None

    def lock_incident(self,reason):
        self.gate.latched.set()
        try:
            self.gate.stop("incident")
            with self.gate.tx() as db:
                rest.interrupt_all(db,reason)
                if self._cadence_fault:
                    # Durable: survives reboot and the passing of time; only verify_cadence clears it.
                    db.execute("INSERT INTO cadence_fault(at,reason) VALUES((SELECT last FROM clock_guard),?)",
                               (self._cadence_fault,))
                    self._cadence_fault = None
        except Blocked:
            # If the store is unreadable, the local latch stays set and boot always requires STOP.
            pass

    def _run_one(self,cid,reading,mode,meter=None,attempt=None,token=None):
        tree=None
        ticket=None
        started=time.monotonic()
        real=mode=="h264-render-once"
        if real:
            quiz.binding(cid,attempt or "",quiz.MANIFEST_SHA)
        folder=self.root/(attempt if real else uuid.uuid4().hex)
        held=ExitStack()
        proof=None
        decoding=False
        self.last_disposition=None
        self.encoding_min_ram=None   # A2e-3 : RAM minimale mesurée pendant l'encodage (affichée et journalisée)
        try:
            if not self.observe(cid,self.sample(reading)):
                raise rest.ResourcePause("awaiting stable resources")
            source=getattr(reading,"__self__",None)
            if hasattr(source,"active"):
                source.active()
            if real:
                poses=held.enter_context(quiz.pin_poses(self.root/"approved-frames",quiz.MANIFEST,quiz.MANIFEST_SHA))
                quiz.consume_once(self,cid,attempt,quiz.MANIFEST_SHA,token,reading)
            # Commit the attempt identity before any OS process can exist.
            with self.gate.tx() as db:
                if not real:
                    # VA-009: synthetic starts pass the same central admission (the real route already did,
                    # in consume_once). Before reserve(): any refusal rolls back the whole transaction.
                    self.cadence_admit(db,folder.name)
                ticket=self.reserve(db,cid,self.sample(reading))
                failures.link_item(db,ticket)
                db.execute("INSERT INTO render_attempt(task,folder,state,reason) VALUES(?,?,'RUNNING','')",(ticket,folder.name))
            with self.gate.tx() as db:
                self._window(db,cid)
                checked(self.p,self.sample(reading),self.tick())
                with self.gate.intent:
                    if self.gate.latched.is_set():raise Blocked("STOP before launch")
                    folder.mkdir()
                    (folder/("one-shot-trial" if real else "synthetic-only")).touch(exist_ok=False)
                    # VA-014 : ticket délivré par le moteur, après l'admission enregistrée de cette tentative.
                    tree=FixtureTree(folder,mode,ticket=worker_tree.engine_ticket(folder,mode,folder.name))
                    if meter is not None:meter.own(tree.pid)
                    self.gate.log(db,"supervisor",self.gate.state(db)[1],"ENCODER_TREE_STARTED",detail=folder.name)
            def checkpoint_output():
                with self.safety_tx() as conn:
                    self._window(conn,cid)
                    checked(self.p,self.sample(reading),self.tick(),phase="encoding")
            while True:
                if real and proof is None and not tree.count() and tree.return_code()==0:
                    target=folder/"trial.mp4"
                    try:
                        if not decoding:
                            output_file=held.enter_context(quiz.output_candidate(target))
                            if (folder/"decoded.json").exists():
                                raise quiz.InvalidMedia("preexisting decoder receipt")
                            checkpoint_output()
                            with self.gate.intent:
                                if self.gate.latched.is_set():
                                    raise Blocked("STOP before decoding")
                                tree.close()
                                tree=FixtureTree(folder,"h264-validate-output",
                                                 ticket=worker_tree.engine_ticket(folder,"h264-validate-output",folder.name))
                                if meter is not None:meter.own(tree.pid)
                            decoding=True
                            continue
                        proof=quiz.read_receipt(folder,output_file,checkpoint_output)
                    except (OSError,ValueError,KeyError) as error:
                        raise failures.WorkerFailure("INCOMPLETE_OUTPUT") from error
                with self.gate.tx() as db:
                    reported=db.execute("SELECT code FROM production_failure WHERE task=?",(ticket,)).fetchone()
                    if reported:
                        raise failures.WorkerFailure(reported["code"])
                    row,_=self._window(db,cid)
                    ended=not tree.count() and (not real or proof is not None or tree.return_code()!=0)
                    if ended:
                        status=tree.return_code()
                        if status:
                            code={70:"ENCODER_EXIT",71:"OUTPUT_NOT_VALIDATED",77:"SECURITY_FAULT"}.get(status,"UNCLASSIFIED_EXIT")
                            raise failures.WorkerFailure(code)
                        target=folder/"trial.mp4" if real else folder/"parent.pid"
                        try:
                            info=target.lstat()
                            if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or info.st_nlink!=1:
                                raise failures.WorkerFailure("UNEXPECTED_FILE_IDENTITY")
                            finished=stat.S_ISREG(info.st_mode) and info.st_size>0
                            if not real:
                                finished=finished and all((folder/(who+".finished")).is_file() for who in ("child","parent"))
                        except FileNotFoundError:
                            finished=False
                        except PermissionError:
                            raise failures.WorkerFailure("SECURITY_FAULT")
                        except OSError:
                            raise failures.WorkerFailure("OUTPUT_IO")
                        if not finished:
                            raise failures.WorkerFailure("INCOMPLETE_OUTPUT")
                    s=checked(self.p,self.sample(reading),self.tick(),phase="encoding")
                    self.encoding_min_ram=s.ram if self.encoding_min_ram is None else min(self.encoding_min_ram,s.ram)
                    if ended:
                        with self.gate.intent:
                            if self.gate.latched.is_set():raise Blocked("STOP before completion")
                            if real:
                                quiz.record_output(db,folder.name,quiz.MANIFEST_SHA,proof)
                            final_state="COMPLETE" if real else "SIMULATED_COMPLETE"
                            cursor=db.execute("""UPDATE video SET done=?,elapsed=?,bytes=?,task_state=?
                                   WHERE id=? AND done IS NULL AND task_state='RUNNING'""",
                                   (self.now(db),max(time.monotonic()-started,.001),target.stat().st_size,final_state,ticket))
                            if cursor.rowcount!=1:raise rest.Critical("lost task ownership")
                            db.execute("UPDATE render_attempt SET state=? WHERE folder=?",(final_state,folder.name))
                            self.gate.log(db,"supervisor",row["epoch"],"ENCODER_TREE_COMPLETE",detail=folder.name)
                            self.gate.log(db,"resources",row["epoch"],"ENCODING_RAM_MIN",detail=_mio(self.encoding_min_ram))
                            return ticket
                self.gate.latched.wait(self.p["monitor_period_seconds"])
        except failures.WorkerFailure as err:
            # Commit first. A concurrent observation may arrive while the tree is still live.
            try:
                decision=self.report_failure(folder.name,err.code)
                if tree is not None and tree.count():
                    self.last_disposition=tree.cancel()
            except BaseException:
                self.lock_incident("failure journal unavailable or inconsistent")
                raise
            if decision.action!="NEXT_TASK":
                raise Blocked(decision.action) from err
            raise
        except BaseException as err:
            critical=isinstance(err,rest.Critical) or not isinstance(err,Blocked)
            if critical:
                self.lock_incident("critical supervisor error")
            try:
                if tree is not None:
                    self.last_disposition=tree.cancel()
                with self.gate.tx() as db:
                    epoch=self.gate.state(db)[1]
                    if tree is not None:
                        self.gate.log(db,"supervisor",epoch,"ENCODER_TREE_DRAINED",detail=self.last_disposition)
                    if ticket is not None:
                        state="RETRY" if isinstance(err,rest.ResourcePause) else "INTERRUPTED"
                        db.execute("UPDATE video SET task_state=? WHERE id=? AND done IS NULL AND task_state='RUNNING'",(state,ticket))
                        db.execute("UPDATE render_attempt SET state='INTERRUPTED',reason=? WHERE folder=? AND state='RUNNING'",(str(err),folder.name))
                    if isinstance(err,rest.ResourcePause):
                        self.permit(db)
                        self._park(db,cid,str(err))
            except BaseException:
                self.lock_incident("control or worker exit uncertain")
                raise
            if isinstance(err,(rest.Deadline,rest.BudgetEnd)):
                self.end_cycle(cid,str(err))
            raise
        finally:
            held.close()
            if meter is not None:meter.own(None)
            if tree is not None:tree.close()

    def run_cycle(self,reading,*,wait_next=None):
        """Run an already authorized synthetic cycle; sleep outside the encoder/radar slot."""
        cid=self.new_cycle()
        done=0
        source=getattr(reading,"__self__",None)
        if wait_next is None:
            wait_next=getattr(source,"wait_rest",None)
        try:
            while done<self.p["cycle_max"]:
                try:
                    self.run_one(cid,reading)
                except failures.WorkerFailure:
                    continue  # Fresh admission check and a distinct video on the next iteration.
                except rest.ResourcePause:
                    if wait_next is None:
                        self.gate.latched.wait(self.p["rest_sample_seconds"])
                    else:
                        wait_next(self.gate.latched,self.p["rest_sample_seconds"])
                    continue
                except Blocked:
                    break
                done+=1
        finally:
            self.end_cycle(cid)
        return cid,done
