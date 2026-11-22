"""Phase A1.2c-3 — cache de l'ancre C avec preuve de continuité (eventlog_anchor.WindowsEventLog).
TOUT est simulé : faux journal au niveau de l'API advapi32 (GetOldestEventLogRecord, GetNumberOfEventLogRecords,
ReadEventLogW séquentiel et SEEK, ReportEventW). Un faux advapi32 de garde est installé pour tout le module : aucun
appel réel. Aucune écriture dans le vrai Journal, aucune ancre réelle, aucun main()."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
from pathlib import Path
import random
import struct
import sys
import threading
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_a1_2b import AB, UI, TEST_PIN
from test_a1_2c2 import GuardApi, build, anchor_str, Armed
from adaptive import Engine
from pilot import Panel
from stop_lab import Blocked
import anchors
import eventlog_anchor as EL
import real_auth

_guard = patch.object(EL, "_load_api", lambda: GuardApi())
def setUpModule(): _guard.start()
def tearDownModule(): _guard.stop()

def rec(number, source="AutreSource", event_id=1, strings=("x",), tg=None):
    raw = bytearray(build(number, source, event_id, list(strings)))
    struct.pack_into("<I", raw, 12, number * 10 if tg is None else tg)   # TimeGenerated
    return bytes(raw)

def anchor_rec(number, n):
    return rec(number, "ViralAgent", 4100, [anchor_str({"n": n, "status": "x"})])

class FakeLog:
    """Faux journal Application au niveau de l'API (numéros d'enregistrement, rotation, effacement, remplacement)."""
    def __init__(self):
        self.recs, self.next, self.fail, self.lock = [], 1, [], threading.Lock()
        self.handles, self.seeks, self.reads = {}, [], 0
    # --- manipulations du journal ---
    def add(self, maker=None, count=1):
        with self.lock:
            for _ in range(count):
                self.recs.append((maker or rec)(self.next)); self.next += 1
    def add_anchor(self, n): self.add(lambda num: anchor_rec(num, n))
    def rotate(self, k):
        with self.lock: del self.recs[:k]
    def clear(self):
        with self.lock: self.recs, self.next = [], 1
    def truncate(self, k):
        with self.lock: del self.recs[-k:]; self.next -= k
    def replace(self, number, raw):
        with self.lock:
            i = [struct.unpack_from("<I", r, 8)[0] for r in self.recs].index(number); self.recs[i] = raw
    def numbers(self): return [struct.unpack_from("<I", r, 8)[0] for r in self.recs]
    # --- API ---
    def OpenEventLogW(self, server, name):
        assert (server, name) == (None, "Application")
        h = len(self.handles) + 100; self.handles[h] = 0; return h
    def CloseEventLog(self, h): self.handles.pop(h, None); return 1
    def GetOldestEventLogRecord(self, h, p):
        with self.lock: p._obj.value = struct.unpack_from("<I", self.recs[0], 8)[0] if self.recs else 0
        return 1
    def GetNumberOfEventLogRecords(self, h, p):
        with self.lock: p._obj.value = len(self.recs)
        return 1
    def ReadEventLogW(self, h, flags, offset, buf, size, pread, pneeded):
        with self.lock:
            self.reads += 1
            if self.fail:
                self.err = self.fail.pop(0); return 0
            if flags & EL.EVENTLOG_SEEK_READ:
                self.seeks.append(offset)
                nums = [struct.unpack_from("<I", r, 8)[0] for r in self.recs]
                if offset not in nums:
                    self.err = 87; return 0
                self.handles[h] = nums.index(offset)
            pos = self.handles[h]
            if pos >= len(self.recs):
                self.err = EL.ERROR_HANDLE_EOF; return 0
            out = b""
            while pos < len(self.recs) and len(out) + len(self.recs[pos]) <= size:
                out += self.recs[pos]; pos += 1
            if not out:
                pneeded._obj.value = len(self.recs[pos]); self.err = EL.ERROR_INSUFFICIENT_BUFFER; return 0
            ctypes.memmove(buf, out, len(out)); pread._obj.value = len(out); self.handles[h] = pos; return 1
    def RegisterEventSourceW(self, server, source): return 7
    def DeregisterEventSource(self, h): return 1
    def ReportEventW(self, h, etype, cat, eid, sid, n, size, strings, data):
        self.add(lambda num: rec(num, "ViralAgent", eid, [strings[0]])); return 1
    def last_error(self): return self.err

def fresh(log):
    """Lecture complète FRAÎCHE (nouvelle instance, sans cache) : la référence."""
    return EL.WindowsEventLog(lambda: log).read()

class Cache(unittest.TestCase):
    def setUp(self):
        self.log = FakeLog(); self.c = EL.WindowsEventLog(lambda: self.log)

    def test_c01_42000_records_unchanged_read_is_not_a_full_read(self):
        self.log.add(count=20000); self.log.add_anchor(1); self.log.add(count=21999)
        r1 = self.c.read(); self.assertEqual(len(r1), 1); self.assertEqual(self.c.stats["full"], 1)
        before = self.log.reads
        for _ in range(5): self.assertEqual(self.c.read(), r1)
        self.assertEqual(self.c.stats["full"], 1); self.assertEqual(self.c.stats["cached"], 5)
        self.assertEqual(self.log.reads - before, 5)                              # un seul ReadEventLogW (SEEK) par appel
        self.assertEqual(self.log.seeks[-1], 42000)                               # dernier enregistrement relu

    def test_c02_only_new_records_read(self):
        self.log.add(count=500); self.c.read()
        self.log.add_anchor(1); self.log.add(count=3)
        self.log.add(lambda n: rec(n, "ViralAgent", 4100, [EL.PREFIX + "{malformé"]))      # malformé
        self.log.add(lambda n: rec(n, "ViralAgent", 4101, [anchor_str({"n": 99})]))       # autre ID
        self.log.add_anchor(2)
        r = self.c.read()
        self.assertEqual(self.c.stats, dict(full=1, incremental=1, cached=0, failures=0))
        self.assertEqual(self.log.seeks[-2:], [500, 501])                         # continuité, puis nouveaux seulement
        self.assertEqual([e["n"] for e in r], [1, 2]); self.assertEqual(r, fresh(self.log))

    def test_c03_rotation_full_read_vanished_entries_absent(self):
        self.log.add_anchor(1); self.log.add(count=10); self.log.add_anchor(2)
        self.assertEqual(len(self.c.read()), 2)
        self.log.rotate(3)                                                         # l'entrée 1 disparaît
        r = self.c.read()
        self.assertEqual(self.c.stats["full"], 2); self.assertEqual(self.c.stats["failures"], 0)
        self.assertEqual([e["n"] for e in r], [2]); self.assertEqual(r, fresh(self.log))

    def test_c04_clear_full_read_empty_result(self):
        self.log.add_anchor(1); self.log.add(count=50); self.c.read()
        self.log.clear()
        self.assertEqual(self.c.read(), []); self.assertEqual(self.c.stats["full"], 2)
        self.log.add(count=3)                                                     # numéros repartis à 1, compte réduit
        self.assertEqual(self.c.read(), []); self.assertEqual(self.c.stats["full"], 3)
        self.assertEqual(self.c.stats["failures"], 0)                             # détecté directement, sans erreur

    def test_c04b_newest_recedes_full_read(self):
        self.log.add(count=20); self.log.add_anchor(1); self.log.add(count=5); self.c.read()
        self.log.truncate(5)                                                      # le plus récent recule
        self.assertEqual([e["n"] for e in self.c.read()], [1])
        self.assertEqual(self.c.stats["full"], 2); self.assertEqual(self.c.stats["failures"], 0)

    def test_c04c_oldest_recedes_full_read_even_if_last_record_identical(self):
        self.log.add(count=10); self.log.add_anchor(1); self.log.add(count=10)   # 1..21, ancre en 11
        self.log.rotate(5); self.c.read()                                         # cache : plus ancien = 6
        head = [rec(n) for n in range(1, 6)]
        with self.log.lock: self.log.recs = head + self.log.recs                  # le plus ancien RECULE à 1
        self.log.replace(11, rec(11))                                             # ancre disparue ; dernier identique
        r = self.c.read()
        self.assertEqual(r, []); self.assertEqual(r, fresh(self.log))
        self.assertEqual(self.c.stats["full"], 2); self.assertEqual(self.c.stats["failures"], 0)

    def test_c05_last_record_replaced_detected(self):
        self.log.add(count=10); self.log.add_anchor(1); self.c.read()
        self.log.replace(11, rec(11, "ViralAgent", 4100, [anchor_str({"n": 2, "status": "x"})], tg=110))   # même n°, même date
        r = self.c.read()
        self.assertEqual(self.c.stats["full"], 2); self.assertEqual([e["n"] for e in r], [2])

    def test_c06_billel_condition_1_old_record_replacement_NOT_detected(self):
        """LIMITE PROUVÉE : remplacement d'un enregistrement ANCIEN (pas le dernier), numéros inchangés : le cache ne
        le voit pas. Une telle modification exige normalement des droits élevés ; un programme élevé contourne tout."""
        self.log.add_anchor(1); self.log.add(count=10); self.c.read()
        self.log.replace(1, anchor_rec(1, 666))                                   # ancien enregistrement remplacé
        cached = self.c.read()
        self.assertEqual(self.c.stats["cached"], 1)                               # aucune relecture complète
        self.assertEqual([e["n"] for e in cached], [1])                           # ancien contenu servi par le cache
        self.assertEqual([e["n"] for e in fresh(self.log)], [666])                # une lecture fraîche voit 666
        self.assertNotEqual(cached, fresh(self.log))                              # => NON détecté (limite documentée)

    def test_c07_billel_condition_2_transient_error_one_retry_fresh_result(self):
        self.log.add_anchor(1); self.log.add(count=5); self.c.read()
        self.log.add_anchor(2); self.log.fail = [EL.ERROR_EVENTLOG_FILE_CHANGED]
        r = self.c.read()
        self.assertEqual([e["n"] for e in r], [1, 2]); self.assertEqual(r, fresh(self.log))
        self.assertEqual(self.c.stats["failures"], 1); self.assertEqual(self.c.stats["full"], 2)

    def test_c08_billel_condition_2_two_errors_none_cache_emptied_never_old_result(self):
        self.log.add_anchor(1); self.log.add(count=5); old = self.c.read()
        self.log.fail = [EL.ERROR_EVENTLOG_FILE_CHANGED, EL.ERROR_HANDLE_EOF]     # deux échecs
        self.assertIsNone(self.c.read()); self.assertIsNone(self.c._cache)
        self.log.fail = [5, 5]
        self.assertIsNone(self.c.read())                                          # toujours None, jamais l'ancien
        self.log.replace(1, anchor_rec(1, 7))                                     # ancien enregistrement modifié
        r = self.c.read()                                                         # => relecture complète obligatoire
        self.assertEqual([e["n"] for e in r], [7]); self.assertNotEqual(r, old)
        self.assertEqual(self.c.stats["full"], 2)

    def test_c09_threads_consistent(self):
        self.log.add(count=2000); self.log.add_anchor(1)
        errors, results = [], []
        def reader(_):
            try:
                for _ in range(20): results.append(self.c.read())
            except Exception as e: errors.append(e)
        def writer():
            for i in range(50): self.log.add_anchor(100 + i)
        self.c.read()
        t = threading.Thread(target=writer); t.start()
        with ThreadPoolExecutor(6) as pool: list(pool.map(reader, range(6)))
        t.join()
        self.assertEqual(errors, [])                                              # aucune exception
        ok = [r for r in results if r is not None]                                # None = blocage (cohérent, jamais l'ancien)
        self.assertGreater(len(ok), 0)
        for r in ok:                                                              # chaque résultat = préfixe cohérent
            ns = [e["n"] for e in r]; self.assertEqual(ns, [1] + list(range(100, 100 + len(ns) - 1)))
        self.assertEqual(self.c.read(), fresh(self.log))

    def test_c10_equivalence_random_sequences(self):
        rnd = random.Random(20261120)
        self.log.add(count=30)
        for step in range(300):
            op = rnd.random()
            if op < 0.45: self.log.add(count=rnd.randint(1, 5))
            elif op < 0.65: self.log.add_anchor(step)
            elif op < 0.72: self.log.add(lambda n: rec(n, "ViralAgent", 4100, ["sans préfixe"]))
            elif op < 0.85 and len(self.log.recs) > 5: self.log.rotate(rnd.randint(1, 4))
            elif op < 0.90: self.log.clear(); self.log.add(count=rnd.randint(0, 3))
            elif op < 0.95 and self.log.recs:
                self.log.replace(self.log.numbers()[-1], anchor_rec(self.log.numbers()[-1], 10000 + step))
            if rnd.random() < 0.05: self.log.fail = [EL.ERROR_EVENTLOG_FILE_CHANGED]
            self.assertEqual(self.c.read(), fresh(self.log), f"pas {step}")
        self.assertGreater(self.c.stats["cached"] + self.c.stats["incremental"], 50)

    def test_c11_legacy_api_without_info_functions_never_cached(self):
        class Legacy:
            def __init__(s, log): s.log = log
            def __getattr__(s, name):
                if name.startswith("Get"): raise AttributeError(name)
                return getattr(s.log, name)
        self.log.add_anchor(1); c = EL.WindowsEventLog(lambda: Legacy(self.log))
        c.read(); c.read(); self.assertEqual(c.stats["full"], 2); self.assertIsNone(c._cache)

    def test_c12_module_guard_and_append_unchanged(self):
        self.assertIsInstance(EL._load_api(), GuardApi)
        with self.assertRaisesRegex(anchors.AnchorUnavailable, "not armed"): self.c.append({"a": 1})
        self.log.add(count=3); self.c.read()
        with Armed(): self.c.append({"n": 5, "status": "x"})
        self.assertEqual(self.c._cache["newest"], 3)                              # cache non mis à jour à la main
        self.assertEqual([e["n"] for e in self.c.read()], [5]); self.assertEqual(self.c.stats["incremental"], 1)

# --- Bout en bout : moteur + C réelle simulée (cache) -----------------------------------------------------------------
class EndToEnd(AB):
    DIAG_ENABLED = True
    def boot(self, create):
        import test_a1_2b
        test_a1_2b.CURRENT[0] = self
        if not hasattr(self, "flog"):
            self.flog = FakeLog(); self.flog.add(count=100); self.Bpath = self.root / "ancre-b-de-test" / "anchor.json"
            self.C = EL.WindowsEventLog(lambda: self.flog)
        self.e = Engine(self.root, self.key, initialize=create, clock=self.clock.wall, monotonic=self.clock.tick,
                        settings=self.settings, pin_store=self.pin_store,
                        anchors=anchors.Anchors(anchors.FileAnchorB(self.Bpath), self.C))
        self.p = Panel(self.e, self.m, True)
    def c_top(self): return anchors._c_views(self.C.read() or [], None)[0]
    def ready(self):
        with Armed(): self.install()
        self.assertIsNone(self.status()); self.armed()                             # contrôleur en RUN
        token, attempt = self.e.issue_render_grant(TEST_PIN, purpose="diagnostic")
        return token, attempt
    def all_refused(self, token, attempt):
        self.assertEqual(self.status(), "C unavailable")
        with self.assertRaisesRegex(Blocked, "C unavailable"): self.e.issue_render_grant(TEST_PIN, purpose="diagnostic")
        with self.e.gate.tx() as db:
            with self.assertRaisesRegex(Blocked, "refused: anchors$"):
                self.e.consume_render_grant(db, token, dict(attempt=attempt, cycle=None, manifest=real_auth.DIAGNOSTIC_MANIFEST),
                                            purpose="diagnostic", epoch=self.e.gate.state(db)[1])
        with self.assertRaisesRegex(Blocked, r"\(cadence\)"):
            with self.e.gate.tx() as db: self.e.cadence_admit(db, "rendu-test")   # admission d'un rendu refusée
        with self.assertRaisesRegex(Blocked, r"\(diagnostic\)"): self.e.inspect_h264(token=token, attempt=attempt)
        self.e.stop("test"); self.p.apply("arm", TEST_PIN); self.assertEqual(self.p.snapshot()["status"], "STOP verrouillé")
    def test_x01_clear_blocks_everything(self):
        token, attempt = self.ready(); self.flog.clear(); self.flog.add(count=2); self.all_refused(token, attempt)
    def test_x02_rotation_blocks_everything(self):
        token, attempt = self.ready(); self.flog.rotate(len(self.flog.recs)); self.flog.add(count=1)   # rotation complète
        self.all_refused(token, attempt)
    def test_x03_two_read_errors_block_everything_no_old_cache(self):
        token, attempt = self.ready(); self.assertIsNotNone(self.C._cache)
        real_read = self.flog.ReadEventLogW
        self.flog.ReadEventLogW = lambda *a: (setattr(self.flog, "err", 5), 0)[1]   # échecs persistants
        self.all_refused(token, attempt); self.assertIsNone(self.C._cache)
        self.flog.ReadEventLogW = real_read
        self.assertIsNone(self.status())                                          # relecture complète réussie

if __name__ == "__main__":
    unittest.main(verbosity=2)
