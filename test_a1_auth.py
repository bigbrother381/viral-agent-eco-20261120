"""Phase A1 — B2 (autorisation par PIN), VA-012 (diagnostic H.264), VA-014 (tickets de lancement).
Hors ligne : horloge et RAM fictives, PIN de TEST créé dans le dossier temporaire du test (jamais un PIN personnel),
réglages de test séparés, création de processus de travailleur bloquée. Aucun encodeur, aucun rendu réel.
Le fichier de réglages réel (eco_config.json) n'est jamais modifié : real_render_enabled y reste false."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import queue
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_pilot as fx
from adaptive import Engine
from pilot import Panel
from stop_lab import Blocked, synthetic_confirmation
import h264_native
import owner_pin
import quiz_guards as quiz
import real_auth
import rest_state as rest
import worker_tree

GIB = fx.GIB
TEST_PIN = "".join(secrets.choice("0123456789") for _ in range(10))   # PIN de test aléatoire, propre à ce processus
WRONG = "000000" if TEST_PIN != "000000" else "111111"

def no_real_process(*a, **k):
    raise AssertionError("création de processus interdite dans test_a1_auth")

class Base(unittest.TestCase):
    REAL_ENABLED = False
    DIAG_ENABLED = False
    def setUp(self):
        p = patch.object(worker_tree, "create", no_real_process); p.start(); self.addCleanup(p.stop)
        self.root = HERE / "essais" / uuid.uuid4().hex; self.root.mkdir()
        self.clock = fx.Clock(); self.m = fx.Meter(self.clock); self.key = secrets.token_bytes(32)
        self.pin_store = self.root / "pin-de-test.json"
        conf = json.loads((HERE / "eco_config.json").read_text(encoding="utf-8"))
        self.assertIs(conf["real_render_enabled"], False)          # le vrai fichier reste à false
        conf.update(real_render_enabled=self.REAL_ENABLED, diagnostic_h264_enabled=self.DIAG_ENABLED)
        self.settings = self.root / "reglages-de-test.json"
        self.settings.write_text(json.dumps(conf), encoding="utf-8")
        self.boot(True)
    def boot(self, create):
        self.e = Engine(self.root, self.key, initialize=create, clock=self.clock.wall, monotonic=self.clock.tick,
                        settings=self.settings, pin_store=self.pin_store)
        self.p = Panel(self.e, self.m, True)
    def tearDown(self):
        try: self.p.stop("test-close")
        finally: self.e.close()
        self.assertFalse(list(self.root.rglob("*.mp4")))
    # helpers
    def set_pin(self): self.e.configure_owner_pin(TEST_PIN, fx.TestCodeUI())   # A1.1 : enregistré au journal (empreinte du fichier)
    def q(self, sql, args=()):
        with self.e.gate.connection() as db: return db.execute(sql, args).fetchone()
    def n(self, sql, args=()): return self.q(sql, args)[0]
    def confirm(self, kind):
        self.p.apply(kind, TEST_PIN if kind == "arm" else ""); ch = self.p.snapshot()["challenge"]; self.assertTrue(ch, self.p.reason)
        self.p.apply("confirm", ch); return self.p.snapshot()
    def armed(self): self.assertEqual(self.confirm("arm")["status"], "Prêt")
    def cycle(self): self.armed(); return self.e.new_cycle()
    def grant(self, cid, pin=None): return self.e.issue_render_grant(pin or TEST_PIN, cid=cid, manifest=quiz.MANIFEST_SHA)
    def admit(self, cid, attempt, token): quiz.consume_once(self.e, cid, attempt, quiz.MANIFEST_SHA, token, self.m.read)
    def state_of(self, token):
        return self.n("SELECT state FROM render_grant WHERE token_hash=?", (real_auth._sha(token.encode()),))
    def guard(self): return tuple(self.q("SELECT consecutive,locked FROM pin_guard"))

class PinAndController(Base):
    def test_t01_no_pin_configured_refused(self):
        self.p.apply("arm", TEST_PIN)                                # A1.1 : sans PIN configuré, même le réarmement est refusé
        self.assertIn("Aucun PIN", self.p.reason); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
        with self.assertRaisesRegex(Blocked, "not configured"): self.e.issue_arm_grant(TEST_PIN)
        self.assertEqual(self.guard(), (0, 0)); self.assertEqual(self.n("SELECT COUNT(*) FROM render_grant"), 0)

    def test_t02_wrong_pin_refused_and_counted(self):
        self.set_pin(); cid = self.cycle()
        with self.assertRaisesRegex(Blocked, "owner PIN invalid"): self.grant(cid, WRONG)
        self.assertEqual(self.guard(), (1, 0))
        with self.assertRaisesRegex(Blocked, "owner PIN invalid"): self.grant(cid, "12345")   # format invalide : refusé, compté
        self.assertEqual(self.guard(), (2, 0))
        token, attempt = self.grant(cid)                            # bon PIN : remise à zéro des échecs consécutifs
        self.assertEqual(self.guard(), (0, 0)); self.assertEqual(self.state_of(token), "ISSUED")

    def test_t03_three_wrong_pins_lock_survives_restart_reset_only_by_tool(self):
        self.set_pin(); cid = self.cycle()
        token, _ = self.grant(cid)
        for i in range(3):
            with self.assertRaises(Blocked) as err: self.grant(cid, WRONG)
        self.assertIn("locked", str(err.exception)); self.assertEqual(self.guard(), (3, 1))
        self.assertEqual(self.state_of(token), "CANCELLED")         # blocage : autorisations annulées
        with self.assertRaisesRegex(Blocked, "locked"): self.grant(cid)   # même le bon PIN est refusé
        self.e.close(); self.boot(False)
        self.assertEqual(self.guard(), (3, 1))                      # survit au redémarrage
        self.p.apply("arm", TEST_PIN)                               # A1.1 M2 : réarmement refusé, PIN bloqué
        self.assertIn("bloqué", self.p.reason); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
        self.p.apply("reset-lock", TEST_PIN); self.assertIn("inconnue", self.p.reason)   # aucune commande du contrôleur
        self.p.apply("authorize", TEST_PIN); self.assertFalse(self.p.snapshot()["real_authorization"])
        with self.assertRaisesRegex(Blocked, "delay"): self.e.reset_pin_lock(TEST_PIN)   # avant le délai
        self.clock.t += real_auth.LOCK_DELAY_SECONDS
        with self.assertRaisesRegex(Blocked, "invalid"): self.e.reset_pin_lock(WRONG)
        self.assertEqual(self.guard(), (3, 1))
        with self.assertRaisesRegex(Blocked, "delay"): self.e.reset_pin_lock(TEST_PIN)   # un échec relance le délai
        self.clock.t += real_auth.LOCK_DELAY_SECONDS
        self.e.reset_pin_lock(TEST_PIN)                             # chemin de l'outil local (configure_pin.py)
        self.assertEqual(self.guard(), (0, 0))
        self.armed()                                                # après réarmement contrôlé du PIN

    def test_t04_injected_stdin_commands_without_pin_script_launched_controller(self):
        """Contrôleur lancé directement par un script, commandes injectées sur l'entrée : aucune autorisation."""
        # A2d : une configuration réelle peut exister ; son état (existence, nombre d'éléments, dates) doit rester
        # INCHANGÉ pendant le test, sans lecture de contenu. Le contrôleur reste en mode --ui-fixture.
        etat = lambda p: (p.exists(), len(list(p.rglob("*"))) if p.is_dir() else None, sorted(x.stat().st_mtime_ns for x in [p, *p.rglob("*")]) if p.exists() else None)
        config_avant = etat(owner_pin.DEFAULT_STORE.parent)
        py = sys.executable
        proc = subprocess.Popen([py, "-IBS", "-X", "utf8", str(HERE / "pipe_controller.py"), "--ui-fixture"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", cwd=str(HERE), creationflags=subprocess.CREATE_NO_WINDOW)
        lines = queue.Queue(); out = []
        threading.Thread(target=lambda: [lines.put(l) for l in proc.stdout], daemon=True).start()
        def view(pred, timeout=25):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                try: l = lines.get(timeout=.5)
                except queue.Empty: continue
                out.append(l)
                try: v = json.loads(l)
                except ValueError: continue
                if pred(v): return v
            raise AssertionError("pas de réponse attendue du contrôleur : " + "".join(out[-3:]))
        def send(s): proc.stdin.write(s + "\n"); proc.stdin.flush()
        try:
            view(lambda v: v["status"] == "STOP verrouillé")
            send("authorize " + WRONG)                              # en STOP : refus
            send("authorize")                                       # sans PIN
            send("arm")                                             # A1.1 M2 : réarmement sans PIN
            send("arm " + WRONG)                                    # réarmement avec un PIN, aucun PIN configuré
            v = view(lambda v: "Aucun PIN" in v["reason"] or "fichier du PIN non enregistré" in v["reason"])
            send("confirm " + "0" * 32)                             # confirmation inventée
            time.sleep(1.5)
            v = view(lambda v: True)
            self.assertEqual(v["status"], "STOP verrouillé"); self.assertFalse(v["real_authorization"])
            self.assertEqual(v["pending"], "")
            send("close"); proc.wait(15)
            self.assertEqual(etat(owner_pin.DEFAULT_STORE.parent), config_avant)   # config\ inchangé
        finally:
            if proc.poll() is None: proc.kill()
            for s in (proc.stdin, proc.stdout):
                try: s.close()
                except OSError: pass
        text = "".join(out)
        self.assertNotIn(WRONG, text)                               # le PIN injecté n'est jamais réaffiché
        self.assertFalse(any('"real_authorization": true' in l for l in out))

    def test_t05_panel_wrong_pin_and_good_pin_but_real_render_refused(self):
        self.set_pin(); self.armed(); self.confirm("start")         # cycle ouvert par une simulation
        self.p.apply("authorize", WRONG)
        self.assertIn("incorrect", self.p.reason); self.assertFalse(self.p.snapshot()["real_authorization"])
        self.p.apply("authorize", TEST_PIN)
        snap = self.p.snapshot(); self.assertTrue(snap["real_authorization"])
        self.assertIn("désactivé", self.p.reason)
        attempt, token = self.p.real_grant
        with self.assertRaises(PermissionError): self.e.render_h264(snap["cycle"], attempt, token)
        with self.assertRaises(PermissionError): self.admit(snap["cycle"], attempt, token)
        with self.assertRaises(PermissionError): h264_native.require_render_authorization()   # réglages réels
        self.assertEqual(self.state_of(token), "ISSUED")            # non consommée : rien n'a été admis
        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission WHERE scope='ADMIT_REAL_GTA_TRIAL'"), 0)
        self.p.apply("stop"); self.assertFalse(self.p.snapshot()["real_authorization"])
        self.assertEqual(self.state_of(token), "CANCELLED")

    def test_t06_diagnostic_disabled(self):
        self.set_pin(); self.armed()
        with self.assertRaisesRegex(Blocked, "diagnostic disabled"): self.e.inspect_h264("h264-check")

    def test_t07_no_trace_of_pin_or_token(self):
        self.set_pin(); self.armed(); self.confirm("start")
        reasons = []
        for pin in (WRONG, TEST_PIN):
            self.p.apply("authorize", pin); reasons.append(self.p.reason); reasons.append(json.dumps(self.p.snapshot()))
        attempt, token = self.p.real_grant
        try: self.admit(self.p.snapshot()["cycle"], attempt, token)
        except Exception as e: reasons.append(repr(e))
        dump = []
        with self.e.gate.connection() as db:
            for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                dump += [repr(tuple(r)) for r in db.execute(f"SELECT * FROM {t}")]
        blob = "\n".join(dump + reasons) + (self.root / "simulation.sqlite").read_bytes().decode("latin-1")
        self.assertNotIn(TEST_PIN, blob); self.assertNotIn(token, blob)
        self.assertNotIn(TEST_PIN, self.pin_store.read_text(encoding="ascii"))
        details = [r[0] for r in db_rows(self.e, "SELECT detail FROM event WHERE action LIKE 'GRANT_%' OR action LIKE 'PIN_%'")]
        self.assertTrue(details) ; self.assertTrue(all(len(d) < 120 for d in details))

    def test_t08_pin_store_scrypt_parameters_and_formats(self):
        self.assertEqual(128 * owner_pin.SCRYPT["r"] * owner_pin.SCRYPT["n"], 16 * 2**20)   # ~16 Mio par vérification
        rec = owner_pin.make_record(TEST_PIN)
        self.assertTrue(owner_pin.verify(rec, TEST_PIN)); self.assertFalse(owner_pin.verify(rec, WRONG))
        for bad in ("12345", "abcdef", "12 3456", "1" * 13, 123456):
            with self.subTest(bad=bad), self.assertRaises((ValueError, AttributeError)): owner_pin.make_record(bad)
        weak = dict(rec, n=2**10); p = self.root / "faible.json"; p.write_text(json.dumps(weak), encoding="ascii")
        with self.assertRaises(ValueError): owner_pin.load(p)
        self.set_pin()
        with self.assertRaises(FileExistsError): owner_pin.save(self.pin_store, rec)      # jamais d'écrasement silencieux

    def test_t09_launch_tickets(self):
        f = self.root / "w"; f.mkdir()
        with self.assertRaisesRegex(PermissionError, "required"): worker_tree.FixtureTree(f, "short")
        with self.assertRaisesRegex(PermissionError, "issued"): worker_tree.FixtureTree(f, "short", ticket=worker_tree.LaunchTicket("f" * 32))
        with self.assertRaises(ValueError): worker_tree.test_ticket(f, "h264-render-once")      # test : modes fictifs seulement
        forged = worker_tree._issue(f, "h264-check", "test", "test")                           # portée test sur mode réel
        with self.assertRaisesRegex(PermissionError, "scope"): worker_tree.FixtureTree(f, "h264-check", ticket=forged)
        t = worker_tree.engine_ticket(f, "h264-check", "a" * 32)
        with self.assertRaisesRegex(PermissionError, "mode"): worker_tree.FixtureTree(f, "h264-stubborn-child", ticket=t)
        t = worker_tree.test_ticket(f, "short")
        with self.assertRaisesRegex(PermissionError, "folder"): worker_tree.FixtureTree(self.root, "short", ticket=t)
        t = worker_tree.test_ticket(f, "short")
        with patch.object(worker_tree, "_now", lambda: time.monotonic() + worker_tree.TICKET_TTL_SECONDS + 1):
            with self.assertRaisesRegex(PermissionError, "fresh"): worker_tree.FixtureTree(f, "short", ticket=t)
        t = worker_tree.test_ticket(f, "short")
        with self.assertRaisesRegex(AssertionError, "interdite"): worker_tree.FixtureTree(f, "short", ticket=t)  # ticket valide
        with self.assertRaisesRegex(PermissionError, "issued"): worker_tree.FixtureTree(f, "short", ticket=t)     # réutilisé
        t = worker_tree.engine_ticket(f, "h264-check", "b" * 32)
        with self.assertRaisesRegex(AssertionError, "interdite"): worker_tree.FixtureTree(f, "h264-check", ticket=t)

    def test_t10_batch_closed_and_limited_to_one(self):
        self.set_pin(); cid = self.cycle(); token, attempt = self.grant(cid)
        batch = self.n("SELECT batch FROM render_grant")
        with self.assertRaises(sqlite3.IntegrityError), self.e.gate.connection() as db:
            db.execute("INSERT INTO grant_job VALUES(?,2,?)", (batch, uuid.uuid4().hex))      # lot fermé
        with self.assertRaises(sqlite3.IntegrityError), self.e.gate.connection() as db:
            db.execute("INSERT INTO grant_batch VALUES(?,5,0,0)", (uuid.uuid4().hex,))        # lot de 5 refusé en A1

def db_rows(engine, sql):
    with engine.gate.connection() as db: return db.execute(sql).fetchall()

class Admission(Base):
    """Réglages de TEST où real_render_enabled=true : seule la consommation de l'autorisation dans la transaction
    d'admission est exercée (aucun encodeur, aucune pose réelle, aucun processus)."""
    REAL_ENABLED = True
    def ready(self):
        self.set_pin(); cid = self.cycle(); token, attempt = self.grant(cid); return cid, token, attempt

    def test_a01_absent_malformed_fake_and_other_attempt_refused(self):
        cid, token, attempt = self.ready()
        for bad in (None, "", "zz", token[:-1], synthetic_confirmation(self.key, quiz.FIXTURE_ACTION, 1, {})):
            with self.subTest(bad=type(bad).__name__), self.assertRaises(Blocked): self.admit(cid, attempt, bad)
        with self.assertRaisesRegex(Blocked, "attempt"): self.admit(cid, uuid.uuid4().hex, token)
        self.assertEqual(self.state_of(token), "ISSUED")
        self.assertIsNone(self.q("SELECT * FROM start_cadence"))

    def test_a02_valid_admission_then_reuse_refused(self):
        cid, token, attempt = self.ready()
        self.admit(cid, attempt, token)
        self.assertEqual(self.state_of(token), "CONSUMED")
        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission WHERE scope='ADMIT_REAL_GTA_TRIAL'"), 1)
        self.assertIsNotNone(self.q("SELECT * FROM start_cadence"))  # même transaction : cadence consommée
        # Réutilisation : refusée par l'autorisation elle-même (usage unique), avant la clé unique de quiz_admission.
        with self.assertRaisesRegex(Blocked, "refused: state$"): self.admit(cid, attempt, token)

    def test_a03_expired_and_windows_clock_cannot_extend(self):
        cid, token, attempt = self.ready()
        exp = self.n("SELECT expires_mono FROM render_grant")
        base = self.clock.wall
        self.e.clock = lambda: base() + 3600                     # horloge Windows avancée d'une heure
        self.assertEqual(self.n("SELECT expires_mono FROM render_grant"), exp)   # l'échéance ne bouge pas
        self.clock.t += real_auth.GRANT_TTL_SECONDS              # horloge monotone : délai écoulé
        with self.assertRaisesRegex(Blocked, "fresh"): self.admit(cid, attempt, token)
        self.assertEqual(self.state_of(token), "ISSUED")

    def test_a04_restart_invalidates_and_instance_checked(self):
        cid, token, attempt = self.ready()
        self.e.close(); self.boot(False); self.armed()
        self.assertEqual(self.state_of(token), "CANCELLED")
        with self.assertRaises(Blocked): self.admit(cid, attempt, token)   # réutilisation après redémarrage
        # Autorisation forgée encore « ISSUED » mais issue d'une autre instance : refus « instance ».
        t2 = secrets.token_hex(32)
        self.clock.t += 21600; cid = self.e.new_cycle()                    # nouveau cycle (règle des 6 h)
        with self.e.gate.tx() as db:
            b = uuid.uuid4().hex; a = uuid.uuid4().hex; ep = self.e.gate.state(db)[1]
            db.execute("INSERT INTO grant_batch VALUES(?,1,0,0)", (b,)); db.execute("INSERT INTO grant_job VALUES(?,1,?)", (b, a))
            db.execute("UPDATE grant_batch SET closed=1 WHERE id=?", (b,))
            db.execute("INSERT INTO render_grant VALUES(?,?,?,?,?,?,?,?,?,?,?,'ISSUED')",
                       (real_auth._sha(t2.encode()), "render", b, 1, a, cid, quiz.MANIFEST_SHA, real_auth.settings_sha(self.e),
                        ep, "autre-instance", self.clock.t + 60))
        with self.assertRaisesRegex(Blocked, "instance"): self.admit(cid, a, t2)

    def test_a05_stop_between_authorization_and_launch(self):
        cid, token, attempt = self.ready()
        self.p.apply("stop")
        self.assertEqual(self.state_of(token), "CANCELLED")
        self.armed()
        with self.assertRaises(Blocked): self.admit(cid, attempt, token)

    def test_a06_controller_close_cancels(self):
        cid, token, attempt = self.ready()
        self.e.close(); self.boot(False)
        self.assertEqual(self.state_of(token), "CANCELLED")

    def test_a07_two_simultaneous_requests_one_admitted(self):
        cid, token, attempt = self.ready()
        def go(_):
            try: self.admit(cid, attempt, token); return 1
            except Blocked: return 0
        with ThreadPoolExecutor(6) as pool: self.assertEqual(sum(pool.map(go, range(12))), 1)
        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission"), 1)

    def test_a08_low_ram_refused_without_consuming_grant_or_cadence(self):
        cid, token, attempt = self.ready()
        self.m.ram = 700 * 2**20   # A2e-3 : plancher 768 Mio
        with self.assertRaises(rest.ResourcePause): self.admit(cid, attempt, token)
        self.assertEqual(self.state_of(token), "ISSUED"); self.assertIsNone(self.q("SELECT * FROM start_cadence"))
        self.m.ram = 2 * GIB; self.admit(cid, attempt, token); self.assertEqual(self.state_of(token), "CONSUMED")

    def test_a09_settings_changed_after_authorization(self):
        cid, token, attempt = self.ready()
        conf = json.loads(self.settings.read_text(encoding="utf-8")); conf["note"] = "modifié"
        self.settings.write_text(json.dumps(conf), encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "settings"): self.admit(cid, attempt, token)

    def test_a10_lock_cancels_and_blocks_consumption(self):
        cid, token, attempt = self.ready()
        for _ in range(3):
            with self.assertRaises(Blocked): self.grant(cid, WRONG)
        self.assertEqual(self.state_of(token), "CANCELLED")
        with self.assertRaises(Blocked): self.admit(cid, attempt, token)

    def test_a11_batch_job_mismatch_refused(self):
        cid, token, attempt = self.ready()
        with self.e.gate.connection() as db:
            db.execute("DROP TRIGGER grant_job_closed_batch")   # base de test seulement : simuler une altération
            db.execute("UPDATE grant_job SET attempt=? WHERE attempt=?", (uuid.uuid4().hex, attempt))
        with self.assertRaisesRegex(Blocked, "batch"): self.admit(cid, attempt, token)

    def forge(self, cid, **over):
        """Insère une autorisation altérée (base de test) ; chaque altération doit être refusée par SON contrôle."""
        token = secrets.token_hex(32); attempt = uuid.uuid4().hex; b = uuid.uuid4().hex
        with self.e.gate.tx() as db:
            ep = self.e.gate.state(db)[1]
            db.execute("INSERT INTO grant_batch VALUES(?,1,0,0)", (b,)); db.execute("INSERT INTO grant_job VALUES(?,1,?)", (b, attempt))
            db.execute("UPDATE grant_batch SET closed=1 WHERE id=?", (b,))
            row = dict(token_hash=real_auth._sha(token.encode()), purpose="render", batch=b, job_index=1, attempt=attempt,
                       cycle=cid, manifest=quiz.MANIFEST_SHA, settings_sha=real_auth.settings_sha(self.e), epoch=ep,
                       instance=self.e.instance, expires_mono=self.clock.t + 60, state="ISSUED")
            row.update(over)
            db.execute(f"INSERT INTO render_grant({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
        return token, attempt

    def test_a12_each_check_refuses_by_name(self):
        self.set_pin(); cid = self.cycle()
        cases = [("state", dict(state="CONSUMED")), ("purpose", dict(purpose="diagnostic")), ("instance", dict(instance="x")),
                 ("fresh", dict(expires_mono=self.clock.t - 1)), ("cycle", dict(cycle=cid + 999)),
                 ("manifest", dict(manifest="f" * 64)), ("settings", dict(settings_sha="0" * 64)), ("epoch", dict(epoch=-1))]
        for name, over in cases:
            with self.subTest(check=name):
                token, attempt = self.forge(cid, **over)
                with self.assertRaisesRegex(Blocked, "refused: " + name + "$"): self.admit(cid, attempt, token)
        with self.assertRaisesRegex(Blocked, "refused: exists$"): self.admit(cid, uuid.uuid4().hex, secrets.token_hex(32))
        token, attempt = self.forge(cid)
        with self.assertRaisesRegex(Blocked, "refused: attempt$"): self.admit(cid, uuid.uuid4().hex, token)
        other = "e" * 64                                            # autre manifeste présenté par l'appelant
        with self.assertRaisesRegex(Blocked, "refused: manifest$"):
            quiz.consume_once(self.e, cid, attempt, other, token, self.m.read)
        with self.e.gate.tx() as db: db.execute("UPDATE pin_guard SET locked=1")   # blocage posé après délivrance
        token, attempt = self.forge(cid)
        with self.assertRaisesRegex(Blocked, "refused: pin_not_locked$"): self.admit(cid, attempt, token)
        self.assertIsNone(self.q("SELECT * FROM start_cadence"))

    def test_a13_engine_refuses_grant_under_stop(self):
        self.set_pin(); cid = self.cycle(); self.e.stop("test")
        with self.assertRaises(Blocked): self.grant(cid)
        self.assertEqual(self.n("SELECT COUNT(*) FROM render_grant WHERE purpose='render'"), 0); self.assertEqual(self.guard(), (0, 0))

class Diagnostic(Base):
    DIAG_ENABLED = True
    def test_d01_enabled_needs_ram_and_pin_grant(self):
        self.set_pin(); self.armed()
        with self.assertRaises(rest.ResourcePause): self.e.inspect_h264("h264-check", reading=None)   # pas de mesure
        self.m.ram = 700 * 2**20   # A2e-3 : plancher 768 Mio
        with self.assertRaises(rest.ResourcePause): self.e.inspect_h264("h264-check", reading=self.m.read)
        self.m.ram = 2 * GIB
        with self.assertRaisesRegex(Blocked, "authorization"): self.e.inspect_h264("h264-check", reading=self.m.read)
        self.assertEqual(list(self.root.glob("*/control-only")), [])            # aucun dossier, aucun processus
        self.assertIsNone(self.q("SELECT * FROM start_cadence"))                # hors cadence

if __name__ == "__main__":
    unittest.main(verbosity=2)
