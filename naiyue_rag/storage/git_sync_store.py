"""Local SQLite state for Git sync, separate from the live index catalog."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import stat

ACTIVE = ("accepted", "running", "publishing")
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS jobs
       (id TEXT PRIMARY KEY, state TEXT NOT NULL, data TEXT NOT NULL)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS one_active_sync ON jobs ((1))
       WHERE state IN ('accepted', 'running', 'publishing')""",
    "CREATE TABLE IF NOT EXISTS sync_state (name TEXT PRIMARY KEY, data TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS hosts (id TEXT PRIMARY KEY, identity TEXT NOT NULL)",
)


class SyncError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class SyncStore:
    def __init__(self, directory):
        self.directory = Path(os.path.abspath(directory))
        self.path = self.directory / "git-sync.sqlite3"
        self.lock = self.directory / "git-sync.lock"
        if any(part.is_symlink() for part in (self.directory, *self.directory.parents)):
            raise SyncError("sync_storage_invalid")
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise SyncError("sync_schema_unsupported")
            if version == 0:
                for statement in _SCHEMA:
                    db.execute(statement)
                db.execute("PRAGMA user_version=1")

    @contextmanager
    def transaction(self, *, write=True, timeout=2):
        for path in (self.path, *(self.path.with_name(self.path.name + suffix)
                                  for suffix in ("-journal", "-wal", "-shm"))):
            # SQLite may create or remove its sidecars between transactions.
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode):
                raise SyncError("sync_storage_invalid")
        try:
            uri = self.path.as_uri() + ("?mode=rw" if write else "?mode=ro")
            with closing(sqlite3.connect(uri, uri=True, timeout=timeout, isolation_level=None)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                if write:
                    db.execute("PRAGMA synchronous=FULL")
                    db.execute("BEGIN IMMEDIATE")
                yield db
                if write:
                    db.execute("COMMIT")
        except sqlite3.Error as exc:
            code = getattr(exc, "sqlite_errorcode", 0) & 255
            raise SyncError("sync_admission_busy" if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
                            else "sync_storage_failed") from None

    @staticmethod
    def job(db, job_id=None):
        if job_id is None:
            row = db.execute("SELECT id,state,data FROM jobs WHERE state IN (?,?,?)", ACTIVE).fetchone()
        else:
            row = db.execute("SELECT id,state,data FROM jobs WHERE id=?", (job_id,)).fetchone()
        return None if row is None else {"job_id": row[0], "state": row[1], **json.loads(row[2])}

    @staticmethod
    def save_job(db, row):
        data = {key: value for key, value in row.items() if key not in {"job_id", "state"}}
        db.execute("INSERT INTO jobs VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,data=excluded.data",
                   (row["job_id"], row["state"], json.dumps(data, ensure_ascii=False)))

    @staticmethod
    def get(db, name):
        row = db.execute("SELECT data FROM sync_state WHERE name=?", (name,)).fetchone()
        return None if row is None else json.loads(row[0])

    @staticmethod
    def put(db, name, value):
        db.execute("INSERT INTO sync_state VALUES(?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data",
                   (name, json.dumps(value, ensure_ascii=False)))
