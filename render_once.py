"""A2e-2 — Lanceur LOCAL d'un rendu réel unique (première vidéo de test). Pilotage-A1 n'est pas modifié.

Usage (Billel SEUL, toutes IA fermées, Pilotage-A1 FERMÉ) :  python -IBS render_once.py console-locale
Codes de sortie : 0 vidéo produite · 1 refus ou abandon (aucun rendu) · 2 usage refusé · 130 Ctrl+C (STOP).

Ordre strict :
 1) contrôles préalables AVANT toute saisie : real_render_enabled, ancres conformes, fichier du PIN conforme,
    MANIFESTE.json = quiz_guards.MANIFEST_SHA, approved-frames complet (pin_poses en lecture) ;
 2) réarmement : PIN saisi masqué -> issue_arm_grant -> rearm (mêmes compteur et blocage) ;
 3) cycle : new_cycle() ;
 4) attente de ressources stables (observe), RAM affichée toutes les 5 s, abandon propre au bout de 10 min ;
 5) autorisation : seconde saisie masquée du PIN -> issue_render_grant (usage unique, 120 s) ;
 6) rendu : render_h264(cid, tentative, jeton), UNE seule vidéo ;
 7) fin : résultat, chemin du MP4 et son SHA-256 ; rien n'est copié ni publié.
Ctrl+C : engine.stop() puis sortie propre ; le STOP global (operator_stop.py) reste utilisable depuis une autre console.
finally : real_render_enabled (et diagnostic_h264_enabled) remis à false — l'outil n'écrit JAMAIS true — puis close().
Le PIN n'est jamais affiché, journalisé, passé en argument ni conservé (variables effacées après usage ; limite :
Python ne garantit pas l'effacement en mémoire).
"""
from getpass import getpass
import hashlib
import json
from pathlib import Path
import secrets
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ESSAI = "console-locale"
WAIT_SECONDS = 600
SHOW_EVERY = 5.0
SAMPLE_EVERY = 1.0

class Refused(Exception):
    """Refus avant ou pendant le parcours : aucun rendu."""

class ConsoleUI:
    def getpass(self, prompt):
        return getpass(prompt)
    def print(self, text=""):
        print(text, flush=True)

def preflight(engine):
    """1) Contrôles préalables, AVANT toute saisie de PIN. Lecture seule."""
    import anchors, eco_mode, quiz_guards as quiz, real_auth
    if not eco_mode.load_flags(engine.settings)["real_render_enabled"]:
        raise Refused("real_render_enabled est false : activez-le d'abord vous-même (aucun PIN demandé).")
    with engine.gate.connection() as db:
        status = anchors.status(engine, db)
        store = real_auth.pin_store_status(engine, db)
    if status is not None:
        raise Refused(f"ancres non conformes ({status}) : rendu refusé (aucun PIN demandé).")
    if store is not None:
        raise Refused(f"fichier du PIN non conforme ({store}) : rendu refusé (aucun PIN demandé).")
    if hashlib.sha256(quiz.MANIFEST.read_bytes()).hexdigest() != quiz.MANIFEST_SHA:
        raise Refused("MANIFESTE.json différent du manifeste approuvé : rendu refusé.")
    try:
        with quiz.pin_poses(engine.root / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA):
            pass
    except Exception as error:
        raise Refused(f"images approuvées incomplètes ou modifiées ({type(error).__name__}) : rendu refusé.")

def ask_pin(ui, prompt):
    return ui.getpass(prompt)

def wait_resources(engine, cid, meter, ui, clock, sleep):
    """4) Attente de ressources stables. True si admissible ; False après 10 min (abandon, aucun rendu)."""
    start = clock(); last_show = None
    while True:
        sample = engine.sample(meter.read)
        if engine.observe(cid, sample):
            return True
        now = clock()
        if last_show is None or now - last_show >= SHOW_EVERY:
            ram = "inconnue" if sample is None else f"{sample.ram / 2**20:.0f} Mio"
            ui.print(f"En attente de ressources stables — RAM libre : {ram} ({int(now - start)} s / {WAIT_SECONDS} s)")
            last_show = now
        if now - start >= WAIT_SECONDS:
            return False
        sleep(SAMPLE_EVERY)

