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
```

Memory is consolidated by Claude every 3 in-game days (triggered by `day_change` events).

## Tests

```bash
uv run pytest                  # all unit + integration tests (mocked Claude)
SIDECAR_LIVE_TEST=1 uv run pytest tests/test_live_smoke.py   # hits real Claude
```

## Config (`config.toml`)

See `config.example.toml`. `ANTHROPIC_API_KEY` env var overrides the value in the file.
