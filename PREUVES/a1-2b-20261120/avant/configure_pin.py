"""Outil LOCAL de configuration du PIN propriétaire (phases A1 et A1.1). À lancer UNIQUEMENT par Billel, dans une
console, toutes les IA fermées, CONTRÔLEUR FERMÉ. Le PIN est saisi masqué (getpass) : jamais en argument, jamais
affiché, jamais journalisé.

Usage (<essai> : dossier du contrôleur sous essais\\, par exemple console-locale) :
  python -IBS configure_pin.py set <essai>         crée le PIN ; refusé si un PIN a DÉJÀ existé dans ce journal
  python -IBS configure_pin.py replace <essai>     remplace le PIN ; exige l'ANCIEN PIN
  python -IBS configure_pin.py reset-lock <essai>  réarme un PIN bloqué, après le délai, avec le PIN

A1.1 : l'empreinte du fichier du PIN est enregistrée dans le journal du contrôleur. Fichier supprimé, absent ou
modifié hors « replace » -> refus de toute autorisation et de tout réarmement (aucune recréation automatique).
Limites : un programme sous le même compte Windows peut espionner la frappe ; un programme capable de modifier la base
peut aussi y remplacer l'empreinte. Règle V1 : autorisations et rendus réels faits uniquement par Billel, IA fermées.
"""
from getpass import getpass
from pathlib import Path
import re
import secrets
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

def ask_new():
    a = getpass("Nouveau PIN (6 à 12 chiffres) : ")
    b = getpass("Confirmez le PIN : ")
    if a != b:
        raise SystemExit("Les deux saisies diffèrent. Rien n'a été modifié.")
    return a

def main(argv):
    if len(argv) != 2 or argv[0] not in ("set", "replace", "reset-lock") or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", argv[1]):
        raise SystemExit(__doc__)
    from adaptive import Engine
    # Ouvrir le moteur échoue si un contrôleur possède encore la base : le contrôleur doit être fermé.
    engine = Engine(HERE / "essais" / argv[1], secrets.token_bytes(32), initialize=False)
    try:
        if argv[0] == "set":
            engine.configure_owner_pin(ask_new())
            print("PIN enregistré (empreinte scrypt ; empreinte du fichier inscrite au journal).")
        elif argv[0] == "replace":
            old = getpass("PIN actuel : ")
            engine.replace_owner_pin(old, ask_new())
            print("PIN remplacé.")
        else:
            engine.reset_pin_lock(getpass("PIN : "))
            print("Blocage levé. Le contrôleur redémarrera en STOP.")
    finally:
        engine.close()

if __name__ == "__main__":
    main(sys.argv[1:])
