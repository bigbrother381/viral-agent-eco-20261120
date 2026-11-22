"""Tests par MUTATION de la phase A1.2c-1 (et rejeu des contrôles A1.2b) : chaque mutation retire ou modifie UN contrôle
EN MÉMOIRE (aucun fichier modifié), puis relance des tests ciblés ; au moins un doit échouer.
Usage : python -IBS -X utf8 mutation_a1_2c1.py <copie>"""
import io, json, re, sys, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import anchors, owner_pin, real_auth, recovery, recovery_code
import test_a1_2b as T2
import test_a1_2c1 as T3

def run(names):
    suite = unittest.TestSuite()
    for n in names:
        mod, _, rest = n.partition(":")
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(rest, T3 if mod == "c1" else T2))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

orig_require, orig_assess = anchors.require, anchors.assess
def skip_where(point):
    def require(engine, where, allow=()):
        return None if where == point else orig_require(engine, where, allow)
    return lambda: [patch.object(anchors, "require", require)]

def immutability_with_cancelled(db, B, entries, install):
    """Mutation : l'immuabilité s'applique AUSSI aux attentes (pending / cancelled)."""
    seen = {}
    recs = [json.loads(r["record"]) for r in db.execute("SELECT record FROM recovery_registry")]
    if B is not None: recs.append(B["recovery"])
    recs += [e["recovery"] for e in entries or [] if isinstance(e, dict) and e.get("status") in ("confirmed", "pending", "cancelled")
             and anchors.valid_state(e)]
    for rec in recs:
        c = json.dumps(rec, sort_keys=True)
        if seen.setdefault(rec["generation"], c) != c: return rec["generation"]
    return None

def journal_before_pending(engine, st, journal_fn, *, label):
    with engine.safety_tx() as db:
        journal_fn(db); anchors.write_journal_state(engine, db, st)
    anchors.checkpoint("d")
    if engine.anchors is not None:
        engine.anchors.b.write(dict(anchors._b_base(engine), current=anchors._state(st), pending=None))
        engine.anchors.c.append(anchors._entry(st, "confirmed", []))
    anchors.checkpoint("e"); anchors.checkpoint("f")

def assess_no_rollback(engine, db):
    out = orig_assess(engine, db)
    if out["status"] == "rollback": out["status"] = None
    return out

def parse_without_check(text):
    t = recovery_code._normalize_text(text); value = 0
    for ch in t[:recovery_code.BODY]: value = (value << 5) | recovery_code._INDEX[ch]
    return (value & ((1 << 128) - 1)).to_bytes(16, "big")

