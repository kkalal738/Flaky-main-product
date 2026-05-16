"""MCP client for flaky_hunter — pulls LangChain tools from the MCP server."""
from __future__ import annotations

import logging
import os
from typing import Sequence

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

logger = logging.getLogger(__name__)

MCP_URL = os.getenv("MCP_URL", "http://localhost:11000/mcp")

_tools_cache: list[BaseTool] | None = None
_client: MultiServerMCPClient | None = None


async def get_mcp_tools() -> Sequence[BaseTool]:
    """Connect to the MCP server (once) and return its tools as LangChain tools."""
    global _tools_cache, _client
    if _tools_cache is not None:
        return _tools_cache

    _client = MultiServerMCPClient(
        {
            "knowledge": {
                "url": MCP_URL,
                "transport": "streamable_http",
            }
        }
    )
    _tools_cache = await _client.get_tools()
    logger.info(
        "loaded %d MCP tools: %s",
        len(_tools_cache),
        [t.name for t in _tools_cache],
    )
    return _tools_cache
