"""Encode only local generated PNGs, at one explicit sample per frame (Windows)."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path
P=c.c_void_p; U=c.c_uint32; L=c.c_longlong
class GUID(c.Structure):
    _fields_=[("bytes",c.c_ubyte*16)]
def gid(s): return GUID.from_buffer_copy(uuid.UUID(s).bytes_le)
def check(hr):
    if hr<0: raise OSError(f"HRESULT 0x{hr & 0xffffffff:08X}")
def call(obj,slot,types=(),args=()):
    fn=c.cast(obj,c.POINTER(c.POINTER(P))).contents[slot]
    return c.WINFUNCTYPE(c.c_long,P,*types)(fn)(obj,*args)
def run(obj,n,types,args): check(call(obj,n,types,args))
def rel(p): call(p,2)
def key(p,n,k,t,v): run(p,n,[c.POINTER(GUID),t],[c.byref(gid(k)),v])
mf=c.WinDLL("mfplat"); rw=c.WinDLL("mfreadwrite"); gd=c.WinDLL("gdiplus")


class Startup(c.Structure):
    _fields_=[("version",U),("cb",P),("bg",w.BOOL),("ext",w.BOOL)]

class Rect(c.Structure): _fields_=[(k,c.c_int) for k in ("x","y","w","h")]
class Bits(c.Structure): _fields_=[("w",U),("h",U),("stride",c.c_int),("format",c.c_int),("ptr",P),("reserved",c.c_size_t)]
W,H=1080,1920
def pixels(path):
    im=P(); b=Bits()
    if gd.GdipCreateBitmapFromFile(c.c_wchar_p(str(path)),c.byref(im)): raise ValueError(path.name)
    if gd.GdipBitmapLockBits(im,c.byref(Rect(0,0,W,H)),1,0x22009,c.byref(b)): raise ValueError("pixels")
    # MF receives explicit positive stride (top-down).
    raw=c.string_at(b.ptr,W*H*4) if b.stride==W*4 else b''.join(c.string_at(b.ptr+y*b.stride,W*4) for y in range(H))
    gd.GdipBitmapUnlockBits(im,c.byref(b));gd.GdipDisposeImage(im)
    return raw
def media(output):
    mt=P();check(mf.MFCreateMediaType(c.byref(mt)))
    def guid(k,v): key(mt,24,k,c.POINTER(GUID),c.byref(gid(v)))
    def u32(k,v): key(mt,21,k,U,v)
    def pair(k,a,b): key(mt,22,k,c.c_uint64,(a<<32)|b)
    guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f","73646976-0000-0010-8000-00aa00389b71")
    guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5",("34363248" if output else "00000016")+"-0000-0010-8000-00aa00389b71")
    pair("1652c33d-d6b2-4012-b834-72030849a37d",W,H)
    pair("c459a2e8-3d2c-4e44-b132-fee5156c7bb0",30,1)
    pair("c6376a1e-8d0a-4027-be45-6d9a0ad39bb6",1,1)
    u32("e2724bb8-e676-4806-b4b2-a8d6efb44ccd",2)
    if output:u32("20332624-fb0d-4d9e-bd0d-cbf6786c102e",4500000)
    else:u32("644b4e48-1e02-4516-b0eb-c01ca9d49ac6",W*4)
    return mt


@contextmanager
def runtime():
    ole = c.OleDLL("ole32")
    check(ole.CoInitializeEx(None,0))
    try:
        check(mf.MFStartup(0x20070,0))
        try:
            yield
        finally:
            check(mf.MFShutdown())
    finally:
        ole.CoUninitialize()

def registered_h264():
    class Pair(c.Structure):
        _fields_=[("major",GUID),("subtype",GUID)]
    category=gid("f79eac7d-e545-4387-bdee-d647d7bde42a")
    out=Pair(gid("73646976-0000-0010-8000-00aa00389b71"),gid("34363248-0000-0010-8000-00aa00389b71"))
    entries=c.POINTER(P)(); count=U()
    mf.MFTEnumEx.argtypes=[GUID,U,P,c.POINTER(Pair),c.POINTER(c.POINTER(P)),c.POINTER(U)]
    check(mf.MFTEnumEx(category,0x3f,None,c.byref(out),c.byref(entries),c.byref(count)))
    try:
        return count.value
    finally:
        for i in range(count.value):
            rel(entries[i])
        c.OleDLL("ole32").CoTaskMemFree(entries)

@contextmanager
def sink_writer(label,byte_stream,outtype,intype,checkpoint):
    with ExitStack() as stack:
        checkpoint()
        writer=P()
        check(rw.MFCreateSinkWriterFromURL(c.c_wchar_p(str(label)),byte_stream,None,c.byref(writer)))
        stack.callback(rel,writer)
        idx=U()
        checkpoint()
        run(writer,3,[P,c.POINTER(U)],[outtype,c.byref(idx)])
        run(writer,4,[U,P,P],[idx,intype,None])
        yield writer,idx

def inspect_pipeline(stack,allow_negotiation,checkpoint):
    stack.enter_context(runtime())
    outtype=media(True)
    stack.callback(rel,outtype)
    intype=media(False)
    stack.callback(rel,intype)
    subtype=GUID()
    run(outtype,10,[c.POINTER(GUID),c.POINTER(GUID)],[c.byref(gid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5")),c.byref(subtype)])
    native_subtype=str(uuid.UUID(bytes_le=bytes(subtype.bytes)))
    if native_subtype!="34363248-0000-0010-8000-00aa00389b71":
        raise RuntimeError("Unexpected native media type")
    count=registered_h264()
    if count<1:raise RuntimeError("No registered H.264 encoder")
    if not allow_negotiation:
        return native_subtype,count,False
    checkpoint()
    stream=P(); byte_stream=P()
    check(c.OleDLL("ole32").CreateStreamOnHGlobal(None,True,c.byref(stream)))
    stack.callback(rel,stream)
    check(mf.MFCreateMFByteStreamOnStream(stream,c.byref(byte_stream)))
    stack.callback(rel,byte_stream)
    # The non-null stream receives all bytes. The label selects the MP4 container only.
    if not byte_stream:raise RuntimeError("Memory stream unavailable")
    stack.enter_context(sink_writer("memory-only.mp4",byte_stream,outtype,intype,checkpoint))
    return native_subtype,count,True

def require_render_authorization(settings=None):
    """A1 : refuse tant que real_render_enabled est false (valeur par défaut), même avec un PIN valide.
    Même si l'indicateur devenait vrai, l'autorisation par PIN reste vérifiée par le moteur (real_auth.consume)."""
    import eco_mode
    if not eco_mode.load_flags(settings)["real_render_enabled"]:
        raise PermissionError("Real render locked")

def encode_original_frames(frames,output,checkpoint):
    """Dormant real pipeline; production cannot be reached in this study."""
    from quiz_guards import NAMES
    require_render_authorization()
    checkpoint()
    if output.exists():raise FileExistsError(output)
    with runtime(), ExitStack() as stack:
        token=P()
        check(gd.GdiplusStartup(c.byref(token),c.byref(Startup(1,None,False,False)),None))
        stack.callback(gd.GdiplusShutdown,token)
        outtype=media(True); stack.callback(rel,outtype)
        intype=media(False); stack.callback(rel,intype)
        tmp=output.with_name("encoding-"+uuid.uuid4().hex+".mp4")
        writer,idx=stack.enter_context(sink_writer(tmp,None,outtype,intype,checkpoint))
        checkpoint()
        check(call(writer,5))
        for i in range(540):
            checkpoint()
            if i in NAMES:
                raw=pixels(frames/NAMES[i])
            buf=P();sample=P()
            check(mf.MFCreateMemoryBuffer(len(raw),c.byref(buf)));addr=P()
            run(buf,3,[c.POINTER(P),P,P],[c.byref(addr),None,None])
            c.memmove(addr,raw,len(raw));check(call(buf,4));run(buf,6,[U],[len(raw)])
            check(mf.MFCreateSample(c.byref(sample)));run(sample,42,[P],[buf])
            start=round(i*10000000/30)
            run(sample,36,[L],[start]);run(sample,38,[L],[round((i+1)*10000000/30)-start])
            checkpoint()
            run(writer,6,[U,P],[idx,sample]);rel(buf);rel(sample)
        checkpoint()
        check(call(writer,11))
    checkpoint()
    tmp.rename(output)
