from __future__ import annotations
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
import pytest

from agent_sidecar.agent import ClaudeAgent, AgentDependencies
from agent_sidecar.schema import Event, Action, ActionType
from agent_sidecar.state import AgentState
from agent_sidecar.memory import AgentMemory


FIXTURE = Path(__file__).parent / "fixtures" / "event_player_command.json"


def make_tool_use_response(action_input: dict) -> MagicMock:
    """Mimic an anthropic Message with a single do_action tool_use block."""
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "do_action"
    tool_block.id = "tu_1"
    tool_block.input = action_input
    msg = MagicMock()
    msg.stop_reason = "tool_use"
    msg.content = [tool_block]
    msg.usage = MagicMock(input_tokens=100, output_tokens=20,
                          cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return msg


@pytest.fixture
def deps(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    anthropic_client = MagicMock()
    anthropic_client.messages.create = AsyncMock()
    return AgentDependencies(
        anthropic_client=anthropic_client,
        memory=mem,
        metrics=None,
        model="claude-sonnet-4-6",
    )


@pytest.fixture
def event() -> Event:
    return Event.model_validate(json.loads(FIXTURE.read_text()))


async def test_decide_returns_action_from_tool_use(deps, event):
    deps.anthropic_client.messages.create.return_value = make_tool_use_response({
        "type": "chop",
        "target_id": 234,
        "thought_bubble": "chopping first tree",
    })
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    response = await agent.decide(event)
    assert response.action.type == ActionType.CHOP
    assert response.action.target_id == 234
    assert response.thought_bubble == "chopping first tree"


async def test_decide_records_to_state(deps, event):
    deps.anthropic_client.messages.create.return_value = make_tool_use_response({
        "type": "idle", "thought_bubble": "waiting",
    })
    state = AgentState(agent_id="a1")
    agent = ClaudeAgent(deps=deps, state=state)
    await agent.decide(event)
    assert len(state.recent) == 1
    assert state.recent[0].action_type == "idle"


async def test_decide_falls_back_to_idle_on_bad_tool_input(deps, event):
    deps.anthropic_client.messages.create.return_value = make_tool_use_response({
        "type": "teleport",  # invalid
        "thought_bubble": "oops",
    })
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    response = await agent.decide(event)
    assert response.action.type == ActionType.IDLE
    assert "invalid" in (response.thought_bubble or "").lower()


async def test_decide_appends_event_to_memory_log(deps, event):
    deps.anthropic_client.messages.create.return_value = make_tool_use_response({
        "type": "idle", "thought_bubble": "k",
    })
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    await agent.decide(event)
    jsonl = (deps.memory.base / "events_recent.jsonl").read_text().strip()
    assert "player_command" in jsonl


def make_multi_block_response(blocks: list[tuple[str, str, dict]]) -> MagicMock:
    """blocks = [(type, name, input_or_text), ...] where type is 'tool_use' or 'text'."""
    content = []
    for i, (btype, name_or_text, payload) in enumerate(blocks):
        b = MagicMock()
        b.type = btype
        if btype == "tool_use":
            b.name = name_or_text
            b.id = f"tu_{i}"
            b.input = payload
        else:
            b.text = name_or_text
        content.append(b)
    msg = MagicMock()
    msg.stop_reason = "tool_use"
    msg.content = content
    msg.usage = MagicMock(input_tokens=100, output_tokens=20,
                          cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return msg


async def test_decide_handles_multi_round_memory_read(deps, event):
    # Round 1: Claude reads memory
    round1 = make_multi_block_response([
        ("tool_use", "read_memory", {"path": "goals.md"}),
    ])
    # Round 2: Claude emits the action
    round2 = make_tool_use_response({
        "type": "chop", "target_id": 234, "thought_bubble": "got it",
    })
    deps.anthropic_client.messages.create.side_effect = [round1, round2]

    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    response = await agent.decide(event)
    assert response.action.type == ActionType.CHOP
    assert deps.anthropic_client.messages.create.await_count == 2


async def test_decide_breaks_when_model_returns_only_text(deps, event):
    # Claude returns just text, no tool call at all
    text_only = make_multi_block_response([("text", "hmm, thinking...", {})])
    deps.anthropic_client.messages.create.return_value = text_only

    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    response = await agent.decide(event)
    assert response.action.type == ActionType.IDLE
    assert deps.anthropic_client.messages.create.await_count == 1


async def test_decide_caps_at_max_tool_rounds(deps, event):
    # Claude only ever calls read_memory, never emits action
    read_only = make_multi_block_response([
        ("tool_use", "read_memory", {"path": "goals.md"}),
    ])
    deps.anthropic_client.messages.create.return_value = read_only

    # lower the cap to make the test fast
    deps.max_tool_rounds = 3
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    response = await agent.decide(event)
    assert response.action.type == ActionType.IDLE
    assert deps.anthropic_client.messages.create.await_count == 3


async def test_decide_works_without_metrics(deps, event):
    assert deps.metrics is None
    deps.anthropic_client.messages.create.return_value = make_tool_use_response({
        "type": "idle", "thought_bubble": "k",
    })
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    resp = await agent.decide(event)
    assert resp.action.type == ActionType.IDLE
