"""Phase A1.2c-2 — ancres réelles (préparation) : écrivain/lecteur du Journal d'événements en ctypes, real_anchors,
armement explicite, branchement de pipe_controller.main() et configure_pin.main().
TOUT est simulé : un FAUX advapi32 est installé pour tout ce module (il échoue sur tout appel d'écriture réel) ;
aucune écriture dans le vrai Journal, aucune ancre B réelle, aucun main() appelé, contrôleur réel jamais lancé."""
import ctypes
import json
import os
from pathlib import Path
import re
import struct
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_a1_2b import AB, UI, TEST_PIN
from adaptive import Engine
from pilot import Panel
from stop_lab import Blocked
import anchors
import eventlog_anchor as EL

# --- Faux advapi32 -------------------------------------------------------------------------------------------------
class GuardApi:
    """Garde de module : toute tentative d'écriture réelle échoue ; toute lecture échoue."""
    def OpenEventLogW(self, *a): return 0
    def ReadEventLogW(self, *a): return 0
    def CloseEventLog(self, *a): return 1
    def RegisterEventSourceW(self, *a): raise AssertionError("écriture réelle interdite dans les tests")
    def ReportEventW(self, *a): raise AssertionError("écriture réelle interdite dans les tests")
    def DeregisterEventSource(self, *a): raise AssertionError("écriture réelle interdite dans les tests")
    def last_error(self): return 5

_guard = patch.object(EL, "_load_api", lambda: GuardApi())
def setUpModule(): _guard.start()
def tearDownModule(): _guard.stop()

def build(number, source, event_id, strings, *, sig=EL.ELF_LOG_SIGNATURE, trailer_ok=True, string_offset=None):
    """Fabrique un EVENTLOGRECORD conforme à la documentation Microsoft (en-tête de 56 octets)."""
    src = (source + "\0").encode("utf-16-le"); comp = "PC\0".encode("utf-16-le")
    off = EL.HEADER.size + len(src) + len(comp)
    strs = b"".join((s + "\0").encode("utf-16-le") for s in strings)
    body = off + len(strs); pad = (-(body + 4)) % 4; length = body + pad + 4
    head = EL.HEADER.pack(length, sig, number, 0, 0, event_id, 4, len(strings), 0, 0, 0,
                          off if string_offset is None else string_offset, 0, 0, 0, 0)
    return head + src + comp + strs + b"\0" * pad + struct.pack("<I", length if trailer_ok else length + 4)

def anchor_str(entry): return EL.PREFIX + json.dumps(entry, separators=(",", ":"))

class FakeLogApi:
    """Faux journal en mémoire, au niveau de l'API (ReportEventW enregistre ; ReadEventLogW restitue)."""
    def __init__(self, *, block=None):
        self.records, self.calls, self.err, self.fail_read, self.fail_write, self.block = [], [], 0, False, False, block
        self.pos = 0; self.open_handles = 0
    def OpenEventLogW(self, server, name):
        self.calls.append(("open", server, name))
        if self.fail_read: self.err = 5; return 0
        self.pos = 0; self.open_handles += 1; return 11
    def ReadEventLogW(self, h, flags, offset, buf, size, pread, pneeded):
        self.calls.append(("read", flags, size))
        if self.pos >= len(self.records): self.err = EL.ERROR_HANDLE_EOF; return 0
        data = self.records[self.pos]
        if len(data) > size: pneeded._obj.value = len(data); self.err = EL.ERROR_INSUFFICIENT_BUFFER; return 0
        ctypes.memmove(buf, data, len(data)); pread._obj.value = len(data); self.pos += 1; return 1
    def CloseEventLog(self, h): self.open_handles -= 1; return 1
    def RegisterEventSourceW(self, server, source):
        self.calls.append(("register", server, source)); return 0 if self.fail_write else 22
    def ReportEventW(self, h, etype, cat, eid, sid, n, size, strings, data):
        s = strings[0]; self.calls.append(("report", h, etype, cat, eid, sid, n, size, s, data))
        self.records.append(build(len(self.records) + 1, "ViralAgent", eid, [s])); return 1
    def DeregisterEventSource(self, h): self.calls.append(("deregister", h)); return 1
    def last_error(self): return self.err

