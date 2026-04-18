from fastapi.testclient import TestClient
from agent_sidecar.main import create_app

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from agent_sidecar.schema import ActionType

FIXTURE = Path(__file__).parent / "fixtures" / "event_player_command.json"


def test_health_ok(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    app = create_app(memory_root=tmp_path)
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_event_endpoint_returns_action(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "do_action"
    tool_block.id = "t1"
    tool_block.input = {"type": "chop", "target_id": 234, "thought_bubble": "go"}
    message = MagicMock()
    message.content = [tool_block]
    message.stop_reason = "tool_use"
    message.usage = MagicMock(input_tokens=100, output_tokens=20,
                              cache_read_input_tokens=0, cache_creation_input_tokens=0)

    async_client = MagicMock()
    async_client.messages.create = AsyncMock(return_value=message)

    with patch("agent_sidecar.main.AsyncAnthropic", return_value=async_client):
        app = create_app(memory_root=tmp_path)
        client = TestClient(app)
        payload = json.loads(FIXTURE.read_text())
        r = client.post("/event", json=payload)
        assert r.status_code == 200
        body = r.json()
        assert body["action"]["type"] == "chop"
        assert body["action"]["target_id"] == 234
        assert body["thought_bubble"] == "go"
