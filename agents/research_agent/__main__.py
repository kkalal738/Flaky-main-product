"""python -m research_agent  →  boots A2A server on :10010"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from a2a.types import AgentSkill  # noqa: E402

from core.server import run_a2a_server  # noqa: E402

from .executor import ResearchAgentExecutor  # noqa: E402

if __name__ == "__main__":
    run_a2a_server(
        executor=ResearchAgentExecutor(),
        name="Research Agent",
        description="Web research agent: searches the web, fetches pages, synthesises answers with citations.",
        default_port=10010,
        skills=[
            AgentSkill(
                id="web_research",
                name="Web Research",
                description="Answer questions by searching the live web and reading sources.",
                tags=["research", "web", "search"],
                examples=[
                    "What's the latest stable Postgres version and its release date?",
                    "Summarise ElectricSQL's sync architecture in 3 bullets.",
                ],
            )
        ],
    )