class Armed:
    """Armement LIMITÉ à un bloc de test (jamais un main()) ; toujours désarmé à la sortie."""
    def __enter__(self): anchors.arm_real_anchors()
    def __exit__(self, *a): anchors._REAL_ARMED[0] = False

# --- 1. Analyse d'EVENTLOGRECORD ------------------------------------------------------------------------------------
class Parser(unittest.TestCase):
    def test_e01_valid_and_invalid_records(self):
        good = dict(install="a" * 32, generation=1)
        buf = b"".join([
            build(5, "ViralAgent", 4100, [anchor_str(dict(good, n=5))]),
            build(2, "ViralAgent", 4100, [anchor_str(dict(good, n=2))]),               # ordre par numéro
            build(6, "AutreSource", 4100, [anchor_str(good)]),                         # autre source
            build(7, "ViralAgent", 4101, [anchor_str(good)]),                          # autre ID
            build(8, "ViralAgent", 4100, ["sans préfixe " + json.dumps(good)]),         # préfixe absent
            build(9, "ViralAgent", 4100, [EL.PREFIX + "{json invalide"]),               # JSON invalide
            build(10, "ViralAgent", 4100, [EL.PREFIX + "[1,2]"]),                        # pas un objet
            build(11, "ViralAgent", 4100, [EL.PREFIX + "x" * EL.MAX_CHARS]),             # chaîne trop longue
            build(12, "ViralAgent", 4100, [anchor_str(good), "deux"]),                  # deux chaînes
            build(13, "ViralAgent", 4100, [anchor_str(good)], sig=0x1234),              # signature fausse
            build(14, "ViralAgent", 4100, [anchor_str(good)], string_offset=10**6),     # décalage hors limites
            build(15, "ViralAgent", 4100, [anchor_str(good)], trailer_ok=False),        # longueur finale fausse
        ])
        entries = EL.decode_entries(EL.parse_records(buf))
        self.assertEqual([e["n"] for e in entries], [2, 5])
    def test_e02_truncated_buffer_stops_safely(self):
        buf = build(1, "ViralAgent", 4100, [anchor_str({"n": 1})]) + b"\x40\x00\x00\x00junk"
        self.assertEqual(len(EL.parse_records(buf)), 1)
        self.assertEqual(EL.parse_records(b""), []); self.assertEqual(EL.parse_records(b"\xff" * 80), [])

