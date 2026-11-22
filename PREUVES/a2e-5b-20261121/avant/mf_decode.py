"""Offline Windows Media Foundation reader. No writer, device, or network source."""
import ctypes as c
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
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

def samples(reader, width, height, stride):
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
