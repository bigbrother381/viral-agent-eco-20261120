"""ATELIER D'ANIMATION (prototype A3) — « Le Roi du Miroir », 14 s, animation « marionnette ».

Indépendant du moteur ViralAgent : n'importe AUCUN module de la copie (ni adaptive, real_auth, recovery, anchors,
owner_pin, configure_pin, eventlog_anchor, render_once, h264_native…). Le code Media Foundation est recopié ici.
Aucune dépendance externe : dessin GDI+ (Windows) par ctypes, son synthétisé en Python pur, encodage H.264 + AAC par
Media Foundation (SinkWriter). Aucun réseau, aucun fichier téléchargé.

Image par image (flux) : chaque image est dessinée puis envoyée à l'encodeur ; jamais les 420 images en mémoire.
Usage : python atelier\\chat_lion_miroir.py [--taille 1080x1920|540x960] [--sortie chemin.mp4]
"""
import argparse
import array
import ctypes as c
from ctypes import wintypes as w
from contextlib import ExitStack, contextmanager
import json
import math
import os
from pathlib import Path
import random
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
FPS, SECONDS = 30, 14
FRAMES = FPS * SECONDS                      # 420
RATE = 44100                                # audio mono 16 bits
PER_FRAME = RATE // FPS                     # 1470 échantillons par image
LW, LH = 540, 960                           # espace logique de dessin
EVENTS = {"miaou": 5.20, "couic": 7.20, "boing": 7.60}   # instants des gestes (bruitage calé dessus)
KEYFRAMES = (0.8, 3.2, 4.8, 7.4, 8.1, 9.3, 10.0, 12.3)
GRID = (12, 21)                             # empreinte réduite de chaque image (contrôle de relecture)

# ----------------------------------------------------------------------------------------------------------------------
# COM / Media Foundation (recopié du principe de h264_native.py, sans import)
P = c.c_void_p; U = c.c_uint32; L = c.c_longlong
class GUID(c.Structure):
    _fields_ = [("bytes", c.c_ubyte * 16)]
def gid(s): return GUID.from_buffer_copy(uuid.UUID(s).bytes_le)
def check(hr):
    if hr < 0: raise OSError(f"HRESULT 0x{hr & 0xffffffff:08X}")
def call(obj, slot, types=(), args=()):
    fn = c.cast(obj, c.POINTER(c.POINTER(P))).contents[slot]
    return c.WINFUNCTYPE(c.c_long, P, *types)(fn)(obj, *args)
def run(obj, n, types, args): check(call(obj, n, types, args))
def rel(p): call(p, 2)
def key(p, n, k, t, v): run(p, n, [c.POINTER(GUID), t], [c.byref(gid(k)), v])
mf = c.WinDLL("mfplat"); rw = c.WinDLL("mfreadwrite"); gd = c.WinDLL("gdiplus")

TAIL = "-0000-0010-8000-00aa00389b71"
MAJOR = "48eba18e-f8c9-4687-bf11-0a74c9f96a8f"; SUBTYPE = "f7e34c9a-42e8-4714-b74b-cb29d72c35e5"
VIDEO = "73646976" + TAIL; AUDIO = "73647561" + TAIL
H264 = "34363248" + TAIL; RGB32 = "00000016" + TAIL; AAC = "00001610" + TAIL; PCM = "00000001" + TAIL
SIZE = "1652c33d-d6b2-4012-b834-72030849a37d"; FRAME_RATE = "c459a2e8-3d2c-4e44-b132-fee5156c7bb0"
PAR = "c6376a1e-8d0a-4027-be45-6d9a0ad39bb6"; INTERLACE = "e2724bb8-e676-4806-b4b2-a8d6efb44ccd"
BITRATE = "20332624-fb0d-4d9e-bd0d-cbf6786c102e"; STRIDE = "644b4e48-1e02-4516-b0eb-c01ca9d49ac6"
A_BITS = "f2deb57f-40fa-4764-aa33-ed4f2d1ff669"; A_RATE = "5faeeae7-0290-4c31-9e8a-c534f68d9dba"
A_CH = "37e48bf5-645e-4c5b-89de-ada9e29b696a"; A_AVG = "1aab75c8-cfef-451c-ab95-ac034b8e1731"
A_ALIGN = "322de230-9eeb-43bd-ab7a-ff412251541d"

@contextmanager
def runtime():
    ole = c.OleDLL("ole32")
    check(ole.CoInitializeEx(None, 0))
    try:
        check(mf.MFStartup(0x20070, 0))
        try: yield
        finally: check(mf.MFShutdown())
    finally:
        ole.CoUninitialize()

def media_type(fields):
    mt = P(); check(mf.MFCreateMediaType(c.byref(mt)))
    for k, kind, v in fields:
        if kind == "guid": key(mt, 24, k, c.POINTER(GUID), c.byref(gid(v)))
        elif kind == "u32": key(mt, 21, k, U, v)
        else: key(mt, 22, k, c.c_uint64, (v[0] << 32) | v[1])
    return mt

def video_types(W, H):
    common = [(MAJOR, "guid", VIDEO), (SIZE, "pair", (W, H)), (FRAME_RATE, "pair", (FPS, 1)), (PAR, "pair", (1, 1)),
              (INTERLACE, "u32", 2)]
    out = media_type(common + [(SUBTYPE, "guid", H264), (BITRATE, "u32", 4_500_000 if W >= 1080 else 2_500_000)])
    inp = media_type(common + [(SUBTYPE, "guid", RGB32), (STRIDE, "u32", W * 4)])
    return out, inp

def audio_types():
    common = [(MAJOR, "guid", AUDIO), (A_BITS, "u32", 16), (A_RATE, "u32", RATE), (A_CH, "u32", 1)]
    out = media_type(common + [(SUBTYPE, "guid", AAC), (A_AVG, "u32", 16000)])          # 128 kbit/s
    inp = media_type(common + [(SUBTYPE, "guid", PCM), (A_ALIGN, "u32", 2), (A_AVG, "u32", RATE * 2)])
    return out, inp

def write_sample(writer, stream, data_ptr, size, start, duration):
    buf, sample, addr = P(), P(), P()
    check(mf.MFCreateMemoryBuffer(size, c.byref(buf)))
    run(buf, 3, [c.POINTER(P), P, P], [c.byref(addr), None, None])
    c.memmove(addr, data_ptr, size); check(call(buf, 4)); run(buf, 6, [U], [size])
    check(mf.MFCreateSample(c.byref(sample))); run(sample, 42, [P], [buf])
    run(sample, 36, [L], [start]); run(sample, 38, [L], [duration])
    run(writer, 6, [U, P], [stream, sample]); rel(buf); rel(sample)

