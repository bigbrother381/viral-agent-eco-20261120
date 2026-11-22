"""PIN propriétaire (phase A1). Empreinte scrypt salée, jamais de PIN en clair sur disque, dans un journal,
un argument de commande, une erreur ou un état affiché.

Paramètres scrypt adaptés à un PC de 4 Go : n=2**14, r=8, p=1 -> 128*r*n = 16 Mio par vérification (~0,2 s).
Limite : Python ne garantit pas l'effacement du PIN en mémoire (chaînes immuables)."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets

HERE = Path(__file__).resolve().parent
DEFAULT_STORE = HERE / "config" / "owner_pin.json"   # créé seulement par configure_pin.py, lancé par Billel
SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)
MAXMEM = 32 * 2**20
PIN_RE = re.compile(r"[0-9]{6,12}")          # format accepté à la VÉRIFICATION (inchangé)
CREATE_RE = re.compile(r"[0-9]{10,12}")      # A1.2b : 10 chiffres minimum à la CRÉATION (set, replace, reprise)

def valid_format(pin):
    return isinstance(pin, str) and PIN_RE.fullmatch(pin) is not None

def _derive(pin, salt):
    return hashlib.scrypt(pin.encode("ascii"), salt=salt, maxmem=MAXMEM, **SCRYPT)

def make_record(pin):
    if not (isinstance(pin, str) and CREATE_RE.fullmatch(pin)):
        raise ValueError("PIN : 10 à 12 chiffres")
    salt = secrets.token_bytes(16)
    return dict(version=1, kdf="scrypt", salt=salt.hex(), hash=_derive(pin, salt).hex(), **SCRYPT)

def load(path=DEFAULT_STORE):
    """None si aucun PIN n'est configuré. Refuse un fichier altéré ou des paramètres plus faibles."""
    path = Path(path)
    if not path.exists():
        return None
    rec = json.loads(path.read_text(encoding="ascii"))
    if (not isinstance(rec, dict) or rec.get("version") != 1 or rec.get("kdf") != "scrypt"
            or any(rec.get(k) != v for k, v in SCRYPT.items())
            or not re.fullmatch(r"[0-9a-f]{32}", str(rec.get("salt"))) or not re.fullmatch(r"[0-9a-f]{64}", str(rec.get("hash")))):
        raise ValueError("PIN store invalid")
    return rec

def verify(record, pin):
    if not valid_format(pin):
        return False
    return hmac.compare_digest(_derive(pin, bytes.fromhex(record["salt"])), bytes.fromhex(record["hash"]))

def save(path, record, *, replace=False):
    """Écriture atomique ; jamais d'écrasement silencieux (replace explicite)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not replace:
        raise FileExistsError(str(path))
    tmp = path.with_name(path.name + "." + secrets.token_hex(4) + ".tmp")
    with open(tmp, "x", encoding="ascii") as f:
        json.dump(record, f)
    os.replace(tmp, path)
