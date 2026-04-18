import pytest
from pydantic import ValidationError

from agent_sidecar.schema import Event, Action, Response, ActionType

def test_event_parses_minimal_watchdog():
    raw = {
        "agent_id": "c1_guid_1",
        "trigger": "watchdog",
        "timestamp_ingame": 100,
        "world": {"day": 1, "time_of_day": "day", "season": "autumn",
                  "minutes_to_next_phase": 5.0, "temperature": 20},
        "self": {"pos": {"x": 0, "z": 0}, "hp": {"cur": 200, "max": 200},
                 "hunger": {"cur": 150, "max": 150}, "sanity": {"cur": 200, "max": 200},
                 "moisture": 0, "inventory": [], "current_action": None,
                 "fallback_mode": False},
        "player": {"id": 1, "name": "Wilson", "pos": {"x": 0, "z": 0},
                   "hp_pct": 1.0, "current_action": None},
        "nearby_entities": [],
        "trigger_payload": {"idle_seconds": 15},
    }
    ev = Event.model_validate(raw)
    assert ev.trigger == "watchdog"
    assert ev.agent_id == "c1_guid_1"
    assert ev.self_.hp.cur == 200

def test_event_rejects_unknown_trigger():
    raw = {"agent_id": "x", "trigger": "banana", "timestamp_ingame": 0,
           "world": {"day": 1, "time_of_day": "day", "season": "autumn",
                     "minutes_to_next_phase": 0, "temperature": 0},
           "self": {"pos": {"x": 0, "z": 0}, "hp": {"cur": 0, "max": 0},
                    "hunger": {"cur": 0, "max": 0}, "sanity": {"cur": 0, "max": 0},
                    "moisture": 0, "inventory": [], "current_action": None,
                    "fallback_mode": False},
           "player": {"id": 1, "name": "W", "pos": {"x": 0, "z": 0}, "hp_pct": 1.0,
                      "current_action": None},
           "nearby_entities": [], "trigger_payload": {}}
    with pytest.raises(ValidationError):
        Event.model_validate(raw)

def test_action_parses_valid_field_combinations():
    # chop typically takes target_id
    a = Action(type=ActionType.CHOP, target_id=42)
    assert a.target_id == 42
    # goto requires pos
    a = Action(type=ActionType.GOTO, pos={"x": 1, "z": 2})
    assert a.pos.x == 1
    # idle needs nothing
    a = Action(type=ActionType.IDLE)
    assert a.type == ActionType.IDLE

def test_response_serialises_with_nulls():
    r = Response(
        action=Action(type=ActionType.CHOP, target_id=234),
        thought_bubble="chopping",
        chat_say=None,
        next_check_in=15,
    )
    d = r.model_dump()
    assert d["action"]["type"] == "chop"
    assert d["action"]["target_id"] == 234
    assert d["chat_say"] is None
