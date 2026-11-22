"""A3b-2-CORRECTIFS — C1 (le STOP ne dépend jamais du studio), C2 (une panne du studio ne bloque pas le démarrage),
C3 (sauvegarde vérifiée du journal avant l'installation du studio). Journal, PIN et ancres de TEST uniquement.
Usage : python -IBS -X utf8 test_a3b2_correctifs.py [--mutations]"""
import contextlib
import inspect
import io
import json
import sqlite3
import sys
import textwrap
import unittest
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_a3b2 as A
from test_a3b2 import EPS, KIT, REP_LINES, sha
from stop_lab import Blocked
import real_auth as RA

def boom(*a, **k): raise sqlite3.OperationalError("panne simulée")

class C1(A.Base):
    def test_c1a_sqlite_failure_during_revocation_stop_succeeds(self):
        lot_sha = self.ready_lot(); cid = self.e.new_cycle()
        with patch.object(RA, "revoke_lots", boom):
            self.e.stop("test")                                                      # le STOP réussit
        self.assertEqual(self.q("SELECT state FROM control")[0][0], "STOP")
        self.assertEqual(self.q("SELECT closed FROM cycle WHERE id=?", (cid,))[0][0], 1)  # cycles fermés
        self.assertEqual(self.q("SELECT revoked FROM lot_authorization")[0][0], 0)    # révocation annulée seule
        self.assertTrue(self.q("SELECT 1 FROM studio_fault WHERE reason LIKE 'révocation des lots en échec%'"))
        self.armed()
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        with patch.object(RA, "_studio_ready", lambda engine, db: None), self.e.safety_tx() as db:
            with self.assertRaisesRegex(Blocked, "another STOP epoch"):              # 2e barrière : l'époque
                RA.consume_lot_place(self.e, db, lot_sha, sha(EPS[0]))
    def test_c1b_fault_recording_fails_memory_flag(self):
        lot_sha = self.ready_lot()
        with patch.object(RA, "revoke_lots", boom), patch.object(RA, "_record_fault", boom):
            self.e.stop("test")
        self.assertEqual(self.q("SELECT state FROM control")[0][0], "STOP")
        self.assertFalse(self.q("SELECT 1 FROM studio_fault"))
        self.assertRegex(RA.memory_fault(self.e), "révocation des lots en échec")
        self.armed()
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        self.assertIn("STUDIO BLOQUÉ", self.e.security_summary()["text"])
    def test_c1c_no_lot_reuse_after_restart(self):
        lot_sha = self.ready_lot()
        with patch.object(RA, "revoke_lots", boom): self.e.stop("test")
        self.reboot(); self.armed()                                                  # démarrage : révocation réussie
        self.assertEqual(self.q("SELECT revoked FROM lot_authorization")[0][0], 1)
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))

class C2(A.Base):
    def test_c2a_normal_start(self):
        self.reboot(); self.armed(); self.approve()
        self.assertNotIn("STUDIO", self.e.security_summary()["text"])
    def test_c2b_studio_startup_failure_quiz_starts(self):
        with patch.object(RA, "studio_startup", lambda engine: (_ for _ in ()).throw(RuntimeError("panne"))):
            self.reboot()
        self.armed(); self.e.new_cycle()                                             # le quiz fonctionne
        self.assertTrue(self.q("SELECT 1 FROM studio_fault WHERE reason LIKE 'démarrage du studio en échec%'"))
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.approve()
        self.assertIn("STUDIO BLOQUÉ", self.e.security_summary()["text"])
    def test_c2c_shared_anchor_fault_still_blocks_engine(self):
        self.e.close(); self.Bpath.write_text("pas du json", encoding="utf-8")      # ancre B (de TEST) illisible
        self.boot(False)
        with self.assertRaises(Exception): self.armed()                             # moteur bloqué, comme avant
        self.assertEqual(self.status(), "divergence")
    def test_c2d_install_failure_isolated(self):
        self.e.close()
        with patch.object(RA, "studio_install", boom): self.boot(False)
        self.armed(); self.e.new_cycle()
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.approve()
    def test_c2e_recovery_after_interruption(self):
        self.approve(); self.e.add_scenarios(REP_LINES[:1]); before = self.rep()
        with patch.object(RA, "_rep_checkpoint", lambda s: (_ for _ in ()).throw(A.Cut()) if s == "written" else None), \
             self.assertRaises(A.Cut):
            self.e.add_scenarios(REP_LINES[1:2])
        self.reboot(); self.armed()
        self.assertEqual(self.rep(), before); self.e.add_scenarios(REP_LINES[1:2])

