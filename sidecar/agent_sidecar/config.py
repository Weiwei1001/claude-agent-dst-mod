"""config — load config.toml + env vars into a Config dataclass."""
from __future__ import annotations
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    anthropic_api_key: str
    model: str = "claude-sonnet-4-6"
    host: str = "127.0.0.1"
    port: int = 8765
    memory_root: Path = field(default_factory=lambda: Path("./memory"))
    log_level: str = "INFO"
    max_recent_events: int = 8
    consolidation_threshold_days: int = 3
    watchdog_default_seconds: int = 15


def load_config(path: Path | str = "config.toml") -> Config:
    path = Path(path)
    data: dict = {}
    if path.exists():
        with path.open("rb") as f:
            data = tomllib.load(f)

    # env overrides
    api_key = os.getenv("ANTHROPIC_API_KEY") or data.get("anthropic_api_key")
    if not api_key:
        raise ValueError(
            "anthropic_api_key not set: provide in config.toml or ANTHROPIC_API_KEY env var"
        )

    return Config(
        anthropic_api_key=api_key,
        model=data.get("model", "claude-sonnet-4-6"),
        host=data.get("host", "127.0.0.1"),
        port=int(data.get("port", 8765)),
        memory_root=Path(data.get("memory_root", "./memory")),
        log_level=data.get("log_level", "INFO"),
        max_recent_events=int(data.get("max_recent_events", 8)),
        consolidation_threshold_days=int(data.get("consolidation_threshold_days", 3)),
        watchdog_default_seconds=int(data.get("watchdog_default_seconds", 15)),
    )
