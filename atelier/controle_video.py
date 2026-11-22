"""ATELIER — contrôle de relecture du MP4 produit (Media Foundation, même principe que mf_decode, sans l'importer).
Preuve TECHNIQUE de l'atelier, pas une validation officielle ViralAgent.

Vérifie :
- pistes : exactement 1 vidéo H.264 + 1 audio AAC, aucun autre flux ; durée annoncée ;
- vidéo : les 420 images décodées une par une (RGB32), horodatages réguliers (écart <= 1 ms), 30 i/s, aucune image
  manquante ; chaque image comparée à l'empreinte réduite de l'image d'origine enregistrée au rendu (corruption,
  inversion, image manquante), avec un contrôle négatif (comparaison à une mauvaise image) ;
- audio : décodé en PCM, durée, saturation, et instant du pic sonore des bruitages clés (miaou, couic, boing) ;
- extrait les 8 images clés en PNG dans sorties\\controle\\.
Usage : python atelier\\controle_video.py [chemin.mp4]
"""
import ctypes as c
from contextlib import ExitStack
import json
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chat_lion_miroir as A
from chat_lion_miroir import P, U, L, GUID, gid, check, call, run, rel, key, mf, rw, gd

MF_PD_DURATION = "6c990d33-bb8e-477a-8598-0d5d96fcd88a"
GEOMETRIC_APERTURE = "66758743-7e5f-400d-980a-aa8596c85696"
INVALID_STREAM = 0xc00d36b3
ALL_STREAMS = 0xFFFFFFFE; MEDIA_SOURCE = 0xFFFFFFFF

def get_guid(mt, attr):
    out = GUID(); run(mt, 10, [c.POINTER(GUID), c.POINTER(GUID)], [c.byref(gid(attr)), c.byref(out)])
    import uuid; return str(uuid.UUID(bytes_le=bytes(out.bytes)))
def pair(mt, attr):
    out = c.c_uint64(); run(mt, 8, [c.POINTER(GUID), c.POINTER(c.c_uint64)], [c.byref(gid(attr)), c.byref(out)])
    return out.value >> 32, out.value & 0xffffffff
def u32(mt, attr):
    out = U(); hr = call(mt, 7, [c.POINTER(GUID), c.POINTER(U)], [c.byref(gid(attr)), c.byref(out)])
    return out.value if hr >= 0 else None
def area(mt):
    buf, got = (c.c_ubyte * 16)(), U()
    hr = call(mt, 15, [c.POINTER(GUID), c.POINTER(c.c_ubyte), U, c.POINTER(U)], [c.byref(gid(GEOMETRIC_APERTURE)), buf, 16, c.byref(got)])
    if hr < 0: return None
    _, x, _, y, cx, cy = struct.unpack("<HhHhii", bytes(buf)); return x, y, cx, cy

def open_reader(path, stack):
    attrs, reader = P(), P()
    check(mf.MFCreateAttributes(c.byref(attrs), 1)); stack.callback(rel, attrs)
    key(attrs, 21, "fb394f3d-ccf1-42ee-bbb3-f9b845d5681d", U, 1)                 # ENABLE_VIDEO_PROCESSING (comme mf_decode)
    check(rw.MFCreateSourceReaderFromURL(c.c_wchar_p(str(path)), attrs, c.byref(reader))); stack.callback(rel, reader)
    return reader

def streams(reader):
    found = []
    for i in range(8):
        mt = P(); hr = call(reader, 5, [U, U, c.POINTER(P)], [i, 0, c.byref(mt)])
        if hr < 0:
            if (hr & 0xffffffff) != INVALID_STREAM: check(hr)
            break
        try:
            major, sub = get_guid(mt, A.MAJOR), get_guid(mt, A.SUBTYPE)
            d = dict(index=i, major={A.VIDEO: "vidéo", A.AUDIO: "audio"}.get(major, major),
                     sous_type={A.H264: "H.264", A.AAC: "AAC"}.get(sub, sub))
            if major == A.VIDEO: d.update(taille=pair(mt, A.SIZE), debit_images=pair(mt, A.FRAME_RATE))
            if major == A.AUDIO: d.update(frequence=u32(mt, A.A_RATE), canaux=u32(mt, A.A_CH), bits=u32(mt, A.A_BITS))
            found.append(d)
        finally:
            rel(mt)
    return found

def duration(reader):
    pv = (c.c_ubyte * 24)()
    run(reader, 12, [U, c.POINTER(GUID), c.POINTER(c.c_ubyte * 24)], [MEDIA_SOURCE, c.byref(gid(MF_PD_DURATION)), c.byref(pv)])
    return struct.unpack_from("<Q", bytes(pv), 8)[0] / 1e7

def select_only(reader, index):
    run(reader, 4, [U, c.c_int], [ALL_STREAMS, 0]); run(reader, 4, [U, c.c_int], [index, 1])

