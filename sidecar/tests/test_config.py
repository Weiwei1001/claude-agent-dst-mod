import os
from pathlib import Path
import pytest
from agent_sidecar.config import Config, load_config


def test_load_config_from_toml(tmp_path):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        'anthropic_api_key = "sk-abc"\n'
        'model = "claude-sonnet-4-6"\n'
        'memory_root = "/tmp/mem"\n'
    )
    cfg = load_config(cfg_file)
    assert cfg.anthropic_api_key == "sk-abc"
    assert cfg.model == "claude-sonnet-4-6"
    assert cfg.memory_root == Path("/tmp/mem")
    assert cfg.host == "127.0.0.1"  # default
    assert cfg.port == 8765


def test_env_var_overrides_toml(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('anthropic_api_key = "from-file"\nmodel = "m"\n')
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    cfg = load_config(cfg_file)
    assert cfg.anthropic_api_key == "from-env"


def test_missing_api_key_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('model = "m"\n')
    with pytest.raises(ValueError, match="anthropic_api_key"):
        load_config(cfg_file)