# ----------------------------------------------------------------------------------------------------------------------
# GDI+ (ctypes)
class PointF(c.Structure): _fields_ = [("x", c.c_float), ("y", c.c_float)]
class RectF(c.Structure): _fields_ = [("x", c.c_float), ("y", c.c_float), ("w", c.c_float), ("h", c.c_float)]
class Startup(c.Structure): _fields_ = [("version", U), ("cb", P), ("bg", w.BOOL), ("ext", w.BOOL)]
F = c.c_float; I = c.c_int
def _api(name, *args):
    fn = getattr(gd, name); fn.argtypes = list(args); fn.restype = c.c_int
    def checked(*a):
        status = fn(*a)
        if status: raise OSError(f"GDI+ {name} : statut {status}")
    return checked
G_ = dict(
    startup=_api("GdiplusStartup", c.POINTER(c.c_size_t), c.POINTER(Startup), P),
    bitmap=_api("GdipCreateBitmapFromScan0", I, I, I, I, P, c.POINTER(P)),
    graphics=_api("GdipGetImageGraphicsContext", P, c.POINTER(P)),
    smoothing=_api("GdipSetSmoothingMode", P, I), pixoff=_api("GdipSetPixelOffsetMode", P, I),
    texthint=_api("GdipSetTextRenderingHint", P, I), clear=_api("GdipGraphicsClear", P, U),
    solid=_api("GdipCreateSolidFill", U, c.POINTER(P)), setfill=_api("GdipSetSolidFillColor", P, U),
    pen=_api("GdipCreatePen1", U, F, I, c.POINTER(P)), pencolor=_api("GdipSetPenColor", P, U),
    penwidth=_api("GdipSetPenWidth", P, F), join=_api("GdipSetPenLineJoin", P, I),
    caps=_api("GdipSetPenLineCap197819", P, I, I, I),
    fell=_api("GdipFillEllipse", P, P, F, F, F, F), dell=_api("GdipDrawEllipse", P, P, F, F, F, F),
    frect=_api("GdipFillRectangle", P, P, F, F, F, F),
    fpoly=_api("GdipFillPolygon", P, P, c.POINTER(PointF), I, I), dpoly=_api("GdipDrawPolygon", P, P, c.POINTER(PointF), I),
    fcurve=_api("GdipFillClosedCurve2", P, P, c.POINTER(PointF), I, F, I),
    dccurve=_api("GdipDrawClosedCurve2", P, P, c.POINTER(PointF), I, F),
    dcurve=_api("GdipDrawCurve2", P, P, c.POINTER(PointF), I, F),
    dline=_api("GdipDrawLine", P, P, F, F, F, F), darc=_api("GdipDrawArc", P, P, F, F, F, F, F, F),
    path=_api("GdipCreatePath", I, c.POINTER(P)), resetpath=_api("GdipResetPath", P),
    arc=_api("GdipAddPathArc", P, F, F, F, F, F, F), closefig=_api("GdipClosePathFigure", P),
    pathstr=_api("GdipAddPathString", P, c.c_wchar_p, I, P, I, F, c.POINTER(RectF), P),
    fpath=_api("GdipFillPath", P, P, P), dpath=_api("GdipDrawPath", P, P, P),
    family=_api("GdipCreateFontFamilyFromName", c.c_wchar_p, P, c.POINTER(P)),
    sformat=_api("GdipCreateStringFormat", I, c.c_ushort, c.POINTER(P)),
    salign=_api("GdipSetStringFormatAlign", P, I), slalign=_api("GdipSetStringFormatLineAlign", P, I),
    translate=_api("GdipTranslateWorldTransform", P, F, F, I), scale=_api("GdipScaleWorldTransform", P, F, F, I),
    rotate=_api("GdipRotateWorldTransform", P, F, I), resetw=_api("GdipResetWorldTransform", P),
    save=_api("GdipSaveGraphics", P, c.POINTER(U)), restore=_api("GdipRestoreGraphics", P, U),
    cliprect=_api("GdipSetClipRect", P, F, F, F, F, I), resetclip=_api("GdipResetClip", P),
    delg=_api("GdipDeleteGraphics", P), disposeimg=_api("GdipDisposeImage", P),
    delbrush=_api("GdipDeleteBrush", P), delpen=_api("GdipDeletePen", P), delpath=_api("GdipDeletePath", P),
    delfamily=_api("GdipDeleteFontFamily", P), delformat=_api("GdipDeleteStringFormat", P),
    savefile=_api("GdipSaveImageToFile", P, c.c_wchar_p, c.POINTER(GUID), P),
)
PNG_ENCODER = "557cf406-1a04-11d3-9a73-0000f81ef32e"

def argb(r, g, b, a=255):
    return (int(a) << 24) | (int(r) << 16) | (int(g) << 8) | int(b)

def pts(points):
    arr = (PointF * len(points))(*[PointF(x, y) for x, y in points])
    return arr, len(points)

