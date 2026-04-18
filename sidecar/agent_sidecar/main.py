"""main — FastAPI app, endpoint wiring, uvicorn entry."""
from __future__ import annotations
import logging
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
    cfg = load_config(config_path)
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
