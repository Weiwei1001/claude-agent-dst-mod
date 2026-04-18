from unittest.mock import AsyncMock, MagicMock
import asyncio
import pytest
from anthropic import APIError, APITimeoutError

from agent_sidecar.agent import ClaudeAgent, AgentDependencies
from agent_sidecar.memory import AgentMemory
from agent_sidecar.state import AgentState
from agent_sidecar.schema import Event, ActionType
from tests.test_agent import make_tool_use_response, FIXTURE
import json


@pytest.fixture(autouse=True)
def fast_sleep(monkeypatch):
    """Neutralize exponential backoff sleeps so tests don't hang."""
    async def noop(*_args, **_kwargs): return
    monkeypatch.setattr(asyncio, "sleep", noop)


async def test_decide_retries_on_api_timeout(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1"); mem.ensure_layout()
    client = MagicMock()
    good = make_tool_use_response({"type": "idle", "thought_bubble": "k"})
    err = APITimeoutError(request=MagicMock())
    client.messages.create = AsyncMock(side_effect=[err, err, good])
    deps = AgentDependencies(anthropic_client=client, memory=mem,
                             model="claude-sonnet-4-6")
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    ev = Event.model_validate(json.loads(FIXTURE.read_text()))
    resp = await agent.decide(ev)
    assert resp.action.type == ActionType.IDLE
    assert client.messages.create.await_count == 3


async def test_decide_gives_up_after_max_attempts(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1"); mem.ensure_layout()
    client = MagicMock()
    err = APITimeoutError(request=MagicMock())
    client.messages.create = AsyncMock(side_effect=[err, err, err, err])
    deps = AgentDependencies(anthropic_client=client, memory=mem,
                             model="claude-sonnet-4-6", max_retries=3)
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    ev = Event.model_validate(json.loads(FIXTURE.read_text()))
    resp = await agent.decide(ev)
    assert resp.action.type == ActionType.IDLE
    assert "offline" in (resp.thought_bubble or "").lower()
