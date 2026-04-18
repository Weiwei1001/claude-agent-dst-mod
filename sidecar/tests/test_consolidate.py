from __future__ import annotations
from unittest.mock import AsyncMock, MagicMock
import pytest

from agent_sidecar.consolidate import consolidate_memory
from agent_sidecar.memory import AgentMemory


def make_update_tool_message(updates: list[tuple[str, str]]):
    content = []
    for i, (path, body) in enumerate(updates):
        blk = MagicMock()
        blk.type = "tool_use"
        blk.name = "update_memory"
        blk.id = f"tu_{i}"
        blk.input = {"path": path, "content": body}
        content.append(blk)
    msg = MagicMock()
    msg.stop_reason = "end_turn"
    msg.content = content
    msg.usage = MagicMock(input_tokens=500, output_tokens=100,
                          cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return msg


async def test_consolidate_updates_memory_and_rotates(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    for d in range(1, 4):
        mem.append_event({"day": d, "trigger": "watchdog"})

    client = MagicMock()
    client.messages.create = AsyncMock(return_value=make_update_tool_message([
        ("goals.md", "# Goals\n\n## Current\nSurvive winter\n"),
        ("base.md", "# Base\n\nAt (0,0): 2 chests, 1 firepit.\n"),
    ]))

    report = await consolidate_memory(
        anthropic_client=client, memory=mem, model="claude-sonnet-4-6",
        from_day=1, to_day=3,
    )
    assert "goals.md" in report.updated
    assert "base.md" in report.updated
    assert (tmp_path / "a1" / "events_archive" / "day_1-3.jsonl").exists()
    assert (tmp_path / "a1" / "events_recent.jsonl").read_text() == ""
    assert "Survive winter" in (tmp_path / "a1" / "goals.md").read_text()


async def test_consolidate_noop_when_no_updates(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    client = MagicMock()
    msg = MagicMock(); msg.stop_reason = "end_turn"; msg.content = []
    msg.usage = MagicMock(input_tokens=10, output_tokens=5,
                          cache_read_input_tokens=0, cache_creation_input_tokens=0)
    client.messages.create = AsyncMock(return_value=msg)
    report = await consolidate_memory(
        anthropic_client=client, memory=mem, model="m", from_day=1, to_day=3,
    )
    assert report.updated == []
