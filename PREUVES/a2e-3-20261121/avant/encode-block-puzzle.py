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
        def checkpoint():
            if (folder/"stop.signal").exists():raise InterruptedError("STOP")
            checked(limits,meter.read())
        encode_original_frames(folder.parent/"approved-frames",folder/"trial.mp4",checkpoint)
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
    except (OSError,ValueError,KeyError):
        raise SystemExit(71)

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