def read(reader, index):
    idx, flags, stamp, sample = U(), U(), L(), P()
    run(reader, 9, [U, U, c.POINTER(U), c.POINTER(U), c.POINTER(L), c.POINTER(P)],
        [index, 0, c.byref(idx), c.byref(flags), c.byref(stamp), c.byref(sample)])
    if not sample: return flags.value, stamp.value, None, None
    try:
        dur = L(); run(sample, 37, [c.POINTER(L)], [c.byref(dur)])
        buf, addr, length = P(), P(), U()
        run(sample, 41, [c.POINTER(P)], [c.byref(buf)])
        try:
            run(buf, 3, [c.POINTER(P), c.POINTER(U), c.POINTER(U)], [c.byref(addr), None, c.byref(length)])
            data = c.string_at(addr, length.value); run(buf, 4, [], [])
        finally:
            rel(buf)
        return flags.value, stamp.value, dur.value, data
    finally:
        rel(sample)

def compare(a, b):
    diffs = [abs(x - y) for x, y in zip(a, b)]
    return sum(diffs) / len(diffs), max(diffs)

def check_video(path, ref, out_dir, log):
    W, H = ref["largeur"], ref["hauteur"]; thumbs = [bytes.fromhex(h) for h in ref["images"]]
    keys = {round(t * A.FPS): t for t in A.KEYFRAMES}
    res = dict(images=0, ecart_horodatage_max_ms=0.0, duree_image_min=None, duree_image_max=None, changements_type=[],
               ecart_moyen_max=0.0, ecart_case_max=0, images_hors_tolerance=[], controle_negatif_detectees=0,
               images_cles=[], drapeaux_anormaux=[])
    with ExitStack() as st:
        st.enter_context(A.runtime())
        tok = c.c_size_t(); A.G_["startup"](c.byref(tok), c.byref(A.Startup(1, None, False, False)), None)
        st.callback(gd.GdiplusShutdown, tok)
        reader = open_reader(path, st)
        info = streams(reader)
        vidx = next(s["index"] for s in info if s["major"] == "vidéo")
        select_only(reader, vidx)
        desired = A.media_type([(A.MAJOR, "guid", A.VIDEO), (A.SUBTYPE, "guid", A.RGB32)]); st.callback(rel, desired)
        run(reader, 7, [U, P, P], [vidx, None, desired])
        def current():
            mt = P(); run(reader, 6, [U, c.POINTER(P)], [vidx, c.byref(mt)])
            try:
                size = pair(mt, A.SIZE); s = u32(mt, A.STRIDE); ap = area(mt)
                return size, (c.c_int32(s).value if s is not None else -size[0] * 4), ap
            finally: rel(mt)
        size, stride, ap = current()
        i = 0
        while True:
            flags, stamp, dur, data = read(reader, vidx)
            if flags & 0x20:
                size, stride, ap = current()
                res["changements_type"].append(dict(image=i, taille=size, stride=stride, zone_utile=ap))
            if flags & ~0x22: res["drapeaux_anormaux"].append(dict(image=i, drapeaux=hex(flags)))
            if data is not None:
                expected = i * 1e7 / A.FPS
                res["ecart_horodatage_max_ms"] = max(res["ecart_horodatage_max_ms"], abs(stamp - expected) / 1e4)
                res["duree_image_min"] = dur if res["duree_image_min"] is None else min(res["duree_image_min"], dur)
                res["duree_image_max"] = dur if res["duree_image_max"] is None else max(res["duree_image_max"], dur)
                row = abs(stride)
                if len(data) != row * size[1] or (ap and (ap[0], ap[1], ap[2], ap[3]) != (0, 0, W, H)) or size[1] != H:
                    raise SystemExit(f"surface inattendue à l'image {i}")
                if stride < 0:   # remise à l'endroit (bas en haut)
                    data = b"".join(data[(size[1] - 1 - y) * row:(size[1] - 1 - y) * row + row] for y in range(size[1]))
                thumb = A.thumbnail(data, W, H, row)
                if i < len(thumbs):
                    mean, mx = compare(thumb, thumbs[i])
                    res["ecart_moyen_max"] = max(res["ecart_moyen_max"], round(mean, 2)); res["ecart_case_max"] = max(res["ecart_case_max"], mx)
                    if mean > 6 or mx > 80: res["images_hors_tolerance"].append(dict(image=i, ecart_moyen=round(mean, 2), ecart_max=mx))
                    wm, wx = compare(thumb, thumbs[(i + 210) % len(thumbs)])
                    if wm > 6 or wx > 80: res["controle_negatif_detectees"] += 1
                if i in keys:
                    crop = b"".join(data[y * row:y * row + W * 4] for y in range(H))
                    buf = (c.c_ubyte * len(crop)).from_buffer_copy(crop); bmp = P()
                    A.G_["bitmap"](W, H, W * 4, 0x22009, c.cast(buf, P), c.byref(bmp))   # RGB 32 bits : octet X ignoré
                    name = f"image-{keys[i]:05.2f}s-n{i:03d}.png"
                    try: A.G_["savefile"](bmp, str(out_dir / name), c.byref(gid(A.PNG_ENCODER)), None)
                    finally: A.G_["disposeimg"](bmp)
                    res["images_cles"].append(name)
                i += 1
                if i % 60 == 0: log(f"  vidéo : {i} images décodées")
            if flags & 0x2: break
        res["images"] = i
    return info, res

