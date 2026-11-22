"""Tiny local container fixture. Multiplex a pre-existing synthetic JPEG without a video encoder."""
import struct

def pack(fmt, *values):
    return struct.pack(">"+fmt, *values)

def box(tag, data):
    return pack("I", 8+len(data))+tag+data

def full(tag, data):
    return box(tag, bytes(4)+data)

def build(jpeg, width=16, height=16, count=2, extra_audio=False):
    ftyp = box(b"ftyp", b"isom"+bytes(4)+b"isommp42")
    items = jpeg if isinstance(jpeg,list) else [jpeg]*count
    count=len(items)
    mdat = box(b"mdat", b"".join(items))
    identity = pack("9I",65536,0,0,0,65536,0,0,0,1<<30)
    mvhd = full(b"mvhd",pack("4I",0,0,30,count)+pack("IH",65536,256)+bytes(10)+identity+bytes(24)+pack("I",3))
    tkhd = box(b"tkhd",pack("I5I",7,0,0,1,0,count)+bytes(16)+identity+pack("II",width<<16,height<<16))
    mdhd = full(b"mdhd",pack("4IHH",0,0,30,count,0x55c4,0))
    hdlr = full(b"hdlr",bytes(4)+b"vide"+bytes(12)+b"Video\0")
    url = box(b"url ",pack("I",1))
    dinf = box(b"dinf",full(b"dref",pack("I",1)+url))
    entry = box(b"jpeg",bytes(6)+pack("H",1)+bytes(16)+pack("HHII",width,height,72<<16,72<<16)+bytes(4)+pack("H",1)+bytes(32)+pack("HH",24,65535))
    stbl = box(b"stbl",full(b"stsd",pack("I",1)+entry)+full(b"stts",pack("3I",1,count,1))+full(b"stsc",pack("4I",1,1,count,1))+full(b"stsz",pack("2I",0,count)+b"".join(pack("I",len(j)) for j in items))+full(b"stco",pack("2I",1,len(ftyp)+8)))
    minf = box(b"minf",box(b"vmhd",pack("I",1)+bytes(8))+dinf+stbl)
    track = box(b"trak",tkhd+box(b"mdia",mdhd+hdlr+minf))
    extra=box(b"trak",box(b"mdia",full(b"hdlr",bytes(4)+b"soun"+bytes(12)))) if extra_audio else b""
    return ftyp+mdat+box(b"moov",mvhd+track+extra)
