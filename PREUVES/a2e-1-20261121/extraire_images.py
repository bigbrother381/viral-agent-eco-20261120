"""A2e-1 — Extraction en LECTURE SEULE du manifeste et des 16 images approuvées depuis le zip de sauvegarde, vers un
dossier temporaire de la copie. Vérifie chaque SHA-256 (zip -> manifeste). N'écrit QUE dans le dossier temporaire.
Usage : python -IBS -X utf8 extraire_images.py <zip> <dossier_temporaire_vide>"""
import hashlib, json, sys, zipfile
from pathlib import Path

PREFIX = "Viral-Agent-GTA6-preparation-mwnadm43/"
EXPECTED_MANIFEST = "3ac1d901329ed9c2b2ed9f8845d1f484023232fe243673f74829ad0b4924aada"
POSES = [s + k for s in (0, 90, 270, 390) for k in (0, 3, 6, 9)]
zpath, out = Path(sys.argv[1]), Path(sys.argv[2])
assert out.is_dir() and not any(out.iterdir()), "dossier temporaire non vide"
sha = lambda b: hashlib.sha256(b).hexdigest()
with open(zpath, "rb") as fh, zipfile.ZipFile(fh) as z:
    manifest = z.read(PREFIX + "MANIFESTE.json")
    print("MANIFESTE.json (zip) :", sha(manifest), "attendu" if sha(manifest) == EXPECTED_MANIFEST else "DIFFERENT")
    if sha(manifest) != EXPECTED_MANIFEST:
        raise SystemExit("STOP : manifeste différent")
    rows = json.loads(manifest)["poses"]
    if [r["frame"] for r in rows] != POSES:
        raise SystemExit("STOP : calendrier des poses différent")
    (out / "MANIFESTE.json").write_bytes(manifest)
    (out / "approved-frames").mkdir()
    for r in rows:
        name = f"frame-{r['frame']:03}.png"
        if r["path"] != "frames-a-valider/" + name:
            raise SystemExit("STOP : chemin inattendu " + r["path"])
        data = z.read(PREFIX + r["path"])
        ok = sha(data) == r["sha256"]
        print(f"{name} : zip {sha(data)} ; manifeste {r['sha256']} ; {'identique' if ok else 'DIFFERENT'} ; {len(data)} octets")
        if not ok:
            raise SystemExit("STOP : image différente du manifeste")
        (out / "approved-frames" / name).write_bytes(data)
print("extraction : 1 manifeste + 16 images, toutes conformes")
