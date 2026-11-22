"""Tests par MUTATION (phase A1) : chaque mutation retire UNE vérification EN MÉMOIRE (aucun fichier modifié),
puis relance des tests ciblés de test_a1_auth.py ; au moins un doit échouer (mutation « détectée »).
Usage : python -IBS -X utf8 mutation_a1.py <copie isolée>"""
import io, sys, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import adaptive, eco_mode, h264_native, owner_pin, quiz_guards, real_auth, worker_tree
import test_a1_auth as T

def without_check(module, name):
    return patch.object(module, "CHECKS" if module is real_auth else "TICKET_CHECKS",
                        [c for c in (real_auth.CHECKS if module is real_auth else worker_tree.TICKET_CHECKS) if c[0] != name])

A, P, D = "Admission.", "PinAndController.", "Diagnostic."
MUTATIONS = [
  ("PIN toujours accepté",            lambda: [patch.object(owner_pin, "verify", lambda r, p: True)], [P+"test_t02_wrong_pin_refused_and_counted", P+"test_t03_three_wrong_pins_lock_survives_restart_reset_only_by_tool"]),
  ("Blocage après 3 échecs retiré",   lambda: [patch.object(real_auth, "LOCK_AFTER", 10**6)], [P+"test_t03_three_wrong_pins_lock_survives_restart_reset_only_by_tool", A+"test_a10_lock_cancels_and_blocks_consumption"]),
  ("Délai de réarmement retiré",      lambda: [patch.object(real_auth, "LOCK_DELAY_SECONDS", 0)], [P+"test_t03_three_wrong_pins_lock_survives_restart_reset_only_by_tool"]),
  ("Absence de PIN acceptée",         lambda: [patch.object(owner_pin, "load", lambda p=None: {"salt": "0"*32, "hash": "0"*64}), patch.object(owner_pin, "verify", lambda r, p: True)], [P+"test_t01_no_pin_configured_refused"]),
] + [
  (f"Contrôle d'autorisation « {n} » retiré", (lambda n=n: [without_check(real_auth, n)]), [A+"test_a12_each_check_refuses_by_name", A+"test_a11_batch_job_mismatch_refused"])
  for n, _ in real_auth.CHECKS
] + [
  ("Usage unique retiré (état + marquage)", lambda: [without_check(real_auth, "state"),
        patch.object(real_auth, "_mark_consumed", lambda db, th: db.execute("UPDATE render_grant SET state='CONSUMED' WHERE token_hash=?", (th,)).rowcount)],
        [A+"test_a02_valid_admission_then_reuse_refused", A+"test_a07_two_simultaneous_requests_one_admitted"]),
  ("Annulation des autorisations retirée", lambda: [patch.object(real_auth, "cancel_all", lambda db, reason: 0)],
        [A+"test_a05_stop_between_authorization_and_launch", A+"test_a06_controller_close_cancels", P+"test_t05_panel_wrong_pin_and_good_pin_but_real_render_refused"]),
  ("real_render_enabled ignoré",      lambda: [patch.object(h264_native, "require_render_authorization", lambda settings=None: None)],
        [P+"test_t05_panel_wrong_pin_and_good_pin_but_real_render_refused"]),
  ("diagnostic_h264_enabled ignoré",  lambda: [patch.object(adaptive.eco, "load_flags", lambda path=None: {"real_render_enabled": False, "diagnostic_h264_enabled": True})],
        [P+"test_t06_diagnostic_disabled"]),
  ("RAM non vérifiée (admission et diagnostic)", lambda: [patch.object(adaptive, "checked", lambda p, s, now=None: s)],
        [A+"test_a08_low_ram_refused_without_consuming_grant_or_cadence", D+"test_d01_enabled_needs_ram_and_pin_grant"]),
  ("Cadence hors transaction d'admission", lambda: [patch.object(adaptive.Engine, "cadence_admit", lambda self, db, attempt: None)],
        [A+"test_a02_valid_admission_then_reuse_refused"]),
] + [
  (f"Contrôle de ticket « {n} » retiré", (lambda n=n: [without_check(worker_tree, n)]), [P+"test_t09_launch_tickets"])
  for n, _ in worker_tree.TICKET_CHECKS
] + [
  ("Ticket réutilisable",             lambda: [patch.object(worker_tree, "SINGLE_USE", False)], [P+"test_t09_launch_tickets"]),
  ("Ticket de test accepté pour un mode réel", lambda: [patch.object(worker_tree, "test_ticket", lambda f, m: worker_tree._issue(f, m, "test", "test"))], [P+"test_t09_launch_tickets"]),
  ("FixtureTree sans exigence de ticket", lambda: [patch.object(worker_tree, "redeem", lambda t, f, m: None)], [P+"test_t09_launch_tickets"]),
  ("Lot de 5 accepté",                lambda: [patch.object(real_auth, "A1_MAX_BATCH", 5)], [A+"test_a12_each_check_refuses_by_name", P+"test_t10_batch_closed_and_limited_to_one"]),
]

results = []
for label, mk, names in MUTATIONS:
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n, T) for n in names)
    with ExitStack() as st:
        for p in mk(): st.enter_context(p)
        r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    caught = len(r.failures) + len(r.errors)
    results.append((label, caught, r.testsRun))
    print(f"{'DETECTEE ' if caught else 'NON DETECTEE'}  {caught}/{r.testsRun}  {label}", flush=True)
print(f"BILAN : {sum(1 for _, c, _ in results if c)}/{len(results)} mutations détectées")
sys.exit(0)
