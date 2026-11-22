"""Mode économique (simulation uniquement) : configuration figée, file séquentielle persistante.

- Profil vidéo figé : 1080 x 1920, 30 i/s, 18 s, 540 images (contrôlé contre quiz_guards).
- Dossier de sortie provisoire : <copie isolée>\\output, jamais Temp ni OneDrive. Aucune écriture en simulation.
- File FIFO : un seul élément RUNNING (index unique). Aucun démarrage automatique : un élément n'est lié
  à une tentative qu'au moment d'une admission confirmée par l'opérateur.
- Une simulation se termine en SIMULATED_DONE, jamais en état « réel ». Aucun fichier n'est produit.
La cadence de deux heures est portée par adaptive.Engine (policy.json : min_start_interval_seconds).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "eco_config.json"
PROFILE = dict(width=1080, height=1920, fps=30, seconds=18, frames=540)
STATES = ("QUEUED", "RUNNING", "SIMULATED_DONE", "FAILED")

SCHEMA = """
CREATE TABLE IF NOT EXISTS eco_queue(
    id INTEGER PRIMARY KEY, label TEXT NOT NULL, profile TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('QUEUED','RUNNING','SIMULATED_DONE','FAILED')),
    task INTEGER, attempt TEXT, created INTEGER NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS eco_one_running ON eco_queue(state) WHERE state='RUNNING';
"""

def load_config(path=CONFIG):
    """Refuse toute configuration qui modifierait le profil ou déplacerait les sorties."""
    import quiz_guards as quiz
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    if c.get("mode") != "economique" or c.get("simulation_only") is not True:
        raise ValueError("mode")
    video = c.get("video")
    if video != PROFILE or (quiz.WIDTH, quiz.HEIGHT) != (PROFILE["width"], PROFILE["height"]) \
            or PROFILE["fps"] * PROFILE["seconds"] != PROFILE["frames"]:
        raise ValueError("video profile")
    out = Path(c.get("output_dir", "")).resolve()
    if out != (HERE / "output").resolve():
        raise ValueError("output_dir")
    lowered = str(out).lower()
    if "onedrive" in lowered or "\\temp\\" in lowered + "\\" or "\\appdata\\" in lowered:
        raise ValueError("output_dir in Temp/OneDrive")
    if c.get("parallel_renders") != 1:
        raise ValueError("parallel_renders")
    if any(type(c.get(k)) is not bool for k in FLAGS):
        raise ValueError("security flags must be booleans")
    return c

FLAGS = ("real_render_enabled", "diagnostic_h264_enabled")

def load_flags(path=None):
    """A1 : indicateurs de sécurité. Fichier absent, illisible, clé absente ou valeur non booléenne -> False (refus)."""
    try:
        c = json.loads(Path(path or CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {k: False for k in FLAGS}
    return {k: (c.get(k) is True) for k in FLAGS}

def initialize(db):
    for sql in SCHEMA.split(";"):
        if sql.strip():
            db.execute(sql)

def enqueue(engine, label):
    """Ajoute une demande simulée en fin de file. Ne démarre rien."""
    if not isinstance(label, str) or not 0 < len(label) <= 120:
        raise ValueError("label")
    with engine.safety_tx() as db:
        now = engine.now(db)
        return db.execute("INSERT INTO eco_queue(label,profile,state,created) VALUES(?,?,'QUEUED',?)",
                          (label, json.dumps(PROFILE, sort_keys=True), now)).lastrowid

def bind_head(db, task, attempt):
    """Dans la transaction d'admission : lie la tête de file (FIFO) à la tentative. File vide : rien."""
    row = db.execute("SELECT id FROM eco_queue WHERE state='QUEUED' ORDER BY id LIMIT 1").fetchone()
    if row is None:
        return None
    db.execute("UPDATE eco_queue SET state='RUNNING',task=?,attempt=? WHERE id=? AND state='QUEUED'",
               (task, attempt, row[0]))
    return row[0]

def finish(db, attempt, state):
    if state not in ("SIMULATED_DONE", "FAILED"):
        raise ValueError("state")
    db.execute("UPDATE eco_queue SET state=? WHERE attempt=? AND state='RUNNING'", (state, attempt))

def requeue_running(db):
    """Interruption, PAUSE ou STOP : l'élément revient en tête de file, sans redémarrage automatique."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='eco_queue'").fetchone():
        db.execute("UPDATE eco_queue SET state='QUEUED',task=NULL,attempt=NULL WHERE state='RUNNING'")

def snapshot(db):
    return [tuple(r) for r in db.execute("SELECT id,label,state,task,attempt FROM eco_queue ORDER BY id")]
