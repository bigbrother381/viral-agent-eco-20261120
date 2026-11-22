"""A1.2c-2 — Validation de l'analyseur sur le VRAI journal Application, en LECTURE SEULE (OpenEventLogW / ReadEventLogW).
Aucune écriture, aucun effacement, aucun changement de paramètre, aucun armement. N'affiche QUE des nombres :
enregistrements lus, enregistrements analysés, entrées « ViralAgent » trouvées, durée, mémoire. Aucun contenu recopié.
Usage : python -IBS -X utf8 lecture_journal_reel.py <copie>"""
import ctypes, sys, time
from ctypes import wintypes as w
sys.path.insert(0, sys.argv[1])
import anchors, eventlog_anchor as EL

class PMC(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t),
                ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]
def mem():
    k = ctypes.WinDLL("kernel32"); p = ctypes.WinDLL("psapi")
    k.GetCurrentProcess.restype = w.HANDLE
    p.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(PMC), w.DWORD]
    m = PMC(); m.cb = ctypes.sizeof(PMC); p.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(m), m.cb)
    return m.WorkingSetSize, m.PeakWorkingSetSize

assert not anchors.real_anchors_armed()
parsed = [0]
orig = EL.parse_records
def counting(buf):
    r = orig(buf); parsed[0] += len(r); return r
EL.parse_records = counting
ws0, _ = mem(); t0 = time.perf_counter()
entries = EL.WindowsEventLog().read()
dt = time.perf_counter() - t0; ws1, peak = mem()
print("lecture reussie :", entries is not None)
print("enregistrements analyses :", parsed[0])
print("entrees ViralAgent trouvees :", None if entries is None else len(entries))
print(f"duree : {dt:.2f} s")
print(f"memoire du processus : {ws0 // 2**20} Mio avant, {ws1 // 2**20} Mio apres, pic {peak // 2**20} Mio")
print("arme apres lecture :", anchors.real_anchors_armed())
