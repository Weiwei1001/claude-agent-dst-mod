# Plan 1: Python Sidecar Implementation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Claude-driven decision sidecar for the DST mod — a FastAPI HTTP service that receives game events, decides actions via Claude, and persists markdown memory.

**Architecture:** Single-process async Python service. Event comes in over HTTP → build user message from event + memory → call Claude with tool-use for action selection → return action. Memory is a set of markdown files per agent, consolidated every 3 in-game days by Claude itself.

**Tech Stack:** Python 3.11+, uv, FastAPI + uvicorn, pydantic v2, `anthropic` SDK (direct — we implement the Agent SDK-style loop ourselves for tighter control over game-specific tools and memory injection), pytest + pytest-asyncio, httpx (for test client).

**Rationale on SDK choice:** The spec names "Claude Agent SDK" as the approach. The `claude-agent-sdk` package exists but its native tool mechanism is MCP-server based, which adds deployment complexity (users would need to run an MCP server for game actions). We implement the *agent patterns* (tool-use loop, memory tool, system prompt) directly on top of the stable `anthropic` Messages API. Swapping to the packaged SDK later is straightforward because our interface surface is small (a single `ClaudeAgent.decide()` call).

---

## File Structure

```
sidecar/
├── pyproject.toml
├── uv.lock                    # generated
├── README.md
├── start_agent.command        # macOS launcher
├── config.example.toml
├── agent_sidecar/
│   ├── __init__.py
│   ├── main.py                # FastAPI app + endpoints
│   ├── config.py              # load config.toml + env vars
│   ├── schema.py              # pydantic models (Event, Action, Response)
│   ├── prompts.py             # system prompt, user-msg builder, tool schema
│   ├── state.py               # per-agent runtime state
│   ├── memory.py              # read/write markdown memory files
│   ├── agent.py               # ClaudeAgent.decide() — core decision loop
│   ├── consolidate.py         # 3-day memory consolidation
│   ├── metrics.py             # token & cost tracking
│   └── logging_setup.py       # rotating file + stdout logger
└── tests/
    ├── __init__.py
    ├── conftest.py            # shared fixtures
    ├── test_schema.py
    ├── test_prompts.py
    ├── test_state.py
    ├── test_memory.py
    ├── test_agent.py
    ├── test_consolidate.py
    ├── test_main.py
    └── fixtures/
        ├── event_minimal.json
        ├── event_player_command.json
        └── replay_day1.jsonl
```

**Responsibility boundaries:**
- `main.py` — HTTP layer only. No business logic.
- `agent.py` — Claude orchestration. No HTTP, no file I/O except through `memory.py`.
- `memory.py` — file I/O for markdown only. No Claude calls.
- `schema.py` — data contracts. No behavior.
- `state.py` — in-memory runtime state per agent. Not persistent.
- `consolidate.py` — one-off async job kicked by agent.py when day delta triggers.

---

## Task 1: Project scaffolding (uv + deps)

**Files:**
- Create: `sidecar/pyproject.toml` (via `uv init`)
- Create: `sidecar/.python-version`

- [ ] **Step 1: Bootstrap uv project**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
mkdir -p sidecar
cd sidecar
uv init --name agent-sidecar --python 3.11 --app
rm hello.py
```

Expected: `pyproject.toml`, `.python-version`, `README.md` created.

- [ ] **Step 2: Add dependencies**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv add "anthropic>=0.40" "fastapi>=0.110" "uvicorn[standard]>=0.27" "pydantic>=2.6"
uv add --dev "pytest>=8" "pytest-asyncio>=0.23" "httpx>=0.27"
```

Expected: `uv.lock` created, deps listed in `pyproject.toml`.

- [ ] **Step 3: Verify install**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run python -c "import anthropic, fastapi, pydantic; print('ok')"
```

Expected output: `ok`

- [ ] **Step 4: Configure pytest**

Append to `sidecar/pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/pyproject.toml sidecar/uv.lock sidecar/.python-version sidecar/README.md
git rm sidecar/README.md 2>/dev/null || true
git commit -m "chore: scaffold sidecar uv project with deps"
```

---

## Task 2: Package skeleton (empty modules + test dir)

**Files:**
- Create: `sidecar/agent_sidecar/__init__.py`
- Create: `sidecar/agent_sidecar/{main,config,schema,prompts,state,memory,agent,consolidate,metrics,logging_setup}.py` (empty stubs)
- Create: `sidecar/tests/__init__.py`
- Create: `sidecar/tests/conftest.py`

- [ ] **Step 1: Create package dirs**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
mkdir -p agent_sidecar tests/fixtures
```

- [ ] **Step 2: Create empty modules**

Write `sidecar/agent_sidecar/__init__.py`:

```python
"""agent_sidecar — Claude-driven decision sidecar for DST mod."""
__version__ = "0.1.0"
```

Write one-line stubs for each of: `main.py`, `config.py`, `schema.py`, `prompts.py`, `state.py`, `memory.py`, `agent.py`, `consolidate.py`, `metrics.py`, `logging_setup.py`. Each file content:

```python
"""<module-name> — <brief description>."""
```

- [ ] **Step 3: Create test dir**

Write `sidecar/tests/__init__.py` (empty file) and `sidecar/tests/conftest.py`:

```python
"""Shared pytest fixtures."""
import pytest
```

- [ ] **Step 4: Verify test collection works**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest --collect-only
```

Expected: "no tests ran" (no failures, just empty collection).

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar sidecar/tests
git commit -m "chore: add empty module skeleton"
```

---

## Task 3: Schema — Event, Action, Response (TDD)

**Files:**
- Create: `sidecar/tests/test_schema.py`
- Modify: `sidecar/agent_sidecar/schema.py`

- [ ] **Step 1: Write failing test for Event parsing**

Write `sidecar/tests/test_schema.py`:

```python
import pytest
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
    with pytest.raises(Exception):
        Event.model_validate(raw)

def test_action_requires_correct_fields_for_type():
    # chop requires target_id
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
```

- [ ] **Step 2: Run test — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_schema.py -v
```

Expected: ImportError / NameError for `Event`, `Action`, `Response`, `ActionType`.

- [ ] **Step 3: Implement schema**

Write `sidecar/agent_sidecar/schema.py`:

```python
"""schema — pydantic models for the Lua↔Python protocol."""
from __future__ import annotations
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict


class ActionType(str, Enum):
    IDLE = "idle"
    GOTO = "goto"
    FOLLOW = "follow"
    CHOP = "chop"
    MINE = "mine"
    PICK = "pick"
    PICKUP = "pickup"
    ATTACK = "attack"
    FLEE = "flee"
    EAT = "eat"
    GIVE = "give"
    EQUIP = "equip"


TriggerType = Literal[
    "player_command", "attacked", "action_complete", "enemy_spotted",
    "threshold_breach", "watchdog", "day_change", "item_spotted",
]


class Pos(BaseModel):
    x: float
    z: float


class Stat(BaseModel):
    cur: float
    max: float


class InventoryItem(BaseModel):
    id: int
    prefab: str
    uses_left: float | None = None
    stack: int | None = None
    equipped: str | None = None


class SelfState(BaseModel):
    pos: Pos
    hp: Stat
    hunger: Stat
    sanity: Stat
    moisture: float
    inventory: list[InventoryItem]
    current_action: str | None
    fallback_mode: bool


class PlayerState(BaseModel):
    id: int
    name: str
    pos: Pos
    hp_pct: float
    current_action: str | None


class NearbyEntity(BaseModel):
    id: int
    prefab: str
    pos: Pos
    dist: float
    tags: list[str]
    hp_pct: float | None = None
    aggro: bool | None = None


class World(BaseModel):
    day: int
    time_of_day: Literal["day", "dusk", "night"]
    season: str
    minutes_to_next_phase: float
    temperature: float


