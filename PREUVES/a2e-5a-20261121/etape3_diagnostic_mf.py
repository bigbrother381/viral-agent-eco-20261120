"""A2e-5a étape 3 : diagnostic Media Foundation SÉPARÉ (aucun code existant modifié ; lecture seule de la COPIE).
Reproduit EXACTEMENT les appels de mf_decode.stream/samples (mêmes attributs, ENABLE_VIDEO_PROCESSING=1, même RGB32,
même SetCurrentMediaType, même lecture du stride, même ReadSample/ConvertToContiguousBuffer/Lock), mais au lieu de lever
InvalidMedia à la première anomalie, il JOURNALISE et continue, afin de distinguer un simple changement de format d'une
vraie erreur de décodage. Les images sont comparées aux 16 références avec les fonctions OFFICIELLES fingerprint() et
visually_matches() (non modifiées), et les horodatages avec la même règle que _check_sequence.
Usage : python -IBS -X utf8 etape3_diagnostic_mf.py <dossier temporaire>"""
import ctypes as c
from contextlib import ExitStack
from pathlib import Path
import sys, uuid

COPY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COPY))
from h264_native import GUID, P, U, L, gid, check, call, run, rel, key, mf, rw, runtime, gd, Startup, pixels
from mf_decode import MAJOR, SUBTYPE, SIZE, RATE, STRIDE, VIDEO, RGB32, H264, INVALID_STREAM, get_guid, pair
import quiz_guards as quiz

FLAGS = {0x1: "MF_SOURCE_READERF_ERROR", 0x2: "MF_SOURCE_READERF_ENDOFSTREAM", 0x4: "MF_SOURCE_READERF_NEWSTREAM",
         0x10: "MF_SOURCE_READERF_NATIVEMEDIATYPECHANGED", 0x20: "MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED",
         0x100: "MF_SOURCE_READERF_STREAMTICK", 0x200: "MF_SOURCE_READERF_ALLEFFECTSREMOVED"}
ATTRS = {"MF_MT_AVG_BITRATE": ("20332624-fb0d-4d9e-bd0d-cbf6786c102e", "u32"),
         "MF_MT_INTERLACE_MODE": ("e2724bb8-e676-4806-b4b2-a8d6efb44ccd", "u32"),
         "MF_MT_PIXEL_ASPECT_RATIO": ("c6376a1e-8d0a-4027-be45-6d9a0ad39bb6", "pair"),
         "MF_MT_GEOMETRIC_APERTURE": ("66758743-7e5f-400d-980a-aa8596c85696", "area"),
         "MF_MT_MINIMUM_DISPLAY_APERTURE": ("d7388766-18fe-48c6-a177-ee894867c8c4", "area"),
         "MF_MT_PAN_SCAN_APERTURE": ("79614dde-9187-48fb-b8c7-4d52689de649", "area"),
         "MF_MT_DEFAULT_STRIDE": (STRIDE, "i32"),
         "MF_MT_SAMPLE_SIZE": ("dad3ab78-1990-408b-bce2-eba673dacc10", "u32"),
         "MF_MT_FIXED_SIZE_SAMPLES": ("b8ebefaf-b718-4e04-b0a9-116775e3321b", "u32"),
         "MF_MT_MPEG2_PROFILE": ("ad76a80b-2d5c-4e0b-b375-64e520137036", "u32"),
         "MF_MT_MPEG2_LEVEL": ("96f66574-11c5-4015-8666-bff516436da7", "u32")}
NAMES_SUB = {H264: "H264", RGB32: "RGB32"}

def names(flags):
    out = [n for b, n in FLAGS.items() if flags & b]
    rest = flags & ~sum(FLAGS)
    if rest: out.append(f"INCONNU(0x{rest:x})")
    return "|".join(out) or "0"