class Canvas:
    """Bitmap 32 bits sur un tampon ctypes (top-down, stride W*4) : le tampon part directement à l'encodeur."""
    def __init__(self, W, H, stack):
        self.W, self.H = W, H
        self.buffer = (c.c_ubyte * (W * H * 4))()
        self.bmp, self.g = P(), P()
        G_["bitmap"](W, H, W * 4, 0x26200A, c.cast(self.buffer, P), c.byref(self.bmp)); stack.callback(G_["disposeimg"], self.bmp)
        G_["graphics"](self.bmp, c.byref(self.g)); stack.callback(G_["delg"], self.g)
        G_["smoothing"](self.g, 4); G_["pixoff"](self.g, 4); G_["texthint"](self.g, 4)
        self.brush, self.pen, self.path = P(), P(), P()
        G_["solid"](argb(0, 0, 0), c.byref(self.brush)); stack.callback(G_["delbrush"], self.brush)
        G_["pen"](argb(0, 0, 0), F(3), 0, c.byref(self.pen)); stack.callback(G_["delpen"], self.pen)
        G_["join"](self.pen, 2); G_["caps"](self.pen, 2, 2, 2)
        G_["path"](0, c.byref(self.path)); stack.callback(G_["delpath"], self.path)
        self.family = P()
        for name in ("Comic Sans MS", "Segoe UI", "Arial"):
            try:
                G_["family"](name, None, c.byref(self.family)); self.font_name = name; break
            except OSError:
                continue
        stack.callback(G_["delfamily"], self.family)
        self.fmt = P(); G_["sformat"](0, 0, c.byref(self.fmt)); stack.callback(G_["delformat"], self.fmt)
        G_["salign"](self.fmt, 1); G_["slalign"](self.fmt, 1)
        self.tint = None
    # couleurs (teinte bleue pour le reflet)
    def col(self, r, g, b, a=255):
        if self.tint:
            k, (tr, tg, tb) = self.tint
            r, g, b = r + (tr - r) * k, g + (tg - g) * k, b + (tb - b) * k
        return argb(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), max(0, min(255, a)))
    def fill(self, rgb, a=255): G_["setfill"](self.brush, self.col(*rgb, a)); return self.brush
    def stroke(self, rgb, width, a=255):
        G_["pencolor"](self.pen, self.col(*rgb, a)); G_["penwidth"](self.pen, F(width)); return self.pen
    # primitives (coordonnées logiques, transformées par la caméra)
    def ellipse(self, cx, cy, rx, ry, color, outline=None, width=4, a=255):
        G_["fell"](self.g, self.fill(color, a), F(cx - rx), F(cy - ry), F(2 * rx), F(2 * ry))
        if outline: G_["dell"](self.g, self.stroke(outline, width, a), F(cx - rx), F(cy - ry), F(2 * rx), F(2 * ry))
    def rect(self, x, y, wd, ht, color, a=255): G_["frect"](self.g, self.fill(color, a), F(x), F(y), F(wd), F(ht))
    def poly(self, points, color, outline=None, width=4, a=255):
        arr, n = pts(points)
        G_["fpoly"](self.g, self.fill(color, a), arr, n, 0)
        if outline: G_["dpoly"](self.g, self.stroke(outline, width, a), arr, n)
    def blob(self, points, color, outline=None, width=4, tension=0.5, a=255):
        arr, n = pts(points)
        G_["fcurve"](self.g, self.fill(color, a), arr, n, F(tension), 0)
        if outline: G_["dccurve"](self.g, self.stroke(outline, width, a), arr, n, F(tension))
    def curve(self, points, color, width, tension=0.5, a=255):
        arr, n = pts(points); G_["dcurve"](self.g, self.stroke(color, width, a), arr, n, F(tension))
    def line(self, x1, y1, x2, y2, color, width, a=255):
        G_["dline"](self.g, self.stroke(color, width, a), F(x1), F(y1), F(x2), F(y2))
    def arc(self, cx, cy, rx, ry, start, sweep, color, width, a=255):
        G_["darc"](self.g, self.stroke(color, width, a), F(cx - rx), F(cy - ry), F(2 * rx), F(2 * ry), F(start), F(sweep))
    def rounded(self, x, y, wd, ht, r, color, outline=None, width=4, a=255):
        p = self.path; G_["resetpath"](p)
        G_["arc"](p, F(x), F(y), F(2 * r), F(2 * r), F(180), F(90))
        G_["arc"](p, F(x + wd - 2 * r), F(y), F(2 * r), F(2 * r), F(270), F(90))
        G_["arc"](p, F(x + wd - 2 * r), F(y + ht - 2 * r), F(2 * r), F(2 * r), F(0), F(90))
        G_["arc"](p, F(x), F(y + ht - 2 * r), F(2 * r), F(2 * r), F(90), F(90))
        G_["closefig"](p); G_["fpath"](self.g, self.fill(color, a), p)
        if outline: G_["dpath"](self.g, self.stroke(outline, width, a), p)
    def text(self, s, cx, cy, size, color, outline=(60, 35, 20), width=5, box=(520, 140), a=255):
        p = self.path; G_["resetpath"](p)
        r = RectF(cx - box[0] / 2, cy - box[1] / 2, box[0], box[1])
        G_["pathstr"](p, s, len(s), self.family, 1, F(size), c.byref(r), self.fmt)
        if outline: G_["dpath"](self.g, self.stroke(outline, width, a), p)
        G_["fpath"](self.g, self.fill(color, a), p)
    # transformations
    def push(self):
        st = U(); G_["save"](self.g, c.byref(st)); return st.value
    def pop(self, st): G_["restore"](self.g, U(st))
    def move(self, dx, dy): G_["translate"](self.g, F(dx), F(dy), 0)
    def zoom(self, sx, sy=None): G_["scale"](self.g, F(sx), F(sx if sy is None else sy), 0)
    def turn(self, deg): G_["rotate"](self.g, F(deg), 0)
    def clip(self, x, y, wd, ht): G_["cliprect"](self.g, F(x), F(y), F(wd), F(ht), 0)
    def save_png(self, path):
        G_["savefile"](self.bmp, str(path), c.byref(gid(PNG_ENCODER)), None)

# ----------------------------------------------------------------------------------------------------------------------
# Outils de minutage
def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def seg(t, a, b): return clamp((t - a) / (b - a))
def smooth(x): x = clamp(x); return x * x * (3 - 2 * x)
def lerp(a, b, k): return a + (b - a) * k
def pop_in(t, start, dur=0.18):
    """Apparition « pop » avec léger dépassement (bulles)."""
    k = clamp((t - start) / dur)
    return 0.0 if k <= 0 else 1 + 0.25 * math.sin(k * math.pi) * (1 - k) if k < 1 else 1.0

INK = (58, 34, 22)                               # contour foncé
ORANGE, ORANGE_D, CREAM = (242, 150, 58), (214, 112, 36), (252, 228, 190)
MANE, MANE_D = (184, 86, 34), (150, 62, 22)

