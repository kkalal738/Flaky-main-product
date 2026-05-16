from __future__ import annotations

from core.executor import BaseA2AExecutor

from .agent import build_hunter_graph_factory


class FlakyHunterExecutor(BaseA2AExecutor):
    agent_name = "flaky-hunter"

    def __init__(self):
        super().__init__()
        self._factory = build_hunter_graph_factory()

    async def build_graph(self):
        return await self._factory()
