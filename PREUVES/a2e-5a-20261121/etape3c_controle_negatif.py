"""A2e-5a étape 3c : CONTRÔLE NÉGATIF du recadrage de l'étape 3b. Mêmes images décodées et recadrées, mais comparées
à une MAUVAISE référence (pose 270, écran de révélation, pour les images 0..89 ; pose 0 pour 270..279) et avec un
MAUVAIS recadrage (colonnes 8..1087). Attendu : différences détectées -> la comparaison de l'étape 3b est discriminante.
Usage : python -IBS -X utf8 etape3c_controle_negatif.py <dossier temporaire>"""
import ctypes as c
from contextlib import ExitStack
from pathlib import Path
import sys

COPY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COPY)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from h264_native import GUID, P, U, L, gid, check, call, run, rel, key, mf, rw, runtime, gd, Startup, pixels
from mf_decode import MAJOR, SUBTYPE, VIDEO, RGB32
import quiz_guards as quiz

W, H, STRIDE = quiz.WIDTH, quiz.HEIGHT, 4352

def main(tmp):
    path = tmp / "19505a058e2f471fb90d59693d5a6639" / "trial.mp4"
    with quiz.pin_poses(tmp / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA) as poses, ExitStack() as cleanup:
        cleanup.enter_context(runtime())
        token = P()
        if gd.GdiplusStartup(c.byref(token), c.byref(Startup(1, None, False, False)), None): raise SystemExit("GDI+")
        cleanup.callback(gd.GdiplusShutdown, token)
        r0, r270 = (quiz.fingerprint(pixels(poses[i]), W * 4) for i in (0, 270))
        attrs, reader = P(), P()
        check(mf.MFCreateAttributes(c.byref(attrs), 1)); cleanup.callback(rel, attrs)
        key(attrs, 21, "fb394f3d-ccf1-42ee-bbb3-f9b845d5681d", U, 1)
        check(rw.MFCreateSourceReaderFromURL(c.c_wchar_p(str(path.resolve(strict=True))), attrs, c.byref(reader)))
        cleanup.callback(rel, reader)
        desired = P(); check(mf.MFCreateMediaType(c.byref(desired))); cleanup.callback(rel, desired)
        for attr, value in ((MAJOR, VIDEO), (SUBTYPE, RGB32)):
            key(desired, 24, attr, c.POINTER(GUID), c.byref(gid(value)))
        run(reader, 7, [U, P, P], [0, None, desired])
        n = 0; wrong_ref = [0, 0]; shifted = [0, 0]
        while n < 280:
            idx, flags, stamp, sample = U(), U(), L(), P()
            run(reader, 9, [U, U, c.POINTER(U), c.POINTER(U), c.POINTER(L), c.POINTER(P)],
                [0, 0, c.byref(idx), c.byref(flags), c.byref(stamp), c.byref(sample)])
            if not sample: break
            buf, addr, length = P(), P(), U()
            run(sample, 41, [c.POINTER(P)], [c.byref(buf)])
            run(buf, 3, [c.POINTER(P), c.POINTER(U), c.POINTER(U)], [c.byref(addr), None, c.byref(length)])
            raw = c.string_at(addr, length.value); run(buf, 4, [], []); rel(buf); rel(sample)
            if n < 90 or 270 <= n < 280:
                good = quiz.fingerprint(b"".join(raw[y*STRIDE:y*STRIDE + W*4] for y in range(H)), W * 4)
                wrong = r270 if n < 90 else r0
                wrong_ref[0] += 1; wrong_ref[1] += not quiz.visually_matches(good, wrong)
                bad_crop = quiz.fingerprint(b"".join(raw[y*STRIDE + 32:y*STRIDE + 32 + W*4] for y in range(H)), W * 4)
                right = r0 if n < 90 else r270
                shifted[0] += 1; shifted[1] += not quiz.visually_matches(bad_crop, right)
            n += 1
        print(f"Mauvaise référence : {wrong_ref[1]}/{wrong_ref[0]} images détectées comme différentes")
        print(f"Mauvais recadrage (décalage de 8 pixels) : {shifted[1]}/{shifted[0]} images détectées comme différentes")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
