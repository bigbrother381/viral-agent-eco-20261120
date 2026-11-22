"""Croise un manifeste avec INVENTAIRE-SHA256.json. Usage: checkinv.py INVENTAIRE.json MANIF_FINALISATION.json MANIF_VIRAL_AGENT.json"""
import json, os, sys
inv = json.load(open(sys.argv[1], encoding='utf-8'))['inventory']
fin = json.load(open(sys.argv[2], encoding='utf-8'))['files']
va = json.load(open(sys.argv[3], encoding='utf-8'))['files']
byhash = {}
for e in inv: byhash.setdefault(e['sha256'], []).append(e['source'])
print("Entrees inventaire:", len(inv))
# 1) Projet original vs inventaire
orig = {os.path.relpath(e['source'], r'C:\dev\viral-agent'): e['sha256'] for e in inv if e['source'].lower().startswith('c:\\dev\\viral-agent\\')}
d = [k for k in orig if va.get(k, {}).get('sha256') != orig[k]]
print(f"viral-agent: inventaire={len(orig)} actuel={len(va)} differents_ou_absents={len(d)} en_plus={len(set(va)-set(orig))}", d[:10])
# 2) Fichiers de la finalisation (hors essais) : provenance
for rel in sorted(fin):
    if rel.startswith('essais') or rel.startswith('temoins\\poses'): continue
    srcs = byhash.get(fin[rel]['sha256'])
    print(f"  {rel:32s} -> " + (srcs[0] if srcs else "(absent de l'inventaire : cree/modifie apres la sauvegarde)"))
