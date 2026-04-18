import json
from agent_sidecar.metrics import Metrics


def test_metrics_records_usage(tmp_path):
    path = tmp_path / "metrics.json"
    m = Metrics(path=path, model="claude-sonnet-4-6")
    m.record_decision(input_tokens=100, output_tokens=20,
                      cache_read_tokens=80, cache_creation_tokens=0,
                      elapsed_ms=1500)
    m.record_decision(input_tokens=120, output_tokens=30,
                      cache_read_tokens=100, cache_creation_tokens=0,
                      elapsed_ms=1700)
    data = json.loads(path.read_text())
    assert data["decisions"] == 2
    assert data["total_input_tokens"] == 220
    assert data["total_output_tokens"] == 50
    assert data["total_cache_read_tokens"] == 180
    assert data["estimated_cost_usd"] > 0


def test_metrics_summary_string(tmp_path):
    m = Metrics(path=tmp_path / "m.json", model="claude-sonnet-4-6")
    m.record_decision(input_tokens=100, output_tokens=20,
                      cache_read_tokens=0, cache_creation_tokens=0, elapsed_ms=1000)
    s = m.summary()
    assert "decisions: 1" in s
    assert "$" in s
