"""Outil LOCAL de configuration du PIN propriétaire (phases A1, A1.1 et A1.2b). À lancer UNIQUEMENT par Billel, dans
une console, toutes les IA fermées, CONTRÔLEUR FERMÉ. Le PIN et le code de secours sont saisis masqués (getpass) :
jamais en argument, jamais journalisés. Le code de secours est AFFICHÉ UNE SEULE FOIS, puis Billel recopie les
groupes 3 et 6 ; il l'écrit sur PAPIER avec la génération et l'identifiant d'installation.

Usage (<essai> : dossier du contrôleur sous essais\\, par exemple console-locale) :
  python -IBS configure_pin.py set <essai>             crée le PIN (10 à 12 chiffres) et le code de secours
  python -IBS configure_pin.py replace <essai>         remplace le PIN ; exige l'ANCIEN PIN
  python -IBS configure_pin.py reset-lock <essai>      réarme un PIN bloqué, après le délai, avec le PIN
  python -IBS configure_pin.py recover-start <essai>   ouvre une demande de reprise (aucun code demandé)
  python -IBS configure_pin.py recover-finish <essai>  au moins 900 s après : code de secours, nouveau code, nouveau PIN
  python -IBS configure_pin.py rebuild-start <essai>   journal PERDU ou EN DESSOUS de B + C : ouvre une demande
  python -IBS configure_pin.py rebuild-finish <essai>  au moins 900 s après : génération du papier, code, nouveau PIN
  python -IBS configure_pin.py acknowledge <essai>     acquitte « C indisponible » : PIN + génération du papier
  python -IBS configure_pin.py reinstall <essai>       réinstallation déclarée (aucune ancre) : identifiant du papier

A1.2b : les ancres RÉELLES (fichier B sous %LOCALAPPDATA%\\ViralAgent, écrivain du Journal d'événements) ne sont PAS
autorisées : l'outil refuse donc toute commande sur la configuration réelle tant que Billel n'a pas décidé.
Limites : un programme sous le même compte Windows peut espionner la frappe ou l'écran ; le dispositif DÉTECTE les
attaques d'un tel programme, il ne les EMPÊCHE pas. La génération sur papier n'est pas une authentification forte.
"""
from getpass import getpass
from pathlib import Path
import re
import secrets
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
COMMANDS = ("set", "replace", "reset-lock", "recover-start", "recover-finish", "rebuild-start", "rebuild-finish",
            "acknowledge", "reinstall")

class ConsoleIO:
    def getpass(self, prompt):
        return getpass(prompt)
    def input(self, prompt):
        return input(prompt)
    def print(self, text=""):
        print(text)

class ConsoleUI:
    """Affichage unique du code, recopie des groupes 3 et 6, saisie masquée du nouveau PIN."""
    def __init__(self, io):
        self.io = io
    def show_code(self, code, generation, install_prefix):
        io = self.io
        io.print("=" * 60)
        io.print("CODE DE SECOURS (affiché UNE SEULE FOIS) — écrivez-le sur PAPIER, avec :")
        io.print(f"  génération : {generation}      installation : {install_prefix}")
        io.print("")
        io.print("    " + code)
        io.print("")
        io.print("Jamais de capture, de presse-papiers, de fichier ni de transmission.")
        io.input("Appuyez sur Entrée quand le code est recopié sur papier...")
        io.print("\033[2J\033[H" + "\n" * 60)                    # écran effacé
        code = None
        g3 = io.input("Recopiez le GROUPE 3 depuis le papier : ")
        g6 = io.input("Recopiez le GROUPE 6 depuis le papier : ")
        return g3, g6
    def new_pin(self):
        a = self.io.getpass("Nouveau PIN (10 à 12 chiffres) : ")
        b = self.io.getpass("Confirmez le PIN : ")
        if a != b:
            raise SystemExit("Les deux saisies diffèrent. Rien n'a été modifié.")
        return a
    def info(self, text):
        self.io.print(text)
    def paper_generation(self):
        """A1.2c-1 : génération écrite sur le papier à côté du code de secours (vérifiée avant tout essai)."""
        return self.io.input("Génération écrite sur le papier à côté de ce code : ").strip()

