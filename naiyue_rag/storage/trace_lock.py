"""Process-bound ownership of the trace database."""

import errno
import os
from contextlib import contextmanager


class TraceBusy(ValueError):
    def __init__(self):
        super().__init__("trace_busy")


@contextmanager
def writer_lock(path, *, create=True):
    flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    if create:
        flags |= os.O_CREAT
    if path.is_symlink():
        raise ValueError("trace_unsafe_path")
    with os.fdopen(os.open(path, flags, 0o600), "r+b", buffering=0) as file:
        if os.name == "nt":
            import msvcrt

            def acquire():
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            def acquire():
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            acquire()
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise TraceBusy() from None
        yield file


def lock_path(path):
    return path.with_suffix(path.suffix + ".lock")


def live_owner(path):
    guard = lock_path(path)
    try:
        with writer_lock(guard, create=False):
            return None
    except FileNotFoundError:
        return None
    except TraceBusy:
        with guard.open("rb") as stream:
            stream.seek(1)
            return stream.read(32).decode("ascii")
