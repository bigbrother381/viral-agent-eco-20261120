"""Native decode witness for the Windows job test. Never opens an encoder."""
from pathlib import Path
import sys
import time
import re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from mf_decode import stream
from quiz_guards import locked, local_track

def main():
    folder=Path(sys.argv[1]).resolve(strict=True)
    if (sys.argv[2:]!=["h264-check-decode-fixture"] or folder.parent.parent!=HERE/"essais"
            or not re.fullmatch(r"[0-9a-f]{32}",folder.name) or not (folder/"control-only").is_file()):
        raise SystemExit(71)
    path=folder/"fixture.mp4"
    with locked(path) as opened:
        if local_track(opened)!=b"jpeg":raise SystemExit(71)
        with stream(path) as (fmt,rows):
            if fmt.size!=(16,16):raise SystemExit(71)
            for i,_ in enumerate(rows):
                if i==0:(folder/"decoded-first-frame").touch(exist_ok=False)
                if (folder/"stop.signal").exists():return
                time.sleep(.02)
    (folder/"decoded-all").touch(exist_ok=False)

if __name__=="__main__":main()
