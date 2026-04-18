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
