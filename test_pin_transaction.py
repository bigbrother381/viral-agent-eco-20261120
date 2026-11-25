import hashlib
import json
import os
import stat
from pathlib import Path
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import pin_transaction as p

# Fictitious records only: no personal PIN, no real installation, no anchors.
OLD = {'version': 1, 'fixture': 'old'}
NEW = {'version': 1, 'fixture': 'new'}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

class TestPinTransaction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pin = self.root / 'owner_pin.json'
        self.pending = self.root / 'owner_pin.json.pending'
        self.dbpath = self.root / 'state.sqlite'
        self.db = sqlite3.connect(self.dbpath)
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE pin_registry(id INTEGER PRIMARY KEY, existed INTEGER, store_sha TEXT, previous_store_sha TEXT DEFAULT NULL)')
        self.db.execute('INSERT INTO pin_registry VALUES(1,0,NULL,NULL)')
        self.db.commit()
    def initial(self):
        self.pin.write_text(json.dumps(OLD), encoding='ascii')
        self.db.execute('UPDATE pin_registry SET existed=1, store_sha=?', (digest(self.pin),))
        self.db.commit()
    def stage(self, replace=True):
        sha = p.stage(self.pin, NEW, replace=replace)
        previous = self.db.execute('SELECT store_sha FROM pin_registry WHERE id=1').fetchone()[0]
        self.db.execute('UPDATE pin_registry SET existed=1, store_sha=?, previous_store_sha=?', (sha, previous))
        return sha
    def reboot(self):
        # Close and reopen actual on-disk SQLite: an open transaction rolls back.
        self.db.close()
        self.db = sqlite3.connect(self.dbpath)
        self.addCleanup(self.db.close)
    def reconcile(self, **kwargs):
        if 'previous_sha' not in kwargs:
            previous = self.db.execute('SELECT previous_store_sha FROM pin_registry').fetchone()[0]
            if previous is not None:
                kwargs['previous_sha'] = previous
                kwargs.setdefault('on_incident', lambda *_: None)
        return p.reconcile(self.pin, *self.db.execute('SELECT existed,store_sha FROM pin_registry').fetchone(), **kwargs)
    def engine(self):
        @contextmanager
        def connection():
            yield self.db
        return SimpleNamespace(pin_store=self.pin, gate=SimpleNamespace(connection=connection))
    def test_original_gap_reproduced(self):
        self.initial(); self.pin.write_text(json.dumps(NEW), encoding='ascii')
        self.db.execute('UPDATE pin_registry SET store_sha=?', (digest(self.pin),))
        self.reboot()
        self.assertNotEqual(digest(self.pin), self.db.execute('SELECT store_sha FROM pin_registry').fetchone()[0])
    def test_replace_before_commit(self):
        self.initial(); staged_sha = self.stage(); self.reboot()
        with self.assertRaises(p.PinTransactionError): self.reconcile()
        self.assertEqual(p.abort_pending(self.engine(), staged_sha), 'discarded')
        self.assertEqual(json.loads(self.pin.read_text()), OLD)
    def test_replace_after_commit(self):
        self.initial(); self.stage(); self.db.commit(); self.reboot()
        self.assertEqual(self.reconcile(), 'published'); self.assertEqual(json.loads(self.pin.read_text()), NEW)
        self.assertEqual(self.reconcile(), 'unchanged')
    def test_install_before_commit(self):
        staged_sha = self.stage(False); self.reboot()
        with self.assertRaises(p.PinTransactionError): self.reconcile()
        self.assertEqual(p.abort_pending(self.engine(), staged_sha), 'discarded')
        self.assertFalse(self.pin.exists())
    def test_install_after_commit(self):
        self.stage(False); self.db.commit(); self.reboot(); self.assertEqual(self.reconcile(), 'published')
    def test_missing_pin_recovery_after_commit(self):
        self.initial(); self.pin.unlink(); self.stage(); self.db.commit(); self.reboot(); self.assertEqual(self.reconcile(), 'published')
    def test_missing_pin_recovery_before_commit_fails_closed(self):
        self.initial(); self.pin.unlink(); self.stage(); self.reboot()
        with self.assertRaises(p.PinTransactionError): self.reconcile()
        self.assertFalse(self.pin.exists()); self.assertTrue(self.pending.exists())
    def test_replace_failed_retry(self):
        self.initial(); self.stage(); self.db.commit()
        with patch.object(p.os, 'replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError): self.reconcile()
        self.assertEqual(json.loads(self.pin.read_text()), OLD); self.assertTrue(self.pending.exists())
        self.reboot(); self.assertEqual(self.reconcile(), 'published')
    def test_tampered_pending_not_promoted(self):
        self.initial(); self.stage(); self.db.commit(); self.pending.write_text('tampered'); self.reboot()
        with self.assertRaises(p.PinTransactionError): self.reconcile()
        self.assertEqual(json.loads(self.pin.read_text()), OLD)
    def test_tampered_final_and_rolled_back_pending_block(self):
        self.initial(); self.stage(); self.reboot(); self.pin.write_text('tampered')
        with self.assertRaises(p.PinTransactionError): self.reconcile()
    def test_existing_stage_never_overwritten(self):
        self.initial(); self.stage(); before = self.pending.read_bytes()
        with self.assertRaises(FileExistsError): p.stage(self.pin, OLD, replace=True)
        self.assertEqual(self.pending.read_bytes(), before)
    def test_existing_pin_never_overwritten_by_set(self):
        self.initial()
        with self.assertRaises(FileExistsError): p.stage(self.pin, NEW)
        self.assertFalse(self.pending.exists())
    def test_symlink_refused(self):
        self.initial(); target=self.root/'foreign'; target.write_text('untouched')
        try:
            self.pending.symlink_to(target)
        except OSError as error:
            if getattr(error, 'winerror', None) != 1314:
                raise
            # This Windows account lacks the symlink privilege. Exercise the
            # lstat rejection branch without claiming a native symlink test.
            fake_link = SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_nlink=1,
                                        st_file_attributes=0, st_size=8)
            with patch.object(Path, 'lstat', return_value=fake_link):
                with self.assertRaises(p.PinTransactionError): self.reconcile()
        else:
            with self.assertRaises(p.PinTransactionError): self.reconcile()
        self.assertEqual(target.read_text(), 'untouched')
    def test_hardlink_refused(self):
        self.initial(); target=self.root/'foreign'; target.write_text('untouched'); os.link(target,self.pending)
        with self.assertRaises(p.PinTransactionError): self.reconcile()
        self.assertEqual(target.read_text(), 'untouched')
    def test_invalid_registry_refused(self):
        self.initial(); self.stage(); self.db.commit()
        with self.assertRaises(p.PinTransactionError): p.reconcile(self.pin,1,'bad')
    def test_already_published_duplicate_pending(self):
        self.initial(); self.stage(); self.db.commit(); self.pin.write_bytes(self.pending.read_bytes())
        self.assertEqual(self.reconcile(),'discarded'); self.assertEqual(json.loads(self.pin.read_text()),NEW)

    def abrupt(self, commit):
        script = """import os, sqlite3, sys
from pathlib import Path
import pin_transaction as p
pin, dbpath, commit = sys.argv[1:]
db = sqlite3.connect(dbpath)
old = db.execute('SELECT store_sha FROM pin_registry').fetchone()[0]
sha = p.stage(Path(pin), {'version': 1, 'fixture': 'new'}, replace=True)
db.execute('UPDATE pin_registry SET existed=1,store_sha=?,previous_store_sha=?', (sha,old))
if commit == 'yes': db.commit()
os._exit(73)
"""
        result = subprocess.run([sys.executable,'-c',script,str(self.pin),str(self.dbpath),'yes' if commit else 'no'], cwd=Path(__file__).parent, capture_output=True, timeout=10)
        self.assertEqual(result.returncode,73)
        self.reboot()
    def test_abrupt_process_exit_before_commit(self):
        self.initial(); self.abrupt(False)
        with self.assertRaises(p.PinTransactionError): self.reconcile()
        events=[]
        self.assertEqual(p.discard_stale_pending(self.engine(), digest(self.pending),
                         on_incident=lambda kind, sha: events.append((kind, sha))), 'discarded')
        self.assertEqual(events[-1][0], 'stale_pending_discarded')
        self.assertEqual(json.loads(self.pin.read_text()),OLD)
    def test_abrupt_process_exit_after_commit(self):
        self.initial(); self.abrupt(True); self.assertEqual(self.reconcile(),'published'); self.assertEqual(json.loads(self.pin.read_text()),NEW)
    def test_required_publish_missing_stage(self):
        self.initial(); self.stage(); self.db.commit(); self.pending.unlink()
        @contextmanager
        def connection():
            yield self.db
        engine = SimpleNamespace(pin_store=self.pin,gate=SimpleNamespace(connection=connection))
        with self.assertRaises(p.PinTransactionError): p.reconcile_registry(engine,required=True)
    def test_required_publish_success(self):
        self.initial(); self.stage(); self.db.commit()
        @contextmanager
        def connection():
            yield self.db
        engine = SimpleNamespace(pin_store=self.pin,gate=SimpleNamespace(connection=connection))
        self.assertEqual(p.reconcile_registry(engine,required=True,on_incident=lambda *_: None),'published')
        self.assertEqual(p.reconcile_registry(engine,required=True,on_incident=lambda *_: None),'unchanged')

    # G1: explicit disposal is allowed only for a verified rolled-back stage.
    def test_g1_explicit_replace_rollback(self):
        self.initial(); self.stage(); self.reboot()
        events=[]
        self.assertEqual(p.discard_stale_pending(self.engine(), digest(self.pending),
                         on_incident=lambda kind, sha: events.append((kind, sha))), 'discarded')
        self.assertEqual([kind for kind, _ in events],
                         ['stale_pending_discard_requested', 'stale_pending_discarded'])
        self.assertEqual(json.loads(self.pin.read_text()), OLD)

    def test_g1_double_call(self):
        self.initial(); self.stage(); self.reboot()
        sha=digest(self.pending); events=[]
        callback=lambda kind, value: events.append((kind,value))
        self.assertEqual(p.discard_stale_pending(self.engine(),sha,on_incident=callback),'discarded')
        self.assertEqual(p.discard_stale_pending(self.engine(),sha,on_incident=callback),'unchanged')
        self.assertEqual(len(events),2)

    def test_g1_inverse_p1_missing_final_refused(self):
        self.initial(); self.stage(); self.reboot(); self.pin.unlink()
        sha=digest(self.pending)
        with self.assertRaises(p.PinTransactionError):
            p.discard_stale_pending(self.engine(),sha,on_incident=lambda *_: None)
        self.assertTrue(self.pending.exists())

    def test_g1_inverse_p1_modified_final_refused(self):
        self.initial(); self.stage(); self.reboot(); self.pin.write_text('changed')
        with self.assertRaises(p.PinTransactionError):
            p.discard_stale_pending(self.engine(),digest(self.pending),on_incident=lambda *_: None)
        self.assertTrue(self.pending.exists())

    def test_g1_wrong_confirmation_refused(self):
        self.initial(); self.stage(); self.reboot()
        with self.assertRaises(p.PinTransactionError):
            p.discard_stale_pending(self.engine(),'0'*64,on_incident=lambda *_: None)
        self.assertTrue(self.pending.exists())

    def test_g1_committed_pending_refused(self):
        self.initial(); self.stage(); self.db.commit()
        with self.assertRaises(p.PinTransactionError):
            p.discard_stale_pending(self.engine(),digest(self.pending),on_incident=lambda *_: None)
        self.assertTrue(self.pending.exists())

    def test_g1_requires_logger(self):
        self.initial(); self.stage(); self.reboot()
        with self.assertRaises(p.PinTransactionError):
            p.discard_stale_pending(self.engine(),digest(self.pending),on_incident=None)
        self.assertTrue(self.pending.exists())

    def test_g1_logger_failure_preserves_pending(self):
        self.initial(); self.stage(); self.reboot()
        def fail(*_):
            raise RuntimeError('fixture log unavailable')
        with self.assertRaises(RuntimeError):
            p.discard_stale_pending(self.engine(),digest(self.pending),on_incident=fail)
        self.assertTrue(self.pending.exists())

    def test_g1_pending_changed_after_approval_refused(self):
        self.initial(); self.stage(); self.reboot()
        sha=digest(self.pending); events=[]
        def callback(kind, value):
            events.append((kind,value))
            if kind == 'stale_pending_discard_requested':
                self.pending.write_text('changed')
        with self.assertRaises(p.PinTransactionError):
            p.discard_stale_pending(self.engine(),sha,on_incident=callback)
        self.assertTrue(self.pending.exists())
        self.assertEqual([kind for kind, _ in events],['stale_pending_discard_requested'])

    def test_g1_initial_install_rollback(self):
        self.stage(False); self.reboot()
        self.assertEqual(p.discard_stale_pending(self.engine(),digest(self.pending),
                         on_incident=lambda *_: None),'discarded')
        self.assertFalse(self.pin.exists())

    # G2: rollback cleanup is tied to the exact stage SHA from this attempt.
    def test_g2_abort_replace_allows_retry(self):
        self.initial(); sha=self.stage(); self.reboot()
        self.assertEqual(p.abort_pending(self.engine(),sha),'discarded')
        self.assertEqual(p.stage(self.pin,NEW,replace=True),sha)

    def test_g2_abort_set_allows_retry(self):
        sha=self.stage(False); self.reboot()
        self.assertEqual(p.abort_pending(self.engine(),sha),'discarded')
        self.assertEqual(p.stage(self.pin,NEW),sha)

    def test_g2_wrong_sha_refused(self):
        self.initial(); self.stage(); self.reboot()
        with self.assertRaises(p.PinTransactionError): p.abort_pending(self.engine(),'0'*64)
        self.assertTrue(self.pending.exists())

    def test_g2_committed_stage_refused(self):
        self.initial(); sha=self.stage(); self.db.commit()
        with self.assertRaises(p.PinTransactionError): p.abort_pending(self.engine(),sha)
        self.assertTrue(self.pending.exists())

    def test_g2_modified_pending_refused(self):
        self.initial(); sha=self.stage(); self.reboot(); self.pending.write_text('changed')
        with self.assertRaises(p.PinTransactionError): p.abort_pending(self.engine(),sha)
        self.assertTrue(self.pending.exists())

    def test_g2_missing_final_refused(self):
        self.initial(); sha=self.stage(); self.reboot(); self.pin.unlink()
        with self.assertRaises(p.PinTransactionError): p.abort_pending(self.engine(),sha)
        self.assertTrue(self.pending.exists())

    def test_g2_second_call_is_unchanged(self):
        self.initial(); sha=self.stage(); self.reboot()
        self.assertEqual(p.abort_pending(self.engine(),sha),'discarded')
        self.assertEqual(p.abort_pending(self.engine(),sha),'unchanged')

    def test_g2_invalid_sha_refused(self):
        self.initial(); self.stage(); self.reboot()
        with self.assertRaises(p.PinTransactionError): p.abort_pending(self.engine(),'bad')
        self.assertTrue(self.pending.exists())

    # G3: an in-flight previous SHA prevents replacing an unexpected final file.
    def test_g3_matching_previous_publishes(self):
        self.initial(); previous=digest(self.pin); self.stage(); self.db.commit(); events=[]
        self.assertEqual(self.reconcile(previous_sha=previous,
                         on_incident=lambda kind, sha: events.append((kind,sha))),'published')
        self.assertEqual(events,[])
        self.assertEqual(json.loads(self.pin.read_text()),NEW)

    def test_g3_published_over_mismatch_incident(self):
        self.initial(); previous=digest(self.pin); self.stage(); self.db.commit()
        self.pin.write_text('unexpected'); actual=digest(self.pin); events=[]
        with self.assertRaises(p.PinTransactionError):
            self.reconcile(previous_sha=previous,
                           on_incident=lambda kind, sha: events.append((kind,sha)))
        self.assertEqual(events,[('published_over_mismatch',actual)])
        self.assertEqual(self.pin.read_text(),'unexpected')
        self.assertTrue(self.pending.exists())

    def test_g3_missing_logger_refused(self):
        self.initial(); previous=digest(self.pin); self.stage(); self.db.commit()
        with self.assertRaises(p.PinTransactionError):
            self.reconcile(previous_sha=previous)
        self.assertTrue(self.pending.exists())

    def test_g3_invalid_previous_sha_refused(self):
        self.initial(); self.stage(); self.db.commit()
        with self.assertRaises(p.PinTransactionError):
            self.reconcile(previous_sha='bad',on_incident=lambda *_: None)
        self.assertTrue(self.pending.exists())

    def test_g3_missing_final_can_publish_committed_stage(self):
        self.initial(); previous=digest(self.pin); self.pin.unlink()
        self.stage(); self.db.commit()
        self.assertEqual(self.reconcile(previous_sha=previous,on_incident=lambda *_: None),'published')
        self.assertEqual(json.loads(self.pin.read_text()),NEW)

    def test_g3_registry_wrapper_forwards_previous(self):
        self.initial(); previous=digest(self.pin); self.stage(); self.db.commit()
        self.assertEqual(p.reconcile_registry(self.engine(),required=True,previous_sha=previous,
                         on_incident=lambda *_: None),'published')

    def test_stage_oversized_record_refused_before_write(self):
        with self.assertRaises(p.PinTransactionError):
            p.stage(self.pin,{'fixture':'x'*5000})
        self.assertFalse(self.pending.exists())

if __name__ == '__main__': unittest.main(verbosity=2)
