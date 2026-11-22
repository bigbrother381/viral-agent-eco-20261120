"""Read-only Windows telemetry. A stalled or failed collector yields an expired or absent sample."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import shutil
import threading
import time

from adaptive import Reading

k = c.WinDLL("kernel32",use_last_error=True)
pdh = c.WinDLL("pdh")
nt = c.WinDLL("ntdll")

class Memory(c.Structure):
    _fields_ = [("length",w.DWORD),("load",w.DWORD)]+[(n,c.c_uint64) for n in
               ("total","free","page","freepage","vm","freevm","ext")]

class Value(c.Structure):
    _fields_ = [("status",w.DWORD),("number",c.c_double)]

class Item(c.Structure):
    _fields_ = [("name",w.LPWSTR),("val",Value)]

class Process(c.Structure):
    _fields_ = [("size",w.DWORD),("use",w.DWORD),("pid",w.DWORD),("heap",c.c_size_t),
                ("module",w.DWORD),("threads",w.DWORD),("parent",w.DWORD),("priority",w.LONG),
                ("flags",w.DWORD),("name",w.WCHAR*260)]

class UnicodeString(c.Structure):
    _fields_ = [("length",w.USHORT),("maximum",w.USHORT),("buf",c.c_void_p)]

k.CreateToolhelp32Snapshot.restype = w.HANDLE
k.OpenProcess.restype = w.HANDLE
k.CloseHandle.argtypes = [w.HANDLE]
nt.NtQueryInformationProcess.argtypes = [w.HANDLE,w.ULONG,c.c_void_p,w.ULONG,c.POINTER(w.ULONG)]
pdh.PdhOpenQueryW.argtypes = [w.LPCWSTR,c.c_size_t,c.POINTER(w.HANDLE)]
pdh.PdhAddEnglishCounterW.argtypes = [w.HANDLE,w.LPCWSTR,c.c_size_t,c.POINTER(w.HANDLE)]

def process_command(pid):
    h = k.OpenProcess(0x1000,False,pid)
    if not h:
        raise RuntimeError("worker inspection unavailable")
    try:
        n = w.ULONG()
        nt.NtQueryInformationProcess(h,60,None,0,c.byref(n))
        if not 0<n.value<1_000_000:
            raise RuntimeError("unavailable worker identity")
        b = c.create_string_buffer(n.value)
        if nt.NtQueryInformationProcess(h,60,b,len(b),c.byref(n))<0:
            raise RuntimeError("unreadable worker identity")
        s = UnicodeString.from_buffer(b)
        if not s.buf or not c.addressof(b)<=s.buf<=c.addressof(b)+len(b)-s.length:
            raise RuntimeError("invalid worker identity")
        return c.wstring_at(s.buf,s.length//2).lower()
    finally:
        k.CloseHandle(h)

def other_encoders(owned_pid=None):
    h = k.CreateToolhelp32Snapshot(2,0)
    if h in (None,w.HANDLE(-1).value):
        raise c.WinError()
    rows = {}
    try:
        r = Process()
        r.size = c.sizeof(r)
        flag = k.Process32FirstW(w.HANDLE(h),c.byref(r))
        while flag:
            rows[r.pid] = (r.name.lower(),r.parent)
            flag = k.Process32NextW(w.HANDLE(h),c.byref(r))
    finally:
        k.CloseHandle(h)
    if not rows:
        raise RuntimeError("process snapshot unavailable")
    result = 0
    for pid,(name,parent) in rows.items():
        if pid==os.getpid() or (pid==owned_pid and parent==os.getpid()):
            continue
        if name in ("ffmpeg.exe","handbrakecli.exe","x264.exe","x265.exe"):
            result += 1
        elif name.startswith(("python","powershell","pwsh","py.exe")):
            cmd = process_command(pid)
            if ("encode-block-puzzle.py" in cmd and parent==os.getpid() and "witness" in cmd):
                continue
            if "encode-block-puzzle.py" in cmd or "render-block-puzzle.ps1" in cmd:
                result += 1
            elif "synthetic_worker.py" in cmd:
                # Our fixed fixture starts only a direct worker and its child.
                if parent!=os.getpid() and rows.get(parent,("",0))[1]!=os.getpid():
                    result += 1
    return result

def cpu_memory():
    idle,kern,user = w.FILETIME(),w.FILETIME(),w.FILETIME()
    if not k.GetSystemTimes(c.byref(idle),c.byref(kern),c.byref(user)):
        raise c.WinError()
    m = Memory()
    m.length = c.sizeof(m)
    if not k.GlobalMemoryStatusEx(c.byref(m)):
        raise c.WinError()
    return [(t.dwHighDateTime<<32)|t.dwLowDateTime for t in (idle,kern,user)],m.free

def disk_busy(counter):
    size,count = w.DWORD(),w.DWORD()
    pdh.PdhGetFormattedCounterArrayW(counter,0x200,c.byref(size),c.byref(count),None)
    if not 0<size.value<2_000_000:
        raise RuntimeError("disk counter unavailable")
    buf = c.create_string_buffer(size.value)
    if pdh.PdhGetFormattedCounterArrayW(counter,0x200,c.byref(size),c.byref(count),buf):
        raise RuntimeError("disk counter error")
    vals = [100-min(100,i.val.number) for i in c.cast(buf,c.POINTER(Item))[:count.value]
            if "C:" in i.name.upper().split() and i.val.status in (0,1) and 0<=i.val.number<=100.5]
    if not vals:
        raise RuntimeError("disk C counter missing")
    return max(vals)

CPU_WINDOW = 5   # A2e-3 : fenêtre stable (≈ 4 s à 0,8 s par mesure) pour le contrôle CPU avant lancement

def aggregate(batch, cpu_history):
    """Agrège un lot de mesures. RAM et espace libre : minimum ; autre encodeur et activité disque : maximum ; CPU :
    MINIMUM des CPU_WINDOW dernières mesures (une charge >= limite doit être SOUTENUE sur toute la fenêtre, un pic isolé
    ne suffit pas). Les mesures sont ajoutées à l'historique ; une mesure absente (None) rend le lot invalide."""
    if any(s is None for s in batch):
        cpu_history.clear()
        return None
    for s in batch:
        cpu_history.append(s.cpu)
    del cpu_history[:-CPU_WINDOW]
    newest=batch[-1]
    return Reading(newest.monotonic,min(s.ram for s in batch),min(cpu_history),
                   max(s.busy for s in batch),min(s.free for s in batch),
                   max(s.other_encoders for s in batch))

