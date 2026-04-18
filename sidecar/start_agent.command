#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "== claude-agent-dst-mod sidecar =="

# 1. Install uv if missing
if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv (package manager)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
fi

# 2. First-run: sync deps
if [ ! -d ".venv" ]; then
    echo "First run — installing dependencies..."
    uv sync
fi

# 3. First-run: prompt API key
if [ ! -f "config.toml" ]; then
    echo ""
    echo "First run — need your Anthropic API key."
    echo "Get one at: https://console.anthropic.com/settings/keys"
    echo ""
    read -r -p "Paste API Key (starts with sk-ant-): " api_key
    if [ -z "$api_key" ]; then
        echo "No key provided. Exiting."
        exit 1
    fi
    cat > config.toml <<EOF
anthropic_api_key = "$api_key"
model = "claude-sonnet-4-6"
host = "127.0.0.1"
port = 8765
memory_root = "./memory"
log_level = "INFO"
EOF
    chmod 600 config.toml
    echo "Saved config.toml (chmod 600)."
fi

# 4. Print previous session summary
if [ -f "memory/metrics.json" ]; then
    echo ""
    echo "Previous session:"
    uv run python -c "
import json
d = json.load(open('memory/metrics.json'))
print(f\"  decisions: {d['decisions']}  tokens: in={d['total_input_tokens']} out={d['total_output_tokens']}  estimated cost: \${d['estimated_cost_usd']:.3f}\")
"
fi

# 5. Run
echo ""
echo "Starting sidecar on http://127.0.0.1:8765"
echo "Ctrl+C to stop."
echo ""
exec uv run python -m agent_sidecar.main
