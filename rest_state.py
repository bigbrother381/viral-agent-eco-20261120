"""Resource-only state. The global controller remains the sole authority for RUN."""
from dataclasses import dataclass
import math
from stop_lab import Blocked

SCHEMA = """
CREATE TABLE IF NOT EXISTS resource_state(
    cycle INTEGER PRIMARY KEY REFERENCES cycle, phase TEXT NOT NULL,
    reason TEXT NOT NULL, epoch INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS render_attempt(
    id INTEGER PRIMARY KEY, task INTEGER NOT NULL REFERENCES video,
    folder TEXT UNIQUE NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_attempt ON render_attempt(task) WHERE state='RUNNING';
CREATE INDEX IF NOT EXISTS attempts_per_task ON render_attempt(task);
"""

def initialize(db):
    columns = {r["name"] for r in db.execute("PRAGMA table_info(video)")}
    if "task_state" not in columns:
        db.execute("ALTER TABLE video ADD COLUMN task_state TEXT NOT NULL DEFAULT 'QUEUED'")
        db.execute("UPDATE video SET task_state=CASE WHEN done IS NULL THEN 'INTERRUPTED' ELSE 'COMPLETE' END")
    for sql in SCHEMA.split(";"):
        if sql.strip():
            db.execute(sql)

def interrupt_all(db, reason):
    db.execute("UPDATE render_attempt SET state='INTERRUPTED', reason=? WHERE state='RUNNING'",(reason,))
    db.execute("UPDATE video SET task_state='INTERRUPTED' WHERE done IS NULL AND task_state IN ('RUNNING','RETRY','QUEUED')")
    db.execute("UPDATE resource_state SET phase='STOP',reason=? WHERE phase IN ('READY','PAUSE','REPRISE')",(reason,))
    db.execute("UPDATE cycle SET closed=1 WHERE closed=0")
    import eco_mode
    eco_mode.requeue_running(db)
    import real_auth   # A1 : STOP GLOBAL, incident, démarrage -> autorisations non consommées annulées
    real_auth.cancel_all(db, reason)
    real_auth.revoke_lots_isolated(db, reason)   # A3b-2 C1 : isolé (SAVEPOINT) ; le STOP ne dépend jamais du studio

class ResourcePause(Blocked):
    """Recoverable after stable measurements in the same authorized cycle."""

class BudgetEnd(Blocked):
    """No remaining capacity in this cycle."""

class Critical(Blocked):
    pass

class Deadline(Blocked):
    """The old cycle cannot gain more time: no catch-up."""

@dataclass
class Recovery:
    pause_time: float
    stable_since: float | None = None
    last_sample: float | None = None

    def observe(self, stamp, healthy, *, now, stable_seconds, retry_seconds, max_gap):
        """Only distinct, ordered observations establish a continuous sampled interval."""
        if not healthy or type(stamp) not in (float,int) or not math.isfinite(stamp):
            self.stable_since = self.last_sample = None
            return False
        if self.last_sample is not None:
            if stamp == self.last_sample:
                return False
            if stamp < self.last_sample or stamp-self.last_sample > max_gap:
                self.stable_since = None
        if self.stable_since is None:
            self.stable_since = stamp
        self.last_sample = stamp
        return stamp-self.stable_since>=stable_seconds and now-self.pause_time>=retry_seconds
