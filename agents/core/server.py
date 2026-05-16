"""A2A Starlette server runner. Each agent's __main__.py calls run_a2a_server(...)."""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Iterable

import click
import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from dotenv import load_dotenv

from .events import init_pool
from .executor import BaseA2AExecutor

logger = logging.getLogger(__name__)


def run_a2a_server(
    executor: BaseA2AExecutor,
    *,
    name: str,
    description: str,
    skills: Iterable[AgentSkill],
    default_port: int = 10010,
    version: str = "0.1.0",
) -> None:
    """Boot a single A2A agent server.

    Call this from `python -m <your_agent>` after importing your executor.
    """
    load_dotenv()
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )

    @click.command()
    @click.option("--host", default="0.0.0.0")
    @click.option("--port", default=default_port, type=int)
    @click.option("--public-url", default=None)
    def _main(host: str, port: int, public_url: str | None) -> None:
        public = public_url or os.getenv("A2A_PUBLIC_URL") or f"http://{host}:{port}/"
        if not public.endswith("/"):
            public += "/"

        card = AgentCard(
            name=name,
            description=description,
            url=public,
            version=version,
            default_input_modes=["text"],
            default_output_modes=["text"],
            capabilities=AgentCapabilities(streaming=True),
            skills=list(skills),
        )

        handler = DefaultRequestHandler(agent_executor=executor, task_store=InMemoryTaskStore())
        app = A2AStarletteApplication(card, handler)
        starlette_app = app.build()

        logger.info("=" * 60)
        logger.info("A2A agent ready: %s  →  %s", name, public)
        logger.info("=" * 60)

        # DB pool initialises lazily on first event emit — no app lifespan needed.
        uvicorn.run(starlette_app, host=host, port=port, timeout_keep_alive=10800)

    _main()
