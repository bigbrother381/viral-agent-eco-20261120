"""CANDIDATE: durable PIN staging. Call under the existing controller's exclusive ownership.
No cleartext PIN, no external paths, no network. The SQLite registry decides which
staged bytes may be promoted; this module never authorizes an operation.
"""
import hashlib
import json
import os
from pathlib import Path
import stat


class PinTransactionError(RuntimeError):
    pass


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _valid_sha(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in '0123456789abcdef' for c in value))


def _validate_registry(existed, expected_sha):
    if (type(existed) is not int or existed not in (0, 1)
            or (existed == 1 and not _valid_sha(expected_sha))
            or (existed == 0 and expected_sha is not None)):
        raise PinTransactionError('PIN registry invalid')


def _registry(engine):
    with engine.gate.connection() as db:
        row = db.execute('SELECT existed,store_sha FROM pin_registry WHERE id=1').fetchone()
    if row is None:
        raise PinTransactionError('PIN registry absent')
    existed, expected_sha = row
    _validate_registry(existed, expected_sha)
    return existed, expected_sha


def _pending(path):
    path = Path(path)
    return path.with_name(path.name + '.pending')


def _read(path):
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or getattr(st, 'st_file_attributes', 0) & 0x400:
        raise PinTransactionError('PIN store: unexpected file type')
    if st.st_size > 4096:
        raise PinTransactionError('PIN store: unexpected size')
    data = path.read_bytes()
    if len(data) > 4096:
        raise PinTransactionError('PIN store: unexpected size')
    return data


def _sync_parent(path):
    # POSIX directory durability. Windows power-loss durability still requires
    # native filesystem tests; do not claim that os.replace guarantees it.
    if os.name != 'nt':
        fd = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def stage(path, record, *, replace=False):
    """Create a fresh pending file, fsync bytes, return digest for the SQL transaction.
    Never overwrite the final file or an existing pending file.
    """
    path = Path(path)
    if not replace and _read(path) is not None:
        raise FileExistsError('PIN store already exists')
    # Allow replacement of missing/corrupt regular files in an authorized recovery;
    # refuse reparse points and special files rather than following them.
    if replace:
        _read(path)
    pending = _pending(path)
    data = json.dumps(record).encode('ascii')
    if len(data) > 4096:
        raise PinTransactionError('PIN store: unexpected size')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    _sync_parent(path)
    return _sha(data)


def _rollback_state_matches(path, existed, expected_sha):
    current = _read(path)
    if existed == 0:
        return current is None
    return current is not None and _sha(current) == expected_sha


def _unlink_matching(pending, digest):
    data = _read(pending)
    if data is None or _sha(data) != digest:
        raise PinTransactionError('PIN staging changed before removal')
    pending.unlink()
    _sync_parent(pending)


def abort_pending(engine, staged_sha):
    """G2: after a SQL rollback, remove only this attempt's exact staged bytes.

    The caller must retain the SHA returned by stage(). A missing file is an
    idempotent no-op. A committed or ambiguous state is never removed.
    """
    if not _valid_sha(staged_sha):
        raise PinTransactionError('PIN staged SHA invalid')
    existed, expected_sha = _registry(engine)
    path = Path(engine.pin_store)
    pending = _pending(path)
    data = _read(pending)
    if data is None:
        return 'unchanged'
    digest = _sha(data)
    if digest != staged_sha or digest == expected_sha or not _rollback_state_matches(path, existed, expected_sha):
        raise PinTransactionError('PIN abort ambiguous; manual review required')
    _unlink_matching(pending, digest)
    return 'discarded'


