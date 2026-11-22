"""Outil LOCAL de configuration du PIN propriétaire (phase A1). À lancer UNIQUEMENT par Billel, dans une console,
toutes les IA fermées. Le PIN est saisi masqué (getpass) : jamais en argument, jamais affiché, jamais journalisé.

Usage :
  python -IBS configure_pin.py set              crée le PIN (refuse s'il existe déjà)
  python -IBS configure_pin.py replace          remplace le PIN existant (demande l'ancien PIN)
  python -IBS configure_pin.py reset-lock <essai>  réarme un PIN bloqué (contrôleur FERMÉ, après le délai, avec le PIN)

<essai> : nom du dossier du contrôleur sous essais\\ (par exemple console-locale).
Limite : un programme qui tourne sous le même compte Windows peut espionner la frappe. Règle V1 : autorisations et
rendus réels faits uniquement par Billel, IA fermées.
"""
from getpass import getpass
from pathlib import Path
import secrets
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import owner_pin

def ask_new():
    a = getpass("Nouveau PIN (6 à 12 chiffres) : ")
    b = getpass("Confirmez le PIN : ")
    if a != b:
        raise SystemExit("Les deux saisies diffèrent. Rien n'a été modifié.")
    record = owner_pin.make_record(a)   # ValueError si le format est invalide
    a = b = None
    return record

def main(argv):
    if not argv or argv[0] not in ("set", "replace", "reset-lock"):
        raise SystemExit(__doc__)
    store = owner_pin.DEFAULT_STORE
    if argv[0] == "set":
        if store.exists():
            raise SystemExit("Un PIN est déjà configuré. Utilisez « replace ».")
        owner_pin.save(store, ask_new())
        print("PIN enregistré (empreinte scrypt uniquement).")
    elif argv[0] == "replace":
        current = owner_pin.load(store)
        if current is None:
            raise SystemExit("Aucun PIN configuré. Utilisez « set ».")
        if not owner_pin.verify(current, getpass("PIN actuel : ")):
            raise SystemExit("PIN actuel incorrect. Rien n'a été modifié.")
        owner_pin.save(store, ask_new(), replace=True)
        print("PIN remplacé.")
    else:
        if len(argv) != 2 or not argv[1].replace("-", "").isalnum():
            raise SystemExit("Indiquez le dossier du contrôleur sous essais\\.")
        from adaptive import Engine
        # Ouvrir le moteur échoue si un contrôleur possède encore la base : le contrôleur doit être fermé.
        engine = Engine(HERE / "essais" / argv[1], secrets.token_bytes(32), initialize=False)
        try:
            engine.reset_pin_lock(getpass("PIN : "))
            print("Blocage levé. Le contrôleur redémarrera en STOP.")
        finally:
            engine.close()

if __name__ == "__main__":
    main(sys.argv[1:])
