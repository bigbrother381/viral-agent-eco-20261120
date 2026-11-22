"""Compare le contenu d'un zip (lu en memoire, rien n'est extrait) a un manifeste, et a l'inventaire de sauvegarde.
Usage: checkzip.py ARCHIVE.zip MANIFESTE.json INVENTAIRE.json"""
import hashlib, json, sys, zipfile, os
z = zipfile.ZipFile(sys.argv[1])
man = json.load(open(sys.argv[2], encoding='utf-8'))['files']
inv = json.load(open(sys.argv[3], encoding='utf-8'))
print("zip testzip (CRC):", z.testzip())
names = [i for i in z.infolist() if not i.is_dir()]
print("entrees zip:", len(names))
ok = diff = notinfolder = 0
inzip = set()
for i in names:
    rel = i.filename.replace('/', '\\')
    inzip.add(rel)
    h = hashlib.sha256(z.read(i)).hexdigest()
    m = man.get(rel)
    if m is None: notinfolder += 1; print("  ZIP SEUL", rel)
    elif m['sha256'] != h: diff += 1; print("  DIFF", rel)
    else: ok += 1
print(f"zip vs dossier: conformes={ok} differents={diff} absents_du_dossier={notinfolder}")
print("dans le dossier mais pas dans le zip:", sorted(set(man) - inzip))
# inventaire de la sauvegarde : structure ?
print("inventaire type:", type(inv).__name__, (list(inv.keys())[:10] if isinstance(inv, dict) else len(inv)))
hashes = {}
def walk(o):
    if isinstance(o, dict):
        s = o.get('sha256') or o.get('SHA256') or o.get('hash')
        p = o.get('path') or o.get('relative') or o.get('Path') or o.get('name')
        if s and p: hashes.setdefault(s.lower(), []).append(p)
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(inv)
print("empreintes dans l'inventaire:", len(hashes))
for rel in sorted(man):
    h = man[rel]['sha256']
    if h in hashes and not rel.startswith('essais'):
        print(f"  {rel} == inventaire {hashes[h][0]}")
