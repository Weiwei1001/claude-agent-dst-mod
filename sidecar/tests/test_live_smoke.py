"""Live Claude smoke test — runs only when SIDECAR_LIVE_TEST=1 is set.
Uses the real Anthropic API. Expects ANTHROPIC_API_KEY to be set.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from agent_sidecar.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "event_player_command.json"

pytestmark = pytest.mark.skipif(
    os.getenv("SIDECAR_LIVE_TEST") != "1",
    reason="live smoke test gated by SIDECAR_LIVE_TEST=1",
)


def test_live_event_returns_valid_action(tmp_path):
    app = create_app(memory_root=tmp_path)
    client = TestClient(app)
    payload = json.loads(FIXTURE.read_text())
    r = client.post("/event", json=payload)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["action"]["type"] in {
        "idle", "goto", "follow", "chop", "mine", "pick", "pickup",
        "attack", "flee", "eat", "give", "equip",
    }
    assert body["thought_bubble"]
    print("live action:", body["action"])
    print("thought:", body["thought_bubble"])
