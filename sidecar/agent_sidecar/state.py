"""state — per-agent short-term runtime state (not persisted)."""
from __future__ import annotations
from dataclasses import dataclass, field

from .schema import Event, Action


@dataclass
class RecentEntry:
    trigger: str
    day: int
    action_type: str
    target_id: int | None
    outcome: str | None


@dataclass
class AgentState:
    agent_id: str
    max_recent: int = 8
    recent: list[RecentEntry] = field(default_factory=list)
    current_goal: str | None = None
    last_consolidation_day: int = 0

    def record(self, event: Event, action: Action, outcome: str | None = None) -> None:
        entry = RecentEntry(
            trigger=event.trigger,
            day=event.world.day,
            action_type=action.type.value,
            target_id=action.target_id,
            outcome=outcome,
        )
        self.recent.append(entry)
        if len(self.recent) > self.max_recent:
            self.recent = self.recent[-self.max_recent:]
