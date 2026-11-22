import hashlib, sys, zipfile
zpath, entry, out = sys.argv[1], sys.argv[2], sys.argv[3]
with open(zpath, "rb") as fh, zipfile.ZipFile(fh) as z:          # lecture seule
    info = z.getinfo(entry); data = z.read(info)
print("entree :", entry, "taille :", info.file_size, "SHA-256 :", hashlib.sha256(data).hexdigest())
with open(out, "xb") as f: f.write(data)
