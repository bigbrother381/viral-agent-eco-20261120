"""Tests par MUTATION de la phase A1.2c-2 : chaque mutation retire UN contrôle EN MÉMOIRE (aucun fichier modifié), puis
relance des tests ciblés ; au moins un doit échouer. Faux advapi32 de test_a1_2c2 actif (aucune écriture réelle).
Usage : python -IBS -X utf8 mutation_a1_2c2.py <copie>"""
import io, sys, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import anchors, eventlog_anchor as EL
from stop_lab import Blocked
import test_a1_2c2 as T
import test_a1_2b as T2

def run(names):
    suite = unittest.TestSuite()
    for n in names:
        mod, _, rest = n.partition(":")
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(rest, T2 if mod == "b" else T))
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

def real_anchors_variant(skip):
    def real_anchors(essai):
        if "essai" not in skip and essai != anchors.REAL_ESSAI:
            raise Blocked("real anchors: only the console-locale controller may use them")
        if "authorized" not in skip and not anchors.REAL_B_AUTHORIZED:
            raise Blocked("real anchors not authorized (REAL_B_AUTHORIZED)")
        if "armed" not in skip and not anchors.real_anchors_armed():
            raise Blocked("real anchors not armed")
        return anchors.Anchors(anchors.FileAnchorB(sys.argv[1] + "\\PREUVES\\a1-2c-2-20261120\\ne-pas-ecrire.json"),
                               EL.WindowsEventLog())
    return real_anchors

orig_read = EL.WindowsEventLog.read
def read_never_none(self):
    r = orig_read(self)
    return [] if r is None else r

orig_decode = EL.decode_entries
def decode_any_source(records):
    return orig_decode([(n, EL.SOURCE, EL.EVENT_ID, s) for n, _src, _id, s in records])

orig_append = EL.WindowsEventLog.append
def append_without_arming(self, entry):
    with patch.object(anchors, "real_anchors_armed", lambda: True):
        return orig_append(self, entry)

class NoGuard:
    def start(self): pass
    def stop(self): pass

MUTATIONS = [
  ("Refus d'essai supprimé dans real_anchors", lambda: [patch.object(anchors, "real_anchors", real_anchors_variant({"essai"}))],
     ["RealAnchors.test_r01_refusals"]),
  ("Contrôle REAL_B_AUTHORIZED supprimé dans real_anchors", lambda: [patch.object(anchors, "real_anchors", real_anchors_variant({"authorized"}))],
     ["RealAnchors.test_r01_refusals"]),
  ("Contrôle d'armement supprimé dans real_anchors", lambda: [patch.object(anchors, "real_anchors", real_anchors_variant({"armed"}))],
     ["RealAnchors.test_r01_refusals"]),
  ("Contrôle d'armement supprimé dans WindowsEventLog.append", lambda: [patch.object(EL.WindowsEventLog, "append", append_without_arming)],
     ["Writer.test_w02_append_refused_without_arming_no_advapi_call",
      "EngineWithWindowsLog.test_g02_unarmed_writer_means_C_unavailable_never_bypass"]),
  ("Armement par défaut", lambda: [patch.object(anchors, "_REAL_ARMED", [True])],
     ["RealAnchors.test_r01_refusals", "Writer.test_w02_append_refused_without_arming_no_advapi_call",
      "b:Isolation.test_i01_real_anchor_locations_refused"]),
  ("read() renvoie des entrées malgré l'erreur", lambda: [patch.object(EL.WindowsEventLog, "read", read_never_none)],
     ["Writer.test_w03_errors", "EngineWithWindowsLog.test_g01_install_roundtrip_then_api_failure_blocks"]),
  ("Autre source ou autre ID acceptés", lambda: [patch.object(EL, "decode_entries", decode_any_source)],
     ["Parser.test_e01_valid_and_invalid_records"]),
  ("Garde de test (faux advapi32) supprimée", lambda: [patch.object(T, "_guard", NoGuard())],
     ["Writer.test_w05_module_guard_installed"]),
]
results = []
for label, mk, names in MUTATIONS:
    with ExitStack() as st:
        for p in mk(): st.enter_context(p)
        r = run(names)
    caught = len(r.failures) + len(r.errors)
    results.append(caught)
    print(f"{'DETECTEE ' if caught else 'NON DETECTEE'}  {caught}/{r.testsRun}  {label}", flush=True)
anchors._REAL_ARMED[0] = False
print(f"BILAN : {sum(1 for c in results if c)}/{len(results)} mutations détectées")
