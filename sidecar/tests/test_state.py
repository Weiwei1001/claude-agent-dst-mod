from agent_sidecar.state import AgentState
from agent_sidecar.schema import Event, Action, ActionType
import json
from pathlib import Path


FIXTURE = Path(__file__).parent / "fixtures" / "event_minimal.json"


def load_event() -> Event:
    return Event.model_validate(json.loads(FIXTURE.read_text()))


def test_state_starts_empty():
    s = AgentState(agent_id="a1")
    assert s.agent_id == "a1"
    assert s.recent == []
    assert s.last_consolidation_day == 0
    assert s.current_goal is None


def test_state_records_event_action_pair():
    s = AgentState(agent_id="a1", max_recent=3)
    ev = load_event()
    act = Action(type=ActionType.IDLE)
    s.record(ev, act, outcome="ok")
    assert len(s.recent) == 1
    assert s.recent[0].trigger == "watchdog"
    assert s.recent[0].action_type == "idle"


def test_state_drops_oldest_when_over_cap():
    s = AgentState(agent_id="a1", max_recent=2)
    ev = load_event()
    act = Action(type=ActionType.IDLE)
    for _ in range(5):
        s.record(ev, act)
    assert len(s.recent) == 2


def test_set_goal_and_read_back():
    s = AgentState(agent_id="a1")
    s.current_goal = "chop 20 trees"
    assert s.current_goal == "chop 20 trees"
