"""Tests par MUTATION de la phase A2b (security_status.py) : chaque mutation modifie l'outil EN MÉMOIRE (aucun fichier
modifié), puis relance des tests ciblés ; au moins un doit échouer. Usage : python -IBS -X utf8 mutation_a2b.py <copie>"""
import io, sqlite3, sys, types, unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import anchors, real_auth
import security_status as SS
import test_a2b as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def open_rw(path):                                    # écriture autorisée : base ouverte en lecture-écriture
    path = Path(path)
    if not path.is_file(): raise FileNotFoundError("journal absent")
    db = sqlite3.connect(str(path), timeout=1); db.row_factory = sqlite3.Row; return db
def security_db_writes(db):                           # … et tables de sécurité créées dans la VRAIE base
    real_auth.initialize(db); db.commit(); return db, True

orig_collect = SS.collect
def collect_with_startup(root, pin_store, settings, b, c):   # « startup » : renouvelle C comme anchors.startup
    s = orig_collect(root, pin_store, settings, b, c)
    if s["status"] is None and s["J"]:
        c.append(dict(s["J"], status="confirmed", anomalies=[]))
    return s

orig_render = SS.render
def render_with_hash(s):
    lines, code = orig_render(s)
    if s["J"]: lines = lines + ["empreinte du code de secours : " + s["J"]["recovery"]["hash"]]
    return lines, code

def flags_via_watch_settings(settings):
    return real_auth.watch_settings(types.SimpleNamespace(settings=Path(settings)))   # exige un moteur (écriture)

MUTATIONS = [
  ("Écriture autorisée (base en lecture-écriture, tables créées)", lambda: [patch.object(SS, "open_ro", open_rw),
        patch.object(SS, "security_db", security_db_writes)],
     ["Status.test_s06_journal_without_security_tables_untouched", "Status.test_s01_conform_writes_nothing_controller_open"]),
  ("Appel de startup / reconcile (ajout dans C)", lambda: [patch.object(SS, "collect", collect_with_startup)],
     ["Status.test_s01_conform_writes_nothing_controller_open"]),
  ("Affichage de l'empreinte", lambda: [patch.object(SS, "render", render_with_hash)],
     ["Status.test_s02_no_secret_displayed"]),
  ("Indicateurs lus par watch_settings", lambda: [patch.object(SS, "flags", flags_via_watch_settings)],
     ["Status.test_s01_conform_writes_nothing_controller_open"]),
]
results = []
for label, mk, names in MUTATIONS:
    with ExitStack() as st:
        for p in mk(): st.enter_context(p)
        r = run(names)
    caught = len(r.failures) + len(r.errors)
    results.append(caught)
    print(f"{'DETECTEE ' if caught else 'NON DETECTEE'}  {caught}/{r.testsRun}  {label}", flush=True)
print(f"BILAN : {sum(1 for c in results if c)}/{len(results)} mutations détectées")