# --- 2. Lecture et écriture simulées --------------------------------------------------------------------------------
class Writer(unittest.TestCase):
    def test_w01_append_parameters(self):
        api = FakeLogApi(); c = EL.WindowsEventLog(lambda: api)
        with Armed(): c.append({"status": "confirmed", "generation": 3})
        reg = [x for x in api.calls if x[0] == "register"][0]; rep = [x for x in api.calls if x[0] == "report"][0]
        self.assertEqual(reg[1:], (None, "ViralAgent"))
        self.assertEqual(rep[2:8], (EL.EVENTLOG_INFORMATION_TYPE, 0, 4100, None, 1, 0))   # type, catégorie, ID, 1 chaîne
        self.assertTrue(rep[8].startswith("VIRALAGENT-ANCHOR v1 ")); self.assertLess(len(rep[8]), 31839)
        self.assertIsNone(rep[9]); self.assertIn(("deregister", 22), api.calls)
        self.assertEqual(c.read(), [{"generation": 3, "status": "confirmed"}])                # aller-retour
        self.assertEqual([x for x in api.calls if x[0] == "open"][-1][1:], (None, "Application"))
        self.assertEqual(api.open_handles, 0)
    def test_w02_append_refused_without_arming_no_advapi_call(self):
        def loader(): raise AssertionError("advapi32 chargé sans armement")
        self.assertFalse(anchors.real_anchors_armed())
        with self.assertRaisesRegex(anchors.AnchorUnavailable, "not armed"): EL.WindowsEventLog(loader).append({"a": 1})
    def test_w03_errors(self):
        api = FakeLogApi(); c = EL.WindowsEventLog(lambda: api)
        with Armed():
            with self.assertRaisesRegex(anchors.AnchorUnavailable, "too long"): c.append({"x": "y" * 40000})
            api.fail_write = True
            with self.assertRaisesRegex(anchors.AnchorUnavailable, "RegisterEventSourceW"): c.append({"a": 1})
            api.fail_write = False
            with patch.object(api, "ReportEventW", lambda *a: 0):
                with self.assertRaisesRegex(anchors.AnchorUnavailable, "ReportEventW"): c.append({"a": 1})
            def boom(): raise OSError("x")
            with self.assertRaises(anchors.AnchorUnavailable): EL.WindowsEventLog(boom).append({"a": 1})
        api.fail_read = True; self.assertIsNone(c.read())                                    # ouverture refusée
        api.fail_read = False
        with patch.object(api, "ReadEventLogW", lambda *a: (setattr(api, "err", 5), 0)[1]): self.assertIsNone(c.read())
        self.assertIsNone(EL.WindowsEventLog(boom).read())
    def test_w04_large_record_buffer_resized(self):
        api = FakeLogApi(); c = EL.WindowsEventLog(lambda: api)
        api.records.append(build(1, "ViralAgent", 4100, [anchor_str({"big": "z" * 20000}) ]))
        api.records.append(build(2, "ViralAgent", 4100, [anchor_str({"n": 2})]))
        big = build(3, "ViralAgent", 4100, ["x" * 40000]); api.records.append(big)          # > 64 Kio : redimensionné
        entries = c.read()
        self.assertEqual(len(entries), 2); self.assertTrue(any(x[0] == "read" and x[2] == len(big) for x in api.calls))
    def test_w05_module_guard_installed(self):
        api = EL._load_api(); self.assertIsInstance(api, GuardApi)
        with self.assertRaises(AssertionError): api.RegisterEventSourceW(None, "ViralAgent")
        self.assertIsNone(EL.WindowsEventLog().read())

# --- 3. Intégration au moteur : C réelle simulée ---------------------------------------------------------------------
class EngineWithWindowsLog(AB):
    def boot(self, create):
        import test_a1_2b
        test_a1_2b.CURRENT[0] = self
        if not hasattr(self, "api"):
            self.api = FakeLogApi(); self.Bpath = self.root / "ancre-b-de-test" / "anchor.json"
        self.C = EL.WindowsEventLog(lambda: self.api)
        self.e = Engine(self.root, self.key, initialize=create, clock=self.clock.wall, monotonic=self.clock.tick,
                        settings=self.settings, pin_store=self.pin_store,
                        anchors=anchors.Anchors(anchors.FileAnchorB(self.Bpath), self.C))
        self.p = Panel(self.e, self.m, True)
    def c_top(self): return anchors._c_views(self.C.read() or [], None)[0]
    def test_g01_install_roundtrip_then_api_failure_blocks(self):
        with Armed():
            self.install(); self.assertIsNone(self.status())
            self.assertEqual(self.c_top()["generation"], 1)                                   # relu depuis les tampons
            self.e.issue_arm_grant(TEST_PIN)
            self.api.fail_read = True                                                        # API en échec
            self.assertEqual(self.status(), "C unavailable")
            with self.assertRaisesRegex(Blocked, "C unavailable"): self.e.issue_arm_grant(TEST_PIN)
            self.api.fail_read = False; self.api.fail_write = True
            with self.assertRaises(anchors.AnchorUnavailable): self.e.replace_owner_pin(TEST_PIN, "1" * 11)
            self.assertIsNone(self.Bpath.exists() and self.B()["pending"])                   # attente annulée
    def test_g02_unarmed_writer_means_C_unavailable_never_bypass(self):
        with Armed(): self.install()
        self.assertFalse(anchors.real_anchors_armed())
        with self.assertRaises(anchors.AnchorUnavailable): self.e.replace_owner_pin(TEST_PIN, "2" * 11)
        self.assertEqual(self.J()["sequence"], 1)                                             # rien changé

