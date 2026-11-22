"""Supervised H.264 entry. The only runnable modes in this build are zero-frame checks."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))

def marker(folder,name,data):
    with (folder/name).open("x",encoding="utf-8") as f:
        f.write(data)

RESOURCE_EXIT=70   # A2e-3 : arrêt propre pour une ressource -> ENCODER_EXIT (échec technique classé)

def resource_stop(folder,cause,detail):
    """A2e-3 : arrêt propre ; cause et valeurs (aucun secret) écrites dans resource-stop.json, puis sortie 70."""
    try:
        marker(folder,"resource-stop.json",json.dumps({"cause":cause,"detail":detail},ensure_ascii=False))
    except OSError:
        pass
    raise SystemExit(RESOURCE_EXIT)

def resource_checkpoint(folder,limits,meter,checked):
    """A2e-3 (décision de Billel du 21/11/2026) : contrôle à chaque image, phase « encodage ». AUCUN arrêt pour la
    charge CPU ni l'activité disque ; arrêt propre si RAM < ram_critical_bytes, réserve disque entamée, autre encodeur
    ou télémétrie invalide. stop.signal inchangé."""
    if (folder/"stop.signal").exists():raise InterruptedError("STOP")
    from rest_state import ResourcePause
    try:
        checked(limits,meter.read(),phase="encoding")
    except ResourcePause as err:
        resource_stop(folder,"ressources",str(err))

PROGRESS_EVERY=10        # tableau de bord : progress.json toutes les 10 images
TOTAL_FRAMES=540
PRE_LOOP_CHECKPOINTS=4   # h264_native.encode_original_frames : 4 points de contrôle avant la boucle, puis 2 par image

def progress_writer(folder,total=TOTAL_FRAMES):
    """Progression pour le tableau de bord (image terminée / 540), écrite toutes les 10 images dans le dossier de
    tentative. Lecture seule de l'état ; une erreur d'écriture de la progression est ignorée (sans effet sur l'encodage)."""
    state={"calls":0,"written":-PROGRESS_EVERY}
    def tick():
        state["calls"]+=1
        frame=min(total,max(0,(state["calls"]-PRE_LOOP_CHECKPOINTS)//2))
        if frame-state["written"]>=PROGRESS_EVERY or (frame==total and state["written"]!=total):
            state["written"]=frame
            try:
                tmp=folder/"progress.json.tmp"
                tmp.write_text(json.dumps({"frame":frame,"total":total}),encoding="utf-8")
                os.replace(tmp,folder/"progress.json")
            except OSError:
                pass
    return tick

def real_entry(folder):
    from h264_native import encode_original_frames,require_render_authorization
    from adaptive import checked,policy
    from windows_meter import WindowsMeter
    require_render_authorization()
    meter=WindowsMeter()
    try:
        end=time.monotonic()+2.5
        while meter.read() is None and time.monotonic()<end:
            if (folder/"stop.signal").exists():raise InterruptedError("STOP")
            time.sleep(.04)
        limits=policy()
        progress=progress_writer(folder)
        def checkpoint():
            resource_checkpoint(folder,limits,meter,checked)
            progress()
        try:
            encode_original_frames(folder.parent/"approved-frames",folder/"trial.mp4",checkpoint)
        except MemoryError:
            resource_stop(folder,"allocation","échec d'allocation mémoire (encodage)")
        except OSError as err:
            if "0X8007000E" in str(err).upper():
                resource_stop(folder,"allocation","E_OUTOFMEMORY (encodage)")
            try:   # erreur d'écriture : arrêt INCHANGÉ (même classement) ; seule la cause est ajoutée pour l'affichage
                marker(folder,"resource-stop.json",json.dumps({"cause":"écriture","detail":type(err).__name__+" (encodage)"},ensure_ascii=False))
            except OSError:
                pass
            raise
    finally:
        meter.close()

def validation_entry(folder):
    # This entry creates neither a sink writer nor an encoder.
    import quiz_guards as quiz
    def checkpoint():
        if (folder/"stop.signal").exists():
            raise InterruptedError("validation stopped")
    try:
        checkpoint()
        with quiz.pin_poses(folder.parent/"approved-frames",quiz.MANIFEST,quiz.MANIFEST_SHA) as poses:
            target=folder/"trial.mp4"
            with quiz.locked(target) as opened:
                proof=quiz.validate_mp4(target,opened,poses,checkpoint)
                checkpoint()
                marker(folder,"decoded.json",json.dumps(dict(attempt=folder.name,manifest=quiz.MANIFEST_SHA,proof=proof)))
    except (OSError,ValueError,KeyError) as error:
        validation_error(folder,error)
        raise SystemExit(71)

def validation_error(folder,error):
    """A2e-5b : cause exacte d'un refus de validation (type, message, heure, index d'image si connu), sans secret,
    dans validation-error.json (même principe que resource-stop.json). La sortie reste 71 = OUTPUT_NOT_VALIDATED."""
    frame=getattr(error,"frame",None)
    if frame is None:
        found=re.search(r"frame (\d+)",str(error))
        frame=int(found.group(1)) if found else None
    try:
        marker(folder,"validation-error.json",json.dumps({"type":f"{type(error).__module__}.{type(error).__name__}",
               "message":str(error),"heure":time.strftime("%Y-%m-%dT%H:%M:%S"),"image":frame},ensure_ascii=False))
    except OSError:
        pass

def main():
    if len(sys.argv)!=3 or sys.argv[2] not in ("h264-check","h264-stubborn-child","--witness","--stubborn-witness","h264-render-once","h264-validate-output"):
        raise SystemExit("Real render locked")
    folder=Path(sys.argv[1]).resolve(strict=True)
    if (folder.parent.parent!=HERE/"essais" or not re.fullmatch("[0-9a-f]{32}",folder.name)
        or not (folder/("one-shot-trial" if sys.argv[2] in ("h264-render-once","h264-validate-output") else "control-only")).is_file()):
        raise SystemExit("Invalid test directory")
    mode=sys.argv[2]
    if mode=="h264-render-once":
        return real_entry(folder)
    if mode=="h264-validate-output":
        return validation_entry(folder)
    signal=folder/"stop.signal"
    until=time.monotonic()+35
    if mode.startswith("--"):
        marker(folder,"child.pid",str(os.getpid()))
        while time.monotonic()<until:
            if mode=="--witness" and signal.exists():
                break
            time.sleep(.02)
        return
    from h264_native import inspect_pipeline
    from adaptive import Blocked,checked,policy
    from windows_meter import WindowsMeter
    meter=WindowsMeter()
    p=policy()
    def ready():
        if signal.is_file():raise InterruptedError("STOP")
        checked(p,meter.read())
    try:
        sample_end=time.monotonic()+2.5
        while meter.read() is None and time.monotonic()<sample_end and not signal.exists():
            time.sleep(.03)
        try:
            ready()
            negotiate=True
        except Blocked:
            negotiate=False
        with ExitStack() as stack:
            if signal.exists():return
            subtype,count,negotiated=inspect_pipeline(stack,negotiate,ready)
            if signal.exists():return
            report={"native_output_subtype":subtype,"registered_h264":count,"negotiated":negotiated,
                    "ram_gib":round(meter.read().ram/2**30,3) if meter.read() else None,
                    "mode":"control-only","worker_pid":os.getpid()}
            marker(folder,"native.json",json.dumps(report))
            marker(folder,"parent.pid",str(os.getpid()))
            child_mode="--witness" if mode=="h264-check" else "--stubborn-witness"
            proc=subprocess.Popen([sys.executable,"-IBS",__file__,str(folder),child_mode],
                                  close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
            while not signal.exists() and time.monotonic()<until:
                if negotiated:ready()
                time.sleep(.025)
            if mode=="h264-check":
                proc.wait(timeout=2)
    except InterruptedError:
        pass
    finally:
        meter.close()

if __name__=="__main__":
    main()
