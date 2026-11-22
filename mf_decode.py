"""Offline Windows Media Foundation reader. No writer, device, or network source."""
import ctypes as c
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
import struct
import uuid

from h264_native import GUID, P, U, L, gid, check, call, run, rel, key, mf, rw, runtime

MAJOR = "48eba18e-f8c9-4687-bf11-0a74c9f96a8f"
SUBTYPE = "f7e34c9a-42e8-4714-b74b-cb29d72c35e5"
SIZE = "1652c33d-d6b2-4012-b834-72030849a37d"
RATE = "c459a2e8-3d2c-4e44-b132-fee5156c7bb0"
STRIDE = "644b4e48-1e02-4516-b0eb-c01ca9d49ac6"
VIDEO = "73646976-0000-0010-8000-00aa00389b71"
TAIL = "-0000-0010-8000-00aa00389b71"
H264 = "34363248" + TAIL
RGB32 = "00000016" + TAIL
INVALID_STREAM = 0xc00d36b3

class InvalidMedia(ValueError):
    pass

def get_guid(mt, attr):
    out = GUID()
    run(mt, 10, [c.POINTER(GUID), c.POINTER(GUID)], [c.byref(gid(attr)), c.byref(out)])
    return str(uuid.UUID(bytes_le=bytes(out.bytes)))

def pair(mt, attr):
    out = c.c_uint64()
    run(mt, 8, [c.POINTER(GUID), c.POINTER(c.c_uint64)], [c.byref(gid(attr)), c.byref(out)])
    return out.value >> 32, out.value & 0xffffffff

@dataclass(frozen=True)
class Format:
    codec: str
    size: tuple
    rate: tuple

@contextmanager
def stream(path):
    path = Path(path)
    with ExitStack() as cleanup:
        cleanup.enter_context(runtime())
        attrs, reader = P(), P()
        check(mf.MFCreateAttributes(c.byref(attrs), 1))
        cleanup.callback(rel, attrs)
        key(attrs, 21, "fb394f3d-ccf1-42ee-bbb3-f9b845d5681d", U, 1)
        check(rw.MFCreateSourceReaderFromURL(c.c_wchar_p(str(path.resolve(strict=True))), attrs, c.byref(reader)))
        cleanup.callback(rel, reader)
        native, extra = P(), P()
        run(reader, 5, [U, U, c.POINTER(P)], [0, 0, c.byref(native)])
        cleanup.callback(rel, native)
        hr = call(reader, 5, [U, U, c.POINTER(P)], [1, 0, c.byref(extra)])
        if hr >= 0:
            rel(extra)
            raise InvalidMedia("additional stream (including audio) forbidden")
        if (hr & 0xffffffff) != INVALID_STREAM:
            check(hr)
        if get_guid(native, MAJOR) != VIDEO:
            raise InvalidMedia("sole stream must be video")
        fmt = Format(get_guid(native, SUBTYPE), pair(native, SIZE), pair(native, RATE))
        width, height = fmt.size
        if not (0 < width <= 1080 and 0 < height <= 1920):
            raise InvalidMedia("unsupported dimensions")
        desired, current = P(), P()
        check(mf.MFCreateMediaType(c.byref(desired)))
        cleanup.callback(rel, desired)
        for attr, value in ((MAJOR, VIDEO), (SUBTYPE, RGB32)):
            key(desired, 24, attr, c.POINTER(GUID), c.byref(gid(value)))
        run(reader, 7, [U, P, P], [0, None, desired])
        run(reader, 6, [U, c.POINTER(P)], [0, c.byref(current)])
        cleanup.callback(rel, current)
        if get_guid(current, SUBTYPE) != RGB32 or pair(current, SIZE) != fmt.size:
            raise InvalidMedia("unsupported decoder output")
        step = U()
        hr = call(current, 7, [c.POINTER(GUID), c.POINTER(U)], [c.byref(gid(STRIDE)), c.byref(step)])
        if hr < 0 and (hr & 0xffffffff) != 0xc00d36e6:
            check(hr)
        # Uncompressed system RGB32 DIBs default to bottom-up when no stride attribute is supplied.
        stride = c.c_int32(step.value).value if hr >= 0 else -width*4
        if abs(stride) != width*4:
            raise InvalidMedia("unexpected decoded stride")
        yield fmt, samples(reader, width, height, stride)

# --- A2e-5b : changement de type unique et ciblé (largeur 1080 codée en 1088) -------------------------------------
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
