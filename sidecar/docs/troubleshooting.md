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
