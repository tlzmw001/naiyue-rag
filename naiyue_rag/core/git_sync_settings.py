"""Configuration for an optional Git-managed Markdown source."""
from dataclasses import dataclass, asdict, replace
from datetime import timedelta
import math
from pathlib import PurePosixPath, PureWindowsPath
import re

from .application_paths import resolve_application_path


@dataclass(frozen=True)
class GitSyncSettings:
    repository_path: str
    remote: str
    branch: str
    source_directory: str
    interval_days: int = 0
    git_timeout_seconds: float = 180
    keep_versions: int = 3
    warmup_query: str = "知识库检索预热"

    def __post_init__(self):
        seconds = self.git_timeout_seconds
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("sync_invalid_git_timeout")
        if type(self.keep_versions) is not int or self.keep_versions < 1:
            raise ValueError("sync_invalid_keep_versions")
        if type(self.warmup_query) is not str or not self.warmup_query.strip():
            raise ValueError("sync_invalid_warmup_query")
        self.warmup_query.encode("utf-8")

    @classmethod
    def from_dict(cls, raw, base):
        settings = cls(**raw)
        for value in (settings.remote, settings.branch, settings.source_directory):
            if type(value) is not str or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
                raise ValueError()
        if re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", settings.remote) is None:
            raise ValueError()
        branch = settings.branch
        if (branch.startswith(("-", "/")) or branch.endswith(("/", ".")) or
                any(c in branch for c in " ~^:?*[\\") or ".." in branch or "@{" in branch or
                any(not part or part.startswith(".") or part.endswith(".lock") for part in branch.split("/"))):
            raise ValueError()
        raw_path = settings.source_directory
        path = PurePosixPath(raw_path)
        if (path.is_absolute() or PureWindowsPath(raw_path).drive or "\\" in raw_path or
                ".." in path.parts or raw_path != path.as_posix()):
            raise ValueError()
        days = settings.interval_days
        if type(days) is not int or days < 0:
            raise ValueError()
        timedelta(days=days)
        return replace(settings, repository_path=resolve_application_path(settings.repository_path, base))

    def to_dict(self):
        return asdict(self)
