"""consolidate — merge recent events into long-term markdown memory."""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field

from anthropic import AsyncAnthropic

from .memory import AgentMemory
from .metrics import Metrics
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
    metrics: "Metrics | None" = None,
) -> ConsolidationReport:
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

    if metrics is not None:
        u = resp.usage
        metrics.record_decision(
            input_tokens=u.input_tokens, output_tokens=u.output_tokens,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_creation_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            elapsed_ms=0,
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

    memory.rotate_events(from_day=from_day, to_day=to_day)
    log.info("consolidation day %d-%d: updated %s", from_day, to_day, report.updated)
    return report
