"""python -m flaky_hunter  →  boots A2A server on :10020"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from a2a.types import AgentSkill  # noqa: E402

from core.server import run_a2a_server  # noqa: E402

from .executor import FlakyHunterExecutor  # noqa: E402

if __name__ == "__main__":
    run_a2a_server(
        executor=FlakyHunterExecutor(),
        name="FlakyHunter",
        description=(
            "QA orchestrator. Routes a question through research (web) or rag "
            "(internal docs) via MCP, runs flaky-test analysis, then synthesizes."
        ),
        default_port=10020,
        skills=[
            AgentSkill(
                id="answer_qa_question",
                name="Answer a QA engineering question",
                description=(
                    "Pick the right knowledge source (live web research or "
                    "internal RAG), then produce a concise, grounded answer."
                ),
                tags=["qa", "router", "orchestrator", "mcp"],
                examples=[
                    "Which Postgres versions added MERGE syntax?",
                    "Has test_login_flow_e2e been failing in CI this sprint?",
                ],
            )
        ],
    )
