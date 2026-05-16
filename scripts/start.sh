#!/usr/bin/env bash
# One-shot bring-up for the hackathon scaffold.
# Runs in 3 tmux/iTerm windows would be cleaner, but here we just print the
# commands you need so you stay in control of logs at the hackathon.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -f .env ]]; then
  echo "→ no .env, copying from .env.example"
  cp .env.example .env
  echo "✗ edit .env to add your OPENAI_API_KEY (or GOOGLE_API_KEY), then re-run."
  exit 1
fi

echo "→ docker compose up (postgres + electric + langfuse)..."
docker compose up -d
echo "→ waiting for postgres healthcheck..."
until docker compose exec -T postgres pg_isready -U hack -d hackathon >/dev/null 2>&1; do
  sleep 1
done
echo "✓ postgres ready"
echo "✓ electric:  http://localhost:3000"
echo "✓ langfuse:  http://localhost:3001  (login: dev@local / hackathon)"

cat <<EOF

──────────────────────────────────────────────────────────────────────
Open FOUR terminals (or use tmux/iTerm splits):

  Terminal 1 — MCP server (knowledge tools):
    cd agents && source .venv/bin/activate
    source ../.env
    python -m mcp_server                  # :11000

  Terminal 2 — research agent (called by MCP):
    cd agents && source .venv/bin/activate
    source ../.env
    python -m research_agent              # :10010

  Terminal 3 — FlakyHunter (orchestrator, main entry):
    cd agents && source .venv/bin/activate
    source ../.env
    python -m flaky_hunter                # :10020

  Terminal 4 — UI:
    cd ui && npm install
    npm run dev                           # http://localhost:5173

First-time setup for terminals 1-3:
    cd agents
    python3.13 -m venv .venv && source .venv/bin/activate
    pip install -e .
──────────────────────────────────────────────────────────────────────
EOF
