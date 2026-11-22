"""Lance test_va009 sous un hook d'audit Python : prouve qu'aucun des composants cités par Billel n'est ouvert et
qu'aucun processus n'est créé. Usage : python -IBS -X utf8 audit_independance.py <copie isolée>"""
import sys, unittest
INTERDITS = ("synthetic_worker.py", "fixture_decoder_worker.py", "encode-block-puzzle.py", "manifeste.json")
seen = []
def hook(event, args):
    if event == "open" and args and isinstance(args[0], str) and args[0].lower().endswith(INTERDITS):
        seen.append(("open", args[0]))
    elif event in ("subprocess.Popen", "_winapi.CreateProcess", "os.startfile", "os.system", "os.spawn", "os.exec"):
        seen.append((event, str(args)[:120]))
sys.addaudithook(hook)
sys.path.insert(0, sys.argv[1])
import test_va009 as t
r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(t))
print(f"EVENEMENTS INTERDITS OBSERVES : {len(seen)}")
for e in seen: print("  ", e)
sys.exit(0 if r.wasSuccessful() and not seen else 1)