# ----------------------------------------------------------------------------------------------------------------------
# Personnages (origine = point entre les pattes, au sol ; regarde vers +x)
def draw_cat(cv, p):
    walk, bounce = p.get("walk", 0.0), p.get("bounce", 0.0)
    mane, puff, bristle = p.get("mane", 1.0), p.get("puff", 0.0), p.get("bristle", 0.0)
    eyes, blink, mouth = p.get("eyes", 1.0), p.get("blink", 0.0), p.get("mouth", "closed")
    st = cv.push(); cv.move(0, -bounce)
    # queue (remue)
    sw = math.sin(p.get("tail", 0.0))
    tail = [(-38, -46), (-60, -58 + 6 * sw), (-74, -86 + 10 * sw), (-66 + 8 * sw, -112)]
    cv.curve(tail, INK, 15); cv.curve(tail, ORANGE, 9)
    cv.ellipse(tail[-1][0], tail[-1][1], 9, 11, MANE, INK, 3.5)
    # pattes du fond (plus foncées), corps, pattes de devant
    def leg(x, phase, color):
        swing = math.sin(walk + phase) * 9; lift = max(0.0, math.cos(walk + phase)) * 6
        cv.line(x, -34, x + swing, -6 - lift, INK, 17); cv.line(x, -34, x + swing, -6 - lift, color, 11)
        cv.ellipse(x + swing + 3, -5 - lift, 10, 6, color, INK, 3.5)
    leg(-26, math.pi, ORANGE_D); leg(26, 0, ORANGE_D)
    cv.ellipse(0, -50, 52 * (1 + 0.08 * puff), 32 * (1 + 0.05 * puff), ORANGE, INK, 4.5)
    cv.ellipse(18, -44, 22 * (1 + 0.3 * puff), 18 * (1 + 0.25 * puff), CREAM)          # poitrail (bombé)
    for i in range(3):                                                                  # rayures
        cv.arc(-14 + i * 14, -72, 7, 12, 200, 140, ORANGE_D, 4)
    leg(-34, 0, ORANGE); leg(18, math.pi, ORANGE)
    # crinière (trop grande) : contour doux, hérissé si « bristle »
    hx, hy = 38, -102
    n = 18; pts_ = []
    for i in range(n):
        a = 2 * math.pi * i / n + 0.12 * math.sin(p.get("tail", 0) * 0.5)
        r = (48 if i % 2 == 0 else 38) * mane
        r *= 1 + (0.22 if i % 2 == 0 else -0.04) * bristle
        pts_.append((hx + r * math.cos(a), hy + r * math.sin(a) * 1.02))
    cv.blob(pts_, MANE, INK, 4.5, tension=0.55 - 0.45 * bristle)
    inner = [(hx + 0.8 * (x - hx), hy + 0.8 * (y - hy)) for x, y in pts_]
    cv.blob(inner, (204, 104, 40), tension=0.6 - 0.4 * bristle)
    # oreilles, tête
    cv.poly([(hx - 22, hy - 18), (hx - 18, hy - 44), (hx - 4, hy - 26)], ORANGE, INK, 4)
    cv.poly([(hx + 6, hy - 27), (hx + 22, hy - 44), (hx + 24, hy - 16)], ORANGE, INK, 4)
    cv.poly([(hx - 18, hy - 22), (hx - 16, hy - 36), (hx - 9, hy - 26)], (240, 160, 150))
    cv.ellipse(hx, hy, 31, 29, ORANGE, INK, 4.5)
    cv.ellipse(hx + 10, hy + 12, 17, 11, CREAM)                                         # museau
    # yeux (grands) + clignement
    for ex in (hx - 4, hx + 18):
        rx, ry = 9.5 * eyes, 11 * eyes * (1 - blink)
        if ry < 1.5:
            cv.line(ex - rx, hy - 6, ex + rx, hy - 6, INK, 3.5)
            continue
        cv.ellipse(ex, hy - 6, rx, ry, (255, 255, 255), INK, 3)
        pr = 5.6 / (eyes ** 0.6)
        look = p.get("look", 2.0)
        cv.ellipse(ex + look, hy - 5, pr, min(pr * 1.15, ry), (30, 22, 18))
        cv.ellipse(ex + look - 2, hy - 8, 1.8, 1.8, (255, 255, 255))
    cv.poly([(hx + 21, hy + 4), (hx + 29, hy + 4), (hx + 25, hy + 9)], (232, 110, 120), INK, 2)   # nez
    # bouche
    mx, my = hx + 23, hy + 14
    if mouth == "roar":
        o = p.get("open", 1.0)
        cv.ellipse(mx - 2, my + 6 * o, 10 + 3 * o, 4 + 11 * o, (110, 22, 30), INK, 3.5)
        cv.ellipse(mx - 2, my + 12 * o, 6, 3 + 3 * o, (236, 110, 120))
        cv.poly([(mx - 9, my), (mx - 6, my + 5), (mx - 3, my)], (255, 255, 255))
        cv.poly([(mx + 1, my), (mx + 4, my + 5), (mx + 7, my)], (255, 255, 255))
    elif mouth == "meow":
        cv.ellipse(mx - 1, my + 4, 4.5, 6, (110, 22, 30), INK, 2.5)
    elif mouth == "shock":
        cv.ellipse(mx - 1, my + 5, 5, 8, (110, 22, 30), INK, 2.5)
    else:
        cv.arc(mx - 5, my, 4, 4, 0, 160, INK, 2.5); cv.arc(mx + 2, my, 4, 4, 20, 160, INK, 2.5)
    for dy in (-2, 3):                                                                   # moustaches
        cv.line(mx + 6, my + dy, mx + 26, my + dy * 2 - 2, INK, 1.8)
        cv.line(mx - 14, my + dy, mx - 30, my + dy * 2 - 2, INK, 1.8)
    cv.pop(st)

def draw_mouse(cv, p):
    walk, puff, front = p.get("walk", 0.0), p.get("puff", 0.0), p.get("front", False)
    grey, grey_d, pink = (158, 158, 170), (126, 126, 140), (240, 170, 175)
    st = cv.push(); s = 1 + 0.3 * puff; cv.zoom(s)
    tail = [(-20, -12), (-34, -6 + 4 * math.sin(walk)), (-46, -16), (-54, -10)]
    cv.curve(tail, INK, 5); cv.curve(tail, pink, 2.5)
    for x, ph in ((-10, 0), (10, math.pi)):
        sw = math.sin(walk + ph) * 4
        cv.line(x, -8, x + sw, -1, INK, 6); cv.line(x, -8, x + sw, -1, grey_d, 3)
    cv.ellipse(0, -17, 23, 15 * (1 + 0.15 * puff), grey, INK, 3.5)
    cv.ellipse(6, -13, 10, 8, (205, 205, 214))
    if front:
        hx, hy = 2, -30
        for ex in (-12, 12): cv.ellipse(hx + ex, hy - 13, 10, 10, grey, INK, 3); cv.ellipse(hx + ex, hy - 13, 6, 6, pink)
        cv.ellipse(hx, hy, 14, 12, grey, INK, 3.5)
        for ex in (-5, 5): cv.ellipse(hx + ex, hy - 2, 2.6, 3, (25, 20, 20)); cv.ellipse(hx + ex - 0.8, hy - 3, 0.9, 0.9, (255, 255, 255))
        cv.ellipse(hx, hy + 4, 2.6, 2.2, pink, INK, 1.5)
        cv.line(hx - 4, hy + 8, hx + 4, hy + 8, INK, 1.8)
    else:
        hx, hy = 22, -25
        cv.ellipse(hx - 6, hy - 13, 10, 10, grey, INK, 3); cv.ellipse(hx - 6, hy - 13, 6, 6, pink)
        cv.ellipse(hx, hy, 13, 11, grey, INK, 3.5)
        cv.ellipse(hx + 4, hy - 13, 9, 9, grey, INK, 3); cv.ellipse(hx + 4, hy - 13, 5, 5, pink)
        cv.ellipse(hx + 5, hy - 2, 2.4, 2.8, (25, 20, 20)); cv.ellipse(hx + 4.3, hy - 3, 0.8, 0.8, (255, 255, 255))
        cv.ellipse(hx + 13, hy + 1, 2.4, 2.2, pink, INK, 1.5)
        cv.line(hx + 12, hy + 2, hx + 24, hy - 1, INK, 1.2); cv.line(hx + 12, hy + 3, hx + 24, hy + 5, INK, 1.2)
    cv.pop(st)