def describe(mt):
    d = {"sous-type": NAMES_SUB.get(get_guid(mt, SUBTYPE), get_guid(mt, SUBTYPE)), "taille": pair(mt, SIZE)}
    try: d["débit d'images"] = pair(mt, RATE)
    except OSError: d["débit d'images"] = "absent"
    for label, (g, kind) in ATTRS.items():
        if kind in ("u32", "i32"):
            v = U(); hr = call(mt, 7, [c.POINTER(GUID), c.POINTER(U)], [c.byref(gid(g)), c.byref(v)])
            d[label] = (c.c_int32(v.value).value if kind == "i32" else v.value) if hr >= 0 else "absent"
        elif kind == "pair":
            v = c.c_uint64(); hr = call(mt, 8, [c.POINTER(GUID), c.POINTER(c.c_uint64)], [c.byref(gid(g)), c.byref(v)])
            d[label] = (v.value >> 32, v.value & 0xffffffff) if hr >= 0 else "absent"
        else:   # MFVideoArea : OffsetX, OffsetY (MFOffset = fract:u16, value:i16), Area (cx, cy)
            buf = (c.c_ubyte * 16)(); got = U()
            hr = call(mt, 15, [c.POINTER(GUID), c.POINTER(c.c_ubyte), U, c.POINTER(U)],
                      [c.byref(gid(g)), buf, 16, c.byref(got)])
            if hr >= 0:
                b = bytes(buf)
                d[label] = dict(x=int.from_bytes(b[2:4], "little", signed=True), y=int.from_bytes(b[6:8], "little", signed=True),
                                cx=int.from_bytes(b[8:12], "little", signed=True), cy=int.from_bytes(b[12:16], "little", signed=True))
            else:
                d[label] = "absent"
    return d

def stride_of(mt, width):
    step = U()
    hr = call(mt, 7, [c.POINTER(GUID), c.POINTER(U)], [c.byref(gid(STRIDE)), c.byref(step)])
    if hr < 0 and (hr & 0xffffffff) != 0xc00d36e6: check(hr)
    return (c.c_int32(step.value).value if hr >= 0 else -width * 4), hr >= 0

