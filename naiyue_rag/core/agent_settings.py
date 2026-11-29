"""Budgets shared by online Agent hosts and offline comparisons."""
from dataclasses import asdict, dataclass
import math


@dataclass(frozen=True)
class AgentSettings:
    model_calls: int = 8
    tool_calls: int = 12
    parallel_tools: int = 2
    capacity: int = 30
    model_concurrency: int = 30
    max_input_bytes: int = 65536
    max_answer_bytes: int = 65536
    timeout_seconds: float | None = None

    def __post_init__(self):
        self._validate(self.to_dict())

    @staticmethod
    def _validate(values):
        for key, value in values.items():
            if key == "timeout_seconds":
                if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                    raise ValueError("agent_invalid_settings")
            elif type(value) is not int or value <= 0:
                raise ValueError("agent_invalid_settings")

    def to_dict(self):
        values = asdict(self)
        if self.timeout_seconds is None:
            del values["timeout_seconds"]
        return values

    def parameters(self, legacy_timeout=180):
        return {"timeout_seconds": legacy_timeout} | self.to_dict()
