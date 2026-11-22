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
import json
import struct

import anchors

SOURCE = "ViralAgent"
EVENT_ID = 4100
PREFIX = "VIRALAGENT-ANCHOR v1 "
MAX_CHARS = 31839
EVENTLOG_INFORMATION_TYPE = 0x0004
EVENTLOG_SEQUENTIAL_READ = 0x0001
EVENTLOG_FORWARDS_READ = 0x0004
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

class WindowsEventLog(anchors.EventLogAnchor):
    """Ancre C réelle. AUCUNE création de source, AUCUNE élévation, AUCUN effacement."""
    def __init__(self, api_loader=None):
        self._loader = api_loader or _load_api

    def read(self):
        try:
            api = self._loader()
            handle = api.OpenEventLogW(None, "Application")
            if not handle:
                return None
            try:
                size, records = BLOCK, []
                while True:
                    buf = ctypes.create_string_buffer(size)
                    read, needed = ctypes.c_ulong(0), ctypes.c_ulong(0)
                    ok = api.ReadEventLogW(handle, EVENTLOG_SEQUENTIAL_READ | EVENTLOG_FORWARDS_READ, 0, buf, size,
                                           ctypes.byref(read), ctypes.byref(needed))
                    if not ok:
                        err = api.last_error()
                        if err == ERROR_HANDLE_EOF:
                            break
                        if err == ERROR_INSUFFICIENT_BUFFER and BLOCK <= needed.value <= MAX_BUFFER:
                            size = needed.value
                            continue
                        return None
                    records.extend(parse_records(buf.raw[:read.value]))
                    size = BLOCK
            finally:
                api.CloseEventLog(handle)
            self.records_read = len(records)
            return decode_entries(records)
        except Exception:
            return None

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
