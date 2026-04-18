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