MUTATIONS = [
  # --- A1.2c-1 (mutations obligatoires) ---
  ("« rollback » réintroduit dans RECOVERABLE", lambda: [patch.object(anchors, "RECOVERABLE", anchors.RECOVERABLE | {"rollback"})],
     ["c1:Fakes.test_01_fake_B_C_at_N_plus_1_journal_intact", "c1:Reference.test_10_reference_requires_journal_and_two_sources"]),
  ("Contrôle J ∈ holders retiré", lambda: [patch.object(recovery, "_reference",
        lambda info: info["top"] if len(info["holders"]) >= 2 else (_ for _ in ()).throw(recovery.Blocked("fewer than two sources")))],
     ["c1:Reference.test_10_reference_requires_journal_and_two_sources"]),
  ("Immuabilité des enregistrements confirmés retirée", lambda: [patch.object(anchors, "immutable_conflict", lambda *a: None)],
     ["c1:Fakes.test_02_fake_B_C_at_N_sequence_plus_1_different_record", "c1:Fakes.test_03_same_after_C_flood"]),
  ("Immuabilité appliquée aux attentes annulées", lambda: [patch.object(anchors, "immutable_conflict", immutability_with_cancelled)],
     ["c1:PowerCut.test_05_cancelled_pending_then_another_N_plus_1_record_accepted"]),
  ("Délai de rebuild retiré", lambda: [patch.object(recovery, "REBUILD_DELAY_SECONDS", 0)],
     ["c1:Rebuild.test_07a_delay_and_restart_between_start_and_finish"]),
  ("Vérification de la génération du papier retirée", lambda: [patch.object(recovery, "_paper_generation_ok", lambda e, p: True)],
     ["c1:PowerCut.test_06_paper_N_and_N_plus_1_after_cut", "c1:Rebuild.test_07c_wrong_paper_generation_not_counted_not_consumed"]),
  ("ui=None accepté", lambda: [patch.object(anchors, "require_ui", lambda ui, *m: None)],
     ["c1:NoUI.test_09_ui_none_refused_before_any_write"]),
  ("Demande rebuild non consommée avant scrypt (rejeu possible)", lambda: [patch.object(recovery, "_rebuild_request_valid",
        lambda req, rid, top: isinstance(req, dict) and req.get("id") == rid and type(req.get("started")) is int)],
     ["c1:Rebuild.test_07b_replay_foreign_expired"]),
  ("Porte rebuild ouverte hors « journal reset » / « rollback »", lambda: [patch.object(anchors, "REBUILD_DOORS",
        anchors.REBUILD_DOORS | {"divergence"})],
     ["c1:Fakes.test_02_fake_B_C_at_N_sequence_plus_1_different_record"]),
  # --- A1.2b rejouées sur le code A1.2c-1 ---
  ("« anchors » retiré de CHECKS", lambda: [patch.object(real_auth, "CHECKS", [c for c in real_auth.CHECKS if c[0] != "anchors"])],
     ["ControlPoints.test_p03_consume_check", "Anchoring.test_a03_C_unavailable_blocks_everything_including_issued_grant"]),
  ("« anchors » retiré de verify", skip_where("verify"), ["ControlPoints.test_p01_verify"]),
  ("« anchors » retiré de issue", skip_where("issue"), ["ControlPoints.test_p02_issue"]),
  ("« anchors » retiré de rearm", skip_where("rearm"), ["ControlPoints.test_p04_rearm"]),
  ("« anchors » retiré de inspect_h264", skip_where("diagnostic"), ["ControlPoints.test_p06_inspect_h264"]),
  ("« anchors » retiré de reset-lock", skip_where("reset-lock"), ["ControlPoints.test_p09_reset_lock"]),
  ("« anchors » retiré de cadence_admit", lambda: [patch.object(anchors, "require_db", lambda e, db, w: None)],
     ["ControlPoints.test_p05_cadence_admit"]),
  ("« anchors » retiré du démarrage", lambda: [patch.object(anchors, "startup", lambda e: None)],
     ["ControlPoints.test_p08_engine_startup"]),
  ("« anchors » retiré de _check_set_allowed", lambda: [patch.object(anchors, "set_allowed", lambda e, d=None: None)],
     ["ControlPoints.test_p07_check_set_allowed", "Install.test_s06_declared_reinstall"]),
  ("Ordre inversé : journal avant l'attente B et C", lambda: [patch.object(anchors, "apply_change", journal_before_pending)],
     ["Interruptions.test_x01_cut_before_journal_old_code_stays_valid"]),
  ("Réconciliation au démarrage retirée", lambda: [patch.object(anchors, "reconcile", lambda e: None)],
     ["Interruptions.test_x01_cut_before_journal_old_code_stays_valid", "c1:Rebuild.test_07d_cut_at_each_step"]),
  ("Génération de l'acquittement non comparée", lambda: [patch.object(recovery, "_generation_matches", lambda j, p: True)],
     ["Anchoring.test_a04_acknowledge_rules", "Anchoring.test_a05_restored_old_B_journal_pin_after_flood_caught_by_paper_generation"]),
  ("Retour en arrière non détecté", lambda: [patch.object(anchors, "assess", assess_no_rollback)],
     ["Anchoring.test_a01_sequence_rollback_detected_never_acknowledged"]),
  ("Essai de reprise non réservé avant scrypt", lambda: [patch.object(recovery, "_reserve", lambda e: None)],
     ["Recovery.test_r06_ten_simultaneous_wrong_codes_at_most_three_scrypt"]),
  ("Délais progressifs supprimés", lambda: [patch.object(recovery, "DELAYS", (900, 900, 900))],
     ["Recovery.test_r05_progressive_delays_15min_1h_4h_and_decay"]),
  ("Délai de 900 s de la reprise retiré", lambda: [patch.object(recovery, "START_DELAY_SECONDS", 0)],
     ["Recovery.test_r01_full_recovery_effects"]),
  ("Expiration de la demande de reprise retirée", lambda: [patch.object(recovery, "REQUEST_TTL_SECONDS", 10**9)],
     ["Recovery.test_r03_foreign_unknown_expired_requests_refused"]),
  ("Liaison de la demande de reprise retirée", lambda: [patch.object(recovery, "_request_valid", lambda r, t, b: r is not None)],
     ["Recovery.test_r02_single_use_and_replay", "Recovery.test_r03_foreign_unknown_expired_requests_refused"]),
  ("Action intermédiaire sans annulation", lambda: [patch.object(anchors, "cancel_request", lambda e, db, r: 0)],
     ["Recovery.test_r04_intermediate_action_cancels_request_visible_incident"]),
  ("Indicateurs non remis à false", lambda: [patch.object(recovery, "_flags_false", lambda e: None)],
     ["Recovery.test_r01_full_recovery_effects"]),
  ("PIN de 6 chiffres accepté à la création", lambda: [patch.object(owner_pin, "CREATE_RE", re.compile(r"[0-9]{6,12}"))],
     ["Install.test_s05_pin_shorter_than_10_refused_at_creation"]),
  ("Faute de frappe comptée", lambda: [patch.object(recovery_code, "parse", parse_without_check)],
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
