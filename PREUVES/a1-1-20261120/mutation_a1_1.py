"""Tests par MUTATION de la phase A1.1 : chaque mutation retire UNE nouvelle vérification EN MÉMOIRE (aucun fichier
modifié), puis relance des tests ciblés ; au moins un doit échouer. Usage : python -IBS -X utf8 mutation_a1_1.py <copie>"""
import contextlib, io, sys, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import adaptive, real_auth
import test_a1_1 as T, test_a1_auth as A

def run(names):
    suite = unittest.TestSuite()
    for n in names:
        mod, _, rest = n.partition(":")
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(rest, T if mod == "a11" else A))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def resume_without_consumption(self, token, attempt):
    from stop_lab import synthetic_confirmation
    with self.gate.connection() as db: _, epoch = self.gate.state(db)
    return self.gate.resume(synthetic_confirmation(self.gate.key, "REPRISE", epoch, {"restart_jobs": False}))

orig_status = real_auth.pin_store_status
MUTATIONS = [
  ("Contrôle nommé « pin_store » retiré", lambda: [patch.object(real_auth, "CHECKS", [c for c in real_auth.CHECKS if c[0] != "pin_store"])],
     ["a11:H1PinStore.test_h06_consumption_refused_by_pin_store_check"]),
  ("Registre du fichier du PIN ignoré (autorisation et réarmement)", lambda: [patch.object(real_auth, "require_pin_store", lambda e: None)],
     ["a11:H1PinStore.test_h01_deleted_store_refuses_everything_and_set_cannot_recreate", "a11:H1PinStore.test_h02_modified_store_refuses_authorization_rearm_and_consumption", "a11:M2Rearm.test_r02_arm_refused_when_locked_or_store_bad"]),
  ("Modification du fichier non détectée", lambda: [patch.object(real_auth, "pin_store_status", lambda e, db: None if orig_status(e, db) == "modified" else orig_status(e, db))],
     ["a11:H1PinStore.test_h02_modified_store_refuses_authorization_rearm_and_consumption", "a11:M2Rearm.test_r02_arm_refused_when_locked_or_store_bad"]),
  ("« set » autorisé après qu'un PIN a existé / sur fichier non enregistré", lambda: [patch.object(real_auth, "_check_set_allowed", lambda e: None)],
     ["a11:H1PinStore.test_h01_deleted_store_refuses_everything_and_set_cannot_recreate", "a11:H1PinStore.test_h03_unregistered_store_refused"]),
  ("Incident non journalisé", lambda: [patch.object(real_auth, "_log", lambda *a, **k: None)],
     ["a11:H1PinStore.test_h01_deleted_store_refuses_everything_and_set_cannot_recreate"]),
  ("Changement de real_render_enabled non journalisé", lambda: [patch.object(real_auth, "watch_settings", lambda e: (0, 0))],
     ["a11:H1PinStore.test_h05_history_displayed_without_secret"]),
  ("Vérification non exclusive", lambda: [patch.object(real_auth, "_exclusive", contextlib.nullcontext)],
     ["a11:M1Exclusive.test_m01_ten_simultaneous_wrong_pins_at_most_three_verifications"]),
  ("Essai non réservé avant scrypt", lambda: [patch.object(real_auth, "_reserve_attempt", lambda e: None)],
     ["a11:M1Exclusive.test_m01_ten_simultaneous_wrong_pins_at_most_three_verifications", "a11:M1Exclusive.test_m02_correct_pin_after_lock_refused_without_verification"]),
  ("Un PIN correct débloque", lambda: [patch.object(real_auth, "NEVER_UNLOCK_BY_CORRECT_PIN", False)],
     ["a11:M1Exclusive.test_m03_correct_pin_never_unlocks_even_if_lock_appears_during_verification"]),
  ("Échec du réarmement du PIN sans nouveau délai", lambda: [patch.object(real_auth, "RESET_FAILURE_RESTARTS_DELAY", False)],
     ["a1:PinAndController.test_t03_three_wrong_pins_lock_survives_restart_reset_only_by_tool"]),
  ("Réarmement sans vérification du PIN", lambda: [patch.object(real_auth, "verify_owner_pin", lambda e, p: None)],
     ["a11:M2Rearm.test_r01_arm_refusals_and_success_without_autostart", "a11:M1Exclusive.test_m04_counter_reset_only_after_correct_unlocked"]),
  ("Absence de PIN acceptée (nouvel emplacement : registre)", lambda: [
        patch.object(real_auth, "require_pin_store", lambda e: None),
        patch.object(real_auth.owner_pin, "load", lambda p=None: {"salt": "0" * 32, "hash": "0" * 64}),
        patch.object(real_auth.owner_pin, "verify", lambda r, p: True)],
     ["a1:PinAndController.test_t01_no_pin_configured_refused"]),
  ("Réarmement sans consommer l'autorisation « arm »", lambda: [patch.object(adaptive.Engine, "rearm", resume_without_consumption)],
     ["a11:M2Rearm.test_r03_rearm_requires_valid_arm_grant"]),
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
