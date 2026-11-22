"""Mesure non intrusive de la RAM disponible (lecture seule, aucune allocation volontaire, aucun processus touché).
Métrique du banc : GlobalMemoryStatusEx.ullAvailPhys (la même que windows_meter.py). 13 lectures sur 60 s.
Usage : python -IBS -X utf8 mesure_ram.py SORTIE.json"""
import ctypes as c, ctypes.wintypes as w, json, sys, time, datetime
class Memory(c.Structure):
    _fields_=[("length",w.DWORD),("load",w.DWORD)]+[(n,c.c_uint64) for n in
              ("total","avail","pagefile_total","pagefile_avail","virtual_total","virtual_avail","ext")]
def read():
    m=Memory();m.length=c.sizeof(m)
    if not c.windll.kernel32.GlobalMemoryStatusEx(c.byref(m)):raise OSError("GlobalMemoryStatusEx")
    return m
SEUIL=1024*2**20; REPRISE=1342177280
rows=[]
for i in range(13):
    m=read()
    rows.append(dict(t=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                     disponible_mio=m.avail//2**20,charge_pct=m.load,total_mio=m.total//2**20,
                     engagement_disponible_mio=m.pagefile_avail//2**20,engagement_total_mio=m.pagefile_total//2**20))
    if i<12:time.sleep(5)
av=[r["disponible_mio"] for r in rows]
res=dict(metrique="GlobalMemoryStatusEx.ullAvailPhys (identique a windows_meter.py)",lectures=rows,
         min_mio=min(av),max_mio=max(av),moyenne_mio=round(sum(av)/len(av)),
         seuil_admission_mio=SEUIL//2**20,seuil_reprise_mio=REPRISE//2**20,
         admission_possible=min(av)>=SEUIL//2**20,reprise_possible=min(av)>=REPRISE//2**20,
         ecart_au_seuil_mio=SEUIL//2**20-min(av))
json.dump(res,open(sys.argv[1],"w",encoding="utf-8"),indent=1,ensure_ascii=False)
print(f"disponible min/moy/max = {res['min_mio']}/{res['moyenne_mio']}/{res['max_mio']} Mio ; total {rows[0]['total_mio']} Mio ; "
      f"seuil 1024 -> admission_possible={res['admission_possible']} (manque {res['ecart_au_seuil_mio']} Mio)")
