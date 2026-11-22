"""Small offline process and descendant. Writes marker files only."""
import os
from pathlib import Path
import subprocess
import sys
import time

def main():
    folder = Path(sys.argv[1]).resolve(strict=True)
    base = Path(__file__).resolve().parent / "essais"
    if not folder.is_relative_to(base) or not (folder / "synthetic-only").is_file():
        raise ValueError("Fixture path required")
    mode = sys.argv[2]
    child = sys.argv[3:] == ["child"]
    # Explicit, offline fault injections: no media or platform involved.
    if mode in ("fault-exit","fault-incomplete","fault-security"):
        if mode=="fault-incomplete":
            return
        raise SystemExit(70 if mode=="fault-exit" else 77)
    if not child:
        proc = subprocess.Popen([sys.executable, "-IBS", __file__, str(folder), mode, "child"],
                                close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW)
    marker = "child" if child else "parent"
    with (folder / (marker + ".pid")).open("x") as f:
        f.write(str(os.getpid()))
    deadline = time.monotonic() + (0.1 if mode == "short" else 45)
    while time.monotonic() < deadline:
        if mode != "unresponsive" and (folder / "stop.signal").is_file():
            break
        time.sleep(0.02)
    if not child:
        proc.wait(timeout=5)
    (folder / (marker + ".finished")).touch(exist_ok=False)

if __name__ == "__main__":
    main()
