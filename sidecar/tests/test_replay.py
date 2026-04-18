"""End-to-end replay: feed a recorded event sequence into the HTTP server with a
mocked Claude that returns scripted actions, and verify the pipeline doesn't error
and advances state correctly."""
from __future__ import annotations
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from agent_sidecar.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "replay_day1.jsonl"


def _mock_message(action_type: str):
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "do_action"
    tool_block.id = "t"
    tool_block.input = {"type": action_type, "thought_bubble": "ok"}
    m = MagicMock()
    m.content = [tool_block]
    m.stop_reason = "tool_use"
    m.usage = MagicMock(input_tokens=50, output_tokens=10,
                        cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return m


def test_replay_processes_full_sequence_without_error(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    async_client = MagicMock()
    async_client.messages.create = AsyncMock(side_effect=[
        _mock_message("chop"),      # respond to player_command
        _mock_message("chop"),      # respond to action_complete
        _mock_message("flee"),      # respond to attacked
    ])
    with patch("agent_sidecar.main.AsyncAnthropic", return_value=async_client):
        app = create_app(memory_root=tmp_path)
        client = TestClient(app)
        events = [json.loads(l) for l in FIXTURE.read_text().splitlines() if l.strip()]
        responses = []
        for ev in events:
            r = client.post("/event", json=ev)
            assert r.status_code == 200, r.text
            responses.append(r.json())

        assert [r["action"]["type"] for r in responses] == ["chop", "chop", "flee"]
        h = client.get("/health").json()
        assert "decisions: 3" in h["metrics"]
