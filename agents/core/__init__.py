"""Reusable A2A + LangGraph + Langfuse + Electric scaffolding.

Build a new agent by:
    1. Implementing a LangGraph compiled graph (see research_agent/agent.py)
    2. Subclassing BaseA2AExecutor and pointing it at your graph
    3. Calling run_a2a_server(...) in your __main__.py
"""

from .events import EventEmitter, init_pool
from .executor import BaseA2AExecutor
from .langfuse_client import get_langfuse_handler
from .llm import build_llm
from .server import run_a2a_server

__all__ = [
    "BaseA2AExecutor",
    "EventEmitter",
    "build_llm",
    "get_langfuse_handler",
    "init_pool",
    "run_a2a_server",
]