def stop_cause(engine, attempt):
    """A2e-3 : cause précise d'un arrêt écrite par l'encodeur (resource-stop.json), sans secret ; None si absente."""
    if not attempt:
        return None
    path = Path(engine.root) / attempt / "resource-stop.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return f"{doc['cause']} : {doc['detail']}"
    except (OSError, ValueError, KeyError, TypeError):
        return None

def video_sha(path):
    """SHA-256 du MP4 produit (lecture seule)."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def reset_flags(engine):
    """Décision de Billel (OUI) : remise à false en fin d'essai. N'écrit JAMAIS true."""
    import recovery
    recovery._flags_false(engine)

def run(argv, *, engine_factory, ui, meter, clock=time.monotonic, sleep=time.sleep):
    if len(argv) != 1 or argv[0] != ESSAI:
        ui.print("Usage : python -IBS render_once.py console-locale (tout autre essai est refusé)")
        return 2
    import quiz_guards as quiz
    engine = engine_factory()
    code = 1
    attempt = None
    try:
        try:
            preflight(engine)                                                        # 1)
            ui.print("Contrôles préalables conformes. Réarmement : PIN demandé.")
            pin = ask_pin(ui, "PIN (réarmement) : ")                                 # 2)
            token, attempt = engine.issue_arm_grant(pin)
            pin = None
            engine.rearm(token, attempt)
            token = attempt = None
            cid = engine.new_cycle()                                                 # 3)
            if not wait_resources(engine, cid, meter, ui, clock, sleep):             # 4)
                raise Refused("ressources insuffisantes pendant 10 minutes : abandon, aucun rendu.")
            pin = ask_pin(ui, "PIN (autorisation du rendu) : ")                       # 5)
            token, attempt = engine.issue_render_grant(pin, cid=cid, manifest=quiz.MANIFEST_SHA)
            pin = None
            ui.print("Autorisation délivrée (usage unique). Rendu en cours…")
            engine.render_h264(cid, attempt, token)                                  # 6) une seule vidéo
            token = None
            mp4 = engine.root / attempt / "trial.mp4"                                # 7)
            ui.print("RENDU TERMINÉ : vidéo de test produite (rien n'est copié ni publié).")
            low = getattr(engine, "encoding_min_ram", None)
            if low is not None:
                ui.print(f"RAM minimale mesurée pendant l'encodage : {low / 2**20:.0f} Mio")
            ui.print(f"Fichier : {mp4}")
            ui.print(f"SHA-256 : {video_sha(mp4)}")
            code = 0
        except KeyboardInterrupt:
            pin = token = None
            ui.print("Ctrl+C : STOP demandé.")
            try:
                engine.stop("render-once-ctrl-c")
            finally:
                code = 130
        except Refused as error:
            ui.print("REFUS : " + str(error))
        except Exception as error:
            pin = token = None
            ui.print(f"REFUS : {type(error).__name__} : {error}")
            cause = stop_cause(engine, attempt)
            if cause:
                ui.print("Cause précise (encodeur) : " + cause)
    finally:
        try:
            reset_flags(engine)
            ui.print("real_render_enabled remis à false.")
        finally:
            engine.close()
    return code

def main():
    import anchors
    from adaptive import Engine
    if sys.argv[1:] != [ESSAI]:
        print("Usage : python -IBS render_once.py console-locale (tout autre essai est refusé)")
        return 2
    anchors.arm_real_anchors()                       # armement explicite, juste avant la création des ancres
    real = anchors.real_anchors(ESSAI)
    from windows_meter import WindowsMeter
    meter = WindowsMeter()
    try:
        # Ouvrir le moteur échoue si un contrôleur (Pilotage-A1) possède déjà le journal : verrou OS.
        return run([ESSAI], engine_factory=lambda: Engine(HERE / "essais" / ESSAI, secrets.token_bytes(32),
                                                          initialize=False, anchors=real),
                   ui=ConsoleUI(), meter=meter)
    finally:
        meter.close()

if __name__ == "__main__":
    sys.exit(main())
