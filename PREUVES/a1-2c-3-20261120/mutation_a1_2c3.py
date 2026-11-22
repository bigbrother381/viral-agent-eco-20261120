"""Tests par MUTATION de la phase A1.2c-3 : chaque mutation modifie EN MÉMOIRE le texte d'une méthode réelle de
WindowsEventLog (aucun fichier modifié), puis relance des tests ciblés ; au moins un doit échouer.
Usage : python -IBS -X utf8 mutation_a1_2c3.py <copie>"""
import inspect, io, sys, textwrap, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import eventlog_anchor as EL
import test_a1_2c3 as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def mutate(name, pairs):
    src = textwrap.dedent(inspect.getsource(getattr(EL.WindowsEventLog, name)))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {name} : {a!r}")
        src = src.replace(a, b)
    ns = {}
    exec(compile(src, f"<mutation {name}>", "exec"), EL.__dict__, ns)
    return patch.object(EL.WindowsEventLog, name, ns[name])

MUTATIONS = [
  ("Vérification de continuité supprimée", lambda: [patch.object(EL, "continuity_ok", lambda *a: True)],
     ["Cache.test_c05_last_record_replaced_detected", "Cache.test_c10_equivalence_random_sequences"]),
  ("Recul du plus ancien ignoré", lambda: [mutate("_read_once", [('oldest != c["oldest"]', 'oldest > c["oldest"]')])],
     ["Cache.test_c04c_oldest_recedes_full_read_even_if_last_record_identical"]),
  ("Effacement ignoré (journal vide, plus récent qui recule)", lambda: [mutate("_read_once", [
        ('count == 0 or ', ''), ('if newest < c["newest"]:', 'if False:')])],
     ["Cache.test_c04_clear_full_read_empty_result", "Cache.test_c04b_newest_recedes_full_read"]),
  ("Entrées disparues conservées", lambda: [mutate("_full", [
        ('viral=self._viral(frames))', 'viral=((self._cache or {}).get("viral") or []) + self._viral(frames))')])],
     ["Cache.test_c03_rotation_full_read_vanished_entries_absent", "Cache.test_c10_equivalence_random_sequences"]),
  ("Nouvel essai supprimé", lambda: [mutate("read", [('for attempt in (1, 2):', 'for attempt in (1,):')])],
     ["Cache.test_c07_billel_condition_2_transient_error_one_retry_fresh_result"]),
  ("Cache non vidé après erreur", lambda: [mutate("read", [
        ("self._cache = None                     # VIDÉ immédiatement : jamais d'ancien résultat", 'pass')])],
     ["Cache.test_c08_billel_condition_2_two_errors_none_cache_emptied_never_old_result",
      "EndToEnd.test_x03_two_read_errors_block_everything_no_old_cache"]),
  ("Ancien cache renvoyé après échec", lambda: [mutate("read", [
        ('    with self._lock:', '    backup = self._cache\n    with self._lock:'),
        ('return None                                    # deux échecs : « C indisponible »',
         'return decode_entries(backup["viral"]) if backup else None')])],
     ["Cache.test_c08_billel_condition_2_two_errors_none_cache_emptied_never_old_result",
      "EndToEnd.test_x03_two_read_errors_block_everything_no_old_cache"]),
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
