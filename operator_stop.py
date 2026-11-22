"""Request STOP for one isolated fake controller. This command cannot authorize a resume."""
from pathlib import Path
import re
import sqlite3
import stat
import sys

def request(trial):
    if not re.fullmatch("[0-9a-f]{32}",trial):
        raise ValueError("Unknown trial")
    dbfile = Path(__file__).resolve().parent/"essais"/trial/"simulation.sqlite"
    for part in (dbfile,*dbfile.parents):
        if part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Redirected trial")
    db = sqlite3.connect(dbfile.as_uri()+"?mode=rw",uri=True,timeout=2,isolation_level=None)
    try:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        state,epoch = db.execute("SELECT state,epoch FROM control WHERE id=1").fetchone()
        if state=="RUN":
            db.execute("INSERT OR IGNORE INTO stop_request(epoch,handled) VALUES(?,0)",(epoch,))
        elif state!="STOP":
            raise RuntimeError("Uncertain controller state")
        db.commit()
    finally:
        db.close()
    return state

if __name__=="__main__":
    state = request(sys.argv[1])
    print("Already stopped" if state=="STOP" else "STOP requested; awaiting worker exit confirmation")
