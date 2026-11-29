from dataclasses import asdict, dataclass
from pathlib import Path

DAY_US = 86_400_000_000


@dataclass(frozen=True)
class TraceSettings:
    enabled: bool = True
    retention_days: int = 7
    database_path: str = "traces/traces.sqlite3"
    cleanup_interval_seconds: int = 3600
    cleanup_batch_size: int = 100
    max_tool_argument_bytes: int = 2048

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ValueError("trace_invalid_enabled")
        for value in (self.retention_days, self.cleanup_interval_seconds, self.cleanup_batch_size):
            if type(value) is not int or value <= 0 or value > (1 << 31) - 1:
                raise ValueError("trace_invalid_limit")
        if type(self.max_tool_argument_bytes) is not int or not 0 <= self.max_tool_argument_bytes <= 65536:
            raise ValueError("trace_invalid_argument_budget")
        if self.retention_days > 365_000:
            raise ValueError("trace_invalid_retention")
        if (type(self.database_path) is not str or not self.database_path.strip()
                or any(ord(c) < 32 or c in "\\:" for c in self.database_path)):
            raise ValueError("trace_invalid_path")
        path = Path(self.database_path)
        if path.anchor or ".." in path.parts or not path.name:
            raise ValueError("trace_invalid_path")

    def path_at(self, data_root):
        root = Path(data_root).resolve()
        path = root / self.database_path
        if path.resolve() != path:
            raise ValueError("trace_unsafe_path")
        return path

    def to_dict(self):
        return asdict(self)
