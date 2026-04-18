from pathlib import Path
import json
import pytest
from agent_sidecar.memory import AgentMemory


def test_agent_memory_initialises_layout(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    base = tmp_path / "a1"
    assert (base / "MEMORY.md").exists()
    assert (base / "base.md").exists()
    assert (base / "threats.md").exists()
    assert (base / "resources.md").exists()
    assert (base / "player.md").exists()
    assert (base / "goals.md").exists()
    assert (base / "events_archive").is_dir()


def test_read_file_returns_contents(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    mem.write("goals.md", "chop 20 trees")
    assert mem.read("goals.md") == "chop 20 trees"


def test_read_unknown_file_returns_empty(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    assert mem.read("does_not_exist.md") == ""


def test_rejects_path_traversal(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    with pytest.raises(ValueError):
        mem.read("../../etc/passwd")
    with pytest.raises(ValueError):
        mem.write("../escape.md", "bad")


def test_append_event_writes_jsonl(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    mem.append_event({"day": 1, "trigger": "watchdog"})
    mem.append_event({"day": 1, "trigger": "attacked"})
    content = (tmp_path / "a1" / "events_recent.jsonl").read_text()
    lines = [l for l in content.splitlines() if l.strip()]
    assert len(lines) == 2
    assert json.loads(lines[0])["trigger"] == "watchdog"


def test_rotate_events_archive(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    for d in range(1, 4):
        mem.append_event({"day": d, "trigger": "watchdog"})
    mem.rotate_events(from_day=1, to_day=3)
    assert (tmp_path / "a1" / "events_archive" / "day_1-3.jsonl").exists()
    # recent cleared
    assert (tmp_path / "a1" / "events_recent.jsonl").read_text() == ""


def test_list_markdown_files(tmp_path):
    mem = AgentMemory(root=tmp_path, agent_id="a1")
    mem.ensure_layout()
    files = mem.list_markdown()
    assert "MEMORY.md" in files
    assert "goals.md" in files
    assert "events_recent.jsonl" not in files