def sparkle(cv, x, y, r, rot, a):
    pts_ = []
    for i in range(8):
        ang = rot + i * math.pi / 4; rr = r if i % 2 == 0 else r * 0.32
        pts_.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
    cv.poly(pts_, (255, 236, 120), (255, 255, 255), 1.5, a=a)

def bubble(cv, x, y, text, k, size=26, lines=1):
    if k <= 0: return
    st = cv.push(); cv.move(x, y); cv.zoom(k)
    longest = max(len(s) for s in text.split("\n"))
    wd = max(90, min(300, 0.56 * size * longest + 40)); ht = size * 1.35 * lines + 26
    cv.poly([(-14, ht / 2 - 4), (6, ht / 2 - 4), (-22, ht / 2 + 22)], (255, 255, 255), INK, 4)
    cv.rounded(-wd / 2, -ht / 2, wd, ht, 22, (255, 255, 255), INK, 4)
    cv.poly([(-13, ht / 2 - 6), (5, ht / 2 - 6), (-20, ht / 2 + 18)], (255, 255, 255))
    cv.text(text, 0, 2, size, INK, None, box=(wd, ht))
    cv.pop(st)

# ----------------------------------------------------------------------------------------------------------------------
# Décor (dépasse du cadre : aucun bord noir quand la caméra tremble)
MIRROR = (340, 250, 500, 610); GLASS = (356, 266, 484, 594)
def draw_room(cv):
    cv.rect(-120, -120, 780, 760, (238, 224, 196))
    for row, y in enumerate(range(-100, 600, 64)):
        for x in range(-120 + (row % 2) * 32, 660, 64):
            cv.poly([(x - 9, y + 6), (x - 9, y - 2), (x - 4, y + 2), (x, y - 7), (x + 4, y + 2), (x + 9, y - 2), (x + 9, y + 6)],
                    (224, 204, 166))
    cv.rect(-120, 560, 780, 80, (216, 192, 150)); cv.rect(-120, 556, 780, 8, (190, 160, 116))
    cv.rect(-120, 640, 780, 520, (196, 138, 84))
    for y in range(660, 1160, 38):
        cv.line(-120, y, 660, y, (170, 114, 64), 2.5)
        for x in range(-120 + ((y // 38) % 3) * 70, 660, 210):
            cv.line(x, y, x, y + 38, (170, 114, 64), 2)
    cv.rect(-120, 632, 780, 12, (150, 98, 56))
    cv.ellipse(235, 805, 240, 72, (176, 34, 40), INK, 4)
    cv.ellipse(235, 805, 215, 58, (198, 52, 52)); cv.ellipse(235, 805, 205, 52, (186, 40, 46))
    for i in range(14):
        a = 2 * math.pi * i / 14
        cv.ellipse(235 + 210 * math.cos(a), 805 + 62 * math.sin(a), 4, 3, (236, 196, 90))

def draw_mirror_frame(cv):
    x0, y0, x1, y1 = MIRROR; g0, g1 = GLASS[:2], GLASS[2:]
    gold, gold_d = (220, 172, 62), (176, 126, 34)
    # cadre : 4 montants (le verre et les reflets sont dessinés avant, découpés)
    for (a, b, cc, d) in ((x0, y0, x1 - x0, g0[1] - y0), (x0, g1[1], x1 - x0, y1 - g1[1]),
                          (x0, y0, g0[0] - x0, y1 - y0), (g1[0], y0, x1 - g1[0], y1 - y0)):
        cv.rect(a, b, cc, d, gold)
    cv.rounded(x0, y0, x1 - x0, y1 - y0, 10, gold, INK, 5, a=0)
    G_["dpath"](cv.g, cv.stroke(INK, 5), cv.path)
    cv.rounded(g0[0], g0[1], g1[0] - g0[0], g1[1] - g0[1], 6, gold, gold_d, 4, a=0)
    G_["dpath"](cv.g, cv.stroke(gold_d, 4), cv.path)
    cx = (x0 + x1) / 2
    cv.poly([(cx - 34, y0 + 6), (cx - 38, y0 - 30), (cx - 17, y0 - 14), (cx, y0 - 44), (cx + 17, y0 - 14),
             (cx + 38, y0 - 30), (cx + 34, y0 + 6)], gold, INK, 4.5)
    for dx, dy in ((-38, -30), (0, -44), (38, -30)): cv.ellipse(cx + dx, y0 + dy, 5, 5, (200, 40, 50), INK, 2.5)

# ----------------------------------------------------------------------------------------------------------------------
# Scénario « Le Roi du Miroir » : état de chaque élément à l'instant t
CAT_STOP = 200
def cat_state(t):
    s = dict(x=CAT_STOP, dir=1.0, bounce=0.0, walk=0.0, tail=t * 5, mane=1.0, puff=0.0, bristle=0.0, eyes=1.0,
             blink=0.0, mouth="closed", jump=0.0, look=2.0, visible=True)
    if t < 1.6:                                          # entrée en marchant
        k = t / 1.6
        s["x"] = lerp(-90, CAT_STOP, 1 - (1 - k) ** 1.6)
        s["walk"] = t * 2 * math.pi * 2.2; s["bounce"] = abs(math.sin(s["walk"])) * 6 * (1 - smooth(seg(t, 1.35, 1.6)))
    elif t < 4.2:                                        # le miroir : gonfle la crinière, bombe le torse
        g = smooth(seg(t, 1.9, 2.8))
        s["mane"] = 1 + 0.38 * g; s["puff"] = g; s["look"] = 3.0
        s["blink"] = max(0.0, 1 - abs(t - 2.2) / 0.08)
        s["bounce"] = 3 * math.sin(t * 6) * g
    elif t < 6.3:                                        # rugissement raté
        s["mane"] = 1.38 - 0.1 * smooth(seg(t, 5.0, 5.4)); s["puff"] = 1 - 0.6 * smooth(seg(t, 5.0, 5.6))
        if 4.3 <= t < 5.05:
            s["mouth"] = "roar"; s["open"] = smooth(seg(t, 4.3, 4.45)); s["bristle"] = smooth(seg(t, 4.3, 4.5))
        elif 5.15 <= t < 5.65:
            s["mouth"] = "meow"; s["bristle"] = 0.0
        else:
            s["bristle"] = max(0.0, 1 - seg(t, 5.05, 5.15))
    elif t < 8.7:
        s["mane"] = 1.28; s["puff"] = 0.4
        if t >= 7.6:                                     # voit la souris : yeux exorbités, bond
            s["eyes"] = 1.55; s["bristle"] = 1.0; s["mouth"] = "shock"; s["look"] = 4.5
            u = seg(t, 7.6, 8.35); s["jump"] = 120 * 4 * u * (1 - u)
        elif t >= 7.15:
            s["look"] = 4.5; s["eyes"] = 1.0 + 0.3 * smooth(seg(t, 7.15, 7.6))
    else:                                                # demi-tour et fuite à gauche
        flip = smooth(seg(t, 8.7, 8.85)); s["dir"] = 1 - 2 * flip
        s["eyes"] = 1.45; s["bristle"] = 0.8; s["mouth"] = "shock"; s["mane"] = 1.28
        run_ = seg(t, 8.85, 10.0)
        s["x"] = CAT_STOP - 420 * run_ ** 1.3
        s["walk"] = t * 2 * math.pi * 5.5; s["bounce"] = abs(math.sin(s["walk"])) * 10
        s["visible"] = s["x"] > -160
    return s

MOUSE_STOP = 318
def mouse_state(t):
    s = dict(x=640, dir=-1.0, walk=0.0, puff=0.0, front=False, visible=t >= 6.3)
    if t < 6.3: return s
    if t < 7.0:
        k = seg(t, 6.3, 7.0); s["x"] = lerp(600, MOUSE_STOP, 1 - (1 - k) ** 2); s["walk"] = t * 2 * math.pi * 6
    else:
        s["x"] = MOUSE_STOP
    if 9.4 <= t < 10.4: s["front"] = True               # regarde la caméra
    if t >= 10.4:
        s["dir"] = 1.0                                   # se tourne vers le miroir
        s["puff"] = smooth(seg(t, 10.6, 11.4))
    return s

def camera(t):
    cx, cy, z = 270.0, 480.0, 1.0
    g = smooth(seg(t, 1.6, 2.8)) * (1 - smooth(seg(t, 4.0, 4.5)))
    cx, cy, z = lerp(cx, 262, g), lerp(cy, 560, g), lerp(1.0, 1.10, g)
    amp = 0.0
    if 4.3 <= t < 5.1: amp = 7 * (1 - seg(t, 4.3, 5.1)) + 2
    if 7.6 <= t < 8.1: amp = 9 * (1 - seg(t, 7.6, 8.1))
    sx = amp * (math.sin(t * 91) + 0.5 * math.sin(t * 57)); sy = amp * (math.cos(t * 83) + 0.5 * math.sin(t * 41))
    return cx + sx, cy + sy, z

def sparkles(t, start, end, cx, cy, spread, seed):
    rnd = random.Random(seed); out = []
    for i in range(14):
        born = rnd.uniform(start, end - 0.4); life = rnd.uniform(0.35, 0.6)
        x, y = cx + rnd.uniform(-spread, spread), cy + rnd.uniform(-spread, spread * 0.7)
        if born <= t < born + life:
            k = (t - born) / life; out.append((x, y - 10 * k, 7 + 9 * math.sin(k * math.pi), t * 3 + i, 255 * math.sin(k * math.pi)))
    return out

def sparkle_times():
    """Instants d'apparition des étincelles (pour les scintillements sonores) : mêmes tirages que sparkles()."""
    times = []
    for start, end, seed in ((2.4, 4.0, 11), (10.8, 12.7, 23)):
        rnd = random.Random(seed)
        for _ in range(14):
            born = rnd.uniform(start, end - 0.4); rnd.uniform(0.35, 0.6); rnd.uniform(0, 1); rnd.uniform(0, 1)
            times.append(born)
    return sorted(times)

def draw_cat_at(cv, s, ground, scale=1.0):
    st = cv.push(); cv.move(s["x"], ground - s.get("jump", 0.0)); cv.zoom(s["dir"] * scale, scale); draw_cat(cv, s); cv.pop(st)

def draw_mouse_at(cv, s, ground, scale=1.0):
    st = cv.push(); cv.move(s["x"], ground); cv.zoom(s["dir"] * scale, scale); draw_mouse(cv, s); cv.pop(st)

def frame(cv, t):
    W, H = cv.W, cv.H
    G_["resetw"](cv.g); G_["resetclip"](cv.g); G_["clear"](cv.g, argb(238, 224, 196))
    cx, cy, z = camera(t)
    cv.move(W / 2, H / 2); cv.zoom(W / LW * z); cv.move(-cx, -cy)
    draw_room(cv)
    cat, mouse = cat_state(t), mouse_state(t)
    # verre du miroir + REFLETS (inversés, plus petits, teintés bleu, découpés au cadre)
    gx0, gy0, gx1, gy1 = GLASS
    cv.rect(gx0, gy0, gx1 - gx0, gy1 - gy0, (196, 220, 234))
    st = cv.push(); cv.clip(gx0, gy0, gx1 - gx0, gy1 - gy0)
    cv.tint = (0.55, (105, 145, 236))
    cv.rect(gx0, 520, gx1 - gx0, 80, (180, 140, 100))                         # parquet vu dans le miroir
    if cat["visible"]:
        r = dict(cat); r["x"] = 420 + (cat["x"] - CAT_STOP) * 0.62; r["dir"] = -cat["dir"]; r["jump"] = cat["jump"] * 0.62
        draw_cat_at(cv, r, 578, 0.62)
    if mouse["visible"]:
        r = dict(mouse); r["x"] = 430 + (mouse["x"] - MOUSE_STOP) * 0.62; r["dir"] = -mouse["dir"]
        draw_mouse_at(cv, r, 578, 0.62)
    cv.tint = None; cv.pop(st)
    for i in range(3):                                                         # reflets lumineux du verre
        cv.line(gx0 + 18 + i * 14, gy0 + 40 + i * 6, gx0 + 70 + i * 14, gy0 - 8 + i * 6 + 150, (255, 255, 255), 3, a=70)
    draw_mirror_frame(cv)
    # poussière de la fuite
    if 8.8 <= t < 10.6:
        for i in range(24):
            born = 8.85 + i * 0.05; age = t - born
            if 0 <= age < 0.6:
                x = CAT_STOP - 420 * seg(born, 8.85, 10.0) ** 1.3 + 30
                cv.ellipse(x + age * 40, 790 - age * 30 - (i % 3) * 8, 10 + age * 40, 8 + age * 30, (214, 198, 176), a=200 * (1 - age / 0.6))
    if mouse["visible"]: draw_mouse_at(cv, mouse, 812)
    if cat["visible"]:
        cv.ellipse(cat["x"] + 4, 808, 54 - cat["jump"] * 0.15, 9, (120, 30, 30), a=110)   # ombre
        draw_cat_at(cv, cat, 806)
    for x, y, r, rot, a in sparkles(t, 2.4, 4.0, 240, 660, 90, 11) + sparkles(t, 10.8, 12.7, MOUSE_STOP, 760, 55, 23):
        sparkle(cv, x, y, r, rot, a)
    # bulles
    bx = clamp(cat["x"] + 30, 110, 430)
    if 2.5 <= t < 4.2: bubble(cv, bx + 20, 580, "Je suis le ROI !", pop_in(t, 2.5))
    if 4.4 <= t < 6.3: bubble(cv, bx + 30, 575, "GRRR... miaou ?", pop_in(t, 4.4))
    if 7.15 <= t < 7.6: bubble(cv, MOUSE_STOP + 40, 715, "Couic !", pop_in(t, 7.15), size=24)
    if 7.6 <= t < 8.7: bubble(cv, bx, 520 - cat["jump"], "!!!", pop_in(t, 7.6), size=34)
    if 9.4 <= t < 10.4: bubble(cv, MOUSE_STOP + 30, 715, "...", pop_in(t, 9.4), size=30)
    if 10.6 <= t < 12.9:
        bubble(cv, 300, 690, "Le vrai roi,\nc'est moi.", pop_in(t, 10.6), size=26, lines=2)
    # cartons (titre et final), non soumis à la caméra
    G_["resetw"](cv.g); cv.zoom(W / LW)
    if t < 1.6:
        a = 255 * (1 - smooth(seg(t, 1.3, 1.6))); dy = -60 * (1 - smooth(seg(t, 0.0, 0.35)))
        cv.rounded(40, 90 + dy, 460, 180, 30, (255, 244, 220), INK, 5, a=a)
        cv.text("Le Roi du Miroir", 270, 150 + dy, 46, (214, 96, 36), INK, 6, a=a)
        cv.text("un chat qui se prend pour un lion", 270, 220 + dy, 21, INK, None, a=a)
    if t >= 12.9:
        a = 240 * smooth(seg(t, 12.9, 13.2))
        cv.rect(0, 0, LW, LH, (120, 46, 30), a=a)
        k = smooth(seg(t, 13.0, 13.35)); a2 = 255 * k
        cv.text("Le Roi...", 270, 400, 54, (255, 226, 140), INK, 6, a=a2)
        cv.text("de la fuite", 270, 470, 46, (255, 226, 140), INK, 6, a=a2)
        cv.text("ViralAgent ECO - démo", 270, 600, 24, (255, 244, 220), None, a=a2)

# ----------------------------------------------------------------------------------------------------------------------
# SON (100 % synthétisé)
PENTA = [392.00, 440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
def synth_audio():
    n = RATE * SECONDS; out = array.array("f", bytes(4 * n)); rnd = random.Random(7)
    def add(start, dur, fn, vol):
        i0 = max(0, int(start * RATE)); i1 = min(n, int((start + dur) * RATE))
        for i in range(i0, i1):
            out[i] += vol * fn((i - i0) / RATE)
    def pluck(f, decay=6.0):
        return lambda x: min(1.0, x / 0.004) * math.exp(-x * decay) * (math.sin(2 * math.pi * f * x)
                         + 0.45 * math.sin(4 * math.pi * f * x) + 0.18 * math.sin(6 * math.pi * f * x))
    # mélodie pincée (pentatonique) 0–8,4 s, puis variante rapide pendant la fuite
    phrase = [2, 4, 5, 4, 2, 3, 4, 2, 5, 6, 5, 4, 3, 2, 3, 4, 2, 4, 5, 7, 6, 5, 4, 2, 3, 4, 3, 2]
    for k, note in enumerate(phrase):
        t0 = k * 0.3
        if t0 < 8.4: add(t0, 0.55, pluck(PENTA[note]), 0.11)
    for k in range(0, 7):
        add(k * 1.2, 1.1, pluck(PENTA[0] / 2, 2.5), 0.10)                               # basse douce
    fast = [4, 5, 6, 7, 6, 5, 6, 7, 5, 6, 7, 6]
    for k in range(13):
        t0 = 8.7 + k * 0.115
        if t0 < 10.2: add(t0, 0.25, pluck(PENTA[fast[k % len(fast)]], 11), 0.10)
    # pas pendant la marche (contact des pattes)
    for k in range(7): add(0.11 + k * 0.227, 0.07, lambda x: math.exp(-x * 60) * math.sin(2 * math.pi * (140 - 500 * x) * x), 0.32)
    # montée sonore (crinière qui gonfle)
    add(1.9, 0.9, lambda x: (x / 0.9) ** 2 * math.sin(2 * math.pi * (180 * x + 260 * x * x)) * (1 - max(0, x - 0.8) / 0.1), 0.22)
    # scintillements (étincelles)
    for born in sparkle_times():
        f = 2400 + 1400 * ((born * 7.3) % 1)
        add(born, 0.18, lambda x, f=f: math.exp(-x * 22) * math.sin(2 * math.pi * f * x), 0.09)
    # GRRR (bruit grave modulé)
    state = [0.0]
    def grrr(x):
        state[0] += 0.08 * (rnd.uniform(-1, 1) - state[0])
        env = min(1.0, x / 0.05) * (1 - max(0.0, x - 0.55) / 0.15)
        return env * (0.9 * state[0] * 6 * (0.6 + 0.4 * math.sin(2 * math.pi * 28 * x)) + 0.35 * math.sin(2 * math.pi * 72 * x))
    add(4.32, 0.70, grrr, 0.55)
    # « miaou » aigu : glissando + vibrato, pic de l'enveloppe à 5,20 s
    def meow(x):
        f = 640 + 340 * math.sin(math.pi * min(1.0, x / 0.42)) + 18 * math.sin(2 * math.pi * 7 * x)
        env = min(1.0, x / 0.03) * math.exp(-max(0.0, x - 0.03) * 4.5)
        return env * (math.sin(2 * math.pi * f * x) + 0.3 * math.sin(4 * math.pi * f * x))
    add(EVENTS["miaou"] - 0.03, 0.45, meow, 0.42)
    # trottinement de la souris, « couic » (glissando très aigu) à 7,20 s
    for k in range(9): add(6.32 + k * 0.075, 0.025, lambda x: math.exp(-x * 160) * math.sin(2 * math.pi * 1900 * x), 0.14)
    add(EVENTS["couic"] - 0.01, 0.13, lambda x: min(1.0, x / 0.01) * math.exp(-max(0.0, x - 0.01) * 18)
        * math.sin(2 * math.pi * (2600 * x + 5000 * x * x)), 0.40)
    # « boing » descendant au bond (7,60 s)
    add(EVENTS["boing"] - 0.01, 0.55, lambda x: min(1.0, x / 0.01) * math.exp(-max(0.0, x - 0.01) * 4)
        * math.sin(2 * math.pi * (620 * x - 420 * x * x) * (1 + 0.05 * math.sin(2 * math.pi * 13 * x))), 0.46)
    # whoosh + pas rapides pendant la fuite
    wstate = [0.0]
    def whoosh(x):
        wstate[0] += (0.05 + 0.3 * x) * (rnd.uniform(-1, 1) - wstate[0])
        return wstate[0] * 3 * math.sin(math.pi * min(1.0, x / 0.6))
    add(8.75, 0.6, whoosh, 0.30)
    for k in range(12): add(8.85 + k * 0.09, 0.04, lambda x: math.exp(-x * 90) * math.sin(2 * math.pi * (170 - 900 * x) * x), 0.22)
    # petit accord final
    for f in (523.25, 659.25, 783.99, 1046.50):
        add(12.95, 1.05, lambda x, f=f: min(1.0, x / 0.01) * math.exp(-x * 2.6) * math.sin(2 * math.pi * f * x) * (1 - max(0, x - 0.95) / 0.1), 0.10)
    peak = max(abs(v) for v in out) or 1.0
    gain = 0.85 / peak
    pcm = array.array("h", (int(max(-32767, min(32767, v * gain * 32767))) for v in out))
    return pcm, gain, peak

# ----------------------------------------------------------------------------------------------------------------------
def thumbnail(buf, W, H, stride=None):
    """Empreinte réduite : moyenne BGR de 4 pixels au centre de chaque case d'une grille 12x21 (contrôle de relecture)."""
    stride = stride or W * 4; gx, gy = GRID; out = bytearray()
    mv = memoryview(buf).cast("B") if not isinstance(buf, (bytes, bytearray)) else memoryview(buf)
    for j in range(gy):
        y = int((j + 0.5) * H / gy)
        for i in range(gx):
            x = int((i + 0.5) * W / gx); acc = [0, 0, 0]
            for dy in (0, 1):
                base = (y + dy) * stride + x * 4
                for dx in (0, 4):
                    for ch in range(3): acc[ch] += mv[base + dx + ch]
            out += bytes(v // 4 for v in acc)
    return bytes(out)

def peak_memory():
    class PMC(c.Structure):
        _fields_ = [("cb", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t), ("ws", c.c_size_t)] + \
                   [(f"x{i}", c.c_size_t) for i in range(6)]
    k32 = c.WinDLL("kernel32"); ps = c.WinDLL("psapi"); k32.GetCurrentProcess.restype = w.HANDLE
    m = PMC(); m.cb = c.sizeof(PMC); ps.GetProcessMemoryInfo(w.HANDLE(k32.GetCurrentProcess()), c.byref(m), m.cb)
    return m.peak, m.ws

def render(output, W, H, frames=FRAMES, log=print):
    t_start = time.monotonic()
    pcm, gain, peak = synth_audio()
    t_audio = time.monotonic() - t_start
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name("rendu-en-cours-" + uuid.uuid4().hex[:8] + ".mp4")
    thumbs = []; minfree = None
    with runtime(), ExitStack() as stack:
        token = c.c_size_t(); G_["startup"](c.byref(token), c.byref(Startup(1, None, False, False)), None)
        stack.callback(gd.GdiplusShutdown, token)
        cv = Canvas(W, H, stack)
        vout, vin = video_types(W, H); stack.callback(rel, vout); stack.callback(rel, vin)
        aout, ain = audio_types(); stack.callback(rel, aout); stack.callback(rel, ain)
        writer = P(); check(rw.MFCreateSinkWriterFromURL(c.c_wchar_p(str(tmp)), None, None, c.byref(writer)))
        stack.callback(rel, writer)
        vs, as_ = U(), U()
        run(writer, 3, [P, c.POINTER(U)], [vout, c.byref(vs)]); run(writer, 4, [U, P, P], [vs, vin, None])
        run(writer, 3, [P, c.POINTER(U)], [aout, c.byref(as_)]); run(writer, 4, [U, P, P], [as_, ain, None])
        check(call(writer, 5))
        pcm_addr = pcm.buffer_info()[0]
        for i in range(frames):
            t = i / FPS
            frame(cv, t)
            start = round(i * 10_000_000 / FPS); dur = round((i + 1) * 10_000_000 / FPS) - start
            write_sample(writer, vs.value, c.addressof(cv.buffer), W * H * 4, start, dur)
            write_sample(writer, as_.value, pcm_addr + i * PER_FRAME * 2, PER_FRAME * 2, start, dur)
            thumbs.append(thumbnail(cv.buffer, W, H).hex())
            if i % 30 == 0:
                free = free_ram(); minfree = free if minfree is None else min(minfree, free)
                log(f"  image {i:3d}/{frames}  t={t:5.2f} s  RAM libre {free} Mio  ({time.monotonic() - t_start:5.1f} s)")
        check(call(writer, 11))                                                     # Finalize
    os.replace(tmp, output)
    elapsed = time.monotonic() - t_start; peak_ws, ws = peak_memory()
    return dict(fichier=str(output), largeur=W, hauteur=H, images=frames, fps=FPS, duree_s=frames / FPS,
                audio=dict(frequence=RATE, canaux=1, aac_octets_par_s=16000, gain_normalisation=round(gain, 4),
                           pic_avant_normalisation=round(peak, 4), synthese_s=round(t_audio, 1)),
                temps_rendu_s=round(elapsed, 1), ram_max_processus_mio=round(peak_ws / 2**20, 1),
                ram_libre_min_systeme_mio=minfree, police=cv.font_name, empreintes=thumbs)

def free_ram():
    class MS(c.Structure):
        _fields_ = [("len", w.DWORD), ("load", w.DWORD), ("total", c.c_uint64), ("avail", c.c_uint64)] + \
                   [(f"x{i}", c.c_uint64) for i in range(5)]
    m = MS(); m.len = c.sizeof(MS); c.WinDLL("kernel32").GlobalMemoryStatusEx(c.byref(m))
    return int(m.avail / 2**20)

def main():
    ap = argparse.ArgumentParser(description="Atelier : « Le Roi du Miroir » (14 s, H.264 + AAC)")
    ap.add_argument("--taille", default="1080x1920", choices=["1080x1920", "540x960"])
    ap.add_argument("--sortie", default=str(HERE / "sorties" / "chat-lion-miroir.mp4"))
    ap.add_argument("--images", type=int, default=FRAMES, help="pour un essai court (mesure RAM)")
    a = ap.parse_args()
    W, H = map(int, a.taille.split("x"))
    out = Path(a.sortie).resolve()
    if HERE not in out.parents:
        raise SystemExit("La sortie doit rester dans le dossier atelier.")
    print(f"Rendu {W}x{H}, {a.images} images, vers {out}")
    res = render(out, W, H, a.images)
    thumbs = res.pop("empreintes")
    if a.images == FRAMES:
        (out.with_suffix(".empreintes.json")).write_text(json.dumps(dict(grille=GRID, largeur=W, hauteur=H, images=thumbs)), encoding="utf-8")
    (out.with_suffix(".mesures.json")).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
