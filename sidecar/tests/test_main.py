from fastapi.testclient import TestClient
from agent_sidecar.main import create_app


def test_health_ok(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    app = create_app(memory_root=tmp_path)
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
