"""agent — core Claude decision loop (Agent-SDK-style) over Anthropic SDK."""
from __future__ import annotations
import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from anthropic import APIError, APITimeoutError, AsyncAnthropic
from anthropic.types import Message

from .memory import AgentMemory
from .metrics import Metrics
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
    metrics: "Metrics | None" = None
    model: str = "claude-sonnet-4-6"
    max_tool_rounds: int = 4
    max_retries: int = 3


class ClaudeAgent:
    """One instance per agent_id. Keeps its own AgentState reference."""

    def __init__(self, deps: AgentDependencies, state: AgentState):
        self.deps = deps
        self.state = state
        self._lock = asyncio.Lock()

    async def decide(self, event: Event) -> Response:
        async with self._lock:
            # Log the incoming event
            self.deps.memory.append_event(_event_digest(event))

            # Assemble conversation
            memory_index = self.deps.memory.read("MEMORY.md")
            user_msg = build_user_message(event, self.state, memory_index)
            messages: list[dict[str, Any]] = [{"role": "user", "content": user_msg}]

            action: Action | None = None
            thought: str = ""
            chat: str | None = None

            try:
                for _round in range(self.deps.max_tool_rounds):
                    start = time.perf_counter()
                    resp: Message = await self._call_with_retry(
                        model=self.deps.model,
                        max_tokens=1024,
                        system=[
                            {"type": "text", "text": SYSTEM_PROMPT,
                             "cache_control": {"type": "ephemeral"}},
                        ],
                        tools=ALL_TOOLS,
                        messages=messages,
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
                                if action is None:
                                    # Acknowledge the invalid tool call so the messages
                                    # buffer stays protocol-consistent if we continue
                                    # looping.
                                    tool_results.append({
                                        "type": "tool_result",
                                        "tool_use_id": block.id,
                                        "content": f"error: {thought}",
                                        "is_error": True,
                                    })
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
            except (APIError, APITimeoutError) as e:
                log.error("agent %s: Claude offline after retries: %s", self.state.agent_id, e)
                action = Action(type=ActionType.IDLE)
                self.state.record(event, action, outcome="claude_offline")
                return Response(action=action, thought_bubble="thinking offline",
                                chat_say=None, next_check_in=15)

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
        except (ValueError, OSError):
            return False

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
