"""A3b-2-CORRECTIFS C1/C2/C3 : remplacements exacts et comptés dans real_auth.py, rest_state.py, adaptive.py.
Usage : python -IB -X utf8 appliquer_correctifs.py"""
import os, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent
os.chdir(HERE.parents[1])
(HERE / "avant").mkdir(exist_ok=True)
for f in ("real_auth.py", "rest_state.py", "adaptive.py"):
    if not (HERE / "avant" / f).exists(): shutil.copy2(f, HERE / "avant" / f)

def rep(path, a, b, n=1):
    t = Path(path).read_text(encoding="utf-8"); assert t.count(a) == n, (path, a[:80], t.count(a))
    Path(path).write_text(t.replace(a, b), encoding="utf-8")

# ---- C1 : le STOP ne dépend jamais du studio -------------------------------------------------------------------------
rep("rest_state.py", "    real_auth.revoke_lots(db, reason)   # A3b-2 : tout STOP révoque les lots du studio\n",
    "    real_auth.revoke_lots_isolated(db, reason)   # A3b-2 C1 : isolé (SAVEPOINT) ; le STOP ne dépend jamais du studio\n")

NEW = '''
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
'''
t = Path("real_auth.py").read_text(encoding="utf-8"); Path("real_auth.py").write_text(t.rstrip("\n") + "\n" + NEW, encoding="utf-8")
rep("real_auth.py", "    studio_install(db)                              # A3b-2 : contrôle des déclencheurs AVANT recréation\n",
    "    studio_install_isolated(db)                     # A3b-2 : déclencheurs contrôlés AVANT recréation ; C2/C3 : isolé\n")
rep("real_auth.py", '    if engine.anchors is None:\n        raise Blocked("studio: anchors B and C required")\n',
    '    if memory_fault(engine):\n        raise Blocked("studio blocked: " + memory_fault(engine))\n'
    '    if not db.execute("SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=\'kit_approval\'").fetchone():\n'
    '        raise Blocked("studio blocked: studio not installed")\n'
    '    if engine.anchors is None:\n        raise Blocked("studio: anchors B and C required")\n')
rep("real_auth.py", '    anchor_txt, anchor_incident = anchor_summary(engine)\n    return dict(text=pin_txt + " ; " + render_txt + " ; " + anchor_txt,\n',
    '    anchor_txt, anchor_incident = anchor_summary(engine)\n    studio_txt = studio_summary(engine)          # A3b-2-CORRECTIFS : défaut du studio visible au tableau de bord\n'
    '    return dict(text=pin_txt + " ; " + render_txt + " ; " + anchor_txt + (" ; " + studio_txt if studio_txt else ""),\n')
# ---- C2 / C3 : adaptive.py -------------------------------------------------------------------------------------------
rep("adaptive.py", '        self.gate = failures.ProductionGate(str(self.root/"simulation.sqlite"),key,initialize=initialize)\n',
    '        self.gate = failures.ProductionGate(str(self.root/"simulation.sqlite"),key,initialize=initialize)\n'
    '        real_auth.studio_backup(self, initialize)   # A3b-2 C3 : copie vérifiée du journal AVANT d\'installer le studio\n')
rep("adaptive.py", "            real_auth.studio_startup(self)   # A3b-2 : reprise du répertoire, révocations ancrées, concordance\n",
    "            try:                             # A3b-2 C2 : SEUL le studio est isolé ; anchor_check.startup reste au-dessus\n"
    "                real_auth.studio_startup(self)\n"
    "            except Exception as error:\n"
    "                real_auth.studio_startup_failed(self, error)\n")
print("ok")
