# claude-agent-dst-mod

A Don't Starve Together mod that spawns a Claude-driven AI companion you can control via natural language.

## Status

Early design phase. See [docs/specs/2026-04-18-design.md](docs/specs/2026-04-18-design.md) for the full design spec.

## Architecture (at a glance)

```
DST (Lua mod)  ──  HTTP  ──▶  Python sidecar (Claude Agent SDK)
                                    │
                                    ▼
                           markdown memory (auto-consolidated)
```

- **Mod side (Lua):** perception + action execution, runs inside DST
- **Sidecar (Python, localhost:8765):** Claude Agent SDK decision loop, persistent markdown memory
- **Interaction:** `/ai <command>` chat prefix + F1/F2/F3 hotkeys

## Planned MVP features

- Summonable AI companion (WX-78 visual clone, blue glowing eyes)
- 12 survival-basics actions: move / chop / mine / pick / fight / eat / give / equip
- Hybrid control: autonomous by default, interruptible anytime
- Event-driven decision loop with 15 s watchdog
- Persistent markdown memory, consolidated by Claude every 3 in-game days
- Fallback behavior tree when sidecar is offline
- ~$0.1–0.3 / hour of play at current pricing

## Development

Details will be added as implementation progresses.
