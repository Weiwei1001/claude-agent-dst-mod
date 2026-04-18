"""metrics — track tokens and cost across a session."""
from __future__ import annotations
import json
from dataclasses import dataclass, asdict
from pathlib import Path


PRICING = {
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_read": 0.30, "cache_creation": 3.75},
    "claude-opus-4-7":  {"input": 15.0, "output": 75.0, "cache_read": 1.50, "cache_creation": 18.75},
    "claude-haiku-4-5": {"input": 1.0, "output": 5.0, "cache_read": 0.10, "cache_creation": 1.25},
}


@dataclass
class MetricsData:
    model: str
    decisions: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cache_read_tokens: int = 0
    total_cache_creation_tokens: int = 0
    total_elapsed_ms: int = 0
    estimated_cost_usd: float = 0.0


class Metrics:
    def __init__(self, path: Path, model: str):
        self.path = Path(path)
        self.data = MetricsData(model=model)
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text())
                for k, v in raw.items():
                    if hasattr(self.data, k):
                        setattr(self.data, k, v)
            except (json.JSONDecodeError, ValueError):
                pass

    def record_decision(
        self, *, input_tokens: int, output_tokens: int,
        cache_read_tokens: int, cache_creation_tokens: int, elapsed_ms: int,
    ) -> None:
        self.data.decisions += 1
        self.data.total_input_tokens += input_tokens
        self.data.total_output_tokens += output_tokens
        self.data.total_cache_read_tokens += cache_read_tokens
        self.data.total_cache_creation_tokens += cache_creation_tokens
        self.data.total_elapsed_ms += elapsed_ms

        price = PRICING.get(self.data.model, {"input": 3.0, "output": 15.0,
                                              "cache_read": 0.30, "cache_creation": 3.75})
        fresh_input = max(0, input_tokens - cache_read_tokens - cache_creation_tokens)
        cost = (
            fresh_input * price["input"]
            + cache_read_tokens * price["cache_read"]
            + cache_creation_tokens * price["cache_creation"]
            + output_tokens * price["output"]
        ) / 1_000_000
        self.data.estimated_cost_usd += cost
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(asdict(self.data), indent=2))

    def summary(self) -> str:
        d = self.data
        return (
            f"model: {d.model}  decisions: {d.decisions}  "
            f"tokens: in={d.total_input_tokens} out={d.total_output_tokens} "
            f"cached={d.total_cache_read_tokens}  "
            f"≈ ${d.estimated_cost_usd:.3f}"
        )
