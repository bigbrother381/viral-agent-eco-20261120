"""Releve leger (taille + date de modification) d'une arborescence, sans lire le contenu. Usage: stattree.py RACINE SORTIE.json"""
import hashlib, json, os, sys
root, out = sys.argv[1], sys.argv[2]
files = {}
for d, dirs, names in os.walk(root):
    dirs.sort()
    for n in sorted(names):
        p = os.path.join(d, n)
        try:
            st = os.stat(p)
            files[os.path.relpath(p, root)] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
        except OSError as e:
            files[os.path.relpath(p, root)] = {"error": str(e)}
agg = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
json.dump({"root": root, "count": len(files), "aggregate": agg, "files": files}, open(out, 'w', encoding='utf-8'))
print(f"{root}: {len(files)} fichiers (taille+date), agregat {agg}")
