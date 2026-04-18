import json
from pathlib import Path
from agent_sidecar.prompts import (
    SYSTEM_PROMPT, ACTION_TOOL_SCHEMA, build_user_message,
    CONSOLIDATION_PROMPT,
)
from agent_sidecar.schema import Event
from agent_sidecar.state import AgentState


FIXTURE = Path(__file__).parent / "fixtures" / "event_player_command.json"


def test_system_prompt_mentions_key_concepts():
    s = SYSTEM_PROMPT
    assert "WX-78" in s
    assert "chop" in s
    assert "survive" in s.lower()
    assert "memory" in s.lower()


def test_action_tool_schema_lists_all_12_actions():
    schema = ACTION_TOOL_SCHEMA
    assert schema["name"] == "do_action"
    enum = schema["input_schema"]["properties"]["type"]["enum"]
    assert set(enum) == {
        "idle", "goto", "follow", "chop", "mine", "pick", "pickup",
        "attack", "flee", "eat", "give", "equip",
    }


def test_build_user_message_contains_event_context():
    ev = Event.model_validate(json.loads(FIXTURE.read_text()))
    state = AgentState(agent_id="a1", current_goal="chop 5 trees")
    msg = build_user_message(ev, state, memory_index="# Memory\n- goals.md\n")
    assert "day 1" in msg.lower()
    assert "wilson" in msg.lower()
    assert "evergreen" in msg.lower()
    assert "chop 5 trees" in msg
    assert "memory index" in msg.lower() or "memory" in msg.lower()


def test_consolidation_prompt_has_instructions():
    p = CONSOLIDATION_PROMPT
    assert "consolidate" in p.lower() or "rewrite" in p.lower()
    assert "markdown" in p.lower()
