# claude-agent-dst-mod

A Don't Starve Together mod that spawns a Claude-driven AI companion you can control via natural language.

## Status

- [x] Design spec ([docs/specs/2026-04-18-design.md](docs/specs/2026-04-18-design.md))
- [x] Plan 1 — Python sidecar ([docs/plans/2026-04-18-sidecar-implementation.md](docs/plans/2026-04-18-sidecar-implementation.md)) — **implemented** (39 tests passing, 1 gated live-API test)
- [ ] Plan 2 — DST Lua mod — next

## Architecture

```
DST (Lua mod)  ──  HTTP  ──▶  Python sidecar (Claude-powered)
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

On first run it installs uv, syncs dependencies, and prompts for your Anthropic API key. On subsequent runs it starts the server immediately on `http://127.0.0.1:8765`.

The sidecar is fully functional and testable on its own — the DST mod is a separate deliverable that will connect to it.

## Planned MVP features

- Summonable AI companion (WX-78 visual clone)
- 12 survival-basics actions
- Hybrid control: autonomous by default, interruptible anytime
- Event-driven decision loop with 15 s watchdog
- Persistent markdown memory, consolidated by Claude every 3 in-game days
- Fallback behavior tree when sidecar is offline
- ~$0.1–0.3 / hour of play
