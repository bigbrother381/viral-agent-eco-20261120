"""A1.2c-2 — Ancre C RÉELLE : Journal d'événements Windows (journal Application), ctypes pur, sans dépendance.

Décision D2 (Billel) : SANS SOURCE ENREGISTRÉE, sans création de source, sans élévation. Documentation Microsoft
(RegisterEventSourceW, mise à jour 01/07/2025) : une source introuvable est dirigée vers le journal Application ; les
événements sont écrits, sans description affichable (aucun fichier de messages).
Écriture : RegisterEventSourceW(None, "ViralAgent") → ReportEventW (INFORMATION, ID 4100, UNE chaîne
« VIRALAGENT-ANCHOR v1 » + JSON compact, < 31 839 caractères) → DeregisterEventSource.
Lecture : OpenEventLogW(None, "Application") / ReadEventLogW (séquentielle, du plus ancien au plus récent) par blocs
de 64 Kio ; analyse d'EVENTLOGRECORD ; filtre source « ViralAgent » + ID 4100 + préfixe ; entrées malformées ignorées ;
ordre par numéro d'enregistrement. Toute erreur : read() renvoie None ; append() lève AnchorUnavailable.

GARDE (décision Billel, option 1) : append() refuse d'écrire si l'armement n'est pas posé (anchors.real_anchors_armed()),
SANS charger ni appeler advapi32. Seuls configure_pin.main() et pipe_controller.main() (mode réel) arment.
A1.2c-2 : l'écriture réelle n'a JAMAIS été exécutée (décision D3, option B) ; un défaut apparaîtra comme
« C indisponible » (blocage, jamais contournement).
LIMITES : n'importe quel programme de la session peut écrire de fausses entrées « ViralAgent » ; inondation et rotation
à 20 Mio ; effacement par un programme élevé. DÉTECTION, pas PROTECTION.
"""
import ctypes
import hashlib
import json
import struct
import threading

import anchors

SOURCE = "ViralAgent"
EVENT_ID = 4100
PREFIX = "VIRALAGENT-ANCHOR v1 "
MAX_CHARS = 31839
EVENTLOG_INFORMATION_TYPE = 0x0004
EVENTLOG_SEQUENTIAL_READ = 0x0001
EVENTLOG_FORWARDS_READ = 0x0004
EVENTLOG_SEEK_READ = 0x0002
ERROR_EVENTLOG_FILE_CHANGED = 1503
ERROR_HANDLE_EOF = 38
ERROR_INSUFFICIENT_BUFFER = 122
BLOCK = 64 * 1024
MAX_BUFFER = 0x7FFFF
ELF_LOG_SIGNATURE = 0x654C664C
HEADER = struct.Struct("<IIIIIIHHHHIIIIII")      # EVENTLOGRECORD, 56 octets

class _RealApi:
    """advapi32 réel, types déclarés (HANDLE 64 bits). Les tests remplacent _load_api par un faux."""
    def __init__(self):
        from ctypes import wintypes as w
        dll = ctypes.WinDLL("advapi32", use_last_error=True)
        self.OpenEventLogW = dll.OpenEventLogW
        self.OpenEventLogW.argtypes, self.OpenEventLogW.restype = [w.LPCWSTR, w.LPCWSTR], w.HANDLE
        self.ReadEventLogW = dll.ReadEventLogW
        self.ReadEventLogW.argtypes = [w.HANDLE, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD,
                                       ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong)]
        self.ReadEventLogW.restype = w.BOOL
        self.CloseEventLog = dll.CloseEventLog
        self.CloseEventLog.argtypes, self.CloseEventLog.restype = [w.HANDLE], w.BOOL
        self.RegisterEventSourceW = dll.RegisterEventSourceW
        self.RegisterEventSourceW.argtypes, self.RegisterEventSourceW.restype = [w.LPCWSTR, w.LPCWSTR], w.HANDLE
        self.ReportEventW = dll.ReportEventW
        self.ReportEventW.argtypes = [w.HANDLE, w.WORD, w.WORD, w.DWORD, ctypes.c_void_p, w.WORD, w.DWORD,
                                      ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_void_p]
        self.ReportEventW.restype = w.BOOL
        self.DeregisterEventSource = dll.DeregisterEventSource
        self.DeregisterEventSource.argtypes, self.DeregisterEventSource.restype = [w.HANDLE], w.BOOL
        self.GetOldestEventLogRecord = dll.GetOldestEventLogRecord
        self.GetOldestEventLogRecord.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_ulong)]
        self.GetOldestEventLogRecord.restype = w.BOOL
        self.GetNumberOfEventLogRecords = dll.GetNumberOfEventLogRecords
        self.GetNumberOfEventLogRecords.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_ulong)]
        self.GetNumberOfEventLogRecords.restype = w.BOOL
    def last_error(self):
        return ctypes.get_last_error()

