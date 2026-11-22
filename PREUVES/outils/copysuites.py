"""Copie sans ecrasement des suites verrous/echecs vers la copie isolee, avec controle d'empreintes.
Usage: copysuites.py DOSSIER_EXTRAIT INVENTAIRE.json DESTINATION"""
import hashlib, json, os, shutil, sys
src_root, inv_path, dst = sys.argv[1:4]
inv = {e['archive']: e['sha256'] for e in json.load(open(inv_path, encoding='utf-8'))['inventory']}
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
V, E = 'Viral-Agent-verrous-byq4a9q2', 'Viral-Agent-echecs-mwn9up7w'
plan = [(V, n) for n in ('test_quiz_guards.py', 'test_rest.py', 'test_light.py', 'fixture_mp4.py',
                         'card-0.jpg', 'card-1.jpg', 'card-2.jpg', 'card-3.jpg',
                         'synthetic_worker.py', 'fixture_decoder_worker.py', 'operator_stop.py')] + [(E, 'test_failures.py')]
# Coherence entre les deux dossiers source pour les fichiers communs
for n in ('test_rest.py', 'test_light.py', 'synthetic_worker.py', 'operator_stop.py', 'test_failures.py'):
    a, b = inv.get(f'{V}/{n}'), inv.get(f'{E}/{n}')
    print(f"  verrous==echecs {n}: {a == b}")
# Les fichiers echecs encore presents dans Temp sont-ils identiques a l'archive ?
tmp = os.path.join(os.environ['LOCALAPPDATA'], 'Temp', E)
for n in sorted(os.listdir(tmp)):
    p = os.path.join(tmp, n)
    if os.path.isfile(p):
        print(f"  Temp {E}/{n}: {'identique' if sha(p) == inv.get(f'{E}/{n}') else 'DIFFERENT/ABSENT INVENTAIRE'}")
for folder, n in plan:
    s = os.path.join(src_root, folder, n); d = os.path.join(dst, n)
    h = sha(s)
    if h != inv[f'{folder}/{n}']:
        sys.exit(f"ARRET: empreinte source non conforme {folder}/{n}")
    if os.path.exists(d):
        print(f"  DEJA PRESENT (non touche): {n} identique={sha(d) == h}"); continue
    with open(s, 'rb') as fi, open(d, 'xb') as fo:
        shutil.copyfileobj(fi, fo)
    shutil.copystat(s, d)
    print(f"  copie {n:28s} {h} {'OK' if sha(d) == h else 'ECHEC'}")
