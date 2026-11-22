"""Phase A1.2c-1 — correction des failles de récupération : reprise ancrée sur le journal, immuabilité des
enregistrements CONFIRMÉS, rebuild en deux étapes (seule porte sans journal fiable), génération du papier vérifiée
avant scrypt, refus de ui=None. Hors ligne : ancres B de TEST (dossier temporaire) et C en mémoire, PIN et codes de
TEST. Aucune ancre réelle, aucun Journal Windows, aucun rendu."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_a1_2b import AB, UI, Probe, Cut, NEW_PIN, OTHER_PIN, TEST_PIN
from stop_lab import Blocked
import anchors
import recovery
import recovery_code

class Fakes(AB):
    """Un programme du même compte fabrique de fausses ancres B + C avec SON code de secours."""
    def forge(self, generation, sequence):
        J = self.J(); code = recovery_code.generate()
        st = dict(install=J["install"], generation=generation, sequence=sequence,
                  recovery=recovery_code.make_record(code, generation))
        b = self.B(); b["current"] = st; anchors.FileAnchorB(self.Bpath).write(b)
        self.C.inject(dict(st, status="confirmed", anomalies=[]))
        return code
    def refused_everywhere(self, status):
        self.assertEqual(self.status(), status)
        with self.assertRaisesRegex(Blocked, "recovery refused: anchors " + status): self.e.recover_start()
        with self.assertRaisesRegex(Blocked, "anchors " + status): self.e.issue_arm_grant(TEST_PIN)
        self.p.apply("arm", TEST_PIN); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
        self.assertGreaterEqual(self.incidents(status), 1)

    def test_01_fake_B_C_at_N_plus_1_journal_intact(self):
        self.install()
        attacker = self.forge(2, 2)
        self.refused_everywhere("rollback")                    # J ∉ holders : aucune reprise normale
        self.assertEqual(self.J()["generation"], 1)

    def test_02_fake_B_C_at_N_sequence_plus_1_different_record(self):
        self.install()
        self.forge(1, 2)
        self.refused_everywhere("divergence")                  # enregistrement de la génération 1 modifié
        self.assertIn("generation 1 changed", self.info()["detail"])
        with self.assertRaisesRegex(Blocked, "rebuild refused: anchors divergence"): self.e.rebuild_start()

    def test_03_same_after_C_flood(self):
        self.install(); self.C.flood()
        self.forge(2, 2); self.refused_everywhere("rollback")
        self.again()
        self.install(); self.C.flood()
        self.forge(1, 2); self.refused_everywhere("divergence")

    def test_04_record_changed_in_B_same_generation(self):
        self.install()
        b = self.B(); b["current"]["recovery"] = recovery_code.make_record(recovery_code.generate(), 1)
        anchors.FileAnchorB(self.Bpath).write(b)
        self.refused_everywhere("divergence")

    def test_04b_record_changed_in_a_confirmed_C_entry_only(self):
        self.install(); J = self.J()
        self.C.inject(dict(J, sequence=1, status="confirmed", anomalies=[],
                           recovery=recovery_code.make_record(recovery_code.generate(), 1)))
        self.assertEqual(self.status(), "divergence")

    def test_01b_limit_rebuild_remains_forgeable_but_visible(self):
        """LIMITE documentée : avec B + C falsifiés plus haut que le journal, la porte rebuild accepte le code de
        l'attaquant. Détection seulement : incident majeur JOURNAL_REBUILT, persistant."""
        self.install(); attacker = self.forge(2, 2)
        self.rebuild(attacker)
        self.assertEqual(self.J()["generation"], 3)
        self.reboot()
        s = self.e.security_summary(); self.assertTrue(s["incident"])
        self.assertIn("INCIDENT MAJEUR : journal reconstruit", s["text"])