class WindowsMeter:
    def __init__(self):
        self.latest = None
        self.owned_pid = None
        self.condition = threading.Condition()
        self.revision = 0
        self.consumed = 0
        self.backlog = []
        self.cpu_history = []
        self.interval = 0.8
        self.end = threading.Event()
        self.rate_changed = threading.Event()
        self.thread = threading.Thread(target=self._collect,daemon=True)
        self.thread.start()

    def own(self,pid):
        self.owned_pid=pid

    def publish(self,value):
        with self.condition:
            self.latest=value
            self.revision+=1
            if len(self.backlog)>=32:
                self.backlog=[None]
            self.backlog.append(value)
            self.condition.notify_all()

    def read(self):
        with self.condition:
            self.consumed=self.revision
            batch=self.backlog
            self.backlog=[]
            if not batch:
                s=self.latest
                if s is None or not self.cpu_history:
                    return s
                return Reading(s.monotonic,s.ram,min(self.cpu_history),s.busy,s.free,s.other_encoders)
            return aggregate(batch,self.cpu_history)

    def wait_rest(self,stop,seconds):
        with self.condition:
            self.interval=seconds
            self.condition.wait_for(lambda: self.revision>self.consumed or stop.is_set() or self.end.is_set(),
                                    timeout=seconds+0.5)

    def active(self):
        with self.condition:
            if self.interval!=0.8:
                self.interval=0.8
                self.rate_changed.set()

    def close(self):
        self.end.set()
        self.rate_changed.set()
        with self.condition:
            self.condition.notify_all()
        self.thread.join(3)

    def _collect(self):
        while not self.end.is_set():
            self._session()
            if not self.end.is_set():
                self.publish(None)
                self.end.wait(5)

    def _session(self):
        q,ctr = w.HANDLE(),w.HANDLE()
        try:
            if pdh.PdhOpenQueryW(None,0,c.byref(q)) or pdh.PdhAddEnglishCounterW(q,r"\PhysicalDisk(*)\% Idle Time",0,c.byref(ctr)):
                return
            if pdh.PdhCollectQueryData(q):
                return
            prev,_ = cpu_memory()
            last = time.monotonic()
            while not self.end.is_set():
                interval=self.interval
                if self.rate_changed.wait(interval):
                    self.rate_changed.clear()
                    if self.end.is_set():break
                    if pdh.PdhCollectQueryData(q):raise RuntimeError("disk counters unavailable")
                    prev,_=cpu_memory()
                    last=time.monotonic()
                    continue
                stamp = time.monotonic()
                cur,ram = cpu_memory()
                a,b,d = [y-x for x,y in zip(prev,cur)]
                if pdh.PdhCollectQueryData(q) or not 0 < stamp-last <= interval+1.2:
                    raise RuntimeError("stale measurement window")
                self.publish(Reading(stamp,ram,100*(1-a/(b+d)),disk_busy(ctr),
                                      shutil.disk_usage("C:\\").free,other_encoders(self.owned_pid)))
                prev,last = cur,stamp
        except Exception:
            return
        finally:
            if q:
                pdh.PdhCloseQuery(q)