def _load_api():
    return _RealApi()

def _wstr(buf, offset, end):
    """Chaîne UTF-16 terminée par zéro, entièrement dans [offset, end) ; None sinon."""
    i = offset
    while i + 1 < end:
        if buf[i] == 0 and buf[i + 1] == 0:
            try:
                return buf[offset:i].decode("utf-16-le"), i + 2
            except UnicodeDecodeError:
                return None, None
        i += 2
    return None, None

def parse_records(buf):
    """Analyse d'un tampon d'EVENTLOGRECORD. Retourne [(numéro, source, id, [chaînes])] ; enregistrement malformé
    -> ignoré si sa longueur est sûre, sinon fin de l'analyse du tampon."""
    out, pos, n = [], 0, len(buf)
    while pos + HEADER.size <= n:
        (length, reserved, number, _tg, _tw, event_id, _type, num_strings, _cat, _rf, _closing, string_offset,
         _sidlen, _sidoff, _datalen, _dataoff) = HEADER.unpack_from(buf, pos)
        if length < HEADER.size + 4 or length % 4 or pos + length > n:
            break                                         # longueur incohérente : arrêt sûr
        end = pos + length - 4                            # la longueur est répétée à la fin
        if reserved == ELF_LOG_SIGNATURE and struct.unpack_from("<I", buf, end)[0] == length:
            source, _ = _wstr(buf, pos + HEADER.size, end)
            strings, ok, at = [], True, pos + string_offset
            if string_offset < HEADER.size or pos + string_offset > end:
                ok = False
            for _ in range(num_strings if ok else 0):
                s, at = _wstr(buf, at, end)
                if s is None:
                    ok = False; break
                strings.append(s)
            if source is not None and ok:
                out.append((number, source, event_id & 0xFFFF, strings))
        pos += length
    return out

def decode_entries(records):
    """Filtre ViralAgent / 4100 / une seule chaîne / préfixe / JSON objet ; ordre par numéro d'enregistrement."""
    entries = []
    for number, source, event_id, strings in sorted(records, key=lambda r: r[0]):
        if source != SOURCE or event_id != EVENT_ID or len(strings) != 1:
            continue
        s = strings[0]
        if not s.startswith(PREFIX) or len(s) > MAX_CHARS:
            continue
        try:
            e = json.loads(s[len(PREFIX):])
        except ValueError:
            continue
        if isinstance(e, dict):
            entries.append(e)
    return entries

def encode_entry(entry):
    s = PREFIX + json.dumps(entry, separators=(",", ":"), sort_keys=True)
    if len(s) >= MAX_CHARS:
        raise anchors.AnchorUnavailable("anchor C entry too long")
    return s

class _Retry(Exception):
    """Erreur passagère ou incohérence : UNE SEULE relecture complète, puis None."""

def split_records(buf):
    """Découpe un tampon en enregistrements bruts à longueur sûre : [(numéro, date, octets bruts)]."""
    out, pos, n = [], 0, len(buf)
    while pos + HEADER.size <= n:
        length, _res, number, time_generated = struct.unpack_from("<IIII", buf, pos)
        if length < HEADER.size + 4 or length % 4 or pos + length > n:
            break
        out.append((number, time_generated, bytes(buf[pos:pos + length])))
        pos += length
    return out

