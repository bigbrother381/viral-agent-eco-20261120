"""Mutation en mémoire (aucun fichier modifié) : contrôle central d'admission neutralisé.
Les tests VA-009 doivent alors échouer. Usage : python -IBS -X utf8 mutation_va009.py <copie isolée>"""
import sys, unittest
sys.path.insert(0, sys.argv[1])
import adaptive
adaptive.Engine.cadence_admit = lambda self, db, attempt: None   # mutation : contrôle central supprimé
import test_va009 as t
names = ("test_v01_run_one_admission_consumes_interval", "test_v02_admitted_then_failed_consumes_interval",
         "test_v04_run_cycle_no_chained_starts", "test_v05_failure_in_run_cycle_no_chained_retry",
         "test_v07_lock_persists_after_interruption_and_reboot", "test_v09_inconsistent_cadence_timestamp_blocks_until_verified")
suite = unittest.TestSuite(t.EnginePaths(n) for n in names)
r = unittest.TextTestRunner(verbosity=2).run(suite)
caught = len(r.failures) + len(r.errors)
print(f"MUTATION DETECTEE PAR {caught}/{r.testsRun} TESTS")
sys.exit(0 if caught == r.testsRun else 1)
