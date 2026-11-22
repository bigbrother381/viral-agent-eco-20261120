"""Verifie les empreintes declarees dans PREUVES-FINALISATION.json. Usage: checkproofs.py PREUVES.json MANIFESTE.json"""
import json, os, sys
proofs = json.load(open(sys.argv[1], encoding='utf-8'))
man = json.load(open(sys.argv[2], encoding='utf-8'))
root = man['root']; files = man['files']
print("Cles de premier niveau:", list(proofs.keys()))
for k, v in proofs.items():
    if k != 'files':
        s = json.dumps(v, ensure_ascii=False)
        print(f"  {k}: {s[:400]}")
ok = bad = absent = 0
declared = set()
for e in proofs.get('files', []):
    rel = os.path.relpath(e['path'], proofs.get('workdir', root))
    declared.add(rel)
    m = files.get(rel)
    if m is None:
        absent += 1; print("  ABSENT", rel, e.get('change'))
    elif m.get('sha256') != e['sha256']:
        bad += 1; print("  DIFFERENT", rel, e.get('change'))
    else:
        ok += 1
print(f"Entrees declarees: {len(proofs.get('files', []))} conformes={ok} differentes={bad} absentes={absent}")
undeclared = sorted(set(files) - declared)
print(f"Fichiers presents non declares dans les preuves: {len(undeclared)}")
for u in undeclared: print("  NON DECLARE", u)
