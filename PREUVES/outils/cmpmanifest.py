"""Compare deux manifestes. Usage: cmpmanifest.py A.json B.json"""
import json, sys
a = json.load(open(sys.argv[1], encoding='utf-8'))['files']
b = json.load(open(sys.argv[2], encoding='utf-8'))['files']
missing = sorted(set(a) - set(b)); extra = sorted(set(b) - set(a))
diff = sorted(k for k in set(a) & set(b) if a[k].get('sha256') != b[k].get('sha256'))
print(f"A={len(a)} B={len(b)} manquants={len(missing)} en_plus={len(extra)} differents={len(diff)}")
for k in missing[:50]: print("  MANQUE", k)
for k in extra[:50]: print("  EN PLUS", k)
for k in diff[:50]: print("  DIFF", k)
sys.exit(1 if (missing or diff) else 0)
