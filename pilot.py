"""Local pipe controller for a simulated task, with no media or publication adapter."""
import json
import math
from pathlib import Path
import queue
import secrets
import sys
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from adaptive import Engine, Reading, checked
from stop_lab import Blocked, synthetic_confirmation
import rest_state as rest
import quiz_guards as quiz
import production_failures as faults
import eco_mode as eco
from windows_meter import WindowsMeter

ASSETS = HERE / "temoins"
DIGEST = "db409e693f40dad6a9b17d880ab398b2012d5cc8534232b666f905b8c9b5a2c0"
GIB = 2**30
REASONS = {
    "low RAM": "RAM insuffisante. Le minimum est de 1 024 Mio disponibles.",
    "busy CPU or disk": "Le processeur ou le disque atteint sa limite de sécurité.",
    "low disk space": "Espace disque insuffisant après réservation.",
    "other encoding activity": "Un autre encodeur est actif.",
    "unavailable telemetry": "Les mesures Windows sont indisponibles.",
    "invalid or stale telemetry": "Les mesures de ressources sont invalides ou périmées.",
    "radar or encoder already active": "Le créneau du radar ou de l’encodeur est occupé.",
    "cycle cadence": "Un nouveau cycle doit respecter les six heures d’intervalle et les quatre cycles sur 24 h.",
    "cycle budget exhausted": "Le budget du cycle est atteint.",
    "cycle cap reached": "Le plafond du cycle est atteint.",
    "awaiting stable resources": "La pause ressources est maintenue jusqu’à la stabilisation.",
    "STOP latch": "STOP GLOBAL est verrouillé. Le réarmement doit être confirmé séparément.",
    "Stopped": "STOP GLOBAL est verrouillé.",
    "Control or audit store unavailable": "Le journal du contrôleur est indisponible. Démarrage bloqué.",
    "attempt already consumed": "Cette tentative a déjà servi.",
    "Confirmation replayed": "Cette confirmation a déjà servi.",
    "Owner confirmation invalid": "L’autorisation est invalide ou a expiré.",
    "closed cycle or expired authorization": "Le cycle est clos ou son autorisation a expiré.",
    "another Windows controller is active": "Un autre contrôleur occupe le créneau Windows.",
    "local STOP requested": "Un STOP local a été demandé.",
    "expired or malformed authorization": "L’autorisation est périmée ou invalide.",
    "Real render locked": "Le rendu réel est verrouillé.",
    "start cadence": "Mode économique : deux heures minimum entre deux démarrages admis.",
    "start cadence timestamp inconsistent": "Horodatage de cadence incohérent. Démarrage bloqué jusqu’à vérification.",
    "start cadence awaiting verification": "Incident d’horloge ou de cadence : démarrage bloqué jusqu’à vérification explicite du propriétaire.",
    "owner PIN not configured": "Aucun PIN propriétaire configuré. Autorisation refusée.",
    "owner PIN invalid": "PIN incorrect. Autorisation refusée.",
    "owner PIN locked": "PIN bloqué après 3 erreurs. Réarmement uniquement par Billel avec l’outil local, après un délai.",
    "no open cycle for authorization": "Aucun cycle ouvert : l’autorisation doit viser une tentative précise.",
    "owner PIN store absent": "INCIDENT : fichier du PIN supprimé ou absent. Autorisations et réarmement refusés.",
    "owner PIN store modified": "INCIDENT : fichier du PIN modifié hors procédure. Autorisations et réarmement refusés.",
    "owner PIN store unregistered": "INCIDENT : fichier du PIN non enregistré. Autorisations et réarmement refusés."
}

