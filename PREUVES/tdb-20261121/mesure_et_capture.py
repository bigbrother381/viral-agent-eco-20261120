"""Mesure RAM de l'interface + capture du tableau de bord, en MODE SIMULÉ : centre factice (aucun moteur, aucun journal,
aucune ancre, aucun PIN, aucune vraie donnée ; données de DÉMONSTRATION écrites en dur). Seule écriture : la capture PNG
et le résultat texte dans ce dossier de preuves.
Usage : python -IBS -X utf8 mesure_et_capture.py"""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import struct
import sys
import threading
import time
import zlib

OUT = Path(__file__).resolve().parent
COPY = OUT.parents[1]
sys.path.insert(0, str(COPY))
import tableau_de_bord as TDB
import adaptive, windows_meter            # modules réellement chargés par l'application (mesure réaliste)

class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]
def memory():
    k32 = ctypes.WinDLL("kernel32"); psapi = ctypes.WinDLL("psapi")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
    if not psapi.GetProcessMemoryInfo(wintypes.HANDLE(k32.GetCurrentProcess()), ctypes.byref(pmc), pmc.cb):
        raise OSError("GetProcessMemoryInfo")
    return pmc.WorkingSetSize, pmc.PeakWorkingSetSize, pmc.PagefileUsage

class FakeCentre:
    """Centre factice : mêmes méthodes que tableau_de_bord.Centre, données de démonstration, aucun moteur."""
    def __init__(self):
        self.lock = threading.Lock(); self.messages = []; self.busy = True; self.cancel = threading.Event()
        self.t0 = time.monotonic()
        self.say("Information", "MODE SIMULÉ — données de démonstration, aucun moteur, aucune vraie donnée.")
        self.say("Avertissement", "Ressources : CPU 96 % >= 95 % (avant lancement). Action : fermez les applications "
                                  "lourdes puis réessayez dans 2 minutes.")
        self.say("Information", "Rendu simulé en cours (démonstration de la barre de progression).")
    def say(self, level, text):
        with self.lock: self.messages.append((level, text, time.strftime("%H:%M:%S")))
    def status(self):
        return dict(cpu=23.0, ram=3_100 * 2**20, busy=12.0, engine="RÉARMÉ", rendering=True,
                    security="DÉMONSTRATION — ancres B et C cohérentes, PIN configuré (données fictives)")
    def progress(self):
        frame = 270; elapsed = 612.0
        return dict(frame=frame, total=540, percent=50.0, elapsed=elapsed, remaining=elapsed)
    def history(self, limit=50):
        return [dict(tentative="demo0003", etat="running", raison="", duree=None, cause=""),
                dict(tentative="demo0002", etat="completed", raison="", duree=1240.0, cause=""),
                dict(tentative="demo0001", etat="failed", raison="ResourcePause", duree=95.0,
                     cause="ressources : RAM 290 Mio < 300 Mio (encodage)")]
    def load_library(self):
        return {"version": 1, "videos": {
            "demo" + "0" * 28: {"fichier": "DÉMO", "sha256": "", "statut": "approuvée", "date": "21/11/2026 10:00"},
            "demo" + "1" * 28: {"fichier": "DÉMO", "sha256": "", "statut": "à vérifier", "date": "21/11/2026 11:30"}}}
    def parameters(self): return []
    def start(self, ask_pin, on_done=None): return False
    def stop(self): pass
    def close(self, timeout=15): self.busy = False

def capture(hwnd, path):
    u32 = ctypes.WinDLL("user32"); g32 = ctypes.WinDLL("gdi32")
    u32.GetAncestor.restype = wintypes.HWND
    top = u32.GetAncestor(wintypes.HWND(hwnd), 2)
    r = wintypes.RECT(); u32.GetWindowRect(top, ctypes.byref(r)); w, h = r.right - r.left, r.bottom - r.top
    u32.GetWindowDC.restype = wintypes.HDC; g32.CreateCompatibleDC.restype = wintypes.HDC
    g32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    wdc = u32.GetWindowDC(top); mdc = g32.CreateCompatibleDC(wdc); bmp = g32.CreateCompatibleBitmap(wdc, w, h)
    g32.SelectObject(mdc, bmp)
    ok = u32.PrintWindow(top, mdc, 2)                                    # PW_RENDERFULLCONTENT
    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
    bih = BIH(); bih.biSize = ctypes.sizeof(BIH); bih.biWidth = w; bih.biHeight = -h; bih.biPlanes = 1; bih.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    lines = g32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    g32.DeleteObject(bmp); g32.DeleteDC(mdc); u32.ReleaseDC(top, wdc)
    raw = bytearray()
    data = buf.raw
    for y in range(h):
        raw.append(0); row = data[y * w * 4:(y + 1) * w * 4]
        for x in range(0, len(row), 4): raw += bytes((row[x + 2], row[x + 1], row[x]))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) \
          + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)
    return ok, lines, w, h

def main():
    import tkinter as tk
    base = memory()
    root = tk.Tk(); root.geometry("+40+40")
    d = TDB.Dashboard(root, FakeCentre())
    samples = []; end = time.monotonic() + 12                           # 12 s : 6 relevés d'état (toutes les 2 s)
    while time.monotonic() < end:
        root.update(); time.sleep(0.05)
        samples.append(memory()[0])
    root.lift(); root.update(); time.sleep(0.5); root.update()
    ok, lines, w, h = capture(root.winfo_id(), OUT / "capture-tableau-de-bord-simule.png")
    ws, peak, private = memory()
    d.closed = True; root.destroy()
    res = dict(ram_avant_interface_mio=round(base[0] / 2**20, 1), ram_interface_mio=round(ws / 2**20, 1),
               ram_interface_max_mio=round(max(samples) / 2**20, 1), pic_processus_mio=round(peak / 2**20, 1),
               prive_mio=round(private / 2**20, 1), objectif_mio=60, sous_objectif=max(samples) < 60 * 2**20,
               capture=dict(printwindow=bool(ok), lignes=lines, largeur=w, hauteur=h))
    (OUT / "mesure-ram-interface.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))

if __name__ == "__main__":
    main()