def check_audio(path, video_seconds, log):
    with ExitStack() as st:
        st.enter_context(A.runtime())
        reader = open_reader(path, st)
        info = streams(reader)
        aidx = next(s["index"] for s in info if s["major"] == "audio")
        select_only(reader, aidx)
        desired = A.media_type([(A.MAJOR, "guid", A.AUDIO), (A.SUBTYPE, "guid", A.PCM), (A.A_BITS, "u32", 16)]); st.callback(rel, desired)
        run(reader, 7, [U, P, P], [aidx, None, desired])
        mt = P(); run(reader, 6, [U, c.POINTER(P)], [aidx, c.byref(mt)])
        rate, ch = u32(mt, A.A_RATE), u32(mt, A.A_CH); rel(mt)
        chunks, first = [], None
        while True:
            flags, stamp, dur, data = read(reader, aidx)
            if data is not None:
                if first is None: first = stamp / 1e7
                chunks.append(data)
            if flags & 0x2: break
    pcm = memoryview(b"".join(chunks)).cast("h")
    mono = pcm if ch == 1 else pcm[::ch]
    n = len(mono); seconds = n / rate
    clipped = sum(1 for v in mono if v >= 32767 or v <= -32767)
    peak = max(abs(v) for v in mono) / 32767
    win = rate // 100                                                    # enveloppe RMS par fenêtres de 10 ms
    env = [math.sqrt(sum(v * v for v in mono[k:k + win]) / win) for k in range(0, n - win, win)]
    events = {}
    for name, t in A.EVENTS.items():
        a, b = int((t - 0.25 - first) * 100), int((t + 0.25 - first) * 100)
        k = max(range(max(0, a), min(len(env), b)), key=lambda j: env[j])
        measured = first + (k + 0.5) / 100
        events[name] = dict(geste_s=t, pic_mesure_s=round(measured, 3), ecart_ms=round((measured - t) * 1000, 1))
    return dict(frequence=rate, canaux=ch, debut_s=round(first, 4), echantillons=n, duree_s=round(seconds, 4),
                ecart_avec_video_ms=round((first + seconds - video_seconds) * 1000, 1), crete=round(peak, 3),
                echantillons_satures=clipped, bruitages=events)

def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "sorties" / "chat-lion-miroir.mp4").resolve()
    ref = json.loads(path.with_suffix(".empreintes.json").read_text(encoding="utf-8"))
    out_dir = path.parent / "controle"; out_dir.mkdir(exist_ok=True)
    log = lambda s: print(s, flush=True)
    with ExitStack() as st:
        st.enter_context(A.runtime())
        reader = open_reader(path, st); info = streams(reader); total = duration(reader)
    log(f"Pistes : {info} ; durée annoncée {total:.3f} s")
    _, video = check_video(path, ref, out_dir, log)
    audio = check_audio(path, video["images"] / A.FPS, log)
    vids = [s for s in info if s["major"] == "vidéo"]; auds = [s for s in info if s["major"] == "audio"]
    verdict = dict(
        pistes=len(info) == 2 and len(vids) == 1 and len(auds) == 1 and vids[0]["sous_type"] == "H.264" and auds[0]["sous_type"] == "AAC",
        duree_14s=abs(total - 14.0) <= 0.1, images_420=video["images"] == 420,
        cadence_30=vids[0]["debit_images"] == (30, 1) if vids else False,
        horodatages=video["ecart_horodatage_max_ms"] <= 1.0,
        aucune_image_corrompue=not video["images_hors_tolerance"] and not video["drapeaux_anormaux"],
        controle_negatif=video["controle_negatif_detectees"] >= 0.9 * video["images"],
        synchro_audio_video=abs(audio["ecart_avec_video_ms"]) <= 50,
        bruitages=all(abs(e["ecart_ms"]) <= 100 for e in audio["bruitages"].values()),
        sans_saturation=audio["echantillons_satures"] == 0, images_cles=len(video["images_cles"]) == 8)
    report = dict(fichier=str(path), duree_annoncee_s=round(total, 4), pistes=info, video=video, audio=audio,
                  verdict=verdict, tout_conforme=all(verdict.values()))
    (out_dir / "controle.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["tout_conforme"] else 1

if __name__ == "__main__":
    sys.exit(main())
