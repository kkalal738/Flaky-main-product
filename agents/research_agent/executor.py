from __future__ import annotations

from core.executor import BaseA2AExecutor

from .agent import build_research_graph


class ResearchAgentExecutor(BaseA2AExecutor):
    agent_name = "research-agent"

    async def build_graph(self):
        return build_research_graph()
