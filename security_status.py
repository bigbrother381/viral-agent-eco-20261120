"""A2b — État de sécurité de VIRAL AGENT, en LECTURE SEULE STRICTE.

Usage : python -IBS security_status.py console-locale        (tout autre essai est refusé)
Codes de sortie : 0 conforme · 1 bloquant · 2 erreur de lecture ou usage refusé.

Pourquoi un outil séparé : ouvrir le moteur (Engine) ÉCRIT dans le journal (tables, interrupt_all, watch_settings,
anchors.startup qui réconcilie B et ajoute dans C) et configure_pin.main() arme les ancres réelles. Ici :
- base SQLite ouverte en LECTURE SEULE (URI file:…?mode=ro) ; aucun Engine ; aucun verrou du contrôleur
  (fonctionne même contrôleur ouvert) ; une base sans tables de sécurité est évaluée sur une base vide EN MÉMOIRE ;
- ancre B : anchors.ReadOnlyAnchorB (lecture seule, SANS armement, aucun dossier créé) ;
- ancre C : WindowsEventLog.read() uniquement ; append() n'est jamais appelé ;
- calcul : anchors.assess() (pur : aucun record_incident, aucun reconcile, aucun startup), real_auth.pin_store_status,
  indicateurs par eco_mode.load_flags (PAS watch_settings).
Jamais affiché : PIN, sel, empreinte scrypt, enregistrement du code de secours, jeton, contenu de owner_pin.json,
identifiant d'installation complet, message brut du Journal. Le fichier du PIN n'est lu que pour son SHA-256.
Usage réel réservé à Billel ou à un auditeur sur mission explicite (REGLES-VIRAL-AGENT.md).
LIMITE : l'outil constate un état ; il ne protège rien (DÉTECTION, pas PROTECTION).
"""
import datetime
from pathlib import Path
import sqlite3
import sys
import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ESSAI = "console-locale"

STATUS_TEXT = {
    None: "conforme",
    "no install": "aucune installation de sécurité",
    "unanchored": "installation sans ancres",
    "anchors not configured": "ancres non configurées pour une installation ancrée",
    "journal reset": "journal réinitialisé alors qu'une installation existe",
    "rollback": "RETOUR EN ARRIÈRE détecté",
    "divergence": "divergence entre le journal et les ancres",
    "C unavailable": "ancre C (Journal d'événements) indisponible",
    "B missing": "ancre B absente",
    "anchors lost": "ancres B et C absentes",
    "mixed": "modification interrompue non résolue",
}

def open_ro(path):
    """Connexion SQLite en LECTURE SEULE. Échec -> exception (code 2)."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError("journal absent")
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=1)
    db.row_factory = sqlite3.Row
    return db

def security_db(db):
    """La base si elle contient les tables de sécurité ; sinon une base VIDE en mémoire (jamais la vraie)."""
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if {"security_install", "recovery_registry", "anchor_incident", "pin_registry", "pin_guard"} <= names:
        return db, True
    import real_auth
    mem = sqlite3.connect(":memory:"); mem.row_factory = sqlite3.Row
    real_auth.initialize(mem)
    return mem, False

def flags(settings):
    import eco_mode
    return eco_mode.load_flags(settings)

def _date(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M") if ts else "?"

def collect(root, pin_store, settings, b_anchor, c_anchor):
    import anchors, real_auth
    shim = types.SimpleNamespace(anchors=anchors.Anchors(b_anchor, c_anchor), pin_store=Path(pin_store))
    db = open_ro(Path(root) / "simulation.sqlite")
    try:
        sdb, has_tables = security_db(db)
        info = anchors.assess(shim, sdb)                         # pur : aucune écriture
        store = real_auth.pin_store_status(shim, sdb)            # lit le fichier du PIN pour son SHA-256 seulement
        reg = sdb.execute("SELECT existed,configured_at FROM pin_registry WHERE id=1").fetchone()
        guard = sdb.execute("SELECT locked FROM pin_guard WHERE id=1").fetchone()
        incidents = [r[0] for r in sdb.execute("SELECT DISTINCT kind FROM anchor_incident WHERE treated=0 ORDER BY kind")]
    finally:
        db.close()
    entries = c_anchor.read()
    states = [e for e in (entries or []) if isinstance(e, dict) and type(e.get("generation")) is int]
    last = states[-1] if states else None
    top = info.get("top")
    return dict(status=info["status"], has_tables=has_tables, store=store,
                configured=bool(reg and reg["existed"]), configured_at=reg["configured_at"] if reg else None,
                locked=bool(guard and guard["locked"]), J=info["J"], top=top,
                c_count=None if entries is None else len(entries),
                c_last=None if last is None else (last["generation"], last.get("sequence")),
                incidents=incidents, flags=flags(settings))

def render(s):
    import anchors
    J = s["J"]
    lines = [
        "VIRAL AGENT — état de sécurité (lecture seule)",
        f"PIN configuré : {'oui, le ' + _date(s['configured_at']) if s['configured'] else 'non'}",
        f"PIN bloqué : {'oui' if s['locked'] else 'non'}",
        "Fichier du PIN conforme au journal : " + {None: "oui", "not configured": "sans objet (aucun PIN)",
            "absent": "NON (absent)", "modified": "NON (modifié)", "unregistered": "NON (non enregistré)"}[s["store"]],
        f"Ancres : {STATUS_TEXT.get(s['status'], s['status'])}",
        f"Génération : {J['generation'] if J else '—'} ; installation : {J['install'][:8] + '…' if J else '—'}",
        "Ancre C : " + ("illisible" if s["c_count"] is None else f"{s['c_count']} entrée(s) « ViralAgent »")
            + ("" if not s["c_last"] else f" ; dernière : génération {s['c_last'][0]}, séquence {s['c_last'][1]}"),
        "Incidents ouverts : " + (", ".join(s["incidents"]) if s["incidents"] else "aucun"),
        f"real_render_enabled : {s['flags']['real_render_enabled']} ; diagnostic_h264_enabled : {s['flags']['diagnostic_h264_enabled']}",
    ]
    if not s["has_tables"]:
        lines += ["Journal sans tables de sécurité (aucune installation enregistrée)."]
    blocking = (s["status"] in anchors.BLOCKING or s["store"] in ("absent", "modified", "unregistered") or s["locked"])
    lines += ["RÉSULTAT : " + ("BLOQUANT" if blocking else "conforme")]
    return lines, (1 if blocking else 0)

def main(argv, *, root=None, pin_store=None, settings=None, b_anchor=None, c_anchor=None, out=print):
    """Les paramètres nommés ne servent qu'aux tests (données de TEST injectées)."""
    if len(argv) != 1 or argv[0] != ESSAI:
        out("Usage : python -IBS security_status.py console-locale (tout autre essai est refusé)")
        return 2
    try:
        import anchors, owner_pin, eco_mode
        if b_anchor is None:
            b_anchor = anchors.ReadOnlyAnchorB(anchors.REAL_B_DIR / ESSAI / "anchor-b.json")
        if c_anchor is None:
            import eventlog_anchor
            c_anchor = eventlog_anchor.WindowsEventLog()
        s = collect(root or HERE / "essais" / ESSAI, pin_store or owner_pin.DEFAULT_STORE, settings or eco_mode.CONFIG,
                    b_anchor, c_anchor)
    except Exception as error:
        out(f"ERREUR DE LECTURE : {type(error).__name__}")
        return 2
    lines, code = render(s)
    for line in lines:
        out(line)
    return code

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
