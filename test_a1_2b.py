"""Phase A1.2b — reprise sécurisée du PIN : code de secours, ancres B (fichier de TEST) et C (FAUX en mémoire),
génération et séquence, coupures a) à f), acquittement de « C indisponible », contrôle « anchors » partout.
Hors ligne : horloge et RAM fictives, PIN et codes de secours de TEST aléatoires, dossiers temporaires sous essais\\.
Aucune ancre réelle, aucune écriture dans le vrai Journal d'événements, aucun encodeur, aucun rendu réel."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_a1_auth as base
from test_a1_auth import TEST_PIN, WRONG
from adaptive import Engine
from pilot import Panel
from stop_lab import Blocked
import anchors
import configure_pin
import owner_pin
import real_auth
import recovery
import recovery_code
import rest_state as rest

NEW_PIN = "".join(secrets.choice("0123456789") for _ in range(11))
REAL_CONFIG = HERE / "config"
REAL_B_DIR = anchors.REAL_B_DIR
PRE_EXISTING = (REAL_CONFIG.exists(), REAL_B_DIR.exists())

class Cut(BaseException):
    """Coupure simulée (arrêt brutal) : aucune clause « except Exception » ne la rattrape."""

CURRENT = [None]   # cas de test en cours (génération du papier par défaut = génération valide)

class UI:
    """Billel simulé : recopie les groupes 3 et 6 du code affiché, saisit le nouveau PIN et la génération du papier."""
    def __init__(self, pin=NEW_PIN, copy_ok=True, paper=None):
        self.pin, self.copy_ok, self.codes, self.msgs, self.paper = pin, copy_ok, [], [], paper
    def paper_generation(self):
        return self.paper if self.paper is not None else CURRENT[0].paper()
    def show_code(self, code, generation, install_prefix):
        self.codes.append(code); self.generation = generation
        g = recovery_code.groups(code)
        return (g[2].lower(), "-" + g[5]) if self.copy_ok else ("ZZZZ", g[5])
    def new_pin(self): return self.pin
    def info(self, text): self.msgs.append(text)

class Probe:
    """Compte les calculs scrypt du code de secours et leur simultanéité."""
    def __init__(self, delay=0.0):
        self.calls = self.active = self.max_active = 0; self.lock = threading.Lock(); self.delay = delay
        self.real = recovery_code._derive
    def __call__(self, raw, salt):
        with self.lock:
            self.calls += 1; self.active += 1; self.max_active = max(self.max_active, self.active)
        try:
            time.sleep(self.delay); return self.real(raw, salt)
        finally:
            with self.lock: self.active -= 1

class AB(base.Base):
    """Moteur AVEC ancres de test : B dans le dossier temporaire du test, C en mémoire."""
    def boot(self, create):
        CURRENT[0] = self
        if not hasattr(self, "C"):
            self.C = anchors.MemoryEventLog(); self.Bpath = self.root / "ancre-b-de-test" / "anchor.json"
        self.e = Engine(self.root, self.key, initialize=create, clock=self.clock.wall, monotonic=self.clock.tick,
                        settings=self.settings, pin_store=self.pin_store,
                        anchors=anchors.Anchors(anchors.FileAnchorB(self.Bpath), self.C))
        self.p = Panel(self.e, self.m, True)
    def tearDown(self):
        try: super().tearDown()
        finally:
            self.assertEqual((REAL_CONFIG.exists(), REAL_B_DIR.exists()), PRE_EXISTING)   # aucune donnée réelle créée
    # helpers
    def install(self, pin=TEST_PIN):
        ui = UI(); self.e.configure_owner_pin(pin, ui); return ui.codes[0]
    def reboot(self, create=False):
        self.e.close(); self.boot(create)
    def info(self):
        with self.e.gate.connection() as db: return anchors.assess(self.e, db)
    def status(self): return self.info()["status"]
    def J(self): return self.info()["J"]
    def B(self): return json.loads(self.Bpath.read_text(encoding="utf-8"))
    def valid(self, code):
        """Le code est-il valide pour l'état actuel du journal ? (vérification directe, sans compter d'essai)"""
        J = self.J(); return J is not None and recovery_code.verify(J["recovery"], recovery_code.parse(code))
    def paper(self): return self.info()["top"]["generation"]
    def rebuild(self, code, ui=None):
        rid = self.e.rebuild_start(); self.clock.t += 901
        ui = ui or UI(); self.e.rebuild_finish(rid, code, ui); return ui
    def recover(self, code, ui=None):
        rid = self.e.recover_start(); self.clock.t += 901
        ui = ui or UI(); self.e.recover_finish(rid, code, ui); return ui
    def backup(self, *paths):
        d = self.root / ("sauvegarde-" + secrets.token_hex(4)); d.mkdir()
        for p in paths: shutil.copy2(p, d / p.name)
        return d
    def restore(self, d, *paths):
        for p in paths: shutil.copy2(d / p.name, p)
    def journal(self): return self.root / "simulation.sqlite"
    def events(self, action): return self.n("SELECT COUNT(*) FROM event WHERE action=?", (action,))
    def incidents(self, kind, treated=None):
        sql = "SELECT COUNT(*) FROM anchor_incident WHERE kind=?" + ("" if treated is None else " AND treated=?")
        return self.n(sql, (kind,) if treated is None else (kind, treated))
    def guard_row(self): return dict(self.q("SELECT * FROM recovery_guard"))
    def dump_events(self):
        with self.e.gate.connection() as db: return json.dumps([tuple(r) for r in db.execute("SELECT * FROM event")])
    def again(self):
        self.tearDown(); del self.C; self.setUp()
    def c_top(self):
        return anchors._c_views(self.C.read() or [], None)[0]

# --- 1. Isolation ---------------------------------------------------------------------------------------------------
class Isolation(unittest.TestCase):
    def test_i01_real_anchor_locations_refused(self):
        with self.assertRaisesRegex(Blocked, "not authorized"): anchors.default_anchors()
        self.assertFalse(anchors.real_anchors_armed())      # A1.2c-2 : jamais armé dans les tests (aucun main() appelé)
        with self.assertRaisesRegex(Blocked, "Billel"): anchors.FileAnchorB(REAL_B_DIR / "anchor.json")
        with self.assertRaisesRegex(Blocked, "Billel"):
            anchors.FileAnchorB(REAL_B_DIR / anchors.REAL_ESSAI / "anchor-b.json")
        with self.assertRaisesRegex(Blocked, "config"): anchors.FileAnchorB(REAL_CONFIG / "anchor.json")
        self.assertEqual((REAL_CONFIG.exists(), REAL_B_DIR.exists()), PRE_EXISTING)
    def test_i02_no_real_event_log_writer(self):
        for name in ("anchors.py", "recovery.py", "recovery_code.py", "configure_pin.py", "real_auth.py"):
            src = (HERE / name).read_text(encoding="utf-8").lower()
            for forbidden in ("reporteventw", "win32evtlog", "eventcreate", "wevtutil", "registereventsource", "ctypes"):
                self.assertNotIn(forbidden, src, name)
        self.assertTrue(issubclass(anchors.MemoryEventLog, anchors.EventLogAnchor))
        with self.assertRaises(NotImplementedError): anchors.EventLogAnchor().append({})

# --- 2. Code de secours ---------------------------------------------------------------------------------------------
class Code(AB):
    def test_c01_generation_format_and_typo_detection(self):
        a, b = recovery_code.generate(), recovery_code.generate()
        self.assertNotEqual(a, b); self.assertEqual(len(a.split("-")), 7); self.assertTrue(all(len(g) == 4 for g in a.split("-")))
        self.assertTrue(set(a.replace("-", "")) <= set(recovery_code.ALPHABET))
        self.assertEqual(len(recovery_code.parse(a)), 16)                                      # 128 bits
        self.assertEqual(recovery_code.parse(a.lower().replace("-", " ")), recovery_code.parse(a))
        body = a.replace("-", ""); typo = body[:5] + ("1" if body[5] != "1" else "2") + body[6:]
        with self.assertRaisesRegex(ValueError, "typo|format"): recovery_code.parse(typo)
    def test_c02_typo_refused_without_counting_or_scrypt(self):
        code = self.install(); rid = self.e.recover_start(); self.clock.t += 901
        body = code.replace("-", ""); typo = body[:3] + ("A" if body[3] != "A" else "B") + body[4:]
        probe = Probe()
        with patch.object(recovery_code, "_derive", probe):
            with self.assertRaisesRegex(Blocked, "typo"): self.e.recover_finish(rid, typo, UI())
        self.assertEqual(probe.calls, 0); self.assertEqual(self.guard_row()["consecutive"], 0)
    def test_c03_full_scrypt_record_in_journal_B_and_C_never_the_code(self):
        code = self.install()
        J = self.J(); rec = J["recovery"]
        self.assertTrue(recovery_code.valid_record(rec)); self.assertEqual(rec["n"], 2**14); self.assertEqual(rec["generation"], 1)
        self.assertTrue(anchors.same(self.B()["current"], J)); self.assertTrue(anchors.same(self.c_top(), J))
        pin_rec = json.loads(self.pin_store.read_text())
        blobs = [self.Bpath.read_text(encoding="utf-8"), json.dumps(self.C.entries),
                 self.dump_events()]
        for blob in blobs:
            for secret in (code, code.replace("-", ""), TEST_PIN, pin_rec["hash"], pin_rec["salt"]):
                self.assertNotIn(secret, blob)                 # ni code, ni PIN, ni sel/empreinte du PIN dans B, C, journal
        self.assertNotEqual(recovery_code.make_record(code, 1)["salt"], rec["salt"])   # sel aléatoire

# --- 3. Installation, R3, PIN de 10 chiffres --------------------------------------------------------------------------
class Install(AB):
    def test_s01_first_install_generation_1_sequence_1(self):
        ui = UI(); self.e.configure_owner_pin(TEST_PIN, ui)
        J = self.J(); self.assertEqual((J["generation"], J["sequence"]), (1, 1)); self.assertIsNone(self.status())
        self.assertEqual(ui.generation, 1)
        self.assertIn("génération 1", self.e.security_summary()["text"])
        self.armed()                                                                             # le PIN fonctionne
    def test_s02_copy_not_confirmed_nothing_written(self):
        with self.assertRaisesRegex(Blocked, "not confirmed"): self.e.configure_owner_pin(TEST_PIN, UI(copy_ok=False))
        self.assertIsNone(self.J()); self.assertFalse(self.pin_store.exists()); self.assertFalse(self.Bpath.exists())
    def test_s03_fresh_journal_with_existing_anchor_is_never_a_first_install(self):
        code = self.install(); self.e.close()
        self.journal().unlink(); self.pin_store.unlink(); self.boot(True)                     # journal neuf, ancres présentes
        self.assertEqual(self.status(), "journal reset")
        with self.assertRaisesRegex(Blocked, "installation exists"): self.e.configure_owner_pin(OTHER_PIN, UI())
        with self.assertRaises(Blocked): self.e.issue_arm_grant(TEST_PIN)
        self.assertGreaterEqual(self.incidents("journal reset"), 1)
        with self.assertRaisesRegex(Blocked, "journal installation"): self.e.recover_start()       # rebuild seule voie
        with self.assertRaisesRegex(Blocked, "recovery code invalid"): self.rebuild(recovery_code.generate())
        ui = self.rebuild(code)                                                                  # avec le code
        J = self.J(); self.assertEqual(J["generation"], 2); self.assertIsNone(self.status())
        self.assertFalse(self.valid(code)); self.assertTrue(self.valid(ui.codes[0]))
        self.assertEqual(self.incidents("JOURNAL_REBUILT"), 1)
    def test_s04_journal_deleted_pin_store_present_never_first_install(self):
        self.install(); self.e.close(); self.journal().unlink(); self.boot(True)
        self.assertEqual(self.status(), "journal reset")
        with self.assertRaisesRegex(Blocked, "unregistered PIN store present|installation exists"):
            self.e.configure_owner_pin(TEST_PIN, UI())
    def test_s05_pin_shorter_than_10_refused_at_creation(self):
        nine = "".join(secrets.choice("0123456789") for _ in range(9))
        with self.assertRaisesRegex(ValueError, "10 à 12"): owner_pin.make_record(nine)
        with self.assertRaisesRegex(ValueError, "10 à 12"): self.e.configure_owner_pin(nine, UI())
        self.assertIsNone(self.J())
        code = self.install()
        with self.assertRaisesRegex(ValueError, "10 à 12"): self.e.replace_owner_pin(TEST_PIN, nine)
        with self.assertRaisesRegex(ValueError, "10 à 12"): self.recover(code, UI(pin=nine))
        self.assertEqual(self.J()["generation"], 1); self.assertTrue(self.valid(code))
        self.assertTrue(owner_pin.valid_format("123456"))                       # verify() garde le format actuel
    def test_s06_declared_reinstall(self):
        self.C.available = False                                                # aucune preuve possible de « première »
        with self.assertRaisesRegex(Blocked, "declared reinstall required"): self.e.configure_owner_pin(TEST_PIN, UI())
        self.C.available = True; self.C.flood()
        ui = UI(); self.e.configure_owner_pin(TEST_PIN, ui, ("a1b2c3d4e5f6", 4))
        self.assertEqual(self.J()["generation"], 5); self.assertEqual(self.incidents("DECLARED_REINSTALL"), 1)
        self.assertIsNone(self.status())
    def test_s07_declared_reinstall_refused_when_an_anchor_exists(self):
        self.install(); self.e.close(); self.journal().unlink(); self.pin_store.unlink(); self.boot(True)
        with self.assertRaisesRegex(Blocked, "installation exists"):
            self.e.configure_owner_pin(TEST_PIN, UI(), ("a1b2c3d4e5f6", 1))

OTHER_PIN = "".join(secrets.choice("0123456789") for _ in range(12))

# --- 4. Reprise ----------------------------------------------------------------------------------------------------
class Recovery(AB):
    REAL_ENABLED = True
    DIAG_ENABLED = True
    def test_r01_full_recovery_effects(self):
        code = self.install()
        token, _ = self.e.issue_arm_grant(TEST_PIN)                                   # autorisation non consommée
        with self.e.gate.tx() as db:
            db.execute("INSERT INTO cadence_fault(at,reason) VALUES(1,'test')")
            db.execute("INSERT OR REPLACE INTO start_cadence VALUES(1,1000,'avant')")
        self.pin_store.unlink()                                                       # PIN perdu
        rid = self.e.recover_start()
        self.assertIn("DEMANDE DE REPRISE OUVERTE", self.e.security_summary()["text"])
        self.clock.t += 600
        with self.assertRaisesRegex(Blocked, "delay"): self.e.recover_finish(rid, code, UI())   # < 900 s
        self.clock.t += 301
        ui = UI(); gen = self.e.recover_finish(rid, code, ui)
        self.assertEqual(gen, 2); self.assertEqual(self.J()["sequence"], 2)
        self.assertEqual(self.state_of(token), "CANCELLED")                           # autorisations annulées
        self.assertEqual(self.n("SELECT state FROM control"), "STOP")
        conf = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertIs(conf["real_render_enabled"], False); self.assertIs(conf["diagnostic_h264_enabled"], False)
        self.assertEqual(self.n("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"), 1)     # jamais effacé
        self.assertEqual(self.n("SELECT last_start FROM start_cadence"), 1000)                # cadence intacte
        self.assertEqual(self.n("SELECT COUNT(*) FROM render_grant WHERE state='ISSUED'"), 0) # rien délivré
        for ev in ("RECOVERY_STARTED", "RECOVERY_DONE", "RECOVERY_CODE_REGENERATED"):
            self.assertGreaterEqual(self.events(ev), 1, ev)
        self.assertFalse(self.valid(code)); self.assertTrue(self.valid(ui.codes[0]))
        self.assertTrue(any("REPRISE TERMINÉE" in m for m in ui.msgs))
        self.assertTrue(any("ANCIEN" in m for m in ui.msgs))
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.issue_arm_grant(TEST_PIN)     # ancien PIN refusé
        self.e.issue_arm_grant(NEW_PIN)                                                       # nouveau PIN accepté
        blob = self.dump_events()
        for secret in (code, ui.codes[0], TEST_PIN, NEW_PIN): self.assertNotIn(secret, blob)
    def test_r02_single_use_and_replay(self):
        code = self.install(); ui = self.recover(code)
        rid = self.e.recover_start(); self.clock.t += 901
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.recover_finish(rid, code, UI())   # code consommé
        old_rid = rid
        self.e.recover_finish(rid, ui.codes[0], UI())
        with self.assertRaisesRegex(Blocked, "request invalid"): self.e.recover_finish(old_rid, ui.codes[0], UI())  # rejouée
    def test_r03_foreign_unknown_expired_requests_refused(self):
        code = self.install()
        rid = self.e.recover_start(); self.clock.t += 901
        with self.assertRaisesRegex(Blocked, "request invalid"): self.e.recover_finish("0" * 32, code, UI())    # inconnue
        with self.e.gate.tx() as db: db.execute("UPDATE recovery_request SET install=?", ("f" * 32,))
        with self.assertRaisesRegex(Blocked, "request invalid"): self.e.recover_finish(rid, code, UI())         # autre installation
        with self.e.gate.tx() as db: db.execute("UPDATE recovery_request SET install=?", (self.J()["install"],))
        b = self.B(); b["request"]["id"] = "e" * 32; anchors.FileAnchorB(self.Bpath).write(b)
        with self.assertRaisesRegex(Blocked, "request invalid"): self.e.recover_finish(rid, code, UI())         # B étrangère
        rid = self.e.recover_start(); self.clock.t += 86401                       # 24 h + 1 s (valeur de la mission)
        with self.assertRaisesRegex(Blocked, "expired"): self.e.recover_finish(rid, code, UI())
        self.assertEqual(self.n("SELECT state FROM recovery_request WHERE id=?", (rid,)), "EXPIRED")
        self.assertTrue(self.valid(code))
    def test_r04_intermediate_action_cancels_request_visible_incident(self):
        code = self.install()
        for action in (lambda: self.e.issue_arm_grant(TEST_PIN), lambda: self.e.replace_owner_pin(TEST_PIN, OTHER_PIN),
                       lambda: self.e.recover_start()):
            rid = self.e.recover_start(); self.clock.t += 901
            try: action()
            except Blocked: pass
            with self.assertRaisesRegex(Blocked, "request invalid"): self.e.recover_finish(rid, code, UI())
        self.assertGreaterEqual(self.incidents("RECOVERY_CANCELLED"), 3)
        self.assertGreaterEqual(self.events("RECOVERY_CANCELLED"), 3)
        self.assertIn("incident(s) de sécurité", self.e.security_summary()["text"])
    def test_r05_progressive_delays_15min_1h_4h_and_decay(self):
        code = self.install(); wrong = recovery_code.generate()
        def three_wrong():
            rid = self.e.recover_start(); self.clock.t += 901
            for i in range(3):
                with self.assertRaisesRegex(Blocked, "locked" if i == 2 else "invalid"): self.e.recover_finish(rid, wrong, UI())
            return rid
        start = self.clock.t
        rid = three_wrong(); g = self.guard_row()
        self.assertEqual(g["locked_until"] - self.clock.wall(), 900)                         # 15 min
        probe = Probe()
        with patch.object(recovery_code, "_derive", probe):
            with self.assertRaisesRegex(Blocked, "locked"): self.e.recover_finish(rid, code, UI())   # code correct refusé
        self.assertEqual(probe.calls, 0)                                                      # sans scrypt
        self.reboot()                                                                         # persistant
        with self.assertRaisesRegex(Blocked, "locked"): self.e.recover_start()
        self.clock.t += 901; three_wrong(); self.assertEqual(self.guard_row()["locked_until"] - self.clock.wall(), 3600)
        self.clock.t += 3601; three_wrong(); self.assertEqual(self.guard_row()["locked_until"] - self.clock.wall(), 14400)
        self.clock.t += 14401; three_wrong(); self.assertEqual(self.guard_row()["locked_until"] - self.clock.wall(), 14400)
        self.assertGreaterEqual(self.incidents("RECOVERY_LOCKED"), 4)
        self.clock.t += 86401                                                                 # 24 h sans échec
        three_wrong(); self.assertEqual(self.guard_row()["locked_until"] - self.clock.wall(), 900)
        self.clock.t += 901; self.recover(code)                                               # succès -> premier palier
        self.assertEqual((self.guard_row()["tier"], self.guard_row()["consecutive"]), (0, 0))
    def test_r06_ten_simultaneous_wrong_codes_at_most_three_scrypt(self):
        self.install(); rid = self.e.recover_start(); self.clock.t += 901
        wrong = recovery_code.generate(); probe = Probe(delay=0.05); barrier = threading.Barrier(10)
        def attempt(_):
            barrier.wait()
            try: self.e.recover_finish(rid, wrong, UI()); return "ok"
            except Blocked as e: return str(e)
        with patch.object(recovery_code, "_derive", probe):
            with ThreadPoolExecutor(10) as pool: results = list(pool.map(attempt, range(10)))
        self.assertLessEqual(probe.calls, 3); self.assertEqual(probe.max_active, 1)
        self.assertEqual(results.count("ok"), 0); self.assertGreaterEqual(results.count("recovery locked"), 7)
    def test_r07_controller_open_refuses_tool_two_processes(self):
        self.install()
        with self.assertRaisesRegex(Blocked, "already owns"):
            configure_pin.run(["recover-start", self.root.name], anchors=self.e.anchors, io=None,
                              pin_store=self.pin_store, settings=self.settings, clock=self.clock.wall, monotonic=self.clock.tick)
        script = ("import sys; sys.path.insert(0, sys.argv[1]); from adaptive import Engine; from stop_lab import Blocked\n"
                  "try:\n    Engine(sys.argv[2], b'k'*32, initialize=False)\n    print('OPENED')\n"
                  "except Blocked as e:\n    print('REFUSED', e)\n")
        out = subprocess.run([sys.executable, "-IBS", "-X", "utf8", "-c", script, str(HERE), str(self.root)],
                             capture_output=True, text=True, timeout=120).stdout
        self.assertIn("REFUSED A controller already owns", out)
    def test_r08_clock_moved_back_during_recovery(self):
        code = self.install(); rid = self.e.recover_start(); self.clock.t += 901
        self.clock.t -= 5000                                                                 # recul de l'horloge
        with self.assertRaises((Blocked, rest.Critical)): self.e.recover_finish(rid, code, UI())
        self.assertGreaterEqual(self.n("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"), 1)
        self.assertEqual(self.J()["generation"], 1); self.assertTrue(self.valid(code))
        self.clock.t += 10000; self.reboot(); self.recover(code)                             # la reprise n'efface rien
        self.assertGreaterEqual(self.n("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"), 1)
    def test_r09_tool_end_to_end_with_test_anchors(self):
        anchors_obj = self.e.anchors; self.e.close()
        class IO:
            def __init__(s, answers): s.answers, s.out = list(answers), []
            def getpass(s, prompt): return s.answers.pop(0)
            def input(s, prompt): return s.answers.pop(0)
            def print(s, text=""): s.out.append(str(text))
        shown = {}
        orig = configure_pin.ConsoleUI.show_code
        def show(ui, code, gen, inst):
            shown["code"] = code; g = recovery_code.groups(code); ui.io.answers[1:1] = [g[2], g[5]]
            return orig(ui, code, gen, inst)
        with patch.object(configure_pin.ConsoleUI, "show_code", show):
            io = IO([TEST_PIN, TEST_PIN, ""])                                 # PIN, confirmation, Entrée (groupes insérés)
            configure_pin.run(["set", self.root.name], anchors=anchors_obj, io=io, pin_store=self.pin_store, settings=self.settings, clock=self.clock.wall, monotonic=self.clock.tick)
            code1 = shown["code"]
            self.assertTrue(any(code1 in line for line in io.out)); self.assertNotIn(TEST_PIN, "\n".join(io.out))
            configure_pin.run(["recover-start", self.root.name], anchors=anchors_obj, io=IO([]), pin_store=self.pin_store, settings=self.settings, clock=self.clock.wall, monotonic=self.clock.tick)
            self.clock.t += 901
            io = IO([code1, "1", "", NEW_PIN, NEW_PIN])                      # code, génération du papier, Entrée, PIN x2
            configure_pin.run(["recover-finish", self.root.name], anchors=anchors_obj, io=io, pin_store=self.pin_store, settings=self.settings, clock=self.clock.wall, monotonic=self.clock.tick)
        self.assertTrue(any("REPRISE TERMINÉE" in line for line in io.out))
        self.boot(False); self.assertEqual(self.J()["generation"], 2); self.assertTrue(self.valid(shown["code"]))
        self.p.apply("recover-start", ""); self.assertIn("inconnue", self.p.reason)

# --- 5. Coupures a) à f) : invariant « un code du papier reste valide » ---------------------------------------------
class Interruptions(AB):
    STEPS_BEFORE_JOURNAL = ("a", "b", "c", "d-B", "d")
    STEPS_AFTER_JOURNAL = ("e", "f-B", "f")
    def cut_at(self, step):
        code = self.install(); rid = self.e.recover_start(); self.clock.t += 901
        ui = UI()
        def cp(s):
            if s == step: raise Cut(s)
        with patch.object(anchors, "checkpoint", cp):
            with self.assertRaises(Cut): self.e.recover_finish(rid, code, ui)
        self.e.close(); self.boot(False)                                                     # redémarrage
        return code, (ui.codes[0] if ui.codes else None)
    def test_x01_cut_before_journal_old_code_stays_valid(self):
        for step in self.STEPS_BEFORE_JOURNAL:
            with self.subTest(step=step):
                old, new = self.cut_at(step)
                self.assertIsNone(self.status()); self.assertEqual(self.J()["generation"], 1)
                self.assertTrue(self.valid(old))                                             # invariant : ancien code valide
                if new: self.assertFalse(self.valid(new))
                self.assertIsNone(self.B()["pending"]); self.assertEqual(self.c_top()["generation"], 1)
                if step in ("d-B", "d"):
                    self.assertIn("ANCIEN code reste valide", self.e.security_summary()["text"])
                self.e.issue_arm_grant(TEST_PIN)                                             # ancien PIN toujours valide
                self.again()
    def test_x02_cut_after_journal_new_code_valid_anchors_finished(self):
        for step in self.STEPS_AFTER_JOURNAL:
            with self.subTest(step=step):
                old, new = self.cut_at(step)
                self.assertIsNone(self.status()); self.assertEqual(self.J()["generation"], 2)
                self.assertTrue(self.valid(new)); self.assertFalse(self.valid(old))           # invariant : nouveau code recopié
                self.assertIsNone(self.B()["pending"]); self.assertEqual(self.c_top()["generation"], 2)
                self.assertEqual(self.n("SELECT state FROM control"), "STOP")
                self.assertEqual(self.n("SELECT COUNT(*) FROM render_grant WHERE state='ISSUED'"), 0)
                if step == "e":
                    self.assertIn("NOUVEAU code est valide", self.e.security_summary()["text"])
                self.again()
    def test_x03_recovery_still_works_after_cuts(self):
        old, new = self.cut_at("d"); self.recover(old)                                       # l'ancien code fonctionne
        self.again()
        old, new = self.cut_at("e"); self.recover(new)                                       # le nouveau code fonctionne
    def test_x04_any_other_mixture_stop_incident_no_automatic_action(self):
        self.install(); self.e.issue_arm_grant(TEST_PIN); self.e.close()
        b = self.B()                                                                         # attente de même clé,
        b["pending"] = dict(b["current"], recovery=recovery_code.make_record(recovery_code.generate(), 1))   # autre contenu
        anchors.FileAnchorB(self.Bpath).write(b)
        self.boot(False)
        self.assertEqual(self.status(), "mixed"); self.assertGreaterEqual(self.incidents("mixed"), 1)
        self.assertIsNotNone(self.B()["pending"])                                            # aucune action automatique
        with self.assertRaisesRegex(Blocked, "anchors mixed"): self.e.issue_arm_grant(TEST_PIN)
        self.assertEqual(self.n("SELECT state FROM control"), "STOP")

# --- 6. Ancres, retour en arrière, acquittement ---------------------------------------------------------------------
class Anchoring(AB):
    def test_a01_sequence_rollback_detected_never_acknowledged(self):
        code = self.install()
        self.e.close(); bk = self.backup(self.journal(), self.pin_store); self.boot(False)
        self.e.replace_owner_pin(TEST_PIN, OTHER_PIN); self.assertEqual(self.J()["sequence"], 2)
        self.e.close(); self.restore(bk, self.journal(), self.pin_store); self.boot(False)   # même génération, séquence 1
        self.assertEqual(self.status(), "rollback"); self.assertGreaterEqual(self.incidents("rollback"), 1)
        with self.assertRaisesRegex(Blocked, "anchors rollback"): self.e.issue_arm_grant(TEST_PIN)
        with self.assertRaisesRegex(Blocked, "acknowledge refused: anchors rollback"):
            self.e.acknowledge_anchor_c(TEST_PIN, 1)
        top = self.c_top(); self.assertEqual((top["generation"], top["sequence"]), (1, 2))   # C jamais baissée
        with self.assertRaisesRegex(Blocked, "anchors rollback"): self.e.recover_start()        # A1.2c-1 : pas de reprise
        self.rebuild(code)                                                                    # sortie : rebuild + code courant
        self.assertIsNone(self.status()); self.assertEqual((self.J()["generation"], self.J()["sequence"]), (2, 3))
        self.assertEqual(self.incidents("JOURNAL_REBUILT"), 1)
    def test_a02_generation_rollback_old_code_refused(self):
        code1 = self.install()
        self.e.close(); bk = self.backup(self.journal(), self.pin_store); self.boot(False)
        code2 = self.recover(code1).codes[0]
        self.e.close(); self.restore(bk, self.journal(), self.pin_store); self.boot(False)
        self.assertEqual(self.status(), "rollback")
        with self.assertRaisesRegex(Blocked, "invalid"): self.rebuild(code1)                      # ancien code refusé
        self.rebuild(code2); self.assertEqual(self.J()["generation"], 3)
    def test_a03_C_unavailable_blocks_everything_including_issued_grant(self):
        self.install()
        token, attempt = self.e.issue_arm_grant(TEST_PIN)                                    # délivrée AVANT
        self.C.flood()                                                                        # inondation de C
        self.assertEqual(self.status(), "C unavailable")
        with self.assertRaisesRegex(Blocked, r"anchors C unavailable \(rearm\)"): self.e.rearm(token, attempt)
        with self.e.gate.tx() as db:
            with self.assertRaisesRegex(Blocked, "authorization refused: anchors$"):
                real_auth.consume(self.e, db, token, dict(attempt=attempt, cycle=None, manifest=real_auth.ARM_MANIFEST),
                                  purpose="arm", epoch=self.e.gate.state(db)[1])
        self.assertEqual(self.state_of(token), "ISSUED")
        with self.assertRaisesRegex(Blocked, r"\(issue\)"): self.e.issue_arm_grant(TEST_PIN)
        self.p.apply("arm", TEST_PIN); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
        self.assertTrue(self.e.security_summary()["incident"])
        self.assertIn("ancre C indisponible", self.e.security_summary()["text"])
    def test_a04_acknowledge_rules(self):
        self.install(); self.C.flood()
        with self.assertRaisesRegex(Blocked, "paper generation"): self.e.acknowledge_anchor_c(TEST_PIN, 2)
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.acknowledge_anchor_c(WRONG, 1)
        self.C.available = False
        with self.assertRaisesRegex(Blocked, "not readable"): self.e.acknowledge_anchor_c(TEST_PIN, 1)
        self.C.available = True
        self.e.acknowledge_anchor_c(TEST_PIN, 1)
        self.assertIsNone(self.status())
        top = self.c_top(); self.assertEqual((top["generation"], top["sequence"]), (1, 2))   # plus haut connu, +1
        self.assertGreaterEqual(self.incidents("C unavailable", 1), 1)                        # traité, gardé
        self.assertEqual(self.incidents("C unavailable", 0), 0)
        self.armed()
    def test_a05_restored_old_B_journal_pin_after_flood_caught_by_paper_generation(self):
        code1 = self.install()
        self.e.close(); bk = self.backup(self.journal(), self.pin_store, self.Bpath); self.boot(False)
        self.recover(code1)                                                                   # génération 2 sur le papier
        self.e.close(); self.restore(bk, self.journal(), self.pin_store, self.Bpath); self.C.flood(); self.boot(False)
        self.assertEqual(self.status(), "C unavailable")                                      # B et journal concordent (vieux)
        with self.assertRaisesRegex(Blocked, "paper generation"): self.e.acknowledge_anchor_c(TEST_PIN, 2)
        self.assertEqual(self.status(), "C unavailable")
        self.assertGreaterEqual(self.incidents("ACK_REFUSED"), 1)
    def test_a06_fake_C_entries_denial_of_service_never_bypass(self):
        self.install(); J = self.J()
        attacker = recovery_code.generate()
        fake = dict(install=J["install"], generation=7, sequence=9, status="confirmed", anomalies=[],
                    recovery=recovery_code.make_record(attacker, 7))
        self.C.inject(fake)
        self.assertEqual(self.status(), "rollback")
        with self.assertRaises(Blocked): self.e.issue_arm_grant(TEST_PIN)
        with self.assertRaisesRegex(Blocked, "anchors rollback"): self.e.recover_start()        # jamais contournement
        with self.assertRaisesRegex(Blocked, "B and C must both"): self.e.rebuild_start()
        self.C.entries.remove(fake)
        low = dict(fake, generation=1, sequence=1, recovery=recovery_code.make_record(attacker, 1))
        self.C.inject(low)
        self.assertEqual(self.status(), "divergence")                                         # même clé, contenu différent
        self.C.entries.pop()
        self.C.inject(dict(fake, generation=1, sequence=1, recovery=J["recovery"], install="a" * 32))
        self.assertIsNone(self.status())                                                      # autre installation ignorée
    def test_a07_divergence_between_B_and_C_refused(self):
        self.install(); b = self.B()
        b["current"]["recovery"] = recovery_code.make_record(recovery_code.generate(), 1)
        anchors.FileAnchorB(self.Bpath).write(b)
        self.assertEqual(self.status(), "divergence")
        with self.assertRaises(Blocked): self.e.issue_arm_grant(TEST_PIN)
        with self.assertRaisesRegex(Blocked, "recovery refused"): self.e.recover_start()
    def test_a08_B_missing_blocks_recovery_restores_it(self):
        code = self.install(); self.Bpath.unlink()
        self.assertEqual(self.status(), "B missing")
        with self.assertRaisesRegex(Blocked, "B missing"): self.e.issue_arm_grant(TEST_PIN)
        self.recover(code); self.assertIsNone(self.status()); self.assertEqual(self.B()["current"]["generation"], 2)
    def test_a09_rebuild_requires_B_and_C_concordant(self):
        code = self.install(); self.e.close(); self.journal().unlink(); self.C.flood(); self.boot(True)
        self.assertEqual(self.status(), "journal reset")
        with self.assertRaisesRegex(Blocked, "B and C must both"): self.e.rebuild_start()
    def test_a10_anomaly_copied_to_B_and_C_until_treated(self):
        self.install(); self.e.recover_start(); self.e.issue_arm_grant(TEST_PIN)            # annulation -> incident
        self.e.replace_owner_pin(TEST_PIN, OTHER_PIN)
        self.assertIn("RECOVERY_CANCELLED", self.B()["current"].get("anomalies", []) or self.B()["anomalies"])
        conf = [e for e in self.C.entries if e.get("status") == "confirmed"][-1]
        self.assertIn("RECOVERY_CANCELLED", conf["anomalies"])
    def test_a11_unanchored_engine_on_anchored_journal_refused(self):
        self.install(); self.e.close()
        self.e = Engine(self.root, self.key, initialize=False, clock=self.clock.wall, monotonic=self.clock.tick,
                        settings=self.settings, pin_store=self.pin_store)
        self.p = Panel(self.e, self.m, True)
        with self.assertRaisesRegex(Blocked, "anchors not configured"): self.e.issue_arm_grant(TEST_PIN)
    def test_a12_never_lower_trigger(self):
        self.install()
        with self.assertRaises(Blocked):
            with self.e.gate.tx() as db: db.execute("UPDATE security_install SET sequence=1")
        with self.assertRaises(Blocked):
            with self.e.gate.tx() as db: db.execute("UPDATE security_install SET generation=0, sequence=5")

# --- 7. Points de contrôle « anchors » (un message distinct par point : chaque mutation est détectable) -------------
class ControlPoints(AB):
    DIAG_ENABLED = True
    def flooded(self, arm_first=False):
        self.install()
        if arm_first: self.armed()
        self.C.flood()
    def test_p01_verify(self):
        self.flooded()
        with self.assertRaisesRegex(Blocked, r"\(verify\)"): self.e.replace_owner_pin(TEST_PIN, OTHER_PIN)
    def test_p02_issue(self):
        self.flooded()
        with self.assertRaisesRegex(Blocked, r"\(issue\)"): self.e.issue_render_grant(TEST_PIN, purpose="diagnostic")
    def test_p03_consume_check(self):
        self.install(); token, attempt = self.e.issue_arm_grant(TEST_PIN); self.C.flood()
        with self.e.gate.tx() as db:
            with self.assertRaisesRegex(Blocked, "refused: anchors$"):
                self.e.consume_render_grant(db, token, dict(attempt=attempt, cycle=None, manifest=real_auth.ARM_MANIFEST),
                                            purpose="arm", epoch=self.e.gate.state(db)[1])
    def test_p04_rearm(self):
        self.install(); token, attempt = self.e.issue_arm_grant(TEST_PIN); self.C.flood()
        with self.assertRaisesRegex(Blocked, r"\(rearm\)"): self.e.rearm(token, attempt)
    def test_p05_cadence_admit(self):
        self.flooded(arm_first=True)
        with self.assertRaisesRegex(Blocked, r"\(cadence\)"):
            with self.e.gate.tx() as db: self.e.cadence_admit(db, "attempt-test")
    def test_p06_inspect_h264(self):
        self.flooded()
        with self.assertRaisesRegex(Blocked, r"\(diagnostic\)"): self.e.inspect_h264(token="0" * 64, attempt="0" * 32)
    def test_p07_check_set_allowed(self):
        self.install(); self.e.close(); self.journal().unlink(); self.pin_store.unlink(); self.boot(True)
        with self.assertRaisesRegex(Blocked, "installation exists"): self.e.configure_owner_pin(OTHER_PIN, UI())
    def test_p08_engine_startup(self):
        self.install(); self.e.close(); self.C.flood(); self.boot(False)
        self.assertEqual(self.n("SELECT COUNT(*) FROM anchor_incident WHERE kind='C unavailable' AND detail='startup'"), 1)
    def test_p09_reset_lock(self):
        self.install()
        for _ in range(3):
            with self.assertRaises(Blocked): self.e.issue_arm_grant(WRONG)
        self.clock.t += 901; self.C.flood()
        with self.assertRaisesRegex(Blocked, r"\(reset-lock\)"): self.e.reset_pin_lock(TEST_PIN)

# --- 8. Non-régression : sans ancres (moteur non ancré), H1/M1/M2/VA-014 restent couverts par les suites existantes ---
class Regression(AB):
    def test_g01_sequence_increments_on_security_changes(self):
        self.install(); self.assertEqual(self.J()["sequence"], 1)
        self.e.replace_owner_pin(TEST_PIN, OTHER_PIN); self.assertEqual(self.J()["sequence"], 2)
        for _ in range(3):
            with self.assertRaises(Blocked): self.e.issue_arm_grant(WRONG)
        self.clock.t += 901; self.e.reset_pin_lock(OTHER_PIN); self.assertEqual(self.J()["sequence"], 3)
        self.assertEqual(self.J()["generation"], 1)                                           # génération inchangée
        self.assertIsNone(self.status())

if __name__ == "__main__":
    unittest.main(verbosity=2)
