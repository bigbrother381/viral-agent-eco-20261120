"""A2e-5a étape 3b : même décodage MF que mf_decode (attributs, RGB32, SetCurrentMediaType, ReadSample), puis, pour
chaque image, recadrage de la surface 1088x1920 (stride 4352, ouverture géométrique 1080x1920 en (0,0)) vers 1080x1920
(4320 octets par ligne) et comparaison avec fingerprint()/visually_matches() OFFICIELS (non modifiés), référence
séquentielle identique à _check_sequence. Diagnostic seulement : aucun code existant modifié, aucun contrôle affaibli.
Contrôle complémentaire : sur les colonnes 1080..1087 (rembourrage), rien n'est utilisé.
Usage : python -IBS -X utf8 etape3b_recadrage.py <dossier temporaire>"""
import ctypes as c
from contextlib import ExitStack
from pathlib import Path
import hashlib, sys

COPY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COPY)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from h264_native import GUID, P, U, L, gid, check, call, run, rel, key, mf, rw, runtime, gd, Startup, pixels
from mf_decode import MAJOR, SUBTYPE, SIZE, VIDEO, RGB32, pair
import quiz_guards as quiz
from etape3_diagnostic_mf import stride_of

W, H = quiz.WIDTH, quiz.HEIGHT

def main(tmp):
    path = tmp / "19505a058e2f471fb90d59693d5a6639" / "trial.mp4"
    with quiz.pin_poses(tmp / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA) as poses, ExitStack() as cleanup:
        cleanup.enter_context(runtime())
        token = P()
        if gd.GdiplusStartup(c.byref(token), c.byref(Startup(1, None, False, False)), None): raise SystemExit("GDI+")
        cleanup.callback(gd.GdiplusShutdown, token)
        refs = {i: quiz.fingerprint(pixels(poses[i]), W * 4) for i in quiz.POSES}
        attrs, reader = P(), P()
        check(mf.MFCreateAttributes(c.byref(attrs), 1)); cleanup.callback(rel, attrs)
        key(attrs, 21, "fb394f3d-ccf1-42ee-bbb3-f9b845d5681d", U, 1)
        check(rw.MFCreateSourceReaderFromURL(c.c_wchar_p(str(path.resolve(strict=True))), attrs, c.byref(reader)))
        cleanup.callback(rel, reader)
        desired = P(); check(mf.MFCreateMediaType(c.byref(desired))); cleanup.callback(rel, desired)
        for attr, value in ((MAJOR, VIDEO), (SUBTYPE, RGB32)):
            key(desired, 24, attr, c.POINTER(GUID), c.byref(gid(value)))
        run(reader, 7, [U, P, P], [0, None, desired])
        n = 0; ref = None; bad = []; exact_pose = {}; size = None; stride = None
        while True:
            idx, flags, stamp, sample = U(), U(), L(), P()
            run(reader, 9, [U, U, c.POINTER(U), c.POINTER(U), c.POINTER(L), c.POINTER(P)],
                [0, 0, c.byref(idx), c.byref(flags), c.byref(stamp), c.byref(sample)])
            if flags.value & 0x20 or size is None:
                cur = P(); run(reader, 6, [U, c.POINTER(P)], [0, c.byref(cur)])
                size = pair(cur, SIZE); stride, _ = stride_of(cur, size[0]); rel(cur)
            if sample:
                buf, addr, length = P(), P(), U()
                run(sample, 41, [c.POINTER(P)], [c.byref(buf)])
                run(buf, 3, [c.POINTER(P), c.POINTER(U), c.POINTER(U)], [c.byref(addr), None, c.byref(length)])
                raw = c.string_at(addr, length.value)
                run(buf, 4, [], []); rel(buf); rel(sample)
                if stride <= 0 or length.value != stride * size[1]:
                    raise SystemExit(f"surface inattendue image {n} : stride {stride}, longueur {length.value}")
                cropped = b"".join(raw[y * stride:y * stride + W * 4] for y in range(H))   # ouverture (0,0,1080,1920)
                fp = quiz.fingerprint(cropped, W * 4)
                if n in quiz.NAMES:
                    ref = refs[n]
                    exact_pose[n] = sum(a == b for a, b in zip(fp, ref))
                if not quiz.visually_matches(fp, ref): bad.append(n)
                if n in (0, 270, 539):
                    print(f"  image {n} : SHA-256 de la surface recadrée {hashlib.sha256(cropped).hexdigest()}")
                n += 1
            if flags.value & 2: break
        print(f"Surface décodée : {size[0]}x{size[1]}, stride {stride} ; recadrée à {W}x{H} (ouverture géométrique)")
        print(f"TOTAL : {n} images ; visuellement différentes après recadrage : {len(bad)} {bad[:20]}")
        tiles = len(next(iter(refs.values())))
        print("Tuiles identiques à l'octet près sur les 16 images de pose (sur " + str(tiles) + ") : "
              + ", ".join(f"{i}:{v}" for i, v in sorted(exact_pose.items())))

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