def run(argv, *, anchors, io, pin_store=None, settings=None, **clocks):
    """Exécution de l'outil avec des ancres INJECTÉES (tests : ancres de test dans des dossiers temporaires).
    « clocks » (clock, monotonic) : horloges fictives des tests uniquement ; main() n'en passe jamais."""
    if set(clocks) - {"clock", "monotonic"}:
        raise TypeError("unexpected option")
    if len(argv) != 2 or argv[0] not in COMMANDS or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", argv[1]):
        raise SystemExit(__doc__)
    from adaptive import Engine
    from stop_lab import Blocked
    ui = ConsoleUI(io)
    # Ouvrir le moteur échoue si un contrôleur possède encore la base : le contrôleur doit être fermé.
    engine = Engine(HERE / "essais" / argv[1], secrets.token_bytes(32), initialize=False, pin_store=pin_store,
                    settings=settings, anchors=anchors, **clocks)
    try:
        cmd = argv[0]
        if cmd == "set":
            engine.configure_owner_pin(ui.new_pin(), ui)
            io.print("PIN et code de secours enregistrés (génération 1).")
        elif cmd == "reinstall":
            if io.input("Tapez RÉINSTALLATION DÉCLARÉE pour confirmer : ") != "RÉINSTALLATION DÉCLARÉE":
                raise SystemExit("Non confirmé. Rien n'a été modifié.")
            paper_install = io.input("Identifiant d'installation (papier) : ").strip()
            paper_generation = int(io.input("Génération (papier) : ").strip())
            engine.configure_owner_pin(ui.new_pin(), ui, (paper_install, paper_generation))
            io.print(f"Réinstallation déclarée enregistrée (génération {paper_generation + 1}). Incident consigné.")
        elif cmd == "replace":
            old = io.getpass("PIN actuel : ")
            engine.replace_owner_pin(old, ui.new_pin())
            io.print("PIN remplacé.")
        elif cmd == "reset-lock":
            engine.reset_pin_lock(io.getpass("PIN : "))
            io.print("Blocage levé. Le contrôleur redémarrera en STOP.")
        elif cmd == "recover-start":
            engine.recover_start()
            io.print("Demande de reprise ouverte. Relancez recover-finish au plus tôt dans 15 minutes. "
                     "Toute autre action sensible annule la demande.")
        elif cmd == "recover-finish":
            import recovery
            rid = recovery.open_request(engine)
            if rid is None:
                raise Blocked("no open recovery request")
            engine.recover_finish(rid, io.getpass("Code de secours actuel (papier) : "), ui)
        elif cmd == "rebuild-start":
            engine.rebuild_start()
            io.print("Demande de reconstruction ouverte. Relancez rebuild-finish au plus tôt dans 15 minutes.")
        elif cmd == "rebuild-finish":
            import recovery
            rid = recovery.open_rebuild_request(engine)
            if rid is None:
                raise Blocked("no open rebuild request")
            engine.rebuild_finish(rid, io.getpass("Code de secours actuel (papier) : "), ui)
        elif cmd == "acknowledge":
            paper_generation = int(io.input("Génération écrite sur le papier : ").strip())
            engine.acknowledge_anchor_c(io.getpass("PIN : "), paper_generation)
            io.print("« C indisponible » acquitté ; l'incident reste dans l'historique.")
    finally:
        engine.close()

def main(argv):
    if len(argv) != 2 or argv[0] not in COMMANDS:
        raise SystemExit(__doc__)
    import anchors
    anchors.arm_real_anchors()             # A1.2c-2 : armement explicite, juste avant la création des ancres
    real = anchors.real_anchors(argv[1])   # refusé pour tout autre essai que console-locale
    run(argv, anchors=real, io=ConsoleIO())

if __name__ == "__main__":
    main(sys.argv[1:])