# --- 4. real_anchors, armement, branchement des main() --------------------------------------------------------------
class RealAnchors(unittest.TestCase):
    def tearDown(self): anchors._REAL_ARMED[0] = False
    def test_r01_refusals(self):
        self.assertTrue(anchors.REAL_B_AUTHORIZED)
        with self.assertRaisesRegex(Blocked, "not armed"): anchors.real_anchors("console-locale")   # sans armement
        with Armed():
            for essai in ("autre", "console-locale2", "", "../console-locale"):
                with self.assertRaisesRegex(Blocked, "only the console-locale"): anchors.real_anchors(essai)
            with patch.object(anchors, "REAL_B_AUTHORIZED", False):
                with self.assertRaisesRegex(Blocked, "REAL_B_AUTHORIZED"): anchors.real_anchors("console-locale")
    def test_r02_same_real_anchors_no_write(self):
        etat = lambda p: (p.exists(), len(list(p.rglob("*"))) if p.is_dir() else None, sorted(x.stat().st_mtime_ns for x in [p, *p.rglob("*")]) if p.exists() else None)   # A2d : existence, nombre d'éléments, dates (aucun contenu lu)
        before = etat(anchors.REAL_B_DIR)
        with Armed():
            a1, a2 = anchors.real_anchors("console-locale"), anchors.real_anchors("console-locale")
        expected = Path(os.environ["LOCALAPPDATA"]) / "ViralAgent" / "console-locale" / "anchor-b.json"
        self.assertEqual(a1.b.path, expected.resolve()); self.assertEqual(a1.b.path, a2.b.path)
        self.assertIsInstance(a1.c, EL.WindowsEventLog); self.assertIsInstance(a2.c, EL.WindowsEventLog)
        self.assertEqual(etat(anchors.REAL_B_DIR), before)                                     # état inchangé
        self.assertFalse(anchors.real_anchors_armed())
    def test_r03_main_functions_wired_statically(self):
        cp = (HERE / "configure_pin.py").read_text(encoding="utf-8")
        main_cp = cp[cp.index("def main("):]
        self.assertLess(main_cp.index("anchors.arm_real_anchors()"), main_cp.index("anchors.real_anchors(argv[1])"))
        self.assertIn("run(argv, anchors=real", main_cp)
        pc = (HERE / "pipe_controller.py").read_text(encoding="utf-8")
        main_pc = pc[pc.index("def main("):]
        self.assertIn("real=None", main_pc)
        block = main_pc[main_pc.index("if not test:"):main_pc.index("engine=Engine(")]
        self.assertLess(block.index("anchors.arm_real_anchors()"), block.index("anchors.real_anchors(root.name)"))
        self.assertIn("anchors=real)", main_pc[main_pc.index("engine=Engine("):])
        self.assertIn('root=base/(uuid.uuid4().hex if test else "console-locale")', main_pc)   # mode réel = console-locale
    def test_r04_no_suite_calls_main_or_real_anchors(self):
        """Lecture du texte de TOUTES les suites (arbre syntaxique : vrais appels, pas les commentaires)."""
        import ast
        suites = sorted(HERE.glob("test_*.py")); self.assertGreaterEqual(len(suites), 14)
        for f in suites:
            calls = set()
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call):
                    fn = node.func
                    if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                        calls.add(fn.value.id + "." + fn.attr)
                    elif isinstance(fn, ast.Name):
                        calls.add(fn.id)
            for bad in ("configure_pin.main", "pipe_controller.main", "main", "arm_real_anchors", "anchors.arm_real_anchors"):
                if f.name == "test_a1_2c2.py" and bad == "anchors.arm_real_anchors":
                    continue              # uniquement dans la classe Armed (bloc de test, désarmé à la sortie)
                self.assertNotIn(bad, calls, f"{f.name} appelle {bad}()")
            if f.name != "test_a1_2c2.py":   # seule exception : ce module, armé localement, faux advapi32, aucune écriture
                self.assertNotIn("anchors.real_anchors", calls, f"{f.name} appelle real_anchors()")
                self.assertNotIn("real_anchors", calls, f"{f.name} appelle real_anchors()")
    def test_r05_fileanchor_real_path_refused_without_arming(self):
        with self.assertRaisesRegex(Blocked, "arms it"):
            anchors.FileAnchorB(anchors.REAL_B_DIR / "console-locale" / "anchor-b.json")

if __name__ == "__main__":
    unittest.main(verbosity=2)
