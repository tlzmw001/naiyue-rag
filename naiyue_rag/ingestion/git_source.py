"""Read a configured Git commit without changing the checkout."""
from contextlib import contextmanager
import logging
import os
from pathlib import PurePosixPath, PureWindowsPath
import re
import signal
import subprocess
import tempfile
import time

from ..core.evaluation_boundary import EVALUATION_MARKER, MATERIALS_MARKER
from ..storage.git_sync_store import SyncError

LOGGER = logging.getLogger(__name__)


class GitSource:
    def __init__(self, settings, timeout, storage):
        self.settings = settings
        self.timeout = timeout
        self.max_file_bytes = storage.max_file_bytes
        self.max_documents = storage.max_documents
        self.max_manifest_bytes = storage.max_bundle_bytes

    def _git(self, job, limit, *args, cleanup=False):
        if job.stop.is_set() and not cleanup:
            raise SyncError("sync_interrupted")
        env = {key: value for key, value in os.environ.items() if key not in {
            "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
        }}
        env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
        command = ["git", "--literal-pathspecs", "-c", "protocol.ext.allow=never",
                   "-C", self.settings.repository_path, *args]
        try:
            with tempfile.TemporaryFile() as output, subprocess.Popen(
                    command, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                    env=env, start_new_session=os.name != "nt") as proc:
                deadline = time.monotonic() + self.timeout
                try:
                    while proc.poll() is None:
                        if job.stop.is_set() and not cleanup:
                            raise SyncError("sync_interrupted")
                        if time.monotonic() >= deadline:
                            raise SyncError("sync_git_timeout")
                        if os.fstat(output.fileno()).st_size > limit:
                            raise SyncError("sync_git_output_limit")
                        try:
                            proc.wait(timeout=0.1)
                        except subprocess.TimeoutExpired:
                            continue
                finally:
                    if proc.poll() is None:
                        if os.name == "nt":
                            proc.kill()
                        else:
                            try:
                                os.killpg(proc.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                        proc.wait()
                if proc.returncode:
                    raise SyncError("sync_git_failed")
                output.seek(0)
                data = output.read(limit + 1)
                if len(data) > limit:
                    raise SyncError("sync_git_output_limit")
                return data
        except OSError:
            raise SyncError("sync_git_unavailable") from None

    @contextmanager
    def snapshot(self, job, remote_url):
        ref = f"refs/naiyue-rag/sync/{job.id}"
        try:
            started = time.monotonic()
            self._git(job, 65536, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=",
                      "--no-recurse-submodules", "--", self.settings.remote,
                      f"refs/heads/{self.settings.branch}:{ref}")
            sha = self._git(job, 128, "rev-parse", "--verify", ref + "^{commit}").decode("ascii").strip()
            if remote_url != self.remote_url(job):
                raise SyncError("sync_source_conflict")
            if re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", sha) is None:
                raise SyncError("sync_git_invalid_commit")
            job.update(target_commit=sha, stage="compare", fetch_seconds=time.monotonic()-started)
            yield sha
        finally:
            try:
                self._git(job, 1024, "update-ref", "-d", ref, cleanup=True)
            except SyncError as exc:
                LOGGER.warning("git_sync_ref_cleanup_failed code=%s", exc.code)

    def remote_url(self, job):
        return self._git(job, 65536, "remote", "get-url", "--", self.settings.remote)

    def _tree_exists(self, job, sha, directory):
        root = self._git(job, self.max_manifest_bytes, "ls-tree", "-z", "--full-tree", sha, "--", directory)
        if root and not root.startswith(b"040000 tree "):
            raise SyncError("sync_source_invalid")
        return bool(root)

    def manifest(self, job, sha, *, tracked):
        directory = self.settings.source_directory
        if directory != ".":
            # A failed enumeration is an error. A missing established directory is a valid deletion.
            if not self._tree_exists(job, sha, directory):
                for parent in PurePosixPath(directory).parents:
                    if parent != PurePosixPath(".") and self._tree_exists(job, sha, parent.as_posix()):
                        break
                if tracked:
                    return {}
                raise SyncError("sync_source_missing")
        if directory != ".":
            selected = PurePosixPath(directory)
            blocked = [str(parent / marker) for parent in selected.parents
                       for marker in (EVALUATION_MARKER, MATERIALS_MARKER)
                       if marker == EVALUATION_MARKER or not selected.is_relative_to(parent / "knowledge")]
            if self._git(job, self.max_manifest_bytes, "ls-tree", "-z", "--full-tree", sha, "--", *blocked):
                return {}
        command = ["ls-tree", "-r", "-z", "--full-tree", sha]
        if directory != ".":
            command.extend(("--", directory))
        data = self._git(job, self.max_manifest_bytes, *command)
        entries = {}
        folded = set()
        try:
            tree_entries = [entry.split(b"\t", 1) for entry in data.split(b"\0")[:-1]]
            markers = {name.encode("ascii") for name in (EVALUATION_MARKER, MATERIALS_MARKER)}
            excluded = {raw_path.rpartition(b"/")[0] for _, raw_path in tree_entries
                        if raw_path.rpartition(b"/")[2] in markers}
            for header, raw_path in tree_entries:
                if excluded and any(prefix in excluded for prefix in
                                    (b"", *(raw_path[:i] for i, c in enumerate(raw_path) if c == 47))):
                    continue
                basename = raw_path.rsplit(b"/", 1)[-1]
                if len(basename) <= 3 or not basename.lower().endswith(b".md"):
                    continue
                mode, kind, oid = header.decode("ascii").split()
                name = raw_path.decode("utf-8")
                relative = name if directory == "." else name.removeprefix(directory + "/")
                if directory != "." and relative == name:
                    raise ValueError()
                path = PurePosixPath(relative)
                if path.suffix.lower() != ".md":
                    continue
                if (kind != "blob" or mode not in ("100644", "100755") or path.is_absolute() or
                        PureWindowsPath(relative).drive or "\\" in relative or ":" in relative or
                        ".." in path.parts or path.as_posix() != relative or
                        any(ord(c) < 32 or ord(c) == 127 for c in relative) or
                        relative.casefold() in folded or len(entries) >= self.max_documents):
                    raise ValueError()
                folded.add(relative.casefold())
                entries[relative] = oid
        except (UnicodeError, ValueError):
            raise SyncError("sync_source_invalid") from None
        return dict(sorted(entries.items()))

    def blob(self, job, oid):
        return self._git(job, self.max_file_bytes, "cat-file", "blob", oid)
