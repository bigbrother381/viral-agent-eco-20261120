"""Tests par MUTATION de la phase A2e-2 (render_once.py) : chaque mutation modifie EN MÉMOIRE le texte d'une fonction
réelle (aucun fichier modifié), puis relance des tests ciblés ; au moins un doit échouer.
Usage : python -IBS -X utf8 mutation_a2e2.py <copie>"""
import inspect, io, sys, textwrap, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import render_once as RO
import test_a2e2 as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def mutate(name, pairs):
    src = textwrap.dedent(inspect.getsource(getattr(RO, name)))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {name} : {a!r}")
        src = src.replace(a, b)
    ns = {}
    exec(compile(src, f"<mutation {name}>", "exec"), RO.__dict__, ns)
    return patch.object(RO, name, ns[name])

MUTATIONS = [
  ("Réarmement sauté", lambda: [mutate("run", [
        ("token, attempt = engine.issue_arm_grant(pin)", "token = attempt = None"),
        ("engine.rearm(token, attempt)", "pass")])],
     ["Order.test_a01_full_path_exact_order_one_render"]),
  ("Autorisation sautée", lambda: [mutate("run", [
        ("token, attempt = engine.issue_render_grant(pin, cid=cid, manifest=quiz.MANIFEST_SHA)",
         'token, attempt = "0" * 64, "0" * 32')])],
     ["Order.test_a01_full_path_exact_order_one_render"]),
  ("Indicateur real_render_enabled ignoré", lambda: [mutate("preflight", [
        ('if not eco_mode.load_flags(engine.settings)["real_render_enabled"]:', "if False:")])],
     ["Preflight.test_p01_flag_false"]),
  ("RAM ignorée", lambda: [patch.object(RO, "wait_resources", lambda *a: True)],
     ["Resources.test_r01_ram_too_low_for_10_minutes"]),
  ("real_render_enabled non remis à false", lambda: [patch.object(RO, "reset_flags", lambda engine: None)],
     ["Order.test_a01_full_path_exact_order_one_render", "Flags.test_f01_reset_in_every_outcome"]),
  ("PIN affiché", lambda: [mutate("run", [
        ('pin = ask_pin(ui, "PIN (réarmement) : ")                                 # 2)',
         'pin = ask_pin(ui, "PIN (réarmement) : "); ui.print("PIN saisi : " + pin)')])],
     ["Order.test_a01_full_path_exact_order_one_render"]),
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
