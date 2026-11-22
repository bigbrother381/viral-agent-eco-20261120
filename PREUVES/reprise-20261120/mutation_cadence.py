"""Contrôle par mutation (en mémoire, aucun fichier modifié) : si la cadence est neutralisée,
les tests de cadence doivent échouer. Usage : python -IBS -X utf8 mutation_cadence.py <copie isolée>"""
import sys, unittest
sys.path.insert(0, sys.argv[1])
import adaptive
adaptive.Engine.cadence_check = lambda self, db, now: None   # mutation : verrou de 2 h supprimé
import test_mode_eco as t
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n, t) for n in
        ("Cadence.test_c05_interval_not_elapsed_refused", "Cadence.test_c07_admitted_then_failed_counts",
         "Cadence.test_c10_lock_persists_after_interruption", "Cadence.test_c04_inconsistent_timestamp_blocks_until_verified"))
r = unittest.TextTestRunner(verbosity=2).run(suite)
caught = len(r.failures) + len(r.errors)
print(f"MUTATION DETECTEE PAR {caught}/{r.testsRun} TESTS")
sys.exit(0 if caught == r.testsRun else 1)