def main(tmp):
    path = tmp / "19505a058e2f471fb90d59693d5a6639" / "trial.mp4"
    with quiz.pin_poses(tmp / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA) as poses, ExitStack() as cleanup:
        cleanup.enter_context(runtime())
        token = P()
        if gd.GdiplusStartup(c.byref(token), c.byref(Startup(1, None, False, False)), None): raise SystemExit("GDI+")
        cleanup.callback(gd.GdiplusShutdown, token)
        refs = {i: quiz.fingerprint(pixels(poses[i]), quiz.WIDTH * 4) for i in quiz.POSES}
        # --- identique à mf_decode.stream ---
        attrs, reader = P(), P()
        check(mf.MFCreateAttributes(c.byref(attrs), 1)); cleanup.callback(rel, attrs)
        key(attrs, 21, "fb394f3d-ccf1-42ee-bbb3-f9b845d5681d", U, 1)
        check(rw.MFCreateSourceReaderFromURL(c.c_wchar_p(str(path.resolve(strict=True))), attrs, c.byref(reader)))
        cleanup.callback(rel, reader)
        native, extra = P(), P()
        run(reader, 5, [U, U, c.POINTER(P)], [0, 0, c.byref(native)]); cleanup.callback(rel, native)
        hr = call(reader, 5, [U, U, c.POINTER(P)], [1, 0, c.byref(extra)])
        print(f"Flux supplémentaire : {'PRÉSENT' if hr >= 0 else 'aucun'} (hr=0x{hr & 0xffffffff:08x})")
        if hr >= 0: rel(extra)
        print("TYPE NATIF :", describe(native))
        width, height = pair(native, SIZE)
        desired, current = P(), P()
        check(mf.MFCreateMediaType(c.byref(desired))); cleanup.callback(rel, desired)
        for attr, value in ((MAJOR, VIDEO), (SUBTYPE, RGB32)):
            key(desired, 24, attr, c.POINTER(GUID), c.byref(gid(value)))
        run(reader, 7, [U, P, P], [0, None, desired])
        run(reader, 6, [U, c.POINTER(P)], [0, c.byref(current)]); cleanup.callback(rel, current)
        stride, present = stride_of(current, width)
        print("TYPE COURANT après RGB32 :", describe(current))
        print(f"  stride retenu par mf_decode : {stride} ({'attribut présent' if present else 'attribut ABSENT -> -width*4 (bas en haut)'})")
        # --- boucle identique à mf_decode.samples, mais journalisée et sans arrêt ---
        n = 0; first_refusal = None; anomalies = 0; ref = None; mismatches = []; stamp_errors = []
        while True:
            idx, flags, stamp, sample = U(), U(), L(), P()
            run(reader, 9, [U, U, c.POINTER(U), c.POINTER(U), c.POINTER(L), c.POINTER(P)],
                [0, 0, c.byref(idx), c.byref(flags), c.byref(stamp), c.byref(sample)])
            refused = bool(idx.value or flags.value & ~2)
            if refused and first_refusal is None:
                first_refusal = (n, idx.value, flags.value)
            if flags.value & 0x20:
                newt = P(); run(reader, 6, [U, c.POINTER(P)], [0, c.byref(newt)])
                ns, npresent = stride_of(newt, width)
                print(f"  >>> CURRENTMEDIATYPECHANGED à l'image {n} : nouveau type {describe(newt)} ; stride {ns} "
                      f"({'présent' if npresent else 'ABSENT'})")
                rel(newt)
            line = None
            if sample:
                duration = L(); run(sample, 37, [c.POINTER(L)], [c.byref(duration)])
                buf, addr, length = P(), P(), U()
                run(sample, 41, [c.POINTER(P)], [c.byref(buf)])
                run(buf, 3, [c.POINTER(P), c.POINTER(U), c.POINTER(U)], [c.byref(addr), None, c.byref(length)])
                data = c.string_at(addr, length.value)
                run(buf, 4, [], []); rel(buf); rel(sample)
                ok_len = length.value == width * height * 4
                pts = round(n * 10_000_000 / 30); end = round((n + 1) * 10_000_000 / 30)
                ts_ok = abs(stamp.value - pts) <= 1000 and duration.value > 0 and abs(stamp.value + duration.value - end) <= 1000
                if not ts_ok: stamp_errors.append(n)
                if n in quiz.NAMES: ref = refs[n]
                vis = quiz.visually_matches(quiz.fingerprint(data, stride), ref) if ok_len else False
                if not vis: mismatches.append(n)
                line = (f"  image {n:3d} : idx={idx.value} flags=0x{flags.value:x} [{names(flags.value)}] "
                        f"temps={stamp.value} durée={duration.value} buffer={length.value} "
                        f"({'= 1080x1920x4' if ok_len else 'LONGUEUR INATTENDUE'}) horodatage={'OK' if ts_ok else 'ÉCART'} "
                        f"visuel={'OK' if vis else 'DIFFÉRENT'}")
                n += 1
            else:
                line = f"  (sans image) idx={idx.value} flags=0x{flags.value:x} [{names(flags.value)}] temps={stamp.value}"
            if n <= 5 or refused or not sample or (line and ("ÉCART" in line or "DIFFÉRENT" in line or "INATTENDUE" in line)):
                anomalies += refused
                print(line)
            if flags.value & 2:
                break
        print(f"TOTAL : {n} images décodées ; anomalies de drapeaux : {anomalies}")
        print(f"Première image refusée par mf_decode.samples : "
              + ("aucune" if first_refusal is None else
                 f"index {first_refusal[0]} (idx flux={first_refusal[1]}, flags=0x{first_refusal[2]:x} "
                 f"[{names(first_refusal[2])}]) -> motif « decoder reported a discontinuity or changed type »"))
        print(f"Horodatages hors règle (_check_sequence) : {len(stamp_errors)} {stamp_errors[:10]}")
        print(f"Images visuellement différentes (fingerprint/visually_matches officiels) : {len(mismatches)} {mismatches[:10]}")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
