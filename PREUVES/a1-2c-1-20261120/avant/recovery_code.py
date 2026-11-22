"""A1.2b — Code de secours hors ligne (primitives). Aucune valeur secrète n'est stockée en clair : seul
l'enregistrement scrypt COMPLET (sel, empreinte, paramètres, génération) est conservé (journal, ancre B, ancre C).

Format : 128 bits aléatoires (secrets.token_bytes(16)) en base32 de Crockford (sans I, L, O ni U),
26 caractères + 2 caractères de contrôle = 28 = 7 groupes de 4 : XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX.
La saisie ignore la casse, les espaces et les tirets ; O est lu 0, I et L sont lus 1 (règle de Crockford).
Les 2 caractères de contrôle (10 bits de SHA-256 du corps) détectent une faute de frappe AVANT tout essai compté.
Limite : Python ne garantit pas l'effacement du code en mémoire."""
import hashlib
import hmac
import secrets

from stop_lab import Blocked

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_INDEX = {ch: i for i, ch in enumerate(ALPHABET)}
_ALIASES = {"O": "0", "I": "1", "L": "1"}
BODY = 26
SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)
MAXMEM = 32 * 2**20

def _encode(value, length):
    out = []
    for _ in range(length):
        out.append(ALPHABET[value & 31]); value >>= 5
    return "".join(reversed(out))

def _check(body):
    h = hashlib.sha256(body.encode("ascii")).digest()
    return _encode((h[0] << 2) | (h[1] >> 6), 2)

def generate():
    """Nouveau code de 128 bits, format lisible avec contrôle de frappe."""
    raw = secrets.token_bytes(16)
    body = _encode(int.from_bytes(raw, "big"), BODY)
    full = body + _check(body)
    return "-".join(full[i:i + 4] for i in range(0, 28, 4))

def groups(code):
    full = _normalize_text(code)
    return [full[i:i + 4] for i in range(0, 28, 4)]

def _normalize_text(text):
    if not isinstance(text, str):
        raise ValueError("recovery code: format")
    t = "".join(ch for ch in text.upper() if ch not in "- ")
    t = "".join(_ALIASES.get(ch, ch) for ch in t)
    if len(t) != 28 or any(ch not in _INDEX for ch in t):
        raise ValueError("recovery code: format")
    return t

def parse(text):
    """Renvoie les 16 octets du code ; ValueError (« typo ») si le format ou le contrôle est faux.
    Aucune vérification scrypt, aucun essai compté à ce stade."""
    t = _normalize_text(text)
    body, chk = t[:BODY], t[BODY:]
    if not hmac.compare_digest(_check(body), chk):
        raise ValueError("recovery code: typo (check characters)")
    value = 0
    for ch in body:
        value = (value << 5) | _INDEX[ch]
    if value >> 128:
        raise ValueError("recovery code: typo (out of range)")
    return value.to_bytes(16, "big")

def _derive(raw, salt):
    return hashlib.scrypt(raw, salt=salt, maxmem=MAXMEM, **SCRYPT)

def make_record(code, generation):
    """Enregistrement scrypt COMPLET. Jamais le code en clair."""
    raw = parse(code)
    salt = secrets.token_bytes(16)
    return dict(kdf="scrypt", salt=salt.hex(), hash=_derive(raw, salt).hex(), generation=int(generation), **SCRYPT)

def valid_record(rec):
    return (isinstance(rec, dict) and rec.get("kdf") == "scrypt" and all(rec.get(k) == v for k, v in SCRYPT.items())
            and isinstance(rec.get("salt"), str) and len(rec["salt"]) == 32
            and isinstance(rec.get("hash"), str) and len(rec["hash"]) == 64
            and type(rec.get("generation")) is int and rec["generation"] >= 1)

def verify(rec, raw):
    """Calcul scrypt (16 Mio). À n'appeler qu'après la réservation de l'essai."""
    if not valid_record(rec):
        return False
    try:
        salt, expected = bytes.fromhex(rec["salt"]), bytes.fromhex(rec["hash"])
    except ValueError:
        return False
    return hmac.compare_digest(_derive(raw, salt), expected)

def show_and_confirm(ui, code, generation, install):
    """b) Affichage UNIQUE du nouveau code, puis recopie des groupes 3 et 6. Rien n'est écrit avant cette
    confirmation : tant que la reprise n'est pas terminée, l'ANCIEN code reste le seul valide."""
    g = groups(code)
    typed = ui.show_code(code, generation, install[:8])
    code = None
    try:
        t3, t6 = typed
        ok = (_normalize_group(t3) == g[2]) and (_normalize_group(t6) == g[5])
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise Blocked("recovery code copy not confirmed: nothing changed")

def _normalize_group(text):
    t = "".join(ch for ch in str(text).upper() if ch not in "- ")
    return "".join(_ALIASES.get(ch, ch) for ch in t)
