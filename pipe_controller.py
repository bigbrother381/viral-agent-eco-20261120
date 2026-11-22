"""Anonymous local pipes only. The native form never sends a path, key or command line."""
from itertools import count
import json
import queue
import secrets
import sys
import threading
import time
from pathlib import Path
import uuid

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from pilot import Panel, Engine, Reading, WindowsMeter, GIB

def offline(name,_):
    if name.startswith("socket."):raise PermissionError("simulation hors ligne")
sys.addaudithook(offline)

class FixtureMeter:
    def read(self):
        return Reading(time.monotonic(),2*GIB,10,10,50*GIB,0)
    def close(self):pass

class Commands:
    def __init__(self,gate):
        self.gate=gate
        self.queue=queue.PriorityQueue()
        self.lock=threading.Lock()
        self.generation=0
        self.stop_pending=False
        self.sequence=count()

    def send(self,action,identifier=""):
        urgent=action in ("stop","close")
        with self.lock:
            if urgent:
                self.generation+=1
                with self.gate.intent:
                    if not self.stop_pending:
                        self.gate.pending_stops+=1
                        self.stop_pending=True
                    self.gate.latched.set()
            self.queue.put((0 if urgent else 1,next(self.sequence),self.generation,action,identifier))

    def acknowledged(self,generation):
        with self.lock:
            if generation==self.generation and self.stop_pending:
                with self.gate.intent:
                    self.gate.pending_stops-=1
                    self.stop_pending=False

    def listen(self):
        try:
            for line in sys.stdin:
                if len(line)>256:continue
                parts=line.strip().split(" ",1)
                # A1 : « authorize <PIN> » arrive par le tube anonyme (jamais en argument de commande) ;
                # il n'est ni réaffiché ni journalisé ; sans PIN valide, le moteur ne délivre rien.
                if parts and parts[0] in ("arm","start","confirm","pause","stop","cancel","close","authorize"):
                    self.send(parts[0],parts[1] if len(parts)>1 else "")
                line=parts=None
        finally:self.send("close")

def main():
    test=sys.argv[1:]==["--ui-fixture"]
    if sys.argv[1:] and not test:raise SystemExit(2)
    from quiz_guards import check_path
    check_path(HERE)
    base=HERE/"essais"
    base.mkdir(exist_ok=True)
    check_path(base)
    root=base/(uuid.uuid4().hex if test else "console-locale")
    root.mkdir(exist_ok=True)
    check_path(root)
    for file in root.glob("simulation.sqlite*"):
        check_path(file)
        if file.stat().st_nlink!=1:raise RuntimeError("unexpected journal identity")
    real=None   # A1.2c-2 : mode --ui-fixture -> jamais d'ancres réelles
    if not test:
        import anchors
        anchors.arm_real_anchors()          # armement explicite, mode réel uniquement
        real=anchors.real_anchors(root.name)
    engine=Engine(root,secrets.token_bytes(32),initialize=not (root/"simulation.sqlite").exists(),anchors=real)
    meter=FixtureMeter() if test else WindowsMeter()
    panel=Panel(engine,meter,test)
    bus=Commands(engine.gate)
    threading.Thread(target=bus.listen,daemon=True).start()
    try:
        next_view=0
        while True:
            timeout=max(0,min(.35 if panel.active else 1.,next_view-time.monotonic()))
            try:
                _,_,generation,action,identifier=bus.queue.get(timeout=timeout)
                if action=="close":break
                if generation!=bus.generation:continue
                panel.apply(action,identifier)
                if action=="stop":bus.acknowledged(generation)
                # STOP can arrive during confirmation. The task is synthetic and advances only on tick.
                if generation!=bus.generation:
                    engine.gate.latched.set()
                    continue
                next_view=0
            except queue.Empty:pass
            panel.apply("tick")
            if time.monotonic()>=next_view:
                print(json.dumps(panel.snapshot(),ensure_ascii=True),flush=True)
                next_view=time.monotonic()+1.
    except (BrokenPipeError,OSError):
        engine.gate.latched.set()
    finally:
        try:panel.stop("fermeture-console-fictive")
        finally:
            meter.close()
            engine.close()

if __name__=="__main__":main()

