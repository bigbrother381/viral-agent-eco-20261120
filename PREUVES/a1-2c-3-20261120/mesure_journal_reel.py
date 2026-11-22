"""A1.2c-3 — Mesure en LECTURE SEULE du vrai journal Application (OpenEventLogW, ReadEventLogW, GetOldestEventLogRecord,
GetNumberOfEventLogRecords). Aucune écriture, aucun effacement, aucun armement. N'affiche QUE des nombres, durées et
mémoire ; rien du contenu du journal. Usage : python -IBS -X utf8 mesure_journal_reel.py <copie> [secondes_d_attente]"""
import ctypes, sys, time
from ctypes import wintypes as w
sys.path.insert(0, sys.argv[1])
import anchors, eventlog_anchor as EL
wait = int(sys.argv[2]) if len(sys.argv) > 2 else 0

class PMC(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t)] + [(f"x{i}", ctypes.c_size_t) for i in range(6)]
def mem():
    k = ctypes.WinDLL("kernel32"); p = ctypes.WinDLL("psapi"); k.GetCurrentProcess.restype = w.HANDLE
    p.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(PMC), w.DWORD]
    m = PMC(); m.cb = ctypes.sizeof(PMC); p.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(m), m.cb)
    return m.WorkingSetSize // 2**20, m.PeakWorkingSetSize // 2**20

assert not anchors.real_anchors_armed()
log = EL.WindowsEventLog()
def timed(label):
    t0 = time.perf_counter(); r = log.read(); dt = (time.perf_counter() - t0) * 1000
    c = log._cache
    print(f"{label} : {dt:.1f} ms ; reussi={r is not None} ; entrees ViralAgent={None if r is None else len(r)} ; "
          f"enregistrements couverts={None if not c or c['newest'] is None else c['newest'] - c['oldest'] + 1} ; "
          f"stats={log.stats} ; memoire={mem()} Mio (courante, pic)")
    return dt
print("memoire initiale :", mem())
timed("lecture complete")
times = [timed(f"read sans changement {i}") for i in range(1, 6)]
print(f"read sans changement : max {max(times):.1f} ms ; objectif < 50 ms : {'ATTEINT' if max(times) < 50 else 'NON ATTEINT'}")
if wait:
    start = log._cache["newest"] if log._cache else None
    deadline = time.time() + wait
    while time.time() < deadline:
        time.sleep(5)
        dt = timed("read apres attente")
        if log._cache and start is not None and log._cache["newest"] > start:
            print(f"nouveaux evenements naturels : {log._cache['newest'] - start} ; lecture incrementale : {dt:.1f} ms")
            break
    else:
        print("aucun nouvel evenement naturel pendant l'attente")
print("arme :", anchors.real_anchors_armed())
