"""Tests par MUTATION de la phase A1.2b : chaque mutation retire ou inverse UN contrôle EN MÉMOIRE (aucun fichier
modifié), puis relance des tests ciblés ; au moins un doit échouer. Usage : python -IBS -X utf8 mutation_a1_2b.py <copie>"""
import io, sys, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import anchors, owner_pin, real_auth, recovery, recovery_code
import test_a1_2b as T
import re

def run(names):
    suite = unittest.TestSuite()
    for n in names:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

orig_require, orig_assess, orig_parse = anchors.require, anchors.assess, recovery_code.parse
def skip_where(point):
    def require(engine, where, allow=()):
        return None if where == point else orig_require(engine, where, allow)
    return lambda: [patch.object(anchors, "require", require)]

def journal_before_pending(engine, st, journal_fn, *, label):        # ordre inversé : e) avant d)
    with engine.safety_tx() as db:
        journal_fn(db); anchors.write_journal_state(engine, db, st)
    anchors.checkpoint("d")
    a = engine.anchors
    if a is not None:
        a.b.write(dict(anchors._b_base(engine), current=anchors._state(st), pending=None))
        a.c.append(anchors._entry(st, "confirmed", []))
    anchors.checkpoint("e"); anchors.checkpoint("f")

def confirm_before_journal(engine, st, journal_fn, *, label):        # ordre inversé : f) avant e)
    a = engine.anchors
    if a is not None:
        a.b.write(dict(anchors._b_base(engine), current=anchors._state(st), pending=None))
        a.c.append(anchors._entry(st, "confirmed", []))
    anchors.checkpoint("d")
    with engine.safety_tx() as db:
        journal_fn(db); anchors.write_journal_state(engine, db, st)
    anchors.checkpoint("e"); anchors.checkpoint("f")

def assess_no_rollback(engine, db):
    out = orig_assess(engine, db)
    if out["status"] == "rollback": out["status"] = None
    return out

def parse_without_check(text):                                      # faute de frappe non détectée
    t = recovery_code._normalize_text(text)
    value = 0
    for ch in t[:recovery_code.BODY]: value = (value << 5) | recovery_code._INDEX[ch]
    return (value & ((1 << 128) - 1)).to_bytes(16, "big")

