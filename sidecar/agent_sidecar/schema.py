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


# 2D only: DST is 3-axis internally but ground entities always have y≈0, so
# the wire protocol omits y entirely (see spec §6.1).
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
