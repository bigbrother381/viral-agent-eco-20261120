"""Phase A1.1 — H1 (registre du fichier du PIN), M1 (vérification exclusive, comptage atomique), M2 (PIN au réarmement).
Hors ligne : horloge et RAM fictives, PIN de TEST aléatoire dans le dossier temporaire du test, réglages de test séparés,
création de processus de travailleur bloquée. Aucun encodeur, aucun rendu réel, aucun PIN personnel."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import secrets
import sys
import threading
import time
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_a1_auth as base
from test_a1_auth import TEST_PIN, WRONG, Base
from stop_lab import Blocked
import owner_pin
import quiz_guards as quiz
import real_auth

OTHER = "".join(secrets.choice("0123456789") for _ in range(11))

class Scrypt:
    """Compte les vérifications scrypt réelles et leur simultanéité maximale."""
    def __init__(self, delay=0.0):
        self.calls = 0; self.active = 0; self.max_active = 0; self.lock = threading.Lock(); self.delay = delay
        self.real = owner_pin._derive
    def __call__(self, pin, salt):
        with self.lock:
            self.calls += 1; self.active += 1; self.max_active = max(self.max_active, self.active)
        try:
            time.sleep(self.delay)
            return self.real(pin, salt)
        finally:
            with self.lock: self.active -= 1

class H1PinStore(Base):
    def events(self, action):
        return self.n("SELECT COUNT(*) FROM event WHERE action=?", (action,))

    def test_h01_deleted_store_refuses_everything_and_set_cannot_recreate(self):
        self.set_pin(); self.armed(); cid = self.e.new_cycle()
        self.pin_store.unlink()                                     # fichier du PIN supprimé
        with self.assertRaisesRegex(Blocked, "owner PIN store absent"): self.grant(cid)
        self.assertGreaterEqual(self.events("PIN_STORE_INCIDENT"), 1)       # incident journalisé
        with self.assertRaisesRegex(Blocked, "already existed"): self.e.configure_owner_pin(OTHER, base.fx.TestCodeUI())   # « set » refusé
        self.assertFalse(self.pin_store.exists())                   # aucune recréation automatique
        self.p.apply("stop")
        with self.assertRaisesRegex(Blocked, "owner PIN store absent"): self.e.issue_arm_grant(TEST_PIN)
        self.p.apply("arm", TEST_PIN)                               # réarmement refusé
        self.assertIn("supprimé", self.p.reason); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
        self.assertGreaterEqual(self.events("PIN_STORE_INCIDENT"), 3)
        snap = self.p.snapshot(); self.assertTrue(snap["security_incident"]); self.assertIn("INCIDENT", snap["security"])
        with self.e.gate.tx() as db: db.execute("UPDATE pin_guard SET locked=1,locked_at=0")
        self.clock.t += real_auth.LOCK_DELAY_SECONDS
        with self.assertRaisesRegex(Blocked, "store absent"): self.e.reset_pin_lock(TEST_PIN)   # réarmement du PIN refusé
        self.e.close(); self.boot(False)                            # survit au redémarrage
        with self.assertRaisesRegex(Blocked, "store absent"): self.e.issue_arm_grant(TEST_PIN)

    def test_h02_modified_store_refuses_authorization_rearm_and_consumption(self):
        self.set_pin(); self.armed(); cid = self.e.new_cycle()
        token, attempt = self.grant(cid)                            # délivrée AVANT la modification
        owner_pin.save(self.pin_store, owner_pin.make_record(OTHER), replace=True)   # remplacement hors « replace »
        with self.assertRaisesRegex(Blocked, "store modified"): self.grant(cid, OTHER)
        with self.assertRaisesRegex(Blocked, "store modified"): self.e.replace_owner_pin(OTHER, TEST_PIN)
        self.e.stop("test")
        self.assertEqual(self.state_of(token), "CANCELLED")
        with self.assertRaisesRegex(Blocked, "store modified"): self.e.issue_arm_grant(OTHER)
        self.assertEqual(self.guard(), (0, 0))                      # aucun essai compté : refus avant vérification
        self.assertIn("modifié", self.p.snapshot()["security"])

    def test_h03_unregistered_store_refused(self):
        owner_pin.save(self.pin_store, owner_pin.make_record(TEST_PIN))   # écrit sans passer par l'outil
        with self.assertRaisesRegex(Blocked, "store unregistered"): self.e.issue_arm_grant(TEST_PIN)
        with self.assertRaisesRegex(Blocked, "unregistered PIN store present"): self.e.configure_owner_pin(TEST_PIN, base.fx.TestCodeUI())

    def test_h04_replace_with_old_pin_only(self):
        self.set_pin()
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.replace_owner_pin(WRONG, OTHER)
        self.assertEqual(self.guard(), (1, 0))                      # même compteur
        self.e.replace_owner_pin(TEST_PIN, OTHER)
        self.assertEqual(self.events("PIN_REPLACED"), 1)
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.issue_arm_grant(TEST_PIN)
        self.e.issue_arm_grant(OTHER)                               # le nouveau PIN est reconnu, registre à jour

    def test_h05_history_displayed_without_secret(self):
        self.set_pin()
        s = self.e.security_summary()["text"]
        self.assertIn("PIN configuré le", s); self.assertIn("rendu réel désactivé", s)
        self.assertNotIn(TEST_PIN, s); self.assertNotIn(json.loads(self.pin_store.read_text())["hash"], s)
        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
        self.settings.write_text(json.dumps(conf), encoding="utf-8")   # réglages de TEST uniquement
        s = self.e.security_summary()["text"]
        self.assertIn("rendu réel ACTIVÉ le", s); self.assertEqual(self.events("REAL_RENDER_ENABLED"), 1)
        snap = self.p.snapshot(); self.assertIn("ACTIVÉ", snap["security"]); self.assertFalse(snap["security_incident"])
        self.assertEqual(self.events("PIN_CONFIGURED"), 1)

    def test_h06_consumption_refused_by_pin_store_check(self):
        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["real_render_enabled"] = True
        self.settings.write_text(json.dumps(conf), encoding="utf-8")
        self.set_pin(); self.armed(); cid = self.e.new_cycle(); token, attempt = self.grant(cid)
        reg = self.n("SELECT store_sha FROM pin_registry")
        with self.e.gate.tx() as db: db.execute("UPDATE pin_registry SET store_sha=?", ("0" * 64,))   # empreinte altérée
        with self.assertRaisesRegex(Blocked, "refused: pin_store$"): self.admit(cid, attempt, token)
        self.assertEqual(self.state_of(token), "ISSUED")

class M1Exclusive(Base):
    def test_m01_ten_simultaneous_wrong_pins_at_most_three_verifications(self):
        self.set_pin()
        probe = Scrypt(delay=0.05)
        barrier = threading.Barrier(10)
        def attempt(_):
            barrier.wait()
            try: self.e.issue_arm_grant(WRONG); return "ok"
            except Blocked as e: return str(e)
        with patch.object(owner_pin, "_derive", probe):
            with ThreadPoolExecutor(10) as pool: results = list(pool.map(attempt, range(10)))
        self.assertLessEqual(probe.calls, 3); self.assertEqual(probe.max_active, 1)   # exclusif, au plus 3 scrypt
        self.assertEqual(self.guard(), (3, 1))
        self.assertEqual(results.count("ok"), 0)
        self.assertGreaterEqual(results.count("owner PIN locked"), 7)

    def test_m02_correct_pin_after_lock_refused_without_verification(self):
        self.set_pin()
        for _ in range(3):
            with self.assertRaises(Blocked): self.e.issue_arm_grant(WRONG)
        probe = Scrypt()
        with patch.object(owner_pin, "_derive", probe):
            with self.assertRaisesRegex(Blocked, "locked"): self.e.issue_arm_grant(TEST_PIN)
        self.assertEqual(probe.calls, 0); self.assertEqual(self.guard(), (3, 1))
        self.e.close(); self.boot(False)
        with self.assertRaisesRegex(Blocked, "locked"): self.e.issue_arm_grant(TEST_PIN)   # survit au redémarrage

    def test_m03_correct_pin_never_unlocks_even_if_lock_appears_during_verification(self):
        self.set_pin()
        real_verify = owner_pin.verify
        def verify_then_lock(record, pin):
            ok = real_verify(record, pin)
            with self.e.gate.tx() as db: db.execute("UPDATE pin_guard SET locked=1,locked_at=1")   # blocage concurrent
            return ok
        with patch.object(owner_pin, "verify", verify_then_lock):
            with self.assertRaisesRegex(Blocked, "locked"): self.e.issue_arm_grant(TEST_PIN)
        self.assertEqual(self.n("SELECT locked FROM pin_guard"), 1)
        self.assertEqual(self.n("SELECT COUNT(*) FROM render_grant"), 0)

    def test_m04_counter_reset_only_after_correct_unlocked(self):
        self.set_pin()
        with self.assertRaises(Blocked): self.e.issue_arm_grant(WRONG)
        with self.assertRaises(Blocked): self.e.issue_arm_grant(WRONG)
        self.assertEqual(self.guard(), (2, 0))
        self.e.issue_arm_grant(TEST_PIN); self.assertEqual(self.guard(), (0, 0))

class M2Rearm(Base):
    def test_r01_arm_refusals_and_success_without_autostart(self):
        self.set_pin()
        for pin in ("", WRONG):
            self.p.apply("arm", pin); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
            self.assertEqual(self.p.snapshot()["pending"], "")
        self.assertEqual(self.guard(), (2, 0))
        self.p.apply("arm", TEST_PIN); ch = self.p.snapshot()["challenge"]
        self.p.apply("confirm", ch)
        snap = self.p.snapshot(); self.assertEqual(snap["status"], "Prêt")
        self.assertIsNone(self.p.active); self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"), 0)
        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission"), 0)   # aucun démarrage automatique
        self.assertEqual(self.n("SELECT state FROM render_grant WHERE purpose='arm'"), "CONSUMED")

    def test_r02_arm_refused_when_locked_or_store_bad(self):
        self.set_pin()
        for _ in range(3): self.p.apply("arm", WRONG)
        self.p.apply("arm", TEST_PIN); self.assertIn("bloqué", self.p.reason)
        self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
        with self.e.gate.tx() as db: db.execute("UPDATE pin_guard SET consecutive=0,locked=0")
        self.pin_store.write_text(self.pin_store.read_text() + " ", encoding="ascii")   # fichier modifié
        self.p.apply("arm", TEST_PIN); self.assertIn("modifié", self.p.reason)
        self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")

    def test_r03_rearm_requires_valid_arm_grant(self):
        self.set_pin()
        with self.assertRaisesRegex(Blocked, "refused: exists"): self.e.rearm(secrets.token_hex(32), uuid.uuid4().hex)
        token, attempt = self.e.issue_arm_grant(TEST_PIN)
        self.e.stop("stop-entre")                                  # STOP annule l'autorisation « arm »
        with self.assertRaises(Blocked): self.e.rearm(token, attempt)
        token, attempt = self.e.issue_arm_grant(TEST_PIN)
        self.e.rearm(token, attempt)
        with self.e.gate.connection() as db: self.assertEqual(self.e.gate.state(db)[0], "RUN")
        self.e.stop("x")
        with self.assertRaises(Blocked): self.e.rearm(token, attempt)   # usage unique

if __name__ == "__main__":
    unittest.main(verbosity=2)
