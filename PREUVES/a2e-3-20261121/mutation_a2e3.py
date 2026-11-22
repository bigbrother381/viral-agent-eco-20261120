"""Tests par MUTATION de la phase A2e-3 : chaque mutation modifie EN MÉMOIRE le texte réel de checked(), la règle
d'usage unique ou l'encodeur (aucun fichier modifié), puis relance des tests ciblés ; au moins un doit échouer.
Usage : python -IBS -X utf8 mutation_a2e3.py <copie>"""
import inspect, io, sys, textwrap, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import adaptive, real_auth
import test_a2e3 as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def mutated_checked(pairs):
    src = textwrap.dedent(inspect.getsource(adaptive.checked))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable : {a!r}")
        src = src.replace(a, b)
    ns = {}; exec(compile(src, "<mutation checked>", "exec"), adaptive.__dict__, ns)
    return [patch.object(adaptive, "checked", ns["checked"]), patch.object(T, "checked", ns["checked"])]

orig_loader = T.load_encoder
def loader_ignoring_allocation():
    mod = orig_loader()
    src = textwrap.dedent(inspect.getsource(mod.real_entry))
    for a in ('resource_stop(folder,"allocation","échec d\'allocation mémoire (encodage)")',
              'resource_stop(folder,"allocation","E_OUTOFMEMORY (encodage)")'):
        if a not in src: raise SystemExit("motif introuvable : " + a)
        src = src.replace(a, "pass")
    ns = {}; exec(compile(src, "<mutation real_entry>", "exec"), mod.__dict__, ns)
    mod.real_entry = ns["real_entry"]
    return mod

MUTATIONS = [
  ("Arrêt CPU réintroduit pendant l'encodage", lambda: mutated_checked([
        ('        if s.ram<p["ram_critical_bytes"]:',
         '        if s.cpu>=p["cpu_limit"]:\n            raise rest.ResourcePause("CPU (encodage)")\n        if s.ram<p["ram_critical_bytes"]:')]),
     ["Checked.test_c01_cpu", "Encoding.test_e01_cpu_disk_and_ram_400_continue_ram_250_stops_cleanly"]),
  ("Arrêt RAM critique supprimé", lambda: mutated_checked([('if s.ram<p["ram_critical_bytes"]:', "if False:")]),
     ["Checked.test_c04_ram", "Encoding.test_e01_cpu_disk_and_ram_400_continue_ram_250_stops_cleanly",
      "Encoder.test_n01_checkpoint_encoding_phase"]),
  ("Réserve d'espace disque supprimée", lambda: mutated_checked([("if s.free<need:", "if False:"),
        ('if s.free<p["free_disk_floor_bytes"]:', "if False:")]),
     ["Checked.test_c05_disk_space_reserve", "Encoding.test_e02_disk_reserve_threatened_during_encoding_stops",
      "Encoder.test_n02_checkpoint_disk_reserve_and_stop_signal"]),
  ("Usage unique supprimé", lambda: [patch.object(real_auth, "CHECKS", [c for c in real_auth.CHECKS if c[0] != "state"]),
        patch.object(real_auth, "_mark_consumed", lambda db, th: 1)],
     ["Replay.test_a01_replayed_token_refused_even_after_5_minutes"]),
  ("Échec d'allocation ignoré", lambda: [patch.object(T, "load_encoder", loader_ignoring_allocation)],
     ["Encoder.test_n03_allocation_failure_clean_stop"]),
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