class Panel:
    def __init__(self, engine, meter, simulated_metrics=False):
        self.e, self.meter = engine, meter
        self.simulated_metrics = simulated_metrics
        self.pending = self.active = self.slot = None
        self.manual_pause = False
        self.real_grant = None   # A1 : (tentative, jeton) en mémoire uniquement ; jamais affiché ni journalisé
        self.reason = "Le banc s’ouvre en STOP. Réarmez-le pour préparer une simulation."
        self.reason_id = "boot"
        self.serial = 0

    def note(self, code, text):
        self.reason_id, self.reason = code, text
        self.serial += 1

    def read(self):
        return self.e.sample(self.meter.read)

    def safety(self):
        sample=self.read()
        try:
            checked(self.e.p,sample,self.e.tick())
        except rest.ResourcePause as err:
            if str(err)=="busy CPU or disk":
                if sample.cpu>=self.e.p["cpu_limit"]:
                    raise rest.ResourcePause(f"Processeur à {sample.cpu:.0f} %. La limite est de {self.e.p['cpu_limit']} %.") from err
                raise rest.ResourcePause(f"Activité disque à {sample.busy:.0f} %. La limite est de {self.e.p['disk_busy_limit']} %.") from err
            raise

    def state(self):
        with self.e.gate.connection() as db:
            state, epoch = self.e.gate.state(db)
            row = db.execute("SELECT id,cap FROM cycle WHERE closed=0 AND epoch=? ORDER BY id DESC LIMIT 1",(epoch,)).fetchone()
            count = faults.count(db, int(self.e.clock()))
            cid = row["id"] if row else None
            done = db.execute("SELECT COUNT(*) FROM video WHERE cycle=? AND done IS NOT NULL",(cid,)).fetchone()[0]
            phase = db.execute("SELECT phase FROM resource_state WHERE cycle=?",(cid,)).fetchone()
        return state,epoch,cid,(row["cap"] if row else 0),done,count,(phase[0] if phase else "")

    def admission_reason(self,sample):
        """Preview the same reservation rules. Roll back every previewed change."""
        if self.e.gate.latched.is_set():return REASONS["STOP latch"]
        if self.active:return "Une simulation est en cours."
        try:
            checked(self.e.p,sample,self.e.tick())
            with self.e.exclusive(),self.e.safety_tx() as db:
                self.e.permit(db)
                db.execute("SAVEPOINT preview")
                try:
                    row=db.execute("SELECT id,start,cap FROM cycle WHERE closed=0 ORDER BY id DESC LIMIT 1").fetchone()
                    if row and self.e.now(db)<row["start"]+21600:
                        cid=row["id"]
                        # Same cap rule as prepare() and Engine.observe(), evaluated before the budget preview.
                        if db.execute("SELECT COUNT(*) FROM video WHERE cycle=? AND done IS NOT NULL",(cid,)).fetchone()[0]>=row["cap"]:
                            raise Blocked("cycle cap reached")
                        phase=db.execute("SELECT phase FROM resource_state WHERE cycle=?",(cid,)).fetchone()
                        if not phase or phase[0] not in ("READY","REPRISE"):
                            raise Blocked("awaiting stable resources")
                    else:
                        cid=self.e.new_cycle_in_db(db)
                    self.e.reserve(db,cid,sample)
                    # Economy cadence last, so cap/budget/resource reasons keep priority (VA-001).
                    self.e.cadence_check(db,self.e.now(db))
                finally:
                    db.execute("ROLLBACK TO preview")
                    db.execute("RELEASE preview")
            with quiz.pin_poses(ASSETS/"poses",ASSETS/"manifest.json",DIGEST):
                pass
        except Blocked as err:
            return REASONS.get(str(err),str(err))
        except (ValueError,OSError):
            return "Les poses, le manifeste ou leur accès sont invalides."
        except Exception:
            self.e.gate.latched.set()
            return "État du contrôleur indéterminé."
        return ""

    def snapshot(self):
        try:
            state,epoch,cid,cap,done,errors,phase = self.state()
            if state=="STOP":status="STOP verrouillé"
            elif self.e.gate.latched.is_set():status="Indisponible"
            elif self.active: status="Simulation en cours"
            elif self.manual_pause or phase=="PAUSE":status="En pause"
            else:status="Prêt"
        except Exception:
            self.e.gate.latched.set()
            status,cid,cap,done,errors="Indisponible",None,0,0,None
        sample=self.read()
        fresh=isinstance(sample,Reading) and 0<=self.e.tick()-sample.monotonic<=self.e.p["sample_max_age_seconds"] and type(sample.ram) is int and sample.ram>=0
        if status=="Prêt":
            if not fresh:status="Mesures en attente"
            elif sample.ram<self.e.p["ram_floor_bytes"]:status="RAM insuffisante"
        challenge=self.pending
        message=("État de sécurité incertain. Le démarrage est bloqué." if status=="Indisponible" else self.reason)
        denial=self.admission_reason(sample)
        if status=="Indisponible":denial=message
        return dict(can_start=not denial and not challenge,admission_reason=denial,status=status,ram=(sample.ram//2**20 if fresh else None),cycle=cid,cap=cap,done=done,
                    floor_mio=self.e.p["ram_floor_bytes"]//2**20,errors=errors,reason=message,code=self.reason_id,serial=self.serial,
                    source=("RAM simulée" if self.simulated_metrics else "Mesure Windows"),
                    pending=(challenge["kind"] if challenge else ""),challenge=(challenge["id"] if challenge else ""),
                    seconds=(max(0,math.ceil(challenge["until"]-self.e.tick())) if challenge else 0),
                    progress=(min(100,int(100*(self.e.tick()-self.active[3])/18)) if self.active else 0),
                    real_authorization=(self.real_grant is not None),
                    **self.security_view())

    def security_view(self):
        """A1.1 H1 d : historique et incidents affichés dans Pilotage-A1 ; aucune valeur secrète."""
        try:
            s=self.e.security_summary()
            return dict(security=s["text"],security_incident=s["incident"])
        except Exception:
            return dict(security="État de sécurité illisible : autorisations et réarmement refusés.",security_incident=True)

    def release(self):
        if self.slot:
            lock,self.slot=self.slot,None
            lock.__exit__(None,None,None)
        self.active=None

    def authorize(self, pin):
        """A1 : un PIN pour UNE autorisation, vérifiée par le moteur. Le rendu réel reste refusé (real_render_enabled)."""
        self.real_grant=None
        state,epoch,cid,*_=self.state()
        if state!="RUN" or self.e.gate.latched.is_set():raise Blocked("STOP latch")
        if cid is None:raise Blocked("no open cycle for authorization")
        token,attempt=self.e.issue_render_grant(pin,cid=cid,manifest=quiz.MANIFEST_SHA)
        pin=None
        self.real_grant=(attempt,token)
        enabled=False
        try:
            self.e.require_real_render();enabled=True
        except PermissionError:
            pass
        self.note("authorized","Autorisation propriétaire accordée pour une tentative (usage unique, quelques minutes)."
                  +("" if enabled else " Rendu réel désactivé : elle ne pourra pas servir."))

    def stop(self, actor="operator-fixture"):
        self.e.gate.latched.set()
        self.pending=None
        self.real_grant=None
        self.release()
        self.e.stop(actor)
        self.manual_pause=False
        self.note("stop","STOP GLOBAL enregistré. Toute reprise demande un réarmement explicite.")

    def incident(self):
        self.pending=None
        self.real_grant=None
        self.release()
        self.e.lock_incident("pilotage: état incertain")
        self.note("incident","État du contrôleur ou du journal incertain. Le démarrage est bloqué.")

    def prepare(self, kind, pin=None):
        self.pending=None
        state,epoch,cid,cap,done,_,_=self.state()
        arm_grant=None
        if kind=="arm":
            if state!="STOP":raise Blocked("Le contrôleur est déjà réarmé.")
            # A1.1 M2 : le PIN est vérifié par le moteur (exclusif, compteur atomique, registre du fichier du PIN).
            arm_grant=self.e.issue_arm_grant(pin)
            pin=None
            state,epoch,cid,cap,done,_,_=self.state()
        else:
            denial=self.admission_reason(self.read())
            if denial:raise Blocked(denial)
            if self.active:raise Blocked("Une simulation est déjà en cours.")
            if state!="RUN" or self.e.gate.latched.is_set():raise Blocked("STOP latch")
            self.safety()
            if cid:
                with self.e.gate.connection() as db:
                    start=db.execute("SELECT start FROM cycle WHERE id=?",(cid,)).fetchone()[0]
                if self.e.clock()>=start+21600:
                    self.e.end_cycle(cid,"fenêtre écoulée")
                    cid=None
            if cid and done>=cap:raise Blocked("cycle cap reached")
            if cid and not self.e.observe(cid,self.read()):raise Blocked("awaiting stable resources")
        self.pending=dict(kind=kind,id=uuid.uuid4().hex,epoch=epoch,cycle=cid,until=self.e.tick()+45,arm=arm_grant)
        self.note("confirm","Confirmez le réarmement du banc fictif." if kind=="arm"
                  else "Confirmez une seule tentative de simulation. L’autorisation expire dans 45 s.")

    def confirm(self, identifier):
        p,self.pending=self.pending,None
        if not p or not identifier or p["id"]!=identifier or self.e.tick()>=p["until"]:
            raise Blocked("Confirmation absente, expirée ou déjà utilisée.")
        state,epoch,cid,*_=self.state()
        if p["epoch"]!=epoch or cid!=p["cycle"]:raise Blocked("Le contrôleur ou le cycle a changé.")
        if p["kind"]=="arm":
            if state!="STOP" or not p.get("arm"):raise Blocked("Le contrôleur a changé.")
            token,attempt=p["arm"]
            self.e.rearm(token,attempt)   # A1.1 M2 : autorisation « arm » consommée par le moteur
            self.note("armed","Banc réarmé. Un démarrage manuel reste nécessaire.")
            return
        if state!="RUN" or self.e.gate.latched.is_set():raise Blocked("STOP latch")
        self.safety()
        if cid is None:
            with quiz.pin_poses(ASSETS/"poses",ASSETS/"manifest.json",DIGEST):
                cid=self.e.new_cycle()
        attempt=p["id"]
        token=synthetic_confirmation(self.e.gate.key,quiz.FIXTURE_ACTION,epoch,quiz.binding(cid,attempt,DIGEST))
        self.e.admit_quiz_fixture(cid,attempt,token,self.read,ASSETS/"poses",ASSETS/"manifest.json",DIGEST)
        # Admission is already durable. Reacquire the shared slot before creating the simulated task.
        lock=self.e.exclusive()
        lock.__enter__()
        try:
            with self.e.safety_tx() as db:
                with self.e.gate.intent:
                    self.e.permit(db)
                    task=self.e.reserve(db,cid,self.read())
                    faults.link_item(db,task)
                    db.execute("INSERT INTO render_attempt(task,folder,state,reason) VALUES(?,?,'RUNNING','simulation interface')",(task,attempt))
                    eco.bind_head(db,task,attempt)
                    self.e.gate.log(db,"operator-fixture",epoch,"PANEL_SIMULATION_START",detail=attempt)
            self.slot=lock
            self.active=(cid,task,attempt,self.e.tick())
        except BaseException:
            lock.__exit__(None,None,None)
            raise
        self.manual_pause=False
        self.note("running","Tentative autorisée. Le contrôleur exécute une tâche fictive de 18 s.")

    def pause(self, resources=None):
        self.pending=None
        if not self.active:raise Blocked("Aucune simulation en cours à suspendre.")
        cid,task,attempt,_=self.active
        try:
            with self.e.safety_tx() as db:
                self.e.permit(db)
                db.execute("UPDATE render_attempt SET state='INTERRUPTED',reason=? WHERE folder=? AND state='RUNNING'",
                           ("ressources" if resources else "pause manuelle",attempt))
                db.execute("UPDATE video SET task_state='RETRY' WHERE id=? AND task_state='RUNNING' AND done IS NULL",(task,))
                if resources:self.e._park(db,cid,str(resources))
                eco.requeue_running(db)
                self.e.gate.log(db,"operator-fixture",self.e.gate.state(db)[1],"PANEL_PAUSE",detail=attempt)
        finally:self.release()
        self.manual_pause=not resources
        self.note("resource_pause" if resources else "paused", REASONS.get(str(resources),str(resources))
                  if resources else "Pause manuelle. Une nouvelle confirmation est nécessaire pour reprendre.")

    def tick(self):
        if self.pending and self.e.tick()>=self.pending["until"]:
            self.pending=None
            self.note("expired","La confirmation a expiré. Préparez une nouvelle tentative.")
        if not self.active:
            if self.e.recovery and not self.e.gate.latched.is_set():
                for cid in tuple(self.e.recovery):
                    if self.e.observe(cid,self.read()):
                        self.note("ready","Ressources stabilisées. Confirmez un nouveau démarrage.")
            return
        cid,task,attempt,start=self.active
        if self.e.gate.latched.is_set():
            self.stop()
            return
        with self.e.gate.connection() as db:
            failure=db.execute("SELECT action FROM production_failure WHERE task=?",(task,)).fetchone()
        if failure:
            with self.e.gate.tx() as db:
                eco.finish(db,attempt,"FAILED")
            self.release()
            self.note("failed","Simulation non validée après erreur technique. " +
                      ("Le cycle est clos." if failure[0]=="END_CYCLE" else "Le compteur sur 24 h est actualisé."))
            return
        try:
            self.safety()
        except rest.ResourcePause as problem:
            self.pause(problem)
            return
        with self.e.safety_tx() as db:
            row,now=self.e._window(db,cid)
            if self.e.tick()-start<18:return
            with self.e.gate.intent:
                self.e.permit(db)
                updated=db.execute("UPDATE video SET task_state='SIMULATED_COMPLETE',done=?,elapsed=?,bytes=0 WHERE id=? AND task_state='RUNNING'",
                                   (now,self.e.tick()-start,task))
                if updated.rowcount!=1:raise rest.Critical("unexpected task state")
                db.execute("UPDATE render_attempt SET state='SIMULATED_COMPLETE' WHERE folder=? AND state='RUNNING'",(attempt,))
                eco.finish(db,attempt,"SIMULATED_DONE")
                self.e.gate.log(db,"simulator",row["epoch"],"PANEL_SIMULATION_END",detail=attempt)
        self.release()
        self.note("finished","Simulation terminée. Aucun fichier vidéo produit.")

    def apply(self, action, identifier=""):
        try:
            if action=="stop":self.stop()
            elif action=="arm":
                pin,identifier=identifier,""   # A1.1 M2 : le PIN ne sert qu'ici ; il n'apparaît dans aucun message
                self.prepare("arm",pin)
                pin=None
            elif action=="start":self.prepare(action)
            elif action=="confirm":self.confirm(identifier)
            elif action=="pause":self.pause()
            elif action=="cancel":
                self.pending=None
                self.note("cancel","Confirmation annulée.")
            elif action=="tick":self.tick()
            elif action=="authorize":
                pin,identifier=identifier,""   # le PIN ne sert qu'ici ; il n'apparaît dans aucun message
                self.authorize(pin)
                pin=None
            else:raise Blocked("Commande inconnue.")
        except rest.Critical:
            self.incident()
        except (rest.Deadline,rest.BudgetEnd) as err:
            if self.active:
                cid=self.active[0]
                self.release()
                self.e.end_cycle(cid,str(err))
            self.note("refused",REASONS.get(str(err),"Le cycle a épuisé son budget ou sa durée."))
        except Blocked as err:
            if action=="stop" or (self.active and action=="tick"):self.incident()
            else:self.note("refused",REASONS.get(str(err),str(err)))
        except (quiz.InvalidMedia,FileNotFoundError) as err:
            self.pending=None
            self.note("refused","Contrôle des 16 poses refusé. Le manifeste ou un fichier du banc a changé.")
        except Exception:self.incident()