class PowerCut(AB):
    def cut_before_e(self, step="d"):
        old = self.install(); rid = self.e.recover_start(); self.clock.t += 901
        ui = UI()
        def cp(s):
            if s == step: raise Cut(s)
        with patch.object(anchors, "checkpoint", cp):
            with self.assertRaises(Cut): self.e.recover_finish(rid, old, ui)
        self.reboot()
        return old, ui.codes[0], rid

    def test_05_cancelled_pending_then_another_N_plus_1_record_accepted(self):
        old, cancelled_new, rid = self.cut_before_e("d")
        self.assertTrue(any(e.get("status") == "cancelled" for e in self.C.entries))   # attente annulée dans C
        self.assertIsNone(self.status())
        ui = self.recover(old)                                                          # AUTRE enregistrement N+1
        self.assertEqual(self.J()["generation"], 2); self.assertIsNone(self.status())
        self.assertNotEqual(ui.codes[0], cancelled_new)
        self.assertTrue(self.valid(ui.codes[0])); self.assertFalse(self.valid(cancelled_new))
        self.reboot(); self.assertIsNone(self.status())                                 # aucune divergence ensuite

    def test_06_paper_N_and_N_plus_1_after_cut(self):
        old, new, rid = self.cut_before_e("d")
        probe = Probe(); before = self.guard_row()["consecutive"]
        with patch.object(recovery_code, "_derive", probe):
            with self.assertRaisesRegex(Blocked, "la génération valide est 1"):
                self.e.recover_finish(rid, new, UI(paper=2))
        self.assertEqual(probe.calls, 0); self.assertEqual(self.guard_row()["consecutive"], before)   # non compté
        self.assertEqual(self.events("RECOVERY_REFUSED"), 1)
        self.e.recover_finish(rid, old, UI(paper=1))                                    # N + ancien code
        self.assertEqual(self.J()["generation"], 2)

    def test_06b_every_step_before_e_old_code_with_N_after_e_new_code_with_N_plus_1(self):
        for step in ("a", "b", "c", "d-B", "d", "e", "f-B", "f"):
            with self.subTest(step=step):
                old = self.install(); rid = self.e.recover_start(); self.clock.t += 901
                ui = UI()
                def cp(s, step=step):
                    if s == step: raise Cut(s)
                with patch.object(anchors, "checkpoint", cp):
                    with self.assertRaises(Cut): self.e.recover_finish(rid, old, ui)
                self.reboot(); self.assertIsNone(self.status())
                if step in ("e", "f-B", "f"):
                    self.assertEqual(self.paper(), 2); self.assertTrue(self.valid(ui.codes[0])); self.assertFalse(self.valid(old))
                    self.recover(ui.codes[0], UI(paper=2))
                else:
                    self.assertEqual(self.paper(), 1); self.assertTrue(self.valid(old))
                    self.e.recover_finish(rid, old, UI(paper=1))
                self.again()

