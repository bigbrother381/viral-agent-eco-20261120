"""A2e-5b : remplacements exacts et comptés. Correction 1 : mf_decode.samples ; correction 2 : validation_entry.
Usage : python -IBS -X utf8 appliquer_a2e5b.py"""
import os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[2])
def rep(f, a, b, n=1):
    p = Path(f); t = p.read_text(encoding="utf-8")
    assert t.count(a) == n, (f, a[:70], t.count(a)); p.write_text(t.replace(a, b), encoding="utf-8")

OLD_SAMPLES = '''def samples(reader, width, height, stride):
    while True:
        idx, flags, stamp, sample = U(), U(), L(), P()
        run(reader, 9, [U,U,c.POINTER(U),c.POINTER(U),c.POINTER(L),c.POINTER(P)],
            [0,0,c.byref(idx),c.byref(flags),c.byref(stamp),c.byref(sample)])
        with ExitStack() as cleanup:
            if sample:
                cleanup.callback(rel, sample)
            if idx.value or flags.value & ~2:
                raise InvalidMedia("decoder reported a discontinuity or changed type")
            if sample:
                duration = L()
                run(sample, 37, [c.POINTER(L)], [c.byref(duration)])
                buf, addr, length = P(), P(), U()
                run(sample, 41, [c.POINTER(P)], [c.byref(buf)])
                cleanup.callback(rel, buf)
                run(buf, 3, [c.POINTER(P),c.POINTER(U),c.POINTER(U)], [c.byref(addr),None,c.byref(length)])
                cleanup.callback(run, buf, 4, [], [])
                if length.value != width*height*4:
                    raise InvalidMedia("truncated decoded surface")
                data = c.string_at(addr, length.value)
            elif not flags.value & 2:
                raise InvalidMedia("decoder returned neither an image nor EOS")
        if sample:
            yield stamp.value, duration.value, data, stride
        if flags.value & 2:
            return
'''

