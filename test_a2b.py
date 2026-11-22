"""Phase A2b — security_status.py : lecture seule stricte. Données de TEST uniquement (journal, ancre B, fichier PIN et
ancre C de test injectés dans des dossiers temporaires de la copie). Jamais lancé sur la configuration réelle ;
aucun main() de configure_pin / pipe_controller ; aucun real_anchors ; faux advapi32 de garde pour tout le module."""
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_a1_2b import AB, UI, TEST_PIN
from test_a1_2c2 import GuardApi
from stop_lab import Blocked
import anchors
import eventlog_anchor as EL
import recovery_code
import security_status as SS

_guard = patch.object(EL, "_load_api", lambda: GuardApi())
def setUpModule(): _guard.start()
def tearDownModule(): _guard.stop()

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None

class CountingLog(anchors.MemoryEventLog):
    def __init__(self):
        super().__init__(); self.appends = 0
    def append(self, entry):
        self.appends += 1; super().append(entry)

class Status(AB):
    def boot(self, create):
        if not hasattr(self, "C"):
            self.C = CountingLog(); self.Bpath = self.root / "ancre-b-de-test" / "anchor.json"
        super().boot(create)
    def status(self, **kw):
        out = []
        code = SS.main(["console-locale"], root=self.root, pin_store=self.pin_store, settings=self.settings,
                       b_anchor=anchors.ReadOnlyAnchorB(self.Bpath), c_anchor=self.C, out=out.append, **kw)
        return code, "\n".join(out)
    def files(self):
        # le fichier de verrou du contrôleur ouvert est verrouillé (octet) : sa taille fait foi, pas son contenu
        return {p.relative_to(self.root).as_posix(): (("taille", p.stat().st_size) if p.name.endswith(".owner.lock") else sha(p))
                for p in sorted(self.root.rglob("*")) if p.is_file()}
    def run_untouched(self):
        """Exécute l'outil et prouve qu'il n'a RIEN écrit (journal, B, PIN, dossiers, C)."""
        before, n = self.files(), self.C.appends
        entries = json.dumps(self.C.entries)
        dirs = sorted(str(p) for p in self.root.rglob("*") if p.is_dir())
        code, text = self.status()
        self.assertEqual(self.files(), before); self.assertEqual(self.C.appends, n)
        self.assertEqual(json.dumps(self.C.entries), entries)
        self.assertEqual(sorted(str(p) for p in self.root.rglob("*") if p.is_dir()), dirs)
        return code, text

    def test_s01_conform_writes_nothing_controller_open(self):
        code = self.install()
        self.assertIsNotNone(self.e)                                              # contrôleur de TEST ouvert
        rc, text = self.run_untouched()
        self.assertEqual(rc, 0); self.assertIn("Ancres : conforme", text); self.assertIn("RÉSULTAT : conforme", text)
        self.assertIn("PIN configuré : oui", text); self.assertIn("PIN bloqué : non", text)
        self.assertIn("Fichier du PIN conforme au journal : oui", text)
        J = self.J(); self.assertIn(f"Génération : 1 ; installation : {J['install'][:8]}…", text)
        self.assertIn("2 entrée(s) « ViralAgent »", text)
        self.assertIn("real_render_enabled : False ; diagnostic_h264_enabled : False", text)

    def test_s02_no_secret_displayed(self):
        code = self.install(); self.e.issue_arm_grant(TEST_PIN)
        rc, text = self.run_untouched()
        pin = json.loads(self.pin_store.read_text()); J = self.J(); rec = J["recovery"]
        for secret in (TEST_PIN, pin["salt"], pin["hash"], rec["salt"], rec["hash"], json.dumps(rec),
                       J["install"], code, code.replace("-", ""), sha(self.pin_store)):
            self.assertNotIn(secret, text)
        with self.e.gate.connection() as db: token_hashes = [r[0] for r in db.execute("SELECT token_hash FROM render_grant")]
        for th in token_hashes: self.assertNotIn(th, text); self.assertNotIn(th[:12], text)

    def test_s03_each_anchor_state(self):
        cases = []
        self.install(); cases.append(("conforme", 0))
        def check(label, expected_text, expected_code):
            rc, text = self.run_untouched()
            self.assertIn("Ancres : " + expected_text, text, label); self.assertEqual(rc, expected_code, label)
            self.assertIn("RÉSULTAT : " + ("BLOQUANT" if expected_code else "conforme"), text)
        check("conforme", "conforme", 0)
        saved = list(self.C.entries); self.C.flood()
        check("C indisponible", "ancre C (Journal d'événements) indisponible", 1)
        self.C.entries = list(saved)
        b = self.Bpath.read_bytes(); self.Bpath.unlink()
        check("B absente", "ancre B absente", 1)
        self.Bpath.write_bytes(b)
        data = json.loads(b); data["pending"] = dict(data["current"], recovery=recovery_code.make_record(recovery_code.generate(), 1))
        self.Bpath.write_text(json.dumps(data), encoding="utf-8")
        check("mixed", "modification interrompue non résolue", 1)
        data["pending"] = None; data["current"]["recovery"] = recovery_code.make_record(recovery_code.generate(), 1)
        self.Bpath.write_text(json.dumps(data), encoding="utf-8")
        check("divergence", "divergence entre le journal et les ancres", 1)
        self.Bpath.write_bytes(b)
        J = self.J(); fake = dict(install=J["install"], generation=2, sequence=2,
                                  recovery=recovery_code.make_record(recovery_code.generate(), 2))
        data = json.loads(b); data["current"] = fake; self.Bpath.write_text(json.dumps(data), encoding="utf-8")
        self.C.inject(dict(fake, status="confirmed", anomalies=[]))
        check("rollback", "RETOUR EN ARRIÈRE détecté", 1)
        self.C.entries = list(saved); self.Bpath.write_bytes(b)
        check("conforme à nouveau", "conforme", 0)
        self.e.close(); self.journal().unlink(); self.pin_store.unlink(); self.boot(True)
        check("journal réinitialisé", "journal réinitialisé alors qu'une installation existe", 1)

    def test_s04_no_install_and_pin_incidents(self):
        rc, text = self.run_untouched()
        self.assertEqual(rc, 0); self.assertIn("aucune installation de sécurité", text); self.assertIn("PIN configuré : non", text)
        self.install(); self.pin_store.write_text(self.pin_store.read_text() + " ", encoding="ascii")
        rc, text = self.run_untouched(); self.assertEqual(rc, 1); self.assertIn("NON (modifié)", text)
        self.pin_store.unlink(); rc, text = self.run_untouched(); self.assertEqual(rc, 1); self.assertIn("NON (absent)", text)

    def test_s05_locked_pin_and_open_incidents(self):
        self.install(); self.C.flood()
        try: self.e.issue_arm_grant(TEST_PIN)
        except Blocked: pass
        self.C.entries.clear()
        rc, text = self.run_untouched()
        self.assertIn("Incidents ouverts : C unavailable", text)
        self.assertIn("Ancre C : 0 entrée(s)", text)

    def test_s06_journal_without_security_tables_untouched(self):
        old = self.root / "ancien"; old.mkdir()
        db = sqlite3.connect(old / "simulation.sqlite"); db.execute("CREATE TABLE control(id INTEGER, state TEXT)"); db.commit(); db.close()
        before = sha(old / "simulation.sqlite")
        out = []
        rc = SS.main(["console-locale"], root=old, pin_store=old / "pin.json", settings=self.settings,
                     b_anchor=anchors.ReadOnlyAnchorB(old / "b.json"), c_anchor=anchors.MemoryEventLog(), out=out.append)
        self.assertEqual(rc, 0); self.assertIn("Journal sans tables de sécurité", "\n".join(out))
        self.assertEqual(sha(old / "simulation.sqlite"), before)
        self.assertEqual(sorted(p.name for p in old.iterdir()), ["simulation.sqlite"])   # ni -journal ni tables créés
        with sqlite3.connect(f"file:{(old / 'simulation.sqlite').as_posix()}?mode=ro", uri=True) as db:
            self.assertEqual([r[0] for r in db.execute("SELECT name FROM sqlite_master")], ["control"])

    def test_s07_read_errors_exit_2(self):
        out = []
        rc = SS.main(["console-locale"], root=self.root / "absent", pin_store=self.pin_store, settings=self.settings,
                     b_anchor=anchors.ReadOnlyAnchorB(self.Bpath), c_anchor=self.C, out=out.append)
        self.assertEqual(rc, 2); self.assertTrue(out[0].startswith("ERREUR DE LECTURE"))
        self.assertFalse((self.root / "absent").exists())

    def test_s08_other_essai_refused(self):
        for argv in (["autre"], [], ["console-locale", "x"], ["../console-locale"], ["console-locale2"]):
            out = []
            self.assertEqual(SS.main(argv, root=self.root, out=out.append), 2); self.assertIn("Usage", out[0])

    def test_s09_readonly_anchor_b(self):
        etat = lambda p: (p.exists(), len(list(p.rglob("*"))) if p.is_dir() else None, sorted(x.stat().st_mtime_ns for x in [p, *p.rglob("*")]) if p.exists() else None)   # A2d : existence, nombre d'éléments, dates (aucun contenu lu)
        reel_avant = etat(anchors.REAL_B_DIR)
        b = anchors.ReadOnlyAnchorB(self.Bpath)
        with self.assertRaisesRegex(Blocked, "read-only"): b.write({"x": 1})
        self.assertFalse(self.Bpath.exists())
        real = anchors.ReadOnlyAnchorB(anchors.REAL_B_DIR / "console-locale" / "anchor-b.json")   # sans armement, sans lecture
        self.assertFalse(anchors.real_anchors_armed())
        with self.assertRaisesRegex(Blocked, "read-only"): real.write({"x": 1})
        with self.assertRaisesRegex(Blocked, "config"): anchors.ReadOnlyAnchorB(HERE / "config" / "b.json")
        self.assertEqual(etat(anchors.REAL_B_DIR), reel_avant)                                  # état inchangé
        with self.assertRaises(Blocked): anchors.Anchors(b, self.C).b.write({})

    def test_s10_tool_never_uses_engine_or_writers(self):
        import ast
        tree = ast.parse((HERE / "security_status.py").read_text(encoding="utf-8"))
        names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree)
                 if isinstance(n, (ast.Attribute, ast.Name))}
        for forbidden in ("Engine", "startup", "reconcile", "record_incident", "watch_settings", "arm_real_anchors",
                          "real_anchors", "append", "write", "apply_change", "commit"):
            self.assertNotIn(forbidden, names, forbidden)
        self.assertIn("mode=ro", (HERE / "security_status.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
