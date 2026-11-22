"""A2e-1 — Contrôle à blanc SANS rendu : quiz_guards.pin_poses(essais\\console-locale\\approved-frames, MANIFESTE.json,
MANIFEST_SHA), en lecture seule (verrous de lecture partagée de quiz_guards). Aucun moteur, aucun encodeur, aucun
écrivain. Empreintes des 17 fichiers relevées avant et après. Usage : python -IBS -X utf8 controle_pin_poses.py <copie>"""
import hashlib, sys
from pathlib import Path
root = Path(sys.argv[1]); sys.path.insert(0, str(root))
import quiz_guards as q

frames = root / "essais" / "console-locale" / "approved-frames"
files = [q.MANIFEST] + sorted(frames.iterdir())
snap = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
before = snap()
print("MANIFEST attendu par le moteur :", q.MANIFEST.relative_to(root), "; MANIFEST_SHA :", q.MANIFEST_SHA)
with q.pin_poses(frames, q.MANIFEST, q.MANIFEST_SHA) as paths:
    print("pin_poses : REUSSI ;", len(paths), "poses verrouillees :", ", ".join(f"{i}" for i in sorted(paths)))
    print("noms = quiz_guards.NAMES :", sorted(p.name for p in paths.values()) == sorted(q.NAMES.values()))
after = snap()
print("fichiers inchanges apres le controle :", before == after, f"({len(after)} fichiers)")