NEW_SAMPLES = '''# --- A2e-5b : changement de type unique et ciblé (largeur 1080 codée en 1088) -------------------------------------
# Une largeur de 1080 n'est pas multiple de 16 : le flux H.264 est codé en 1088 colonnes. Le décodeur le découvre à la
# 1re image et signale MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED : surface RGB32 1088x1920 (stride ±4352) dont la zone
# utile est exactement (0,0,1080,1920). Ce SEUL cas est accepté ; chaque image est recadrée à 1080 colonnes et livrée à
# quiz_guards au format inchangé (1080*1920*4, stride ±4320). Tout autre cas est refusé avec un message distinct.
EOS = 0x2
TYPE_CHANGED = 0x20
PADDED = {(1080, 1920): 1088}                  # seule taille de surface élargie admise
GEOMETRIC_APERTURE = "66758743-7e5f-400d-980a-aa8596c85696"
MINIMUM_DISPLAY_APERTURE = "d7388766-18fe-48c6-a177-ee894867c8c4"
NOT_FOUND = 0xc00d36e6

def refused(message, frame):
    error = InvalidMedia(f"{message} (frame {frame})")
    error.frame = frame
    return error

def visible_area(mt, attr):
    """MFVideoArea (16 octets) ou None si l'attribut est absent ; toute autre forme est refusée."""
    buf, got = (c.c_ubyte * 16)(), U()
    hr = call(mt, 15, [c.POINTER(GUID), c.POINTER(c.c_ubyte), U, c.POINTER(U)], [c.byref(gid(attr)), buf, 16, c.byref(got)])
    if hr < 0:
        if (hr & 0xffffffff) == NOT_FOUND:
            return None
        raise InvalidMedia("changed type refused: unreadable visible area")
    if got.value != 16:
        raise InvalidMedia("changed type refused: malformed visible area")
    return bytes(buf)

def check_padded_type(mt, width, height):
    """Nouveau type courant après le drapeau : RGB32, 1088x1920, zone utile (0,0,1080,1920), stride ±4352.
    Retourne le stride signé de la surface élargie."""
    if get_guid(mt, SUBTYPE) != RGB32:
        raise InvalidMedia("changed type refused: subtype is not RGB32")
    padded = PADDED.get((width, height))
    size = pair(mt, SIZE)
    if padded is None or size != (padded, height):
        raise InvalidMedia(f"changed type refused: unexpected size {size[0]}x{size[1]}")
    area = visible_area(mt, GEOMETRIC_APERTURE)
    if area is None:
        area = visible_area(mt, MINIMUM_DISPLAY_APERTURE)
    # MFOffset x (fract, value), MFOffset y (fract, value), SIZE (cx, cy) : exactement (0,0,width,height)
    if area != struct.pack("<HhHhii", 0, 0, 0, 0, width, height):
        raise InvalidMedia("changed type refused: visible area is not (0,0,%d,%d)" % (width, height))
    step = U()
    hr = call(mt, 7, [c.POINTER(GUID), c.POINTER(U)], [c.byref(gid(STRIDE)), c.byref(step)])
    if hr < 0:
        raise InvalidMedia("changed type refused: stride missing")
    signed = c.c_int32(step.value).value
    if abs(signed) != padded * 4:
        raise InvalidMedia(f"changed type refused: unexpected stride {signed}")
    return signed

def current_padded_stride(reader, width, height):
    mt = P()
    run(reader, 6, [U, c.POINTER(P)], [0, c.byref(mt)])
    try:
        return check_padded_type(mt, width, height)
    finally:
        rel(mt)

def read_sample(reader):
    """Un ReadSample : (idx, drapeaux, horodatage, durée, octets de la surface ou None)."""
    idx, flags, stamp, sample = U(), U(), L(), P()
    run(reader, 9, [U,U,c.POINTER(U),c.POINTER(U),c.POINTER(L),c.POINTER(P)],
        [0,0,c.byref(idx),c.byref(flags),c.byref(stamp),c.byref(sample)])
    if not sample:
        return idx.value, flags.value, stamp.value, None, None
    with ExitStack() as cleanup:
        cleanup.callback(rel, sample)
        duration = L()
        run(sample, 37, [c.POINTER(L)], [c.byref(duration)])
        buf, addr, length = P(), P(), U()
        run(sample, 41, [c.POINTER(P)], [c.byref(buf)])
        cleanup.callback(rel, buf)
        run(buf, 3, [c.POINTER(P),c.POINTER(U),c.POINTER(U)], [c.byref(addr),None,c.byref(length)])
        cleanup.callback(run, buf, 4, [], [])
        return idx.value, flags.value, stamp.value, duration.value, c.string_at(addr, length.value)

def samples(reader, width, height, stride):
    frame = 0
    padded_stride = None                          # None : aucun changement de type (surface 1080, cas d'origine)
    while True:
        idx, flags, stamp, duration, data = read_sample(reader)
        if idx:
            raise refused(f"decoder reported stream index {idx}", frame)
        unexpected = flags & ~(EOS | TYPE_CHANGED)
        if unexpected:
            raise refused(f"decoder reported a discontinuity or unexpected flag 0x{unexpected:x}", frame)
        if flags & TYPE_CHANGED:
            if padded_stride is not None:
                raise refused("second decoder type change refused", frame)
            if frame != 0 or data is None:
                raise refused("decoder type change refused after the first frame", frame)
            padded_stride = current_padded_stride(reader, width, height)
        if data is not None:
            if padded_stride is None:
                if len(data) != width*height*4:
                    raise refused("truncated decoded surface", frame)
                out_stride = stride
            else:
                row = abs(padded_stride)
                if len(data) != row*height:
                    raise refused("unexpected padded surface length", frame)
                keep = width*4                    # zone utile en (0,0) : les 1080 premières colonnes de chaque ligne
                data = b"".join(data[y*row:y*row + keep] for y in range(height))
                out_stride = keep if padded_stride > 0 else -keep
            yield stamp, duration, data, out_stride
            frame += 1
        elif not flags & EOS:
            raise refused("decoder returned neither an image nor EOS", frame)
        if flags & EOS:
            return
'''
rep("mf_decode.py", OLD_SAMPLES, NEW_SAMPLES)
rep("mf_decode.py", "from pathlib import Path\nimport uuid\n", "from pathlib import Path\nimport struct\nimport uuid\n")

# Correction 2 : validation-error.json avant la sortie 71 (code et classement inchangés)
rep("encode-block-puzzle.py",
    '''    except (OSError,ValueError,KeyError):
        raise SystemExit(71)
''',
    '''    except (OSError,ValueError,KeyError) as error:
        validation_error(folder,error)
        raise SystemExit(71)

def validation_error(folder,error):
    """A2e-5b : cause exacte d'un refus de validation (type, message, heure, index d'image si connu), sans secret,
    dans validation-error.json (même principe que resource-stop.json). La sortie reste 71 = OUTPUT_NOT_VALIDATED."""
    frame=getattr(error,"frame",None)
    if frame is None:
        found=re.search(r"frame (\\d+)",str(error))
        frame=int(found.group(1)) if found else None
    try:
        marker(folder,"validation-error.json",json.dumps({"type":f"{type(error).__module__}.{type(error).__name__}",
               "message":str(error),"heure":time.strftime("%Y-%m-%dT%H:%M:%S"),"image":frame},ensure_ascii=False))
    except OSError:
        pass
''')
print("ok")
