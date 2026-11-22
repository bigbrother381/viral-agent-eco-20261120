"""Windows job for the fixed synthetic encoder. No caller-supplied executable or shell."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
from pathlib import Path
import os
import subprocess
import sys
import time

kernel = c.WinDLL("kernel32", use_last_error=True)
PTR = c.c_void_p
SIZE = c.c_size_t
H = w.HANDLE
D = w.DWORD

def api(name, result, *params):
    f = getattr(kernel, name)
    f.restype, f.argtypes = result, list(params)
    return f

class Limits(c.Structure):
    _fields_ = [("process_time", c.c_int64), ("job_time", c.c_int64), ("flags", D),
                ("min_ws", SIZE), ("max_ws", SIZE), ("max_procs", D), ("affinity", SIZE),
                ("priority", D), ("sched_class", D)]

class Extended(c.Structure):
    _fields_ = [("basic", Limits), ("io_counts", c.c_uint64 * 6),
                ("process_memory", SIZE), ("job_memory", SIZE), ("peak_process", SIZE), ("peak_job", SIZE)]

class Accounting(c.Structure):
    _fields_ = [("times", c.c_int64 * 4), ("faults", D), ("total", D), ("active", D), ("terminated", D)]

class Startup(c.Structure):
    _fields_ = [("size", D), ("reserved", PTR), ("desktop", PTR), ("title", PTR),
                ("geometry", D * 7), ("flags", D), ("show", w.WORD), ("reserved_size", w.WORD),
                ("reserved_bytes", PTR), ("input", H), ("output", H), ("error", H)]

class ExtendedStartup(c.Structure):
    _fields_ = [("base", Startup), ("attributes", PTR)]

class ProcessInfo(c.Structure):
    _fields_ = [("process", H), ("thread", H), ("pid", D), ("tid", D)]

new_job = api("CreateJobObjectW", H, PTR, w.LPCWSTR)
set_job = api("SetInformationJobObject", w.BOOL, H, c.c_int, PTR, D)
get_job = api("QueryInformationJobObject", w.BOOL, H, c.c_int, PTR, D, PTR)
kill_job = api("TerminateJobObject", w.BOOL, H, w.UINT)
close = api("CloseHandle", w.BOOL, H)
init_attrs = api("InitializeProcThreadAttributeList", w.BOOL, PTR, D, D, c.POINTER(SIZE))
set_attr = api("UpdateProcThreadAttribute", w.BOOL, PTR, D, SIZE, PTR, SIZE, PTR, PTR)
clear_attrs = api("DeleteProcThreadAttributeList", None, PTR)
create = api("CreateProcessW", w.BOOL, w.LPCWSTR, w.LPWSTR, PTR, PTR, w.BOOL, D,
             PTR, w.LPCWSTR, PTR, c.POINTER(ProcessInfo))
exit_code = api("GetExitCodeProcess", w.BOOL, H, c.POINTER(D))
wait = api("WaitForSingleObject", D, H, D)
open_for_wait = api("OpenProcess", H, D, w.BOOL, D)

def ok(result):
    if not result:
        raise c.WinError(c.get_last_error())
    return result

class BusyActivity(Exception):
    pass

@contextmanager
def study_activity():
    # Every controller copy in this Windows session uses the same radar/encoder gate.
    create_mutex = api("CreateMutexW", H, PTR, w.BOOL, w.LPCWSTR)
    release_mutex = api("ReleaseMutex", w.BOOL, H)
    token = ok(create_mutex(None,False,r"Local\ViralAgent.LightStudy.Activity.v1"))
    owned = False
    try:
        status = wait(token,0)
        owned = status in (0,0x80)
        if status == 0x80:
            raise BusyActivity("abandoned slot requires review")
        if status == 258:
            raise BusyActivity("another Windows controller is active")
        if status != 0:
            raise c.WinError(c.get_last_error())
        yield
    finally:
        try:
            if owned:
                ok(release_mutex(token))
        finally:
            close(token)

# --- VA-014 : tickets de lancement (phase A1) -------------------------------------------------------------
# FixtureTree ne lance plus rien sans un ticket à usage unique, lié au dossier et au mode, valable peu de temps.
# Modes RÉELS (lancent encode-block-puzzle.py) : ticket « engine » délivré par le moteur pendant une admission.
# Ticket « test » : strictement limité aux modes fictifs. Protège contre les erreurs, pas contre un attaquant
# (tout code Python du même processus peut appeler engine_ticket).
import re as _re
import secrets as _secrets
import threading as _threading
REAL_MODES = frozenset({"h264-render-once", "h264-validate-output", "h264-check", "h264-stubborn-child"})
TICKET_TTL_SECONDS = 30.0
SINGLE_USE = True
_tickets = {}
_tickets_lock = _threading.Lock()
_now = time.monotonic

class LaunchTicket:
    __slots__ = ("id",)
    def __init__(self, ticket_id):
        self.id = ticket_id
    def __repr__(self):
        return "LaunchTicket(<masqué>)"

def _issue(folder, mode, scope, reference):
    tid = _secrets.token_hex(16)
    with _tickets_lock:
        _tickets[tid] = dict(folder=str(Path(folder).resolve()), mode=mode, scope=scope, ref=reference,
                             until=_now() + TICKET_TTL_SECONDS)
    return LaunchTicket(tid)

def engine_ticket(folder, mode, attempt):
    """Délivré par adaptive.Engine pendant une admission (tentative déjà enregistrée)."""
    if not isinstance(attempt, str) or not _re.fullmatch(r"[0-9a-f]{32}", attempt):
        raise ValueError("attempt identity required")
    return _issue(folder, mode, "engine", attempt)

def test_ticket(folder, mode):
    """Pour les tests : modes fictifs uniquement."""
    if mode in REAL_MODES:
        raise ValueError("test ticket refused for a real mode")
    return _issue(folder, mode, "test", "test")

def _rec_ok(r): return r is not None
TICKET_CHECKS = [
    ("issued", lambda r, folder, mode: _rec_ok(r)),
    ("folder", lambda r, folder, mode: _rec_ok(r) and r["folder"] == str(Path(folder).resolve())),
    ("mode",   lambda r, folder, mode: _rec_ok(r) and r["mode"] == mode),
    ("fresh",  lambda r, folder, mode: _rec_ok(r) and _now() < r["until"]),
    ("scope",  lambda r, folder, mode: _rec_ok(r) and (mode not in REAL_MODES or r["scope"] == "engine")),
]

def redeem(ticket, folder, mode):
    if not isinstance(ticket, LaunchTicket):
        raise PermissionError("launch ticket required")
    with _tickets_lock:
        rec = _tickets.pop(ticket.id, None) if SINGLE_USE else _tickets.get(ticket.id)
    for name, check in TICKET_CHECKS:
        if not check(rec, folder, mode):
            raise PermissionError("launch ticket refused: " + name)

class FixtureTree:
    def __init__(self, folder, mode, ticket=None):
        if mode not in ("cooperative", "unresponsive", "short", "fault-exit", "fault-incomplete", "fault-security", "h264-render-once", "h264-validate-output", "h264-check-decode-fixture", "h264-check", "h264-stubborn-child"):
            raise ValueError("Unknown fixture")
        redeem(ticket, folder, mode)   # VA-014 : avant toute création de job ou de processus
        self.folder = folder
        self.process = None
        self.job = ok(new_job(None, None))
        try:
            limits = Extended()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            ok(set_job(self.job, 9, c.byref(limits), c.sizeof(limits)))
            self._spawn(mode)
        except BaseException:
            self.close()
            raise

    def _spawn(self, mode):
        size = SIZE()
        init_attrs(None, 1, 0, c.byref(size))
        if not size.value:
            raise c.WinError(c.get_last_error())
        storage = c.create_string_buffer(size.value)
        ok(init_attrs(storage, 1, 0, c.byref(size)))
        try:
            job_list = (H * 1)(self.job)
            # JOB_LIST at creation: even a crash before CreateProcessW returns leaves no orphan.
            ok(set_attr(storage, 0, 0x2000D, job_list, c.sizeof(job_list), None, None))
            info, start = ProcessInfo(), ExtendedStartup()
            start.base.size = c.sizeof(start)
            start.attributes = c.cast(storage, PTR)
            name = "encode-block-puzzle.py" if mode.startswith("h264-") else "synthetic_worker.py"
            if mode=="h264-check-decode-fixture":
                name="fixture_decoder_worker.py"
            script = Path(__file__).resolve().with_name(name)
            argv = [sys.executable, "-IBS", str(script), str(self.folder), mode]
            command = c.create_unicode_buffer(subprocess.list2cmdline(argv))
            ok(create(sys.executable, command, None, None, False, 0x08080000, None,
                      str(self.folder), c.byref(start), c.byref(info)))
            self.process = info.process
            self.pid = info.pid
            close(info.thread)
        finally:
            clear_attrs(storage)

    def count(self):
        stats = Accounting()
        ok(get_job(self.job, 1, c.byref(stats), c.sizeof(stats), None))
        return stats.active

    def return_code(self):
        code = D()
        ok(exit_code(self.process, c.byref(code)))
        return code.value

    def successful(self):
        return self.return_code()==0

    def cancel(self):
        signal = self.folder / "stop.signal"
        if not signal.exists():
            signal.touch(exist_ok=False)
        until = time.monotonic() + 0.5
        while self.count() and time.monotonic() < until:
            time.sleep(0.02)
        forced = self.count() > 0
        if forced:
            ok(kill_job(self.job, 75))
        until = time.monotonic() + 5
        while self.count() and time.monotonic() < until:
            time.sleep(0.02)
        if self.count():
            raise RuntimeError("Worker exit unconfirmed")
        return "forced" if forced else "cooperative"

    def close(self):
        if self.job:
            close(self.job)
            self.job = None
        if self.process:
            close(self.process)
            self.process = None
