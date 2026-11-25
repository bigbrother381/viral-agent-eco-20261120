"""Synthetic integration tests for durable PIN staging and crash recovery."""
import hashlib
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import anchors
import pin_transaction
import real_auth
from test_a1_2b import AB, TEST_PIN, NEW_PIN, UI


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PinMigration(unittest.TestCase):
    def test_existing_registry_gets_nullable_previous_sha(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("""CREATE TABLE pin_registry(
            id INTEGER PRIMARY KEY, existed INTEGER NOT NULL,
            store_sha TEXT, configured_at INTEGER)""")
        db.execute("INSERT INTO pin_registry VALUES(1,0,NULL,NULL)")
        real_auth.initialize(db)
        names = [row[1] for row in db.execute("PRAGMA table_info(pin_registry)")]
        self.assertIn("previous_store_sha", names)
        self.assertIsNone(db.execute(
            "SELECT previous_store_sha FROM pin_registry WHERE id=1").fetchone()[0])
        real_auth.initialize(db)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM pin_registry").fetchone()[0], 1)


class PinIntegration(AB):
    def registry(self):
        with self.e.gate.connection() as db:
            return db.execute(
                "SELECT existed,store_sha,previous_store_sha FROM pin_registry WHERE id=1"
            ).fetchone()

    def test_sql_failure_after_stage_cleans_only_this_pending(self):
        self.install()
        old = sha(self.pin_store)
        pending = self.pin_store.with_name(self.pin_store.name + ".pending")
        with patch.object(anchors, "write_journal_state",
                          side_effect=RuntimeError("synthetic SQL failure")):
            with self.assertRaisesRegex(RuntimeError, "synthetic SQL failure"):
                self.e.replace_owner_pin(TEST_PIN, NEW_PIN)
        self.assertFalse(pending.exists())
        self.assertEqual(sha(self.pin_store), old)
        self.assertEqual(self.registry()["store_sha"], old)

    def test_committed_stage_is_published_on_restart(self):
        self.install()
        old = sha(self.pin_store)
        pending = self.pin_store.with_name(self.pin_store.name + ".pending")
        with patch.object(pin_transaction, "reconcile_registry",
                          side_effect=RuntimeError("synthetic post-commit crash")):
            with self.assertRaisesRegex(RuntimeError, "synthetic post-commit crash"):
                self.e.replace_owner_pin(TEST_PIN, NEW_PIN)
        committed = self.registry()
        self.assertNotEqual(committed["store_sha"], old)
        self.assertEqual(committed["previous_store_sha"], old)
        self.assertEqual(sha(self.pin_store), old)
        self.assertTrue(pending.exists())
        self.reboot()
        self.assertFalse(pending.exists())
        self.assertEqual(sha(self.pin_store), committed["store_sha"])
        self.assertIsNone(self.status())

    def test_mismatched_final_persists_incident_and_blocks(self):
        self.install()
        pending = self.pin_store.with_name(self.pin_store.name + ".pending")
        reconcile = pin_transaction.reconcile_registry

        def tamper_then_reconcile(*args, **kwargs):
            self.pin_store.write_text("synthetic tamper", encoding="ascii")
            return reconcile(*args, **kwargs)

        with patch.object(pin_transaction, "reconcile_registry",
                          side_effect=tamper_then_reconcile):
            with self.assertRaises(pin_transaction.PinTransactionError):
                self.e.replace_owner_pin(TEST_PIN, NEW_PIN)
        self.assertTrue(pending.exists())
        with self.e.gate.connection() as db:
            row = db.execute(
                "SELECT detail FROM anchor_incident WHERE kind='published_over_mismatch' "
                "AND treated=0 ORDER BY id DESC LIMIT 1"
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["detail"], sha(self.pin_store))

    def test_recovery_stages_pin_and_publishes_after_commit(self):
        code = self.install()
        request_id = self.e.recover_start()
        self.clock.t += 901
        stage = pin_transaction.stage
        with patch.object(pin_transaction, "stage", wraps=stage) as staged:
            self.e.recover_finish(request_id, code, UI())
        self.assertEqual(staged.call_count, 1)
        self.assertEqual(sha(self.pin_store), self.registry()["store_sha"])
        self.assertFalse(self.pin_store.with_name(
            self.pin_store.name + ".pending").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
