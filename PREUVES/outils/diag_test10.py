"""Diagnostic en lecture seule du code : rejoue test_10 sans l'assertion de libelle. Usage: diag_test10.py DOSSIER_ECO"""
import sys, unittest
sys.path.insert(0, sys.argv[1])
import test_pilot as t

class D(t.PilotTests):
    def runTest(self):
        self.running(); self.clock.t += 19
        v = self.command("tick"); print("apres fin simulee: done =", v["done"], "status =", v["status"])
        v = self.command("start")
        print("2e DEMARRER meme cycle: code =", v["code"], "| can_start =", v["can_start"], "| motif =", v["reason"])
        print("tentatives actives:", self.p.active, "| cycles:", self.n("SELECT COUNT(*) FROM cycle"))
        self.clock.t += 21600
        v = self.confirm("start"); print("apres 6 h: status =", v["status"], "| cycle =", v["cycle"])

r = unittest.TextTestRunner(verbosity=0).run(D())
sys.exit(0 if r.wasSuccessful() else 1)
