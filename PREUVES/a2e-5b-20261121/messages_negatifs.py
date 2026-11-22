import sys, shutil, uuid
from pathlib import Path
sys.path.insert(0, r"C:\dev\viral-agent-eco-20261120")
import quiz_guards as quiz
from test_light import BASE
REAL = Path(r"C:\dev\viral-agent-eco-20261120\essais\console-locale\19505a058e2f471fb90d59693d5a6639\trial.mp4")
tmp = BASE / ("a2e5b-msg-" + uuid.uuid4().hex); tmp.mkdir()
try:
    shutil.copytree(REAL.parents[1] / "approved-frames", tmp / "approved-frames")
    data = REAL.read_bytes(); mid = len(data) // 2
    for label, blob in (("tronquée 60 %", data[:len(data)*6//10]), ("64 Kio écrasés au milieu", data[:mid] + bytes(65536) + data[mid+65536:])):
        mp4 = tmp / "trial.mp4"; mp4.write_bytes(blob)
        try:
            with quiz.pin_poses(tmp / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA) as poses, quiz.locked(mp4) as f:
                quiz.validate_mp4(mp4, f, poses, lambda: None)
            print(label, ": ACCEPTÉE (anomalie)")
        except BaseException as e:
            print(f"{label} : {type(e).__module__}.{type(e).__name__}: {e}")
        mp4.unlink()
finally:
    shutil.rmtree(tmp, True)