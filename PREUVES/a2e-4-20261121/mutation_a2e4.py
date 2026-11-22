"""Tests par MUTATION A2e-4 : chaque mutation modifie EN MÉMOIRE le texte réel d'une fonction (aucun fichier modifié),
puis relance des tests ciblés de test_a2e4 ; au moins un doit échouer. Usage : python -IBS -X utf8 mutation_a2e4.py <copie>"""
import inspect, io, sys, textwrap, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import adaptive
import rest_state as rest
import tableau_de_bord as TDB
import test_a2e4 as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)   # setUpModule (garde) lancé par la suite
    if r.testsRun == 0: raise SystemExit("aucun test exécuté : mutation non évaluée")
    return r

def compiled(obj, pairs, module):
    src = textwrap.dedent(inspect.getsource(obj))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {obj.__name__} : {a!r}")
        src = src.replace(a, b)
    ns = {}; exec(compile(src, f"<mutation {obj.__name__}>", "exec"), module.__dict__, ns)
    return ns[obj.__name__]

def mutated_policy(pairs):
    fn = compiled(adaptive.policy, pairs, adaptive)
    return [patch.object(adaptive, "policy", fn), patch.object(T, "policy", fn)]

def mutated_method(cls, name, pairs, module):
    return [patch.object(cls, name, compiled(getattr(cls, name), pairs, module))]

MUTATIONS = [
  ("Point 1 : bornes 6..24 remises", lambda: mutated_policy([('("hours_between_cycles",0,24)', '("hours_between_cycles",6,24)')]),
     ["Validator.test_v01_bounds", "Validator.test_v03_policy_file_values"]),
  ("Point 1 : bornes 1..4 remises", lambda: mutated_policy([('("cycles_per_day",1,12)', '("cycles_per_day",1,4)')]),
     ["Validator.test_v01_bounds", "Validator.test_v03_policy_file_values"]),
  ("Point 1 : plafond cycles_per_day supprimé", lambda: mutated_method(adaptive.Engine, "new_cycle_in_db",
        [('recent >= self.p["cycles_per_day"] or ', "False or ")], adaptive),
     ["Cadence.test_c02_twelve_per_day_then_thirteenth_refused"]),
  ("Point 1 : stages non vérifiés", lambda: mutated_policy([('if p["stages"] != [1,5,20] or', "if False and")]),
     ["Validator.test_v02_other_limits_still_refused"]),
  ("Point 2 : cycle d'une époque précédente réutilisable", lambda: mutated_method(adaptive.Engine, "_window",
        [('or row["epoch"]!=epoch', "")], adaptive),
     ["CycleReuse.test_r01_previous_epoch_cycle_unusable_after_stop_and_rearm",
      "CycleReuse.test_r04_epoch_alone_still_refuses_a_reopened_old_cycle"]),
  ("Point 2 : cycle précédent réutilisable (fermeture ET époque ignorées)", lambda: mutated_method(adaptive.Engine, "_window",
        [('if not row or row["closed"] or row["epoch"]!=epoch:', 'if not row:')], adaptive),
     ["CycleReuse.test_r01_previous_epoch_cycle_unusable_after_stop_and_rearm"]),
  ("Point 2 : STOP ne ferme plus les cycles", lambda: [patch.object(rest, "interrupt_all", compiled(rest.interrupt_all,
        [('    db.execute("UPDATE cycle SET closed=1 WHERE closed=0")\n', '')], rest))],
     ["CycleReuse.test_r01_previous_epoch_cycle_unusable_after_stop_and_rearm"]),
  ("Pause de 6 h après END_CYCLE supprimée", lambda: mutated_method(adaptive.Engine, "new_cycle_in_db",
        [("if ended is not None and now-ended < SIX_HOURS:", "if False:")], adaptive),
     ["EndCyclePause.test_e01_six_hour_pause_after_end_cycle", "EndCyclePause.test_e03_pause_not_configurable"]),
  ("Pause après END_CYCLE rendue réglable (hours_between_cycles)", lambda: mutated_method(adaptive.Engine, "new_cycle_in_db",
        [("now-ended < SIX_HOURS", 'now-ended < self.p["hours_between_cycles"]*3600')], adaptive),
     ["EndCyclePause.test_e01_six_hour_pause_after_end_cycle", "EndCyclePause.test_e03_pause_not_configurable"]),
  ("Point 3 : remise à false au démarrage supprimée", lambda: [patch.object(TDB, "reset_flag_at_startup",
        compiled(TDB.reset_flag_at_startup, [("    recovery._flags_false(engine)\n", "")], TDB))],
     ["StartupFlag.test_i01_true_and_lock_free_becomes_false"]),
  ("Point 3 : remise à false même si déjà false (écriture inutile)", lambda: [patch.object(TDB, "reset_flag_at_startup",
        compiled(TDB.reset_flag_at_startup, [('is not True:\n        return False', 'is None:\n        return False')], TDB))],
     ["StartupFlag.test_i03_false_untouched"]),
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