class Rebuild(AB):
    def lost_journal(self):
        code = self.install(); self.e.close(); self.journal().unlink(); self.pin_store.unlink(); self.boot(True)
        self.assertEqual(self.status(), "journal reset"); return code

    def test_07a_delay_and_restart_between_start_and_finish(self):
        code = self.lost_journal(); rid = self.e.rebuild_start()
        self.clock.t += 600
        with self.assertRaisesRegex(Blocked, "delay"): self.e.rebuild_finish(rid, code, UI())
        self.assertEqual(recovery.open_rebuild_request(self.e), rid)                    # non consommée
        self.reboot(); self.clock.t += 301                                              # redémarrage
        self.e.rebuild_finish(rid, code, UI())
        self.assertEqual(self.J()["generation"], 2); self.assertIsNone(self.status())
        self.assertEqual(self.n("SELECT state FROM control"), "STOP")
        self.assertEqual(self.incidents("JOURNAL_REBUILT"), 1)

    def test_07b_replay_foreign_expired(self):
        code = self.lost_journal()
        rid = self.e.rebuild_start(); self.clock.t += 901
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.rebuild_finish("0" * 32, code, UI())       # inconnue
        b = self.B(); b["rebuild_request"]["install"] = "f" * 32; anchors.FileAnchorB(self.Bpath).write(b)
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.rebuild_finish(rid, code, UI())            # étrangère
        rid = self.e.rebuild_start(); self.clock.t += 901
        self.C.entries = [e for e in self.C.entries if e.get("request") != rid]                        # absente de C
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.rebuild_finish(rid, code, UI())
        rid = self.e.rebuild_start(); self.clock.t += 86401
        with self.assertRaisesRegex(Blocked, "expired"): self.e.rebuild_finish(rid, code, UI())
        rid = self.e.rebuild_start(); self.clock.t += 901
        with self.assertRaisesRegex(Blocked, "recovery code invalid"):
            self.e.rebuild_finish(rid, recovery_code.generate(), UI())                                 # code faux
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.rebuild_finish(rid, code, UI())            # rejouée
        self.assertGreaterEqual(self.incidents("REBUILD_REFUSED"), 4)
        self.assertEqual(self.status(), "journal reset")                                # rien reconstruit
        self.rebuild(code); self.assertEqual(self.J()["generation"], 2)

    def test_07c_wrong_paper_generation_not_counted_not_consumed(self):
        code = self.lost_journal(); rid = self.e.rebuild_start(); self.clock.t += 901
        probe = Probe()
        with patch.object(recovery_code, "_derive", probe):
            with self.assertRaisesRegex(Blocked, "la génération valide est 1"): self.e.rebuild_finish(rid, code, UI(paper=2))
        self.assertEqual(probe.calls, 0); self.assertEqual(recovery.open_rebuild_request(self.e), rid)
        self.e.rebuild_finish(rid, code, UI(paper=1)); self.assertEqual(self.J()["generation"], 2)

    def test_07d_cut_at_each_step(self):
        for step in ("a", "b", "c", "d-B", "d", "e", "f-B", "f"):
            with self.subTest(step=step):
                code = self.lost_journal(); rid = self.e.rebuild_start(); self.clock.t += 901
                ui = UI()
                def cp(s, step=step):
                    if s == step: raise Cut(s)
                with patch.object(anchors, "checkpoint", cp):
                    with self.assertRaises(Cut): self.e.rebuild_finish(rid, code, ui)
                self.reboot()
                if step in ("e", "f-B", "f"):
                    self.assertIsNone(self.status()); self.assertEqual(self.J()["generation"], 2)
                    self.assertTrue(self.valid(ui.codes[0]))                             # nouveau code recopié valide
                    self.assertEqual(self.n("SELECT state FROM control"), "STOP")
                    self.assertEqual(self.n("SELECT COUNT(*) FROM render_grant WHERE state='ISSUED'"), 0)
                else:
                    self.assertEqual(self.status(), "journal reset")                     # état sûr, rien d'autorisé
                    self.assertIsNone(self.B()["pending"])
                    top = self.info()["top"]
                    self.assertTrue(recovery_code.verify(top["recovery"], recovery_code.parse(code)))   # ancien valide
                    with self.assertRaises(Blocked): self.e.issue_arm_grant(TEST_PIN)
                    self.rebuild(code)                                                   # nouvelle demande, ancien code
                    self.assertEqual(self.J()["generation"], 2)
                self.again()

    def test_07e_concurrency_threads_and_two_processes(self):
        code = self.lost_journal(); rid = self.e.rebuild_start(); self.clock.t += 901
        probe = Probe(delay=0.05); barrier = threading.Barrier(4)
        def attempt(_):
            barrier.wait()
            try: return self.e.rebuild_finish(rid, code, UI())
            except Blocked as e: return str(e)
        with patch.object(recovery_code, "_derive", probe):
            with ThreadPoolExecutor(4) as pool: results = list(pool.map(attempt, range(4)))
        self.assertEqual(results.count(2), 1, results)                                  # une seule reconstruction
        self.assertEqual(probe.max_active, 1)
        script = ("import sys; sys.path.insert(0, sys.argv[1]); from adaptive import Engine; from stop_lab import Blocked\n"
                  "try:\n    Engine(sys.argv[2], b'k'*32, initialize=False)\n    print('OPENED')\n"
                  "except Blocked as e:\n    print('REFUSED', e)\n")
        out = subprocess.run([sys.executable, "-IBS", "-X", "utf8", "-c", script, str(HERE), str(self.root)],
                             capture_output=True, text=True, timeout=120).stdout
        self.assertIn("REFUSED A controller already owns", out)

    def test_08_rebuild_from_rollback_incident_persistent(self):
        code = self.install()
        self.e.close(); bk = self.backup(self.journal(), self.pin_store); self.boot(False)
        self.e.replace_owner_pin(TEST_PIN, OTHER_PIN)
        self.e.close(); self.restore(bk, self.journal(), self.pin_store); self.boot(False)
        self.assertEqual(self.status(), "rollback")
        with self.assertRaisesRegex(Blocked, "anchors rollback"): self.e.recover_start()
        ui = self.rebuild(code)
        self.assertIsNone(self.status()); self.assertEqual((self.J()["generation"], self.J()["sequence"]), (2, 3))
        self.assertTrue(self.valid(ui.codes[0]))
        for old, new in ((NEW_PIN, OTHER_PIN), (OTHER_PIN, NEW_PIN)):
            s = self.e.security_summary()
            self.assertIn("INCIDENT MAJEUR : journal reconstruit", s["text"]); self.assertTrue(s["incident"])
            self.e.replace_owner_pin(old, new); self.reboot()                           # persiste
        self.assertEqual(self.incidents("JOURNAL_REBUILT"), 1)

    def test_08b_C_unavailable_and_B_missing_still_recoverable(self):
        code = self.install(); self.C.flood()
        self.assertEqual(self.status(), "C unavailable"); ui = self.recover(code)
        self.assertIsNone(self.status()); self.Bpath.unlink()
        self.assertEqual(self.status(), "B missing"); self.recover(ui.codes[0]); self.assertIsNone(self.status())

