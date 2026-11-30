"""Cross-process shared/exclusive locks for index readers, builders and retention."""
from contextlib import closing, contextmanager, ExitStack
import errno
import os
import re
import sqlite3
import stat
import threading

from ..core.errors import StorageError


# POSIX record locks are process-owned. Closing a separate file descriptor on
# an inode can release another thread's SQLite locks. An observer must only see
# a newly created guard once its provisioning file descriptor has been closed.
_PROVISION = threading.Lock()


class VersionBusy(Exception):
    """An ordinary nonblocking maintenance lock miss, retried by the caller."""


def _guard_path(catalog, key):
    if key not in ("build", "prune") and re.fullmatch("[0-9a-f]{64}", key) is None:
        raise StorageError("catalog_invalid_request")
    directory = catalog.path.parent / "version-locks"
    if directory.resolve() != directory or directory.exists() and not directory.is_dir():
        raise StorageError("catalog_path_invalid")
    return directory / key


def _guard_exists(path):
    try:
        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = path.with_name(path.name + suffix)
            # SQLite can create a rollback journal while another handle
            # checks this guard. Reject redirected files and unexpected modes.
            try:
                info = sidecar.lstat()
            except FileNotFoundError:
                continue
            if suffix != "-journal" or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise StorageError("catalog_path_invalid")
        try:
            with _PROVISION:
                info = path.lstat()
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size:
            raise StorageError("catalog_path_invalid")
        return True
    except OSError:
        raise StorageError("catalog_path_invalid") from None


def _ensure_guard(path, *, readonly_fallback=False):
    if _guard_exists(path):
        return True
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
        with _PROVISION:
            try:
                fd = os.open(path, flags, 0o600)
            except FileExistsError:
                pass  # Another thread or process provisioned the same guard.
            else:
                os.close(fd)
    except OSError as error:
        if readonly_fallback and error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            return _guard_exists(path)
        raise StorageError("catalog_path_invalid") from None
    if not _guard_exists(path):
        raise StorageError("catalog_path_invalid")
    return True


@contextmanager
def _sqlite_lock(path, *, exclusive=False, blocking=True):
    mode = "rw" if exclusive else "ro"
    try:
        connection = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True,
                                     check_same_thread=False, isolation_level=None,
                                     **({} if blocking else {"timeout": 0}))
    except (sqlite3.Error, OSError):
        raise StorageError("catalog_path_invalid") from None
    with closing(connection):
        try:
            connection.execute("BEGIN EXCLUSIVE" if exclusive else "BEGIN")
            # BEGIN is deferred for a reader. Materialize its SHARED lock.
            if not exclusive:
                connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()
        except sqlite3.Error as error:
            if getattr(error, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                if not blocking:
                    raise VersionBusy() from None
                raise StorageError("catalog_busy") from None
            raise StorageError("catalog_read_failed") from None
        yield


@contextmanager
def storage_lock(catalog, key, *, exclusive=False, blocking=True):
    path = _guard_path(catalog, key)
    _ensure_guard(path)
    with _sqlite_lock(path, exclusive=exclusive, blocking=blocking):
        yield


@contextmanager
def reader_lock(catalog, key):
    path = _guard_path(catalog, key)
    with ExitStack() as pins:
        if _ensure_guard(path, readonly_fallback=True):
            pins.enter_context(_sqlite_lock(path))
        else:
            # Old read-only replicas have no writer-provisioned lock files.
            # The first collector creates build before draining existing catalog
            # readers. Recheck build under the catalog pin to close that race.
            build = _guard_path(catalog, "build")
            if _guard_exists(build):
                pins.enter_context(_sqlite_lock(build))
            else:
                pins.enter_context(_sqlite_lock(catalog.path))
                if _guard_exists(build):
                    pins.close()
                    pins.enter_context(_sqlite_lock(build))
        yield


def drain_legacy_readers(catalog):
    # Invoked while exclusively holding the newly provisioned build guard.
    # Later read-only callers use that guard instead of holding the catalog.
    with _sqlite_lock(catalog.path, exclusive=True, blocking=False):
        pass


@contextmanager
def pin_active(catalog):
    if not catalog.path.exists():
        yield None
        return
    with reader_lock(catalog, "build"):
        yield catalog.read()