def discard_stale_pending(engine, confirmed_pending_sha, *, on_incident):
    """G1: explicit, audited removal of a rolled-back staging file.

    Never call automatically at startup. The operator must confirm the pending
    SHA independently; the final file must still match the committed registry.
    The callback receives only event names and SHA-256 digests, never contents.
    """
    if not _valid_sha(confirmed_pending_sha) or not callable(on_incident):
        raise PinTransactionError('PIN discard requires confirmed SHA and incident logger')
    existed, expected_sha = _registry(engine)
    path = Path(engine.pin_store)
    pending = _pending(path)
    data = _read(pending)
    if data is None:
        return 'unchanged'
    digest = _sha(data)
    if (digest != confirmed_pending_sha or digest == expected_sha
            or not _rollback_state_matches(path, existed, expected_sha)):
        raise PinTransactionError('PIN stale staging ambiguous; manual review required')
    on_incident('stale_pending_discard_requested', digest)
    _unlink_matching(pending, digest)
    on_incident('stale_pending_discarded', digest)
    return 'discarded'


def reconcile(path, existed, expected_sha, *, previous_sha=None, on_incident=None):
    """Reconcile only a program-owned pending file under exclusive ownership.
    A mismatch never authorizes a PIN. The caller must check security anchors
    before startup reconciliation and must retain the existing pin_store guard.
    Returns unchanged, published, or discarded; raises on ambiguous states.
    G3 compares the current final file with previous_sha when supplied. A
    previous SHA is not persisted by this prototype, so startup recovery after
    a crash cannot make that comparison; integration must resolve that limit.
    """
    path = Path(path)
    pending = _pending(path)
    _validate_registry(existed, expected_sha)
    if previous_sha is not None and not _valid_sha(previous_sha):
        raise PinTransactionError('PIN previous SHA invalid')
    if previous_sha is not None and not callable(on_incident):
        raise PinTransactionError('PIN previous SHA requires incident logger')
    data = _read(pending)
    if data is None:
        return 'unchanged'
    current = _read(path)
    if existed == 1 and _sha(data) == expected_sha:
        if current is not None and _sha(current) == expected_sha:
            _unlink_matching(pending, expected_sha)
            return 'discarded'
        if current is not None:
            if previous_sha is None:
                raise PinTransactionError('PIN previous SHA unavailable; manual review required')
            if _sha(current) != previous_sha:
                on_incident('published_over_mismatch', _sha(current))
                raise PinTransactionError('PIN final file differs from previous SHA')
        os.replace(pending, path)
        _sync_parent(path)
        if _sha(_read(path)) != expected_sha:
            raise PinTransactionError('PIN publication not confirmed')
        return 'published'
    # G1: a rolled-back pending is left in place until G2 can identify this
    # attempt, or an explicit human-approved G1 operation confirms its SHA.
    if _rollback_state_matches(path, existed, expected_sha):
        raise PinTransactionError('PIN stale staging requires explicit review')
    raise PinTransactionError('PIN staging inconsistent; manual review required')


def reconcile_registry(engine, *, required=False, previous_sha=None, on_incident=None):
    """Reconcile against the committed registry and its durable previous SHA."""
    existed, expected = _registry(engine)
    with engine.gate.connection() as db:
        columns = {row[1] for row in db.execute('PRAGMA table_info(pin_registry)')}
        if 'previous_store_sha' not in columns:
            raise PinTransactionError('PIN previous SHA migration missing')
        row = db.execute('SELECT previous_store_sha FROM pin_registry WHERE id=1').fetchone()
    if row is None:
        raise PinTransactionError('PIN registry absent')
    persisted = row[0]
    if persisted is not None and not _valid_sha(persisted):
        raise PinTransactionError('PIN persisted previous SHA invalid')
    if previous_sha is not None and persisted != previous_sha:
        raise PinTransactionError('PIN previous SHA changed during transaction')
    effective_previous = previous_sha if previous_sha is not None else persisted
    result = reconcile(engine.pin_store, existed, expected,
                       previous_sha=effective_previous, on_incident=on_incident)
    if required:
        data = _read(Path(engine.pin_store))
        if existed != 1 or data is None or _sha(data) != expected:
            raise PinTransactionError('PIN publication not confirmed')
    return result