MUTATIONS = [
  ("Contrôle nommé « anchors » retiré de CHECKS (consommation)",
     lambda: [patch.object(real_auth, "CHECKS", [c for c in real_auth.CHECKS if c[0] != "anchors"])],
     ["ControlPoints.test_p03_consume_check", "Anchoring.test_a03_C_unavailable_blocks_everything_including_issued_grant"]),
  ("« anchors » retiré de verify_owner_pin", skip_where("verify"), ["ControlPoints.test_p01_verify"]),
  ("« anchors » retiré de real_auth.issue", skip_where("issue"), ["ControlPoints.test_p02_issue"]),
  ("« anchors » retiré de rearm", skip_where("rearm"), ["ControlPoints.test_p04_rearm"]),
  ("« anchors » retiré de inspect_h264", skip_where("diagnostic"), ["ControlPoints.test_p06_inspect_h264"]),
  ("« anchors » retiré de reset-lock", skip_where("reset-lock"), ["ControlPoints.test_p09_reset_lock"]),
  ("« anchors » retiré de cadence_admit", lambda: [patch.object(anchors, "require_db", lambda e, db, w: None)],
     ["ControlPoints.test_p05_cadence_admit"]),
  ("« anchors » retiré du démarrage du moteur", lambda: [patch.object(anchors, "startup", lambda e: None)],
     ["ControlPoints.test_p08_engine_startup"]),
  ("« anchors » retiré de _check_set_allowed (R3)", lambda: [patch.object(anchors, "set_allowed", lambda e, d=None: None)],
     ["ControlPoints.test_p07_check_set_allowed", "Install.test_s03_fresh_journal_with_existing_anchor_is_never_a_first_install",
      "Install.test_s06_declared_reinstall"]),
  ("Ordre inversé : journal avant l'attente dans B et C", lambda: [patch.object(anchors, "apply_change", journal_before_pending)],
     ["Interruptions.test_x01_cut_before_journal_old_code_stays_valid"]),
  ("Ordre inversé : confirmation B et C avant le journal", lambda: [patch.object(anchors, "apply_change", confirm_before_journal)],
     ["Interruptions.test_x01_cut_before_journal_old_code_stays_valid"]),
  ("Réconciliation au démarrage retirée", lambda: [patch.object(anchors, "reconcile", lambda e: None)],
     ["Interruptions.test_x01_cut_before_journal_old_code_stays_valid",
      "Interruptions.test_x02_cut_after_journal_new_code_valid_anchors_finished"]),
  ("Comparaison de génération de l'acquittement retirée", lambda: [patch.object(recovery, "_generation_matches", lambda j, p: True)],
     ["Anchoring.test_a04_acknowledge_rules", "Anchoring.test_a05_restored_old_B_journal_pin_after_flood_caught_by_paper_generation"]),
  ("Retour en arrière non détecté", lambda: [patch.object(anchors, "assess", assess_no_rollback)],
     ["Anchoring.test_a01_sequence_rollback_detected_never_acknowledged"]),
  ("Référence à deux sources retirée (fausse entrée C suffit)", lambda: [patch.object(recovery, "_reference", lambda info: info["top"])],
     ["Anchoring.test_a06_fake_C_entries_denial_of_service_never_bypass"]),
  ("Essai de reprise non réservé avant scrypt", lambda: [patch.object(recovery, "_reserve", lambda e: None)],
     ["Recovery.test_r06_ten_simultaneous_wrong_codes_at_most_three_scrypt"]),
  ("Délais progressifs supprimés (toujours 15 min)", lambda: [patch.object(recovery, "DELAYS", (900, 900, 900))],
     ["Recovery.test_r05_progressive_delays_15min_1h_4h_and_decay"]),
  ("Délai de 900 s entre start et finish retiré", lambda: [patch.object(recovery, "START_DELAY_SECONDS", 0)],
     ["Recovery.test_r01_full_recovery_effects"]),
  ("Expiration de la demande retirée", lambda: [patch.object(recovery, "REQUEST_TTL_SECONDS", 10**9)],
     ["Recovery.test_r03_foreign_unknown_expired_requests_refused"]),
  ("Liaison de la demande (rejeu, étrangère) retirée", lambda: [patch.object(recovery, "_request_valid", lambda r, t, b: r is not None)],
     ["Recovery.test_r02_single_use_and_replay", "Recovery.test_r03_foreign_unknown_expired_requests_refused"]),
  ("Action intermédiaire sans annulation", lambda: [patch.object(anchors, "cancel_request", lambda e, db, r: 0)],
     ["Recovery.test_r04_intermediate_action_cancels_request_visible_incident"]),
  ("Indicateurs non remis à false après reprise", lambda: [patch.object(recovery, "_flags_false", lambda e: None)],
     ["Recovery.test_r01_full_recovery_effects"]),
  ("PIN de 6 chiffres accepté à la création", lambda: [patch.object(owner_pin, "CREATE_RE", re.compile(r"[0-9]{6,12}"))],
     ["Install.test_s05_pin_shorter_than_10_refused_at_creation"]),
  ("Faute de frappe comptée (contrôle retiré)", lambda: [patch.object(recovery_code, "parse", parse_without_check)],
     ["Code.test_c02_typo_refused_without_counting_or_scrypt"]),
  ("Recopie des groupes 3 et 6 non vérifiée", lambda: [patch.object(recovery_code, "show_and_confirm", lambda *a: None)],
     ["Install.test_s02_copy_not_confirmed_nothing_written"]),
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