class C3(A.Base):
    def strip_studio(self):
        """Simule un journal EXISTANT d'avant le studio (journal de TEST)."""
        self.e.close(); db = sqlite3.connect(self.e.root / "simulation.sqlite")
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'studio_%'").fetchall():
            db.execute(f"DROP TRIGGER {name}")
        for t in ("studio_grant", "kit_approval", "lot_authorization", "lot_episode", "repertoire_state",
                  "repertoire_log", "publication", "studio_fault"):
            db.execute(f"DROP TABLE IF EXISTS {t}")
        db.commit(); db.close()
    def copies(self): return sorted((self.e.root / RA.BACKUP_DIR).glob("simulation-avant-studio-*.sqlite"))
    def test_c3a_backup_created_and_verified(self):
        self.strip_studio(); self.boot(False)
        (copy,) = self.copies()
        chk = sqlite3.connect(copy); self.assertEqual(chk.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertFalse(chk.execute("SELECT 1 FROM sqlite_master WHERE name='kit_approval'").fetchone()); chk.close()
        self.assertTrue(self.q("SELECT 1 FROM sqlite_master WHERE name='kit_approval'"))   # installé APRÈS la copie
        self.armed(); self.approve()
    def test_c3b_backup_failure_studio_not_installed_quiz_starts(self):
        for p in (patch.object(RA, "_backup", boom), patch.object(RA, "_verify_backup", lambda s, d: False)):
            with self.subTest(str(p)):
                self.strip_studio()
                with p: self.boot(False)
                self.assertFalse(self.q("SELECT 1 FROM sqlite_master WHERE name='kit_approval'"))
                self.armed(); self.e.new_cycle(); self.p.stop("test")
                with self.assertRaisesRegex(Blocked, "studio blocked"): self.approve()
                self.assertIn("sauvegarde", self.e.security_summary()["text"])
    def test_c3c_second_start_no_new_copy(self):
        self.strip_studio(); self.boot(False); self.reboot(); self.reboot()
        self.assertEqual(len(self.copies()), 1)
    def test_c3d_new_journal_no_copy(self):
        self.assertEqual(self.copies(), [])

# ----------------------------------------------------------------------------------------------------------------------
def compiled(name, pairs):
    fn = getattr(RA, name); src = textwrap.dedent(inspect.getsource(fn))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {name} : {a!r}")
        src = src.replace(a, b)
    ns = {}; exec(compile(src, f"<mutation {name}>", "exec"), RA.__dict__, ns); return ns[name]

MUTATIONS = [
    ("C1 révocation non isolée", lambda: [patch.object(RA, "revoke_lots_isolated", lambda db, r: RA.revoke_lots(db, r))],
        ["C1.test_c1a_sqlite_failure_during_revocation_stop_succeeds"]),
    ("C1 défaut non enregistré", lambda: [patch.object(RA, "revoke_lots_isolated", compiled("revoke_lots_isolated",
        [("        _record_fault(db, failure)\n", "")]))], ["C1.test_c1a_sqlite_failure_during_revocation_stop_succeeds"]),
    ("C1 drapeau mémoire absent", lambda: [patch.object(RA, "_memory_fault_db", lambda db, r: None)],
        ["C1.test_c1b_fault_recording_fails_memory_flag"]),
    ("C2 démarrage du studio non isolé", lambda: [patch.object(RA, "studio_startup_failed", lambda e, err: (_ for _ in ()).throw(err))],
        ["C2.test_c2b_studio_startup_failure_quiz_starts"]),
    ("C2 drapeau mémoire ignoré", lambda: [patch.object(RA, "memory_fault", lambda engine: None)],
        ["C2.test_c2d_install_failure_isolated", "C1.test_c1b_fault_recording_fails_memory_flag"]),
    ("C2 installation non isolée", lambda: [patch.object(RA, "studio_install_isolated", lambda db: RA.studio_install(db))],
        ["C2.test_c2d_install_failure_isolated"]),
    ("C3 sauvegarde absente", lambda: [patch.object(RA, "studio_backup", lambda engine, initialize: None)],
        ["C3.test_c3a_backup_created_and_verified"]),
    ("C3 installation malgré l'échec de la copie", lambda: [patch.object(RA, "studio_install_isolated", compiled("studio_install_isolated",
        [("    if key in _INSTALL_BLOCKED:\n        return\n", "")]))], ["C3.test_c3b_backup_failure_studio_not_installed_quiz_starts"]),
    ("C3 copie non vérifiée", lambda: [patch.object(RA, "studio_backup", compiled("studio_backup",
        [("if not _verify_backup(db, dest):", "if False:")]))], ["C3.test_c3b_backup_failure_studio_not_installed_quiz_starts"]),
    ("C3 nouvelle copie à chaque démarrage", lambda: [patch.object(RA, "studio_backup", compiled("studio_backup",
        [("return None                                   # studio déjà installé", "pass  # muté")]))],
        ["C3.test_c3c_second_start_no_new_copy"]),
]

def run_mutations():
    mod = sys.modules[__name__]; L = unittest.defaultTestLoader
    names = sorted({n for _, _, ns in MUTATIONS for n in ns})
    r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(unittest.TestSuite(L.loadTestsFromName(n, mod) for n in names))
    ok = r.wasSuccessful() and r.testsRun == len(names)
    print(f"{'TÉMOIN OK ' if ok else 'TÉMOIN EN ÉCHEC'}  tests ciblés non mutés : {r.testsRun - len(r.failures) - len(r.errors)}/{r.testsRun}", flush=True)
    if not ok: return False
    n = 0
    for label, mk, ns in MUTATIONS:
        with contextlib.ExitStack() as st:
            for p in mk(): st.enter_context(p)
            r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(unittest.TestSuite(L.loadTestsFromName(x, mod) for x in ns))
        c = len(r.failures) + len(r.errors); n += bool(c)
        print(f"{'DÉTECTÉE ' if c else 'NON DÉTECTÉE'}  {c}/{r.testsRun}  {label}", flush=True)
    print(f"BILAN : {n}/{len(MUTATIONS)} mutations détectées"); return n == len(MUTATIONS)

if __name__ == "__main__":
    if "--mutations" in sys.argv: sys.exit(0 if run_mutations() else 1)
    unittest.main(verbosity=2)