class WindowsEventLog(anchors.EventLogAnchor):
    """Ancre C réelle. AUCUNE création de source, AUCUNE élévation, AUCUN effacement.

    A1.2c-3 — cache avec PREUVE DE CONTINUITÉ (propre à l'instance et au processus, jamais écrit sur disque) :
    - à chaque read() : GetOldestEventLogRecord + GetNumberOfEventLogRecords (plus ancien, plus récent) ;
    - plus ancien ou plus récent inchangés : relecture du SEUL dernier enregistrement connu (EVENTLOG_SEEK_READ) et
      comparaison (numéro, date, SHA-256 des octets bruts) ; identique -> résultat en cache ; sinon relecture complète ;
    - nouveaux enregistrements : même vérification, puis lecture des SEULS nouveaux (SEEK au dernier numéro + 1) ;
    - plus ancien qui avance (rotation), qui recule, plus récent qui recule, journal vide (effacement) -> relecture
      complète ; le résultat ne contient jamais une entrée disparue du journal ;
    - erreur passagère ou incohérence -> cache VIDÉ, UNE relecture complète ; nouvel échec -> None (« C indisponible »).
      Un ancien résultat n'est JAMAIS renvoyé après un échec.
    LIMITE (condition 1 de Billel, testée) : le remplacement d'un enregistrement ANCIEN (pas le dernier) à numéros
    inchangés N'EST PAS détecté par le cache ; une telle modification exige normalement des droits élevés, et un
    programme élevé contourne de toute façon tout.
    Repli : une API sans GetOldestEventLogRecord / GetNumberOfEventLogRecords (faux API d'A1.2c-2) -> lecture complète
    fraîche à CHAQUE appel, sans cache (comportement A1.2c-2)."""
    def __init__(self, api_loader=None):
        self._loader = api_loader or _load_api
        self._lock = threading.Lock()
        self._cache = None
        self.stats = dict(full=0, incremental=0, cached=0, failures=0)

    # --- lecture brute -------------------------------------------------------------------------------------------
    def _read_records(self, api, handle, seek=None, single=False):
        """Lecture vers l'avant jusqu'à la fin (ou un seul tampon si single). Toute erreur hors fin -> _Retry."""
        size, out, first = BLOCK, [], True
        while True:
            buf = ctypes.create_string_buffer(size)
            read, needed = ctypes.c_ulong(0), ctypes.c_ulong(0)
            if seek is not None and first:
                flags, offset = EVENTLOG_SEEK_READ | EVENTLOG_FORWARDS_READ, seek
            else:
                flags, offset = EVENTLOG_SEQUENTIAL_READ | EVENTLOG_FORWARDS_READ, 0
            ok = api.ReadEventLogW(handle, flags, offset, buf, size, ctypes.byref(read), ctypes.byref(needed))
            if not ok:
                err = api.last_error()
                if err == ERROR_HANDLE_EOF and not (seek is not None and first):
                    return out
                if err == ERROR_INSUFFICIENT_BUFFER and BLOCK <= needed.value <= MAX_BUFFER:
                    size = needed.value
                    continue
                raise _Retry(f"read error {err}")            # ERROR_EVENTLOG_FILE_CHANGED, EOF inattendu, etc.
            frames = split_records(buf.raw[:read.value])
            if not frames:
                raise _Retry("empty buffer")
            out.extend(frames)
            first, size = False, BLOCK
            if single:
                return out

    def _info(self, api, handle):
        oldest, count = ctypes.c_ulong(0), ctypes.c_ulong(0)
        if not api.GetOldestEventLogRecord(handle, ctypes.byref(oldest)):
            raise _Retry("GetOldestEventLogRecord")
        if not api.GetNumberOfEventLogRecords(handle, ctypes.byref(count)):
            raise _Retry("GetNumberOfEventLogRecords")
        return oldest.value, count.value

    @staticmethod
    def _viral(frames):
        """Enregistrements analysés, réduits à la source « ViralAgent » (seuls utiles à decode_entries)."""
        out = []
        for _n, _t, raw in frames:
            out.extend(r for r in parse_records(raw) if r[1] == SOURCE)
        return out

    # --- trois chemins -----------------------------------------------------------------------------------------------
    def _full(self, api, handle):
        oldest, count = self._info(api, handle)
        frames = self._read_records(api, handle)
        if self._info(api, handle) != (oldest, count):
            raise _Retry("log changed during the full read")
        numbers = [n for n, _t, _r in frames]
        if count == 0:
            if frames:
                raise _Retry("records in an empty log")
            self._cache = dict(oldest=oldest, newest=None, last=None, viral=[])
        else:
            newest = oldest + count - 1
            if not frames or numbers[0] != oldest or numbers[-1] != newest or numbers != list(range(oldest, newest + 1)):
                raise _Retry("inconsistent record numbers")
            n, tg, raw = frames[-1]
            self._cache = dict(oldest=oldest, newest=newest, last=(n, tg, hashlib.sha256(raw).hexdigest()),
                               viral=self._viral(frames))
        self.stats["full"] += 1
        return decode_entries(self._cache["viral"])

    def _last_matches(self, api, handle, last):
        n, tg, digest = last
        frames = self._read_records(api, handle, seek=n, single=True)
        fn, ftg, raw = frames[0]
        return fn == n and ftg == tg and hashlib.sha256(raw).hexdigest() == digest

    def _read_once(self, api, handle):
        c = self._cache
        oldest, count = self._info(api, handle)
        if c is None or count == 0 or c["newest"] is None or oldest != c["oldest"]:
            return self._full(api, handle)                 # premier appel, effacement, rotation ou recul
        newest = oldest + count - 1
        if newest < c["newest"]:
            return self._full(api, handle)                 # le plus récent recule
        if not continuity_ok(self, api, handle, c["last"]):
            return self._full(api, handle)                 # dernier enregistrement remplacé
        if newest == c["newest"]:
            self.stats["cached"] += 1
            return decode_entries(c["viral"])
        frames = self._read_records(api, handle, seek=c["newest"] + 1)
        numbers = [n for n, _t, _r in frames]
        if numbers != list(range(c["newest"] + 1, c["newest"] + 1 + len(numbers))) or not numbers or numbers[-1] < newest:
            raise _Retry("inconsistent new records")
        if self._info(api, handle)[0] != oldest:
            raise _Retry("rotation during the incremental read")
        n, tg, raw = frames[-1]
        c.update(newest=n, last=(n, tg, hashlib.sha256(raw).hexdigest()), viral=c["viral"] + self._viral(frames))
        self.stats["incremental"] += 1
        return decode_entries(c["viral"])

    def _legacy_full(self, api, handle):
        """Repli sans cache (API sans fonctions d'information) : lecture complète fraîche à chaque appel."""
        frames = self._read_records(api, handle)
        self.stats["full"] += 1
        return decode_entries([r for _n, _t, raw in frames for r in parse_records(raw)])

    def read(self):
        with self._lock:                                   # un seul read() à la fois par processus
            for attempt in (1, 2):
                try:
                    api = self._loader()
                    handle = api.OpenEventLogW(None, "Application")
                    if not handle:
                        raise _Retry("OpenEventLogW")
                    try:
                        if not (hasattr(api, "GetOldestEventLogRecord") and hasattr(api, "GetNumberOfEventLogRecords")):
                            self._cache = None
                            return self._legacy_full(api, handle)
                        return self._full(api, handle) if attempt == 2 else self._read_once(api, handle)
                    finally:
                        api.CloseEventLog(handle)
                except Exception:
                    self._cache = None                     # VIDÉ immédiatement : jamais d'ancien résultat
                    self.stats["failures"] += 1
            return None                                    # deux échecs : « C indisponible »

    def append(self, entry):
        if not anchors.real_anchors_armed():
            raise anchors.AnchorUnavailable("anchor C: real writer not armed")     # advapi32 jamais chargé
        message = encode_entry(entry)
        try:
            api = self._loader()
            handle = api.RegisterEventSourceW(None, SOURCE)
            if not handle:
                raise anchors.AnchorUnavailable("anchor C: RegisterEventSourceW failed")
            try:
                strings = (ctypes.c_wchar_p * 1)(message)
                if not api.ReportEventW(handle, EVENTLOG_INFORMATION_TYPE, 0, EVENT_ID, None, 1, 0, strings, None):
                    raise anchors.AnchorUnavailable("anchor C: ReportEventW failed")
            finally:
                api.DeregisterEventSource(handle)
        except anchors.AnchorUnavailable:
            raise
        except Exception as error:
            raise anchors.AnchorUnavailable("anchor C: " + type(error).__name__)

def continuity_ok(log, api, handle, last):
    """Preuve de continuité : le dernier enregistrement connu est toujours là, identique (numéro, date, SHA-256)."""
    return last is not None and log._last_matches(api, handle, last)