class NoUI(AB):
    def snapshot(self):
        return (self.Bpath.read_bytes() if self.Bpath.exists() else None,
                self.pin_store.read_bytes() if self.pin_store.exists() else None,
                json.dumps(self.C.entries), self.J())
    def test_09_ui_none_refused_before_any_write(self):
        before = self.snapshot()
        with self.assertRaisesRegex(Blocked, "interface required"): self.e.configure_owner_pin(TEST_PIN)          # set
        with self.assertRaisesRegex(Blocked, "interface required"): self.e.configure_owner_pin(TEST_PIN, None, ("a1b2c3d4e5f6", 1))   # reinstall
        class Partial:   # interface incomplète : refusée aussi
            def info(self, t): pass
        with self.assertRaisesRegex(Blocked, "interface required"): self.e.configure_owner_pin(TEST_PIN, Partial())
        self.assertEqual(self.snapshot(), before); self.assertFalse(self.pin_store.exists()); self.assertFalse(self.Bpath.exists())
        code = self.install()
        rid = self.e.recover_start(); self.clock.t += 901; before = self.snapshot()
        with self.assertRaisesRegex(Blocked, "interface required"): self.e.recover_finish(rid, code, None)
        self.assertEqual(self.snapshot(), before); self.assertEqual(self.guard_row()["consecutive"], 0)
        self.e.close(); self.journal().unlink(); self.pin_store.unlink(); self.boot(True)
        rid = self.e.rebuild_start(); self.clock.t += 901; before = self.snapshot()
        with self.assertRaisesRegex(Blocked, "interface required"): self.e.rebuild_finish(rid, code, None)
        self.assertEqual(self.snapshot(), before); self.assertEqual(recovery.open_rebuild_request(self.e), rid)
    def test_09b_replace_unchanged_without_ui(self):
        self.install(); self.e.replace_owner_pin(TEST_PIN, OTHER_PIN); self.assertEqual(self.J()["generation"], 1)

class Reference(unittest.TestCase):
    def test_10_reference_requires_journal_and_two_sources(self):
        top = dict(generation=1)
        with self.assertRaisesRegex(Blocked, "journal does not hold"): recovery._reference(dict(holders=["B", "C"], top=top))
        with self.assertRaisesRegex(Blocked, "fewer than two"): recovery._reference(dict(holders=["J"], top=top))
        self.assertIs(recovery._reference(dict(holders=["J", "C"], top=top)), top)
        self.assertNotIn("rollback", anchors.RECOVERABLE)
        self.assertEqual(anchors.REBUILD_DOORS, {"journal reset", "rollback"})

if __name__ == "__main__":
    unittest.main(verbosity=2)
