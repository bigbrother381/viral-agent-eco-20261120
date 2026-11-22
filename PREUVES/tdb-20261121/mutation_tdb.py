"""Tests par MUTATION du tableau de bord : chaque mutation modifie EN MÉMOIRE le texte réel d'une méthode de
tableau_de_bord (aucun fichier modifié), puis relance des tests ciblés ; au moins un doit échouer.
Usage : python -IBS -X utf8 mutation_tdb.py <copie>"""
import inspect, io, sys, textwrap, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import tableau_de_bord as TDB
import test_tableau_de_bord as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def mutated(cls, name, pairs):
    src = textwrap.dedent(inspect.getsource(getattr(cls, name)))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {name} : {a!r}")
        src = src.replace(a, b)
    ns = {}; exec(compile(src, f"<mutation {name}>", "exec"), TDB.__dict__, ns)
    return [patch.object(cls, name, ns[name])]

MUTATIONS = [
  ("Indicateur jamais remis à false en fin d'essai",
     lambda: mutated(TDB.Centre, "_run", [("self.set_flag(False)", "None")]),
     ["Start.test_t01_full_path_flag_true_only_during_render_then_false", "Stop.test_s01_stop_at_each_step"]),
  ("Indicateur mis à true AVANT la vérification du PIN",
     lambda: mutated(TDB.Centre, "_run", [("real_auth.verify_owner_pin(self.engine, pin)",
                                           "self.set_flag(True); real_auth.verify_owner_pin(self.engine, pin)")]),
     ["Start.test_t02_wrong_rearm_pin_flag_never_true"]),
  ("Fermeture sans remise à false ni ARRÊTER",
     lambda: mutated(TDB.Centre, "close", [("self.set_flag(False)", "None"),
                                           ("self.stop().join(timeout)", "None")])
             + mutated(TDB.Centre, "_run", [("self.set_flag(False)", "None")]),
     ["Interface.test_u03_responsive_during_simulated_render_and_close_resets_flag",
      "Interface.test_u01_open_buttons_tooltips_params_close"]),
  ("Simple confirmation suffisante pour SUPPRIMER",
     lambda: mutated(TDB.Centre, "delete", [("not (confirm1 and confirm2)", "not confirm1")]),
     ["Library.test_l02_delete_double_confirmation_recycle_bin_only",
      "Interface.test_u04_library_buttons_delete_with_double_confirmation"]),
  ("Dossier de preuve d894548 supprimable",
     lambda: mutated(TDB.Centre, "safe_to_delete", [("folder in PROTECTED_FOLDERS", "False")]),
     ["Library.test_l03_delete_refused_on_protected_paths"]),
  ("Suppression définitive (sans FOF_ALLOWUNDO)",
     lambda: [patch.object(TDB, "RECYCLE_FLAGS", TDB.RECYCLE_FLAGS & ~TDB.FOF_ALLOWUNDO)],
     ["Library.test_l04_recycle_uses_shfileoperation_allowundo"]),
  ("PIN affiché en clair dans la fenêtre",
     lambda: mutated(TDB.Dashboard, "_show_pin_dialog", [('show="*"', 'show=""')]),
     ["Interface.test_u02_pin_dialog_masked_never_shown"]),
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