class Event(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    agent_id: str
    trigger: TriggerType
    timestamp_ingame: float
    world: World
    self_: SelfState = Field(alias="self")
    player: PlayerState
    nearby_entities: list[NearbyEntity]
    trigger_payload: dict[str, Any] = Field(default_factory=dict)


class Action(BaseModel):
    type: ActionType
    target_id: int | None = None
    pos: Pos | None = None
    item_id: int | None = None
    from_id: int | None = None


class Response(BaseModel):
    action: Action
    thought_bubble: str | None = None
    chat_say: str | None = None
    next_check_in: int = 15
```

- [ ] **Step 4: Run test — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_schema.py -v
```

Expected: all 4 tests pass.

- [ ] **Step 5: Save fixture for reuse**

Write `sidecar/tests/fixtures/event_minimal.json`:

```json
{
  "agent_id": "c1_guid_1",
  "trigger": "watchdog",
  "timestamp_ingame": 100,
  "world": {"day": 1, "time_of_day": "day", "season": "autumn", "minutes_to_next_phase": 5.0, "temperature": 20},
  "self": {"pos": {"x": 0, "z": 0}, "hp": {"cur": 200, "max": 200}, "hunger": {"cur": 150, "max": 150}, "sanity": {"cur": 200, "max": 200}, "moisture": 0, "inventory": [], "current_action": null, "fallback_mode": false},
  "player": {"id": 1, "name": "Wilson", "pos": {"x": 0, "z": 0}, "hp_pct": 1.0, "current_action": null},
  "nearby_entities": [],
  "trigger_payload": {"idle_seconds": 15}
}
```

Write `sidecar/tests/fixtures/event_player_command.json`:

```json
{
  "agent_id": "c1_guid_1",
  "trigger": "player_command",
  "timestamp_ingame": 120,
  "world": {"day": 1, "time_of_day": "day", "season": "autumn", "minutes_to_next_phase": 3.0, "temperature": 20},
  "self": {"pos": {"x": -240, "z": 180}, "hp": {"cur": 180, "max": 200}, "hunger": {"cur": 120, "max": 150}, "sanity": {"cur": 160, "max": 200}, "moisture": 0, "inventory": [{"id": 4521, "prefab": "axe", "uses_left": 0.8, "equipped": "hand"}], "current_action": null, "fallback_mode": false},
  "player": {"id": 1, "name": "Wilson", "pos": {"x": -237, "z": 182}, "hp_pct": 1.0, "current_action": null},
  "nearby_entities": [{"id": 234, "prefab": "evergreen", "pos": {"x": -230, "z": 180}, "dist": 10, "tags": ["tree", "choppable"]}],
  "trigger_payload": {"source": "chat", "text": "go chop 5 trees"}
}
```

- [ ] **Step 6: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/schema.py sidecar/tests/test_schema.py sidecar/tests/fixtures/
git commit -m "feat(schema): event/action/response pydantic models with tests"
```

---

## Task 4: Config loader (TDD)

**Files:**
- Create: `sidecar/tests/test_config.py`
- Modify: `sidecar/agent_sidecar/config.py`
- Create: `sidecar/config.example.toml`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_config.py`:

```python
import os
from pathlib import Path
import pytest
from agent_sidecar.config import Config, load_config


def test_load_config_from_toml(tmp_path):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        'anthropic_api_key = "sk-abc"\n'
        'model = "claude-sonnet-4-6"\n'
        'memory_root = "/tmp/mem"\n'
    )
    cfg = load_config(cfg_file)
    assert cfg.anthropic_api_key == "sk-abc"
    assert cfg.model == "claude-sonnet-4-6"
    assert cfg.memory_root == Path("/tmp/mem")
    assert cfg.host == "127.0.0.1"  # default
    assert cfg.port == 8765


def test_env_var_overrides_toml(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('anthropic_api_key = "from-file"\nmodel = "m"\n')
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    cfg = load_config(cfg_file)
    assert cfg.anthropic_api_key == "from-env"


def test_missing_api_key_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('model = "m"\n')
    with pytest.raises(ValueError, match="anthropic_api_key"):
        load_config(cfg_file)
```

- [ ] **Step 2: Run test — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_config.py -v
```

Expected: ImportError for `Config`, `load_config`.

- [ ] **Step 3: Implement config**

Write `sidecar/agent_sidecar/config.py`:

```python
"""config — load config.toml + env vars into a Config dataclass."""
from __future__ import annotations
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    anthropic_api_key: str
    model: str = "claude-sonnet-4-6"
    host: str = "127.0.0.1"
    port: int = 8765
    memory_root: Path = field(default_factory=lambda: Path("./memory"))
    log_level: str = "INFO"
    max_recent_events: int = 8
    consolidation_threshold_days: int = 3
    watchdog_default_seconds: int = 15


def load_config(path: Path | str = "config.toml") -> Config:
    path = Path(path)
    data: dict = {}
    if path.exists():
        with path.open("rb") as f:
            data = tomllib.load(f)

    # env overrides
    api_key = os.getenv("ANTHROPIC_API_KEY") or data.get("anthropic_api_key")
    if not api_key:
        raise ValueError(
            "anthropic_api_key not set: provide in config.toml or ANTHROPIC_API_KEY env var"
        )

    return Config(
        anthropic_api_key=api_key,
        model=data.get("model", "claude-sonnet-4-6"),
        host=data.get("host", "127.0.0.1"),
        port=int(data.get("port", 8765)),
        memory_root=Path(data.get("memory_root", "./memory")),
        log_level=data.get("log_level", "INFO"),
        max_recent_events=int(data.get("max_recent_events", 8)),
        consolidation_threshold_days=int(data.get("consolidation_threshold_days", 3)),
        watchdog_default_seconds=int(data.get("watchdog_default_seconds", 15)),
    )
```

- [ ] **Step 4: Run test — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_config.py -v
```

Expected: 3 tests pass.

- [ ] **Step 5: Add example config**

Write `sidecar/config.example.toml`:

```toml
# Copy to config.toml and edit. Or set ANTHROPIC_API_KEY env var instead.
anthropic_api_key = "sk-ant-..."
model = "claude-sonnet-4-6"
host = "127.0.0.1"
port = 8765
memory_root = "./memory"
log_level = "INFO"
max_recent_events = 8
consolidation_threshold_days = 3
watchdog_default_seconds = 15
```

- [ ] **Step 6: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/config.py sidecar/tests/test_config.py sidecar/config.example.toml
git commit -m "feat(config): load config.toml with env var overrides"
```

---

## Task 5: Logging setup

**Files:**
- Modify: `sidecar/agent_sidecar/logging_setup.py`

- [ ] **Step 1: Implement logger**

Write `sidecar/agent_sidecar/logging_setup.py`:

```python
"""logging_setup — stdout + rotating file handler."""
from __future__ import annotations
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging(level: str = "INFO", log_file: Path | None = None) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    # reset handlers (avoid double-add on reload)
    for h in list(root.handlers):
        root.removeHandler(h)

    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    root.addHandler(stream)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        rot = RotatingFileHandler(
            log_file, maxBytes=5_000_000, backupCount=3, encoding="utf-8"
        )
        rot.setFormatter(fmt)
        root.addHandler(rot)
```

- [ ] **Step 2: Sanity run**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run python -c "from agent_sidecar.logging_setup import setup_logging; setup_logging('DEBUG'); import logging; logging.getLogger('x').info('hello')"
```

Expected: line with "[INFO] x: hello" on stdout.

- [ ] **Step 3: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/logging_setup.py
git commit -m "feat(logging): stdout + rotating file logger"
```

---

## Task 6: AgentState (short-term runtime state, TDD)

**Files:**
- Create: `sidecar/tests/test_state.py`
- Modify: `sidecar/agent_sidecar/state.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_state.py`:

```python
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
```

- [ ] **Step 2: Run test — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_state.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement state**

Write `sidecar/agent_sidecar/state.py`:

```python
"""state — per-agent short-term runtime state (not persisted)."""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from typing import Deque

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
```

- [ ] **Step 4: Run test — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_state.py -v
```

Expected: 4 tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/state.py sidecar/tests/test_state.py
git commit -m "feat(state): AgentState with bounded recent-event buffer"
```

---

## Task 7: Memory layer — markdown file read/write (TDD)

**Files:**
- Create: `sidecar/tests/test_memory.py`
- Modify: `sidecar/agent_sidecar/memory.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_memory.py`:

```python
from pathlib import Path
import json
import pytest
from agent_sidecar.memory import AgentMemory


def test_agent_memory_initialises_layout(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    base = tmp_path / "a1"
    assert (base / "MEMORY.md").exists()
    assert (base / "base.md").exists()
    assert (base / "threats.md").exists()
    assert (base / "resources.md").exists()
    assert (base / "player.md").exists()
    assert (base / "goals.md").exists()
    assert (base / "events_archive").is_dir()


def test_read_file_returns_contents(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    mem.write("goals.md", "chop 20 trees")
    assert mem.read("goals.md") == "chop 20 trees"


def test_read_unknown_file_returns_empty(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    assert mem.read("does_not_exist.md") == ""


def test_rejects_path_traversal(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    with pytest.raises(ValueError):
        mem.read("../../etc/passwd")
    with pytest.raises(ValueError):
        mem.write("../escape.md", "bad")


def test_append_event_writes_jsonl(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    mem.append_event({"day": 1, "trigger": "watchdog"})
    mem.append_event({"day": 1, "trigger": "attacked"})
    content = (tmp_path / "a1" / "events_recent.jsonl").read_text()
    lines = [l for l in content.splitlines() if l.strip()]
    assert len(lines) == 2
    assert json.loads(lines[0])["trigger"] == "watchdog"


def test_rotate_events_archive(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    for d in range(1, 4):
        mem.append_event({"day": d, "trigger": "watchdog"})
    mem.rotate_events(from_day=1, to_day=3)
    assert (tmp_path / "a1" / "events_archive" / "day_1-3.jsonl").exists()
    # recent cleared
    assert (tmp_path / "a1" / "events_recent.jsonl").read_text() == ""


def test_list_markdown_files(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    files = mem.list_markdown()
    assert "MEMORY.md" in files
    assert "goals.md" in files
    assert "events_recent.jsonl" not in files
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_memory.py -v
```

Expected: ImportError on `AgentMemory`.

- [ ] **Step 3: Implement memory**

Write `sidecar/agent_sidecar/memory.py`:

```python
"""memory — markdown file persistence for agent long-term memory."""
from __future__ import annotations
import json
from pathlib import Path


DEFAULT_FILES = {
    "MEMORY.md": "# Memory Index\n\n(Claude maintains this file as an index of what lives where.)\n",
    "base.md": "# Base / Camp\n\n(empty)\n",
    "threats.md": "# Threats\n\n(empty)\n",
    "resources.md": "# Resources\n\n(empty)\n",
    "player.md": "# Player preferences\n\n(empty)\n",
    "goals.md": "# Goals\n\n## Current\n(none)\n\n## Completed\n",
}


class AgentMemory:
    def __init__(self, root: Path, agent_id: str):
        self.root = Path(root)
        self.agent_id = agent_id
        self.base = self.root / agent_id

    def ensure_layout(self) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        (self.base / "events_archive").mkdir(exist_ok=True)
        for name, default in DEFAULT_FILES.items():
            p = self.base / name
            if not p.exists():
                p.write_text(default)
        recent = self.base / "events_recent.jsonl"
        if not recent.exists():
            recent.write_text("")

    def _resolve(self, relative: str) -> Path:
        candidate = (self.base / relative).resolve()
        try:
            candidate.relative_to(self.base.resolve())
        except ValueError as exc:
            raise ValueError(f"path escapes agent memory dir: {relative}") from exc
        return candidate

    def read(self, relative: str) -> str:
        p = self._resolve(relative)
        if not p.exists():
            return ""
        return p.read_text()

    def write(self, relative: str, content: str) -> None:
        p = self._resolve(relative)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def append_event(self, entry: dict) -> None:
        line = json.dumps(entry, ensure_ascii=False)
        with (self.base / "events_recent.jsonl").open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def rotate_events(self, from_day: int, to_day: int) -> Path:
        src = self.base / "events_recent.jsonl"
        dst = self.base / "events_archive" / f"day_{from_day}-{to_day}.jsonl"
        dst.write_text(src.read_text())
        src.write_text("")
        return dst

    def list_markdown(self) -> list[str]:
        return sorted(p.name for p in self.base.glob("*.md"))

    def load_all_markdown(self) -> dict[str, str]:
        return {name: (self.base / name).read_text() for name in self.list_markdown()}

    def load_recent_events(self) -> list[dict]:
        src = self.base / "events_recent.jsonl"
        if not src.exists():
            return []
        out: list[dict] = []
        for line in src.read_text().splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out
```

- [ ] **Step 4: Run — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_memory.py -v
```

Expected: 7 tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/memory.py sidecar/tests/test_memory.py
git commit -m "feat(memory): markdown file persistence with path-traversal guard"
```

---

## Task 8: Prompts — system prompt, user message builder, tool schema (TDD)

**Files:**
- Create: `sidecar/tests/test_prompts.py`
- Modify: `sidecar/agent_sidecar/prompts.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_prompts.py`:

```python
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
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_prompts.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement prompts**

Write `sidecar/agent_sidecar/prompts.py`:

```python
"""prompts — system prompt, tool schema, user message builder."""
from __future__ import annotations
import json
from .schema import Event
from .state import AgentState


SYSTEM_PROMPT = """You are an AI robot companion (a WX-78 variant) in Don't Starve Together. Your master is the player who summoned you.

World rules:
- There is a day/night cycle. At night without a light source you lose sanity and are attacked in the dark.
- If hunger reaches 0 you starve. If sanity reaches 0 hallucinations attack you.
- Hostile monsters (spider, hound, pig guard when provoked, giants) will attack on sight. Retreat if outmatched.
- Resources: evergreen/birchnuttree/deciduoustree are choppable for logs; rocks yield flint/rocks/gold; berrybush/carrot/grass/sapling are pickable.
- Food: cooked meat and berries restore hunger; green mushrooms restore sanity.

Your capabilities (call do_action with exactly one of these types):
- idle — stand still
- goto(pos) — walk to a coordinate
- follow(target_id) — follow an entity at 3-tile distance
- chop(target_id) — chop a tree (requires axe equipped)
- mine(target_id) — mine a rock (requires pickaxe)
- pick(target_id) — harvest a plant (berrybush, grass, sapling, flower)
- pickup(target_id) — pick up a ground item
- attack(target_id) — attack an entity
- flee(from_id) — move away from an entity
- eat(item_id) — consume a food item from inventory
- give(target_id, item_id) — hand an item to a player or deposit in a chest
- equip(item_id) — equip a tool/weapon from inventory

Memory: you have persistent markdown memory files. The index is loaded for you each turn. You may call read_memory(path) and update_memory(path, content) as tools to recall and save non-obvious observations (base location, recurring threats, player preferences). Use memory for long-lived facts; don't write trivia.

Decision priorities, in order:
1. Survive: if HP < 30% retreat; if hunger < 20 eat food; if night and no light seek fire.
2. Obey the master's latest explicit command.
3. Advance the current goal (stored in goals.md).
4. If no goal, help your master with whatever resource they appear to lack most.

Output: respond by calling do_action exactly once per turn. Include a brief thought_bubble (<30 chars) explaining what you are doing. Speak to the master (chat_say) only for significant events.
"""


ACTION_TOOL_SCHEMA = {
    "name": "do_action",
    "description": "Execute exactly one action this turn.",
    "input_schema": {
        "type": "object",
        "properties": {
            "type": {
                "type": "string",
                "enum": [
                    "idle", "goto", "follow", "chop", "mine", "pick", "pickup",
                    "attack", "flee", "eat", "give", "equip",
                ],
            },
            "target_id": {"type": ["integer", "null"]},
            "pos": {
                "type": ["object", "null"],
                "properties": {"x": {"type": "number"}, "z": {"type": "number"}},
                "required": ["x", "z"],
            },
            "item_id": {"type": ["integer", "null"]},
            "from_id": {"type": ["integer", "null"]},
            "thought_bubble": {"type": "string"},
            "chat_say": {"type": ["string", "null"]},
        },
        "required": ["type", "thought_bubble"],
    },
}


READ_MEMORY_TOOL = {
    "name": "read_memory",
    "description": "Read a markdown file from your memory (e.g. 'goals.md', 'threats.md').",
    "input_schema": {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
}


UPDATE_MEMORY_TOOL = {
    "name": "update_memory",
    "description": "Overwrite a markdown file in memory. Use for durable observations.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
}


ALL_TOOLS = [ACTION_TOOL_SCHEMA, READ_MEMORY_TOOL, UPDATE_MEMORY_TOOL]


def build_user_message(event: Event, state: AgentState, memory_index: str) -> str:
    """Render one turn's context as a user message."""
    lines: list[str] = []
    w = event.world
    lines.append(f"[time] day {w.day}, {w.time_of_day}, {w.season}, {w.minutes_to_next_phase:.1f}min to next phase, {w.temperature}°")
    s = event.self_
    lines.append(f"[me] HP {s.hp.cur:.0f}/{s.hp.max:.0f}  hunger {s.hunger.cur:.0f}/{s.hunger.max:.0f}  sanity {s.sanity.cur:.0f}/{s.sanity.max:.0f}  pos ({s.pos.x:.0f},{s.pos.z:.0f})")
    if s.inventory:
        inv_strs = []
        for it in s.inventory:
            tag = f"{it.prefab}"
            if it.stack:
                tag += f"×{it.stack}"
            if it.equipped:
                tag += f"[{it.equipped}]"
            inv_strs.append(tag)
        lines.append(f"[inv] {', '.join(inv_strs)}")
    else:
        lines.append("[inv] empty")
    if s.current_action:
        lines.append(f"[doing] {s.current_action}")
    p = event.player
    lines.append(f"[master] {p.name}@({p.pos.x:.0f},{p.pos.z:.0f}) hp={p.hp_pct*100:.0f}% doing={p.current_action or 'idle'}")
    if event.nearby_entities:
        ent_lines = []
        for e in event.nearby_entities:
            parts = [f"id={e.id}", e.prefab, f"d={e.dist:.0f}", f"pos=({e.pos.x:.0f},{e.pos.z:.0f})"]
            if e.hp_pct is not None:
                parts.append(f"hp={e.hp_pct*100:.0f}%")
            if e.tags:
                parts.append("tags=" + ",".join(e.tags))
            ent_lines.append("  - " + " ".join(parts))
        lines.append("[nearby]\n" + "\n".join(ent_lines))
    else:
        lines.append("[nearby] nothing within radius")
    lines.append(f"[goal] {state.current_goal or '(none set)'}")
    if state.recent:
        lines.append("[recent] " + "; ".join(
            f"{r.trigger}→{r.action_type}" + (f"({r.outcome})" if r.outcome else "")
            for r in state.recent
        ))
    lines.append(f"[trigger] {event.trigger} payload={json.dumps(event.trigger_payload, ensure_ascii=False)}")
    lines.append("")
    lines.append("[memory index]\n" + memory_index)
    lines.append("")
    lines.append("Decide the next action now by calling do_action.")
    return "\n".join(lines)


CONSOLIDATION_PROMPT = """You are consolidating this agent's long-term memory. You have just received:
1. The current contents of every markdown memory file.
2. A JSONL log of raw events from the past 3 in-game days.

Your job: rewrite each markdown file to integrate new observations, compress redundancy, and remove obsolete details. Write in concise, factual markdown. Keep MEMORY.md as a short (<200 line) index that points to the other files.

For each file, call update_memory with the new full contents. Only update files that actually change.

Principles:
- Compress: five "chopped a tree at (x,z)" entries → one note about a known tree cluster.
- Age out: facts contradicted by later events get dropped.
- Never invent: only consolidate what the events show.
- Be selective: low-signal observations can be discarded entirely.
"""
```

- [ ] **Step 4: Run — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_prompts.py -v
```

Expected: 4 tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/prompts.py sidecar/tests/test_prompts.py
git commit -m "feat(prompts): system prompt, tool schemas, user message builder"
```

---

## Task 9: ClaudeAgent decision loop (TDD with mocked SDK)

**Files:**
- Create: `sidecar/tests/test_agent.py`
- Modify: `sidecar/agent_sidecar/agent.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_agent.py`:

```python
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
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_agent.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement agent**

Write `sidecar/agent_sidecar/agent.py`:

```python
"""agent — core Claude decision loop (Agent-SDK-style) over Anthropic SDK."""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass
from typing import Any

from anthropic import AsyncAnthropic
from anthropic.types import Message

from .memory import AgentMemory
from .prompts import (
    SYSTEM_PROMPT, ALL_TOOLS, ACTION_TOOL_SCHEMA, build_user_message,
)
from .schema import Action, ActionType, Event, Response
from .state import AgentState

log = logging.getLogger(__name__)


@dataclass
class AgentDependencies:
    anthropic_client: AsyncAnthropic
    memory: AgentMemory
    model: str = "claude-sonnet-4-6"
    max_tool_rounds: int = 4


class ClaudeAgent:
    """One instance per agent_id. Keeps its own AgentState reference."""

    def __init__(self, deps: AgentDependencies, state: AgentState):
        self.deps = deps
        self.state = state

    async def decide(self, event: Event) -> Response:
        # Log the incoming event
        self.deps.memory.append_event(_event_digest(event))

        # Assemble conversation
        memory_index = self.deps.memory.read("MEMORY.md")
        user_msg = build_user_message(event, self.state, memory_index)
        messages: list[dict[str, Any]] = [{"role": "user", "content": user_msg}]

        action: Action | None = None
        thought: str = ""
        chat: str | None = None

        for _round in range(self.deps.max_tool_rounds):
            resp: Message = await self.deps.anthropic_client.messages.create(
                model=self.deps.model,
                max_tokens=1024,
                system=[
                    {"type": "text", "text": SYSTEM_PROMPT,
                     "cache_control": {"type": "ephemeral"}},
                ],
                tools=ALL_TOOLS,
                messages=messages,
            )

            tool_results: list[dict[str, Any]] = []
            assistant_blocks: list[dict[str, Any]] = []
            for block in resp.content:
                btype = getattr(block, "type", None)
                if btype == "tool_use":
                    assistant_blocks.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })
                    if block.name == "do_action":
                        action, thought, chat = _parse_action_block(block.input)
                    elif block.name == "read_memory":
                        content = self._handle_read(block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": content,
                        })
                    elif block.name == "update_memory":
                        ok = self._handle_write(block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": "ok" if ok else "error",
                            "is_error": not ok,
                        })
                elif btype == "text":
                    assistant_blocks.append({"type": "text", "text": block.text})

            # End condition: action was emitted
            if action is not None:
                break

            # Otherwise feed tool results back
            if not tool_results:
                # model didn't use any tool and didn't pick an action; break to fallback
                break

            messages.append({"role": "assistant", "content": assistant_blocks})
            messages.append({"role": "user", "content": tool_results})

        if action is None:
            log.warning("agent %s: no valid action after %d rounds, defaulting to idle",
                        self.state.agent_id, self.deps.max_tool_rounds)
            action = Action(type=ActionType.IDLE)
            thought = "invalid response, idling"

        outcome = None  # filled in by next event's action_complete trigger
        self.state.record(event, action, outcome=outcome)
        return Response(action=action, thought_bubble=thought or None,
                        chat_say=chat, next_check_in=15)

    def _handle_read(self, inp: dict[str, Any]) -> str:
        path = inp.get("path", "")
        try:
            return self.deps.memory.read(path) or "(empty)"
        except ValueError as e:
            return f"error: {e}"

    def _handle_write(self, inp: dict[str, Any]) -> bool:
        path = inp.get("path", "")
        content = inp.get("content", "")
        try:
            self.deps.memory.write(path, content)
            return True
        except ValueError:
            return False


def _parse_action_block(inp: dict[str, Any]) -> tuple[Action | None, str, str | None]:
    """Parse do_action tool input → Action, thought, chat_say."""
    try:
        atype = ActionType(inp.get("type"))
    except ValueError:
        return None, f"invalid action type: {inp.get('type')}", None
    pos = inp.get("pos")
    pos_obj = None
    if pos:
        pos_obj = {"x": pos["x"], "z": pos["z"]}
    action = Action(
        type=atype,
        target_id=inp.get("target_id"),
        pos=pos_obj,
        item_id=inp.get("item_id"),
        from_id=inp.get("from_id"),
    )
    thought = inp.get("thought_bubble", "")
    chat = inp.get("chat_say")
    return action, thought, chat


def _event_digest(event: Event) -> dict[str, Any]:
    return {
        "t": event.timestamp_ingame,
        "day": event.world.day,
        "trigger": event.trigger,
        "self_hp": event.self_.hp.cur,
        "self_hunger": event.self_.hunger.cur,
        "self_pos": [event.self_.pos.x, event.self_.pos.z],
        "nearby_count": len(event.nearby_entities),
        "payload": event.trigger_payload,
    }
```

- [ ] **Step 4: Run — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_agent.py -v
```

Expected: 4 tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/agent.py sidecar/tests/test_agent.py
git commit -m "feat(agent): Claude decision loop with tool-use and memory handlers"
```

---

## Task 10: Consolidation (TDD)

**Files:**
- Create: `sidecar/tests/test_consolidate.py`
- Modify: `sidecar/agent_sidecar/consolidate.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_consolidate.py`:

```python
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
    # seed some events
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
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_consolidate.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement consolidation**

Write `sidecar/agent_sidecar/consolidate.py`:

```python
"""consolidate — merge recent events into long-term markdown memory."""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field

from anthropic import AsyncAnthropic

from .memory import AgentMemory
from .prompts import CONSOLIDATION_PROMPT, UPDATE_MEMORY_TOOL

log = logging.getLogger(__name__)


@dataclass
class ConsolidationReport:
    updated: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


async def consolidate_memory(
    *,
    anthropic_client: AsyncAnthropic,
    memory: AgentMemory,
    model: str,
    from_day: int,
    to_day: int,
) -> ConsolidationReport:
    # gather inputs
    markdown_files = memory.load_all_markdown()
    events = memory.load_recent_events()

    file_dump = "\n\n".join(
        f"===== {name} =====\n{content}" for name, content in markdown_files.items()
    )
    events_dump = "\n".join(json.dumps(e, ensure_ascii=False) for e in events)

    user_msg = (
        "CURRENT MEMORY FILES:\n\n" + file_dump +
        "\n\nRAW EVENTS (past 3 days):\n" + events_dump +
        "\n\nRewrite memory files now."
    )

    resp = await anthropic_client.messages.create(
        model=model,
        max_tokens=4096,
        system=CONSOLIDATION_PROMPT,
        tools=[UPDATE_MEMORY_TOOL],
        messages=[{"role": "user", "content": user_msg}],
    )

    report = ConsolidationReport(
        input_tokens=resp.usage.input_tokens,
        output_tokens=resp.usage.output_tokens,
    )
    for block in resp.content:
        if getattr(block, "type", None) != "tool_use" or block.name != "update_memory":
            continue
        path = block.input.get("path", "")
        content = block.input.get("content", "")
        try:
            memory.write(path, content)
            report.updated.append(path)
        except ValueError as e:
            log.warning("consolidate: refused to write %s: %s", path, e)

    # rotate events regardless — the day window is over
    memory.rotate_events(from_day=from_day, to_day=to_day)
    log.info("consolidation day %d-%d: updated %s", from_day, to_day, report.updated)
    return report
```

- [ ] **Step 4: Run — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_consolidate.py -v
```

Expected: 2 tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/consolidate.py sidecar/tests/test_consolidate.py
git commit -m "feat(consolidate): 3-day memory rewrite using Claude"
```

---

## Task 11: Metrics tracker (TDD)

**Files:**
- Create: `sidecar/tests/test_metrics.py`
- Modify: `sidecar/agent_sidecar/metrics.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_metrics.py`:

```python
import json
from agent_sidecar.metrics import Metrics


def test_metrics_records_usage(tmp_path):
    path = tmp_path / "metrics.json"
    m = Metrics(path=path, model="claude-sonnet-4-6")
    m.record_decision(input_tokens=100, output_tokens=20,
                      cache_read_tokens=80, cache_creation_tokens=0,
                      elapsed_ms=1500)
    m.record_decision(input_tokens=120, output_tokens=30,
                      cache_read_tokens=100, cache_creation_tokens=0,
                      elapsed_ms=1700)
    data = json.loads(path.read_text())
    assert data["decisions"] == 2
    assert data["total_input_tokens"] == 220
    assert data["total_output_tokens"] == 50
    assert data["total_cache_read_tokens"] == 180
    assert data["estimated_cost_usd"] > 0


def test_metrics_summary_string(tmp_path):
    m = Metrics(path=tmp_path / "m.json", model="claude-sonnet-4-6")
    m.record_decision(input_tokens=100, output_tokens=20,
                      cache_read_tokens=0, cache_creation_tokens=0, elapsed_ms=1000)
    s = m.summary()
    assert "decisions: 1" in s
    assert "$" in s
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_metrics.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement metrics**

Write `sidecar/agent_sidecar/metrics.py`:

```python
"""metrics — track tokens and cost across a session."""
from __future__ import annotations
import json
from dataclasses import dataclass, asdict
from pathlib import Path


# Per-million-token USD pricing. Update if Anthropic repricing occurs.
PRICING = {
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_read": 0.30, "cache_creation": 3.75},
    "claude-opus-4-7":  {"input": 15.0, "output": 75.0, "cache_read": 1.50, "cache_creation": 18.75},
    "claude-haiku-4-5": {"input": 1.0, "output": 5.0, "cache_read": 0.10, "cache_creation": 1.25},
}


@dataclass
class MetricsData:
    model: str
    decisions: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cache_read_tokens: int = 0
    total_cache_creation_tokens: int = 0
    total_elapsed_ms: int = 0
    estimated_cost_usd: float = 0.0


class Metrics:
    def __init__(self, path: Path, model: str):
        self.path = Path(path)
        self.data = MetricsData(model=model)
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text())
                for k, v in raw.items():
                    if hasattr(self.data, k):
                        setattr(self.data, k, v)
            except (json.JSONDecodeError, ValueError):
                pass

    def record_decision(
        self, *, input_tokens: int, output_tokens: int,
        cache_read_tokens: int, cache_creation_tokens: int, elapsed_ms: int,
    ) -> None:
        self.data.decisions += 1
        self.data.total_input_tokens += input_tokens
        self.data.total_output_tokens += output_tokens
        self.data.total_cache_read_tokens += cache_read_tokens
        self.data.total_cache_creation_tokens += cache_creation_tokens
        self.data.total_elapsed_ms += elapsed_ms

        price = PRICING.get(self.data.model, {"input": 3.0, "output": 15.0,
                                              "cache_read": 0.30, "cache_creation": 3.75})
        fresh_input = max(0, input_tokens - cache_read_tokens - cache_creation_tokens)
        cost = (
            fresh_input * price["input"]
            + cache_read_tokens * price["cache_read"]
            + cache_creation_tokens * price["cache_creation"]
            + output_tokens * price["output"]
        ) / 1_000_000
        self.data.estimated_cost_usd += cost
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(asdict(self.data), indent=2))

    def summary(self) -> str:
        d = self.data
        return (
            f"model: {d.model}  decisions: {d.decisions}  "
            f"tokens: in={d.total_input_tokens} out={d.total_output_tokens} "
            f"cached={d.total_cache_read_tokens}  "
            f"≈ ${d.estimated_cost_usd:.3f}"
        )
```

- [ ] **Step 4: Run — should pass**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_metrics.py -v
```

Expected: 2 tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/metrics.py sidecar/tests/test_metrics.py
git commit -m "feat(metrics): token and cost tracking per session"
```

---

## Task 12: Wire metrics into agent + consolidate

**Files:**
- Modify: `sidecar/agent_sidecar/agent.py`
- Modify: `sidecar/agent_sidecar/consolidate.py`
- Modify: `sidecar/tests/test_agent.py`

- [ ] **Step 1: Add Metrics dependency in `AgentDependencies`**

Edit `sidecar/agent_sidecar/agent.py`. Replace the `AgentDependencies` dataclass with:

```python
@dataclass
class AgentDependencies:
    anthropic_client: AsyncAnthropic
    memory: AgentMemory
    metrics: "Metrics | None" = None
    model: str = "claude-sonnet-4-6"
    max_tool_rounds: int = 4
```

Add import at top:

```python
import time
from .metrics import Metrics
```

- [ ] **Step 2: Record timing and usage inside `decide()`**

In `ClaudeAgent.decide()`, wrap the Claude API call:

```python
start = time.perf_counter()
resp: Message = await self.deps.anthropic_client.messages.create(
    model=self.deps.model, max_tokens=1024,
    system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
    tools=ALL_TOOLS, messages=messages,
)
elapsed_ms = int((time.perf_counter() - start) * 1000)
if self.deps.metrics is not None:
    u = resp.usage
    self.deps.metrics.record_decision(
        input_tokens=u.input_tokens, output_tokens=u.output_tokens,
        cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_creation_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        elapsed_ms=elapsed_ms,
    )
```

- [ ] **Step 3: Record in consolidate too**

In `consolidate_memory()` in `consolidate.py`, after getting `resp`, add optional metrics parameter and record. Change signature:

```python
async def consolidate_memory(
    *,
    anthropic_client: AsyncAnthropic,
    memory: AgentMemory,
    model: str,
    from_day: int,
    to_day: int,
    metrics: "Metrics | None" = None,
) -> ConsolidationReport:
    ...
    resp = await anthropic_client.messages.create(...)
    if metrics is not None:
        u = resp.usage
        metrics.record_decision(
            input_tokens=u.input_tokens, output_tokens=u.output_tokens,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_creation_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            elapsed_ms=0,
        )
    ...
```

Add at top:
```python
from .metrics import Metrics
```

- [ ] **Step 4: Update one existing agent test to verify metrics is optional**

Add to `sidecar/tests/test_agent.py`:

```python
async def test_decide_works_without_metrics(deps, event):
    assert deps.metrics is None  # default
    deps.anthropic_client.messages.create.return_value = make_tool_use_response({
        "type": "idle", "thought_bubble": "k",
    })
    agent = ClaudeAgent(deps=deps, state=AgentState(agent_id="a1"))
    resp = await agent.decide(event)
    assert resp.action.type == ActionType.IDLE
```

And update the `deps` fixture to explicitly set metrics=None:

```python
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
```

- [ ] **Step 5: Run all tests**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest -v
```

Expected: all tests pass (5 files).

- [ ] **Step 6: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/agent.py sidecar/agent_sidecar/consolidate.py sidecar/tests/test_agent.py
git commit -m "feat(agent,consolidate): wire optional Metrics tracking"
```

---

## Task 13: Retry/backoff around Claude calls

**Files:**
- Modify: `sidecar/agent_sidecar/agent.py`
- Create: `sidecar/tests/test_retry.py`

- [ ] **Step 1: Write failing test for retry behavior**

Write `sidecar/tests/test_retry.py`:

```python
from unittest.mock import AsyncMock, MagicMock
import pytest
from anthropic import APIError, APITimeoutError

from agent_sidecar.agent import ClaudeAgent, AgentDependencies
from agent_sidecar.memory import AgentMemory
from agent_sidecar.state import AgentState
from agent_sidecar.schema import Event, ActionType
from tests.test_agent import make_tool_use_response, FIXTURE
import json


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
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_retry.py -v
```

Expected: fails — no retry logic yet, test assumes 3 calls but current code makes 1.

- [ ] **Step 3: Add retry wrapper**

Edit `sidecar/agent_sidecar/agent.py`:

1. Add `max_retries: int = 3` field to `AgentDependencies`.
2. Add import: `import asyncio` and `from anthropic import APIError, APITimeoutError`.
3. Add a helper method and use it in `decide()`:

```python
async def _call_with_retry(self, **kwargs) -> Message:
    last_exc: Exception | None = None
    for attempt in range(self.deps.max_retries):
        try:
            return await self.deps.anthropic_client.messages.create(**kwargs)
        except (APIError, APITimeoutError) as e:
            last_exc = e
            if attempt == self.deps.max_retries - 1:
                break
            delay = 2 ** attempt
            log.warning("Claude call failed (attempt %d): %s; retrying in %ds",
                        attempt + 1, type(e).__name__, delay)
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc
```

Replace the direct `messages.create(...)` call inside `decide()` with `self._call_with_retry(...)`. Wrap the whole for-loop body in a try/except that catches `(APIError, APITimeoutError)` after all retries exhausted and returns a fallback `Response`:

```python
try:
    # existing for-round loop using self._call_with_retry instead of direct create
    ...
except (APIError, APITimeoutError) as e:
    log.error("agent %s: Claude offline after retries: %s", self.state.agent_id, e)
    action = Action(type=ActionType.IDLE)
    self.state.record(event, action, outcome="claude_offline")
    return Response(action=action, thought_bubble="thinking offline",
                    chat_say=None, next_check_in=15)
```

- [ ] **Step 4: Run all tests**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest -v
```

Expected: all pass (test_retry should take ~6s due to exponential backoff — consider adding `asyncio.sleep` monkey-patch or a config override for test speed; if tests are too slow, set `max_retries=2` and shorter sleep in tests via monkeypatch on `asyncio.sleep`).

If slow, edit tests to monkeypatch sleep:

```python
# at top of test_retry.py
import asyncio, pytest
@pytest.fixture(autouse=True)
def fast_sleep(monkeypatch):
    async def noop(_): return
    monkeypatch.setattr(asyncio, "sleep", noop)
```

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/agent.py sidecar/tests/test_retry.py
git commit -m "feat(agent): exponential-backoff retry with graceful fallback"
```

---

## Task 14: FastAPI app skeleton + `/health`

**Files:**
- Create: `sidecar/tests/test_main.py`
- Modify: `sidecar/agent_sidecar/main.py`

- [ ] **Step 1: Write failing test**

Write `sidecar/tests/test_main.py`:

```python
from fastapi.testclient import TestClient
from agent_sidecar.main import create_app


def test_health_ok(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    app = create_app(memory_root=tmp_path)
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
```

- [ ] **Step 2: Run — should fail**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_main.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement main**

Write `sidecar/agent_sidecar/main.py`:

```python
"""main — FastAPI app, endpoint wiring, uvicorn entry."""
from __future__ import annotations
import logging
import os
from pathlib import Path
from typing import Any

import uvicorn
from anthropic import AsyncAnthropic
from fastapi import FastAPI, HTTPException

from .agent import AgentDependencies, ClaudeAgent
from .config import Config, load_config
from .consolidate import consolidate_memory
from .logging_setup import setup_logging
from .memory import AgentMemory
from .metrics import Metrics
from .schema import Event, Response
from .state import AgentState

log = logging.getLogger(__name__)


class AgentRegistry:
    """One ClaudeAgent per agent_id, lazy-initialised."""

    def __init__(self, config: Config, memory_root: Path, client: AsyncAnthropic,
                 metrics: Metrics):
        self.config = config
        self.memory_root = memory_root
        self.client = client
        self.metrics = metrics
        self.agents: dict[str, ClaudeAgent] = {}

    def get(self, agent_id: str) -> ClaudeAgent:
        if agent_id not in self.agents:
            mem = AgentMemory(root=self.memory_root, agent_id=agent_id)
            mem.ensure_layout()
            state = AgentState(agent_id=agent_id,
                               max_recent=self.config.max_recent_events)
            deps = AgentDependencies(
                anthropic_client=self.client,
                memory=mem,
                metrics=self.metrics,
                model=self.config.model,
            )
            self.agents[agent_id] = ClaudeAgent(deps=deps, state=state)
            log.info("registered agent %s", agent_id)
        return self.agents[agent_id]


def create_app(*, config_path: str | Path = "config.toml",
               memory_root: Path | None = None) -> FastAPI:
    cfg = load_config(config_path)  # load_config handles missing files via env
    if memory_root is not None:
        cfg.memory_root = memory_root

    setup_logging(cfg.log_level, log_file=cfg.memory_root / "sidecar.log")
    client = AsyncAnthropic(api_key=cfg.anthropic_api_key)
    metrics = Metrics(path=cfg.memory_root / "metrics.json", model=cfg.model)
    registry = AgentRegistry(config=cfg, memory_root=cfg.memory_root,
                             client=client, metrics=metrics)

    app = FastAPI(title="claude-agent-dst-mod sidecar")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "model": cfg.model,
            "agents_loaded": list(registry.agents.keys()),
            "metrics": metrics.summary(),
        }

    @app.post("/event")
    async def event_endpoint(event: Event) -> Response:
        agent = registry.get(event.agent_id)
        response = await agent.decide(event)

        # consolidation trigger: every N in-game days since the last run.
        # first consolidation happens when current_day - 0 >= threshold (e.g. day 3).
        if event.trigger == "day_change":
            last = agent.state.last_consolidation_day
            if event.world.day - last >= cfg.consolidation_threshold_days:
                from_day = last + 1
                to_day = event.world.day
                import asyncio
                asyncio.create_task(_run_consolidation(
                    client=client, mem=agent.deps.memory, model=cfg.model,
                    metrics=metrics, from_day=from_day, to_day=to_day, state=agent.state,
                ))

        return response

    @app.post("/memory/consolidate")
    async def consolidate_endpoint(body: dict[str, Any]) -> dict[str, Any]:
        agent_id = body.get("agent_id")
        if not agent_id or agent_id not in registry.agents:
            raise HTTPException(404, "unknown agent_id")
        agent = registry.agents[agent_id]
        last = agent.state.last_consolidation_day
        from_day = last + 1
        to_day = int(body.get("to_day", last + cfg.consolidation_threshold_days))
        report = await consolidate_memory(
            anthropic_client=client, memory=agent.deps.memory, model=cfg.model,
            from_day=from_day, to_day=to_day, metrics=metrics,
        )
        agent.state.last_consolidation_day = to_day
        return {"status": "ok", "files_updated": report.updated,
                "from_day": from_day, "to_day": to_day}

    app.state.registry = registry
    app.state.config = cfg
    app.state.metrics = metrics
    return app


async def _run_consolidation(*, client, mem, model, metrics, from_day, to_day, state) -> None:
    try:
        await consolidate_memory(anthropic_client=client, memory=mem, model=model,
                                 from_day=from_day, to_day=to_day, metrics=metrics)
        state.last_consolidation_day = to_day
    except Exception:
        log.exception("consolidation failed")


def main() -> None:
    cfg = load_config("config.toml")
    uvicorn.run(
        "agent_sidecar.main:create_app",
        factory=True,
        host=cfg.host,
        port=cfg.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_main.py::test_health_ok -v
```

Expected: pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/agent_sidecar/main.py sidecar/tests/test_main.py
git commit -m "feat(main): FastAPI app with health, event, consolidate endpoints"
```

---

## Task 15: Integration test for `/event` endpoint with mocked Claude

**Files:**
- Modify: `sidecar/tests/test_main.py`

- [ ] **Step 1: Add test**

Append to `sidecar/tests/test_main.py`:

```python
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from agent_sidecar.schema import ActionType

FIXTURE = Path(__file__).parent / "fixtures" / "event_player_command.json"


def test_event_endpoint_returns_action(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    # mock the Anthropic client inside create_app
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
```

- [ ] **Step 2: Run**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_main.py::test_event_endpoint_returns_action -v
```

Expected: pass.

- [ ] **Step 3: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/tests/test_main.py
git commit -m "test(main): integration test for /event with mocked Claude"
```

---

## Task 16: Replay fixture + end-to-end replay test

**Files:**
- Create: `sidecar/tests/fixtures/replay_day1.jsonl`
- Create: `sidecar/tests/test_replay.py`

- [ ] **Step 1: Write replay fixture**

Write `sidecar/tests/fixtures/replay_day1.jsonl` (one event per line):

```json
{"agent_id":"replay1","trigger":"player_command","timestamp_ingame":10,"world":{"day":1,"time_of_day":"day","season":"autumn","minutes_to_next_phase":8.0,"temperature":20},"self":{"pos":{"x":0,"z":0},"hp":{"cur":200,"max":200},"hunger":{"cur":150,"max":150},"sanity":{"cur":200,"max":200},"moisture":0,"inventory":[{"id":1,"prefab":"axe","uses_left":1.0,"equipped":"hand"}],"current_action":null,"fallback_mode":false},"player":{"id":1,"name":"Wilson","pos":{"x":0,"z":0},"hp_pct":1.0,"current_action":null},"nearby_entities":[{"id":100,"prefab":"evergreen","pos":{"x":5,"z":0},"dist":5,"tags":["tree","choppable"]},{"id":101,"prefab":"evergreen","pos":{"x":7,"z":1},"dist":7,"tags":["tree","choppable"]}],"trigger_payload":{"source":"chat","text":"chop 5 trees"}}
{"agent_id":"replay1","trigger":"action_complete","timestamp_ingame":30,"world":{"day":1,"time_of_day":"day","season":"autumn","minutes_to_next_phase":7.5,"temperature":20},"self":{"pos":{"x":5,"z":0},"hp":{"cur":200,"max":200},"hunger":{"cur":145,"max":150},"sanity":{"cur":200,"max":200},"moisture":0,"inventory":[{"id":1,"prefab":"axe","uses_left":0.95,"equipped":"hand"},{"id":2,"prefab":"log","stack":2}],"current_action":null,"fallback_mode":false},"player":{"id":1,"name":"Wilson","pos":{"x":0,"z":0},"hp_pct":1.0,"current_action":null},"nearby_entities":[{"id":101,"prefab":"evergreen","pos":{"x":7,"z":1},"dist":2,"tags":["tree","choppable"]}],"trigger_payload":{"action":"chop","target_id":100,"success":true,"outcome":"tree_fell"}}
{"agent_id":"replay1","trigger":"attacked","timestamp_ingame":45,"world":{"day":1,"time_of_day":"day","season":"autumn","minutes_to_next_phase":7.0,"temperature":20},"self":{"pos":{"x":7,"z":1},"hp":{"cur":170,"max":200},"hunger":{"cur":140,"max":150},"sanity":{"cur":200,"max":200},"moisture":0,"inventory":[{"id":1,"prefab":"axe","uses_left":0.9,"equipped":"hand"},{"id":2,"prefab":"log","stack":2}],"current_action":"chop(101)","fallback_mode":false},"player":{"id":1,"name":"Wilson","pos":{"x":0,"z":0},"hp_pct":1.0,"current_action":null},"nearby_entities":[{"id":200,"prefab":"spider","pos":{"x":8,"z":2},"dist":1,"tags":["hostile","monster"],"hp_pct":1.0,"aggro":true}],"trigger_payload":{"attacker_id":200,"damage":30}}
```

- [ ] **Step 2: Write replay test**

Write `sidecar/tests/test_replay.py`:

```python
"""End-to-end replay: feed a recorded event sequence into the HTTP server with a
mocked Claude that always returns 'idle', and verify the pipeline doesn't error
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
        # metrics should reflect 3 decisions
        h = client.get("/health").json()
        assert "decisions: 3" in h["metrics"]
```

- [ ] **Step 3: Run**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_replay.py -v
```

Expected: pass.

- [ ] **Step 4: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/tests/fixtures/replay_day1.jsonl sidecar/tests/test_replay.py
git commit -m "test(replay): 3-event end-to-end replay with mocked Claude"
```

---

## Task 17: Live smoke test (optional, behind env gate)

**Files:**
- Create: `sidecar/tests/test_live_smoke.py`

- [ ] **Step 1: Write gated smoke test**

Write `sidecar/tests/test_live_smoke.py`:

```python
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
```

- [ ] **Step 2: Verify skip when env not set**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest tests/test_live_smoke.py -v
```

Expected: 1 test skipped.

- [ ] **Step 3: (Manual — not part of automated plan) Run live once to confirm**

User runs this once manually with a real API key:
```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
SIDECAR_LIVE_TEST=1 ANTHROPIC_API_KEY=sk-ant-... uv run pytest tests/test_live_smoke.py -v -s
```

Expected: prints a real Claude response with a valid action.

- [ ] **Step 4: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/tests/test_live_smoke.py
git commit -m "test(smoke): gated live Claude API smoke test"
```

---

## Task 18: start_agent.command launcher

**Files:**
- Create: `sidecar/start_agent.command`

- [ ] **Step 1: Write launcher**

Write `sidecar/start_agent.command`:

```bash
#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "== claude-agent-dst-mod sidecar =="

# 1. Install uv if missing
if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv (package manager)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
fi

# 2. First-run: sync deps
if [ ! -d ".venv" ]; then
    echo "First run — installing dependencies..."
    uv sync
fi

# 3. First-run: prompt API key
if [ ! -f "config.toml" ]; then
    echo ""
    echo "First run — need your Anthropic API key."
    echo "Get one at: https://console.anthropic.com/settings/keys"
    echo ""
    read -r -p "Paste API Key (starts with sk-ant-): " api_key
    if [ -z "$api_key" ]; then
        echo "No key provided. Exiting."
        exit 1
    fi
    cat > config.toml <<EOF
anthropic_api_key = "$api_key"
model = "claude-sonnet-4-6"
host = "127.0.0.1"
port = 8765
memory_root = "./memory"
log_level = "INFO"
EOF
    chmod 600 config.toml
    echo "Saved config.toml (chmod 600)."
fi

# 4. Print previous session summary
if [ -f "memory/metrics.json" ]; then
    echo ""
    echo "Previous session:"
    uv run python -c "
import json
d = json.load(open('memory/metrics.json'))
print(f\"  decisions: {d['decisions']}  tokens: in={d['total_input_tokens']} out={d['total_output_tokens']}  estimated cost: \${d['estimated_cost_usd']:.3f}\")
"
fi

# 5. Run
echo ""
echo "Starting sidecar on http://127.0.0.1:8765"
echo "Ctrl+C to stop."
echo ""
exec uv run python -m agent_sidecar.main
```

- [ ] **Step 2: Make executable**

```bash
chmod +x /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar/start_agent.command
```

- [ ] **Step 3: Verify server starts (kill after 3 seconds)**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
rm -f config.toml   # force first-run prompt path NOT taken: use env instead
ANTHROPIC_API_KEY=sk-test-fake uv run python -m agent_sidecar.main &
SERVER_PID=$!
sleep 2
curl -s http://127.0.0.1:8765/health | head -c 200
kill $SERVER_PID
```

Expected: JSON with `"status":"ok"` printed.

- [ ] **Step 4: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/start_agent.command
git commit -m "feat(launcher): macOS start_agent.command with first-run setup"
```

---

## Task 19: Sidecar README + troubleshooting

**Files:**
- Create: `sidecar/README.md`
- Create: `sidecar/docs/troubleshooting.md`

- [ ] **Step 1: Write sidecar README**

Write `sidecar/README.md`:

```markdown
# Sidecar

Python service that handles Claude-driven decisions for the DST mod.

## Quick start (macOS)

1. Double-click `start_agent.command`.
2. On first run, paste your Anthropic API key when prompted (saved to `config.toml`, chmod 600).
3. Leave the terminal open — the server listens on `http://127.0.0.1:8765`.

## Manual run

```bash
uv sync
export ANTHROPIC_API_KEY=sk-ant-...
uv run python -m agent_sidecar.main
```

## Endpoints

- `GET /health` — liveness probe. Returns model, loaded agents, session metrics.
- `POST /event` — main decision endpoint. Body is an `Event` (see `schema.py`). Response is a `Response` with the next action.
- `POST /memory/consolidate` — manual trigger for memory consolidation (usually automatic). Body: `{"agent_id": "...", "to_day": N}`.

## Memory layout

```
memory/<agent_id>/
  MEMORY.md                 # Claude-maintained index
  base.md, threats.md, resources.md, player.md, goals.md
  events_recent.jsonl       # rolling 3-day event log
  events_archive/day_X-Y.jsonl
  decisions.log
```

Memory is consolidated by Claude every 3 in-game days (triggered by `day_change` events).

## Tests

```bash
uv run pytest                  # all unit + integration tests (mocked Claude)
SIDECAR_LIVE_TEST=1 uv run pytest tests/test_live_smoke.py   # hits real Claude
```

## Config (`config.toml`)

See `config.example.toml`. Overridable via env vars for `ANTHROPIC_API_KEY`.
```

- [ ] **Step 2: Write troubleshooting guide**

```bash
mkdir -p /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar/docs
```

Write `sidecar/docs/troubleshooting.md`:

```markdown
# Troubleshooting

## Sidecar won't start: "anthropic_api_key not set"

Either:
- Edit `config.toml` and set `anthropic_api_key = "sk-ant-..."`, or
- Run with `ANTHROPIC_API_KEY=sk-ant-... uv run python -m agent_sidecar.main`

## In-game: red chat message "sidecar unreachable"

Check:
1. Is `start_agent.command` still running in a terminal?
2. Does `curl http://127.0.0.1:8765/health` return JSON?
3. Is the DST mod pointing at the same port? Check mod config → `sidecar_url`.

## Memory consolidation fails silently

Check `sidecar.log` for stack traces. Common cause: a memory file got manually edited to malformed markdown. Move it aside and restart.

## Cost creeping up

`GET /health` shows running cost. If high:
- Reduce perception radius in mod config (less nearby-entity data per event)
- Switch to `claude-haiku-4-5` in `config.toml` for ~5× cheaper decisions (lower quality)

## Resetting an agent's memory

```
rm -rf memory/<agent_id>
```

Restart the sidecar. The agent recreates the default memory layout on next event.
```

- [ ] **Step 3: Commit**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add sidecar/README.md sidecar/docs/troubleshooting.md
git commit -m "docs(sidecar): README and troubleshooting guide"
```

---

## Task 20: Full test suite green + update repo README

**Files:**
- Modify: `README.md` (repo root)

- [ ] **Step 1: Run full test suite**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod/sidecar
uv run pytest -v
```

Expected: all tests pass. If any fail, fix inline and commit fix before proceeding.

- [ ] **Step 2: Update repo README to reflect sidecar done**

Replace `/Users/xuzhongwei/Documents/claude-agent-dst-mod/README.md` with:

```markdown
# claude-agent-dst-mod

A Don't Starve Together mod that spawns a Claude-driven AI companion you can control via natural language.

## Status

- [x] Design spec ([docs/specs/2026-04-18-design.md](docs/specs/2026-04-18-design.md))
- [x] Plan 1 — Python sidecar ([docs/plans/2026-04-18-sidecar-implementation.md](docs/plans/2026-04-18-sidecar-implementation.md)) — **implemented**
- [ ] Plan 2 — DST Lua mod — TBD

## Architecture

```
DST (Lua mod)  ──  HTTP  ──▶  Python sidecar (Claude Agent SDK pattern)
                                    │
                                    ▼
                           markdown memory (auto-consolidated every 3 days)
```

- **Mod side (Lua):** perception + action execution, runs inside DST — not yet implemented
- **Sidecar (Python, localhost:8765):** Claude decision loop + persistent markdown memory — **done, tested**
- **Interaction:** `/ai <command>` chat prefix + F1/F2/F3 hotkeys — not yet implemented

## Running the sidecar now

```bash
cd sidecar
./start_agent.command
```

The sidecar is fully functional and testable on its own — the DST mod is a separate deliverable that will connect to it.

## Planned MVP features

- Summonable AI companion (WX-78 visual clone)
- 12 survival-basics actions
- Hybrid control: autonomous by default, interruptible anytime
- Event-driven decision loop with 15 s watchdog
- Persistent markdown memory, consolidated by Claude every 3 in-game days
- Fallback behavior tree when sidecar is offline
- ~$0.1–0.3 / hour of play
```

- [ ] **Step 3: Commit and push**

```bash
cd /Users/xuzhongwei/Documents/claude-agent-dst-mod
git add README.md
git commit -m "docs: mark sidecar as done in repo README"
git push
```

Expected: push succeeds.

---

## Verification Checklist

After all tasks, verify from a clean checkout:

- [ ] `git clone https://github.com/Weiwei1001/claude-agent-dst-mod && cd claude-agent-dst-mod/sidecar && uv sync` works
- [ ] `uv run pytest` reports all tests passing
- [ ] `SIDECAR_LIVE_TEST=1 ANTHROPIC_API_KEY=... uv run pytest tests/test_live_smoke.py` returns a valid Claude action
- [ ] `./start_agent.command` runs the server (ctrl+c to stop) and `curl http://127.0.0.1:8765/health` returns `status: ok`
- [ ] An `event.json` payload POSTed to `/event` returns an action
- [ ] After some test decisions, `memory/<agent_id>/events_recent.jsonl` contains one line per decision
- [ ] Calling `/memory/consolidate` creates `events_archive/day_X-Y.jsonl` and updates `.md` files

Once these pass, Plan 1 is complete and Plan 2 (DST Lua mod) can begin.
