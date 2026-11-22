"""Manifeste SHA-256 d'une arborescence (lecture seule). Usage: hashtree.py RACINE SORTIE.json"""
import hashlib, json, os, sys

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

root, out = sys.argv[1], sys.argv[2]
files = {}
for d, dirs, names in os.walk(root):
    dirs.sort()
    for n in sorted(names):
        p = os.path.join(d, n)
        rel = os.path.relpath(p, root)
        try:
            files[rel] = {"sha256": sha(p), "size": os.path.getsize(p)}
        except OSError as e:
            files[rel] = {"error": str(e)}
agg = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
with open(out, 'w', encoding='utf-8') as f:
    json.dump({"root": root, "count": len(files), "aggregate": agg, "files": files}, f, indent=1)
print(f"{root}: {len(files)} fichiers, agregat {agg}")
