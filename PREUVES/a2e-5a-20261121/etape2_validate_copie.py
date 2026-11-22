"""A2e-5a étape 2 : appel de quiz_guards.validate_mp4 SANS MODIFICATION sur une COPIE (même chemin que
encode-block-puzzle.validation_entry : pin_poses -> locked -> validate_mp4), message InvalidMedia exact + trace.
Usage : python -IBS -X utf8 etape2_validate_copie.py <dossier temporaire>"""
import sys, traceback
from pathlib import Path
COPY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(COPY))
import quiz_guards as quiz

tmp = Path(sys.argv[1]).resolve(strict=True)
folder = tmp / "19505a058e2f471fb90d59693d5a6639"
def checkpoint():                                   # identique à validation_entry
    if (folder / "stop.signal").exists():
        raise InterruptedError("validation stopped")
try:
    checkpoint()
    with quiz.pin_poses(tmp / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA) as poses:
        target = folder / "trial.mp4"
        with quiz.locked(target) as opened:
            proof = quiz.validate_mp4(target, opened, poses, checkpoint)
    print("VALIDE :", proof)
except BaseException as error:
    print(f"EXCEPTION : {type(error).__module__}.{type(error).__name__}: {error}")
    print("(validation_entry : (OSError, ValueError, KeyError) -> SystemExit(71) = OUTPUT_NOT_VALIDATED)")
    traceback.print_exc(file=sys.stdout)
