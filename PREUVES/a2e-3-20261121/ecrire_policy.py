import json, sys
path = sys.argv[1]
p = json.loads(open(path, encoding="utf-8").read())
p.pop("disk_busy_limit"); p.pop("resume_disk_busy_percent")          # activité disque : aucun refus (décision de Billel)
new = dict(ram_floor_bytes=805306368, ram_critical_bytes=314572800, cpu_limit=95, free_disk_floor_bytes=1073741824,
           resume_ram_bytes=805306368, resume_cpu_percent=90, stable_seconds=15, min_start_interval_seconds=300)
order = list(p)
p.update(new)
for k in new:
    if k not in order: order.insert(order.index("ram_floor_bytes") + 1, k)
text = json.dumps({k: p[k] for k in order}, indent=2).replace("\n", "\r\n") + "\r\n"
open(path, "w", encoding="utf-8", newline="").write(text)
print(text)
