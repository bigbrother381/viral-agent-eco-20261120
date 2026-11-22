"""Lance la suite « verrous » (test_quiz_guards.py, non modifiée) en excluant test_25.
test_25 : NON EXÉCUTÉ — encodeur H.264 réel absent (encode-block-puzzle.py non restauré, mission A5).
Usage : python -IBS -X utf8 run_verrous_sans_test25.py <copie isolée>"""
import sys, unittest
sys.path.insert(0, sys.argv[1])
import test_quiz_guards as t
EXCLU = "test_25_production_decoder_worker_rejects_unapproved_inputs"
loaded = unittest.defaultTestLoader.loadTestsFromModule(t)
def flatten(s):
    for x in s:
        yield from (flatten(x) if isinstance(x, unittest.TestSuite) else [x])
tests = list(flatten(loaded))
kept = [x for x in tests if x._testMethodName != EXCLU]
print(f"TOTAL={len(tests)} LANCES={len(kept)} NON_EXECUTES={len(tests)-len(kept)} ({EXCLU} : NON EXÉCUTÉ — encodeur H.264 réel absent)")
r = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(kept))
print(f"REUSSIS={r.testsRun-len(r.failures)-len(r.errors)-len(r.skipped)} ECHOUES={len(r.failures)+len(r.errors)} IGNORES={len(r.skipped)}")
sys.exit(0 if r.wasSuccessful() else 1)
