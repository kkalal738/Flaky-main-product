# Hackathon Agent Scaffold

Plug-and-play stack for shipping a **judged agent** in a few hours:

- **A2A protocol** — every agent is reachable via the standard `a2a-sdk` JSON-RPC, so multiple agents can call each other.
- **LangGraph** ReAct loop — real agent loop with dynamic tool selection (not chained prompts).
- **Langfuse** tracing (self-hosted v2 in the same docker-compose) — full reasoning trace, token cost, latency. UI at `localhost:3001`.
- **ElectricSQL live streaming** — every thought / tool call / tool result is pushed from Postgres into the browser in real time.
- **Vite + React UI** — `/runs` list + per-run live trace timeline. No refresh needed.

```
┌──────────────┐  A2A   ┌────────────────┐  events  ┌──────────┐  shape  ┌─────────┐
│  UI (Vite)   │ ─────▶ │  Agent server  │ ───────▶ │ Postgres │ ──────▶ │ Electric│ ◀── UI subscribes
└──────────────┘ JSON-RPC└──────┬─────────┘ INSERT  └──────────┘   sync   └─────────┘
                                │
                                ▼
                          ┌──────────┐
                          │ Langfuse │ (optional)
                          └──────────┘
```

---

## Quick start

```bash
# 1. config
cp .env.example .env       # fill in OPENAI_API_KEY (or GOOGLE_API_KEY)

# 2. infra
./scripts/start.sh         # brings up postgres + electric

# 3. agent (terminal 2)
cd agents
python -m venv .venv && source .venv/bin/activate
pip install -e .
source ../.env
python -m research_agent   # serves at http://localhost:10010

# 4. UI (terminal 3)
cd ui
npm install
npm run dev                # open http://localhost:5173
```

Type a prompt in the UI. Watch the agent's thoughts, tool calls (`web_search`, `fetch_url`), and tool results stream in live.

---

## Adding a new agent (hackathon day)

1. `mkdir agents/<your_agent>/`
2. Add three files:

   ```
   agents/<your_agent>/
       __init__.py
       tools.py        # your @tool functions
       agent.py        # build_graph() → CompiledStateGraph
       executor.py     # class YourExec(BaseA2AExecutor): agent_name = "..."
       __main__.py     # run_a2a_server(YourExec(), name=..., skills=[...])
   ```

3. `python -m your_agent --port 10011` and you're live. The UI picks it up automatically (it subscribes to *all* runs across agents).

Look at `agents/research_agent/` as a copy-paste template.

### Calling one agent from another (A2A)

Use the `a2a-sdk` client. Each agent advertises its skills via `/{agent-name}` so any peer can discover and call it. This is how you earn the multi-agent architecture bonus points.

---

## Hackathon scoring checklist

| Criterion                              | How this scaffold delivers                                                |
| -------------------------------------- | ------------------------------------------------------------------------- |
| Real agent loop, not chained prompts   | LangGraph `create_react_agent` — LLM reads tool output → decides next     |
| Dynamic tool selection                 | Tools registered with LLM; not hardcoded sequence                         |
| Live external integration              | `web_search` (DuckDuckGo) + `fetch_url` (any URL). Swap in GitHub/JIRA.   |
| Observable reasoning                   | Every step appears live in the UI via Electric                            |
| Graceful failure                       | Tool errors are caught, written as `error` events, agent continues        |
| Multi-agent architecture               | A2A protocol — each agent is its own server, callable via JSON-RPC        |
| Tracing / "show what it decided"       | Langfuse trace + the in-UI timeline                                       |

---

## Files at a glance

```
qa_hackathon/
├── docker-compose.yml              # postgres (logical wal) + electric
├── .env.example
├── agents/
│   ├── pyproject.toml
│   ├── db/init/                    # runs on first postgres boot
│   │   ├── 00_create_langfuse_db.sh
│   │   └── 01_schema.sql           # agent_runs + agent_events
│   ├── core/                       # reusable, don't copy — extend
│   │   ├── events.py               # Postgres event emitter
│   │   ├── executor.py             # BaseA2AExecutor: A2A ↔ LangGraph bridge
│   │   ├── server.py               # run_a2a_server(...)
│   │   ├── llm.py                  # openai | gemini factory
│   │   └── langfuse_client.py
│   └── research_agent/             # COPY ME — demo agent
│       ├── tools.py                # web_search, fetch_url
│       ├── agent.py                # ReAct graph
│       ├── executor.py
│       └── __main__.py
├── ui/                             # vite + react + @electric-sql/react
│   └── src/
│       ├── App.tsx
│       ├── lib/{a2a,electric}.ts
│       └── components/{RunList,Trace,Composer}.tsx
└── scripts/start.sh
```

---

## Notes

- **Langfuse runs locally** in the same docker-compose (image `langfuse/langfuse:2`, port 3001). The compose file pre-seeds an org/project/user/API keys (`LANGFUSE_INIT_*`) so the keys in `.env.example` work out of the box — no manual setup. Log in at http://localhost:3001 with `dev@local` / `hackathon` to see traces. Leave the `LANGFUSE_*` env vars unset to disable tracing entirely.
- **LLM provider is one env var.** `LLM_PROVIDER=openai` or `gemini`.
- **Postgres `wal_level=logical`** is required by Electric; the compose file sets it.
- **Event payloads** are JSONB so you can put anything in `emitter.emit("thought", payload={"plan": [...]})` and it shows up in the UI.
